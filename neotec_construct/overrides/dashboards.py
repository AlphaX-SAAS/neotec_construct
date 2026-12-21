"""Neotec Construct documents on ERPNext dashboards."""

from frappe import _


def _add(data, label, items):
	data.setdefault("transactions", []).append({"label": _(label), "items": items})
	return data


def project(data):
	# every Construct document links to the standard Project through its `project` field
	_add(data, "Construction - Contract", ["Construct BOQ", "Construct Variation", "Construct Delay Event", "Construct Guarantee"])
	_add(data, "Construction - Site", ["Construct Site Diary", "Construct Plant Hire", "Construct RFI", "Construct NCR"])
	return _add(data, "Construction - Commercial", ["Construct Valuation", "Construct Subcontract", "Construct Retention Release"])


def customer(data):
	return _add(data, "Construction", ["Construct Valuation"])


def supplier(data):
	return _add(data, "Construction", ["Construct Subcontract", "Construct Sub Valuation", "Construct Plant Hire"])
