"""Unit tests for the pure arithmetic. Runs without a Frappe site:

    pytest neotec_construct/tests/test_maths.py
"""

from datetime import date

from neotec_construct.utils import maths as m


def test_half_up_rounding():
	assert m.r2(2.675) == 2.68
	assert m.r2(-1.005) == -1.01
	assert m.r2(None) == 0.0


def test_line_numbers():
	assert m.line_no_ok("A.1.2")
	assert m.line_no_ok("2-10")
	assert not m.line_no_ok("A..")
	assert not m.line_no_ok(" ")
	refs = ["2.10", "2.9", "B.1", "A.10", "A.2"]
	assert sorted(refs, key=m.line_sort_key) == ["2.9", "2.10", "A.2", "A.10", "B.1"]


def test_stage_flow():
	assert m.stage_allowed("Execution", "Substantial Completion")
	assert not m.stage_allowed("Tendering", "Closed")
	assert m.stage_allowed("Closed", "Closed")


def test_buildup():
	row = m.buildup_row(qty_per_unit=0.5, unit_rate=100, waste_pct=10, boq_qty=20)
	assert row["cost_per_unit"] == 55.0 and row["total_cost"] == 1100.0 and row["gross_qty"] == 11.0
	s = m.buildup_summary(
		[{"cost_type": "Material", "cost_per_unit": 55}, {"cost_type": "Labour", "cost_per_unit": 25}],
		boq_qty=20, sell_rate=100, overhead_pct=10, profit_pct=10)
	assert s["budget_amount"] == 1600.0
	assert s["contract_amount"] == 2000.0
	assert s["planned_margin"] == 400.0 and s["planned_margin_pct"] == 20.0
	assert s["suggested_rate"] == 96.8
	assert s["by_type"]["Material"] == 1100.0


def test_measure_cumulative():
	r = m.measure(rate=33.333, prev_qty=3, cum_qty=6, boq_qty=12)
	assert r["prev_amount"] == 100.0 and r["cum_amount"] == 200.0
	assert r["period_amount"] == 100.0 and r["pct_done"] == 50.0


def test_retention_capped():
	assert m.retention_cum(1_000_000, 10) == 100_000
	assert m.retention_cum(1_000_000, 10, cap_amount=50_000) == 50_000


def test_advance_straight_line_and_full_by():
	# 10% advance on 1,000,000; recovery from 10% valued, full by 80%
	kw = dict(advance=100_000, contract=1_000_000, start_pct=10, full_by_pct=80)
	assert m.advance_cum(100_000, **kw) == 0
	assert m.advance_cum(450_000, **kw) == 50_000  # halfway between 10% and 80%
	assert m.advance_cum(800_000, **kw) == 100_000
	assert m.advance_cum(500_000, advance=100_000, contract=1_000_000, rate_pct=25) == 100_000


def test_delay_damages():
	assert m.delay_damages_cum(10, 5_000, 1_000_000, cap_pct=10) == 50_000
	assert m.delay_damages_cum(100, 5_000, 1_000_000, cap_pct=10) == 100_000
	assert m.delay_damages_cum(-3, 5_000, 1_000_000) == 0


def test_valuation_statement_two_periods():
	terms = {"contract_value": 1_000_000, "retention_pct": 10, "retention_cap_pct": 5,
	         "advance_amount": 100_000, "advance_start_pct": 0, "advance_full_by_pct": 0,
	         "advance_rate_pct": 0}
	v1 = m.valuation_statement(200_000, None, terms)
	assert v1["retention_cum"] == 20_000
	assert v1["advance_cum"] == 20_000
	assert v1["due_this"] == 160_000
	prev = {k: v1[k] for k in ("gross_cum", "retention_cum", "advance_cum", "deductions_cum")}
	v2 = m.valuation_statement(700_000, prev, terms, deductions_cum=10_000)
	assert v2["retention_cum"] == 50_000  # capped at 5% of contract
	assert v2["retention_this"] == 30_000
	assert v2["advance_this"] == 50_000
	assert v2["deductions_this"] == 10_000
	assert v2["due_this"] == 500_000 - 30_000 - 50_000 - 10_000


def test_advance_never_makes_due_negative():
	terms = {"contract_value": 100_000, "retention_pct": 10, "advance_amount": 50_000,
	         "advance_rate_pct": 100}
	v = m.valuation_statement(10_000, None, terms, deductions_cum=0)
	assert v["due_this"] == 0
	assert v["advance_carried"] > 0


