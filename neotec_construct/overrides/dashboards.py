"""Neotec Construct documents on ERPNext dashboards."""

from frappe import _


def _add(data, label, items):
	data.setdefault("transactions", []).append({"label": _(label), "items": items})
	return data


def project(data):
	data.setdefault("non_standard_fieldnames", {})["Construct Project"] = "erp_project"
	return _add(data, "Construction", ["Construct Project"])


def customer(data):
	return _add(data, "Construction", ["Construct Project", "Construct Valuation"])


def supplier(data):
	return _add(data, "Construction", ["Construct Subcontract", "Construct Sub Valuation", "Construct Plant Hire"])
