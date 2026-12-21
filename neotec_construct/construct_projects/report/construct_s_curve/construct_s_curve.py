# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from neotec_construct.utils import common


def execute(filters=None):
	from neotec_construct.api import s_curve
	f = frappe._dict(filters or {})
	rows = s_curve(f.project)
	cur = common.project_value(f.project, "currency")
	for r in rows:
		r["currency"] = cur
	cols = [
		{"fieldname": "month", "label": _("Month"), "fieldtype": "Date", "width": 110},
		{"fieldname": "planned_cum", "label": _("Planned (cum.)"), "fieldtype": "Currency", "options": "currency", "width": 150},
		{"fieldname": "planned_pct", "label": _("Planned %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "earned_cum", "label": _("Earned (cum.)"), "fieldtype": "Currency", "options": "currency", "width": 150},
		{"fieldname": "actual_cum", "label": _("Actual (cum.)"), "fieldtype": "Currency", "options": "currency", "width": 150},
	]
	chart = {"data": {"labels": [r["month"] for r in rows], "datasets": [
		{"name": _("Planned"), "values": [r["planned_cum"] for r in rows]},
		{"name": _("Earned"), "values": [r["earned_cum"] or 0 for r in rows]},
		{"name": _("Actual"), "values": [r["actual_cum"] or 0 for r in rows]}]}, "type": "line",
		"lineOptions": {"hideDots": 1}, "colors": ["#b8c4d0", "#1f8a83", "#e8590c"]}
	return cols, rows, None, chart
