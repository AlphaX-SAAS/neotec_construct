// Neotec Construct on the standard ERPNext Project form
const NC_NEXT = {
	"Tendering": ["Mobilising", "Cancelled"],
	"Mobilising": ["Execution", "Suspended", "Cancelled"],
	"Execution": ["Suspended", "Substantial Completion", "Cancelled"],
	"Suspended": ["Execution", "Cancelled"],
	"Substantial Completion": ["Defects Period", "Execution"],
	"Defects Period": ["Closed"],
};

frappe.ui.form.on("Project", {
	setup(frm) {
		frm.set_query("nc_contract_template", () => ({}));
	},
	refresh(frm) {
		if (!frm.doc.nc_is_construction || frm.is_new()) return;
		if ((frm.doc.nc_project_code || "").startsWith("DEMO-")) {
			frm.set_intro(__("Demonstration data. It is removed with Construct Settings → Remove Demo Data."), "red");
		}
		const stage = frm.doc.nc_stage || "Tendering";
		frm.dashboard.add_indicator(__("Construction: {0}", [__(stage)]),
			{ Execution: "blue", "Substantial Completion": "green", "Defects Period": "green", Closed: "gray", Cancelled: "red", Suspended: "orange" }[stage] || "orange");
		if (frm.doc.nc_health_band) {
			const colour = neotec_construct.BAND_COLOUR[frm.doc.nc_health_band] || "gray";
			frm.dashboard.add_indicator(`${__(frm.doc.nc_health_band)} · ${Math.round(frm.doc.nc_health_score || 0)}`, colour);
			if (frm.doc.nc_health_drivers) {
				frm.dashboard.set_headline(`<b>${__("Health drivers")}:</b> ` + frappe.utils.escape_html(frm.doc.nc_health_drivers).replace(/\n/g, " · "), colour);
			}
		}
		(NC_NEXT[stage] || []).forEach((next) => {
			frm.add_custom_button(__(next), () => {
				const run = (on_date) => frappe.call("neotec_construct.project_hooks.set_stage", { project: frm.doc.name, stage: next, on_date })
					.then(() => frm.reload_doc());
				if (next === "Substantial Completion") {
					frappe.prompt({ fieldname: "d", fieldtype: "Date", label: __("Substantial Completion Date"), default: frappe.datetime.get_today(), reqd: 1 },
						(v) => run(v.d), __("Substantial Completion"));
				} else {
					frappe.confirm(__("Move project to {0}?", [__(next)]), () => run());
				}
			}, __("Construction Stage"));
		});
		frm.add_custom_button(__("Refresh Figures"), () => frappe.call({ method: "neotec_construct.project_hooks.refresh_figures",
			args: { project: frm.doc.name }, freeze: true }).then(() => { frm.reload_doc(); frappe.show_alert({ message: __("Figures refreshed"), indicator: "green" }); }),
			__("Construction"));
		frm.add_custom_button(__("Cockpit"), () => frappe.set_route("construct-cockpit", { project: frm.doc.name }), __("Construction"));
		frm.add_custom_button(__("Process Map"), () => frappe.set_route("construct-process-map", { project: frm.doc.name }), __("Construction"));
		frm.add_custom_button(__("Weekly Narrative"), () => frappe.call({ method: "neotec_construct.ai.project_narrative",
			args: { project: frm.doc.name }, freeze: true, freeze_message: __("Writing narrative...") }).then((r) =>
			frappe.msgprint({ title: __("Weekly Narrative"), wide: true, message: `<div style="white-space:pre-wrap">${frappe.utils.escape_html(r.message || "")}</div>` })),
			__("Construction"));
		if (frm.doc.nc_boq) frm.add_custom_button(__("BOQ"), () => frappe.set_route("Form", "Construct BOQ", frm.doc.nc_boq), __("Construction"));
		const adv_left = flt(frm.doc.nc_advance_amount) - flt(frm.doc.nc_advance_invoiced);
		if (adv_left > 0.01) {
			frm.add_custom_button(__("Advance Tax Invoice"), () => frappe.prompt([
				{ fieldname: "amount", fieldtype: "Currency", label: __("Advance (excl. VAT)"), default: adv_left, reqd: 1 },
				{ fieldname: "posting_date", fieldtype: "Date", label: __("Invoice Date"), default: frappe.datetime.get_today(), reqd: 1 },
			], (v) => frappe.call({ method: "neotec_construct.utils.accounting.make_advance_invoice",
				args: { project: frm.doc.name, amount: v.amount, posting_date: v.posting_date }, freeze: true })
				.then((r) => r.message && frappe.set_route("Form", "Sales Invoice", r.message)), __("Advance Tax Invoice")), __("Create"));
		}
		frm.add_custom_button(__("ZATCA Check"), () => frappe.call({ method: "neotec_construct.utils.zatca.check_readiness",
			args: { project: frm.doc.name } }).then((r) => {
			const issues = ((r.message || {}).issues || []).map((i) => `<li>${frappe.utils.escape_html(i)}</li>`).join("");
			frappe.msgprint({ title: __("ZATCA Readiness"), indicator: issues ? "orange" : "green",
				message: issues ? `<ul>${issues}</ul>` : __("Company, client and settings are ready for tax invoices.") });
		}), __("Construction"));
		[["Site Diary", "Construct Site Diary"], ["Valuation", "Construct Valuation"], ["Variation", "Construct Variation"],
		 ["Subcontract", "Construct Subcontract"], ["Plant Hire", "Construct Plant Hire"], ["RFI", "Construct RFI"],
		 ["NCR", "Construct NCR"], ["Snag", "Construct Snag"], ["Guarantee", "Construct Guarantee"],
		 ["HSE Observation", "Construct HSE Observation"]].forEach(([label, dt]) =>
			frm.add_custom_button(__(label), () => frappe.new_doc(dt, { project: frm.doc.name }), __("Create")));
	},
	nc_is_construction(frm) {
		if (frm.doc.nc_is_construction) {
			if (!frm.doc.project_type) frm.set_value("project_type", "Construction");
			frappe.show_alert(__("Fill the Construction tab, set Expected Start / End dates and the client, then save."));
		}
	},
	nc_contract_template(frm) {
		if (frm.doc.nc_contract_template) frappe.show_alert(__("Contract terms will be applied on save."));
	},
});
