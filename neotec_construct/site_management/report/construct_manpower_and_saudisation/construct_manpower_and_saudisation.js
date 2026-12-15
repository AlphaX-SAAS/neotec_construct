// Copyright (c) 2026, Neotec and contributors

frappe.query_reports["Construct Manpower and Saudisation"] = {
	filters: [
		{fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Construct Project"},
		{fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -1)},
		{fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today()},
	],
};
