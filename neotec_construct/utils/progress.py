"""Site progress -> BOQ lines, and diary usage -> plant hires."""

from __future__ import annotations

import frappe
from frappe.utils import date_diff, flt, getdate, nowdate

from neotec_construct.utils import maths


def executed_totals(lines: list[str], exclude_diary: str | None = None) -> dict:
	if not lines:
		return {}
	cond, params = "", {"lines": tuple(set(lines))}
	if exclude_diary:
		cond, params["ex"] = " and d.name != %(ex)s", exclude_diary
	rows = frappe.db.sql(f"""
		select p.boq_line, sum(p.qty_today) qty
		from `tabConstruct Diary Progress` p join `tabConstruct Site Diary` d on d.name = p.parent
		where d.docstatus = 1 and p.boq_line in %(lines)s {cond}
		group by p.boq_line""", params, as_dict=True)
	return {r.boq_line: flt(r.qty) for r in rows}


def refresh_lines(lines: list[str]):
	"""Write executed qty / % complete / earned value onto BOQ lines (no document save)."""
	lines = [l for l in set(lines or []) if l]
	if not lines:
		return
	done = executed_totals(lines)
	for row in frappe.get_all("Construct BOQ Line", filters={"name": ("in", lines)},
	                          fields=["name", "qty", "budget_amount"]):
		executed = done.get(row.name, 0.0)
		pct = round(maths.percent(executed, row.qty, 100), 2) if flt(row.qty) else 0
		frappe.db.set_value("Construct BOQ Line", row.name, {
			"executed_qty": executed, "pct_complete": pct,
			"earned_value": maths.r2(flt(row.budget_amount) * pct / 100),
		}, update_modified=False)


def refresh_plant(hires: list[str]):
	hires = [h for h in set(hires or []) if h]
	for name in hires:
		h = frappe.db.get_value("Construct Plant Hire", name,
		                        ["on_hire_date", "off_hire_date", "hours_per_day", "basis", "rate", "min_hours_per_day"],
		                        as_dict=True)
		if not h:
			continue
		u = frappe.db.sql("""
			select sum(p.worked_hours) w, sum(p.idle_hours) i, sum(p.breakdown_hours) b, sum(p.fuel_litres) f,
				max(d.diary_date) last_used
			from `tabConstruct Diary Plant` p join `tabConstruct Site Diary` d on d.name = p.parent
			where d.docstatus = 1 and p.plant_hire = %s""", name, as_dict=True)[0]
		end = getdate(h.off_hire_date) if h.off_hire_date else getdate(nowdate())
		days = max(date_diff(end, h.on_hire_date) + 1, 0)
		util = maths.percent(u.w, days * (flt(h.hours_per_day) or 8), 100)
		frappe.db.set_value("Construct Plant Hire", name, {
			"days_on_hire": days, "hours_worked": flt(u.w), "idle_hours": flt(u.i), "breakdown_hours": flt(u.b),
			"fuel_litres": flt(u.f), "last_used_on": u.last_used, "utilisation_pct": round(util, 2),
		}, update_modified=False)


def hours_in_period(hire: str, start, end) -> float:
	return flt(frappe.db.sql("""
		select sum(p.worked_hours) from `tabConstruct Diary Plant` p
		join `tabConstruct Site Diary` d on d.name = p.parent
		where d.docstatus = 1 and p.plant_hire = %s and d.diary_date between %s and %s""", (hire, start, end))[0][0])
