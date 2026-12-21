// Neotec Construct - shared desk helpers
frappe.provide("neotec_construct");

neotec_construct.BAND_COLOUR = { "On Track": "green", Watch: "yellow", "At Risk": "orange", Critical: "red" };

neotec_construct.money = (v, currency) => format_currency(v || 0, currency);

neotec_construct.demo_status = () => frappe.xcall("neotec_construct.demo.demo_status");

neotec_construct.load_demo = function () {
	frappe.confirm(__("Create demo masters (items, UOMs, customers, subcontractors, accounts, VAT templates) and two demo projects with transactions?<br><br><b>For demonstrations only.</b> Remove the data and lock for go-live before the customer starts live work."), () => {
		frappe.call({ method: "neotec_construct.demo.load_demo_data", freeze: true, freeze_message: __("Creating demo data... this takes a minute") })
			.then((r) => {
				const res = r.message || {};
				const lines = (res.steps || []).map((s) => `<div>${s.ok ? "✔" : "✘"} ${frappe.utils.escape_html(s.step)}${s.error ? `<br><code style="font-size:11px">${frappe.utils.escape_html(s.error)}</code>` : ""}</div>`).join("");
				frappe.msgprint({ title: __("Demo Data"), message: lines, indicator: (res.steps || []).some((s) => !s.ok) ? "orange" : "green" });
				if (cur_frm && cur_frm.doctype === "Construct Settings") cur_frm.reload_doc();
			});
	});
};

neotec_construct.remove_demo = function () {
	const d = new frappe.ui.Dialog({
		title: __("Remove Demo Data"),
		fields: [
			{ fieldtype: "HTML", options: `<p>${__("Cancels and deletes the demo projects and every document posted for them.")}</p>` },
			{ fieldname: "keep_masters", fieldtype: "Check", label: __("Keep demo masters (items, customers, suppliers, accounts, VAT templates)") },
		],
		primary_action_label: __("Remove"),
		primary_action(v) {
			d.hide();
			frappe.call({ method: "neotec_construct.demo.remove_demo_data", args: { keep_masters: v.keep_masters ? 1 : 0 }, freeze: true })
				.then((r) => neotec_construct.show_removal(r.message));
		},
	});
	d.show();
};

neotec_construct.lock_go_live = function () {
	const d = new frappe.ui.Dialog({
		title: __("Lock for Go-Live"),
		fields: [
			{ fieldtype: "HTML", options: `<div class="alert alert-warning">${__("This is permanent from the screen. Demo tools are switched off, the Construct Demo Manager role is removed from every user and disabled. Use it when the customer is about to start live work.")}</div>` },
			{ fieldname: "remove_data", fieldtype: "Check", label: __("Remove all demo data first"), default: 1 },
			{ fieldname: "keep_masters", fieldtype: "Check", label: __("Keep demo masters"), depends_on: "remove_data" },
			{ fieldname: "confirm", fieldtype: "Data", label: __("Type GO LIVE to confirm"), reqd: 1 },
		],
		primary_action_label: __("Lock"),
		primary_action(v) {
			if ((v.confirm || "").trim().toUpperCase() !== "GO LIVE") return frappe.msgprint(__("Type GO LIVE to confirm."));
			d.hide();
			frappe.call({ method: "neotec_construct.demo.lock_for_go_live", args: { remove_data: v.remove_data ? 1 : 0, keep_masters: v.keep_masters ? 1 : 0 },
				freeze: true }).then((r) => {
				neotec_construct.show_removal(r.message, __("Site locked for go-live"));
				setTimeout(() => window.location.reload(), 2500);
			});
		},
	});
	d.show();
};

neotec_construct.show_removal = function (res, title) {
	res = res || {};
	const kept = (res.kept || []).map((k) => `<li>${frappe.utils.escape_html(k)}</li>`).join("");
	frappe.msgprint({ title: title || __("Demo Data Removed"), indicator: kept ? "orange" : "green",
		message: `<p>${__("Removed {0} demo records.", [res.removed || 0])}</p>` + (kept ? `<p>${__("Kept because they are in use:")}</p><ul>${kept}</ul>` : "") });
	if (cur_frm && cur_frm.doctype === "Construct Settings") cur_frm.reload_doc();
};
