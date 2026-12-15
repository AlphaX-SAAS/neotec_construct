// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Settings", {
	setup(frm) {
		const acc = (type) => () => ({ filters: { company: frm.doc.company, is_group: 0, ...(type ? { account_type: type } : {}) } });
		frm.set_query("retention_receivable_account", acc("Receivable"));
		frm.set_query("retention_payable_account", acc("Payable"));
		["ld_account", "backcharge_account", "customer_advance_account", "supplier_advance_account"].forEach((f) => frm.set_query(f, acc()));
		frm.set_query("sales_taxes_template", () => ({ filters: { company: frm.doc.company } }));
		frm.set_query("purchase_taxes_template", () => ({ filters: { company: frm.doc.company } }));
	},
	refresh(frm) {
		if (frappe.user.has_role("System Manager")) {
			frm.add_custom_button(__("Load Demo Data"), () => neotec_construct.load_demo(), __("Demo"));
			frm.add_custom_button(__("Remove Demo Data"), () => neotec_construct.remove_demo(), __("Demo"));
		}
		frm.add_custom_button(__("Process Map"), () => frappe.set_route("construct-process-map"));
	},
	create_defaults(frm) {
		frm.call({ method: "create_defaults", doc: frm.doc, freeze: true }).then((r) => {
			frappe.show_alert({ message: __("Updated: {0}", [(r.message || []).join(", ") || __("nothing new")]), indicator: "green" });
			frm.reload_doc();
		});
	},
	test_ai(frm) {
		frm.call({ method: "test_ai", doc: frm.doc, freeze: true }).then((r) => frappe.msgprint(__("Provider replied: {0}", [r.message])));
	},
});
