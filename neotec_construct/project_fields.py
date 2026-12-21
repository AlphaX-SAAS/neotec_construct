"""Construction fields carried on the standard ERPNext Project.

Neotec Construct has no project DocType of its own: a construction job *is* an ERPNext Project
with "Construction Contract" ticked. This module is the single list of the custom fields it adds
(all prefixed ``nc_``) and the map from the logical names used in code to the real fieldnames.

Pure data - no Frappe imports - so install, migration patch, controllers and verify_tree.py share it.
"""

from __future__ import annotations

PREFIX = "nc_"

# logical name -> standard ERPNext Project field (used instead of a custom field)
STANDARD = {
	"name": "name",
	"project_title": "project_name",
	"customer": "customer",
	"company": "company",
	"cost_center": "cost_center",
	"start_date": "expected_start_date",
	"completion_date": "expected_end_date",
	"pct_complete": "percent_complete",
	"project_type": "project_type",
	"status": "status",
}

STAGES = "Tendering\nMobilising\nExecution\nSuspended\nSubstantial Completion\nDefects Period\nClosed\nCancelled"
SHOW = "eval:doc.nc_is_construction"


def _f(key, fieldtype, label, options=None, **kw):
	d = {"key": key, "fieldtype": fieldtype, "label": label}
	if options is not None:
		d["options"] = options
	d.update(kw)
	return d


def _cur(key, label, **kw):
	return _f(key, "Currency", label, "nc_currency", **kw)


def _ro(key, fieldtype, label, options=None, **kw):
	return _f(key, fieldtype, label, options, read_only=1, no_copy=1, **kw)


