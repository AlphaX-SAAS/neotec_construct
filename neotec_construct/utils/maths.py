"""Neotec Construct - commercial and progress arithmetic.

Nothing in this module imports Frappe. Every rule that decides money or progress lives here
so it can be unit tested on any machine (``pytest neotec_construct/tests``).

Conventions
-----------
* Amounts are rounded half-up to 2 decimals (how certificates are rounded on paper).
* Valuation figures are kept *cumulative to date*; the "this period" column is always the
  difference of two rounded cumulative figures, so rounding never drifts across periods.
"""

from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Sequence

COST_TYPES = ("Material", "Labour", "Plant", "Subcontract", "Overhead")

PROJECT_STAGES = {
	"Tendering": ("Mobilising", "Cancelled"),
	"Mobilising": ("Execution", "Suspended", "Cancelled"),
	"Execution": ("Suspended", "Substantial Completion", "Cancelled"),
	"Suspended": ("Execution", "Cancelled"),
	"Substantial Completion": ("Defects Period", "Execution"),
	"Defects Period": ("Closed",),
	"Closed": (),
	"Cancelled": (),
}

_LINE_NO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9./\-]*[A-Za-z0-9])?$")


# --------------------------------------------------------------------------- primitives
def r2(value, places: int = 2) -> float:
	"""Half-up rounding (never banker's rounding)."""
	q = Decimal(1).scaleb(-places)
	return float(Decimal(str(value or 0)).quantize(q, rounding=ROUND_HALF_UP))


def flt0(value) -> float:
	try:
		return float(value or 0)
	except (TypeError, ValueError):
		return 0.0


def percent(part, whole, ceiling: float | None = None) -> float:
	whole = flt0(whole)
	if not whole:
		return 0.0
	v = flt0(part) / whole * 100.0
	return min(v, ceiling) if ceiling is not None else v


def safe_div(a, b, default: float = 0.0) -> float:
	b = flt0(b)
	return flt0(a) / b if b else default


def stage_allowed(current: str, target: str) -> bool:
	return current == target or target in PROJECT_STAGES.get(current or "Tendering", ())


def line_no_ok(value: str | None) -> bool:
	return bool(value) and bool(_LINE_NO.match(value.strip()))


def line_sort_key(value: str | None) -> tuple:
	"""Natural ordering of BOQ references: A.2 < A.10 < B.1, 2.9 < 2.10."""
	out = []
	for part in re.split(r"[./\-]", (value or "").strip()):
		out.append((0, int(part), "") if part.isdigit() else (1, 0, part.lower()))
	return tuple(out)


def month_add(d: date, months: int) -> date:
	idx = d.month - 1 + int(months)
	y, m = d.year + idx // 12, idx % 12 + 1
	return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def month_start(d: date) -> date:
	return d.replace(day=1)


def month_end(d: date) -> date:
	return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def inclusive_days(start: date | None, end: date | None) -> int:
	if not start or not end or end < start:
		return 0
	return (end - start).days + 1


def clip_range(a0: date, a1: date, b0: date, b1: date):
	s, e = max(a0, b0), min(a1, b1)
	return (s, e) if e >= s else None


# --------------------------------------------------------------------------- rate build-up
def buildup_row(qty_per_unit, unit_rate, waste_pct, boq_qty) -> dict:
	"""One resource in a rate build-up (per unit of the BOQ line, wastage applied)."""
	factor = 1 + flt0(waste_pct) / 100
	per_unit = flt0(qty_per_unit) * flt0(unit_rate) * factor
	return {
		"cost_per_unit": r2(per_unit, 4),
		"gross_qty": round(flt0(qty_per_unit) * flt0(boq_qty) * factor, 4),
		"total_cost": r2(per_unit * flt0(boq_qty)),
	}


