"""Whitelisted endpoints for the Construct Cockpit, forms and portal."""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from neotec_construct.utils import common, maths
from neotec_construct.utils.costing import monthly_cost, monthly_earned


def _project(project: str):
	frappe.has_permission("Project", "read", project, throw=True)
	return common.project_row(project)


def _lines(p):
	return frappe.get_all("Construct BOQ Line", filters={"boq": p.boq},
	                      fields=["name", "amount", "budget_amount", "planned_start", "planned_end", "curve", "section_code",
	                              "material_budget", "labour_budget", "plant_budget", "subcontract_budget", "overhead_budget",
	                              "actual_cost", "pct_complete", "valued_amount"])


def _curve_input(p, lines, field):
	end = p.revised_completion_date or p.completion_date
	return [{"value": flt(l.get(field)), "start": getdate(l.planned_start or p.start_date),
	         "end": getdate(l.planned_end or end), "curve": l.curve} for l in lines]


def _monthly_increments(rows, key):
	out, prev = {}, 0.0
	for r in rows:
		out[r["month"]] = flt(r[key]) - prev
		prev = flt(r[key])
	return out


@frappe.whitelist()
def s_curve(project: str):
	p = _project(project)
	lines = _lines(p)
	start, end = getdate(p.start_date), getdate(p.revised_completion_date or p.completion_date)
	rows = maths.s_curve(_curve_input(p, lines, "budget_amount"), start, end, today=getdate(nowdate()),
	                     actual_by_month=monthly_cost(p.name), earned_by_month=monthly_earned(p.name))
	return [{**r, "month": str(r["month"])} for r in rows]


@frappe.whitelist()
def cashflow(project: str):
	p = _project(project)
	lines = _lines(p)
	start, end = getdate(p.start_date), getdate(p.revised_completion_date or p.completion_date)
	value = maths.s_curve(_curve_input(p, lines, "amount"), start, end)
	cost = maths.s_curve(_curve_input(p, lines, "budget_amount"), start, end)
	rows = maths.cashflow_forecast(_monthly_increments(value, "planned_cum"), _monthly_increments(cost, "planned_cum"),
	                               retention_pct=p.retention_pct, client_days=p.payment_days or 56,
	                               supplier_days=45, vat_pct=0)
	return [{**r, "month": str(r["month"])} for r in rows]


@frappe.whitelist()
def cockpit(project: str):
	p = _project(project)
	lines = _lines(p)
	by_type = {t: 0.0 for t in maths.COST_TYPES}
	for l in lines:
		for t in maths.COST_TYPES:
			by_type[t] += flt(l.get(f"{t.lower()}_budget"))
	actual_by_type = {r.t or "Untagged": flt(r.v) for r in frappe.db.sql("""
		select i.construct_cost_type t, sum(i.base_net_amount) v from `tabPurchase Invoice Item` i
		join `tabPurchase Invoice` pi on pi.name = i.parent
		where pi.docstatus = 1 and i.construct_boq_line in (select name from `tabConstruct BOQ Line` where boq=%s)
		group by i.construct_cost_type""", p.boq, as_dict=True)} if p.boq else {}
	today = getdate(nowdate())
	return {
		"project": {k: p.get(k) for k in (
			"name", "project_title", "project_title_ar", "stage", "customer", "currency", "start_date", "completion_date",
			"revised_completion_date", "extension_days", "original_value", "approved_variations", "pending_variations",
			"revised_value", "budget_cost", "planned_margin_pct", "pct_complete", "pct_planned", "spi", "cpi", "eac",
			"earned_value", "actual_cost", "committed_cost", "valued_to_date", "health_score", "health_band",
			"health_drivers", "last_refreshed", "latitude", "longitude")},
		"sections": frappe.db.sql("""select section_code, sum(amount) contract, sum(budget_amount) budget,
				sum(amount * pct_complete / 100) done, sum(actual_cost) actual from `tabConstruct BOQ Line`
				where boq=%s group by section_code order by section_code""", p.boq, as_dict=True) if p.boq else [],
		"budget_by_type": by_type,
		"actual_by_type": actual_by_type,
		"counts": {
			"open_rfis": frappe.db.count("Construct RFI", {"project": project, "status": "Open"}),
			"overdue_rfis": frappe.db.count("Construct RFI", {"project": project, "status": "Open", "required_by": ("<", today)}),
			"open_ncrs": frappe.db.count("Construct NCR", {"project": project, "status": ("in", ("Open", "Action Taken"))}),
			"open_snags": frappe.db.count("Construct Snag", {"project": project, "status": ("in", ("Open", "Fixed"))}),
			"open_hse": frappe.db.count("Construct HSE Observation", {"project": project, "status": ("!=", "Closed")}),
			"submittals_pending": frappe.db.count("Construct Submittal", {"project": project, "status": "Submitted"}),
			"procurement_risk": frappe.db.count("Construct Submittal", {"project": project, "procurement_risk": 1}),
			"draft_variations": frappe.db.count("Construct Variation", {"project": project, "docstatus": 0}),
		},
		"safety": safety_stats(project),
		"guarantees": frappe.get_all("Construct Guarantee", filters={"project": project, "status": ("in", ("Active", "Extended", "Reduced"))},
		                             fields=["name", "guarantee_type", "bank", "amount", "expiry_date", "days_to_expiry"],
		                             order_by="expiry_date asc", limit=6),
		"valuations": frappe.get_all("Construct Valuation", filters={"project": project, "docstatus": 1},
		                             fields=["name", "valuation_no", "period_to", "gross_this", "due_this", "status", "outstanding"],
		                             order_by="valuation_no desc", limit=6),
		"photos": frappe.db.sql("""select ph.image, ph.caption, d.diary_date from `tabConstruct Diary Photo` ph
				join `tabConstruct Site Diary` d on d.name = ph.parent where d.project=%s and d.docstatus=1
				order by d.diary_date desc, ph.idx limit 8""", project, as_dict=True),
		"diaries_last_14": frappe.db.sql("""select diary_date, sum(total_headcount) heads, sum(saudi_headcount) saudi,
				sum(man_hours) mh from `tabConstruct Site Diary` where project=%s and docstatus=1 and diary_date >= %s
				group by diary_date order by diary_date""", (project, add_days(today, -14)), as_dict=True),
	}


