"""Alerts to project teams (system notifications + email)."""

from __future__ import annotations

import frappe

from neotec_construct.utils import common


def alert_team(project: str, subject: str, message: str, doc=None, extra_users=None, email=True):
	users = set(common.team_users(project)) | set(extra_users or [])
	users = [u for u in users if frappe.db.get_value("User", u, "enabled")]
	if not users:
		return
	for user in users:
		n = frappe.new_doc("Notification Log")
		n.subject = subject
		n.email_content = message
		n.for_user = user
		n.type = "Alert"
		if doc is not None:
			n.document_type, n.document_name = doc.doctype, doc.name
		n.insert(ignore_permissions=True)
	if email:
		recipients = [frappe.db.get_value("User", u, "email") for u in users]
		frappe.sendmail(recipients=[r for r in recipients if r], subject=subject,
		                template="construct_alert", args={"subject": subject, "message": message,
		                                                  "link": doc.get_url() if doc is not None else None},
		                reference_doctype=doc.doctype if doc is not None else None,
		                reference_name=doc.name if doc is not None else None, delayed=True)
