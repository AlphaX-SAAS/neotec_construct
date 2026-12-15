// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Plant Hire", {
	setup(frm) {
		frm.set_query("boq_line", () => ({ filters: { project: frm.doc.project } }));
	},
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		if (frm.doc.ownership === "Hired") {
			frm.add_custom_button(__("Hire Invoice"), () => {
				const d = new frappe.ui.Dialog({
					title: __("Invoice Hire"),
					fields: [{ fieldname: "upto", fieldtype: "Date", label: __("Bill Up To"), default: frappe.datetime.get_today(), reqd: 1 },
						{ fieldname: "preview", fieldtype: "HTML" }],
					primary_action_label: __("Create Purchase Invoice"),
					primary_action(v) {
						frm.call("make_invoice", { upto: v.upto }).then((r) => { d.hide(); frappe.set_route("Form", "Purchase Invoice", r.message); });
					},
				});
				const preview = () => frm.call("preview_charge", { upto: d.get_value("upto") }).then(({ message: c }) => {
					d.fields_dict.preview.$wrapper.html(`<table class="table table-sm">
						<tr><td>${__("Period")}</td><td>${c.from} → ${c.to} (${c.days} ${__("days")})</td></tr>
						<tr><td>${__("Hours worked")}</td><td>${c.hours_worked}</td></tr>
						<tr><td>${__("Chargeable")}</td><td>${c.qty} ${__(c.uom)}</td></tr>
						<tr><td>${__("Hire")}</td><td>${format_currency(c.amount, frm.doc.currency)}</td></tr>
						<tr><td>${__("Mob / Demob")}</td><td>${format_currency(c.extras, frm.doc.currency)}</td></tr>
						<tr><th>${__("Total")}</th><th>${format_currency(c.total, frm.doc.currency)}</th></tr>
						<tr><td>${__("Utilisation")}</td><td>${c.utilisation_pct}%</td></tr></table>`);
				});
				d.fields_dict.upto.df.onchange = preview;
				d.show();
				preview();
			});
		}
		if (!frm.doc.off_hire_date) {
			frm.add_custom_button(__("Off-Hire"), () => frappe.prompt({ fieldname: "d", fieldtype: "Date", label: __("Off-Hire Date"), reqd: 1,
				default: frappe.datetime.get_today() }, (v) => {
				frm.set_value("off_hire_date", v.d);
				frm.save("Update");
			}));
		}
	},
});
