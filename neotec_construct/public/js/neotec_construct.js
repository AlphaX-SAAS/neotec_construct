// Neotec Construct - shared desk helpers
frappe.provide("neotec_construct");

neotec_construct.BAND_COLOUR = { "On Track": "green", Watch: "yellow", "At Risk": "orange", Critical: "red" };

neotec_construct.health_badge = function (frm) {
	if (!frm.doc.health_band) return;
	const colour = neotec_construct.BAND_COLOUR[frm.doc.health_band] || "gray";
	frm.page.set_indicator(`${__(frm.doc.health_band)} · ${Math.round(frm.doc.health_score || 0)}`, colour);
	if (frm.doc.health_drivers) {
		frm.dashboard.set_headline(`<b>${__("Health drivers")}:</b> ` + frappe.utils.escape_html(frm.doc.health_drivers).replace(/\n/g, " · "), colour);
	}
};

neotec_construct.money = (v, currency) => format_currency(v || 0, currency);

neotec_construct.load_demo = function () {
	frappe.confirm(__("Create demo masters (items, UOMs, customers, subcontractors, accounts, VAT templates) and two demo projects with transactions?"), () => {
		frappe.call({ method: "neotec_construct.demo.load_demo_data", freeze: true, freeze_message: __("Creating demo data... this takes a minute") })
			.then((r) => {
				const res = r.message || {};
				const lines = (res.steps || []).map((s) => `<div>${s.ok ? "✔" : "✘"} ${frappe.utils.escape_html(s.step)}${s.error ? `<br><code style="font-size:11px">${frappe.utils.escape_html(s.error)}</code>` : ""}</div>`).join("");
				frappe.msgprint({ title: __("Demo Data"), message: lines, indicator: (res.steps || []).some((s) => !s.ok) ? "orange" : "green" });
			});
	});
};

neotec_construct.remove_demo = function () {
	frappe.confirm(__("Cancel and delete the demo projects and all their transactions? Masters (items, customers, accounts) are kept."), () => {
		frappe.call({ method: "neotec_construct.demo.remove_demo_data", freeze: true }).then((r) =>
			frappe.msgprint(__("Removed: {0}", [(r.message || []).join(", ") || __("nothing")])));
	});
};
