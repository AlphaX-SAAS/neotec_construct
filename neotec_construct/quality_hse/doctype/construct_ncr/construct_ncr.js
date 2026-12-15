// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct NCR", {
	setup(frm) {
		frm.set_query("boq_line", () => ({ filters: { project: frm.doc.project } }));
		frm.set_query("subcontract", () => ({ filters: { project: frm.doc.project, docstatus: 1 } }));
	},
	refresh(frm) {
		if (frm.doc.backcharged_in) frm.dashboard.set_headline(__("Backcharge deducted in {0}", [frm.doc.backcharged_in]), "blue");
	},
});
