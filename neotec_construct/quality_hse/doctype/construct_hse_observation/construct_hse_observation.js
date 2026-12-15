// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct HSE Observation", {
	refresh(frm) {
		if (frm.doc.lost_time) frm.dashboard.set_headline(__("Lost Time Injury - report to management and record in the LTI register."), "red");
	},
});
