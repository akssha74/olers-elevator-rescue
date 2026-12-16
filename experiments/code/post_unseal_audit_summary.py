"""POST-UNSEAL AUDIT: "summary" section of research/next-test-2019-audit.json, computed from sections task1-task3
(no data access beyond that file)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from post_unseal_audit_2019_contamination import AUDIT_JSON, update_audit  # noqa: E402

PER = ("2014_2018", "2019", "B1_2020_2021", "dev_2022_2024", "B2_2025")


def main():
    d = json.load(open(AUDIT_JSON))
    t1, t2, t3 = d["task1"], d["task2"], d["task3"]
    al = t1["access_log"]
    wc = t1["window_checks"]
    est_windows_in_2019 = (wc["events_2019_build"]["pilot_flag_true_in_2019"] == 0
                           and all(2019 not in wc[k]["event_years"] for k in wc if isinstance(wc[k], dict) and "event_years" in wc[k])
                           and al["layer_2019_queries_with_time_window_filter"] == 0)
    s = {"task1_verdict": {
            "effect_estimate_on_a_2019_outage_window": not est_windows_in_2019,
            "outcome_statistic_inside_a_2019_outage_window": t1["execution_validity_manhattan_2019"]["present"],
            "which": "execution-validity check 2: Manhattan 2019-07-13 blackout-ZIP hourly 353 profile",
            "full_2019_353_rows_on_disk": True,
            "access_log_layer_2019_entries": al["entries_layer_2019"],
            "access_log_layer_2019_by_purpose": {g["purpose"]: g["queries"] for g in al["layer_2019_by_purpose"]}},
         "task2": {"events_pilot_definition_2019": t2["events"]["events_pilot_definition_2019"],
                   "by_scenario": {k: {x: v[x] for x in ("eligible_counties_2019", "events_with_dq_pass_outage_window",
                                                         "outage_windows_dq_pass", "placebo_windows_primary",
                                                         "customers_out_peak_sum_outage_windows")}
                                   for k, v in t2["windows"].items() if k.startswith("S")},
                   "no_active_warning_events": {k: t2["warnings"][k].get("n_no_active_warning") for k in t2["warnings"]
                                                if k.startswith("S")},
                   "e19_queries_full_minimal": [t2["eligibility_rule_E19"]["queries_full_table_(panel_counties_passing_b)"],
                                                t2["eligibility_rule_E19"]["queries_minimal_(S0_selected_window_counties_passing_b)"]],
                   "predictions_finite_share_2019": t2["instruments"]["finite_share_2019"],
                   "weather_panel_nan_share_2019": t2["weather"]["panel_nan_share_2019"]["tmin"]},
         "task3": {}}
    for key in ("a20k_min4h", "b5k_min4h", "study_min4h"):
        t = t3["onsets"][key]
        s["task3"][key] = {"total": sum(v["total"] for v in t.values()), "fresh": sum(v["fresh_total"] for v in t.values()),
                           "in_analysed_window": sum(v["used_window"] for v in t.values()),
                           "fresh_by_period": {p: sum(v["by_period"][p]["fresh"] for v in t.values()) for p in PER},
                           "all_by_period": {p: sum(v["by_period"][p]["all"] for v in t.values()) for p in PER}}
    update_audit("summary", s)
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
