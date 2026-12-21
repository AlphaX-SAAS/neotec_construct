"""The construction fields on the standard Project are consistent (no Frappe needed)."""

from neotec_construct import project_fields as pf


def test_all_custom_fields_are_prefixed_and_unique():
	defs = pf.custom_field_defs()
	names = [d["fieldname"] for d in defs]
	assert len(names) == len(set(names))
	assert all(n.startswith("nc_") for n in names)


def test_insert_after_chain_is_unbroken():
	defs = pf.custom_field_defs("notes")
	assert defs[0]["insert_after"] == "notes"
	for prev, cur in zip(defs, defs[1:], strict=False):
		assert cur["insert_after"] == prev["fieldname"]


def test_logical_names_map_to_standard_or_custom():
	assert pf.field("project_title") == "project_name"
	assert pf.field("start_date") == "expected_start_date"
	assert pf.field("completion_date") == "expected_end_date"
	assert pf.field("pct_complete") == "percent_complete"
	assert pf.field("retention_pct") == "nc_retention_pct"
	assert pf.field("is_construction") == "nc_is_construction"
	assert not set(pf.STANDARD) & set(pf.CUSTOM)


def test_unknown_key_raises():
	import pytest
	with pytest.raises(KeyError):
		pf.field("erp_project")


def test_currency_fields_follow_contract_currency():
	for f in pf.FIELDS:
		if f["fieldtype"] == "Currency":
			assert f["options"] == "nc_currency"
