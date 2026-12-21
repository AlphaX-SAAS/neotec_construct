"""ZATCA (Fatoora Phase 2) compatibility layer.

Neotec Construct does not sign or clear invoices itself; it creates ordinary ERPNext Sales Invoices
that your ZATCA app (any of them) reports or clears on submit. This module makes sure those invoices
are acceptable to such apps:

* standard tax invoices never carry negative lines - adjustments go out as credit notes
  (``is_return`` + ``return_against``) or debit notes (``is_debit_note`` + ``return_against``);
* every credit/debit note carries a reason, written to the field your ZATCA app reads;
* seller and buyer VAT numbers and addresses are checked before an invoice is raised;
* invoices are submitted inside a savepoint: if the ZATCA app rejects one, it stays a draft and the
  valuation is not blocked;
* cleared invoices are never cancelled by the app - a valuation is reversed with credit notes.
"""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

from neotec_construct.utils import common

KNOWN_APPS = ("zatca_erpgulf", "ksa_compliance", "neotec_fatoora", "neozatca", "ksa", "erpnext_ksa", "zatca")
VAT_RE = re.compile(r"^3\d{13}3$")


# --------------------------------------------------------------------------- detection
def detect() -> dict:
	installed = frappe.get_installed_apps()
	app = next((a for a in installed if a in KNOWN_APPS or "zatca" in a or "fatoora" in a), None)
	meta = frappe.get_meta("Sales Invoice")
	reason = None
	for f in meta.fields:
		n = f.fieldname.lower()
		if "reason" in n and any(k in n for k in ("return", "credit", "debit", "note", "zatca", "issue")):
			reason = f.fieldname
			break
	return {"app": app, "reason_field": reason}


def reason_field() -> str | None:
	field = common.setting("credit_note_reason_field")
	if field and frappe.get_meta("Sales Invoice").has_field(field):
		return field
	return detect()["reason_field"]


def set_reason(doc, reason: str):
	"""Every credit/debit note needs a reason (KSA-10). Written to the ZATCA app's field and to remarks."""
	field = reason_field()
	if field and doc.meta.has_field(field):
		df = doc.meta.get_field(field)
		if df.fieldtype == "Select":
			options = [o for o in (df.options or "").split("\n") if o]
			doc.set(field, next((o for o in options if o.lower() in reason.lower() or reason.lower() in o.lower()),
			                    options[0] if options else reason))
		else:
			doc.set(field, reason[:140])
	doc.remarks = f"{reason}\n{doc.remarks or ''}".strip()


# --------------------------------------------------------------------------- readiness
def _address_issues(link_doctype, link_name, who):
	rows = frappe.db.sql("""select a.* from `tabAddress` a join `tabDynamic Link` l on l.parent = a.name
		where l.link_doctype=%s and l.link_name=%s and l.parenttype='Address' and ifnull(a.disabled,0)=0
		order by a.is_primary_address desc limit 1""", (link_doctype, link_name), as_dict=True)
	if not rows:
		return [_("{0} has no address (street, building number, district, city and 5-digit postal code are required).").format(who)]
	a, issues = rows[0], []
	if not a.address_line1:
		issues.append(_("{0} address has no street.").format(who))
	if not a.city:
		issues.append(_("{0} address has no city.").format(who))
	if not re.match(r"^\d{5}$", str(a.pincode or "")):
		issues.append(_("{0} postal code must be 5 digits.").format(who))
	for key in a:
		if "building" in key and not a.get(key):
			issues.append(_("{0} address has no building number.").format(who))
			break
	return issues


def readiness(company: str, customer: str | None = None, b2b: bool = True) -> list[str]:
	"""Plain-language list of what would make a ZATCA app reject the invoice."""
	issues = []
	vat = frappe.get_cached_value("Company", company, "tax_id")
	if not VAT_RE.match(str(vat or "")):
		issues.append(_("Company {0}: VAT number must be 15 digits starting and ending with 3.").format(company))
	issues += _address_issues("Company", company, _("Company"))
	if customer:
		cvat = frappe.db.get_value("Customer", customer, "tax_id")
		if b2b and not VAT_RE.match(str(cvat or "")):
			issues.append(_("Client {0}: VAT number must be 15 digits starting and ending with 3 for a standard tax invoice.").format(customer))
		issues += _address_issues("Customer", customer, _("Client {0}").format(customer))
	if not common.setting("sales_taxes_template"):
		issues.append(_("Construct Settings: choose the sales VAT template."))
	return issues


def check_before_invoice(company, customer, context: str):
	issues = readiness(company, customer)
	if not issues:
		return True
	text = "<br>".join(f"• {frappe.utils.escape_html(i)}" for i in issues)
	if cint(common.setting("zatca_strict")):
		frappe.throw(_("ZATCA check failed for {0}:").format(context) + "<br>" + text, title=_("ZATCA"))
	frappe.msgprint(_("ZATCA warnings for {0} - the invoice is left as a draft:").format(context) + "<br>" + text,
	                indicator="orange", title=_("ZATCA"))
	return False


@frappe.whitelist()
def check_readiness(project: str | None = None):
	frappe.has_permission("Construct Settings", "read", throw=True)
	if project:
		p = common.project_row(project, ["company", "customer"])
		company, customer = p.company, p.customer
	else:
		company, customer = common.setting("company") or frappe.defaults.get_global_default("company"), None
	d = detect()
	return {"app": d["app"], "reason_field": reason_field(), "issues": readiness(company, customer)}


# --------------------------------------------------------------------------- posting
def issue_date_ok(posting_date):
	if getdate(posting_date) > getdate(nowdate()):
		frappe.throw(_("A tax invoice cannot be dated in the future ({0}).").format(posting_date), title=_("ZATCA"))


def safe_submit(doc, auto: bool | None = None, ready: bool = True) -> bool:
	"""Submit when allowed; if the ZATCA app (or anything else) refuses, keep the invoice as a draft."""
	if auto is None:
		auto = bool(cint(common.setting("auto_submit_invoices")))
	if not auto or not ready:
		return False
	frappe.db.savepoint("nc_zatca_submit")
	try:
		doc.submit()
		return True
	except Exception as e:
		frappe.db.rollback(save_point="nc_zatca_submit")
		frappe.log_error(title=f"Neotec Construct: {doc.doctype} {doc.name} left as draft")
		frappe.msgprint(_("{0} {1} was saved as a draft and not submitted: {2}").format(_(doc.doctype), doc.name, str(e)[:300]),
		                indicator="orange", title=_("Review Needed"))
		return False


def no_negative_lines(doc):
	if doc.get("is_return"):
		return
	for row in doc.get("items") or []:
		if row.qty < 0 or row.rate < 0:
			frappe.throw(_("Row {0}: a tax invoice cannot carry negative lines; use a credit note.").format(row.idx), title=_("ZATCA"))