def safety_stats(project: str) -> dict:
	mh = flt(frappe.db.sql("select sum(man_hours) from `tabConstruct Site Diary` where project=%s and docstatus=1", project)[0][0])
	lti = frappe.db.count("Construct HSE Observation", {"project": project, "lost_time": 1})
	rec = frappe.db.count("Construct HSE Observation", {"project": project, "recordable": 1})
	last_lti = frappe.db.sql("select max(observed_on) from `tabConstruct HSE Observation` where project=%s and lost_time=1",
	                         project)[0][0]
	safe = flt(frappe.db.sql("""select sum(man_hours) from `tabConstruct Site Diary` where project=%s and docstatus=1
		and diary_date > %s""", (project, getdate(last_lti) if last_lti else "1900-01-01"))[0][0])
	return {"man_hours": mh, "lti": lti, "recordables": rec, "ltifr": maths.ltifr(lti, mh), "trir": maths.trir(rec, mh),
	        "safe_man_hours": safe}


@frappe.whitelist()
def import_boq_lines(boq: str, rows):
	from neotec_construct.construct_projects.doctype.construct_boq.construct_boq import import_lines
	rows = json.loads(rows) if isinstance(rows, str) else rows
	return import_lines(boq, rows)


@frappe.whitelist()
def active_projects():
	rows = frappe.get_list("Project", filters={"nc_is_construction": 1, "nc_stage": ("not in", ("Closed", "Cancelled"))},
	                       fields=["name", "project_name", "nc_stage", "nc_health_band"], order_by="modified desc", limit=200)
	return [{"name": r.name, "project_title": r.project_name, "stage": r.nc_stage, "health_band": r.nc_health_band} for r in rows]


@frappe.whitelist()
def retention_held(project: str, side: str, party: str, subcontract: str | None = None):
	frappe.has_permission("Project", "read", project, throw=True)
	from neotec_construct.utils.accounting import retention_balance
	return retention_balance(project, side, party, subcontract)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def boq_line_query(doctype, txt, searchfield, start, page_len, filters):
	"""BOQ lines of a construction Project (for cost tagging on purchase, stock and journal lines)."""
	project = (filters or {}).get("project")
	cond, params = "", {"txt": f"%{txt}%", "start": int(start), "len": int(page_len)}
	if project:
		cond = " and l.project = %(p)s"
		params["p"] = project
	else:
		cond = " and l.project in (select name from `tabProject` where nc_is_construction = 1 and ifnull(nc_stage, '') not in ('Closed', 'Cancelled'))"
	return frappe.db.sql(f"""select l.name, l.line_no, left(l.description, 80) from `tabConstruct BOQ Line` l
		where (l.name like %(txt)s or l.line_no like %(txt)s or l.description like %(txt)s) {cond}
		order by l.project, l.line_no limit %(start)s, %(len)s""", params)


