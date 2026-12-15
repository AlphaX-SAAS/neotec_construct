frappe.listview_settings["Construct Valuation"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		const c = { Draft: "orange", Certified: "blue", Invoiced: "purple", "Partly Paid": "yellow", Paid: "green", Cancelled: "red" };
		return [__(doc.status), c[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
