// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Variation", {
	setup(frm) {
		frm.set_query("boq_line", "lines", () => ({ filters: { project: frm.doc.project } }));
		frm.set_query("rfi", () => ({ filters: { project: frm.doc.project } }));
	},
	refresh(frm) {
		const colour = { Approved: "green", Rejected: "red", "Submitted to Client": "orange" }[frm.doc.client_status];
		if (colour && frm.doc.docstatus === 0) frm.page.set_indicator(__(frm.doc.client_status), colour);
	},
});

frappe.ui.form.on("Construct Variation Line", {
	boq_line(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		if (!r.boq_line) return;
		frappe.db.get_value("Construct BOQ Line", r.boq_line, ["qty", "rate", "budget_rate", "description", "uom"]).then(({ message: m }) =>
			frappe.model.set_value(cdt, cdn, { current_qty: m.qty, rate: m.rate, budget_rate: m.budget_rate, description: m.description, uom: m.uom }));
	},
	qty_change: line_amount, rate: line_amount,
});

function line_amount(frm, cdt, cdn) {
	const r = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "amount", flt(r.qty_change) * flt(r.rate));
}
