"""Client portal: which customers the logged-in website user represents."""

from __future__ import annotations

import frappe

from neotec_construct.utils import common


def user_customers(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	if user == "Guest":
		return []
	customers = set()
	if frappe.db.exists("DocType", "Portal User"):
		customers |= set(frappe.get_all("Portal User", filters={"user": user, "parenttype": "Customer"}, pluck="parent"))
	contacts = frappe.get_all("Contact", filters={"user": user}, pluck="name")
	if contacts:
		customers |= set(frappe.get_all("Dynamic Link", filters={"parent": ("in", contacts), "parenttype": "Contact",
		                                                         "link_doctype": "Customer"}, pluck="link_name"))
	return sorted(customers)


def require_project(name: str):
	customers = user_customers()
	project = common.project_row(name, ["name", "customer"])
	if not project or project.customer not in customers:
		raise frappe.PermissionError
	return project
