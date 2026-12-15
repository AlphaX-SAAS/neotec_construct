# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from neotec_construct.utils import maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	boq = frappe.db.get_value("Construct Project", f.project, "boq")
	cur = frappe.db.get_value("Construct Project", f.project, "currency")
	cols = [
		{"fieldname": "line_no", "label": _("Item"), "fieldtype": "Data", "width": 80},
		{"fieldname": "name", "label": _("BOQ Line"), "fieldtype": "Link", "options": "Construct BOQ Line", "width": 140},
		{"fieldname": "description", "label": _("Description"), "fieldtype": "Data", "width": 240},
		{"fieldname": "amount", "label": _("Contract"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "budget_amount", "label": _("Budget"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "pct_complete", "label": _("% Done"), "fieldtype": "Percent", "width": 80},
		{"fieldname": "earned_value", "label": _("Earned"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "actual_cost", "label": _("Actual"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "committed_cost", "label": _("Committed"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "forecast_cost", "label": _("Forecast"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "cost_variance", "label": _("Variance"), "fieldtype": "Currency", "options": "currency", "width": 120},
		{"fieldname": "cpi", "label": _("CPI"), "fieldtype": "Float", "precision": 2, "width": 70},
		{"fieldname": "forecast_margin", "label": _("Forecast Margin"), "fieldtype": "Currency", "options": "currency", "width": 130},
	]
	rows = frappe.get_all("Construct BOQ Line", filters={"boq": boq}, fields=["name", "line_no", "description", "amount",
	                      "budget_amount", "pct_complete", "earned_value", "actual_cost", "committed_cost", "forecast_cost", "cost_variance"])
	rows.sort(key=lambda r: maths.line_sort_key(r.line_no))
	for r in rows:
		r.currency = cur
		r.cpi = round(maths.safe_div(r.earned_value, r.actual_cost), 2) if flt(r.actual_cost) else None
		r.forecast_margin = maths.r2(flt(r.amount) - flt(r.forecast_cost))
	tot = {k: sum(flt(r.get(k)) for r in rows) for k in ("amount", "budget_amount", "earned_value", "actual_cost", "forecast_cost", "forecast_margin")}
	summary = [
		{"label": _("Contract"), "value": tot["amount"], "datatype": "Currency", "currency": cur},
		{"label": _("Budget"), "value": tot["budget_amount"], "datatype": "Currency", "currency": cur},
		{"label": _("Actual (tagged)"), "value": tot["actual_cost"], "datatype": "Currency", "currency": cur},
		{"label": _("Forecast Margin"), "value": tot["forecast_margin"], "datatype": "Currency", "currency": cur,
		 "indicator": "Green" if tot["forecast_margin"] >= 0 else "Red"},
	]
	return cols, rows, None, None, summary
