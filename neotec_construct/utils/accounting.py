"""Valuations -> ERPNext invoices, credit notes and journals (ZATCA-compatible).

CLIENT SIDE (Sales Invoices are what your ZATCA app reports/clears)
  Advance          Advance Tax Invoice  Dr Debtors / Cr Customer Advances (liability) + VAT      [project button]
  Valuation        Tax Invoice          gross this period (or net of retention when VAT on release) + VAT
  Retention        On Invoice:  JE  Dr Retention Receivable (client) / Cr Debtors (against the invoice)
                   On Release:  JE  Dr Unbilled Retention / Cr Contract Revenue; at release a Retention Tax Invoice
  Advance recovery Credit Note against the Advance Tax Invoice (VAT reversed) + set-off JE to the valuation invoice
                   (or, in "Allocate" mode, advance Payment Entries allocated on the invoice)
  Delay damages    JE Dr Delay Damages / Cr Debtors (outside VAT)  -or-  Credit Note against the valuation invoice
  Reversal         Credit Note for the whole invoice (+ debit notes reinstating recovered advance); never a cancel

SUBCONTRACT SIDE (purchase documents; the subcontractor's own invoices are reported by them)
  Advance          Purchase Invoice for the subcontractor's advance tax invoice -> Advances to Subcontractors
  Valuation        Purchase Invoice per BOQ line (net of retention when VAT on release)
  Retention        On Invoice: JE Dr Creditors / Cr Retention Payable;  On Release: JE Dr Cost / Cr Unbilled Retention Payable
  Advance recovery Debit Note (purchase return) against the advance invoice + set-off JE
  Backcharges      JE Dr Creditors / Cr Backcharge Recovery  -or-  Tax Invoice to the subcontractor (linked Customer) + set-off JE

No standard tax invoice ever carries a negative line.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate

from neotec_construct.utils import common, maths, zatca

ZATCA_MODE, ALLOCATE_MODE = "Advance Tax Invoice (ZATCA)", "Allocate Advance Payments"
ON_INVOICE, ON_RELEASE = "On Invoice", "On Release"
CN_TREATMENT, TAX_INVOICE_TREATMENT = "Credit Note (reduces VAT)", "Tax Invoice to Subcontractor"


# =========================================================================== settings
def advance_mode() -> str:
	mode = common.setting("advance_mode", ZATCA_MODE)
	return ZATCA_MODE if mode in (ZATCA_MODE, "Deduct on Invoice") else ALLOCATE_MODE


def retention_timing(project: str) -> str:
	return common.project_value(project, "retention_vat_timing") or common.setting("retention_vat_timing", ON_INVOICE) or ON_INVOICE


def ld_by_credit_note() -> bool:
	return common.setting("ld_treatment") == CN_TREATMENT


def backcharge_by_invoice() -> bool:
	return common.setting("backcharge_treatment") == TAX_INVOICE_TREATMENT


def template_rate(doctype: str, template: str | None) -> float:
	if not template:
		return 0.0
	child = "Sales Taxes and Charges" if doctype == "Sales Taxes and Charges Template" else "Purchase Taxes and Charges"
	return flt(frappe.db.sql(f"""select sum(rate) from `tab{child}` where parent=%s and parenttype=%s
		and charge_type='On Net Total'""", (template, doctype))[0][0])


def client_vat_base(val) -> float:
	return maths.period_vat_base(val.gross_this, val.retention_this, val.advance_this, val.ld_this,
	                             val.retention_timing == ON_RELEASE, advance_mode() == ZATCA_MODE, ld_by_credit_note())


def sub_vat_base(sv) -> float:
	return maths.period_vat_base(sv.gross_this, sv.retention_this, sv.advance_this, 0,
	                             sv.retention_timing == ON_RELEASE, advance_mode() == ZATCA_MODE, False)


# =========================================================================== document helpers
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


def _finish(doc, ready=True):
	if doc.doctype == "Sales Invoice":
		zatca.no_negative_lines(doc)
	doc.set_missing_values()
	doc.calculate_taxes_and_totals()
	doc.flags.ignore_permissions = True
	doc.insert()
	zatca.safe_submit(doc, ready=ready)
	return doc


def _header(doctype, party_field, party, company, posting_date, project, purpose, payment_days=None, currency=None):
	doc = frappe.new_doc(doctype)
	doc.set(party_field, party)
	doc.company = company
	doc.set_posting_time = 1
	doc.posting_date = posting_date or nowdate()
	if payment_days is not None:
		doc.due_date = add_days(doc.posting_date, cint(payment_days) or 30)
	if currency:
		doc.currency = currency
	doc.project = project
	doc.construct_purpose = purpose
	return doc


def _scaled(rows: list[dict], total: float) -> list[dict]:
	"""Scale positive line amounts to ``total`` (VAT on release invoices net of retention); last line absorbs rounding."""
	gross = sum(flt(r["rate"]) for r in rows)
	if not gross or maths.r2(gross) == maths.r2(total):
		return rows
	out, running = [], 0.0
	for i, r in enumerate(rows):
		amt = maths.r2(total - running) if i == len(rows) - 1 else maths.r2(flt(r["rate"]) * total / gross)
		running += amt
		out.append({**r, "rate": amt})
	return [r for r in out if r["rate"]]


def _set_own_outstanding(doc, value: int):
	if doc.meta.has_field("update_outstanding_for_self"):
		doc.update_outstanding_for_self = value


def _cn_reference(cn):
	"""Where a credit/debit note's balance sits: on itself, or on the invoice it returns against."""
	if cint(cn.get("update_outstanding_for_self")) or not cn.get("return_against"):
		return cn.doctype, cn.name
	return cn.doctype, cn.return_against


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


def _dr_cr(amount):
	return {"debit_in_account_currency": max(amount, 0), "credit_in_account_currency": max(-amount, 0)}


def _cr_dr(amount):
	return {"credit_in_account_currency": max(amount, 0), "debit_in_account_currency": max(-amount, 0)}


def _cancel_je(name):
	if name and frappe.db.get_value("Journal Entry", name, "docstatus") == 1:
		je = frappe.get_doc("Journal Entry", name)
		je.flags.ignore_permissions = True
		je.flags.from_construct = True
		je.cancel()


