# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from neotec_construct.utils import maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, params = "", {"from": f.from_date, "to": f.to_date}
	if f.project:
		cond, params["p"] = " and d.project = %(p)s", f.project
	rows = frappe.db.sql(f"""select d.project, l.trade, l.employer, count(distinct d.name) days, sum(l.headcount) heads,
			sum(l.saudi_count) saudi, sum(l.headcount * (l.hours + l.ot_hours)) man_hours, sum(l.headcount * l.ot_hours) ot_hours,
			sum(l.cost) cost
		from `tabConstruct Diary Labour` l join `tabConstruct Site Diary` d on d.name = l.parent
		where d.docstatus = 1 and d.diary_date between %(from)s and %(to)s {cond}
		group by d.project, l.trade, l.employer order by d.project, heads desc""", params, as_dict=True)
	for r in rows:
		r.avg_heads = round(maths.safe_div(r.heads, r.days), 1)
		r.saudi_pct = maths.saudisation_pct(r.saudi, r.heads)
	cols = [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Construct Project", "width": 140},
		{"fieldname": "trade", "label": _("Trade"), "fieldtype": "Link", "options": "Construct Labour Trade", "width": 150},
		{"fieldname": "employer", "label": _("Employer"), "fieldtype": "Data", "width": 100},
		{"fieldname": "days", "label": _("Days"), "fieldtype": "Int", "width": 70},
		{"fieldname": "avg_heads", "label": _("Avg Headcount"), "fieldtype": "Float", "width": 110},
		{"fieldname": "saudi_pct", "label": _("Saudi %"), "fieldtype": "Percent", "width": 90},
		{"fieldname": "man_hours", "label": _("Man-hours"), "fieldtype": "Float", "width": 110},
		{"fieldname": "ot_hours", "label": _("OT Hours"), "fieldtype": "Float", "width": 100},
		{"fieldname": "cost", "label": _("Own Labour Cost"), "fieldtype": "Currency", "width": 130},
	]
	total_heads, total_saudi = sum(flt(r.heads) for r in rows), sum(flt(r.saudi) for r in rows)
	summary = [{"label": _("Site Saudisation"), "value": maths.saudisation_pct(total_saudi, total_heads), "datatype": "Percent"},
	           {"label": _("Man-hours"), "value": sum(flt(r.man_hours) for r in rows), "datatype": "Float"}]
	return cols, rows, None, None, summary