# --------------------------------------------------------------------------- process map
STAGE_STEP = {"Tendering": 1, "Mobilising": 3, "Execution": 5, "Suspended": 5, "Substantial Completion": 11,
              "Defects Period": 12, "Closed": 13, "Cancelled": 0}


@frappe.whitelist()
def process_status(project: str):
	"""Live state of each process-map step for one project."""
	p = _project(project)
	count = frappe.db.count
	fmt = frappe.utils.format_date
	cur = p.currency

	def money(v):
		return frappe.utils.fmt_money(v or 0, currency=cur)

	boq = frappe.db.get_value("Construct BOQ", p.boq, ["status", "line_count", "contract_total"], as_dict=True) if p.boq else None
	diaries = frappe.db.sql("""select count(*), max(diary_date) from `tabConstruct Site Diary`
		where project=%s and docstatus=1""", project)[0]
	vals = frappe.db.sql("""select count(*), max(valuation_no), sum(case when docstatus=1 then 0 else 1 end)
		from `tabConstruct Valuation` where project=%s and docstatus<2""", project)[0]
	si_out = flt(frappe.db.sql("""select sum(si.outstanding_amount) from `tabSales Invoice` si
		join `tabConstruct Valuation` v on v.sales_invoice=si.name where v.project=%s and si.docstatus=1""", project)[0][0])
	subs = frappe.db.sql("""select count(*), sum(contract_value) from `tabConstruct Subcontract`
		where project=%s and docstatus=1""", project)[0]
	info = {
		"s1": f"{_(p.stage)} · {money(p.revised_value)}",
		"s2": (f"{boq.line_count or 0} " + _("lines") + f" · {_(boq.status)} · {money(boq.contract_total)}") if boq else _("No BOQ"),
		"s3": f"{count('Construct Guarantee', {'project': project})} " + _("guarantees") + " · "
		      + f"{count('Construct Plant Hire', {'project': project, 'docstatus': 1})} " + _("hires"),
		"s4": f"{subs[0] or 0} " + _("subcontracts") + f" · {money(subs[1])}",
		"s5": f"{diaries[0] or 0} " + _("diaries") + (" · " + _("last") + f" {fmt(diaries[1])}" if diaries[1] else ""),
		"s6": f"RFI {count('Construct RFI', {'project': project, 'status': 'Open'})} · NCR "
		      + f"{count('Construct NCR', {'project': project, 'status': ('in', ('Open', 'Action Taken'))})} · HSE "
		      + f"{count('Construct HSE Observation', {'project': project, 'status': ('!=', 'Closed')})} " + _("open"),
		"n2": f"{count('Construct Variation', {'project': project, 'docstatus': 1})} " + _("approved") + " · "
		      + f"{count('Construct Variation', {'project': project, 'docstatus': 0})} " + _("pending") + " · "
		      + f"+{p.extension_days or 0} " + _("days"),
		"s7": (f"#{vals[1]} · " if vals[1] else "") + f"{money(p.valued_to_date)} " + _("valued")
		      + (f" · {int(vals[2])} " + _("draft") if vals[2] else ""),
		"s8": _("Outstanding") + f" {money(si_out)}",
		"s9": f"{count('Construct Sub Valuation', {'project': project, 'docstatus': 1})} " + _("sub valuations"),
		"s10": (f"{_(p.health_band)} {round(flt(p.health_score))} · SPI {flt(p.spi):.2f} · CPI {flt(p.cpi):.2f}") if p.health_band else _("Refresh figures"),
		"s11": f"{count('Construct Snag', {'project': project, 'status': ('in', ('Open', 'Fixed'))})} " + _("open snags"),
		"s12": f"{count('Construct Retention Release', {'project': project, 'docstatus': 1})} " + _("releases"),
	}
	order = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "s12"]
	current = STAGE_STEP.get(p.stage, 1)
	if p.stage == "Tendering" and boq:
		current = 2
	steps = {}
	for i, sid in enumerate(order, start=1):
		if p.stage in ("Execution", "Suspended") and 5 <= i <= 10:
			state = "active"
		else:
			state = "done" if i < current else ("active" if i == current else "pending")
		steps[sid] = {"state": state, "info": info.get(sid, "")}
	steps["n2"] = {"state": "", "info": info["n2"]}
	return {"project": {"title": p.project_title, "stage": p.stage, "pct_complete": p.pct_complete, "pct_planned": p.pct_planned,
	                    "health_band": p.health_band, "health_score": p.health_score}, "steps": steps}
