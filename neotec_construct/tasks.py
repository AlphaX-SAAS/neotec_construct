"""Scheduled jobs for Neotec Construct."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, getdate, nowdate

from neotec_construct.utils import common
from neotec_construct.utils.costing import ACTIVE_STAGES, refresh_all_active
from neotec_construct.utils.notify import alert_team
from neotec_construct.utils.progress import refresh_plant


def refresh_projects():
	refresh_all_active()


def update_registers():
	today = getdate(nowdate())
	for g in frappe.get_all("Construct Guarantee", filters={"status": ("in", ("Active", "Extended", "Reduced"))},
	                        fields=["name", "expiry_date"]):
		days = date_diff(g.expiry_date, today)
		frappe.db.set_value("Construct Guarantee", g.name, {"days_to_expiry": days, **({"status": "Expired"} if days < 0 else {})},
		                    update_modified=False)
	for r in frappe.get_all("Construct RFI", filters={"status": "Open"}, fields=["name", "raised_on", "required_by"]):
		frappe.db.set_value("Construct RFI", r.name, {
			"days_open": max(date_diff(today, r.raised_on), 0) if r.raised_on else 0,
			"overdue": 1 if r.required_by and getdate(r.required_by) < today else 0}, update_modified=False)
	for s in frappe.get_all("Construct Submittal", filters={"status": ("in", ("Draft", "Submitted", "Revise and Resubmit")),
	                        "order_by": ("is", "set")}, fields=["name", "order_by"]):
		frappe.db.set_value("Construct Submittal", s.name, "procurement_risk",
		                    1 if getdate(s.order_by) <= add_days(today, 7) else 0, update_modified=False)
	refresh_plant(frappe.get_all("Construct Plant Hire", filters={"docstatus": 1, "status": "On Hire"}, pluck="name"))
	frappe.db.commit()


def remind_missing_diaries():
	if not cint(common.setting("remind_missing_diary", 1)):
		return
	day = getdate(add_days(nowdate(), -1))
	if day.weekday() in common.weekend_days():
		return
	for p in frappe.get_all("Construct Project", filters={"stage": "Execution"}, fields=["name", "project_title"]):
		if frappe.db.exists("Construct Site Diary", {"project": p.name, "diary_date": day, "docstatus": ("<", 2)}):
			continue
		alert_team(p.name, _("Site diary missing: {0} ({1})").format(p.project_title, frappe.utils.format_date(day)),
		           _("No site diary has been recorded for {0}. Please complete it today.").format(frappe.utils.format_date(day)),
		           frappe.get_doc("Construct Project", p.name))


def guarantee_alerts():
	alert_days = cint(common.setting("guarantee_alert_days", 30))
	today = getdate(nowdate())
	for g in frappe.get_all("Construct Guarantee", filters={"status": ("in", ("Active", "Extended", "Reduced")),
	                        "expiry_date": ("<=", add_days(today, alert_days))},
	                        fields=["name", "project", "guarantee_type", "guarantee_no", "bank", "amount", "currency", "expiry_date"]):
		days = date_diff(g.expiry_date, today)
		if days not in (alert_days, 14, 7, 3, 1, 0):
			continue
		alert_team(g.project, _("{0} {1} expires in {2} day(s)").format(_(g.guarantee_type), g.guarantee_no, days),
		           _("{0} from {1} for {2} expires on {3}. Arrange extension or release.").format(
			           _(g.guarantee_type), g.bank, frappe.utils.fmt_money(g.amount, currency=g.currency),
			           frappe.utils.format_date(g.expiry_date)),
		           frappe.get_doc("Construct Guarantee", g.name))


def rfi_and_submittal_digest():
	today = getdate(nowdate())
	for p in frappe.get_all("Construct Project", filters={"stage": ("in", ACTIVE_STAGES)}, fields=["name", "project_title"]):
		rfis = frappe.get_all("Construct RFI", filters={"project": p.name, "status": "Open", "required_by": ("<", today)},
		                      fields=["name", "subject", "required_by"], limit=20)
		subs = frappe.get_all("Construct Submittal", filters={"project": p.name, "procurement_risk": 1},
		                      fields=["name", "title", "order_by"], limit=20)
		if not rfis and not subs:
			continue
		rows = [f"<li><b>{r.name}</b> {frappe.utils.escape_html(r.subject)} — due {r.required_by}</li>" for r in rfis]
		rows += [f"<li><b>{s.name}</b> {frappe.utils.escape_html(s.title)} — order by {s.order_by}</li>" for s in subs]
		alert_team(p.name, _("{0}: {1} overdue RFI(s), {2} procurement risk(s)").format(p.project_title, len(rfis), len(subs)),
		           "<ul>" + "".join(rows) + "</ul>", frappe.get_doc("Construct Project", p.name))


def weekly_project_narratives():
	from neotec_construct.ai import project_narrative
	for name in frappe.get_all("Construct Project", filters={"stage": ("in", ("Mobilising", "Execution"))}, pluck="name"):
		try:
			frappe.set_user("Administrator")
			text = project_narrative(name)
			doc = frappe.get_doc("Construct Project", name)
			doc.add_comment("Info", "<b>Weekly narrative</b><br>" + frappe.utils.escape_html(text).replace("\n", "<br>"))
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Neotec Construct: weekly narrative failed for {name}")
