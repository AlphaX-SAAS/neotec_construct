// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Retention Release", {
	refresh(frm) { held(frm); },
	side: held, supplier: held, project: held, subcontract: held,
	setup(frm) { frm.set_query("subcontract", () => ({ filters: { project: frm.doc.project, docstatus: 1 } })); },
	release_pct(frm) { frm.set_value("release_amount", flt(frm.doc.balance_held) * flt(frm.doc.release_pct) / 100); },
});

function held(frm) {
	if (frm.doc.docstatus !== 0 || !frm.doc.project) return;
	const party = frm.doc.side === "Client" ? frm.doc.customer : frm.doc.supplier;
	if (!party) return;
	frappe.call("neotec_construct.api.retention_held", { project: frm.doc.project, side: frm.doc.side, party,
		subcontract: frm.doc.side === "Subcontractor" ? frm.doc.subcontract : null }).then((r) => {
		frm.set_value("balance_held", r.message || 0);
		if (!frm.doc.release_amount) frm.set_value("release_amount", flt(r.message) * flt(frm.doc.release_pct) / 100);
	});
}
