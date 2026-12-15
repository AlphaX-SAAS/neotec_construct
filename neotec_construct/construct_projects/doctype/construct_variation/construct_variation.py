# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from neotec_construct.utils import common, maths
from neotec_construct.utils.boq import project_variation_totals, rollup_boq


class ConstructVariation(Document):
	def autoname(self):
		self.vo_no = common.next_number("Construct Variation", "vo_no", {"project": self.project})
		self.name = f"{self.project}-VO-{self.vo_no:03d}"

	def validate(self):
		common.ensure_editable_project(self.project)
		boq = self._boq()
		if frappe.db.get_value("Construct BOQ", boq, "status") != "Approved":
			frappe.throw(_("Approve the project's BOQ before raising variations."))
		lines = common.boq_line_rows([r.boq_line for r in self.lines if r.boq_line],
		                             ["boq", "qty", "rate", "budget_rate", "description", "uom", "valued_qty", "executed_qty"])
		value = cost = 0.0
		new_nos = set()
		for r in self.lines:
			if r.action == "Change Quantity":
				line = lines.get(r.boq_line)
				if not line or line.boq != boq:
					frappe.throw(_("Row {0}: choose a line from this project's BOQ.").format(r.idx))
				r.current_qty = flt(line.qty)
				r.rate = flt(line.rate)
				r.budget_rate = flt(line.budget_rate)
				r.description = r.description or line.description
				r.uom = line.uom
				floor = max(flt(line.valued_qty), flt(line.executed_qty))
				if flt(line.qty) + flt(r.qty_change) < floor - 1e-9:
					frappe.throw(_("Row {0}: {1} would drop below quantity already executed or valued ({2}).").format(
						r.idx, r.boq_line, floor))
			else:
				for f in ("section_code", "line_no", "description", "uom"):
					if not r.get(f):
						frappe.throw(_("Row {0}: {1} is required for a new line.").format(r.idx, _(r.meta.get_label(f))))
				if flt(r.qty_change) <= 0:
					frappe.throw(_("Row {0}: a new line needs a positive quantity.").format(r.idx))
				r.line_no = r.line_no.strip()
				if r.line_no in new_nos or frappe.db.exists("Construct BOQ Line", {"boq": boq, "line_no": r.line_no}):
					frappe.throw(_("Row {0}: item number {1} already exists.").format(r.idx, r.line_no))
				new_nos.add(r.line_no)
			r.amount = maths.r2(flt(r.qty_change) * flt(r.rate))
			r.cost_amount = maths.r2(flt(r.qty_change) * flt(r.budget_rate))
			value += r.amount
			cost += r.cost_amount
		self.value_change, self.cost_change = maths.r2(value), maths.r2(cost)
		self.margin_change = maths.r2(value - cost)
		if self.origin == "Omission" and self.value_change > 0:
			frappe.msgprint(_("An omission normally reduces the contract value."), indicator="orange")

	def on_update(self):
		project_variation_totals(self.project)

	def before_submit(self):
		if self.client_status != "Approved":
			frappe.throw(_("Set Client Status to Approved before submitting."))

	def on_submit(self):
		for r in self.lines:
			if r.action == "Change Quantity":
				line = frappe.get_doc("Construct BOQ Line", r.boq_line)
				line.qty = flt(line.qty) + flt(r.qty_change)
				line.vo_qty_change = flt(line.vo_qty_change) + flt(r.qty_change)
				line.flags.from_variation = line.flags.skip_rollup = True
				line.save(ignore_permissions=True)
			else:
				line = frappe.get_doc({
					"doctype": "Construct BOQ Line", "boq": self._boq(), "section_code": r.section_code,
					"line_no": r.line_no, "description": r.description, "uom": r.uom, "qty": flt(r.qty_change),
					"rate": flt(r.rate), "budget_rate": flt(r.budget_rate), "source": "Variation",
					"variation": self.name, "original_qty": 0, "vo_qty_change": flt(r.qty_change),
				})
				line.flags.from_variation = line.flags.skip_rollup = True
				line.insert(ignore_permissions=True)
				r.db_set("created_line", line.name)
		self._extend_time(cint(self.time_extension_days))
		if self.rfi:
			frappe.db.set_value("Construct RFI", self.rfi, "variation", self.name)
		project_variation_totals(self.project)

	def on_cancel(self):
		for r in self.lines:
			if r.action == "Change Quantity":
				line = frappe.get_doc("Construct BOQ Line", r.boq_line)
				new_qty = flt(line.qty) - flt(r.qty_change)
				if new_qty < max(flt(line.valued_qty), flt(line.executed_qty)) - 1e-9:
					frappe.throw(_("Cannot cancel: {0} has more executed or valued than it would have.").format(line.name))
				line.qty, line.vo_qty_change = new_qty, flt(line.vo_qty_change) - flt(r.qty_change)
				line.flags.from_variation = line.flags.skip_rollup = True
				line.save(ignore_permissions=True)
			elif r.created_line and frappe.db.exists("Construct BOQ Line", r.created_line):
				line = frappe.get_doc("Construct BOQ Line", r.created_line)
				line.flags.from_variation = True
				line.delete(ignore_permissions=True)
				r.db_set("created_line", None)
		self._extend_time(-cint(self.time_extension_days))
		project_variation_totals(self.project)
		rollup_boq(self._boq())

	def on_trash(self):
		frappe.db.after_commit.add(lambda: project_variation_totals(self.project))

	def _boq(self):
		return frappe.db.get_value("Construct Project", self.project, "boq")

	def _extend_time(self, days: int):
		if not days:
			return
		p = frappe.get_doc("Construct Project", self.project)
		p.extension_days = cint(p.extension_days) + days
		p.flags.ignore_permissions = True
		p.save()
