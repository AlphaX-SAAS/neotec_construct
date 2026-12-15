# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = {"docstatus": 1}
	if f.company:
		cond["company"] = f.company
	if f.project:
		cond["project"] = f.project
	if f.from_date and f.to_date:
		cond["valuation_date"] = ("between", (f.from_date, f.to_date))
	fields = ["name", "project", "project_title", "customer", "valuation_no", "period_to", "valuation_date", "gross_this", "retention_this",
	          "advance_this", "deductions_this", "due_this", "vat_amount", "total_payable", "outstanding", "status", "currency", "sales_invoice"]
	rows = frappe.get_all("Construct Valuation", filters=cond, fields=fields, order_by="valuation_date desc")
	cols = [
		{"fieldname": "name", "label": _("Valuation"), "fieldtype": "Link", "options": "Construct Valuation", "width": 170},
		{"fieldname": "project_title", "label": _("Project"), "fieldtype": "Data", "width": 180},
		{"fieldname": "customer", "label": _("Client"), "fieldtype": "Link", "options": "Customer", "width": 140},
		{"fieldname": "period_to", "label": _("Period To"), "fieldtype": "Date", "width": 100},
	] + [{"fieldname": k, "label": l, "fieldtype": "Currency", "options": "currency", "width": 120} for k, l in (
		("gross_this", _("Gross")), ("retention_this", _("Retention")), ("advance_this", _("Advance")),
		("deductions_this", _("Deductions")), ("due_this", _("Net")), ("vat_amount", _("VAT")),
		("total_payable", _("Payable")), ("outstanding", _("Outstanding")))] + [
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 100},
		{"fieldname": "sales_invoice", "label": _("Invoice"), "fieldtype": "Link", "options": "Sales Invoice", "width": 150}]
	return cols, rows