# =========================================================================== advance tax invoices
def advance_invoices(project: str, customer: str) -> list:
	return frappe.get_all("Sales Invoice", filters={"project": project, "customer": customer, "construct_purpose": "Advance",
	                                                "docstatus": 1, "is_return": 0}, fields=["name", "net_total", "posting_date"],
	                      order_by="posting_date asc, creation asc")


def _returned_qty(doctype, invoice) -> float:
	"""Advance invoices carry qty = amount at rate 1, so returned qty is the amount already recovered (drafts reserved)."""
	return flt(frappe.db.sql(f"""select sum(abs(i.qty)) from `tab{doctype} Item` i join `tab{doctype}` d on d.name=i.parent
		where d.return_against=%s and d.is_return=1 and d.docstatus < 2""", invoice)[0][0])


@frappe.whitelist()
def make_advance_invoice(project: str, amount: float | None = None, posting_date: str | None = None):
	"""Advance Tax Invoice to the client (VAT charged on the advance)."""
	frappe.only_for(("Construct Manager", "Quantity Surveyor", "Accounts Manager", "Accounts User", "System Manager"))
	p = common.project_row(project, ["company", "customer", "advance_amount", "advance_invoiced", "payment_days", "currency",
	                                 "cost_center", "contract_ref", "project_title"])
	amount = maths.r2(flt(amount) or (flt(p.advance_amount) - flt(p.advance_invoiced)))
	if amount <= 0:
		frappe.throw(_("Nothing left to invoice: the advance on this project is fully invoiced."))
	zatca.issue_date_ok(posting_date or nowdate())
	ready = zatca.check_before_invoice(p.company, p.customer, _("advance invoice"))
	si = _header("Sales Invoice", "customer", p.customer, p.company, posting_date, project, "Advance", 0, p.currency)
	si.due_date = si.posting_date
	si.remarks = _("Advance payment for {0}{1}").format(p.project_title, f" ({p.contract_ref})" if p.contract_ref else "")
	si.append("items", {
		"item_code": common.require_setting("advance_item", "Advance Item"), "qty": amount, "rate": 1,
		"income_account": common.require_setting("customer_advance_account", "Customer Advance Account"),
		"description": _("Advance payment as per contract {0} - {1}").format(p.contract_ref or "", p.project_title),
		"project": project, "cost_center": p.cost_center})
	_apply_taxes(si, "Sales Taxes and Charges Template", common.setting("sales_taxes_template"))
	return _finish(si, ready).name


def refresh_advance_invoiced(project: str):
	value = flt(frappe.db.sql("""select sum(net_total) from `tabSales Invoice` where project=%s and construct_purpose='Advance'
		and docstatus=1""", project)[0][0])
	common.set_project(project, {"advance_invoiced": maths.r2(value)})


def _recovery_notes(doctype, party_field, party, company, project, posting_date, amount, advances, purpose_src, src_name,
                    advance_account_field, template_doctype, template, reason, extra=None):
	"""Credit notes (sales) / debit notes (purchase) returning ``amount`` of the advance invoices, oldest first."""
	notes, left = [], maths.r2(amount)
	for adv in advances:
		if left <= 0:
			break
		available = maths.r2(flt(adv.net_total) - _returned_qty(doctype, adv.name))
		take = min(available, left)
		if take <= 0:
			continue
		orig = frappe.get_all(f"{doctype} Item", filters={"parent": adv.name}, fields=["name", "item_code", "uom", advance_account_field,
		                      "cost_center"], limit=1)[0]
		doc = _header(doctype, party_field, party, company, posting_date, project, "Advance Recovery")
		doc.is_return = 1
		doc.return_against = adv.name
		_set_own_outstanding(doc, 1)
		doc.set(purpose_src, src_name)
		row = {"item_code": orig.item_code, "qty": -take, "rate": 1, "uom": orig.uom, advance_account_field: orig.get(advance_account_field),
		       "project": project, "cost_center": orig.cost_center,
		       "description": _("Recovery of advance against invoice {0}").format(adv.name)}
		row["sales_invoice_item" if doctype == "Sales Invoice" else "purchase_invoice_item"] = orig.name
		doc.append("items", row)
		_apply_taxes(doc, template_doctype, template)
		if doctype == "Sales Invoice":
			zatca.set_reason(doc, reason)
		else:
			doc.remarks = reason
		if extra:
			extra(doc)
		notes.append(_finish(doc).name)
		left = maths.r2(left - take)
	return notes, left


# =========================================================================== client valuation
def make_client_invoice(val):
	p = common.project_row(val.project, ["company", "customer", "cost_center", "payment_days", "currency", "boq"])
	item = common.require_setting("works_item", "Works Item")
	net = maths.r2(flt(val.gross_this) - (flt(val.retention_this) if val.retention_timing == ON_RELEASE else 0))
	if net <= 0:
		frappe.msgprint(_("Nothing to invoice this period (value is not positive). Issue a credit note if a correction is needed."),
		                indicator="orange")
		return None
	zatca.issue_date_ok(val.valuation_date)
	ready = zatca.check_before_invoice(p.company, p.customer, _("valuation {0}").format(val.valuation_no))
	si = _header("Sales Invoice", "customer", p.customer, p.company, val.valuation_date, val.project, "Works Valuation",
	             p.payment_days, p.currency)
	si.construct_valuation = val.name
	si.remarks = _("Valuation {0} for {1}, period to {2}").format(val.valuation_no, val.project_title, val.period_to)
	base = {"item_code": item, "qty": 1, "project": val.project, "cost_center": p.cost_center}

	sections = {}
	for r in val.lines:
		sections[r.section_code] = sections.get(r.section_code, 0.0) + flt(r.period_amount)
	mos = maths.r2(flt(val.gross_this) - sum(sections.values()))
	rows = []
	if any(v < 0 for v in sections.values()) or mos < 0:
		rows.append({**base, "rate": maths.r2(val.gross_this), "description": _("Works valued this period (valuation {0})").format(val.valuation_no)})
	else:
		titles = {s.section_code: s.section_title for s in frappe.get_all(
			"Construct BOQ Section", filters={"parent": p.boq}, fields=["section_code", "section_title"])}
		for code, amount in sorted(sections.items(), key=lambda kv: maths.line_sort_key(kv[0])):
			if maths.r2(amount):
				rows.append({**base, "rate": maths.r2(amount), "description": f"{code} {titles.get(code, '')} - " + _("valuation {0}").format(val.valuation_no)})
		if mos:
			rows.append({**base, "rate": mos, "description": _("Materials on site (movement)")})
	if val.retention_timing == ON_RELEASE:
		rows = _scaled(rows, net)
		for r in rows:
			r["description"] += " " + _("(net of {0}% retention, invoiced on release)").format(flt(common.project_value(val.project, "retention_pct")))
	for r in rows:
		si.append("items", r)
	if flt(val.advance_this) and advance_mode() == ALLOCATE_MODE:
		_cap_advances(si, val.advance_this)
	_apply_taxes(si, "Sales Taxes and Charges Template", common.setting("sales_taxes_template"))
	return _finish(si, ready).name


