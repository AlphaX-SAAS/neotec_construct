// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Valuation", {
	refresh(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.project) {
			frm.add_custom_button(__("Include All BOQ Lines"), () => fetch(frm, 1), __("Tools"));
		}
		if (frm.doc.sales_invoice) frm.add_custom_button(__("Sales Invoice"), () => frappe.set_route("Form", "Sales Invoice", frm.doc.sales_invoice), __("View"));
		if (frm.doc.retention_entry) frm.add_custom_button(__("Retention Entry"), () => frappe.set_route("Form", "Journal Entry", frm.doc.retention_entry), __("View"));
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("All Invoices and Credit Notes"), () => frappe.set_route("List", "Sales Invoice", { construct_valuation: frm.doc.name }), __("View"));
		}
		if (frm.doc.docstatus === 1 && frm.doc.sales_invoice && !frm.doc.reversal_credit_note) {
			frappe.db.get_value("Sales Invoice", frm.doc.sales_invoice, "docstatus").then(({ message }) => {
				if (message && message.docstatus === 1) {
					frm.add_custom_button(__("Reverse with Credit Note"), () => frappe.confirm(
						__("Create a credit note for the whole tax invoice (and debit notes reinstating any advance recovered)? Submit them, then cancel this valuation."),
						() => frm.call("make_reversal").then((r) => {
							frappe.msgprint(__("Drafts created: {0}", [(r.message || []).join(", ")]));
							frm.reload_doc();
						})), __("Actions"));
				}
			});
		}
		if (frm.doc.docstatus === 1) statement(frm);
	},
	fetch_lines: (frm) => fetch(frm, 0),
	project(frm) { if (frm.doc.project && !(frm.doc.lines || []).length) fetch(frm, 0); },
});

frappe.ui.form.on("Construct Valuation Line", {
	applied_qty(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		if (!flt(r.certified_qty)) frappe.model.set_value(cdt, cdn, "certified_qty", r.applied_qty);
	},
	certified_qty(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		const cum = flt(r.certified_qty) * flt(r.rate), prev = flt(r.prev_qty) * flt(r.rate);
		frappe.model.set_value(cdt, cdn, { cum_amount: cum, period_amount: cum - prev, period_qty: flt(r.certified_qty) - flt(r.prev_qty) });
	},
});

function fetch(frm, include_zero) {
	if (frm.is_new() && !frm.doc.project) return;
	frm.call({ method: "fetch_progress", doc: frm.doc, args: { include_zero }, freeze: true }).then(() => {
		frm.dirty(); frm.refresh_field("lines");
	});
}

function statement(frm) {
	const c = (v) => format_currency(v || 0, frm.doc.currency);
	const row = (label, p, t, d) => `<tr><td>${label}</td><td class="text-right">${c(p)}</td><td class="text-right"><b>${c(t)}</b></td><td class="text-right">${c(d)}</td></tr>`;
	const d = frm.doc;
	frm.dashboard.add_section(`<table class="table table-sm nc-table"><thead><tr><th></th><th class="text-right">${__("Previous")}</th>
		<th class="text-right">${__("This Period")}</th><th class="text-right">${__("To Date")}</th></tr></thead><tbody>
		${row(__("Gross value"), d.prev_gross, d.gross_this, d.gross_cum)}
		${row(__("Retention"), -d.prev_retention, -d.retention_this, -d.retention_cum)}
		${row(__("Advance recovery"), -d.prev_advance, -d.advance_this, -d.advance_cum)}
		${row(__("Deductions"), -d.prev_deductions, -d.deductions_this, -d.deductions_cum)}
		${row(__("Net"), d.prev_net, d.due_this, d.net_cum)}
		<tr><td>${__("VAT")} ${d.vat_pct || 0}%</td><td></td><td class="text-right">${c(d.vat_amount)}</td><td></td></tr>
		<tr><th>${__("Total payable")}</th><th></th><th class="text-right">${c(d.total_payable)}</th><th></th></tr></tbody></table>`, __("Payment Statement"));
}