def test_negative_period_allowed_for_remeasure_down():
	terms = {"contract_value": 100_000, "retention_pct": 10}
	prev = {"gross_cum": 50_000, "retention_cum": 5_000}
	v = m.valuation_statement(40_000, prev, terms)
	assert v["gross_this"] == -10_000 and v["retention_this"] == -1_000 and v["due_this"] == -9_000


def test_release_and_guarantee():
	assert m.split_release([1000, 250.5, -3], 50) == [500.0, 125.25, 0.0]
	assert m.guarantee_reducible_to(100_000, 35_000) == 65_000


def test_plant_charge():
	h = m.plant_charge("Hour", 150, days_on_hire=5, hours_worked=30, min_hours_per_day=8)
	assert h["qty"] == 40 and h["amount"] == 6000
	assert h["utilisation_pct"] == 75.0
	d = m.plant_charge("Month", 30_000, days_on_hire=15, hours_worked=0)
	assert d["amount"] == 15_000


def test_planned_fraction_and_s():
	s, e = date(2026, 1, 1), date(2026, 1, 10)
	assert m.planned_fraction(s, e, date(2025, 12, 31)) == 0
	assert m.planned_fraction(s, e, date(2026, 1, 5)) == 0.5
	assert m.planned_fraction(s, e, date(2026, 2, 1)) == 1
	assert m.s_weight(0.5) == 0.5 and m.s_weight(0.25) < 0.25


def test_earned_value():
	ev = m.earned_value(bac=1000, pv=500, ev=400, ac=500)
	assert ev["cpi"] == 0.8 and ev["spi"] == 0.8
	assert ev["eac"] == 1250 and ev["vac"] == -250 and ev["cv"] == -100


def test_s_curve_reaches_total():
	lines = [{"value": 600, "start": date(2026, 1, 1), "end": date(2026, 3, 31)},
	         {"value": 400, "start": date(2026, 2, 1), "end": date(2026, 4, 30), "curve": "S"}]
	rows = m.s_curve(lines, date(2026, 1, 1), date(2026, 4, 30), today=date(2026, 2, 15),
	                 actual_by_month={date(2026, 1, 31): 100})
	assert rows[-1]["planned_cum"] == 1000 and rows[-1]["planned_pct"] == 100
	assert rows[0]["actual_cum"] == 100 and rows[-1]["actual_cum"] is None


def test_cashflow_peak_funding():
	jan, feb, mar = date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)
	rows = m.cashflow_forecast({jan: 100, feb: 100}, {jan: 80, feb: 80}, retention_pct=10,
	                           client_days=60, supplier_days=30)
	by = {r["month"]: r for r in rows}
	assert by[feb]["outflow"] == 80 and by[mar]["inflow"] == 90
	assert rows[0]["peak_funding"] == 80 and rows[-1]["cumulative"] == 20


def test_safety_and_workforce():
	assert m.ltifr(1, 500_000) == 2.0
	assert m.trir(2, 400_000) == 1.0
	assert m.saudisation_pct(3, 12) == 25.0


def test_health_score_bands():
	good = m.health_score(m.HealthInputs())
	assert good["score"] == 100 and good["band"] == "On Track"
	bad = m.health_score(m.HealthInputs(spi=0.7, cpi=0.75, overdue_rfis=6, lti_last_30=1))
	assert bad["band"] in ("At Risk", "Critical") and len(bad["drivers"]) == 4


def test_next_working_day_ksa_weekend():
	thu = date(2026, 12, 17)
	assert m.next_working_day(thu) == date(2026, 12, 20)  # skips Fri+Sat


def test_vat_base_worked_example():
	# contract 1,000,000, valuation gross 200,000, retention 20,000, advance recovery 20,000, VAT 15%
	assert m.vat_on(m.period_vat_base(200_000), 15) == 30_000  # allocate mode, VAT on invoice
	assert m.vat_on(m.period_vat_base(200_000, 20_000, 20_000, advance_by_credit_note=True), 15) == 27_000
	assert m.period_vat_base(200_000, 20_000, 20_000, retention_on_release=True, advance_by_credit_note=True) == 160_000
	assert m.period_vat_base(200_000, 0, 0, 5_000, ld_by_credit_note=True) == 195_000


def test_advance_vat_over_life_equals_contract_vat():
	# advance invoice taxes 100,000; recoveries reverse it; total taxable = contract value
	contract, advance = 1_000_000, 100_000
	periods = [200_000, 300_000, 300_000, 200_000]
	recovered, taxable = 0.0, advance
	for g in periods:
		rec = min(advance - recovered, g * 0.1)
		recovered += rec
		taxable += m.period_vat_base(g, 0, rec, advance_by_credit_note=True)
	assert recovered == advance and taxable == contract
