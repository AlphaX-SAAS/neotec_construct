"""Helpers available in print formats."""

from __future__ import annotations

import frappe
from frappe.utils import flt

from neotec_construct.utils import maths


def boq_sections(project: str):
	boq = frappe.db.get_value("Construct Project", project, "boq")
	if not boq:
		return {}
	return {s.section_code: s for s in frappe.get_all("Construct BOQ Section", filters={"parent": boq, "parenttype": "Construct BOQ"},
	                                                  fields=["section_code", "section_title", "section_title_ar"])}


def company_block(company: str):
	c = frappe.get_cached_doc("Company", company)
	address = frappe.db.sql("""select a.address_line1, a.address_line2, a.city, a.pincode, a.country from `tabAddress` a
		join `tabDynamic Link` l on l.parent = a.name where l.link_doctype='Company' and l.link_name=%s
		order by a.is_primary_address desc limit 1""", company, as_dict=True)
	return {"name": c.company_name, "name_ar": c.get("company_name_in_arabic") or "", "vat": c.tax_id,
	        "cr": c.get("registration_details") or "", "logo": c.company_logo, "address": address[0] if address else {}}


def project_block(project: str):
	return frappe.db.get_value("Construct Project", project, ["project_title", "project_title_ar", "project_code", "customer",
	                                                          "consultant", "contract_ref", "currency", "revised_value",
	                                                          "original_value", "approved_variations", "city"], as_dict=True)


def amount_in_words_ar(amount, currency="SAR"):
	try:
		from num2words import num2words
		whole = int(flt(amount))
		fraction = int(round((flt(amount) - whole) * 100))
		words = num2words(whole, lang="ar")
		unit = "ريال سعودي" if currency == "SAR" else currency
		text = f"{words} {unit}"
		if fraction:
			text += f" و {num2words(fraction, lang='ar')} هللة" if currency == "SAR" else f" و {num2words(fraction, lang='ar')}"
		return text + " فقط لا غير"
	except Exception:
		return frappe.utils.money_in_words(amount, currency)


def print_logo(company: str | None = None):
	logo = frappe.db.get_single_value("Construct Settings", "report_logo")
	if not logo and company:
		logo = frappe.get_cached_value("Company", company, "company_logo")
	return logo or "/assets/neotec_construct/images/neotec-construct.svg"


def r2(v):
	return maths.r2(v)
