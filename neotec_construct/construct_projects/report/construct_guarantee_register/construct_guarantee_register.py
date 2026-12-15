# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = {"status": ("in", ("Active", "Extended", "Reduced", "Expired"))}
	if f.project:
		cond["project"] = f.project
	rows = frappe.get_all("Construct Guarantee", filters=cond, fields=["name", "project", "guarantee_type", "direction", "bank",
	                      "guarantee_no", "amount", "currency", "issue_date", "expiry_date", "days_to_expiry", "status", "reducible_to",
	                      "margin_amount", "annual_commission"], order_by="expiry_date asc")
	cols = [
		{"fieldname": "name", "label": _("Guarantee"), "fieldtype": "Link", "options": "Construct Guarantee", "width": 130},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Construct Project", "width": 130},
		{"fieldname": "guarantee_type", "label": _("Type"), "fieldtype": "Data", "width": 170},
		{"fieldname": "direction", "label": _("Direction"), "fieldtype": "Data", "width": 150},
		{"fieldname": "bank", "label": _("Bank"), "fieldtype": "Data", "width": 130},
		{"fieldname": "guarantee_no", "label": _("No."), "fieldtype": "Data", "width": 120},
		{"fieldname": "amount", "label": _("Amount"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "reducible_to", "label": _("Reducible To"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "expiry_date", "label": _("Expiry"), "fieldtype": "Date", "width": 100},
		{"fieldname": "days_to_expiry", "label": _("Days Left"), "fieldtype": "Int", "width": 80},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
		{"fieldname": "margin_amount", "label": _("Cash Margin"), "fieldtype": "Currency", "options": "currency", "width": 110},
		{"fieldname": "annual_commission", "label": _("Commission p.a."), "fieldtype": "Currency", "options": "currency", "width": 120},
	]
	return cols, rows
