// Copyright (c) 2026, Neotec and contributors

frappe.query_reports["Construct Subcontract Liability"] = {
	filters: [
		{fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Construct Project"},
	],
};
