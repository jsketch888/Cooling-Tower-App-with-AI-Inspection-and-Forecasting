import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ops_missions as om

COLD, HOT = "Cold water temperature [C]", "Hot (return) water temperature [C]"


def test_operate_baseline_and_fan_law():
    b = om.opt_baseline()
    assert b["ok"] and abs(b["P_fan"] - 120.0) < 1e-6 and b["Tcold"] < om.COLD_LIMIT
    half = om.operate(30, 22, 225, 0.5)
    assert abs(half["P_fan"] - 15.0) < 1e-6 and half["Tcold"] > b["Tcold"]       # P ~ speed^3, less air -> warmer
    assert om.operate(30, 22, 225, 1.0, coc=8)["water_m3h"] < b["water_m3h"]      # more cycles, less makeup
    assert om.fouled_kavl(2.1, 8.0) < 2.1 == om.fouled_kavl(2.1, 6.0)


def test_optimisation_challenge_is_achievable_not_trivial():
    assert not om.evaluate_optimisation(om.opt_baseline())["complete"]
    assert not om.evaluate_optimisation(om.operate(30, 22, 225, 0.75))["complete"]   # fan alone breaks the cold limit
    e = om.evaluate_optimisation(om.operate(30, 22, 190, 0.70))
    assert e["complete"] and e["cut"] >= om.OPT_TARGET_CUT and e["saved_per_year"] > 0


def test_balance_score_caps_when_limits_missed():
    w = dict(eff=1, P_tot=1, water_m3h=1, cost_h=1)
    ok = om.balance_score(om.operate(30, 22, 200, 0.8, coc=5.5), w)
    bad = om.balance_score(om.operate(30, 22, 200, 0.3, coc=5.5), w)
    assert ok["ok_cold"] and not bad["ok_cold"] and bad["total"] <= 40 < ok["total"]


def test_expert_benchmark_is_current():
    w = "Hot humid summer day"
    d, total = om.search_benchmark(w)
    fill, L, t = om.BENCHMARK[w]
    assert d.fill == fill and d.L == L and abs(total - t) < 1.0


def test_expert_grades():
    for w in om.WEATHERS:
        bench = om.BENCHMARK[w]
        good = om.run_day(w, om.ExpertDesign(bench[0], bench[1], 6.0, "vfd", setpoint=om.EXPERT_COLD_LIMIT - 0.15))
        assert om.grade(good, bench[2])[0] == "A"
        flat = om.run_day(w, om.ExpertDesign(bench[0], 225, 4.0, "fixed", fan_fixed=1.0))
        assert om.grade(flat, bench[2])[0] in "CDF"
    storm = om.run_day("Afternoon storm front", om.ExpertDesign("Standard splash fill (KaV/L 1.6)", 225, 4.0, "fixed"))
    assert storm["violations"] and om.grade(storm, 1.0)[0] == "F"


def test_every_fault_shows_symptoms_and_the_fix_works():
    normal = om.sensors(None)
    for f in om.FAULTS:
        cur, after = om.sensors(f), om.sensors(f, fixed=True)
        odd = om.suspicious(cur, normal)
        assert len(odd) >= 2, (f.key, odd)
        assert after[HOT] <= cur[HOT] + 1e-6 and after[COLD] <= cur[COLD] + 0.5, f.key   # low flow: colder but hot return
        if f.key != "humid":
            assert om.suspicious(after, normal) == [], (f.key, om.suspicious(after, normal))
    # faults that look alike must be told apart by at least one reading
    for a, b in (("low_flow", "pump"), ("fill_block", "nozzle"), ("fan_trip", "fan_belt"), ("humid", "fill_block")):
        A, B = om.sensors(om.FAULT_BY_KEY[a]), om.sensors(om.FAULT_BY_KEY[b])
        assert set(om.suspicious(A, normal)) != set(om.suspicious(B, normal)), (a, b)
    assert len(set(f.fix for f in om.FAULTS)) == len(om.FAULTS)
    assert om.score_fault(0, 0, 0) == 100 and om.score_fault(5, 5, 1) == 0
