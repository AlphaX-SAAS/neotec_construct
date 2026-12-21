# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from neotec_construct.commercial.doctype.construct_subcontract.construct_subcontract import update_line_commitments
from neotec_construct.commercial.doctype.construct_valuation.construct_valuation import STATEMENT_KEYS
from neotec_construct.utils import accounting, common, maths


class ConstructSubValuation(Document):
	def autoname(self):
		self.valuation_no = common.next_number("Construct Sub Valuation", "valuation_no", {"subcontract": self.subcontract})
		self.name = f"{self.subcontract}-V{self.valuation_no:02d}"

	def previous(self):
		rows = frappe.get_all("Construct Sub Valuation", filters={"subcontract": self.subcontract, "docstatus": 1, "name": ("!=", self.name or "")},
		                      fields=["name", "period_to", "valuation_no", "backcharges_cum", *STATEMENT_KEYS],
		                      order_by="period_to desc, valuation_no desc", limit=1)
		return rows[0] if rows else None

	def validate(self):
		sc = frappe.get_doc("Construct Subcontract", self.subcontract)
		if sc.docstatus != 1 or sc.status not in ("Active", "Completed"):
			frappe.throw(_("Subcontract {0} is not active.").format(self.subcontract))
		common.ensure_editable_project(sc.project)
		if self.amended_from and not self.valuation_no:
			self.valuation_no = frappe.db.get_value(self.doctype, self.amended_from, "valuation_no")
		prev = self.previous()
		if prev and getdate(self.period_to) < getdate(prev.period_to):
			frappe.throw(_("Period end must be on or after the previous valuation's ({0}).").format(prev.period_to))
		prev_qty = {}
		if prev:
			prev_qty = {r.subcontract_row: flt(r.cum_qty) for r in frappe.get_all(
				"Construct Sub Valuation Line", filters={"parent": prev.name, "parenttype": self.doctype},
				fields=["subcontract_row", "cum_qty"])}
		rows = {r.name: r for r in sc.lines}
		for r in self.lines:
			src = rows.get(r.subcontract_row)
			if not src:
				frappe.throw(_("Row {0}: not an item of this subcontract. Use Fetch Subcontract Items.").format(r.idx))
			r.boq_line, r.line_no, r.description, r.uom = src.boq_line, src.line_no, src.description, src.uom
			r.contract_qty, r.rate, r.prev_qty = flt(src.qty), flt(src.rate), prev_qty.get(src.name, 0.0)
			if flt(r.cum_qty) < 0:
				frappe.throw(_("Row {0}: cumulative quantity cannot be negative.").format(r.idx))
			if flt(r.cum_qty) > flt(src.qty) * 1.1 + 1e-9:
				frappe.msgprint(_("Row {0}: valued more than 110% of the subcontract quantity.").format(r.idx), indicator="orange")
			c = maths.measure(r.rate, r.prev_qty, r.cum_qty, r.contract_qty)
			r.period_qty, r.prev_amount, r.cum_amount, r.period_amount, r.pct_done = (
				c["period_qty"], c["prev_amount"], c["cum_amount"], c["period_amount"], c["pct_done"])

		self.backcharges_cum = self._backcharges(only_previous=not cint(self.include_backcharges))
		gross = sum(flt(r.cum_amount) for r in self.lines)
		terms = maths.Terms.from_mapping({**{k: sc.get(k) for k in common.TERM_FIELDS}, "contract_value": sc.contract_value})
		prev_block = {k: prev.get(k) for k in ("gross_cum", "retention_cum", "advance_cum", "deductions_cum")} if prev else None
		s = maths.valuation_statement(gross, prev_block, terms, flt(self.backcharges_cum) + flt(self.other_deductions_cum))
		for k in STATEMENT_KEYS:
			self.set(k, s[k])
		if self.docstatus == 0:
			self.retention_timing = accounting.retention_timing(sc.project)
		self.backcharge_this = maths.r2(flt(self.backcharges_cum) - (flt(prev.backcharges_cum) if prev else 0))
		self.vat_pct = self._vat_pct()
		self.vat_amount = maths.vat_on(accounting.sub_vat_base(self), self.vat_pct)
		# a backcharge tax invoice to the subcontractor carries output VAT that is also set off against their bill
		self.backcharge_vat = maths.vat_on(self.backcharge_this, accounting.template_rate(
			"Sales Taxes and Charges Template", common.setting("sales_taxes_template"))) if accounting.backcharge_by_invoice() else 0
		self.total_payable = maths.r2(flt(self.due_this) + flt(self.vat_amount) - flt(self.backcharge_vat))

	def _backcharges(self, only_previous=False):
		"""NCR backcharges: those already deducted earlier plus (unless excluded) new closed-out ones."""
		taken = flt(frappe.db.sql("""select sum(backcharge_amount) from `tabConstruct NCR`
			where subcontract=%s and ifnull(backcharged_in,'') not in ('', %s)""", (self.subcontract, self.name))[0][0])
		if only_previous:
			return maths.r2(taken)
		new = flt(frappe.db.sql("""select sum(backcharge_amount) from `tabConstruct NCR`
			where subcontract=%s and backcharge_amount > 0 and (ifnull(backcharged_in,'') in ('', %s))""",
		                        (self.subcontract, self.name))[0][0])
		return maths.r2(taken + new)

	def _vat_pct(self):
		tmpl = common.setting("purchase_taxes_template")
		if not tmpl:
			return 0
		return flt(frappe.db.get_value("Purchase Taxes and Charges", {"parent": tmpl, "parenttype": "Purchase Taxes and Charges Template"},
		                               "rate"))

	def before_submit(self):
		if frappe.db.exists(self.doctype, {"subcontract": self.subcontract, "docstatus": 1, "period_to": (">", self.period_to)}):
			frappe.throw(_("A later valuation is already submitted."))
		self.status = "Certified"

	def on_submit(self):
		if cint(self.include_backcharges):
			frappe.db.sql("""update `tabConstruct NCR` set backcharged_in=%s
				where subcontract=%s and backcharge_amount > 0 and ifnull(backcharged_in,'')=''""", (self.name, self.subcontract))
		self._sync_subcontract()
		self.db_set("purchase_invoice", accounting.make_subcontract_invoice(self))
		if self.purchase_invoice and frappe.db.get_value("Purchase Invoice", self.purchase_invoice, "docstatus") == 1:
			accounting.after_sub_invoice(self.name, frappe.get_doc("Purchase Invoice", self.purchase_invoice))
		accounting.refresh_valuation_status(self.doctype, self.name)

	def before_cancel(self):
		later = frappe.db.exists(self.doctype, {"subcontract": self.subcontract, "docstatus": 1, "period_to": (">", self.period_to)})
		if later:
			frappe.throw(_("Cancel later valuations first ({0}).").format(later))
		accounting.release_sub_valuation_documents(self)

	def on_cancel(self):
		frappe.db.sql("update `tabConstruct NCR` set backcharged_in=NULL where backcharged_in=%s", self.name)
		self.db_set({"status": "Cancelled", "purchase_invoice": None, "outstanding": 0, "backcharge_invoice": None,
		             "advance_debit_note": None, "reconciliation_entry": None, "retention_entry": None})
		self._sync_subcontract()

	def _sync_subcontract(self):
		latest = frappe.get_all(self.doctype, filters={"subcontract": self.subcontract, "docstatus": 1},
		                        order_by="period_to desc, valuation_no desc", limit=1, fields=["name", "gross_cum"])
		valued = {}
		if latest:
			valued = {r.subcontract_row: flt(r.cum_qty) for r in frappe.get_all(
				"Construct Sub Valuation Line", filters={"parent": latest[0].name, "parenttype": self.doctype},
				fields=["subcontract_row", "cum_qty"])}
		sc = frappe.get_doc("Construct Subcontract", self.subcontract)
		for r in sc.lines:
			frappe.db.set_value("Construct Subcontract Line", r.name, "valued_qty", valued.get(r.name, 0), update_modified=False)
		gross = flt(latest[0].gross_cum) if latest else 0
		frappe.db.set_value("Construct Subcontract", sc.name, {
			"valued_to_date": gross, "pct_valued": round(maths.percent(gross, sc.contract_value), 2)}, update_modified=False)
		update_line_commitments([r.boq_line for r in sc.lines])

	@frappe.whitelist()
	def fetch_items(self):
		sc = frappe.get_doc("Construct Subcontract", self.subcontract)
		prev = self.previous()
		prev_qty = {}
		if prev:
			prev_qty = {r.subcontract_row: flt(r.cum_qty) for r in frappe.get_all(
				"Construct Sub Valuation Line", filters={"parent": prev.name, "parenttype": self.doctype},
				fields=["subcontract_row", "cum_qty"])}
		done = {}
		if sc.lines:
			done = dict(frappe.db.sql("""select boq_line, executed_qty from `tabConstruct BOQ Line` where name in %s""",
			                          (tuple(r.boq_line for r in sc.lines),)))
		existing = {r.subcontract_row: flt(r.cum_qty) for r in self.lines}
		self.set("lines", [])
		for r in sc.lines:
			suggestion = existing.get(r.name) or max(prev_qty.get(r.name, 0), min(flt(done.get(r.boq_line)), flt(r.qty)))
			self.append("lines", {"subcontract_row": r.name, "boq_line": r.boq_line, "cum_qty": suggestion})
		return len(self.lines)