def buildup_summary(rows: Iterable[dict], boq_qty, sell_rate, overhead_pct=0, profit_pct=0) -> dict:
	"""Roll a rate build-up into the line's budget.

	``rows`` items need ``cost_type`` and ``cost_per_unit``. Overhead and profit are applied on
	the direct cost to give a *suggested* sell rate; the contract (sell) rate stays as tendered.
	"""
	by_type = {t: 0.0 for t in COST_TYPES}
	direct = 0.0
	for row in rows:
		c = flt0(row.get("cost_per_unit"))
		t = row.get("cost_type") if row.get("cost_type") in by_type else "Overhead"
		by_type[t] += c
		direct += c
	qty, sell = flt0(boq_qty), flt0(sell_rate)
	suggested = direct * (1 + flt0(overhead_pct) / 100) * (1 + flt0(profit_pct) / 100)
	budget = r2(direct * qty)
	value = r2(sell * qty)
	return {
		"budget_rate": r2(direct, 4),
		"budget_amount": budget,
		"contract_amount": value,
		"suggested_rate": r2(suggested, 4),
		"planned_margin": r2(value - budget),
		"planned_margin_pct": round(percent(value - budget, value), 2) if value else 0.0,
		"by_type": {k: r2(v * qty) for k, v in by_type.items()},
	}


# --------------------------------------------------------------------------- valuations
def measure(rate, prev_qty, cum_qty, boq_qty=0) -> dict:
	rate, prev_qty, cum_qty = flt0(rate), flt0(prev_qty), flt0(cum_qty)
	prev_amt, cum_amt = r2(prev_qty * rate), r2(cum_qty * rate)
	return {
		"period_qty": round(cum_qty - prev_qty, 6),
		"prev_amount": prev_amt,
		"cum_amount": cum_amt,
		"period_amount": r2(cum_amt - prev_amt),
		"pct_done": round(percent(cum_qty, boq_qty), 2) if flt0(boq_qty) else 0.0,
	}


def retention_cum(gross_cum, rate_pct, cap_amount=0) -> float:
	held = max(flt0(gross_cum), 0) * flt0(rate_pct) / 100
	if flt0(cap_amount) > 0:
		held = min(held, flt0(cap_amount))
	return r2(held)


def advance_cum(gross_cum, advance, contract, rate_pct=0, start_pct=0, full_by_pct=0) -> float:
	"""Mobilisation advance recovered once ``gross_cum`` has been valued.

	Recovery begins after ``start_pct`` of the contract is valued; then ``rate_pct`` of each
	further riyal is deducted (0 = straight-line over the rest of the contract). If ``full_by_pct``
	is set, the balance is recovered in full when valuation reaches it.
	"""
	gross, adv, con = flt0(gross_cum), flt0(advance), flt0(contract)
	if adv <= 0 or gross <= 0:
		return 0.0
	if flt0(full_by_pct) and con > 0 and gross >= con * flt0(full_by_pct) / 100:
		return r2(adv)
	start = con * flt0(start_pct) / 100
	if gross <= start:
		return 0.0
	rate = flt0(rate_pct) / 100
	if rate <= 0:
		end = con * (flt0(full_by_pct) / 100 if flt0(full_by_pct) else 1)
		rate = adv / (end - start) if end > start else 1.0
	return r2(min(adv, (gross - start) * rate))


def delay_damages_cum(days_late, rate_per_day, contract, cap_pct=0) -> float:
	"""Liquidated damages to date (rate per day, capped as a % of contract value)."""
	ld = max(int(days_late or 0), 0) * flt0(rate_per_day)
	if flt0(cap_pct) > 0 and flt0(contract) > 0:
		ld = min(ld, flt0(contract) * flt0(cap_pct) / 100)
	return r2(ld)


@dataclass
class Terms:
	contract_value: float = 0.0
	retention_pct: float = 0.0
	retention_cap_pct: float = 0.0
	advance_amount: float = 0.0
	advance_rate_pct: float = 0.0
	advance_start_pct: float = 0.0
	advance_full_by_pct: float = 0.0

	@classmethod
	def from_mapping(cls, m: dict) -> "Terms":
		return cls(**{k: flt0(m.get(k)) for k in cls.__dataclass_fields__})


