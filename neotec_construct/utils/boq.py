"""BOQ roll-ups and project contract value bookkeeping."""

from __future__ import annotations

import frappe
from frappe.utils import flt, now_datetime

from neotec_construct.utils import maths


def rollup_boq(boq: str):
	"""Recompute section and BOQ totals, and the project's contract/budget figures."""
	if not boq or not frappe.db.exists("Construct BOQ", boq):
		return
	rows = frappe.db.sql(
		"""select section_code, source, sum(amount) amount, sum(budget_amount) budget, count(*) n
		from `tabConstruct BOQ Line` where boq=%s group by section_code, source""", boq, as_dict=True)
	by_section, contract, budget, original, n = {}, 0.0, 0.0, 0.0, 0
	for r in rows:
		s = by_section.setdefault(r.section_code, [0.0, 0.0])
		s[0] += flt(r.amount)
		s[1] += flt(r.budget)
		contract += flt(r.amount)
		budget += flt(r.budget)
		n += r.n
	original = flt(frappe.db.sql(
		"""select sum(original_qty * rate) from `tabConstruct BOQ Line`
		where boq=%s and source='Original'""", boq)[0][0])

	for sec in frappe.get_all("Construct BOQ Section", filters={"parent": boq, "parenttype": "Construct BOQ"},
	                          fields=["name", "section_code"]):
		c, b = by_section.get(sec.section_code, (0.0, 0.0))
		frappe.db.set_value("Construct BOQ Section", sec.name, {"contract_amount": maths.r2(c), "budget_amount": maths.r2(b)},
		                    update_modified=False)
	margin = contract - budget
	frappe.db.set_value("Construct BOQ", boq, {
		"contract_total": maths.r2(contract), "budget_total": maths.r2(budget),
		"margin_total": maths.r2(margin), "margin_pct": round(maths.percent(margin, contract), 2),
		"line_count": n,
	}, update_modified=False)

	project = frappe.db.get_value("Construct BOQ", boq, "project")
	if not project:
		return
	approved = flt(frappe.db.get_value("Construct Project", project, "approved_variations"))
	orig = maths.r2(original)
	revised = maths.r2(orig + approved)
	frappe.db.set_value("Construct Project", project, {
		"original_value": orig,
		"revised_value": revised,
		"budget_cost": maths.r2(budget),
		"planned_margin_pct": round(maths.percent(revised - budget, revised), 2) if revised else 0,
	}, update_modified=False)


def project_variation_totals(project: str):
	approved = flt(frappe.db.sql(
		"select sum(value_change) from `tabConstruct Variation` where project=%s and docstatus=1", project)[0][0])
	pending = flt(frappe.db.sql(
		"""select sum(value_change) from `tabConstruct Variation`
		where project=%s and docstatus=0 and client_status in ('Draft','Submitted to Client')""", project)[0][0])
	frappe.db.set_value("Construct Project", project, {
		"approved_variations": maths.r2(approved), "pending_variations": maths.r2(pending),
		"last_refreshed": now_datetime(),
	}, update_modified=False)
	boq = frappe.db.get_value("Construct Project", project, "boq")
	if boq:
		rollup_boq(boq)
