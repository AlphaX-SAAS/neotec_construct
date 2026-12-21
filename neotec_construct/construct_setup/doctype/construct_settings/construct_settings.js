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
		frm.add_custom_button(__("Process Map"), () => frappe.set_route("construct-process-map"));
		if (frm.doc.demo_locked) {
			frm.set_intro(__("Live site: demo tools were locked on {0} by {1}.", [frappe.datetime.str_to_user(frm.doc.go_live_on), frm.doc.locked_by]), "green");
		} else if (frm.doc.demo_record_count) {
			frm.set_intro(__("This site holds {0} demo records. Remove them and lock for go-live before live work starts.", [frm.doc.demo_record_count]), "orange");
		}
	},
	load_demo: () => neotec_construct.load_demo(),
	remove_demo: () => neotec_construct.remove_demo(),
	lock_go_live: () => neotec_construct.lock_go_live(),
	create_defaults(frm) {
		frm.call({ method: "create_defaults", doc: frm.doc, freeze: true }).then((r) => {
			frappe.show_alert({ message: __("Updated: {0}", [(r.message || []).join(", ") || __("nothing new")]), indicator: "green" });
			frm.reload_doc();
		});
	},
	check_zatca(frm) {
		frm.call({ method: "check_zatca", doc: frm.doc, freeze: true }).then((r) => {
			const m = r.message || {};
			const issues = (m.issues || []).map((i) => `<li>${frappe.utils.escape_html(i)}</li>`).join("");
			frappe.msgprint({ title: __("ZATCA Readiness"), indicator: issues ? "orange" : "green", message:
				`<p><b>${__("ZATCA app")}:</b> ${frappe.utils.escape_html(m.app || __("none detected"))}<br>
				<b>${__("Credit note reason field")}:</b> ${frappe.utils.escape_html(m.reason_field || __("none - the reason goes into Remarks"))}</p>` +
				(issues ? `<p>${__("Fix before invoicing")}:</p><ul>${issues}</ul>` : `<p>${__("Company and settings look ready.")}</p>`) });
			frm.reload_doc();
		});
	},
	test_ai(frm) {
		frm.call({ method: "test_ai", doc: frm.doc, freeze: true }).then((r) => frappe.msgprint(__("Provider replied: {0}", [r.message])));
	},
});