def after_works_invoice(val_name: str, si):
	"""Valuation invoice submitted (cleared): retention, deductions, advance recovery, delay damages."""
	val = frappe.get_doc("Construct Valuation", val_name)
	if not val.retention_entry or frappe.db.get_value("Journal Entry", val.retention_entry, "docstatus") != 1:
		je = _client_journal(val, si)
		if je:
			val.db_set("retention_entry", je)
	if advance_mode() == ZATCA_MODE and flt(val.advance_this) > 0 and not frappe.db.exists(
			"Sales Invoice", {"construct_valuation": val.name, "construct_purpose": "Advance Recovery", "docstatus": ("<", 2)}):
		notes, short = _recovery_notes(
			"Sales Invoice", "customer", si.customer, si.company, si.posting_date, val.project, val.advance_this,
			advance_invoices(val.project, si.customer), "construct_valuation", val.name, "income_account",
			"Sales Taxes and Charges Template", common.setting("sales_taxes_template"),
			_("Recovery of advance payment - valuation {0}").format(val.valuation_no))
		if notes:
			val.db_set("advance_credit_note", notes[0])
		if short > 0:
			frappe.msgprint(_("{0} of advance recovery has no Advance Tax Invoice to credit. Raise the advance invoice from the "
			                  "Project, then create the recovery credit note.").format(frappe.utils.fmt_money(short, currency=si.currency)),
			                indicator="orange", title=_("Advance Recovery"))
	if ld_by_credit_note() and flt(val.ld_this) > 0 and not val.ld_credit_note:
		val.db_set("ld_credit_note", _ld_credit_note(val, si))
	try_reconcile_client(val.name)


def _client_journal(val, si):
	p = common.project_row(val.project, ["cost_center"])
	party = {"party_type": "Customer", "party": si.customer}
	ref = {"reference_type": "Sales Invoice", "reference_name": si.name}
	tag = {"project": val.project, "cost_center": p.cost_center}
	rows, debtors = [], si.debit_to
	ret = flt(val.retention_this)
	if ret and val.retention_timing == ON_RELEASE:
		revenue = si.items[0].income_account
		rows += [{"account": common.require_setting("unbilled_retention_account", "Unbilled Retention Receivable"), **tag, **_dr_cr(ret)},
		         {"account": revenue, **tag, **_cr_dr(ret)}]
	elif ret:
		rows += [{"account": common.require_setting("retention_receivable_account", "Retention Receivable Account"), **party, **tag, **_dr_cr(ret)},
		         {"account": debtors, **party, **ref, **tag, **_cr_dr(ret)}]
	ded = flt(val.deductions_this) - (flt(val.ld_this) if ld_by_credit_note() else 0)
	if maths.r2(ded):
		rows += [{"account": common.require_setting("ld_account", "Delay Damages Expense Account"), **tag, **_dr_cr(ded)},
		         {"account": debtors, **party, **ref, **tag, **_cr_dr(ded)}]
	if not rows:
		return None
	return _journal(si.company, si.posting_date, rows, _("Retention and deductions on valuation {0} ({1})").format(
		val.valuation_no, val.name), "Construct Valuation", val.name).name


def _ld_credit_note(val, si):
	"""Delay damages as a reduction of consideration: credit note against the valuation invoice."""
	left = maths.r2(val.ld_this)
	cn = _header("Sales Invoice", "customer", si.customer, si.company, si.posting_date, val.project, "Delay Damages")
	cn.is_return, cn.return_against, cn.construct_valuation = 1, si.name, val.name
	_set_own_outstanding(cn, 0)
	for row in sorted(si.items, key=lambda r: -flt(r.rate)):
		if left <= 0:
			break
		take = min(left, flt(row.rate))
		cn.append("items", {"item_code": row.item_code, "qty": -1, "rate": take, "income_account": row.income_account,
		                    "sales_invoice_item": row.name, "project": val.project, "cost_center": row.cost_center,
		                    "description": _("Delay damages ({0} days) - valuation {1}").format(val.days_late, val.valuation_no)})
		left = maths.r2(left - take)
	_apply_taxes(cn, "Sales Taxes and Charges Template", common.setting("sales_taxes_template"))
	zatca.set_reason(cn, _("Delay damages deducted under the contract - valuation {0}").format(val.valuation_no))
	return _finish(cn).name


