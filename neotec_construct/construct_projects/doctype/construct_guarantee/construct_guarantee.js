// Copyright (c) 2026, Neotec and contributors

frappe.ui.form.on("Construct Guarantee", {
	refresh(frm) {
		if (frm.doc.days_to_expiry !== undefined && ["Active", "Extended", "Reduced"].includes(frm.doc.status)) {
			const d = frm.doc.days_to_expiry;
			frm.dashboard.set_headline(__("Expires in {0} day(s)", [d]), d <= 14 ? "red" : d <= 30 ? "orange" : "green");
		}
	},
});