def valuation_statement(gross_cum, previous: dict | None, terms: Terms | dict,
                        deductions_cum: float = 0.0) -> dict:
	"""Three-column statement (previous / this period / to date) for one valuation.

	``previous`` is the to-date block of the last submitted valuation:
	``gross_cum``, ``retention_cum``, ``advance_cum``, ``deductions_cum``.
	Advance recovery on one valuation never exceeds what remains after retention and other
	deductions, so the amount due is never negative; the shortfall rolls to the next period.
	"""
	t = terms if isinstance(terms, Terms) else Terms.from_mapping(terms)
	p = previous or {}
	gross = r2(gross_cum)
	p_gross, p_ret = r2(p.get("gross_cum")), r2(p.get("retention_cum"))
	p_adv, p_ded = r2(p.get("advance_cum")), r2(p.get("deductions_cum"))

	cap = t.contract_value * t.retention_cap_pct / 100
	ret = retention_cum(gross, t.retention_pct, cap)
	ded = max(r2(deductions_cum), 0.0)
	adv_target = advance_cum(gross, t.advance_amount, t.contract_value, t.advance_rate_pct,
	                         t.advance_start_pct, t.advance_full_by_pct)

	g_this, r_this, d_this = r2(gross - p_gross), r2(ret - p_ret), r2(ded - p_ded)
	headroom = max(r2(g_this - r_this - d_this), 0.0)
	adv = max(min(adv_target, r2(p_adv + headroom)), p_adv)
	a_this = r2(adv - p_adv)

	net = r2(gross - ret - adv - ded)
	p_net = r2(p_gross - p_ret - p_adv - p_ded)
	return {
		"gross_cum": gross, "retention_cum": ret, "advance_cum": adv, "deductions_cum": ded,
		"net_cum": net,
		"prev_gross": p_gross, "prev_retention": p_ret, "prev_advance": p_adv,
		"prev_deductions": p_ded, "prev_net": p_net,
		"gross_this": g_this, "retention_this": r_this, "advance_this": a_this,
		"deductions_this": d_this,
		"due_this": r2(net - p_net),
		"advance_carried": r2(max(adv_target - adv, 0)),
		"pct_valued": round(percent(gross, t.contract_value), 2) if t.contract_value else 0.0,
	}


def vat_on(amount, rate_pct) -> float:
	return r2(flt0(amount) * flt0(rate_pct) / 100)


def split_release(balances: Iterable, release_pct) -> list[float]:
	share = max(min(flt0(release_pct), 100), 0) / 100
	return [r2(max(flt0(b), 0) * share) for b in balances]


def guarantee_reducible_to(advance_amount, recovered) -> float:
	"""Advance payment guarantees step down as the advance is recovered."""
	return r2(max(flt0(advance_amount) - flt0(recovered), 0))


# --------------------------------------------------------------------------- plant hire
HIRE_BASIS_HOURS = {"Hour": 1, "Day": 8, "Week": 48, "Month": 208}


def plant_charge(basis: str, rate, days_on_hire: int, hours_worked, min_hours_per_day=0,
                 hours_per_day=8) -> dict:
	"""Chargeable quantity and amount for a hire period.

	Hourly hires pay ``max(worked, min_hours_per_day * days)``. Time-based hires (Day, Week,
	Month) are pro-rated by calendar days on hire.
	"""
	rate, days, worked = flt0(rate), max(int(days_on_hire or 0), 0), flt0(hours_worked)
	if basis == "Hour":
		qty = max(worked, flt0(min_hours_per_day) * days)
		unit = "Hour"
	elif basis == "Day":
		qty, unit = float(days), "Day"
	elif basis == "Week":
		qty, unit = round(days / 7, 4), "Week"
	else:
		qty, unit = round(days / 30, 4), "Month"
	return {"qty": round(qty, 4), "uom": unit, "amount": r2(qty * rate),
	        "utilisation_pct": round(percent(worked, days * flt0(hours_per_day or 8), 100), 2)}


# --------------------------------------------------------------------------- earned value
def planned_fraction(start: date | None, end: date | None, on: date) -> float:
	"""Linear planned progress of an activity on a date (0..1)."""
	if not start or not end:
		return 0.0
	if on < start:
		return 0.0
	if on >= end:
		return 1.0
	span = (end - start).days + 1
	return ((on - start).days + 1) / span