def try_reconcile_client(val_name: str):
	"""Set advance-recovery credit notes off against the valuation invoice once everything is submitted."""
	val = frappe.get_doc("Construct Valuation", val_name)
	if not val.sales_invoice or frappe.db.get_value("Sales Invoice", val.sales_invoice, "docstatus") != 1:
		return
	if val.reconciliation_entry and frappe.db.get_value("Journal Entry", val.reconciliation_entry, "docstatus") == 1:
		return
	notes = frappe.get_all("Sales Invoice", filters={"construct_valuation": val.name, "construct_purpose": "Advance Recovery",
	                       "docstatus": ("<", 2)}, fields=["name", "docstatus"])
	if not notes or any(n.docstatus == 0 for n in notes):
		return
	si = frappe.get_doc("Sales Invoice", val.sales_invoice)
	p = common.project_row(val.project, ["cost_center"])
	tag, party, rows = {"project": val.project, "cost_center": p.cost_center}, {"party_type": "Customer", "party": si.customer}, []
	for n in notes:
		cn = frappe.get_doc("Sales Invoice", n.name)
		amount = abs(flt(cn.grand_total))
		ref_type, ref_name = _cn_reference(cn)
		rows += [{"account": cn.debit_to, **party, **tag, "reference_type": ref_type, "reference_name": ref_name, **_dr_cr(amount)},
		         {"account": si.debit_to, **party, **tag, "reference_type": "Sales Invoice", "reference_name": si.name, **_cr_dr(amount)}]
	je = _journal(si.company, si.posting_date, rows, _("Advance recovery set-off - valuation {0}").format(val.valuation_no),
	              "Construct Valuation", val.name)
	val.db_set("reconciliation_entry", je.name)
	refresh_valuation_status("Construct Valuation", val.name)


@frappe.whitelist()
def make_reversal(valuation: str):
	"""ZATCA does not allow cancelling a cleared invoice: reverse the valuation with credit/debit notes."""
	val = frappe.get_doc("Construct Valuation", valuation)
	val.check_permission("cancel")
	if not val.sales_invoice or frappe.db.get_value("Sales Invoice", val.sales_invoice, "docstatus") != 1:
		frappe.throw(_("The valuation invoice is not submitted; cancel the valuation directly."))
	from erpnext.controllers.sales_and_purchase_return import make_return_doc
	made = []
	cn = make_return_doc("Sales Invoice", val.sales_invoice)
	cn.construct_purpose, cn.construct_valuation = "Reversal", val.name
	_set_own_outstanding(cn, 0)
	zatca.set_reason(cn, _("Cancellation of valuation {0}").format(val.valuation_no))
	cn.flags.ignore_permissions = True
	cn.insert()
	made.append(cn.name)
	val.db_set("reversal_credit_note", cn.name)
	for note in frappe.get_all("Sales Invoice", filters={"construct_valuation": val.name, "construct_purpose": "Advance Recovery",
	                                                    "docstatus": 1}, fields=["name"]):
		orig = frappe.get_doc("Sales Invoice", note.name)
		dn = frappe.copy_doc(orig)
		dn.is_return, dn.is_debit_note, dn.return_against = 0, 1, orig.return_against
		dn.construct_purpose = "Reversal"
		for row in dn.items:
			row.qty = abs(row.qty)
			if row.meta.has_field("sales_invoice_item"):
				row.sales_invoice_item = None
		zatca.set_reason(dn, _("Reinstatement of advance recovered on cancelled valuation {0}").format(val.valuation_no))
		dn.flags.ignore_permissions = True
		dn.insert()
		made.append(dn.name)
	if val.ld_credit_note and frappe.db.get_value("Sales Invoice", val.ld_credit_note, "docstatus") == 1:
		frappe.msgprint(_("Delay damages credit note {0} stays as issued; reissue it on the corrected valuation if needed.").format(
			val.ld_credit_note), indicator="blue")
	return made


# =========================================================================== subcontract side
def subcontract_advance_invoices(subcontract: str) -> list:
	return frappe.get_all("Purchase Invoice", filters={"construct_subcontract": subcontract, "construct_purpose": "Advance",
	                                                   "docstatus": 1, "is_return": 0}, fields=["name", "net_total", "posting_date"],
	                      order_by="posting_date asc, creation asc")


@frappe.whitelist()
def make_subcontract_advance_invoice(subcontract: str, amount: float | None = None, bill_no: str | None = None,
                                     bill_date: str | None = None):
	"""Record the subcontractor's advance tax invoice (input VAT) against Advances to Subcontractors."""
	frappe.only_for(("Construct Manager", "Quantity Surveyor", "Accounts Manager", "Accounts User", "System Manager"))
	sc = frappe.get_doc("Construct Subcontract", subcontract)
	p = common.project_row(sc.project, ["company", "cost_center"])
	invoiced = sum(flt(r.net_total) for r in subcontract_advance_invoices(subcontract))
	amount = maths.r2(flt(amount) or (flt(sc.advance_amount) - invoiced))
	if amount <= 0:
		frappe.throw(_("Set the advance amount on the subcontract first."))
	pi = _header("Purchase Invoice", "supplier", sc.supplier, p.company, bill_date or nowdate(), sc.project, "Advance", 0, sc.currency)
	pi.construct_subcontract = sc.name
	pi.bill_no, pi.bill_date = bill_no, bill_date
	pi.append("items", {"item_code": common.require_setting("advance_item", "Advance Item"), "qty": amount, "rate": 1,
	                    "expense_account": common.require_setting("supplier_advance_account", "Supplier Advance Account"),
	                    "description": _("Advance payment - {0}").format(sc.title), "project": sc.project, "cost_center": p.cost_center})
	_apply_taxes(pi, "Purchase Taxes and Charges Template", common.setting("purchase_taxes_template"))
	pi.set_missing_values()
	pi.calculate_taxes_and_totals()
	pi.flags.ignore_permissions = True
	pi.insert()  # always a draft: enter the subcontractor's bill number and date, then submit
	sc.db_set("advance_invoice", pi.name)
	return pi.name


