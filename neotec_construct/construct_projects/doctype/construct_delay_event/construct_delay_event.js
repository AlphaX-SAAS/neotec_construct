// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Delay Event", {
	refresh(frm) {
		if (frm.doc.late_notice) frm.dashboard.set_headline(__("Notice was given outside the contractual window."), "red");
	},
	event_end(frm) {
		if (frm.doc.event_start && frm.doc.event_end && !frm.doc.days_claimed)
			frm.set_value("days_claimed", frappe.datetime.get_diff(frm.doc.event_end, frm.doc.event_start) + 1);
	},
});
