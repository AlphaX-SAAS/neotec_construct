// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Sub Valuation", {
	setup(frm) { frm.set_query("subcontract", () => ({ filters: { docstatus: 1, status: ["in", ["Active", "Completed"]] } })); },
	subcontract(frm) { if (frm.doc.subcontract && !(frm.doc.lines || []).length) load(frm); },
	fetch_lines: load,
	refresh(frm) {
		if (frm.doc.purchase_invoice) frm.add_custom_button(__("Purchase Invoice"), () => frappe.set_route("Form", "Purchase Invoice", frm.doc.purchase_invoice), __("View"));
	},
});

function load(frm) {
	frm.call({ method: "fetch_items", doc: frm.doc, freeze: true }).then(() => { frm.dirty(); frm.refresh_field("lines"); });
}
