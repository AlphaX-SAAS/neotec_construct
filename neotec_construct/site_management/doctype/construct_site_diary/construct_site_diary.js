// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Site Diary", {
	setup(frm) {
		const by_project = () => ({ filters: { project: frm.doc.project } });
		frm.set_query("boq_line", "progress", by_project);
		frm.set_query("boq_line", "labour", by_project);
		frm.set_query("boq_line", "plant", by_project);
		frm.set_query("boq_line", "photos", by_project);
		frm.set_query("plant_hire", "plant", () => ({ filters: { project: frm.doc.project, docstatus: 1, status: "On Hire" } }));
		frm.set_query("subcontract", "labour", () => ({ filters: { project: frm.doc.project, docstatus: 1 } }));
	},
	refresh(frm) {
		heat_notice(frm);
		if (frm.doc.docstatus === 0 && !frm.is_new()) {
			frm.add_custom_button(__("Copy Labour & Plant from Previous"), () => frm.call("copy_previous").then((r) => {
				frm.dirty(); frm.refresh_fields(); frappe.show_alert(__("Copied from {0}", [r.message]));
			}), __("Tools"));
			frm.add_custom_button(__("Attachments to Photos"), () => frm.call("photos_from_attachments").then((r) => {
				frappe.show_alert(__("{0} photo(s) added", [r.message || 0])); frm.reload_doc();
			}), __("Tools"));
			frm.add_custom_button(__("Refresh Weather"), () => frappe.call("neotec_construct.weather.refresh_for_diary", { name: frm.doc.name })
				.then(() => frm.reload_doc()), __("Tools"));
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Executive Summary"), () => frm.call({ method: "generate_summary", freeze: true }).then(() => frm.reload_doc()), __("Tools"));
		}
		if (frm.doc.photos && frm.doc.photos.length) gallery(frm);
	},
	diary_date: heat_notice,
});

frappe.ui.form.on("Construct Diary Photo", {
	photos_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "taken_at", frappe.datetime.now_datetime());
		if (navigator.geolocation) {
			navigator.geolocation.getCurrentPosition((pos) => frappe.model.set_value(cdt, cdn, {
				latitude: pos.coords.latitude, longitude: pos.coords.longitude }), () => {}, { timeout: 5000 });
		}
	},
});

frappe.ui.form.on("Construct Diary Labour", {
	headcount: labour_cost, ot_hours: labour_cost, daily_rate: labour_cost,
});

function labour_cost(frm, cdt, cdn) {
	const r = locals[cdt][cdn];
	if (r.employer === "Own") frappe.model.set_value(cdt, cdn, "cost", cint(r.headcount) * flt(r.daily_rate));
}

// KSA midday outdoor work ban: 15 June - 15 September, 12:00-15:00.
function heat_notice(frm) {
	if (!frm.doc.diary_date) return;
	const d = frappe.datetime.str_to_obj(frm.doc.diary_date);
	const md = (d.getMonth() + 1) * 100 + d.getDate();
	if (md >= 615 && md <= 915) {
		frm.dashboard.set_headline(__("Summer midday work ban applies: no outdoor work in direct sun 12:00-15:00. حظر العمل تحت أشعة الشمس من 12 إلى 3 عصراً"), "orange");
	}
}

function gallery(frm) {
	const html = frm.doc.photos.slice(0, 12).map((p) => `<a href="${p.image}" target="_blank" class="nc-thumb">
		<img src="${p.image}" alt=""><span>${frappe.utils.escape_html(p.caption || "")}</span></a>`).join("");
	frm.dashboard.add_section(`<div class="nc-gallery">${html}</div>`, __("Photos"));
}
