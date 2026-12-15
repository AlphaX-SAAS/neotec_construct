// Copyright (c) 2026, Neotec and contributors

frappe.query_reports["Construct Portfolio Health"] = {
	filters: [
		{fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company")},
	],
};
