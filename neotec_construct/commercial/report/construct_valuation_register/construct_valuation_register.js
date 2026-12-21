// Copyright (c) 2026, Neotec and contributors

frappe.query_reports["Construct Valuation Register"] = {
	filters: [
		{fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company")},
		{fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project", get_query: () => ({ filters: { nc_is_construction: 1 } })},
		{fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -1)},
		{fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today()},
	],
};
