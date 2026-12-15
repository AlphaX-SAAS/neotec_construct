# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from neotec_construct.utils import maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	projects = [f.project] if f.project else frappe.get_all("Construct Project", filters={"stage": ("not in", ("Cancelled",))}, pluck="name")
	rows = []
	for p in projects:
		mh = flt(frappe.db.sql("""select sum(man_hours) from `tabConstruct Site Diary` where project=%s and docstatus=1
			and diary_date between %s and %s""", (p, f.from_date, f.to_date))[0][0])
		base = {"project": p, "observed_on": ("between", (f"{f.from_date} 00:00:00", f"{f.to_date} 23:59:59"))}
		count = lambda **kw: frappe.db.count("Construct HSE Observation", {**base, **kw})
		lti, rec = count(lost_time=1), count(recordable=1)
		rows.append({"project": p, "man_hours": mh, "incidents": count(category="Incident"), "near_misses": count(category="Near Miss"),
		             "unsafe": count(category=("in", ("Unsafe Act", "Unsafe Condition"))), "good": count(category="Good Practice"),
		             "lti": lti, "lost_days": flt(frappe.db.sql("""select sum(lost_days) from `tabConstruct HSE Observation`
		             where project=%s and lost_time=1 and date(observed_on) between %s and %s""", (p, f.from_date, f.to_date))[0][0]),
		             "ltifr": maths.ltifr(lti, mh), "trir": maths.trir(rec, mh),
		             "open_actions": frappe.db.count("Construct HSE Observation", {"project": p, "status": ("!=", "Closed")})})
	rows = [r for r in rows if r["man_hours"] or r["incidents"] or r["near_misses"] or r["unsafe"]]
	cols = [{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Construct Project", "width": 150}] + [
		{"fieldname": k, "label": l, "fieldtype": t, "width": 100} for k, l, t in (
			("man_hours", _("Man-hours"), "Float"), ("incidents", _("Incidents"), "Int"), ("near_misses", _("Near Misses"), "Int"),
			("unsafe", _("Unsafe Acts/Cond."), "Int"), ("good", _("Good Practice"), "Int"), ("lti", _("LTI"), "Int"),
			("lost_days", _("Days Lost"), "Float"), ("ltifr", _("LTIFR"), "Float"), ("trir", _("TRIR"), "Float"),
			("open_actions", _("Open Actions"), "Int"))]
	return cols, rows