def make_subcontract_invoice(sv):
	sc = frappe.db.get_value("Construct Subcontract", sv.subcontract, ["project", "supplier", "payment_days", "title", "currency"], as_dict=True)
	p = common.project_row(sc.project, ["company", "cost_center"])
	item = common.require_setting("subcontract_item", "Subcontract Item")
	net = maths.r2(flt(sv.gross_this) - (flt(sv.retention_this) if sv.retention_timing == ON_RELEASE else 0))
	if net <= 0:
		frappe.msgprint(_("Nothing to bill this period; no purchase invoice was raised."), indicator="orange")
		return None
	pi = _header("Purchase Invoice", "supplier", sc.supplier, p.company, sv.valuation_date, sc.project, "Works Valuation",
	             sc.payment_days, sc.currency)
	pi.bill_date = sv.period_to
	pi.construct_sub_valuation = sv.name
	pi.construct_subcontract = sv.subcontract
	pi.remarks = _("Subcontract valuation {0} - {1}").format(sv.valuation_no, sc.title)
	base = {"item_code": item, "qty": 1, "project": sc.project, "cost_center": p.cost_center, "construct_cost_type": "Subcontract"}
	if any(flt(r.period_amount) < 0 for r in sv.lines):
		rows = [{**base, "rate": maths.r2(sv.gross_this), "description": _("Subcontract works this period")}]
	else:
		rows = [{**base, "rate": maths.r2(r.period_amount), "construct_boq_line": r.boq_line,
		         "description": f"{r.line_no} {r.description or ''} ({r.period_qty} {r.uom or ''})"[:1000]}
		        for r in sv.lines if maths.r2(r.period_amount)]
	if sv.retention_timing == ON_RELEASE:
		rows = _scaled(rows, net)
	for r in rows:
		pi.append("items", r)
	if flt(sv.advance_this) and advance_mode() == ALLOCATE_MODE:
		_cap_advances(pi, sv.advance_this)
	_apply_taxes(pi, "Purchase Taxes and Charges Template", common.setting("purchase_taxes_template"))
	return _finish(pi).name


def after_sub_invoice(sv_name: str, pi):
	sv = frappe.get_doc("Construct Sub Valuation", sv_name)
	if not sv.retention_entry or frappe.db.get_value("Journal Entry", sv.retention_entry, "docstatus") != 1:
		je = _sub_journal(sv, pi)
		if je:
			sv.db_set("retention_entry", je)
	if advance_mode() == ZATCA_MODE and flt(sv.advance_this) > 0 and not frappe.db.exists(
			"Purchase Invoice", {"construct_sub_valuation": sv.name, "construct_purpose": "Advance Recovery", "docstatus": ("<", 2)}):
		notes, short = _recovery_notes(
			"Purchase Invoice", "supplier", pi.supplier, pi.company, pi.posting_date, sv.project, sv.advance_this,
			subcontract_advance_invoices(sv.subcontract), "construct_sub_valuation", sv.name, "expense_account",
			"Purchase Taxes and Charges Template", common.setting("purchase_taxes_template"),
			_("Recovery of advance - subcontract valuation {0}").format(sv.name),
			extra=lambda d: d.set("construct_subcontract", sv.subcontract))
		if notes:
			sv.db_set("advance_debit_note", notes[0])
		if short > 0:
			frappe.msgprint(_("{0} of advance recovery has no advance invoice from the subcontractor to return against.").format(
				frappe.utils.fmt_money(short, currency=pi.currency)), indicator="orange")
	if backcharge_by_invoice() and flt(sv.backcharge_this) > 0 and not sv.backcharge_invoice:
		sv.db_set("backcharge_invoice", _backcharge_invoice(sv, pi))
	try_reconcile_sub(sv.name)


def _sub_journal(sv, pi):
	p = common.project_row(sv.project, ["cost_center"])
	party = {"party_type": "Supplier", "party": pi.supplier}
	ref = {"reference_type": "Purchase Invoice", "reference_name": pi.name}
	tag, creditors, rows = {"project": sv.project, "cost_center": p.cost_center}, pi.credit_to, []
	ret = flt(sv.retention_this)
	if ret and sv.retention_timing == ON_RELEASE:
		rows += [{"account": pi.items[0].expense_account, **tag, **_dr_cr(ret)},
		         {"account": common.require_setting("unbilled_retention_payable_account", "Unbilled Retention Payable"), **tag, **_cr_dr(ret)}]
	elif ret:
		rows += [{"account": creditors, **party, **ref, **tag, **_dr_cr(ret)},
		         {"account": common.require_setting("retention_payable_account", "Retention Payable Account"), **party, **tag, **_cr_dr(ret)}]
	ded = flt(sv.deductions_this) - (flt(sv.backcharge_this) if backcharge_by_invoice() else 0)
	if maths.r2(ded):
		rows += [{"account": creditors, **party, **ref, **tag, **_dr_cr(ded)},
		         {"account": common.require_setting("backcharge_account", "Backcharge Recovery Account"), **tag, **_cr_dr(ded)}]
	if not rows:
		return None
	return _journal(pi.company, pi.posting_date, rows, _("Retention and deductions on subcontract valuation {0}").format(sv.name),
	                "Construct Sub Valuation", sv.name).name


def customer_for_supplier(supplier: str) -> str:
	"""Customer linked to a subcontractor (ERPNext Party Link), created on first use."""
	link = frappe.db.get_value("Party Link", {"primary_role": "Supplier", "primary_party": supplier, "secondary_role": "Customer"},
	                           "secondary_party") or frappe.db.get_value(
		"Party Link", {"primary_role": "Customer", "secondary_role": "Supplier", "secondary_party": supplier}, "primary_party")
	if link:
		return link
	s = frappe.db.get_value("Supplier", supplier, ["supplier_name", "tax_id"], as_dict=True)
	customer = frappe.db.get_value("Customer", {"customer_name": s.supplier_name})
	if not customer:
		c = frappe.get_doc({"doctype": "Customer", "customer_name": s.supplier_name, "customer_type": "Company", "tax_id": s.tax_id,
		                    "customer_group": frappe.db.get_single_value("Selling Settings", "customer_group") or
		                    frappe.db.get_value("Customer Group", {"is_group": 0}, "name"),
		                    "territory": frappe.db.get_single_value("Selling Settings", "territory") or
		                    frappe.db.get_value("Territory", {"is_group": 0}, "name")})
		c.flags.ignore_permissions = True
		c.insert()
		customer = c.name
	frappe.get_doc({"doctype": "Party Link", "primary_role": "Supplier", "primary_party": supplier, "secondary_role": "Customer",
	                "secondary_party": customer}).insert(ignore_permissions=True)
	return customer


