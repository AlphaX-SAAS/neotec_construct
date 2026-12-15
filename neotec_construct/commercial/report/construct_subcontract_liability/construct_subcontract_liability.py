# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from neotec_construct.utils import maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = {"docstatus": 1}
	if f.project:
		cond["project"] = f.project
	rows = frappe.get_all("Construct Subcontract", filters=cond, fields=["name", "project", "supplier", "title", "status",
	                      "contract_value", "valued_to_date", "pct_valued", "currency"])
	for r in rows:
		last = frappe.get_all("Construct Sub Valuation", filters={"subcontract": r.name, "docstatus": 1},
		                      fields=["retention_cum", "advance_cum", "deductions_cum", "net_cum"], order_by="period_to desc", limit=1)
		l = last[0] if last else frappe._dict()
		r.retention_held = flt(l.get("retention_cum"))
		r.advance_recovered = flt(l.get("advance_cum"))
		r.deductions = flt(l.get("deductions_cum"))
		r.to_value = maths.r2(max(flt(r.contract_value) - flt(r.valued_to_date), 0))
		r.unpaid = flt(frappe.db.sql("""select sum(pi.outstanding_amount) from `tabPurchase Invoice` pi
			join `tabConstruct Sub Valuation` v on v.purchase_invoice = pi.name where v.subcontract=%s and pi.docstatus=1""", r.name)[0][0])
	cols = [
		{"fieldname": "name", "label": _("Subcontract"), "fieldtype": "Link", "options": "Construct Subcontract", "width": 140},
		{"fieldname": "supplier", "label": _("Subcontractor"), "fieldtype": "Link", "options": "Supplier", "width": 160},
		{"fieldname": "title", "label": _("Package"), "fieldtype": "Data", "width": 160},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
	] + [{"fieldname": k, "label": l, "fieldtype": "Currency", "options": "currency", "width": 125} for k, l in (
		("contract_value", _("Value")), ("valued_to_date", _("Valued")), ("to_value", _("Still to Value")),
		("retention_held", _("Retention Held")), ("advance_recovered", _("Advance Recovered")), ("deductions", _("Backcharges")),
		("unpaid", _("Unpaid Invoices")))] + [{"fieldname": "pct_valued", "label": _("% Valued"), "fieldtype": "Percent", "width": 90}]
	return cols, rows
