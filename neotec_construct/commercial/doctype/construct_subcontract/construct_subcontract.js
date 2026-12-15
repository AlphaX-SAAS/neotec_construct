// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Subcontract", {
	setup(frm) { frm.set_query("boq_line", "lines", () => ({ filters: { project: frm.doc.project } })); },
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		frm.add_custom_button(__("Valuation"), () => frappe.new_doc("Construct Sub Valuation", { subcontract: frm.doc.name }), __("Create"));
		frm.add_custom_button(__("Guarantee"), () => frappe.new_doc("Construct Guarantee", { project: frm.doc.project,
			direction: "Received from Subcontractor", subcontract: frm.doc.name }), __("Create"));
		["Completed", "Terminated", "Active"].filter((s) => s !== frm.doc.status).forEach((s) =>
			frm.add_custom_button(__(s), () => frm.call("set_status", { status: s }).then(() => frm.reload_doc()), __("Status")));
	},
});

frappe.ui.form.on("Construct Subcontract Line", {
	qty: amt, rate: amt,
});

function amt(frm, cdt, cdn) {
	const r = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "amount", flt(r.qty) * flt(r.rate));
}