def s_weight(x: float) -> float:
	"""Smooth S-shaped (cubic Hermite) distribution, used when a line has curve='S'."""
	x = max(0.0, min(1.0, x))
	return x * x * (3 - 2 * x)


def earned_value(bac, pv, ev, ac) -> dict:
	"""Standard EVM indicators. EAC uses CPI (typical variance assumption)."""
	bac, pv, ev, ac = flt0(bac), flt0(pv), flt0(ev), flt0(ac)
	cpi = safe_div(ev, ac, 1.0 if ev == 0 else 0.0)
	spi = safe_div(ev, pv, 1.0 if ev == 0 else 0.0)
	eac = safe_div(bac, cpi, bac) if cpi else bac
	tcpi = safe_div(bac - ev, bac - ac, 0.0)
	return {
		"bac": r2(bac), "pv": r2(pv), "ev": r2(ev), "ac": r2(ac),
		"cv": r2(ev - ac), "sv": r2(ev - pv),
		"cpi": round(cpi, 3), "spi": round(spi, 3),
		"eac": r2(eac), "etc": r2(max(eac - ac, 0)), "vac": r2(bac - eac),
		"tcpi": round(tcpi, 3),
	}


def month_buckets(start: date, end: date) -> list[date]:
	out, d = [], month_start(start)
	while d <= end:
		out.append(month_end(d))
		d = month_add(d, 1)
	return out


def s_curve(lines: Sequence[dict], start: date, end: date, today: date | None = None,
            actual_by_month: dict | None = None, earned_by_month: dict | None = None) -> list[dict]:
	"""Cumulative planned value per month-end from line ``value``, ``start``, ``end``, ``curve``.

	``actual_by_month`` / ``earned_by_month`` map month-end -> amount *in that month*; they are
	accumulated and shown only up to ``today``.
	"""
	actual_by_month, earned_by_month = actual_by_month or {}, earned_by_month or {}
	total = sum(flt0(l.get("value")) for l in lines) or 0.0
	rows, ac, ev = [], 0.0, 0.0
	for m_end in month_buckets(start, end):
		planned = 0.0
		for l in lines:
			f = planned_fraction(l.get("start") or start, l.get("end") or end, m_end)
			if l.get("curve") == "S":
				f = s_weight(f)
			planned += flt0(l.get("value")) * f
		ac += flt0(actual_by_month.get(m_end))
		ev += flt0(earned_by_month.get(m_end))
		show = today is None or month_start(m_end) <= today
		rows.append({
			"month": m_end, "planned_cum": r2(planned),
			"planned_pct": round(percent(planned, total), 2),
			"earned_cum": r2(ev) if show else None,
			"actual_cum": r2(ac) if show else None,
		})
	return rows


# --------------------------------------------------------------------------- cash flow
def cashflow_forecast(monthly_value: dict, monthly_cost: dict, retention_pct=0, client_days=30,
                      supplier_days=45, vat_pct=0) -> list[dict]:
	"""Project cash curve: valued work is paid ``client_days`` later net of retention (+VAT),
	cost is paid ``supplier_days`` later. Keys are month-end dates."""
	inflow, outflow = {}, {}
	lag_in, lag_out = round(flt0(client_days) / 30), round(flt0(supplier_days) / 30)
	for m, v in monthly_value.items():
		k = month_end(month_add(month_start(m), lag_in))
		net = flt0(v) * (1 - flt0(retention_pct) / 100)
		inflow[k] = inflow.get(k, 0.0) + net * (1 + flt0(vat_pct) / 100)
	for m, c in monthly_cost.items():
		k = month_end(month_add(month_start(m), lag_out))
		outflow[k] = outflow.get(k, 0.0) + flt0(c) * (1 + flt0(vat_pct) / 100)
	months = sorted(set(inflow) | set(outflow))
	rows, cum, peak = [], 0.0, 0.0
	for m in months:
		i, o = r2(inflow.get(m, 0)), r2(outflow.get(m, 0))
		cum = r2(cum + i - o)
		peak = min(peak, cum)
		rows.append({"month": m, "inflow": i, "outflow": o, "net": r2(i - o), "cumulative": cum})
	for row in rows:
		row["peak_funding"] = r2(-peak)
	return rows


