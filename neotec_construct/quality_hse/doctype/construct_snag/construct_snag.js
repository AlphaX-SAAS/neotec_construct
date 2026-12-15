// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Snag", {
	setup(frm) { frm.set_query("subcontract", () => ({ filters: { project: frm.doc.project, docstatus: 1 } })); },
});
