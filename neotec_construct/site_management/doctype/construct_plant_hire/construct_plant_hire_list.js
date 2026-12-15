frappe.listview_settings["Construct Plant Hire"] = {
	add_fields: ["status", "utilisation_pct"],
	get_indicator(doc) {
		if (doc.docstatus === 0) return [__("Draft"), "orange", "docstatus,=,0"];
		if (doc.status === "Off Hired") return [__("Off Hired"), "gray", "status,=,Off Hired"];
		return [__("On Hire") + (doc.utilisation_pct ? ` ${Math.round(doc.utilisation_pct)}%` : ""), flt(doc.utilisation_pct) < 50 ? "orange" : "green", "status,=,On Hire"];
	},
};
