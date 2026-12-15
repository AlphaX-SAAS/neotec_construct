# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def execute(filters=None):
	from neotec_construct.utils import common
	f = frappe._dict(filters or {})
	rec = common.setting("retention_receivable_account")
	pay = common.setting("retention_payable_account")
	if not rec and not pay:
		frappe.throw(_("Set the retention accounts in Construct Settings."))
	cond, params = "", {"accounts": tuple(a for a in (rec, pay) if a)}
	if f.project:
		cond = " and g.project = %(erp)s"
		params["erp"] = frappe.db.get_value("Construct Project", f.project, "erp_project")
	data = frappe.db.sql(f"""select g.project erp_project, g.account, g.party_type, g.party, sum(g.debit) debit, sum(g.credit) credit,
			sum(g.debit - g.credit) balance, g.account_currency currency
		from `tabGL Entry` g where g.is_cancelled = 0 and g.account in %(accounts)s {cond}
		group by g.project, g.account, g.party_type, g.party having abs(sum(g.debit - g.credit)) > 0.005""", params, as_dict=True)
	names = {r.erp_project for r in data if r.erp_project}
	cp = {r.erp_project: r for r in frappe.get_all("Construct Project", filters={"erp_project": ("in", list(names) or [""])},
	                                                 fields=["name", "project_title", "erp_project", "stage", "defects_end_date"])}
	rows = []
	for r in data:
		p = cp.get(r.erp_project) or frappe._dict()
		side = _("Held by client") if r.account == rec else _("Held from subcontractor")
		rows.append({"project": p.get("name"), "project_title": p.get("project_title"), "stage": p.get("stage"),
		             "defects_end_date": p.get("defects_end_date"), "side": side, "party_type": r.party_type, "party": r.party,
		             "booked": r.debit if r.account == rec else r.credit, "released": r.credit if r.account == rec else r.debit,
		             "balance": abs(r.balance), "currency": r.currency})
	cols = [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Construct Project", "width": 140},
		{"fieldname": "project_title", "label": _("Title"), "fieldtype": "Data", "width": 180},
		{"fieldname": "stage", "label": _("Stage"), "fieldtype": "Data", "width": 120},
		{"fieldname": "side", "label": _("Retention"), "fieldtype": "Data", "width": 160},
		{"fieldname": "party_type", "label": _("Party Type"), "fieldtype": "Data", "hidden": 1},
		{"fieldname": "party", "label": _("Party"), "fieldtype": "Dynamic Link", "options": "party_type", "width": 160},
		{"fieldname": "booked", "label": _("Retained"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "released", "label": _("Released"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "balance", "label": _("Balance"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "defects_end_date", "label": _("Defects Period Ends"), "fieldtype": "Date", "width": 120},
	]
	return cols, rows