def _backcharge_invoice(sv, pi):
	"""ZATCA tax invoice to the subcontractor for rework/services charged back."""
	customer = customer_for_supplier(pi.supplier)
	p = common.project_row(sv.project, ["company", "cost_center"])
	ready = zatca.check_before_invoice(p.company, customer, _("backcharge to {0}").format(pi.supplier))
	si = _header("Sales Invoice", "customer", customer, p.company, pi.posting_date, sv.project, "Backcharge", 30)
	si.construct_sub_valuation = sv.name
	ncrs = frappe.get_all("Construct NCR", filters={"backcharged_in": sv.name}, fields=["name", "title", "backcharge_amount"])
	item = common.require_setting("backcharge_item", "Backcharge Item")
	income = common.require_setting("backcharge_account", "Backcharge Recovery Account")
	rows = [{"item_code": item, "qty": 1, "rate": flt(n.backcharge_amount), "income_account": income, "project": sv.project,
	         "cost_center": p.cost_center, "description": f"{n.name}: {n.title}"} for n in ncrs if flt(n.backcharge_amount) > 0]
	total = sum(r["rate"] for r in rows)
	if maths.r2(total) != maths.r2(sv.backcharge_this):
		rows = [{"item_code": item, "qty": 1, "rate": maths.r2(sv.backcharge_this), "income_account": income, "project": sv.project,
		         "cost_center": p.cost_center, "description": _("Backcharges - subcontract valuation {0}").format(sv.name)}]
	for r in rows:
		si.append("items", r)
	_apply_taxes(si, "Sales Taxes and Charges Template", common.setting("sales_taxes_template"))
	return _finish(si, ready).name


def try_reconcile_sub(sv_name: str):
	sv = frappe.get_doc("Construct Sub Valuation", sv_name)
	if not sv.purchase_invoice or frappe.db.get_value("Purchase Invoice", sv.purchase_invoice, "docstatus") != 1:
		return
	if sv.reconciliation_entry and frappe.db.get_value("Journal Entry", sv.reconciliation_entry, "docstatus") == 1:
		return
	notes = frappe.get_all("Purchase Invoice", filters={"construct_sub_valuation": sv.name, "construct_purpose": "Advance Recovery",
	                       "docstatus": ("<", 2)}, fields=["name", "docstatus"])
	bc = frappe.db.get_value("Sales Invoice", sv.backcharge_invoice, ["docstatus", "grand_total", "debit_to", "customer"],
	                         as_dict=True) if sv.backcharge_invoice else None
	if any(n.docstatus == 0 for n in notes) or (bc and bc.docstatus == 0) or (not notes and not bc):
		return
	pi = frappe.get_doc("Purchase Invoice", sv.purchase_invoice)
	p = common.project_row(sv.project, ["cost_center"])
	tag, sup = {"project": sv.project, "cost_center": p.cost_center}, {"party_type": "Supplier", "party": pi.supplier}
	pi_ref = {"reference_type": "Purchase Invoice", "reference_name": pi.name}
	rows = []
	for n in notes:
		dn = frappe.get_doc("Purchase Invoice", n.name)
		amount = abs(flt(dn.grand_total))
		ref_type, ref_name = _cn_reference(dn)
		rows += [{"account": pi.credit_to, **sup, **tag, **pi_ref, **_dr_cr(amount)},
		         {"account": dn.credit_to, **sup, **tag, "reference_type": ref_type, "reference_name": ref_name, **_cr_dr(amount)}]
	if bc and bc.docstatus == 1:
		amount = flt(bc.grand_total)
		rows += [{"account": pi.credit_to, **sup, **tag, **pi_ref, **_dr_cr(amount)},
		         {"account": bc.debit_to, "party_type": "Customer", "party": bc.customer, **tag, "reference_type": "Sales Invoice",
		          "reference_name": sv.backcharge_invoice, **_cr_dr(amount)}]
	je = _journal(pi.company, pi.posting_date, rows, _("Advance recovery / backcharge set-off - {0}").format(sv.name),
	              "Construct Sub Valuation", sv.name)
	sv.db_set("reconciliation_entry", je.name)
	refresh_valuation_status("Construct Sub Valuation", sv.name)


# =========================================================================== retention balances & release
def retention_balance(project: str, side: str, party: str, subcontract: str | None = None) -> float:
	timing = retention_timing(project)
	if timing == ON_RELEASE:
		if side == "Client":
			held = flt(frappe.db.sql("""select retention_cum from `tabConstruct Valuation` where project=%s and docstatus=1
				order by period_to desc, valuation_no desc limit 1""", project)[0][0] if frappe.db.exists(
				"Construct Valuation", {"project": project, "docstatus": 1}) else 0)
			released = flt(frappe.db.sql("""select sum(release_amount) from `tabConstruct Retention Release`
				where project=%s and side='Client' and docstatus=1""", project)[0][0])
		else:
			if not subcontract:
				frappe.throw(_("Choose the subcontract: with VAT on release, retention is tracked per subcontract."))
			rows = frappe.db.sql("""select retention_cum from `tabConstruct Sub Valuation` where subcontract=%s and docstatus=1
				order by period_to desc, valuation_no desc limit 1""", subcontract)
			held = flt(rows[0][0]) if rows else 0
			released = flt(frappe.db.sql("""select sum(release_amount) from `tabConstruct Retention Release`
				where subcontract=%s and side='Subcontractor' and docstatus=1""", subcontract)[0][0])
		return maths.r2(held - released)
	if side == "Client":
		account = common.require_setting("retention_receivable_account", "Retention Receivable Account")
		party_type, sign = "Customer", 1
	else:
		account = common.require_setting("retention_payable_account", "Retention Payable Account")
		party_type, sign = "Supplier", -1
	value = frappe.db.sql("""select sum(debit - credit) from `tabGL Entry`
		where is_cancelled = 0 and account = %s and party_type = %s and party = %s and project = %s""",
	                      (account, party_type, party, project))[0][0]
	return maths.r2(sign * flt(value))


