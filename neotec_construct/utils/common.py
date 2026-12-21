"""Shared helpers for Neotec Construct controllers."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from neotec_construct import project_fields as pf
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


# --------------------------------------------------------------------------- the standard Project
ALL_KEYS = tuple(list(pf.STANDARD) + [k for k in pf.CUSTOM])


def project_row(project: str, fields=None, require_construction=True):
	"""Read an ERPNext Project as a dict keyed by logical names (``retention_pct``, ``stage``, ...)."""
	keys = list(fields or ALL_KEYS)
	if "name" not in keys:
		keys.append("name")
	if "is_construction" not in keys:
		keys.append("is_construction")
	raw = frappe.db.get_value("Project", project, [pf.field(k) for k in keys], as_dict=True)
	row = frappe._dict({k: raw.get(pf.field(k)) for k in keys}) if raw else None
	if not row:
		frappe.throw(_("Project {0} not found").format(project))
	if require_construction and not cint(row.is_construction):
		frappe.throw(_("Project {0} is not marked as a Construction Contract.").format(project),
		             title=_("Not a Construction Project"))
	if "currency" in keys and not row.get("currency") and row.get("company"):
		row.currency = frappe.get_cached_value("Company", row.company, "default_currency")
	return row


def set_project(project: str, values: dict, update_modified=False):
	"""Write logical-name values straight to the Project row (no controller run)."""
	frappe.db.set_value("Project", project, {pf.field(k): v for k, v in values.items()}, update_modified=update_modified)


def project_value(project: str, key: str):
	return frappe.db.get_value("Project", project, pf.field(key))


def construction_projects(filters: dict | None = None, fields=("name",), order_by="modified desc", limit=None) -> list:
	"""Construction projects with logical-name filters and fields."""
	f = {pf.field("is_construction"): 1}
	for k, v in (filters or {}).items():
		f[pf.field(k)] = v
	rows = frappe.get_all("Project", filters=f, fields=[pf.field(k) for k in fields], order_by=order_by, limit=limit)
	return [frappe._dict({k: r.get(pf.field(k)) for k in fields}) for r in rows]


def extend_project_time(project: str, days: int):
	"""Add (or remove) granted extension days; the Project hook recomputes the revised completion date."""
	if not days:
		return
	doc = frappe.get_doc("Project", project)
	doc.set(pf.field("extension_days"), cint(doc.get(pf.field("extension_days"))) + int(days))
	doc.flags.ignore_permissions = True
	doc.save()


def is_construction(project: str | None) -> bool:
	return bool(project) and bool(cint(frappe.db.get_value("Project", project, pf.field("is_construction"))))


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
	if not is_construction(project):
		frappe.throw(_("Project {0} is not marked as a Construction Contract.").format(project))
	stage = project_value(project, "stage")
	if stage in ("Closed", "Cancelled"):
		frappe.throw(_("Project {0} is {1}; no further transactions are allowed.").format(project, _(stage)))


def boq_line_rows(names, fields):
	if not names:
		return {}
	rows = frappe.get_all("Construct BOQ Line", filters={"name": ("in", list(set(names)))}, fields=["name", *fields])
	return {r.name: r for r in rows}


def team_users(project: str, alerts_only=True) -> list[str]:
	filters = {"parent": project, "parenttype": "Project", "parentfield": pf.field("team")}
	if alerts_only:
		filters["receives_alerts"] = 1
	return [r.user for r in frappe.get_all("Construct Project Member", filters=filters, fields=["user"])]


def today():
	return getdate(frappe.utils.nowdate())
