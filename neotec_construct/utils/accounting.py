"""Valuations -> ERPNext invoices and journals, and the hooks that keep them in step.

Client valuation  -> Sales Invoice (gross this period, VAT from the template)
                  -> on invoice submit: Journal Entry moving retention to Retention Receivable
                     and booking delay damages / other deductions against the invoice.
Subcontract valn. -> Purchase Invoice (one row per BOQ line, tagged as Subcontract cost)
                  -> on invoice submit: Journal Entry moving retention to Retention Payable and
                     recovering NCR backcharges / other deductions.

Advance recovery has two modes (Construct Settings > Advance Handling):
* "Allocate Advance Payments": advances received/paid as Payment Entries are allocated on the invoice.
* "Deduct on Invoice": a negative line on the advance account reduces the invoice and its VAT base
  (prepayment adjustment, the usual KSA tax-invoice practice).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate

from neotec_construct.utils import common, maths

DEDUCT_MODE = "Deduct on Invoice"


def advance_mode() -> str:
	return common.setting("advance_mode", "Allocate Advance Payments")


def vat_base(gross_this, advance_this) -> float:
	return maths.r2(flt(gross_this) - (flt(advance_this) if advance_mode() == DEDUCT_MODE else 0))


def _apply_taxes(doc, master_doctype, template):
	if not template:
		return
	from erpnext.controllers.accounts_controller import get_taxes_and_charges
	doc.taxes_and_charges = template
	doc.set("taxes", [])
	for row in get_taxes_and_charges(master_doctype, template) or []:
		doc.append("taxes", row)


def _cap_advances(doc, cap):
	"""Allocate advance payments, at most ``cap`` in total."""
	try:
		doc.set_advances()
	except Exception:
		frappe.log_error(title="Neotec Construct: could not fetch advances")
		return
	left = flt(cap)
	for row in doc.get("advances") or []:
		row.allocated_amount = min(flt(row.allocated_amount or row.advance_amount), max(left, 0))
		left -= flt(row.allocated_amount)
	doc.set("advances", [r for r in doc.get("advances") or [] if flt(r.allocated_amount) > 0])


def _finish(doc):
	doc.set_missing_values()
	doc.calculate_taxes_and_totals()
	doc.insert()
	if cint(common.setting("auto_submit_invoices")):
		doc.submit()
	return doc


# =========================================================================== client side
def make_client_invoice(val):
	project = common.project_row(val.project, ["company", "customer", "erp_project", "cost_center", "payment_days", "currency"])
	item = common.require_setting("works_item", "Works Item")
	if flt(val.gross_this) <= 0:
		frappe.msgprint(_("Gross value this period is not positive; no sales invoice was raised. Issue a credit note if needed."),
		                indicator="orange")
		return None
	si = frappe.new_doc("Sales Invoice")
	si.customer = project.customer
	si.company = project.company
	si.set_posting_time = 1
	si.posting_date = val.valuation_date
	si.due_date = add_days(val.valuation_date, cint(project.payment_days) or 30)
	si.currency = project.currency or si.currency
	si.project = project.erp_project
	si.construct_valuation = val.name
	si.remarks = _("Valuation {0} for {1}, period to {2}").format(val.valuation_no, val.project_title, val.period_to)
	common_row = {"item_code": item, "qty": 1, "project": project.erp_project, "cost_center": project.cost_center}

	sections = {}
	for r in val.lines:
		sections[r.section_code] = sections.get(r.section_code, 0.0) + flt(r.period_amount)
	mos_this = maths.r2(flt(val.gross_this) - sum(sections.values()))
	if any(v < 0 for v in sections.values()):
		si.append("items", {**common_row, "rate": maths.r2(sum(sections.values())),
		                    "description": _("Works valued this period (valuation {0})").format(val.valuation_no)})
	else:
		titles = {s.section_code: s.section_title for s in frappe.get_all(
			"Construct BOQ Section", filters={"parent": frappe.db.get_value("Construct Project", val.project, "boq")},
			fields=["section_code", "section_title"])}
		for code, amount in sorted(sections.items(), key=lambda kv: maths.line_sort_key(kv[0])):
			if maths.r2(amount):
				si.append("items", {**common_row, "rate": maths.r2(amount),
				                    "description": f"{code} {titles.get(code, '')} - " + _("valuation {0}").format(val.valuation_no)})
	if mos_this:
		si.append("items", {**common_row, "rate": mos_this, "description": _("Materials on site (movement)")})

	if flt(val.advance_this):
		if advance_mode() == DEDUCT_MODE:
			adv_item = common.require_setting("advance_item", "Advance Recovery Item")
			si.append("items", {**common_row, "item_code": adv_item, "rate": -flt(val.advance_this),
			                    "income_account": common.require_setting("customer_advance_account", "Customer Advance Account"),
			                    "description": _("Recovery of advance payment")})
		else:
			_cap_advances(si, val.advance_this)
	_apply_taxes(si, "Sales Taxes and Charges Template", common.setting("sales_taxes_template"))
	return _finish(si).name


def post_client_adjustments(val_name: str, si):
	"""Retention + deductions journal once the sales invoice is submitted."""
	val = frappe.get_doc("Construct Valuation", val_name)
	if val.retention_entry and frappe.db.get_value("Journal Entry", val.retention_entry, "docstatus") == 1:
		return val.retention_entry
	rows = []
	debtors = si.debit_to
	project = frappe.db.get_value("Construct Project", val.project, ["erp_project", "cost_center"], as_dict=True)
	party = {"party_type": "Customer", "party": si.customer}
	ref = {"reference_type": "Sales Invoice", "reference_name": si.name}
	tag = {"project": project.erp_project, "cost_center": project.cost_center}
	ret = flt(val.retention_this)
	if ret:
		acc = common.require_setting("retention_receivable_account", "Retention Receivable Account")
		rows.append({"account": acc, **party, **tag, "debit_in_account_currency": max(ret, 0), "credit_in_account_currency": max(-ret, 0)})
		rows.append({"account": debtors, **party, **ref, **tag, "credit_in_account_currency": max(ret, 0), "debit_in_account_currency": max(-ret, 0)})
	ded = flt(val.deductions_this)
	if ded:
		acc = common.require_setting("ld_account", "Delay Damages Expense Account")
		rows.append({"account": acc, **tag, "debit_in_account_currency": max(ded, 0), "credit_in_account_currency": max(-ded, 0)})
		rows.append({"account": debtors, **party, **ref, **tag, "credit_in_account_currency": max(ded, 0), "debit_in_account_currency": max(-ded, 0)})
	if not rows:
		return None
	je = _journal(si.company, si.posting_date, rows,
	              _("Retention and deductions on valuation {0} ({1})").format(val.valuation_no, val.name), "Construct Valuation", val.name)
	val.db_set("retention_entry", je.name)
	return je.name


# =========================================================================== subcontract side
def make_subcontract_invoice(sv):
	sc = frappe.db.get_value("Construct Subcontract", sv.subcontract, ["project", "supplier", "payment_days", "title", "currency"], as_dict=True)
	project = common.project_row(sc.project, ["company", "erp_project", "cost_center"])
	item = common.require_setting("subcontract_item", "Subcontract Item")
	if flt(sv.gross_this) <= 0:
		frappe.msgprint(_("Gross value this period is not positive; no purchase invoice was raised."), indicator="orange")
		return None
	pi = frappe.new_doc("Purchase Invoice")
	pi.supplier = sc.supplier
	pi.company = project.company
	pi.set_posting_time = 1
	pi.posting_date = sv.valuation_date
	pi.bill_date = sv.period_to
	pi.due_date = add_days(sv.valuation_date, cint(sc.payment_days) or 30)
	pi.currency = sc.currency or pi.currency
	pi.project = project.erp_project
	pi.construct_sub_valuation = sv.name
	pi.remarks = _("Subcontract valuation {0} - {1}").format(sv.valuation_no, sc.title)
	base = {"item_code": item, "qty": 1, "project": project.erp_project, "cost_center": project.cost_center,
	        "construct_cost_type": "Subcontract"}
	negative = any(flt(r.period_amount) < 0 for r in sv.lines)
	if negative:
		pi.append("items", {**base, "rate": maths.r2(sum(flt(r.period_amount) for r in sv.lines)),
		                    "description": _("Subcontract works this period")})
	else:
		for r in sv.lines:
			if maths.r2(r.period_amount):
				pi.append("items", {**base, "rate": maths.r2(r.period_amount), "construct_boq_line": r.boq_line,
				                    "description": f"{r.line_no} {r.description or ''} ({r.period_qty} {r.uom or ''})"[:1000]})
	if flt(sv.advance_this):
		if advance_mode() == DEDUCT_MODE:
			adv_item = common.require_setting("advance_item", "Advance Recovery Item")
			pi.append("items", {**base, "item_code": adv_item, "rate": -flt(sv.advance_this),
			                    "expense_account": common.require_setting("supplier_advance_account", "Supplier Advance Account"),
			                    "description": _("Recovery of advance paid")})
		else:
			_cap_advances(pi, sv.advance_this)
	_apply_taxes(pi, "Purchase Taxes and Charges Template", common.setting("purchase_taxes_template"))
	return _finish(pi).name


def post_subcontract_adjustments(sv_name: str, pi):
	sv = frappe.get_doc("Construct Sub Valuation", sv_name)
	if sv.retention_entry and frappe.db.get_value("Journal Entry", sv.retention_entry, "docstatus") == 1:
		return sv.retention_entry
	project = frappe.db.get_value("Construct Project", sv.project, ["erp_project", "cost_center"], as_dict=True)
	party = {"party_type": "Supplier", "party": pi.supplier}
	ref = {"reference_type": "Purchase Invoice", "reference_name": pi.name}
	tag = {"project": project.erp_project, "cost_center": project.cost_center}
	creditors, rows = pi.credit_to, []
	ret = flt(sv.retention_this)
	if ret:
		acc = common.require_setting("retention_payable_account", "Retention Payable Account")
		rows.append({"account": creditors, **party, **ref, **tag, "debit_in_account_currency": max(ret, 0), "credit_in_account_currency": max(-ret, 0)})
		rows.append({"account": acc, **party, **tag, "credit_in_account_currency": max(ret, 0), "debit_in_account_currency": max(-ret, 0)})
	ded = flt(sv.deductions_this)
	if ded:
		acc = common.require_setting("backcharge_account", "Backcharge Recovery Account")
		rows.append({"account": creditors, **party, **ref, **tag, "debit_in_account_currency": max(ded, 0), "credit_in_account_currency": max(-ded, 0)})
		rows.append({"account": acc, **tag, "credit_in_account_currency": max(ded, 0), "debit_in_account_currency": max(-ded, 0)})
	if not rows:
		return None
	je = _journal(pi.company, pi.posting_date, rows,
	              _("Retention and deductions on subcontract valuation {0}").format(sv.name), "Construct Sub Valuation", sv.name)
	sv.db_set("retention_entry", je.name)
	return je.name


# =========================================================================== retention balances & release
def retention_balance(project: str, side: str, party: str) -> float:
	erp_project = frappe.db.get_value("Construct Project", project, "erp_project")
	if side == "Client":
		account = common.require_setting("retention_receivable_account", "Retention Receivable Account")
		party_type, sign = "Customer", 1
	else:
		account = common.require_setting("retention_payable_account", "Retention Payable Account")
		party_type, sign = "Supplier", -1
	value = frappe.db.sql("""select sum(debit - credit) from `tabGL Entry`
		where is_cancelled = 0 and account = %s and party_type = %s and party = %s and project = %s""",
	                      (account, party_type, party, erp_project))[0][0]
	return maths.r2(sign * flt(value))


def post_retention_release(rr):
	project = frappe.db.get_value("Construct Project", rr.project, ["erp_project", "cost_center", "company"], as_dict=True)
	tag = {"project": project.erp_project, "cost_center": project.cost_center}
	amt = flt(rr.release_amount)
	if rr.side == "Client":
		party = {"party_type": "Customer", "party": rr.customer}
		debtors = frappe.get_cached_value("Company", project.company, "default_receivable_account")
		acc = common.require_setting("retention_receivable_account", "Retention Receivable Account")
		rows = [{"account": debtors, **party, **tag, "debit_in_account_currency": amt},
		        {"account": acc, **party, **tag, "credit_in_account_currency": amt}]
	else:
		party = {"party_type": "Supplier", "party": rr.supplier}
		creditors = frappe.get_cached_value("Company", project.company, "default_payable_account")
		acc = common.require_setting("retention_payable_account", "Retention Payable Account")
		rows = [{"account": acc, **party, **tag, "debit_in_account_currency": amt},
		        {"account": creditors, **party, **tag, "credit_in_account_currency": amt}]
	je = _journal(project.company, rr.posting_date, rows,
	              _("Retention release {0} ({1})").format(rr.name, _(rr.release_stage)), "Construct Retention Release", rr.name,
	              submit=True)
	return je.name


def _journal(company, posting_date, rows, remark, src_doctype, src_name, submit=True):
	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = posting_date or nowdate()
	je.user_remark = remark
	je.construct_source_doctype = src_doctype
	je.construct_source_name = src_name
	for r in rows:
		je.append("accounts", r)
	je.flags.ignore_permissions = True
	je.insert()
	if submit:
		je.submit()
	return je


# =========================================================================== status sync
def refresh_valuation_status(doctype: str, name: str):
	inv_field = "sales_invoice" if doctype == "Construct Valuation" else "purchase_invoice"
	inv_type = "Sales Invoice" if doctype == "Construct Valuation" else "Purchase Invoice"
	v = frappe.db.get_value(doctype, name, [inv_field, "docstatus", "total_payable"], as_dict=True)
	if not v or v.docstatus != 1:
		return
	status, outstanding = "Certified", 0.0
	if v.get(inv_field):
		inv = frappe.db.get_value(inv_type, v.get(inv_field), ["docstatus", "outstanding_amount", "grand_total"], as_dict=True)
		if inv and inv.docstatus == 1:
			outstanding = flt(inv.outstanding_amount)
			status = "Paid" if outstanding <= 0.01 else ("Partly Paid" if outstanding < flt(v.total_payable) - 0.01 else "Invoiced")
		elif inv and inv.docstatus == 0:
			outstanding = flt(inv.grand_total)
	frappe.db.set_value(doctype, name, {"status": status, "outstanding": maths.r2(outstanding)}, update_modified=False)


# =========================================================================== doc_events
def _source(doc):
	if doc.doctype == "Sales Invoice":
		return "Construct Valuation", doc.get("construct_valuation")
	if doc.doctype == "Purchase Invoice":
		return "Construct Sub Valuation", doc.get("construct_sub_valuation")
	return None, None


def on_invoice_submit(doc, method=None):
	dt, name = _source(doc)
	if not name:
		return
	if dt == "Construct Valuation":
		post_client_adjustments(name, doc)
	else:
		post_subcontract_adjustments(name, doc)
	refresh_valuation_status(dt, name)


def before_invoice_cancel(doc, method=None):
	dt, name = _source(doc)
	if not name:
		return
	je = frappe.db.get_value(dt, name, "retention_entry")
	if je and frappe.db.get_value("Journal Entry", je, "docstatus") == 1:
		j = frappe.get_doc("Journal Entry", je)
		j.flags.ignore_permissions = True
		j.flags.from_construct = True
		j.cancel()
		frappe.db.set_value(dt, name, "retention_entry", None, update_modified=False)


def on_invoice_cancel(doc, method=None):
	dt, name = _source(doc)
	if name:
		frappe.db.set_value(dt, name, {"status": "Certified", "outstanding": 0}, update_modified=False)
	if doc.doctype == "Purchase Invoice" and doc.get("construct_plant_hire"):
		from neotec_construct.site_management.doctype.construct_plant_hire.construct_plant_hire import release_billing
		release_billing(doc.name)


def on_invoice_trash(doc, method=None):
	dt, name = _source(doc)
	if name and frappe.db.exists(dt, name):
		field = "sales_invoice" if dt == "Construct Valuation" else "purchase_invoice"
		if frappe.db.get_value(dt, name, "docstatus") == 1 and not frappe.flags.in_construct_cancel:
			frappe.throw(_("This invoice belongs to {0} {1}; cancel that first.").format(_(dt), name))
		frappe.db.set_value(dt, name, field, None, update_modified=False)
	if doc.doctype == "Purchase Invoice" and doc.get("construct_plant_hire"):
		from neotec_construct.site_management.doctype.construct_plant_hire.construct_plant_hire import release_billing
		release_billing(doc.name)


def before_journal_cancel(doc, method=None):
	if doc.get("construct_source_name") and not doc.flags.from_construct and \
			doc.construct_source_doctype in ("Construct Valuation", "Construct Sub Valuation"):
		frappe.throw(_("This entry is managed by {0} {1}; cancel its invoice instead.").format(
			_(doc.construct_source_doctype), doc.construct_source_name))


def on_payment_change(doc, method=None):
	for ref in doc.get("references") or []:
		if ref.reference_doctype == "Sales Invoice":
			name = frappe.db.get_value("Sales Invoice", ref.reference_name, "construct_valuation")
			if name:
				refresh_valuation_status("Construct Valuation", name)
		elif ref.reference_doctype == "Purchase Invoice":
			name = frappe.db.get_value("Purchase Invoice", ref.reference_name, "construct_sub_valuation")
			if name:
				refresh_valuation_status("Construct Sub Valuation", name)


def cancel_or_drop_invoice(doctype: str, name: str | None):
	"""Valuation cancelled: delete a draft invoice; refuse if the invoice is submitted."""
	if not name or not frappe.db.exists(doctype, name):
		return
	status = frappe.db.get_value(doctype, name, "docstatus")
	if status == 1:
		frappe.throw(_("{0} {1} is submitted. Cancel it first (its retention entry is reversed automatically).").format(_(doctype), name))
	if status == 0:
		frappe.flags.in_construct_cancel = True
		try:
			frappe.delete_doc(doctype, name, ignore_permissions=True)
		finally:
			frappe.flags.in_construct_cancel = False
