"""CONFIRM-v2 C2 task 6: unit tests of the baseline builder and the sealed binning on synthetic data (no CAD data)."""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_c2_baseline as B  # noqa: E402
import v2_c2_calls as X  # noqa: E402

H = pd.date_range("2021-01-01", "2021-12-31 23:00", freq="h")
PATTERN = pd.Series((H.dayofweek * 24 + H.hour) % 7 + 0.5 * (H.hour >= 12), index=H, dtype=float)
T0 = pd.Timestamp("2021-06-15 14:00")


def test_weekly_pattern_recovered():
    e, n = B.expected(PATTERN, T0, pd.DatetimeIndex([]))
    t = T0 + pd.to_timedelta(B.KS, unit="h")
    assert np.allclose(e, PATTERN.reindex(t).values) and (n == 8).all()


SEP = pd.Series((1.0 + 0.5 * np.sin(H.hour / 24 * 2 * np.pi)) * (1.0 + 0.3 * (H.dayofweek >= 5)), index=H)


def test_level_shape_recovers_separable_pattern():
    sh = B.shape_profile([SEP], (2020, 2021, 2022))
    assert abs(sh[0].mean() - 1) < 1e-12 and abs(sh[1].mean() - 1) < 1e-12
    e, n, level = B.expected_ls(SEP * 3.0, T0, pd.DatetimeIndex([]), sh)
    t = T0 + pd.to_timedelta(B.KS, unit="h")
    assert n == 56 * 24 - 25 + 1 and np.allclose(e, 3.0 * SEP.reindex(t).values, rtol=1e-3)


def test_level_window_bounds_and_exclusions():
    sh = (np.ones(24), np.ones(7))
    c = pd.Series(1.0, index=H)
    c[T0 - pd.Timedelta(hours=24)] = 1000.0
    c[T0 - pd.Timedelta(days=56, hours=1)] = 1000.0
    e, n, level = B.expected_ls(c, T0, pd.DatetimeIndex([]), sh)
    assert level == 1.0 and np.allclose(e, 1.0)
    c[T0 - pd.Timedelta(hours=25)] = 1000.0
    ex = pd.DatetimeIndex([T0 - pd.Timedelta(hours=25)])
    assert B.expected_ls(c, T0, ex, sh)[2] == 1.0 and B.expected_ls(c, T0, ex, sh)[1] == n - 1


def test_level_needs_336_hours():
    sh = (np.ones(24), np.ones(7))
    c = pd.Series(1.0, index=H)
    lv = pd.date_range(T0 - pd.Timedelta(days=56), T0 - pd.Timedelta(hours=25), freq="h")
    e, n, _ = B.expected_ls(c, T0, lv[: len(lv) - 335], sh)
    assert n == 335 and np.isnan(e).all()
    e, n, _ = B.expected_ls(c, T0, lv[: len(lv) - 336], sh)
    assert n == 336 and np.isfinite(e).all()


def test_mean_over_weeks():
    c = pd.Series(0.0, index=H)
    for w in range(1, 9):
        c[T0 - pd.Timedelta(days=7 * w)] = w
    e, n = B.expected(c, T0, pd.DatetimeIndex([]))
    assert e[list(B.KS).index(0)] == np.mean(range(1, 9)) and n[list(B.KS).index(0)] == 8


def test_exclusion_and_missing_are_skipped():
    c = pd.Series(1.0, index=H)
    lags = [T0 - pd.Timedelta(days=7 * w) for w in range(1, 9)]
    c[lags[0]] = 100.0
    c[lags[1]] = np.nan
    e, n = B.expected(c, T0, pd.DatetimeIndex([lags[0], lags[2]]))
    i = list(B.KS).index(0)
    assert e[i] == 1.0 and n[i] == 5


def test_all_excluded_is_nan():
    c = pd.Series(1.0, index=H)
    lags = pd.DatetimeIndex([T0 - pd.Timedelta(days=7 * w) for w in range(1, 9)])
    e, n = B.expected(c, T0, lags)
    i = list(B.KS).index(0)
    assert np.isnan(e[i]) and n[i] == 0 and np.isfinite(np.delete(e, i)).all()


