"""Shared helpers for Neotec Construct controllers."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from neotec_construct.utils import maths

SETTINGS = "Construct Settings"
TERM_FIELDS = ("retention_pct", "retention_cap_pct", "advance_amount", "advance_rate_pct",
               "advance_start_pct", "advance_full_by_pct")


def settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(field, default=None):
	value = frappe.db.get_single_value(SETTINGS, field)
	return default if value in (None, "") else value


def require_setting(field: str, label: str | None = None):
	value = setting(field)
	if not value:
		frappe.throw(_("Set {0} in Construct Settings first.").format(
			frappe.bold(_(label or frappe.unscrub(field)))), title=_("Configuration Needed"))
	return value


def next_number(doctype: str, field: str, filters: dict) -> int:
	"""Next running number within a scope (e.g. per project). Cancelled docs keep their number."""
	where = " and ".join(f"`{k}` = %({k})s" for k in filters) or "1=1"
	value = frappe.db.sql(f"select max(`{field}`) from `tab{doctype}` where {where}", filters)[0][0]
	return cint(value) + 1


def project_row(project: str, fields=None):
	fields = fields or ["*"]
	row = frappe.db.get_value("Construct Project", project, fields, as_dict=True)
	if not row:
		frappe.throw(_("Construct Project {0} not found").format(project))
	return row


def contract_value(project) -> float:
	p = project if isinstance(project, dict) else project_row(project, ["revised_value", "original_value"])
	return flt(p.get("revised_value")) or flt(p.get("original_value"))


def client_terms(project) -> maths.Terms:
	p = project if isinstance(project, dict) else project_row(project)
	m = {k: p.get(k) for k in TERM_FIELDS}
	m["contract_value"] = contract_value(p)
	return maths.Terms.from_mapping(m)


def weekend_days() -> tuple[int, ...]:
	names = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
	value = setting("weekend", "Friday,Saturday") or ""
	return tuple(names[n.strip()] for n in value.split(",") if n.strip() in names)


def ensure_editable_project(project: str):
	stage = frappe.db.get_value("Construct Project", project, "stage")
	if stage in ("Closed", "Cancelled"):
		frappe.throw(_("Project {0} is {1}; no further transactions are allowed.").format(project, _(stage)))


def boq_line_rows(names, fields):
	if not names:
		return {}
	rows = frappe.get_all("Construct BOQ Line", filters={"name": ("in", list(set(names)))}, fields=["name", *fields])
	return {r.name: r for r in rows}


def team_users(project: str, alerts_only=True) -> list[str]:
	filters = {"parent": project, "parenttype": "Construct Project"}
	if alerts_only:
		filters["receives_alerts"] = 1
	return [r.user for r in frappe.get_all("Construct Project Member", filters=filters, fields=["user"])]


def today():
	return getdate(frappe.utils.nowdate())
