// Neotec Construct: charge ERPNext purchase, stock and journal lines to BOQ lines.
(() => {
	const TABLE = { "Journal Entry": "accounts" };
	const setup = (frm) => {
		frm.set_query("construct_boq_line", TABLE[frm.doctype] || "items", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return { query: "neotec_construct.api.boq_line_query", filters: { erp_project: row.project || doc.project || "" } };
		});
	};
	["Material Request", "Purchase Order", "Purchase Receipt", "Purchase Invoice", "Stock Entry", "Journal Entry"].forEach((dt) =>
		frappe.ui.form.on(dt, { setup }));
})();
