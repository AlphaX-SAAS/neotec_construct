# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate, nowdate

from neotec_construct.utils import common, maths
from neotec_construct.utils.progress import executed_totals, refresh_lines, refresh_plant

COPY_TABLES = ("labour", "plant")


class ConstructSiteDiary(Document):
	def autoname(self):
		self.name = f"{self.project}-{getdate(self.diary_date).isoformat()}-{(self.shift or 'Day')[0]}"

	def before_insert(self):
		if cint(common.setting("auto_weather", 1)) and not self.weather_source:
			try:
				from neotec_construct.weather import fill_diary_weather
				fill_diary_weather(self)
			except Exception:
				frappe.log_error(title="Neotec Construct: weather lookup failed")

	def validate(self):
		common.ensure_editable_project(self.project)
		if getdate(self.diary_date) > getdate(nowdate()):
			frappe.throw(_("A site diary cannot be written for a future date."))
		start = frappe.db.get_value("Construct Project", self.project, "start_date")
		if start and getdate(self.diary_date) < getdate(start):
			frappe.msgprint(_("This date is before the project's commencement date."), indicator="orange")
		if frappe.db.exists("Construct Site Diary", {"project": self.project, "diary_date": self.diary_date,
		                    "shift": self.shift, "name": ("!=", self.name), "docstatus": ("<", 2)}):
			frappe.throw(_("A {0} shift diary already exists for this date.").format(_(self.shift)))
		self._labour()
		self._plant()
		self._progress()

	def _labour(self):
		ot_rates = {}
		head = saudi = 0
		hours = cost = 0.0
		for r in self.labour:
			if r.employer == "Subcontractor" and r.subcontract and \
					frappe.db.get_value("Construct Subcontract", r.subcontract, "project") != self.project:
				frappe.throw(_("Labour row {0}: subcontract belongs to another project.").format(r.idx))
			if cint(r.saudi_count) > cint(r.headcount):
				frappe.throw(_("Labour row {0}: Saudi count exceeds headcount.").format(r.idx))
			if r.trade not in ot_rates:
				ot_rates[r.trade] = flt(frappe.get_cached_value("Construct Labour Trade", r.trade, "ot_hourly_rate"))
			if not flt(r.daily_rate):
				r.daily_rate = flt(frappe.get_cached_value("Construct Labour Trade", r.trade, "daily_rate"))
			r.cost = maths.r2(cint(r.headcount) * (flt(r.daily_rate) + flt(r.ot_hours) * ot_rates[r.trade])) \
				if r.employer == "Own" else 0
			head += cint(r.headcount)
			saudi += cint(r.saudi_count)
			hours += cint(r.headcount) * (flt(r.hours) + flt(r.ot_hours))
			cost += flt(r.cost)
		self.total_headcount, self.saudi_headcount = head, saudi
		self.saudisation_pct = maths.saudisation_pct(saudi, head)
		self.man_hours, self.labour_cost = round(hours, 2), maths.r2(cost)

	def _plant(self):
		total = 0.0
		for r in self.plant:
			day = flt(r.worked_hours) + flt(r.idle_hours) + flt(r.breakdown_hours)
			if day > 24:
				frappe.throw(_("Plant row {0}: more than 24 hours recorded.").format(r.idx))
			if r.plant_hire:
				h = frappe.db.get_value("Construct Plant Hire", r.plant_hire,
				                        ["project", "on_hire_date", "off_hire_date", "docstatus"], as_dict=True)
				if h.project != self.project or h.docstatus != 1:
					frappe.throw(_("Plant row {0}: {1} is not a submitted hire on this project.").format(r.idx, r.plant_hire))
				d = getdate(self.diary_date)
				if d < getdate(h.on_hire_date) or (h.off_hire_date and d > getdate(h.off_hire_date)):
					frappe.throw(_("Plant row {0}: {1} was not on hire on this date.").format(r.idx, r.plant_hire))
			elif not r.plant_name:
				frappe.throw(_("Plant row {0}: name the plant or pick a hire.").format(r.idx))
			total += flt(r.worked_hours)
		self.plant_hours = round(total, 2)

	def _progress(self):
		names = [r.boq_line for r in self.progress]
		if len(names) != len(set(names)):
			frappe.throw(_("A BOQ line appears twice in Quantities Done; combine the rows."))
		lines = common.boq_line_rows(names, ["project", "qty", "rate", "line_no"])
		done = executed_totals(names, exclude_diary=self.name)
		allow_over = cint(common.setting("allow_progress_over_boq"))
		value = 0.0
		for r in self.progress:
			line = lines.get(r.boq_line)
			if not line or line.project != self.project:
				frappe.throw(_("Progress row {0}: the line is not on this project's BOQ.").format(r.idx))
			r.cum_after = round(done.get(r.boq_line, 0) + flt(r.qty_today), 6)
			if r.cum_after < 0:
				frappe.throw(_("Progress row {0}: cumulative quantity would be negative.").format(r.idx))
			if not allow_over and r.cum_after > flt(line.qty) + 1e-9:
				frappe.throw(_("Progress row {0}: {1} would reach {2} against a BOQ quantity of {3}.").format(
					r.idx, line.line_no, r.cum_after, flt(line.qty)))
			value += flt(r.qty_today) * flt(line.rate)
		self.valued_progress = maths.r2(value)

	def on_submit(self):
		self._propagate()

	def on_cancel(self):
		self._propagate()

	def _propagate(self):
		refresh_lines([r.boq_line for r in self.progress])
		refresh_plant([r.plant_hire for r in self.plant if r.plant_hire])

	# ------------------------------------------------------------------ helpers for the form
	@frappe.whitelist()
	def copy_previous(self):
		prev = frappe.get_all("Construct Site Diary", filters={"project": self.project, "docstatus": ("<", 2),
		                      "diary_date": ("<", self.diary_date), "shift": self.shift},
		                      order_by="diary_date desc", limit=1, pluck="name")
		if not prev:
			frappe.throw(_("No earlier diary found for this project and shift."))
		src = frappe.get_doc("Construct Site Diary", prev[0])
		for table in COPY_TABLES:
			self.set(table, [])
			for row in src.get(table):
				data = row.as_dict(no_default_fields=True)
				if table == "plant":
					data.update({"worked_hours": 0, "idle_hours": 0, "breakdown_hours": 0, "fuel_litres": 0})
				self.append(table, data)
		return src.name

	@frappe.whitelist()
	def photos_from_attachments(self):
		have = {r.image for r in self.photos}
		files = frappe.get_all("File", filters={"attached_to_doctype": self.doctype, "attached_to_name": self.name},
		                       fields=["file_url", "file_name", "creation"])
		added = 0
		for f in files:
			if f.file_url in have or not (f.file_name or "").lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic")):
				continue
			self.append("photos", {"image": f.file_url, "caption": f.file_name, "taken_at": f.creation})
			added += 1
		if added:
			self.save()
		return added

	@frappe.whitelist()
	def generate_summary(self):
		from neotec_construct.ai import summarise_diary
		text = summarise_diary(self)
		self.db_set("ai_summary", text)
		return text