# Order matters: it is the on-screen order on the Project form ("Construction" tab).
FIELDS = [
	_f("tab", "Tab Break", "Construction"),
	_f("is_construction", "Check", "Construction Contract",
	   description="Tick to manage this project with Neotec Construct (BOQ, site diaries, valuations, retention)."),
	_f("sb_contract", "Section Break", "Contract", depends_on=SHOW),
	_f("project_title_ar", "Data", "Project Title (Arabic)"),
	_f("project_code", "Data", "Project Code", in_standard_filter=1),
	_ro("stage", "Select", "Construction Stage", STAGES, default="Tendering", in_list_view=1, in_standard_filter=1),
	_f("consultant", "Data", "Consultant / Engineer"),
	_f("contract_ref", "Data", "Contract Reference"),
	_f("cb_contract", "Column Break", None),
	_f("contract_template", "Link", "Contract Template", "Construct Contract Template"),
	_ro("contract_form", "Data", "Contract Form"),
	_f("measurement_basis", "Select", "Measurement Basis", "Remeasurement\nLump Sum", default="Remeasurement"),
	_ro("currency", "Link", "Contract Currency", "Currency"),
	_ro("boq", "Link", "BOQ", "Construct BOQ"),
	_f("sb_site", "Section Break", "Site", depends_on=SHOW, collapsible=1),
	_f("site_address", "Small Text", "Site Address"),
	_f("city", "Data", "City"),
	_f("cb_site", "Column Break", None),
	_f("latitude", "Float", "Latitude", precision="6"),
	_f("longitude", "Float", "Longitude", precision="6"),
	_f("sb_programme", "Section Break", "Programme",
	   description="Commencement and contract completion are the project's Expected Start and Expected End dates.",
	   depends_on=SHOW),
	_f("award_date", "Date", "Award Date"),
	_ro("revised_completion_date", "Date", "Revised Completion"),
	_ro("extension_days", "Int", "Extension Granted (days)"),
	_f("cb_programme", "Column Break", None),
	_ro("substantial_completion_date", "Date", "Substantial Completion"),
	_f("defects_months", "Int", "Defects Period (months)", default="12"),
	_ro("defects_end_date", "Date", "Defects Period Ends"),
	_ro("closed_on", "Date", "Closed On"),
	_f("sb_commercial", "Section Break", "Contract Value", depends_on=SHOW),
	_cur("original_value", "Original Contract Value", read_only=1, no_copy=1),
	_cur("approved_variations", "Approved Variations", read_only=1, no_copy=1),
	_cur("revised_value", "Revised Contract Value", read_only=1, no_copy=1, bold=1),
	_cur("pending_variations", "Pending Variations", read_only=1, no_copy=1),
	_f("cb_commercial", "Column Break", None),
	_cur("budget_cost", "Budget Cost", read_only=1, no_copy=1),
	_ro("planned_margin_pct", "Percent", "Planned Margin %"),
	_f("vat_pct", "Percent", "VAT %", default="15"),
	_f("payment_days", "Int", "Payment Terms (days)", default="56"),
	_f("sb_terms", "Section Break", "Retention, Advance and Delay Damages", depends_on=SHOW, collapsible=1),
	_f("retention_pct", "Percent", "Retention %"),
	_f("retention_cap_pct", "Percent", "Retention Cap (% of Contract)"),
	_cur("ld_rate_per_day", "Delay Damages per Day"),
	_f("ld_cap_pct", "Percent", "Delay Damages Cap %"),
	_f("cb_terms", "Column Break", None),
	_cur("advance_amount", "Advance Payment"),
	_f("advance_rate_pct", "Percent", "Advance Recovery Rate %"),
	_f("advance_start_pct", "Percent", "Start Recovery at % Valued"),
	_f("advance_full_by_pct", "Percent", "Fully Recovered by % Valued"),
	_cur("advance_invoiced", "Advance Invoiced (net of VAT)", read_only=1, no_copy=1),
	_f("retention_vat_timing", "Select", "Retention VAT Timing", "\nOn Invoice\nOn Release",
	   description="Blank uses Construct Settings. Fixed once the first valuation is submitted."),
	_f("sb_performance", "Section Break", "Performance and Health", depends_on=SHOW),
	_ro("health_score", "Float", "Health Score", precision="1"),
	_ro("health_band", "Select", "Health", "\nOn Track\nWatch\nAt Risk\nCritical", in_standard_filter=1),
	_ro("health_drivers", "Small Text", "What Drives the Score"),
	_ro("pct_planned", "Percent", "Planned Progress %"),
	_f("cb_perf1", "Column Break", None),
	_ro("spi", "Float", "SPI", precision="3"),
	_ro("cpi", "Float", "CPI", precision="3"),
	_cur("earned_value", "Earned Value", read_only=1, no_copy=1),
	_cur("valued_to_date", "Valued to Date", read_only=1, no_copy=1),
	_f("cb_perf2", "Column Break", None),
	_cur("actual_cost", "Actual Cost", read_only=1, no_copy=1),
	_cur("committed_cost", "Open Commitments", read_only=1, no_copy=1),
	_cur("eac", "Estimate at Completion", read_only=1, no_copy=1),
	_ro("last_refreshed", "Datetime", "Figures Refreshed"),
	_f("sb_team", "Section Break", "Site Team and Milestones", depends_on=SHOW, collapsible=1),
	_f("team", "Table", "Project Team", "Construct Project Member"),
	_f("milestones", "Table", "Contract Milestones", "Construct Project Milestone"),
]

LAYOUT = ("Tab Break", "Section Break", "Column Break")
CUSTOM = {f["key"]: PREFIX + f["key"] for f in FIELDS if f["fieldtype"] not in LAYOUT}
CUSTOM["is_construction"] = PREFIX + "is_construction"


def field(key: str) -> str:
	"""Real Project fieldname for a logical key (``retention_pct`` -> ``nc_retention_pct``)."""
	if key in STANDARD:
		return STANDARD[key]
	if key in CUSTOM:
		return CUSTOM[key]
	raise KeyError(f"Unknown project field: {key}")


def custom_field_defs(insert_after: str = "notes") -> list[dict]:
	"""Frappe Custom Field dicts, chained in display order."""
	out, prev = [], insert_after
	for f in FIELDS:
		d = {k: v for k, v in f.items() if k != "key"}
		d["fieldname"] = PREFIX + f["key"]
		d["insert_after"] = prev
		d.setdefault("label", None)
		if d["label"] is None:
			d.pop("label")
		out.append(d)
		prev = d["fieldname"]
	return out
