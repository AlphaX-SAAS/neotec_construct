// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct BOQ Line", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.pct_complete) {
			frm.dashboard.add_progress(__("Progress"), [{ title: __("Executed"), width: Math.min(frm.doc.pct_complete, 100) + "%", progress_class: "progress-bar-success" }]);
		}
	},
	make_material_request(frm) {
		frm.call("make_material_request").then((r) => r.message && frappe.set_route("Form", "Material Request", r.message));
	},
	qty: (frm) => frm.set_value("amount", flt(frm.doc.qty) * flt(frm.doc.rate)),
	rate: (frm) => frm.set_value("amount", flt(frm.doc.qty) * flt(frm.doc.rate)),
});

frappe.ui.form.on("Construct Rate Buildup", {
	qty_per_unit: calc, unit_rate: calc, waste_pct: calc,
});

function calc(frm, cdt, cdn) {
	const r = locals[cdt][cdn];
	const per = flt(r.qty_per_unit) * flt(r.unit_rate) * (1 + flt(r.waste_pct) / 100);
	frappe.model.set_value(cdt, cdn, { cost_per_unit: per, total_cost: per * flt(frm.doc.qty) });
}
