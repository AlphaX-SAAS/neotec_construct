// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct BOQ", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.set_intro(frm.doc.status === "Approved"
			? __("Approved: quantities and rates change only through Variations.")
			: __("Draft: add lines, then approve to freeze the contract quantities."), frm.doc.status === "Approved" ? "green" : "orange");
		frm.add_custom_button(__("Lines"), () => frappe.set_route("List", "Construct BOQ Line", { boq: frm.doc.name }));
		if (frm.doc.status === "Draft") {
			frm.add_custom_button(__("Approve BOQ"), () => frappe.confirm(__("Freeze quantities and rates?"),
				() => frm.call("approve").then(() => frm.reload_doc())), __("Actions"));
			frm.add_custom_button(__("Add Line"), () => frappe.new_doc("Construct BOQ Line", { boq: frm.doc.name }), __("Actions"));
			frm.add_custom_button(__("Paste Lines"), () => paste_lines(frm), __("Actions"));
		} else {
			frm.add_custom_button(__("Revert to Draft"), () => frm.call("reopen").then(() => frm.reload_doc()), __("Actions"));
		}
		frm.call("summary").then((r) => render_summary(frm, r.message || []));
	},
});

function render_summary(frm, rows) {
	const fmt = (v) => format_currency(v || 0, frm.doc.currency);
	const body = rows.map((r) => `<tr><td>${frappe.utils.escape_html(r.section_code)}</td><td class="text-right">${r.line_count}</td>
		<td class="text-right">${fmt(r.contract)}</td><td class="text-right">${fmt(r.budget)}</td>
		<td class="text-right">${fmt(r.progress_value)}</td><td class="text-right">${fmt(r.valued)}</td><td class="text-right">${fmt(r.actual)}</td></tr>`).join("");
	frm.dashboard.add_section(`<table class="table table-sm nc-table"><thead><tr><th>${__("Section")}</th><th class="text-right">${__("Lines")}</th>
		<th class="text-right">${__("Contract")}</th><th class="text-right">${__("Budget")}</th><th class="text-right">${__("Work Done")}</th>
		<th class="text-right">${__("Valued")}</th><th class="text-right">${__("Actual Cost")}</th></tr></thead><tbody>${body}</tbody></table>`, __("Summary"));
}

function paste_lines(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Paste BOQ Lines"),
		fields: [{ fieldtype: "HTML", options: `<p class="text-muted small">${__("Paste from Excel, one line per row, tab-separated:")}<br>
			<code>Section | Item No. | Description | UOM | Qty | Rate | Description (Arabic)</code></p>` },
			{ fieldname: "data", fieldtype: "Code", label: __("Rows"), reqd: 1 }],
		primary_action_label: __("Import"),
		primary_action(v) {
			const rows = v.data.split(/\r?\n/).filter((l) => l.trim()).map((l) => {
				const c = l.split("\t");
				return { section_code: c[0], line_no: c[1], description: c[2], uom: c[3], qty: flt(c[4]), rate: flt(c[5]), description_ar: c[6] };
			});
			frappe.call({ method: "neotec_construct.api.import_boq_lines", args: { boq: frm.doc.name, rows }, freeze: true })
				.then((r) => { d.hide(); frappe.show_alert({ message: __("{0} lines created", [r.message]), indicator: "green" }); frm.reload_doc(); });
		},
	});
	d.show();
}