def post_retention_release(rr):
	"""Returns (journal_entry, sales_invoice, purchase_invoice)."""
	p = common.project_row(rr.project, ["cost_center", "company", "payment_days", "currency"])
	tag = {"project": rr.project, "cost_center": p.cost_center}
	amt = flt(rr.release_amount)
	if rr.retention_timing == ON_RELEASE:
		item = common.require_setting("retention_item", "Retention Release Item")
		if rr.side == "Client":
			zatca.issue_date_ok(rr.posting_date)
			ready = zatca.check_before_invoice(p.company, rr.customer, _("retention release {0}").format(rr.name))
			si = _header("Sales Invoice", "customer", rr.customer, p.company, rr.posting_date, rr.project, "Retention Release",
			             p.payment_days, p.currency)
			si.construct_retention_release = rr.name
			si.append("items", {"item_code": item, "qty": 1, "rate": amt, **tag,
			                    "income_account": common.require_setting("unbilled_retention_account", "Unbilled Retention Receivable"),
			                    "description": _("Release of retention - {0}").format(_(rr.release_stage))})
			_apply_taxes(si, "Sales Taxes and Charges Template", common.setting("sales_taxes_template"))
			return None, _finish(si, ready).name, None
		pi = _header("Purchase Invoice", "supplier", rr.supplier, p.company, rr.posting_date, rr.project, "Retention Release", 30, p.currency)
		pi.construct_retention_release, pi.construct_subcontract = rr.name, rr.subcontract
		pi.append("items", {"item_code": item, "qty": 1, "rate": amt, **tag,
		                    "expense_account": common.require_setting("unbilled_retention_payable_account", "Unbilled Retention Payable"),
		                    "description": _("Release of retention - {0}").format(_(rr.release_stage))})
		_apply_taxes(pi, "Purchase Taxes and Charges Template", common.setting("purchase_taxes_template"))
		pi.set_missing_values()
		pi.calculate_taxes_and_totals()
		pi.flags.ignore_permissions = True
		pi.insert()  # draft: enter the subcontractor's invoice number before submitting
		return None, None, pi.name
	if rr.side == "Client":
		party = {"party_type": "Customer", "party": rr.customer}
		debtors = frappe.get_cached_value("Company", p.company, "default_receivable_account")
		acc = common.require_setting("retention_receivable_account", "Retention Receivable Account")
		rows = [{"account": debtors, **party, **tag, "debit_in_account_currency": amt},
		        {"account": acc, **party, **tag, "credit_in_account_currency": amt}]
	else:
		party = {"party_type": "Supplier", "party": rr.supplier}
		creditors = frappe.get_cached_value("Company", p.company, "default_payable_account")
		acc = common.require_setting("retention_payable_account", "Retention Payable Account")
		rows = [{"account": acc, **party, **tag, "debit_in_account_currency": amt},
		        {"account": creditors, **party, **tag, "credit_in_account_currency": amt}]
	je = _journal(p.company, rr.posting_date, rows, _("Retention release {0} ({1})").format(rr.name, _(rr.release_stage)),
	              "Construct Retention Release", rr.name)
	return je.name, None, None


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
def _purpose(doc):
	purpose = doc.get("construct_purpose")
	if not purpose and (doc.get("construct_valuation") or doc.get("construct_sub_valuation")) and not doc.get("is_return"):
		purpose = "Works Valuation"
	return purpose


def on_invoice_submit(doc, method=None):
	purpose = _purpose(doc)
	if not purpose:
		return
	if doc.doctype == "Sales Invoice":
		if purpose == "Works Valuation" and doc.get("construct_valuation"):
			after_works_invoice(doc.construct_valuation, doc)
			refresh_valuation_status("Construct Valuation", doc.construct_valuation)
		elif purpose in ("Advance Recovery", "Delay Damages", "Reversal") and doc.get("construct_valuation"):
			try_reconcile_client(doc.construct_valuation)
			refresh_valuation_status("Construct Valuation", doc.construct_valuation)
		elif purpose == "Advance" and doc.project:
			refresh_advance_invoiced(doc.project)
		elif purpose == "Backcharge" and doc.get("construct_sub_valuation"):
			try_reconcile_sub(doc.construct_sub_valuation)
	else:
		if purpose == "Works Valuation" and doc.get("construct_sub_valuation"):
			after_sub_invoice(doc.construct_sub_valuation, doc)
			refresh_valuation_status("Construct Sub Valuation", doc.construct_sub_valuation)
		elif purpose == "Advance Recovery" and doc.get("construct_sub_valuation"):
			try_reconcile_sub(doc.construct_sub_valuation)


def before_invoice_cancel(doc, method=None):
	purpose = _purpose(doc)
	if doc.doctype == "Sales Invoice" and doc.get("construct_valuation"):
		v = frappe.db.get_value("Construct Valuation", doc.construct_valuation, ["retention_entry", "reconciliation_entry"], as_dict=True) or {}
		if purpose == "Works Valuation":
			_cancel_je(v.get("retention_entry"))
			_cancel_je(v.get("reconciliation_entry"))
			frappe.db.set_value("Construct Valuation", doc.construct_valuation, {"retention_entry": None, "reconciliation_entry": None},
			                    update_modified=False)
		elif purpose == "Advance Recovery":
			_cancel_je(v.get("reconciliation_entry"))
			frappe.db.set_value("Construct Valuation", doc.construct_valuation, "reconciliation_entry", None, update_modified=False)
	elif doc.doctype == "Purchase Invoice" and doc.get("construct_sub_valuation"):
		v = frappe.db.get_value("Construct Sub Valuation", doc.construct_sub_valuation, ["retention_entry", "reconciliation_entry"],
		                        as_dict=True) or {}
		if purpose == "Works Valuation":
			_cancel_je(v.get("retention_entry"))
		_cancel_je(v.get("reconciliation_entry"))
		frappe.db.set_value("Construct Sub Valuation", doc.construct_sub_valuation,
		                    {"reconciliation_entry": None, **({"retention_entry": None} if purpose == "Works Valuation" else {})},
		                    update_modified=False)
	elif doc.doctype == "Sales Invoice" and purpose == "Backcharge" and doc.get("construct_sub_valuation"):
		je = frappe.db.get_value("Construct Sub Valuation", doc.construct_sub_valuation, "reconciliation_entry")
		_cancel_je(je)
		frappe.db.set_value("Construct Sub Valuation", doc.construct_sub_valuation, "reconciliation_entry", None, update_modified=False)


