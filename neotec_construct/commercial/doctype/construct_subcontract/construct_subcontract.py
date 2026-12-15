# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from neotec_construct.utils import common, maths


class ConstructSubcontract(Document):
	def validate(self):
		common.ensure_editable_project(self.project)
		if self.start_date and self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("Finish cannot be before start."))
		lines = common.boq_line_rows([r.boq_line for r in self.lines], ["project", "rate", "line_no", "uom", "qty"])
		seen, total = set(), 0.0
		for r in self.lines:
			line = lines.get(r.boq_line)
			if not line or line.project != self.project:
				frappe.throw(_("Row {0}: line is not on this project's BOQ.").format(r.idx))
			if r.boq_line in seen:
				frappe.throw(_("Row {0}: {1} appears twice.").format(r.idx, line.line_no))
			seen.add(r.boq_line)
			if flt(r.qty) <= 0 or flt(r.rate) < 0:
				frappe.throw(_("Row {0}: quantity must be positive and rate not negative.").format(r.idx))
			r.line_no, r.uom, r.client_rate = line.line_no, line.uom, flt(line.rate)
			r.amount = maths.r2(flt(r.qty) * flt(r.rate))
			r.margin_pct = round(maths.percent(r.client_rate - flt(r.rate), r.client_rate), 2) if r.client_rate else 0
			if r.client_rate and flt(r.rate) > r.client_rate:
				frappe.msgprint(_("Row {0}: subcontract rate is above the client rate.").format(r.idx), indicator="orange")
			total += r.amount
		self.contract_value = maths.r2(total)
		self._check_overlap()

	def _check_overlap(self):
		"""Warn if the same BOQ quantity is let twice."""
		if not self.lines:
			return
		let = dict(frappe.db.sql("""select l.boq_line, sum(l.qty) from `tabConstruct Subcontract Line` l
			join `tabConstruct Subcontract` s on s.name = l.parent
			where s.docstatus = 1 and s.status != 'Terminated' and s.name != %s and l.boq_line in %s group by l.boq_line""",
		                         (self.name, tuple(r.boq_line for r in self.lines))))
		qty = {r.name: flt(r.qty) for r in frappe.get_all("Construct BOQ Line", filters={"name": ("in", [r.boq_line for r in self.lines])},
		                                                  fields=["name", "qty"])}
		for r in self.lines:
			if flt(let.get(r.boq_line)) + flt(r.qty) > qty.get(r.boq_line, 0) + 1e-9:
				frappe.msgprint(_("Row {0}: {1} would be subcontracted beyond its BOQ quantity.").format(r.idx, r.line_no),
				                indicator="orange", title=_("Over-letting"))

	def on_submit(self):
		self.db_set("status", "Active")
		update_line_commitments([r.boq_line for r in self.lines])

	def before_cancel(self):
		if frappe.db.exists("Construct Sub Valuation", {"subcontract": self.name, "docstatus": 1}):
			frappe.throw(_("Cancel the subcontract valuations first."))

	def on_cancel(self):
		self.db_set("status", "Terminated")
		update_line_commitments([r.boq_line for r in self.lines])

	@frappe.whitelist()
	def set_status(self, status):
		if status not in ("Active", "Completed", "Terminated"):
			frappe.throw(_("Invalid status"))
		self.db_set("status", status)
		update_line_commitments([r.boq_line for r in self.lines])


def update_line_commitments(lines):
	"""Quantity let to active subcontracts per BOQ line (open commitments are computed in costing)."""
	for name in set(lines):
		row = frappe.db.sql("""select sum(l.qty) qty
			from `tabConstruct Subcontract Line` l join `tabConstruct Subcontract` s on s.name = l.parent
			where s.docstatus = 1 and s.status = 'Active' and l.boq_line = %s""", name, as_dict=True)[0]
		frappe.db.set_value("Construct BOQ Line", name, "subcontracted_qty", flt(row.qty), update_modified=False)
