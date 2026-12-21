"""Construction behaviour on the standard ERPNext Project (doc_events + form actions).

Runs only for projects with "Construction Contract" ticked (``nc_is_construction``); every other
ERPNext project is left exactly as ERPNext handles it.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, getdate, nowdate

from neotec_construct import project_fields as pf
from neotec_construct.utils import common, maths

TEMPLATE_MAP = {
	"retention_pct": "retention_pct", "retention_cap_pct": "retention_cap_pct", "advance_rate_pct": "advance_rate_pct",
	"advance_start_pct": "advance_start_pct", "advance_full_by_pct": "advance_full_by_pct", "payment_days": "payment_days",
	"defects_months": "defects_months", "vat_pct": "vat_pct", "ld_cap_pct": "ld_cap_pct", "measurement_basis": "measurement_basis",
}
TRANSACTION_DOCTYPES = ("Construct Valuation", "Construct Site Diary", "Construct Subcontract", "Construct Variation",
                        "Construct Plant Hire", "Construct Retention Release")
F = pf.field


def _get(doc, key):
	return doc.get(F(key))


def _set(doc, key, value):
	doc.set(F(key), value)


# =========================================================================== doc_events
def validate(doc, method=None):
	before = doc.get_doc_before_save()
	if not cint(_get(doc, "is_construction")):
		if before and cint(before.get(F("is_construction"))) and _has_transactions(doc.name):
			frappe.throw(_("This project has construction transactions; it must stay a Construction Contract."))
		return
	if not doc.expected_start_date or not doc.expected_end_date:
		frappe.throw(_("A construction project needs Expected Start (commencement) and Expected End (contract completion) dates."))
	if getdate(doc.expected_end_date) < getdate(doc.expected_start_date):
		frappe.throw(_("Contract completion cannot be before commencement."))
	if not doc.customer:
		frappe.throw(_("Set the client (Customer) for a construction project."))
	_set(doc, "currency", frappe.get_cached_value("Company", doc.company, "default_currency"))
	if not doc.project_type and frappe.db.exists("Project Type", "Construction"):
		doc.project_type = "Construction"
	if doc.meta.has_field("percent_complete_method"):
		doc.percent_complete_method = "Manual"
	if not _get(doc, "stage"):
		_set(doc, "stage", "Tendering")
	_apply_template(doc, before)
	_validate_stage(doc, before)
	_lock_retention_timing(doc, before)
	_dates(doc)
	_values(doc)
	_validate_team(doc)


def on_update(doc, method=None):
	if not cint(_get(doc, "is_construction")):
		return
	updates = {}
	if not doc.cost_center and cint(common.setting("create_cost_center", 1)):
		cc = _make_cost_center(doc)
		if cc:
			updates["cost_center"] = cc
	if not _get(doc, "boq") or not frappe.db.exists("Construct BOQ", _get(doc, "boq")):
		existing = frappe.db.get_value("Construct BOQ", {"project": doc.name}, "name")
		if not existing:
			boq = frappe.get_doc({"doctype": "Construct BOQ", "project": doc.name, "sections": [
				{"section_code": "A", "section_title": _("Preliminaries"), "discipline": "Preliminaries"}]})
			boq.flags.ignore_permissions = True
			boq.insert()
			existing = boq.name
		updates[F("boq")] = existing
	if updates:
		doc.db_set(updates, update_modified=False)


def on_trash(doc, method=None):
	if not cint(_get(doc, "is_construction")):
		return
	for dt in TRANSACTION_DOCTYPES:
		if frappe.db.exists(dt, {"project": doc.name, "docstatus": 1}):
			frappe.throw(_("Submitted {0} documents exist for this project; cancel them first.").format(_(dt)))
	boq = _get(doc, "boq") or frappe.db.get_value("Construct BOQ", {"project": doc.name}, "name")
	if boq and frappe.db.exists("Construct BOQ", boq):
		frappe.db.delete("Construct BOQ Line", {"boq": boq})
		frappe.delete_doc("Construct BOQ", boq, ignore_permissions=True, force=True)


# =========================================================================== validation helpers
def _has_transactions(project):
	return any(frappe.db.exists(dt, {"project": project}) for dt in TRANSACTION_DOCTYPES)


def _apply_template(doc, before):
	tmpl = _get(doc, "contract_template")
	if not tmpl or (before and before.get(F("contract_template")) == tmpl):
		return
	t = frappe.get_cached_doc("Construct Contract Template", tmpl)
	_set(doc, "contract_form", t.contract_form)
	for target, source in TEMPLATE_MAP.items():
		_set(doc, target, t.get(source))
	apply_value_based_terms(doc, save=False)


def apply_value_based_terms(doc, save=True):
	"""Advance and delay-damage amounts follow the contract value once it is known."""
	if isinstance(doc, str):
		doc = frappe.get_doc("Project", doc)
	tmpl = _get(doc, "contract_template")
	if not tmpl:
		return
	t = frappe.get_cached_doc("Construct Contract Template", tmpl)
	value = flt(_get(doc, "revised_value")) or flt(_get(doc, "original_value"))
	if not value:
		return
	changed = False
	if not flt(_get(doc, "advance_amount")) and flt(t.advance_pct):
		_set(doc, "advance_amount", maths.r2(value * flt(t.advance_pct) / 100))
		changed = True
	if not flt(_get(doc, "ld_rate_per_day")) and flt(t.ld_pct_per_day):
		_set(doc, "ld_rate_per_day", maths.r2(value * flt(t.ld_pct_per_day) / 100))
		changed = True
	if changed and save:
		doc.flags.ignore_permissions = True
		doc.save()


def _lock_retention_timing(doc, before):
	if not before or (before.get(F("retention_vat_timing")) or "") == (_get(doc, "retention_vat_timing") or ""):
		return
	if frappe.db.exists("Construct Valuation", {"project": doc.name, "docstatus": 1}):
		frappe.throw(_("Retention VAT timing cannot change after the first valuation is submitted."))


def _validate_stage(doc, before):
	if not before or not cint(before.get(F("is_construction"))):
		return
	old, new = before.get(F("stage")) or "Tendering", _get(doc, "stage")
	if old != new and not maths.stage_allowed(old, new):
		frappe.throw(_("A project cannot move from {0} to {1}.").format(_(old), _(new)))
	if old != new:
		doc.status = {"Closed": "Completed", "Cancelled": "Cancelled"}.get(new, "Open")


def _dates(doc):
	ext = cint(_get(doc, "extension_days"))
	_set(doc, "extension_days", ext)
	_set(doc, "revised_completion_date", add_days(doc.expected_end_date, ext))
	if _get(doc, "substantial_completion_date") and cint(_get(doc, "defects_months")):
		_set(doc, "defects_end_date", add_months(_get(doc, "substantial_completion_date"), cint(_get(doc, "defects_months"))))


def _values(doc):
	revised = maths.r2(flt(_get(doc, "original_value")) + flt(_get(doc, "approved_variations")))
	_set(doc, "revised_value", revised)
	if revised:
		_set(doc, "planned_margin_pct", round(maths.percent(revised - flt(_get(doc, "budget_cost")), revised), 2))


def _validate_team(doc):
	seen = set()
	for row in doc.get(F("team")) or []:
		if row.user in seen:
			frappe.throw(_("Team row {0}: {1} is already in the team.").format(row.idx, row.user))
		seen.add(row.user)


def _make_cost_center(doc):
	parent = frappe.db.get_value("Cost Center", {"company": doc.company, "is_group": 1, "parent_cost_center": ("in", ("", None))}, "name") \
		or frappe.db.get_value("Cost Center", {"company": doc.company, "is_group": 1}, "name")
	if not parent:
		return None
	cc_name = (_get(doc, "project_code") or doc.name)[:100]
	abbr = frappe.get_cached_value("Company", doc.company, "abbr")
	existing = frappe.db.exists("Cost Center", f"{cc_name} - {abbr}")
	if existing:
		return existing
	cc = frappe.get_doc({"doctype": "Cost Center", "cost_center_name": cc_name, "company": doc.company,
	                     "parent_cost_center": parent, "is_group": 0})
	cc.flags.ignore_permissions = True
	cc.insert()
	return cc.name


# =========================================================================== form actions
@frappe.whitelist()
def set_stage(project: str, stage: str, on_date: str | None = None):
	frappe.only_for(("Construct Manager", "System Manager"))
	doc = frappe.get_doc("Project", project)
	doc.check_permission("write")
	if not cint(_get(doc, "is_construction")):
		frappe.throw(_("Tick Construction Contract first."))
	on_date = getdate(on_date or nowdate())
	current = _get(doc, "stage") or "Tendering"
	if not maths.stage_allowed(current, stage):
		frappe.throw(_("A project cannot move from {0} to {1}.").format(_(current), _(stage)))
	boq = _get(doc, "boq")
	if stage == "Execution" and boq and frappe.db.get_value("Construct BOQ", boq, "status") != "Approved":
		frappe.msgprint(_("The BOQ is not approved yet. Approve it to lock contract quantities."), indicator="orange")
	if stage == "Substantial Completion":
		_set(doc, "substantial_completion_date", on_date)
	if stage == "Closed":
		if cint(common.setting("block_close_with_open_snags", 1)) and frappe.db.count(
				"Construct Snag", {"project": project, "status": ("in", ("Open", "Fixed"))}):
			frappe.throw(_("Open snags remain on this project. Verify or reject them before closing."))
		_set(doc, "closed_on", on_date)
		if doc.meta.has_field("actual_end_date"):
			doc.actual_end_date = on_date
	if stage == "Execution" and doc.meta.has_field("actual_start_date") and not doc.actual_start_date:
		doc.actual_start_date = on_date
	_set(doc, "stage", stage)
	doc.save()
	return stage


@frappe.whitelist()
def refresh_figures(project: str):
	frappe.has_permission("Project", "read", project, throw=True)
	from neotec_construct.utils.costing import refresh_project
	return refresh_project(project)