def on_invoice_cancel(doc, method=None):
	purpose = _purpose(doc)
	if purpose == "Works Valuation":
		dt, name = ("Construct Valuation", doc.get("construct_valuation")) if doc.doctype == "Sales Invoice" else \
			("Construct Sub Valuation", doc.get("construct_sub_valuation"))
		if name:
			frappe.db.set_value(dt, name, {"status": "Certified", "outstanding": 0}, update_modified=False)
	if purpose == "Advance" and doc.doctype == "Sales Invoice" and doc.project:
		refresh_advance_invoiced(doc.project)
	if doc.doctype == "Purchase Invoice" and doc.get("construct_plant_hire"):
		from neotec_construct.site_management.doctype.construct_plant_hire.construct_plant_hire import release_billing
		release_billing(doc.name)


LINK_FIELDS = {
	("Sales Invoice", "Works Valuation"): ("Construct Valuation", "construct_valuation", "sales_invoice"),
	("Sales Invoice", "Advance Recovery"): ("Construct Valuation", "construct_valuation", "advance_credit_note"),
	("Sales Invoice", "Delay Damages"): ("Construct Valuation", "construct_valuation", "ld_credit_note"),
	("Sales Invoice", "Reversal"): ("Construct Valuation", "construct_valuation", "reversal_credit_note"),
	("Sales Invoice", "Backcharge"): ("Construct Sub Valuation", "construct_sub_valuation", "backcharge_invoice"),
	("Purchase Invoice", "Works Valuation"): ("Construct Sub Valuation", "construct_sub_valuation", "purchase_invoice"),
	("Purchase Invoice", "Advance Recovery"): ("Construct Sub Valuation", "construct_sub_valuation", "advance_debit_note"),
}


def on_invoice_trash(doc, method=None):
	key = (doc.doctype, _purpose(doc))
	if key in LINK_FIELDS:
		dt, link, field = LINK_FIELDS[key]
		name = doc.get(link)
		if name and frappe.db.exists(dt, name):
			if key[1] == "Works Valuation" and frappe.db.get_value(dt, name, "docstatus") == 1 and not frappe.flags.in_construct_cancel:
				frappe.throw(_("This invoice belongs to {0} {1}; cancel that first.").format(_(dt), name))
			if frappe.db.get_value(dt, name, field) == doc.name:
				frappe.db.set_value(dt, name, field, None, update_modified=False)
	if doc.get("construct_retention_release"):
		field = "sales_invoice" if doc.doctype == "Sales Invoice" else "purchase_invoice"
		if frappe.db.get_value("Construct Retention Release", doc.construct_retention_release, "docstatus") == 1 \
				and not frappe.flags.in_construct_cancel:
			frappe.throw(_("This invoice belongs to retention release {0}; cancel that first.").format(doc.construct_retention_release))
		frappe.db.set_value("Construct Retention Release", doc.construct_retention_release, field, None, update_modified=False)
	if doc.doctype == "Purchase Invoice" and doc.get("construct_plant_hire"):
		from neotec_construct.site_management.doctype.construct_plant_hire.construct_plant_hire import release_billing
		release_billing(doc.name)


def before_journal_cancel(doc, method=None):
	if doc.get("construct_source_name") and not doc.flags.from_construct and \
			doc.construct_source_doctype in ("Construct Valuation", "Construct Sub Valuation"):
		frappe.throw(_("This entry is managed by {0} {1}; cancel or reverse its invoice instead.").format(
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


def drop_draft(doctype: str, name: str | None):
	if name and frappe.db.get_value(doctype, name, "docstatus") == 0:
		frappe.flags.in_construct_cancel = True
		try:
			frappe.delete_doc(doctype, name, ignore_permissions=True)
		finally:
			frappe.flags.in_construct_cancel = False


def release_valuation_documents(val):
	"""Valuation being cancelled: drafts are deleted; a submitted (cleared) invoice must already be reversed."""
	si_status = frappe.db.get_value("Sales Invoice", val.sales_invoice, "docstatus") if val.sales_invoice else None
	if si_status == 1:
		rev = val.reversal_credit_note
		if not rev or frappe.db.get_value("Sales Invoice", rev, "docstatus") != 1:
			frappe.throw(_("Tax invoice {0} is submitted. Use <b>Reverse with Credit Note</b>, submit the credit note "
			               "(ZATCA does not allow cancelling a cleared invoice), then cancel the valuation.").format(val.sales_invoice),
			             title=_("Reversal Needed"))
		_cancel_je(val.retention_entry)
		_cancel_je(val.reconciliation_entry)
	for doc in frappe.get_all("Sales Invoice", filters={"construct_valuation": val.name, "docstatus": 0}, pluck="name"):
		drop_draft("Sales Invoice", doc)
	drop_draft("Sales Invoice", val.sales_invoice)


def release_sub_valuation_documents(sv):
	if sv.backcharge_invoice and frappe.db.get_value("Sales Invoice", sv.backcharge_invoice, "docstatus") == 1:
		frappe.throw(_("Backcharge tax invoice {0} is submitted; issue a credit note for it before cancelling.").format(sv.backcharge_invoice))
	for name in frappe.get_all("Purchase Invoice", filters={"construct_sub_valuation": sv.name, "docstatus": 1,
	                                                       "construct_purpose": "Advance Recovery"}, pluck="name"):
		frappe.throw(_("Cancel the advance recovery debit note {0} first.").format(name))
	if sv.purchase_invoice and frappe.db.get_value("Purchase Invoice", sv.purchase_invoice, "docstatus") == 1:
		frappe.throw(_("Purchase Invoice {0} is submitted. Cancel it first (its retention entry is reversed automatically).").format(
			sv.purchase_invoice))
	for name in frappe.get_all("Purchase Invoice", filters={"construct_sub_valuation": sv.name, "docstatus": 0}, pluck="name"):
		drop_draft("Purchase Invoice", name)
	drop_draft("Sales Invoice", sv.backcharge_invoice)
