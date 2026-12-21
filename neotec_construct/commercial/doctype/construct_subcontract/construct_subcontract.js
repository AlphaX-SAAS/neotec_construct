// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Subcontract", {
	setup(frm) { frm.set_query("boq_line", "lines", () => ({ filters: { project: frm.doc.project } })); },
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		frm.add_custom_button(__("Valuation"), () => frappe.new_doc("Construct Sub Valuation", { subcontract: frm.doc.name }), __("Create"));
		if (flt(frm.doc.advance_amount) > 0) {
			frm.add_custom_button(__("Advance Invoice (from Subcontractor)"), () => frappe.prompt([
				{ fieldname: "amount", fieldtype: "Currency", label: __("Advance (excl. VAT)"), default: frm.doc.advance_amount, reqd: 1 },
				{ fieldname: "bill_no", fieldtype: "Data", label: __("Subcontractor Invoice No."), reqd: 1 },
				{ fieldname: "bill_date", fieldtype: "Date", label: __("Invoice Date"), reqd: 1 },
			], (v) => frappe.call({ method: "neotec_construct.utils.accounting.make_subcontract_advance_invoice",
				args: { subcontract: frm.doc.name, ...v }, freeze: true })
				.then((r) => r.message && frappe.set_route("Form", "Purchase Invoice", r.message)), __("Subcontractor Advance Invoice")), __("Create"));
		}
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
