// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Submittal", {
	setup(frm) { frm.set_query("boq_line", () => ({ filters: { project: frm.doc.project } })); },
	refresh(frm) {
		if (frm.doc.procurement_risk) frm.dashboard.set_headline(__("Order by {0} to meet the site date - not yet approved.", [frappe.datetime.str_to_user(frm.doc.order_by)]), "red");
		if (["Revise and Resubmit", "Rejected"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Next Revision"), () => frm.call("make_revision").then((r) => frappe.set_route("Form", frm.doctype, r.message)));
		}
	},
});