# --------------------------------------------------------------------------- safety & workforce
def ltifr(lost_time_injuries, man_hours) -> float:
	"""Lost-time injury frequency rate per 1,000,000 man-hours."""
	return round(safe_div(flt0(lost_time_injuries) * 1_000_000, man_hours), 2)


def trir(recordables, man_hours) -> float:
	"""Total recordable incident rate per 200,000 man-hours (OSHA basis)."""
	return round(safe_div(flt0(recordables) * 200_000, man_hours), 2)


def saudisation_pct(saudi_count, total_count) -> float:
	return round(percent(saudi_count, total_count), 2)


# --------------------------------------------------------------------------- health score
@dataclass
class HealthInputs:
	spi: float = 1.0
	cpi: float = 1.0
	overdue_rfis: int = 0
	open_ncrs: int = 0
	expiring_guarantees: int = 0
	lti_last_30: int = 0
	days_without_diary: int = 0
	pending_variation_pct: float = 0.0
	notes: list = field(default_factory=list)


def health_score(h: HealthInputs) -> dict:
	"""0-100 project health with plain-language drivers (no AI needed)."""
	score, drivers = 100.0, []

	def hit(points, why):
		nonlocal score
		if points > 0:
			score -= points
			drivers.append(why)

	if h.spi < 1:
		hit(min((1 - h.spi) * 120, 30), f"Behind programme (SPI {h.spi:.2f})")
	if h.cpi < 1:
		hit(min((1 - h.cpi) * 120, 30), f"Over budget (CPI {h.cpi:.2f})")
	hit(min(h.overdue_rfis * 2, 10), f"{h.overdue_rfis} RFI(s) overdue")
	hit(min(h.open_ncrs * 1.5, 10), f"{h.open_ncrs} NCR(s) open")
	hit(min(h.expiring_guarantees * 5, 10), f"{h.expiring_guarantees} guarantee(s) expiring")
	hit(min(h.lti_last_30 * 10, 20), f"{h.lti_last_30} lost-time injury(ies) in 30 days")
	hit(min(h.days_without_diary * 1.5, 10), f"No site diary for {h.days_without_diary} day(s)")
	if h.pending_variation_pct > 5:
		hit(min((h.pending_variation_pct - 5) * 0.5, 10),
		    f"Unapproved variations at {h.pending_variation_pct:.1f}% of contract")
	score = max(0.0, round(score, 1))
	band = "On Track" if score >= 80 else "Watch" if score >= 60 else "At Risk" if score >= 40 else "Critical"
	return {"score": score, "band": band, "drivers": drivers}


def days_between(a: date, b: date) -> int:
	return (b - a).days


def next_working_day(d: date, weekend=(4, 5)) -> date:
	"""KSA weekend defaults to Friday(4)/Saturday(5)."""
	d = d + timedelta(days=1)
	while d.weekday() in weekend:
		d += timedelta(days=1)
	return d


def ceil_int(v) -> int:
	return int(math.ceil(flt0(v)))


# --------------------------------------------------------------------------- VAT across invoice + credit notes
def period_vat_base(gross_this, retention_this=0, advance_this=0, ld_this=0, retention_on_release=False,
                    advance_by_credit_note=False, ld_by_credit_note=False) -> float:
	"""Net taxable value of one valuation period, across its tax invoice and credit notes.

	* VAT on release: the invoice is raised net of retention (retention is taxed when released).
	* Advance tax invoice mode: the advance was taxed when invoiced, so its recovery is credited (VAT reversed).
	* Delay damages by credit note: they reduce the consideration and so the VAT.
	"""
	base = flt0(gross_this)
	if retention_on_release:
		base -= flt0(retention_this)
	if advance_by_credit_note:
		base -= flt0(advance_this)
	if ld_by_credit_note:
		base -= flt0(ld_this)
	return r2(base)
