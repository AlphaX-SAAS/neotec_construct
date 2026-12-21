# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt
"""Advance invoiced / recovered / outstanding and retention held / released / balance, per project and party,
matched to the documents and (for retention with VAT on invoice) to the General Ledger."""

import frappe
from frappe import _
from frappe.utils import flt

from neotec_construct.utils import accounting, common, maths


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = {}
	if f.company:
		cond["company"] = f.company
	if f.project:
		cond["name"] = f.project
	projects = common.construction_projects(cond, fields=("name", "project_title", "customer", "currency", "advance_amount"))
	rows = []
	for p in projects:
		if f.side in (None, "", "Client"):
			rows.append(_client_row(p))
		if f.side in (None, "", "Subcontractor"):
			rows += _sub_rows(p)
	return _columns(), [r for r in rows if r]


def _last(doctype, field, value):
	rows = frappe.db.sql(f"""select advance_cum, retention_cum from `tab{doctype}` where `{field}`=%s and docstatus=1
		order by period_to desc, valuation_no desc limit 1""", value, as_dict=True)
	return rows[0] if rows else frappe._dict(advance_cum=0, retention_cum=0)


def _released(project, side, subcontract=None):
	cond, params = "project=%s and side=%s and docstatus=1", [project, side]
	if subcontract:
		cond += " and subcontract=%s"
		params.append(subcontract)
	return flt(frappe.db.sql(f"select sum(release_amount) from `tabConstruct Retention Release` where {cond}", params)[0][0])


def _gl(account, party_type, party, project, sign):
	if not account:
		return None
	return maths.r2(sign * flt(frappe.db.sql("""select sum(debit-credit) from `tabGL Entry` where is_cancelled=0 and account=%s
		and party_type=%s and party=%s and project=%s""", (account, party_type, party, project))[0][0]))


def _client_row(p):
	timing = accounting.retention_timing(p.name)
	last = _last("Construct Valuation", "project", p.name)
	invoiced = flt(frappe.db.sql("""select sum(net_total) from `tabSales Invoice` where project=%s and construct_purpose='Advance'
		and docstatus=1""", p.name)[0][0])
	credited = abs(flt(frappe.db.sql("""select sum(net_total) from `tabSales Invoice` where project=%s
		and construct_purpose='Advance Recovery' and docstatus=1""", p.name)[0][0]))
	released = _released(p.name, "Client")
	balance = maths.r2(flt(last.retention_cum) - released)
	gl = _gl(common.setting("retention_receivable_account"), "Customer", p.customer, p.name, 1) if timing == accounting.ON_INVOICE else None
	if not any((invoiced, last.advance_cum, last.retention_cum, released)):
		return None
	return {"project": p.name, "project_title": p.project_title, "side": _("Client"), "party_type": "Customer", "party": p.customer,
	        "advance_agreed": flt(p.advance_amount), "advance_invoiced": invoiced, "advance_recovered": flt(last.advance_cum),
	        "advance_credited": credited, "advance_balance": maths.r2(max(invoiced, flt(p.advance_amount)) - flt(last.advance_cum)),
	        "retention_timing": timing, "retention_held": flt(last.retention_cum), "retention_released": released,
	        "retention_balance": balance, "gl_balance": gl, "gl_difference": maths.r2(gl - balance) if gl is not None else None,
	        "currency": p.currency}


def _sub_rows(p):
	out = []
	timing = accounting.retention_timing(p.name)
	for sc in frappe.get_all("Construct Subcontract", filters={"project": p.name, "docstatus": 1},
	                         fields=["name", "supplier", "advance_amount", "currency"]):
		last = _last("Construct Sub Valuation", "subcontract", sc.name)
		invoiced = flt(frappe.db.sql("""select sum(net_total) from `tabPurchase Invoice` where construct_subcontract=%s
			and construct_purpose='Advance' and docstatus=1""", sc.name)[0][0])
		credited = abs(flt(frappe.db.sql("""select sum(net_total) from `tabPurchase Invoice` where construct_subcontract=%s
			and construct_purpose='Advance Recovery' and docstatus=1""", sc.name)[0][0]))
		released = _released(p.name, "Subcontractor", sc.name)
		balance = maths.r2(flt(last.retention_cum) - released)
		if not any((invoiced, flt(sc.advance_amount), last.retention_cum)):
			continue
		out.append({"project": p.name, "project_title": p.project_title, "side": _("Subcontractor"), "party_type": "Supplier",
		            "party": sc.supplier, "subcontract": sc.name, "advance_agreed": flt(sc.advance_amount), "advance_invoiced": invoiced,
		            "advance_recovered": flt(last.advance_cum), "advance_credited": credited,
		            "advance_balance": maths.r2(max(invoiced, flt(sc.advance_amount)) - flt(last.advance_cum)),
		            "retention_timing": timing, "retention_held": flt(last.retention_cum), "retention_released": released,
		            "retention_balance": balance, "currency": sc.currency or p.currency})
	# subcontract retention in the GL is per supplier, so compare once per supplier
	by_supplier = {}
	for r in out:
		by_supplier.setdefault(r["party"], []).append(r)
	for supplier, rows in by_supplier.items():
		if timing == accounting.ON_INVOICE:
			gl = _gl(common.setting("retention_payable_account"), "Supplier", supplier, p.name, -1)
			total = sum(r["retention_balance"] for r in rows)
			rows[-1]["gl_balance"] = gl
			rows[-1]["gl_difference"] = maths.r2(gl - total) if gl is not None else None
	return out


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 125}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 120},
		{"fieldname": "project_title", "label": _("Title"), "fieldtype": "Data", "width": 170},
		{"fieldname": "side", "label": _("Side"), "fieldtype": "Data", "width": 100},
		{"fieldname": "party_type", "label": _("Party Type"), "fieldtype": "Data", "hidden": 1},
		{"fieldname": "party", "label": _("Party"), "fieldtype": "Dynamic Link", "options": "party_type", "width": 160},
		{"fieldname": "subcontract", "label": _("Subcontract"), "fieldtype": "Link", "options": "Construct Subcontract", "width": 120},
		{"fieldname": "advance_agreed", "label": _("Advance Agreed"), **cur},
		{"fieldname": "advance_invoiced", "label": _("Advance Invoiced"), **cur},
		{"fieldname": "advance_recovered", "label": _("Advance Recovered"), **cur},
		{"fieldname": "advance_credited", "label": _("Recovery Credit/Debit Notes"), **cur},
		{"fieldname": "advance_balance", "label": _("Advance Outstanding"), **cur},
		{"fieldname": "retention_timing", "label": _("Retention VAT"), "fieldtype": "Data", "width": 95},
		{"fieldname": "retention_held", "label": _("Retention Held"), **cur},
		{"fieldname": "retention_released", "label": _("Retention Released"), **cur},
		{"fieldname": "retention_balance", "label": _("Retention Balance"), **cur},
		{"fieldname": "gl_balance", "label": _("GL Balance"), **cur},
		{"fieldname": "gl_difference", "label": _("Difference to GL"), **cur},
	]
