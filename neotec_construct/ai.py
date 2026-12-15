"""Neotec AI narratives - provider agnostic (any OpenAI-compatible endpoint, or Anthropic).

Every feature has a deterministic fallback, so summaries work with AI switched off. Only
aggregated project facts are sent to the provider - no personal data of workers.
"""

from __future__ import annotations

import json

import frappe
import requests
from frappe import _
from frappe.utils import add_days, cint, flt, fmt_money, getdate, nowdate

from neotec_construct.utils import common

TIMEOUT = 45
SYSTEM = ("You are a senior construction project controls engineer in Saudi Arabia. Write concise, factual "
          "site reporting for a contractor's management. Never invent numbers; use only the facts given.")


def enabled() -> bool:
	return bool(cint(common.setting("ai_enabled")))


def complete(prompt: str, system: str = SYSTEM, max_tokens: int = 700) -> str:
	s = common.settings()
	key = s.get_password("ai_api_key", raise_exception=False) if s.ai_api_key else None
	if not (enabled() and s.ai_model and s.ai_base_url):
		frappe.throw(_("AI is not configured in Construct Settings."))
	base = s.ai_base_url.rstrip("/")
	try:
		if s.ai_provider == "Anthropic":
			r = requests.post(f"{base}/messages", timeout=TIMEOUT, headers={
				"x-api-key": key or "", "anthropic-version": "2023-06-01", "content-type": "application/json"},
				data=json.dumps({"model": s.ai_model, "max_tokens": max_tokens, "system": system,
				                 "messages": [{"role": "user", "content": prompt}]}))
			r.raise_for_status()
			return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip()
		headers = {"content-type": "application/json"}
		if key:
			headers["authorization"] = f"Bearer {key}"
		r = requests.post(f"{base}/chat/completions", timeout=TIMEOUT, headers=headers, data=json.dumps({
			"model": s.ai_model, "max_tokens": max_tokens, "temperature": 0.2,
			"messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}))
		r.raise_for_status()
		return (r.json()["choices"][0]["message"]["content"] or "").strip()
	except requests.RequestException as e:
		frappe.log_error(title="Neotec Construct: AI request failed", message=str(e))
		frappe.throw(_("The AI provider did not respond: {0}").format(str(e)[:200]))


def _language_line() -> str:
	lang = common.setting("ai_language", "Bilingual")
	return {"Arabic": "Write in formal Arabic.",
	        "Bilingual": "Write the summary in English, then the same summary in formal Arabic under the heading 'الملخص'."}.get(
		lang, "Write in English.")


# --------------------------------------------------------------------------- site diary
def diary_facts(d) -> dict:
	return {
		"project": d.project_title, "date": str(d.diary_date), "shift": d.shift,
		"weather": d.weather, "temp_max_c": d.temp_max, "hours_lost_weather": d.weather_lost_hours,
		"headcount": d.total_headcount, "saudi_headcount": d.saudi_headcount, "man_hours": d.man_hours,
		"plant_hours": d.plant_hours,
		"progress": [{"item": r.line_no, "desc": (r.description or "")[:80], "qty_today": r.qty_today, "uom": r.uom,
		              "cumulative": r.cum_after} for r in d.progress],
		"value_of_work_today": d.valued_progress,
		"incidents": d.incidents, "near_misses": d.near_misses, "toolbox_talk": d.toolbox_talk_topic,
		"work_notes": frappe.utils.strip_html(d.work_summary or "")[:1500],
		"delays": d.delays_issues, "instructions": d.instructions_received, "tomorrow": d.planned_tomorrow,
	}


def summarise_diary(d) -> str:
	facts = diary_facts(d)
	if enabled():
		return complete("Write a 5-8 line executive summary of this site day with any risks flagged. "
		                f"{_language_line()}\nFACTS:\n{json.dumps(facts, default=str, ensure_ascii=False)}")
	return fallback_diary(facts)


def fallback_diary(f: dict) -> str:
	lines = [f"{f['project']} - {f['date']} ({f['shift']} shift)"]
	w = f"Weather: {f['weather'] or 'n/a'}"
	if f.get("temp_max_c"):
		w += f", max {flt(f['temp_max_c']):.0f}°C"
	if flt(f.get("hours_lost_weather")):
		w += f", {flt(f['hours_lost_weather']):g} h lost"
	lines.append(w)
	lines.append(f"Workforce: {cint(f['headcount'])} ({cint(f['saudi_headcount'])} Saudi), {flt(f['man_hours']):g} man-hours; "
	             f"plant {flt(f['plant_hours']):g} h")
	if f["progress"]:
		top = sorted(f["progress"], key=lambda r: -flt(r["qty_today"]))[:4]
		lines.append("Progress: " + "; ".join(f"{r['item']} +{flt(r['qty_today']):g} {r['uom'] or ''}" for r in top))
	if cint(f["incidents"]) or cint(f["near_misses"]):
		lines.append(f"HSE: {cint(f['incidents'])} incident(s), {cint(f['near_misses'])} near miss(es) - review required")
	if f.get("delays"):
		lines.append(f"Issues: {f['delays'][:200]}")
	return "\n".join(lines)


# --------------------------------------------------------------------------- weekly project narrative
def project_facts(project: str) -> dict:
	p = frappe.get_doc("Construct Project", project)
	since = add_days(nowdate(), -7)
	diaries = frappe.db.sql("""select sum(total_headcount) heads, sum(man_hours) mh, sum(valued_progress) value, count(*) n,
			sum(weather_lost_hours) lost, sum(incidents) inc
		from `tabConstruct Site Diary` where project=%s and docstatus=1 and diary_date >= %s""", (project, since), as_dict=True)[0]
	return {
		"project": p.project_title, "stage": p.stage, "progress_pct": p.pct_complete, "planned_pct": p.pct_planned,
		"spi": p.spi, "cpi": p.cpi, "health": p.health_band, "health_score": p.health_score,
		"health_drivers": (p.health_drivers or "").split("\n"),
		"revised_value": fmt_money(p.revised_value, currency=p.currency), "eac": fmt_money(p.eac, currency=p.currency),
		"budget": fmt_money(p.budget_cost, currency=p.currency),
		"revised_completion": str(p.revised_completion_date),
		"days_to_completion": (getdate(p.revised_completion_date) - getdate(nowdate())).days if p.revised_completion_date else None,
		"last_7_days": {"diaries": diaries.n, "man_hours": flt(diaries.mh), "value_of_work": flt(diaries.value),
		                "weather_hours_lost": flt(diaries.lost), "incidents": cint(diaries.inc)},
		"open_rfis": frappe.db.count("Construct RFI", {"project": project, "status": "Open"}),
		"open_ncrs": frappe.db.count("Construct NCR", {"project": project, "status": ("in", ("Open", "Action Taken"))}),
		"pending_variations": fmt_money(p.pending_variations, currency=p.currency),
	}


@frappe.whitelist()
def project_narrative(project: str) -> str:
	frappe.has_permission("Construct Project", "read", project, throw=True)
	f = project_facts(project)
	if enabled():
		return complete("Write a weekly management narrative (progress, cost, programme, quality/HSE, top 3 actions). "
		                f"{_language_line()}\nFACTS:\n{json.dumps(f, default=str, ensure_ascii=False)}", max_tokens=900)
	trend = "ahead of" if flt(f["spi"]) >= 1 else "behind"
	cost = "within" if flt(f["cpi"]) >= 1 else "over"
	out = [f"{f['project']}: {f['stage']}, {flt(f['progress_pct']):.1f}% complete vs {flt(f['planned_pct']):.1f}% planned "
	       f"({trend} programme, SPI {flt(f['spi']):.2f}); cost {cost} budget (CPI {flt(f['cpi']):.2f}), EAC {f['eac']}.",
	       f"Health {f['health'] or '-'} ({flt(f['health_score']):.0f}/100)."]
	if f["health_drivers"] and f["health_drivers"][0]:
		out.append("Drivers: " + "; ".join(d for d in f["health_drivers"] if d))
	w = f["last_7_days"]
	out.append(f"Last 7 days: {w['diaries']} diaries, {w['man_hours']:g} man-hours, work valued {w['value_of_work']:,.0f}, "
	           f"{w['weather_hours_lost']:g} h lost to weather, {w['incidents']} incident(s).")
	out.append(f"Open RFIs {f['open_rfis']}, open NCRs {f['open_ncrs']}, pending variations {f['pending_variations']}.")
	return "\n".join(out)
