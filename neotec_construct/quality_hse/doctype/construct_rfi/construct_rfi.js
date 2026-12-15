// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct RFI", {
	setup(frm) { frm.set_query("boq_line", () => ({ filters: { project: frm.doc.project } })); },
	refresh(frm) {
		if (frm.doc.overdue) frm.dashboard.set_headline(__("Response overdue ({0} days open)", [frm.doc.days_open]), "red");
		if (!frm.is_new() && (frm.doc.cost_impact || frm.doc.time_impact) && !frm.doc.variation) {
			frm.add_custom_button(__("Variation"), () => frm.call("make_variation").then((r) => {
				const doc = frappe.model.sync(r.message)[0];
				frappe.set_route("Form", doc.doctype, doc.name);
			}), __("Create"));
		}
	},
});
