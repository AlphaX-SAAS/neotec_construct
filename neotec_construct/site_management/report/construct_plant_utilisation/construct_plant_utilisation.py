# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from neotec_construct.utils import maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = {"docstatus": 1}
	if f.project:
		cond["project"] = f.project
	rows = frappe.get_all("Construct Plant Hire", filters=cond, fields=["name", "project", "plant_type", "plate_no", "supplier",
	                      "ownership", "status", "basis", "rate", "days_on_hire", "hours_worked", "idle_hours", "breakdown_hours",
	                      "fuel_litres", "utilisation_pct", "billed_to", "billed_amount", "last_used_on", "currency"])
	for r in rows:
		r.idle_days = frappe.utils.date_diff(frappe.utils.nowdate(), r.last_used_on) if r.last_used_on and r.status == "On Hire" else 0
		r.fuel_per_hour = round(maths.safe_div(r.fuel_litres, r.hours_worked), 2)
	cols = [
		{"fieldname": "name", "label": _("Hire"), "fieldtype": "Link", "options": "Construct Plant Hire", "width": 130},
		{"fieldname": "plant_type", "label": _("Plant"), "fieldtype": "Data", "width": 160},
		{"fieldname": "supplier", "label": _("Supplier"), "fieldtype": "Link", "options": "Supplier", "width": 140},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
		{"fieldname": "days_on_hire", "label": _("Days"), "fieldtype": "Int", "width": 70},
		{"fieldname": "hours_worked", "label": _("Worked h"), "fieldtype": "Float", "width": 90},
		{"fieldname": "idle_hours", "label": _("Idle h"), "fieldtype": "Float", "width": 80},
		{"fieldname": "breakdown_hours", "label": _("Breakdown h"), "fieldtype": "Float", "width": 100},
		{"fieldname": "utilisation_pct", "label": _("Utilisation"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "fuel_per_hour", "label": _("Fuel L/h"), "fieldtype": "Float", "width": 80},
		{"fieldname": "idle_days", "label": _("Days Since Used"), "fieldtype": "Int", "width": 110},
		{"fieldname": "billed_to", "label": _("Billed To"), "fieldtype": "Date", "width": 100},
		{"fieldname": "billed_amount", "label": _("Billed"), "fieldtype": "Currency", "options": "currency", "width": 120},
	]
	return cols, rows
