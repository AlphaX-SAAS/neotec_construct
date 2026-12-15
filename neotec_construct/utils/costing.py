"""Actual cost, commitments, earned value and health for projects and BOQ lines."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate

from neotec_construct.utils import common, maths

ACTIVE_STAGES = ("Mobilising", "Execution", "Suspended", "Substantial Completion", "Defects Period")


def _sum_by_line(sql, params):
	return {r[0]: flt(r[1]) for r in frappe.db.sql(sql, params)}


def line_actuals(lines: list[str]) -> dict:
	if not lines:
		return {}
	p = {"lines": tuple(lines)}
	out = {}

	def add(d):
		for k, v in d.items():
			out[k] = out.get(k, 0.0) + v

	add(_sum_by_line("""select i.construct_boq_line, sum(i.base_net_amount) from `tabPurchase Invoice Item` i
		join `tabPurchase Invoice` pi on pi.name = i.parent
		where pi.docstatus = 1 and i.construct_boq_line in %(lines)s group by i.construct_boq_line""", p))
	add(_sum_by_line("""select d.construct_boq_line, sum(d.basic_amount) from `tabStock Entry Detail` d
		join `tabStock Entry` se on se.name = d.parent
		where se.docstatus = 1 and ifnull(d.s_warehouse, '') != '' and ifnull(d.t_warehouse, '') = ''
			and d.construct_boq_line in %(lines)s group by d.construct_boq_line""", p))
	add(_sum_by_line("""select a.construct_boq_line, sum(a.debit - a.credit) from `tabJournal Entry Account` a
		join `tabJournal Entry` je on je.name = a.parent
		where je.docstatus = 1 and a.construct_boq_line in %(lines)s group by a.construct_boq_line""", p))
	if cint(common.setting("include_diary_labour_cost")):
		add(_sum_by_line("""select l.boq_line, sum(l.cost) from `tabConstruct Diary Labour` l
			join `tabConstruct Site Diary` d on d.name = l.parent
			where d.docstatus = 1 and l.employer = 'Own' and l.boq_line in %(lines)s group by l.boq_line""", p))
	return out


def line_commitments(lines: list[str]) -> dict:
	if not lines:
		return {}
	p = {"lines": tuple(lines)}
	out = _sum_by_line("""select i.construct_boq_line,
			sum(greatest(i.base_net_amount - ifnull(i.billed_amt, 0) * ifnull(po.conversion_rate, 1), 0))
		from `tabPurchase Order Item` i join `tabPurchase Order` po on po.name = i.parent
		where po.docstatus = 1 and po.status not in ('Closed', 'Completed') and i.construct_boq_line in %(lines)s
		group by i.construct_boq_line""", p)
	for k, v in _sum_by_line("""select l.boq_line, sum(greatest(l.qty - ifnull(l.valued_qty, 0), 0) * l.rate)
			from `tabConstruct Subcontract Line` l join `tabConstruct Subcontract` s on s.name = l.parent
			where s.docstatus = 1 and s.status = 'Active' and l.boq_line in %(lines)s group by l.boq_line""", p).items():
		out[k] = out.get(k, 0.0) + v
	return out


def forecast(budget, actual, committed, pct):
	exposure = flt(actual) + flt(committed)
	if flt(pct) > 0:
		return maths.r2(max(flt(actual) / (flt(pct) / 100), exposure))
	return maths.r2(max(flt(budget), exposure))


def refresh_lines(boq: str):
	lines = frappe.get_all("Construct BOQ Line", filters={"boq": boq}, fields=["name", "budget_amount", "pct_complete"])
	names = [l.name for l in lines]
	actual, committed = line_actuals(names), line_commitments(names)
	stamp = now_datetime()
	for l in lines:
		a, c = maths.r2(actual.get(l.name)), maths.r2(committed.get(l.name))
		fc = forecast(l.budget_amount, a, c, l.pct_complete)
		frappe.db.set_value("Construct BOQ Line", l.name, {
			"actual_cost": a, "committed_cost": c, "forecast_cost": fc,
			"cost_variance": maths.r2(flt(l.budget_amount) - fc), "cost_refreshed_on": stamp,
		}, update_modified=False)


def project_gl_cost(erp_project: str, upto=None) -> float:
	if not erp_project:
		return 0.0
	cond = " and g.posting_date <= %(upto)s" if upto else ""
	return flt(frappe.db.sql(f"""select sum(g.debit - g.credit) from `tabGL Entry` g
		join `tabAccount` a on a.name = g.account
		where g.is_cancelled = 0 and a.root_type = 'Expense' and g.project = %(p)s {cond}""",
	                         {"p": erp_project, "upto": upto})[0][0])


def planned_value(project, on=None) -> float:
	on = getdate(on or nowdate())
	total = 0.0
	for l in frappe.get_all("Construct BOQ Line", filters={"boq": project.boq},
	                        fields=["budget_amount", "planned_start", "planned_end", "curve"]):
		f = maths.planned_fraction(getdate(l.planned_start or project.start_date),
		                           getdate(l.planned_end or project.revised_completion_date or project.completion_date), on)
		if l.curve == "S":
			f = maths.s_weight(f)
		total += flt(l.budget_amount) * f
	return maths.r2(total)


def health_inputs(project) -> maths.HealthInputs:
	today = getdate(nowdate())
	alert_days = cint(common.setting("guarantee_alert_days", 30))
	last_diary = frappe.db.sql("select max(diary_date) from `tabConstruct Site Diary` where project=%s and docstatus=1",
	                           project.name)[0][0]
	gap = 0
	if project.stage == "Execution":
		since = getdate(last_diary) if last_diary else getdate(project.start_date)
		weekend = common.weekend_days()
		d = since
		while d < today and gap < 30:
			d = add_days(d, 1)
			if getdate(d).weekday() not in weekend and getdate(d) < today:
				gap += 1
	return maths.HealthInputs(
		spi=flt(project.spi) or 1.0,
		cpi=flt(project.cpi) or 1.0,
		overdue_rfis=frappe.db.count("Construct RFI", {"project": project.name, "status": "Open", "required_by": ("<", today)}),
		open_ncrs=frappe.db.count("Construct NCR", {"project": project.name, "status": ("in", ("Open", "Action Taken"))}),
		expiring_guarantees=frappe.db.count("Construct Guarantee", {"project": project.name, "status": ("in", ("Active", "Extended", "Reduced")),
		                                    "expiry_date": ("<=", add_days(today, alert_days))}),
		lti_last_30=frappe.db.count("Construct HSE Observation", {"project": project.name, "lost_time": 1,
		                            "observed_on": (">=", add_days(today, -30))}),
		days_without_diary=gap,
		pending_variation_pct=maths.percent(project.pending_variations, common.contract_value(project)),
	)


def refresh_project(name: str):
	project = frappe.get_doc("Construct Project", name)
	if not project.boq:
		return
	refresh_lines(project.boq)
	agg = frappe.db.sql("""select sum(budget_amount) bac, sum(earned_value) ev, sum(committed_cost) committed,
			sum(actual_cost) tagged from `tabConstruct BOQ Line` where boq=%s""", project.boq, as_dict=True)[0]
	gl = project_gl_cost(project.erp_project)
	ac = max(gl, flt(agg.tagged))
	pv = planned_value(project)
	evm = maths.earned_value(agg.bac, pv, agg.ev, ac)
	values = {
		"earned_value": evm["ev"], "actual_cost": maths.r2(ac), "committed_cost": maths.r2(agg.committed),
		"spi": evm["spi"], "cpi": evm["cpi"], "eac": evm["eac"],
		"pct_complete": round(maths.percent(agg.ev, agg.bac, 100), 2) if flt(agg.bac) else 0,
		"pct_planned": round(maths.percent(pv, agg.bac, 100), 2) if flt(agg.bac) else 0,
		"last_refreshed": now_datetime(),
	}
	project.update(values)
	h = maths.health_score(health_inputs(project))
	values.update({"health_score": h["score"], "health_band": h["band"], "health_drivers": "\n".join(h["drivers"])})
	frappe.db.set_value("Construct Project", name, values, update_modified=False)
	if project.erp_project and frappe.db.exists("Project", project.erp_project):
		frappe.db.set_value("Project", project.erp_project, "percent_complete", values["pct_complete"], update_modified=False)
	return values


def refresh_all_active():
	for name in frappe.get_all("Construct Project", filters={"stage": ("in", ACTIVE_STAGES)}, pluck="name"):
		try:
			refresh_project(name)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Neotec Construct: refresh failed for {name}")


def monthly_cost(erp_project: str) -> dict:
	"""Expense posted per month-end (for S-curves)."""
	out = {}
	if not erp_project:
		return out
	for r in frappe.db.sql("""select last_day(g.posting_date) m, sum(g.debit - g.credit) v from `tabGL Entry` g
		join `tabAccount` a on a.name = g.account
		where g.is_cancelled = 0 and a.root_type = 'Expense' and g.project = %s group by m""", erp_project, as_dict=True):
		out[getdate(r.m)] = flt(r.v)
	return out


def monthly_earned(project: str) -> dict:
	"""Value of progress recorded per month-end, at budget rates (earned value increments)."""
	out = {}
	for r in frappe.db.sql("""select last_day(d.diary_date) m, sum(p.qty_today * l.budget_rate) v
		from `tabConstruct Diary Progress` p join `tabConstruct Site Diary` d on d.name = p.parent
		join `tabConstruct BOQ Line` l on l.name = p.boq_line
		where d.docstatus = 1 and d.project = %s group by m""", project, as_dict=True):
		out[getdate(r.m)] = flt(r.v)
	return out
