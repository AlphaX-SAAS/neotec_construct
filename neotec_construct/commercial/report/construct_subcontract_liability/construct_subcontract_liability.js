// Copyright (c) 2026, Neotec and contributors

frappe.query_reports["Construct Subcontract Liability"] = {
	filters: [
		{fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project", get_query: () => ({ filters: { nc_is_construction: 1 } })},
	],
};
