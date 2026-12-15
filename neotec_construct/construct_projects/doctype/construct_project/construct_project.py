# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, cint, flt, getdate, nowdate

from neotec_construct.utils import common, maths

TEMPLATE_MAP = {
	"retention_pct": "retention_pct",
	"retention_cap_pct": "retention_cap_pct",
	"advance_rate_pct": "advance_rate_pct",
	"advance_start_pct": "advance_start_pct",
	"advance_full_by_pct": "advance_full_by_pct",
	"payment_days": "payment_days",
	"defects_months": "defects_months",
	"vat_pct": "vat_pct",
	"ld_cap_pct": "ld_cap_pct",
	"measurement_basis": "measurement_basis",
}


class ConstructProject(Document):
	def validate(self):
		if getdate(self.completion_date) < getdate(self.start_date):
			frappe.throw(_("Contract completion cannot be before commencement."))
		if not self.currency:
			self.currency = frappe.get_cached_value("Company", self.company, "default_currency")
		self._apply_template()
		self._validate_stage()
		self._dates()
		self._values()
		self._validate_team()

	def _apply_template(self):
		if not self.contract_template or not self.has_value_changed("contract_template"):
			return
		t = frappe.get_cached_doc("Construct Contract Template", self.contract_template)
		self.contract_form = t.contract_form
		for target, source in TEMPLATE_MAP.items():
			self.set(target, t.get(source))
		self.apply_value_based_terms(save=False)

	def apply_value_based_terms(self, save=True):
		"""Advance and delay-damage amounts follow the contract value once it is known."""
		if not self.contract_template:
			return
		t = frappe.get_cached_doc("Construct Contract Template", self.contract_template)
		value = common.contract_value(self.as_dict())
		if not value:
			return
		changed = False
		if not flt(self.advance_amount) and flt(t.advance_pct):
			self.advance_amount = maths.r2(value * flt(t.advance_pct) / 100)
			changed = True
		if not flt(self.ld_rate_per_day) and flt(t.ld_pct_per_day):
			self.ld_rate_per_day = maths.r2(value * flt(t.ld_pct_per_day) / 100)
			changed = True
		if changed and save:
			self.flags.ignore_permissions = True
			self.save()

	def _validate_stage(self):
		if self.is_new() or not self.has_value_changed("stage"):
			return
		before = self.get_doc_before_save()
		if before and not maths.stage_allowed(before.stage, self.stage):
			frappe.throw(_("A project cannot move from {0} to {1}.").format(_(before.stage), _(self.stage)))

	def _dates(self):
		self.extension_days = cint(self.extension_days)
		self.revised_completion_date = add_days(self.completion_date, self.extension_days)
		if self.substantial_completion_date and cint(self.defects_months):
			self.defects_end_date = add_months(self.substantial_completion_date, cint(self.defects_months))

	def _values(self):
		self.revised_value = maths.r2(flt(self.original_value) + flt(self.approved_variations))
		if flt(self.revised_value):
			self.planned_margin_pct = maths.percent(flt(self.revised_value) - flt(self.budget_cost), self.revised_value)

	def _validate_team(self):
		seen = set()
		for row in self.team:
			if row.user in seen:
				frappe.throw(_("Row {0}: {1} is already in the team.").format(row.idx, row.user))
			seen.add(row.user)

	def after_insert(self):
		self._create_erp_links()

	def on_update(self):
		self._sync_erp_project()

	def on_trash(self):
		for dt in ("Construct Valuation", "Construct Site Diary", "Construct Subcontract"):
			if frappe.db.exists(dt, {"project": self.name, "docstatus": 1}):
				frappe.throw(_("Submitted {0} documents exist for this project; cancel them first.").format(_(dt)))
		if self.boq:
			frappe.db.delete("Construct BOQ Line", {"boq": self.boq})
			frappe.delete_doc("Construct BOQ", self.boq, ignore_permissions=True, force=True)

	# ------------------------------------------------------------------ ERPNext links
	def _create_erp_links(self):
		updates = {}
		if not self.cost_center and cint(common.setting("create_cost_center", 1)):
			updates["cost_center"] = self._make_cost_center()
		if not self.erp_project:
			p = frappe.new_doc("Project")
			p.project_name = self._erp_project_name()
			p.company = self.company
			p.customer = self.customer
			p.expected_start_date = self.start_date
			p.expected_end_date = self.revised_completion_date or self.completion_date
			if frappe.db.exists("Project Type", "Construction"):
				p.project_type = "Construction"
			if updates.get("cost_center") or self.cost_center:
				p.cost_center = updates.get("cost_center") or self.cost_center
			if p.meta.has_field("construct_project"):
				p.construct_project = self.name
			p.flags.ignore_permissions = True
			p.insert()
			updates["erp_project"] = p.name
		if not self.boq:
			boq = frappe.get_doc({"doctype": "Construct BOQ", "project": self.name, "sections": [
				{"section_code": "A", "section_title": _("Preliminaries"), "discipline": "Preliminaries"}]})
			boq.flags.ignore_permissions = True
			boq.insert()
			updates["boq"] = boq.name
		if updates:
			self.db_set(updates, update_modified=False)

	def _erp_project_name(self):
		base = f"{self.project_code} - {self.project_title}" if self.project_code else self.project_title
		name, i = base[:130], 1
		while frappe.db.exists("Project", {"project_name": name}):
			i += 1
			name = f"{base[:125]} ({i})"
		return name

	def _make_cost_center(self):
		parent = frappe.db.get_value("Cost Center", {"company": self.company, "is_group": 1, "parent_cost_center": ("in", ("", None))}, "name") \
			or frappe.db.get_value("Cost Center", {"company": self.company, "is_group": 1}, "name")
		if not parent:
			return None
		cc_name = (self.project_code or self.name)[:100]
		abbr = frappe.get_cached_value("Company", self.company, "abbr")
		existing = frappe.db.exists("Cost Center", f"{cc_name} - {abbr}")
		if existing:
			return existing
		cc = frappe.get_doc({"doctype": "Cost Center", "cost_center_name": cc_name, "company": self.company,
		                     "parent_cost_center": parent, "is_group": 0})
		cc.flags.ignore_permissions = True
		cc.insert()
		return cc.name

	def _sync_erp_project(self):
		if not self.erp_project or not frappe.db.exists("Project", self.erp_project):
			return
		status = {"Closed": "Completed", "Cancelled": "Cancelled"}.get(self.stage, "Open")
		frappe.db.set_value("Project", self.erp_project, {
			"customer": self.customer,
			"expected_start_date": self.start_date,
			"expected_end_date": self.revised_completion_date,
			"status": status,
			"percent_complete": flt(self.pct_complete),
		}, update_modified=False)

	# ------------------------------------------------------------------ actions
	@frappe.whitelist()
	def set_stage(self, stage: str, on_date: str | None = None):
		frappe.only_for(("Construct Manager", "System Manager"))
		on_date = getdate(on_date or nowdate())
		if not maths.stage_allowed(self.stage, stage):
			frappe.throw(_("A project cannot move from {0} to {1}.").format(_(self.stage), _(stage)))
		if stage == "Execution" and self.boq and frappe.db.get_value("Construct BOQ", self.boq, "status") != "Approved":
			frappe.msgprint(_("The BOQ is not approved yet. Approve it to lock contract quantities."), indicator="orange")
		if stage == "Substantial Completion":
			self.substantial_completion_date = on_date
		if stage == "Closed":
			if cint(common.setting("block_close_with_open_snags", 1)) and frappe.db.count(
					"Construct Snag", {"project": self.name, "status": ("in", ("Open", "Fixed"))}):
				frappe.throw(_("Open snags remain on this project. Verify or reject them before closing."))
			self.closed_on = on_date
		self.stage = stage
		self.save()
		return self.stage

	@frappe.whitelist()
	def refresh_figures(self):
		from neotec_construct.utils.costing import refresh_project
		refresh_project(self.name)
		return True