def test_lags_outside_own_window():
    lag = B.lag_hours(T0)
    gap = (T0.to_datetime64() - lag) / np.timedelta64(1, "h")
    assert gap.min() >= 96 and gap.max() == 24 + 56 * 24


def test_before_coverage_is_nan():
    c = PATTERN[PATTERN.index >= "2021-06-01"]
    e, n = B.expected(c, T0, pd.DatetimeIndex([]))
    assert (n < 8).all() and (n >= 1).all()


def test_same_wall_clock_hour_across_dst():
    t = pd.Timestamp("2021-03-20 09:00")
    lag = pd.DatetimeIndex(B.lag_hours(t)[list(B.KS).index(0)])
    assert (lag.hour == 9).all() and (lag.dayofweek == t.dayofweek).all()


def test_dst_bad_hours():
    bad = X.dst_bad_hours("America/New_York", "2021-01-01", "2022-01-01")
    assert list(bad) == [pd.Timestamp("2021-03-14 02:00"), pd.Timestamp("2021-11-07 01:00")]
    bad = X.dst_bad_hours("America/Chicago", "2021-01-01", "2022-01-01")
    assert len(bad) == 2


def test_sealed_calls_dropped_and_hours_nan():
    seal = pd.DataFrame({"fips": [1, 2], "source": ["x", "x"],
                         "start_local": pd.to_datetime(["2021-06-14 14:00", "2021-06-14 14:00"]),
                         "end_local": pd.to_datetime(["2021-06-18 14:00", "2021-06-18 14:00"]), "reason": ["t", "t"]})
    d = pd.DataFrame({"fips": [1, 1, 1, 2], "hour": pd.to_datetime(["2021-06-10 10:00", "2021-06-15 14:00",
                                                                    "2021-06-18 14:00", "2021-06-01 00:00"])})
    kept = X.drop_sealed(d, seal)
    assert len(kept) == 2 and not kept.hour.isin(X.sealed_hours(seal, 1)).any()
    hours = pd.date_range("2021-06-01", "2021-06-30 23:00", freq="h")
    c = X.bin_counts(kept, 1, hours, X.sealed_hours(seal, 1))
    s = X.sealed_hours(seal, 1)
    assert len(s) == 97 and c[s].isna().all() and c.drop(s).sum() == 1.0
    assert c[pd.Timestamp("2021-06-10 10:00")] == 1.0


def test_calls_refuse_without_seal():
    old = X.SEALED
    X.SEALED = os.path.join(tempfile.mkdtemp(), "none.csv")
    try:
        X.calls("sf")
    except RuntimeError as e:
        assert "not defined" in str(e)
    else:
        raise AssertionError("calls() ran without S")
    finally:
        X.SEALED = old


def test_observed_refused_for_confirm_roles():
    try:
        B.run(("C2-confirm",), with_observed=True)
    except RuntimeError as e:
        assert "development roles only" in str(e)
    else:
        raise AssertionError("observed counts allowed for a confirm role")


def test_cincinnati_crosswalk():
    c = X.cincinnati_class
    assert c("STUCK") == c("=STUCK") == c("STUCK     56B1") == c("TRAP - 56D2 ELEVATOR") == "primary"
    assert c("INVEST - STUCK     56O2") == c("INVEST - 56B3 ELEV/ESCALATOR") == "primary"
    assert c("INFOF     56O1") == c("REF - 56O1 MALF, NOTIFY CO/B&I") == c("INVEST - 73B4 BOAT STUCK") == "excluded"
    assert c("SICK - 26O20 OBJECT STUCK") == c("OUTDR 67C1") == c("STILL - (C) 57D13F LGELEV EXPL") == "excluded"


if __name__ == "__main__":
    tests = [(k, v) for k, v in dict(globals()).items() if k.startswith("test_")]
    for k, f in tests:
        f()
        print("ok", k, flush=True)
    print(f"{len(tests)} tests passed")
