# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, date_diff, flt, getdate

from neotec_construct.utils import accounting, common, maths

STATEMENT_KEYS = ("gross_cum", "retention_cum", "advance_cum", "deductions_cum", "net_cum", "prev_gross",
                  "prev_retention", "prev_advance", "prev_deductions", "prev_net", "gross_this", "retention_this",
                  "advance_this", "deductions_this", "due_this", "advance_carried", "pct_valued")


class ConstructValuation(Document):
	def autoname(self):
		self.valuation_no = common.next_number("Construct Valuation", "valuation_no", {"project": self.project})
		self.name = f"{self.project}-VAL-{self.valuation_no:02d}"

	# ------------------------------------------------------------------ helpers
	def previous(self):
		rows = frappe.get_all("Construct Valuation", filters={"project": self.project, "docstatus": 1, "name": ("!=", self.name or "")},
		                      fields=["name", "period_to", "valuation_no", "delay_damages_cum", *STATEMENT_KEYS],
		                      order_by="period_to desc, valuation_no desc", limit=1)
		return rows[0] if rows else None

	def previous_qty(self, prev_name):
		if not prev_name:
			return {}
		return {r.boq_line: flt(r.certified_qty) for r in frappe.get_all(
			"Construct Valuation Line", filters={"parent": prev_name, "parenttype": "Construct Valuation"},
			fields=["boq_line", "certified_qty"])}

	# ------------------------------------------------------------------ validation
	def validate(self):
		common.ensure_editable_project(self.project)
		if self.amended_from and not self.valuation_no:
			self.valuation_no = frappe.db.get_value("Construct Valuation", self.amended_from, "valuation_no")
		project = common.project_row(self.project)
		if frappe.db.get_value("Construct BOQ", project.boq, "status") != "Approved":
			frappe.throw(_("Approve the BOQ before valuing work."))
		prev = self.previous()
		if prev and getdate(self.period_to) < getdate(prev.period_to):
			frappe.throw(_("Period end must be on or after the previous valuation's ({0}).").format(prev.period_to))
		self.period_from = add_days(prev.period_to, 1) if prev else project.start_date
		self._lines(project, prev)
		self._statement(project, prev)

	def _lines(self, project, prev):
		prev_qty = self.previous_qty(prev.name if prev else None)
		lines = common.boq_line_rows([r.boq_line for r in self.lines], ["project", "qty", "rate", "line_no", "description",
		                             "uom", "section_code"])
		seen, lump = set(), project.measurement_basis == "Lump Sum"
		for r in self.lines:
			line = lines.get(r.boq_line)
			if not line or line.project != self.project:
				frappe.throw(_("Row {0}: line is not on this project's BOQ.").format(r.idx))
			if r.boq_line in seen:
				frappe.throw(_("Row {0}: {1} appears twice.").format(r.idx, line.line_no))
			seen.add(r.boq_line)
			r.section_code, r.line_no, r.description, r.uom = line.section_code, line.line_no, line.description, line.uom
			r.boq_qty, r.rate, r.prev_qty = flt(line.qty), flt(line.rate), prev_qty.get(r.boq_line, 0.0)
			if r.certified_qty in (None, "") or (not flt(r.certified_qty) and flt(r.applied_qty)):
				r.certified_qty = flt(r.applied_qty)
			if flt(r.certified_qty) < 0:
				frappe.throw(_("Row {0}: cumulative quantity cannot be negative.").format(r.idx))
			if lump and flt(r.certified_qty) > r.boq_qty + 1e-9:
				frappe.throw(_("Row {0}: lump-sum contracts cannot be valued above the BOQ quantity ({1}).").format(r.idx, r.boq_qty))
			calc = maths.measure(r.rate, r.prev_qty, r.certified_qty, r.boq_qty)
			r.period_qty, r.prev_amount, r.cum_amount = calc["period_qty"], calc["prev_amount"], calc["cum_amount"]
			r.period_amount, r.pct_done = calc["period_amount"], calc["pct_done"]
		missing = set(prev_qty) - seen
		if missing:
			frappe.throw(_("Lines valued before are missing: {0}. Use Fetch Progress to reload them.").format(
				", ".join(sorted(missing)[:10])))

	def _statement(self, project, prev):
		gross = sum(flt(r.cum_amount) for r in self.lines) + flt(self.materials_on_site)
		self.days_late, self.delay_damages_cum = 0, 0
		if cint(self.apply_delay_damages):
			finish = project.substantial_completion_date or self.period_to
			self.days_late = max(date_diff(min(getdate(finish), getdate(self.period_to)), project.revised_completion_date), 0)
			self.delay_damages_cum = maths.delay_damages_cum(self.days_late, project.ld_rate_per_day,
			                                                 common.contract_value(project), project.ld_cap_pct)
		deductions = flt(self.delay_damages_cum) + flt(self.other_deductions_cum)
		prev_block = {"gross_cum": prev.gross_cum, "retention_cum": prev.retention_cum, "advance_cum": prev.advance_cum,
		              "deductions_cum": prev.deductions_cum} if prev else None
		s = maths.valuation_statement(gross, prev_block, common.client_terms(project), deductions)
		for k in STATEMENT_KEYS:
			self.set(k, s[k])
		if self.docstatus == 0:
			self.retention_timing = accounting.retention_timing(self.project)
		self.ld_this = maths.r2(flt(self.delay_damages_cum) - (flt(prev.delay_damages_cum) if prev else 0))
		self.vat_pct = flt(project.vat_pct)
		# VAT across the tax invoice and its credit notes (advance recovery, delay damages) for this period
		self.vat_amount = maths.vat_on(accounting.client_vat_base(self), self.vat_pct)
		self.total_payable = maths.r2(flt(self.due_this) + flt(self.vat_amount))

	# ------------------------------------------------------------------ lifecycle
	def before_submit(self):
		prev = self.previous()
		if prev and frappe.db.exists("Construct Valuation", {"project": self.project, "docstatus": 1,
		                             "valuation_no": (">", self.valuation_no)}):
			frappe.throw(_("A later valuation is already submitted."))
		if not self.lines and not flt(self.materials_on_site):
			frappe.throw(_("Nothing is valued."))
		from neotec_construct.utils import zatca
		zatca.issue_date_ok(self.valuation_date)
		self.status = "Certified"
		self.certified_on = self.certified_on or self.valuation_date

	def on_submit(self):
		self._update_lines()
		self.db_set("sales_invoice", accounting.make_client_invoice(self))
		if self.sales_invoice and frappe.db.get_value("Sales Invoice", self.sales_invoice, "docstatus") == 1:
			# auto-submitted: make sure retention, credit notes and set-off exist now that the link is stored
			accounting.after_works_invoice(self.name, frappe.get_doc("Sales Invoice", self.sales_invoice))
		accounting.refresh_valuation_status(self.doctype, self.name)
		self._update_project()

	def before_cancel(self):
		later = frappe.db.exists("Construct Valuation", {"project": self.project, "docstatus": 1, "period_to": (">", self.period_to)})
		if later:
			frappe.throw(_("Cancel later valuations first ({0}).").format(later))
		accounting.release_valuation_documents(self)

	def on_cancel(self):
		keep = self.sales_invoice if self.sales_invoice and frappe.db.exists("Sales Invoice", self.sales_invoice) else None
		self.db_set({"status": "Cancelled", "sales_invoice": keep, "outstanding": 0, "retention_entry": None,
		             "reconciliation_entry": None})
		self._update_lines()
		self._update_project()

	def _update_lines(self):
		names = [r.boq_line for r in self.lines]
		latest = frappe.get_all("Construct Valuation", filters={"project": self.project, "docstatus": 1},
		                        order_by="period_to desc, valuation_no desc", limit=1, pluck="name")
		valued = {}
		if latest:
			for r in frappe.get_all("Construct Valuation Line", filters={"parent": latest[0], "parenttype": "Construct Valuation"},
			                        fields=["boq_line", "certified_qty", "cum_amount"]):
				valued[r.boq_line] = r
		for name in names:
			r = valued.get(name)
			frappe.db.set_value("Construct BOQ Line", name, {
				"valued_qty": flt(r.certified_qty) if r else 0, "valued_amount": flt(r.cum_amount) if r else 0,
			}, update_modified=False)

	def _update_project(self):
		latest = self.previous() if self.docstatus == 2 else None
		gross = flt(latest.gross_cum) if latest else (flt(self.gross_cum) if self.docstatus == 1 else 0)
		common.set_project(self.project, {"valued_to_date": gross})

	# ------------------------------------------------------------------ form actions
	@frappe.whitelist()
	def fetch_progress(self, include_zero: int = 0):
		project = common.project_row(self.project, ["boq"])
		prev = self.previous()
		prev_qty = self.previous_qty(prev.name if prev else None)
		existing = {r.boq_line: r for r in self.lines}
		self.set("lines", [])
		for line in frappe.get_all("Construct BOQ Line", filters={"boq": project.boq},
		                           fields=["name", "executed_qty", "qty", "line_no"]):
			if not (cint(include_zero) or flt(line.executed_qty) or line.name in prev_qty or line.name in existing):
				continue
			keep = existing.get(line.name)
			applied = flt(keep.applied_qty) if keep and flt(keep.applied_qty) else max(flt(line.executed_qty), prev_qty.get(line.name, 0))
			self.append("lines", {"boq_line": line.name, "applied_qty": applied,
			                      "certified_qty": flt(keep.certified_qty) if keep and flt(keep.certified_qty) else applied})
		self.lines.sort(key=lambda r: maths.line_sort_key(frappe.db.get_value("Construct BOQ Line", r.boq_line, "line_no")))
		for i, r in enumerate(self.lines, 1):
			r.idx = i
		return len(self.lines)

	@frappe.whitelist()
	def make_reversal(self):
		return accounting.make_reversal(self.name)
