// Copyright (c) 2026, Neotec and contributors

frappe.query_reports["Construct Advance and Retention Ledger"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project", get_query: () => ({ filters: { nc_is_construction: 1 } }) },
		{ fieldname: "side", label: __("Side"), fieldtype: "Select", options: "\nClient\nSubcontractor" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "gl_difference" && data && Math.abs(data.gl_difference || 0) > 0.01) value = `<span style="color:#c92a2a;font-weight:600">${value}</span>`;
		return value;
	},
};
