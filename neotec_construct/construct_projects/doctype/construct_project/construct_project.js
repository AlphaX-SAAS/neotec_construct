// Copyright (c) 2026, Neotec and contributors

const NC_NEXT = {
	"Tendering": ["Mobilising", "Cancelled"],
	"Mobilising": ["Execution", "Suspended", "Cancelled"],
	"Execution": ["Suspended", "Substantial Completion", "Cancelled"],
	"Suspended": ["Execution", "Cancelled"],
	"Substantial Completion": ["Defects Period", "Execution"],
	"Defects Period": ["Closed"],
};

frappe.ui.form.on("Construct Project", {
	setup(frm) {
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		neotec_construct.health_badge(frm);
		(NC_NEXT[frm.doc.stage] || []).forEach((stage) => {
			frm.add_custom_button(__(stage), () => {
				const run = (on_date) => frm.call("set_stage", { stage, on_date }).then(() => frm.reload_doc());
				if (stage === "Substantial Completion") {
					frappe.prompt({ fieldname: "d", fieldtype: "Date", label: __("Substantial Completion Date"), default: frappe.datetime.get_today(), reqd: 1 },
						(v) => run(v.d), __("Substantial Completion"));
				} else {
					frappe.confirm(__("Move project to {0}?", [__(stage)]), () => run());
				}
			}, __("Stage"));
		});
		frm.add_custom_button(__("Refresh Figures"), () =>
			frm.call("refresh_figures").then(() => { frm.reload_doc(); frappe.show_alert({ message: __("Figures refreshed"), indicator: "green" }); }));
		frm.add_custom_button(__("Cockpit"), () => frappe.set_route("construct-cockpit", { project: frm.doc.name }));
		frm.add_custom_button(__("Process Map"), () => frappe.set_route("construct-process-map", { project: frm.doc.name }));
		frm.add_custom_button(__("Weekly Narrative"), () => {
			frappe.call({ method: "neotec_construct.ai.project_narrative", args: { project: frm.doc.name }, freeze: true,
				freeze_message: __("Writing narrative...") }).then((r) => {
				frappe.msgprint({ title: __("Weekly Narrative"), message: `<div style="white-space:pre-wrap">${frappe.utils.escape_html(r.message || "")}</div>`, wide: true });
			});
		});
		if (frm.doc.boq) frm.add_custom_button(__("BOQ"), () => frappe.set_route("Form", "Construct BOQ", frm.doc.boq), __("Open"));
		[["Site Diary", "Construct Site Diary"], ["Valuation", "Construct Valuation"], ["Variation", "Construct Variation"],
		 ["Subcontract", "Construct Subcontract"], ["RFI", "Construct RFI"], ["NCR", "Construct NCR"], ["Snag", "Construct Snag"],
		 ["Guarantee", "Construct Guarantee"], ["HSE Observation", "Construct HSE Observation"]].forEach(([label, dt]) =>
			frm.add_custom_button(__(label), () => frappe.new_doc(dt, { project: frm.doc.name }), __("Create")));
	},
	contract_template(frm) {
		if (frm.doc.contract_template) frappe.show_alert(__("Contract terms will be applied on save."));
	},
});
