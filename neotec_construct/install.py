"""Install / migrate seeders for Neotec Construct. Every step is idempotent."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from neotec_construct import project_fields as pf

ROLES = ("Construct Manager", "Quantity Surveyor", "Site Engineer", "HSE Officer", "QA/QC Engineer")

READ_MASTERS = ("Customer", "Supplier", "Item", "UOM", "Project", "Company", "Cost Center", "Account", "Currency",
                "Asset", "Sales Taxes and Charges Template", "Purchase Taxes and Charges Template", "Item Group")

TRADES = [
	("Mason", "بنّاء", "Skilled"), ("Shuttering Carpenter", "نجار مسلح", "Skilled"), ("Steel Fixer", "حداد مسلح", "Skilled"),
	("Electrician", "كهربائي", "Skilled"), ("Plumber", "سباك", "Skilled"), ("Welder", "لحّام", "Skilled"),
	("Painter", "دهّان", "Skilled"), ("Tiler", "مبلّط", "Skilled"), ("HVAC Technician", "فني تكييف", "Skilled"),
	("Scaffolder", "فني سقالات", "Semi-skilled"), ("Equipment Operator", "مشغّل معدات", "Skilled"),
	("Helper", "عامل مساعد", "Unskilled"), ("Foreman", "مراقب عمال", "Supervision"),
	("Site Engineer", "مهندس موقع", "Engineering"), ("Surveyor", "مسّاح", "Engineering"),
	("Safety Officer", "مسؤول سلامة", "Supervision"),
]

TEMPLATES = [
	{"template_name": "FIDIC Red 2017 - Typical", "contract_form": "FIDIC Red Book 2017", "measurement_basis": "Remeasurement",
	 "retention_pct": 5, "retention_cap_pct": 5, "advance_pct": 10, "advance_start_pct": 10, "advance_full_by_pct": 80,
	 "payment_days": 56, "defects_months": 12, "ld_pct_per_day": 0.05, "ld_cap_pct": 10, "performance_bond_pct": 10, "vat_pct": 15},
	{"template_name": "KSA Public Works - Typical", "contract_form": "Saudi Public Works (GTPL)", "measurement_basis": "Remeasurement",
	 "retention_pct": 10, "retention_cap_pct": 10, "advance_pct": 5, "advance_start_pct": 0, "advance_full_by_pct": 100,
	 "payment_days": 60, "defects_months": 12, "ld_pct_per_day": 0.1, "ld_cap_pct": 10, "performance_bond_pct": 5, "vat_pct": 15},
	{"template_name": "Private Lump Sum - Typical", "contract_form": "Lump Sum", "measurement_basis": "Lump Sum",
	 "retention_pct": 10, "retention_cap_pct": 5, "advance_pct": 20, "advance_start_pct": 0, "advance_full_by_pct": 90,
	 "payment_days": 30, "defects_months": 12, "ld_pct_per_day": 0.1, "ld_cap_pct": 10, "performance_bond_pct": 10, "vat_pct": 15},
]
TEMPLATE_NOTE = "<p>Starting values only. Check every figure against the signed contract; this is not legal advice.</p>"

TAG_PARENTS = {
	"Material Request Item": "project", "Purchase Order Item": "project", "Purchase Receipt Item": "project",
	"Purchase Invoice Item": "project", "Stock Entry Detail": "project", "Journal Entry Account": "project",
}


def custom_fields():
	cost_types = "\nMaterial\nLabour\nPlant\nSubcontract\nOverhead"
	fields = {}
	for dt, after in TAG_PARENTS.items():
		fields[dt] = [
			{"fieldname": "construct_boq_line", "label": "BOQ Line", "fieldtype": "Link", "options": "Construct BOQ Line",
			 "insert_after": after, "allow_on_submit": 0, "search_index": 1},
			{"fieldname": "construct_cost_type", "label": "Construction Cost Type", "fieldtype": "Select",
			 "options": cost_types, "insert_after": "construct_boq_line", "depends_on": "construct_boq_line"},
		]
	purposes = "\nWorks Valuation\nAdvance\nAdvance Recovery\nDelay Damages\nRetention Release\nBackcharge\nReversal"
	fields["Sales Invoice"] = [
		{"fieldname": "construct_valuation", "label": "Construct Valuation", "fieldtype": "Link",
		 "options": "Construct Valuation", "insert_after": "project", "read_only": 1, "no_copy": 1},
		{"fieldname": "construct_purpose", "label": "Construction Purpose", "fieldtype": "Select", "options": purposes,
		 "insert_after": "construct_valuation", "read_only": 1, "no_copy": 1, "in_standard_filter": 1},
		{"fieldname": "construct_sub_valuation", "label": "Subcontract Valuation", "fieldtype": "Link",
		 "options": "Construct Sub Valuation", "insert_after": "construct_purpose", "read_only": 1, "no_copy": 1},
		{"fieldname": "construct_retention_release", "label": "Retention Release", "fieldtype": "Link",
		 "options": "Construct Retention Release", "insert_after": "construct_sub_valuation", "read_only": 1, "no_copy": 1},
	]
	fields["Purchase Invoice"] = [
		{"fieldname": "construct_sub_valuation", "label": "Subcontract Valuation", "fieldtype": "Link",
		 "options": "Construct Sub Valuation", "insert_after": "project", "read_only": 1, "no_copy": 1},
		{"fieldname": "construct_plant_hire", "label": "Plant Hire", "fieldtype": "Link", "options": "Construct Plant Hire",
		 "insert_after": "construct_sub_valuation", "read_only": 1, "no_copy": 1},
		{"fieldname": "construct_purpose", "label": "Construction Purpose", "fieldtype": "Select", "options": purposes,
		 "insert_after": "construct_plant_hire", "read_only": 1, "no_copy": 1, "in_standard_filter": 1},
		{"fieldname": "construct_subcontract", "label": "Subcontract", "fieldtype": "Link", "options": "Construct Subcontract",
		 "insert_after": "construct_purpose", "read_only": 1, "no_copy": 1},
		{"fieldname": "construct_retention_release", "label": "Retention Release", "fieldtype": "Link",
		 "options": "Construct Retention Release", "insert_after": "construct_subcontract", "read_only": 1, "no_copy": 1},
	]
	fields["Journal Entry"] = [
		{"fieldname": "construct_source_doctype", "label": "Construct Source Type", "fieldtype": "Link", "options": "DocType",
		 "insert_after": "user_remark", "read_only": 1, "no_copy": 1, "hidden": 1},
		{"fieldname": "construct_source_name", "label": "Construct Source", "fieldtype": "Dynamic Link",
		 "options": "construct_source_doctype", "insert_after": "construct_source_doctype", "read_only": 1, "no_copy": 1},
	]
	fields["Project"] = pf.custom_field_defs()
	return fields


def before_install():
	pass


def after_install():
	after_migrate()
	company = frappe.defaults.get_global_default("company")
	if company:
		try:
			create_accounting_defaults(company)
		except Exception:
			frappe.log_error(title="Neotec Construct: default accounts not created")


def after_migrate():
	ensure_roles()
	create_custom_fields(custom_fields(), update=True)
	grant_master_read()
	seed_trades()
	seed_templates()
	if not frappe.db.exists("Project Type", "Construction"):
		frappe.get_doc({"doctype": "Project Type", "project_type": "Construction"}).insert(ignore_permissions=True)
	frappe.db.commit()


DEMO_ROLE = "Construct Demo Manager"


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
	# pre-sales role: assigned to nobody by default; stays disabled once the site is locked for go-live
	locked = frappe.db.get_single_value("Construct Settings", "demo_locked") if frappe.db.table_exists("Singles") else 0
	if not frappe.db.exists("Role", DEMO_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": DEMO_ROLE, "desk_access": 1, "disabled": 1 if locked else 0}).insert(
			ignore_permissions=True)
	elif locked:
		frappe.db.set_value("Role", DEMO_ROLE, "disabled", 1)


def grant_master_read():
	from frappe.permissions import add_permission
	for dt in READ_MASTERS:
		if not frappe.db.exists("DocType", dt):
			continue
		for role in ROLES:
			if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": role, "permlevel": 0}) and \
					not frappe.db.exists("DocPerm", {"parent": dt, "role": role, "permlevel": 0}):
				try:
					add_permission(dt, role, 0)
				except Exception:
					frappe.log_error(title=f"Neotec Construct: read permission on {dt} for {role}")
	grant_project_rights()


# roles that create and run construction projects on the standard Project
PROJECT_RIGHTS = {"Construct Manager": ("write", "create"), "Quantity Surveyor": ("write",)}


def grant_project_rights():
	from frappe.permissions import update_permission_property
	for role, rights in PROJECT_RIGHTS.items():
		perm = frappe.db.get_value("Custom DocPerm", {"parent": "Project", "role": role, "permlevel": 0}, "name")
		if not perm:
			continue
		for right in rights:
			if not frappe.db.get_value("Custom DocPerm", perm, right):
				try:
					update_permission_property("Project", role, 0, right, 1)
				except Exception:
					frappe.log_error(title=f"Neotec Construct: {right} on Project for {role}")


def seed_trades():
	for name, ar, cat in TRADES:
		if not frappe.db.exists("Construct Labour Trade", name):
			frappe.get_doc({"doctype": "Construct Labour Trade", "trade_name": name, "trade_name_ar": ar, "category": cat,
			                "standard_hours": 8}).insert(ignore_permissions=True)


def seed_templates():
	for t in TEMPLATES:
		if not frappe.db.exists("Construct Contract Template", t["template_name"]):
			frappe.get_doc({"doctype": "Construct Contract Template", **t, "notes": TEMPLATE_NOTE}).insert(ignore_permissions=True)


# --------------------------------------------------------------------------- accounting defaults
def _group(company, root_type, prefer=None):
	if prefer:
		parent = frappe.db.get_value("Account", prefer, "parent_account")
		if parent:
			return parent
	return frappe.db.get_value("Account", {"company": company, "root_type": root_type, "is_group": 1},
	                           "name", order_by="lft desc")


def _account(company, name, parent, account_type="", root_type=None):
	abbr = frappe.get_cached_value("Company", company, "abbr")
	full = f"{name} - {abbr}"
	if frappe.db.exists("Account", full):
		return full
	if not parent:
		return None
	doc = frappe.get_doc({"doctype": "Account", "account_name": name, "company": company, "parent_account": parent,
	                      "account_type": account_type, "is_group": 0})
	if root_type:
		doc.root_type = root_type
	doc.insert(ignore_permissions=True)
	return doc.name


def _item(code, name, sales, purchase):
	if frappe.db.exists("Item", code):
		return code
	uom = "Nos" if frappe.db.exists("UOM", "Nos") else frappe.db.get_value("UOM", {}, "name")
	group = "Services" if frappe.db.exists("Item Group", "Services") else frappe.db.get_value("Item Group", {"is_group": 0}, "name") \
		or "All Item Groups"
	frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": name, "item_group": group, "stock_uom": uom,
	                "is_stock_item": 0, "include_item_in_manufacturing": 0, "is_sales_item": sales,
	                "is_purchase_item": purchase, "description": name}).insert(ignore_permissions=True)
	return code


def create_accounting_defaults(company: str, force=False):
	s = frappe.get_doc("Construct Settings")
	debtors = frappe.get_cached_value("Company", company, "default_receivable_account")
	creditors = frappe.get_cached_value("Company", company, "default_payable_account")
	if not debtors or not creditors:
		frappe.throw(_("Set default receivable and payable accounts on {0} first.").format(company))
	created = []

	def put(field, value):
		if value and (force or not s.get(field)) and s.get(field) != value:
			s.set(field, value)
			created.append(field)

	put("company", company)
	put("retention_receivable_account", _account(company, "Retention Receivable", _group(company, "Asset", debtors), "Receivable"))
	put("retention_payable_account", _account(company, "Retention Payable", _group(company, "Liability", creditors), "Payable"))
	put("customer_advance_account", _account(company, "Customer Advances - Construction", _group(company, "Liability", creditors)))
	put("supplier_advance_account", _account(company, "Advances to Subcontractors", _group(company, "Asset", debtors)))
	put("ld_account", _account(company, "Delay Damages", _group(company, "Expense"), root_type="Expense"))
	put("backcharge_account", _account(company, "Backcharge Recovery", _group(company, "Income"), root_type="Income"))
	put("works_item", _item("NC-WORKS", "Construction Works (Valuation)", 1, 0))
	put("subcontract_item", _item("NC-SUBCONTRACT", "Subcontract Works", 0, 1))
	put("plant_hire_item", _item("NC-PLANT-HIRE", "Plant and Equipment Hire", 0, 1))
	put("advance_item", _item("NC-ADVANCE-RECOVERY", "Advance Payment", 1, 1))
	put("retention_item", _item("NC-RETENTION", "Retention Release", 1, 1))
	put("backcharge_item", _item("NC-BACKCHARGE", "Backcharge for Rework / Services", 1, 0))
	put("unbilled_retention_account", _account(company, "Unbilled Retention Receivable", _group(company, "Asset", debtors)))
	put("unbilled_retention_payable_account", _account(company, "Unbilled Retention Payable", _group(company, "Liability", creditors)))
	from neotec_construct.utils.zatca import detect
	z = detect()
	put("zatca_app", z["app"] or "")
	put("credit_note_reason_field", z["reason_field"] or "")
	s.flags.ignore_permissions = True
	s.save()
	return created


def before_uninstall():
	for dt, fields in custom_fields().items():
		for f in fields:
			name = frappe.db.get_value("Custom Field", {"dt": dt, "fieldname": f["fieldname"]})
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True)
