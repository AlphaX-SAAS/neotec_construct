"""Row-level access: site roles only see projects they are on the team of."""

from __future__ import annotations

import frappe

UNRESTRICTED = {"System Manager", "Construct Manager", "Quantity Surveyor", "Accounts Manager", "Accounts User", "Administrator"}
SITE_ROLES = {"Site Engineer", "HSE Officer", "QA/QC Engineer"}
PROJECT_FIELD = {"Project": "name", "Construct BOQ": "project", "Construct Sub Valuation": "project"}


def _restricted(user: str) -> bool:
	if user == "Administrator":
		return False
	roles = set(frappe.get_roles(user))
	return bool(roles & SITE_ROLES) and not (roles & UNRESTRICTED)


def user_projects(user: str) -> list[str]:
	return frappe.get_all("Construct Project Member", filters={"user": user, "parenttype": "Project", "parentfield": "nc_team"},
	                      pluck="parent", distinct=True)


def query_conditions(user=None, doctype=None, **kwargs):
	user = user or frappe.session.user
	if not _restricted(user):
		return ""
	field = PROJECT_FIELD.get(doctype, "project")
	projects = user_projects(user)
	values = ", ".join(frappe.db.escape(p) for p in projects) or "''"
	if doctype == "Project":  # non-construction projects keep ERPNext's own rules
		return f"(ifnull(`tabProject`.`nc_is_construction`, 0) = 0 or `tabProject`.`name` in ({values}))"
	return f"`tab{doctype}`.`{field}` in ({values})"


def has_permission(doc, ptype=None, user=None, **kwargs):
	user = user or frappe.session.user
	if not _restricted(user):
		return True
	if doc.doctype == "Project":
		if not doc.get("nc_is_construction"):
			return True
		project = doc.name
	else:
		project = doc.get("project")
		if not project and doc.doctype == "Construct Sub Valuation" and doc.get("subcontract"):
			project = frappe.db.get_value("Construct Subcontract", doc.subcontract, "project")
	if not project:
		return True  # new document: the link itself is permission checked
	return project in user_projects(user)


def has_app_permission():
	roles = set(frappe.get_roles())
	return bool(roles & ({"System Manager", "Construct Manager", "Quantity Surveyor"} | SITE_ROLES))
