frappe.listview_settings["Construct Site Diary"] = {
	add_fields: ["incidents", "total_headcount"],
	get_indicator(doc) {
		if (doc.docstatus === 0) return [__("Draft"), "orange", "docstatus,=,0"];
		if (doc.docstatus === 2) return [__("Cancelled"), "red", "docstatus,=,2"];
		if (cint(doc.incidents)) return [__("Incident"), "red", "incidents,>,0"];
		return [__("Submitted"), "green", "docstatus,=,1"];
	},
};
