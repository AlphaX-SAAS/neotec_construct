# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from neotec_construct.utils import common


def execute(filters=None):
	from neotec_construct.api import cashflow
	f = frappe._dict(filters or {})
	rows = cashflow(f.project)
	cur = common.project_value(f.project, "currency")
	for r in rows:
		r["currency"] = cur
	cols = [{"fieldname": "month", "label": _("Month"), "fieldtype": "Date", "width": 110}] + [
		{"fieldname": k, "label": l, "fieldtype": "Currency", "options": "currency", "width": 140}
		for k, l in (("inflow", _("Cash In")), ("outflow", _("Cash Out")), ("net", _("Net")), ("cumulative", _("Cumulative")))]
	chart = {"data": {"labels": [r["month"] for r in rows], "datasets": [
		{"name": _("Cumulative"), "values": [r["cumulative"] for r in rows]}]}, "type": "line", "colors": ["#0f2a44"]}
	summary = [{"label": _("Peak Funding Need"), "value": rows[0]["peak_funding"] if rows else 0, "datatype": "Currency",
	            "currency": cur, "indicator": "Red"}]
	return cols, rows, None, chart, summary
