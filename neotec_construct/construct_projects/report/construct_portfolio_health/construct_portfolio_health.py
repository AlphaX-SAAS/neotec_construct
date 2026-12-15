# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from neotec_construct.utils import maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = {"stage": ("not in", ("Closed", "Cancelled"))}
	if f.company:
		cond["company"] = f.company
	rows = frappe.get_all("Construct Project", filters=cond, fields=["name", "project_title", "customer", "stage", "health_score",
	                      "health_band", "pct_complete", "pct_planned", "spi", "cpi", "revised_value", "budget_cost", "eac",
	                      "valued_to_date", "pending_variations", "revised_completion_date", "currency", "health_drivers"],
	                      order_by="health_score asc")
	for r in rows:
		r.eac_variance = maths.r2(flt(r.budget_cost) - flt(r.eac))
		r.forecast_margin_pct = round(maths.percent(flt(r.revised_value) - flt(r.eac), r.revised_value), 2) if flt(r.revised_value) else 0
	cols = [
		{"fieldname": "name", "label": _("Project"), "fieldtype": "Link", "options": "Construct Project", "width": 130},
		{"fieldname": "project_title", "label": _("Title"), "fieldtype": "Data", "width": 180},
		{"fieldname": "stage", "label": _("Stage"), "fieldtype": "Data", "width": 110},
		{"fieldname": "health_score", "label": _("Health"), "fieldtype": "Float", "precision": 0, "width": 70},
		{"fieldname": "health_band", "label": _("Band"), "fieldtype": "Data", "width": 90},
		{"fieldname": "pct_complete", "label": _("Actual %"), "fieldtype": "Percent", "width": 90},
		{"fieldname": "pct_planned", "label": _("Planned %"), "fieldtype": "Percent", "width": 90},
		{"fieldname": "spi", "label": "SPI", "fieldtype": "Float", "precision": 2, "width": 70},
		{"fieldname": "cpi", "label": "CPI", "fieldtype": "Float", "precision": 2, "width": 70},
		{"fieldname": "revised_value", "label": _("Contract"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "eac", "label": _("EAC"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "forecast_margin_pct", "label": _("Forecast Margin %"), "fieldtype": "Percent", "width": 120},
		{"fieldname": "pending_variations", "label": _("Pending VOs"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "revised_completion_date", "label": _("Completion"), "fieldtype": "Date", "width": 100},
		{"fieldname": "health_drivers", "label": _("Drivers"), "fieldtype": "Small Text", "width": 260},
	]
	bands = {}
	for r in rows:
		bands[r.health_band or "Unscored"] = bands.get(r.health_band or "Unscored", 0) + 1
	chart = {"data": {"labels": list(bands), "datasets": [{"name": _("Projects"), "values": list(bands.values())}]}, "type": "donut"}
	return cols, rows, None, chart
