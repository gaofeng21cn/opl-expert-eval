"""Zero-dependency scientific analytics, Krippendorff's alpha IRR & QC module for opl-eval-core."""

from __future__ import annotations

from collections import Counter, defaultdict
import itertools
import math
import statistics
from typing import Any


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac)


def _numeric_stats(values: list[int | float]) -> dict[str, Any]:
    vals = sorted(float(v) for v in values)
    n = len(vals)
    if n == 0:
        return {"n": 0, "mean": None, "std": None, "median": None, "q1": None, "q3": None, "min": None, "max": None}
    mean_v = sum(vals) / n
    std_v = statistics.stdev(vals) if n >= 2 else 0.0
    return {
        "n": n,
        "mean": round(mean_v, 3),
        "std": round(std_v, 3),
        "median": round(_quantile(vals, 0.5), 3),
        "q1": round(_quantile(vals, 0.25), 3),
        "q3": round(_quantile(vals, 0.75), 3),
        "min": round(vals[0], 3),
        "max": round(vals[-1], 3),
    }


def krippendorff_alpha(
    units: list[list[Any]],
    *,
    level: str = "nominal",
) -> dict[str, Any]:
    """Compute exact Krippendorff's alpha (nominal or interval) supporting arbitrary missing data.

    `units`: list of coding units, where each inner list holds the non-null ratings given to that unit.
    """
    filtered = [[v for v in u if v is not None and v != ""] for u in units]
    pairable = [u for u in filtered if len(u) >= 2]
    if len(pairable) < 2:
        return {
            "alpha": None,
            "units_paired": len(pairable),
            "exact_agreement": None,
            "within_one_agreement": None,
            "reason": "insufficient_paired_units",
        }

    all_vals: list[Any] = []
    do_num = 0.0
    do_den = 0.0
    exact_hits = 0
    within1_hits = 0
    total_pairs = 0

    for u in pairable:
        m = len(u)
        all_vals.extend(u)
        if m < 2:
            continue
        unit_diff_sum = 0.0
        for a, b in itertools.combinations(u, 2):
            total_pairs += 1
            if a == b:
                exact_hits += 1
            if level == "interval":
                fa, fb = float(a), float(b)
                if abs(fa - fb) <= 1.0:
                    within1_hits += 1
                unit_diff_sum += (fa - fb) ** 2
            else:
                unit_diff_sum += 0.0 if a == b else 1.0
        # Each unordered pair contributes 2 ordered pairs; divide by (m - 1) matches Krippendorff's standard formula.
        do_num += (2.0 * unit_diff_sum) / (m - 1)
        do_den += m

    exact_rate = round(exact_hits / total_pairs, 4) if total_pairs > 0 else None
    within1_rate = round(within1_hits / total_pairs, 4) if (level == "interval" and total_pairs > 0) else None

    total_n = len(all_vals)
    if total_n < 2 or do_den <= 0:
        return {
            "alpha": None,
            "units_paired": len(pairable),
            "exact_agreement": exact_rate,
            "within_one_agreement": within1_rate,
            "reason": "insufficient_values",
        }

    d_obs = do_num / do_den

    # Expected disagreement over all pairs of pooled values from pairable units
    de_sum = 0.0
    if level == "interval":
        fvals = [float(v) for v in all_vals]
        mean_all = sum(fvals) / total_n
        # Sum_{i!=j} (v_i - v_j)^2 = 2 * N * Sum_i (v_i - mean)^2
        var_sum = sum((v - mean_all) ** 2 for v in fvals)
        de_sum = 2.0 * total_n * var_sum
    else:
        counts = Counter(all_vals)
        # Sum_{c} n_c * (N - n_c)
        de_sum = float(sum(cnt * (total_n - cnt) for cnt in counts.values()))

    d_exp = de_sum / (total_n * (total_n - 1))
    if d_exp <= 1e-12:
        return {
            "alpha": None,
            "units_paired": len(pairable),
            "exact_agreement": exact_rate,
            "within_one_agreement": within1_rate,
            "reason": "zero_expected_variance",
        }

    alpha = 1.0 - (d_obs / d_exp)
    return {
        "alpha": round(alpha, 4),
        "units_paired": len(pairable),
        "exact_agreement": exact_rate,
        "within_one_agreement": within1_rate,
        "reason": None,
    }


def collect_arm_ids(cases: list[dict[str, Any]] | None, l2_records: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for c in cases or []:
        for out in c.get("outputs") or []:
            aid = str(out.get("arm_id") or "").strip()
            if aid and aid not in seen:
                seen.append(aid)
    for rec in l2_records:
        for aid in rec.get("arm_order") or []:
            s = str(aid).strip()
            if s and s not in seen:
                seen.append(s)
    return seen


def compute_project_analytics(
    rubric: dict[str, Any],
    cases: list[dict[str, Any]] | None,
    l2_records: list[dict[str, Any]],
    *,
    min_duration_ms: int | None = None,
) -> dict[str, Any]:
    """Compute per-dimension/per-arm score summaries, Krippendorff's alpha, QC flags & disagreement queue."""
    assign_cfg = rubric.get("assignment") or {}
    threshold_ms = int(min_duration_ms if min_duration_ms is not None else assign_cfg.get("min_duration_ms", 5000))
    all_arms = collect_arm_ids(cases, l2_records)
    durations = [int(r["duration_ms"]) for r in l2_records if isinstance(r.get("duration_ms"), (int, float))]
    raters = sorted({str(r["rater_anon_id"]) for r in l2_records})
    scored_cases = sorted({str(r["case_id"]) for r in l2_records})

    question_summaries: list[dict[str, Any]] = []
    irr_rows: list[dict[str, Any]] = []
    disagreements: list[dict[str, Any]] = []

    for q in rubric.get("questions") or []:
        qid = str(q["id"])
        qtype = str(q["type"])
        scope = str(q.get("scope") or "case")
        group = str(q.get("group") or "")
        prompt = str(q.get("prompt") or qid)

        if qtype == "text":
            non_empty = 0
            for rec in l2_records:
                val = (rec.get("responses") or {}).get(qid)
                if scope == "per_arm" and isinstance(val, dict):
                    non_empty += sum(1 for v in val.values() if isinstance(v, str) and v.strip())
                elif isinstance(val, str) and val.strip():
                    non_empty += 1
            question_summaries.append(
                {
                    "id": qid,
                    "type": qtype,
                    "scope": scope,
                    "group": group,
                    "prompt": prompt,
                    "non_empty_comments": non_empty,
                }
            )
            continue

        if qtype == "likert":
            by_arm_vals: dict[str, list[float]] = defaultdict(list)
            unit_vals: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
            for rec in l2_records:
                cid = str(rec["case_id"])
                rid = str(rec["rater_anon_id"])
                val = (rec.get("responses") or {}).get(qid)
                if scope == "per_arm" and isinstance(val, dict):
                    for aid, v in val.items():
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            by_arm_vals[str(aid)].append(float(v))
                            unit_vals[(cid, str(aid))][rid] = float(v)
                elif isinstance(val, (int, float)) and not isinstance(val, bool):
                    by_arm_vals["overall"].append(float(val))
                    unit_vals[(cid, "overall")][rid] = float(val)

            stats_map = {k: _numeric_stats(v) for k, v in by_arm_vals.items()}
            ordered_keys = [a for a in all_arms if a in stats_map] + [k for k in stats_map if k not in all_arms]
            question_summaries.append(
                {
                    "id": qid,
                    "type": qtype,
                    "scope": scope,
                    "group": group,
                    "prompt": prompt,
                    "by_arm": {k: stats_map[k] for k in ordered_keys},
                }
            )
            irr = krippendorff_alpha([list(m.values()) for m in unit_vals.values()], level="interval")
            irr_rows.append({"id": qid, "scope": scope, "level": "interval", "prompt": prompt, **irr})
            for (cid, aid), rater_map in unit_vals.items():
                if len(rater_map) >= 2:
                    vs = list(rater_map.values())
                    spread = max(vs) - min(vs)
                    if spread >= 2.0:
                        disagreements.append(
                            {
                                "case_id": cid,
                                "question_id": qid,
                                "arm_id": aid,
                                "kind": "likert_spread",
                                "spread": round(spread, 2),
                                "values_by_rater": dict(sorted(rater_map.items())),
                            }
                        )

        elif qtype == "single_choice":
            counts_by_arm: dict[str, Counter[str]] = defaultdict(Counter)
            unit_vals_nom: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
            for rec in l2_records:
                cid = str(rec["case_id"])
                rid = str(rec["rater_anon_id"])
                val = (rec.get("responses") or {}).get(qid)
                if scope == "per_arm" and isinstance(val, dict):
                    for aid, v in val.items():
                        if v is not None and str(v) != "":
                            sv = str(v)
                            counts_by_arm[str(aid)][sv] += 1
                            unit_vals_nom[(cid, str(aid))][rid] = sv
                elif val is not None and str(val) != "":
                    sv = str(val)
                    counts_by_arm["overall"][sv] += 1
                    unit_vals_nom[(cid, "overall")][rid] = sv

            dist_out: dict[str, Any] = {}
            ordered_keys = [a for a in all_arms if a in counts_by_arm] + [k for k in counts_by_arm if k not in all_arms]
            for k in ordered_keys:
                ctr = counts_by_arm[k]
                tot = sum(ctr.values())
                dist_out[k] = {
                    "n": tot,
                    "options": {opt: {"count": cnt, "pct": round(cnt / tot, 4) if tot else 0.0} for opt, cnt in sorted(ctr.items())},
                }
            option_labels = {str(opt["value"]): str(opt["label"]) for opt in (q.get("options") or [])}
            question_summaries.append(
                {
                    "id": qid,
                    "type": qtype,
                    "scope": scope,
                    "group": group,
                    "prompt": prompt,
                    "option_labels": option_labels,
                    "by_arm": dist_out,
                }
            )
            irr = krippendorff_alpha([list(m.values()) for m in unit_vals_nom.values()], level="nominal")
            irr_rows.append({"id": qid, "scope": scope, "level": "nominal", "prompt": prompt, **irr})
            for (cid, aid), rater_map in unit_vals_nom.items():
                distinct = set(rater_map.values())
                if len(rater_map) >= 2 and len(distinct) >= 2:
                    disagreements.append(
                        {
                            "case_id": cid,
                            "question_id": qid,
                            "arm_id": aid,
                            "kind": "choice_disagreement",
                            "spread": float(len(distinct)),
                            "values_by_rater": dict(sorted(rater_map.items())),
                        }
                    )

        elif qtype == "multi_choice":
            counts_by_arm = defaultdict(Counter)
            totals_by_arm: Counter[str] = Counter()
            for rec in l2_records:
                val = (rec.get("responses") or {}).get(qid)
                if scope == "per_arm" and isinstance(val, dict):
                    for aid, items in val.items():
                        if isinstance(items, list):
                            totals_by_arm[str(aid)] += 1
                            for it in items:
                                counts_by_arm[str(aid)][str(it)] += 1
                elif isinstance(val, list):
                    totals_by_arm["overall"] += 1
                    for it in val:
                        counts_by_arm["overall"][str(it)] += 1
            dist_out = {}
            ordered_keys = [a for a in all_arms if a in totals_by_arm] + [k for k in totals_by_arm if k not in all_arms]
            for k in ordered_keys:
                tot = totals_by_arm[k]
                dist_out[k] = {
                    "n": tot,
                    "options": {opt: {"count": cnt, "pct": round(cnt / tot, 4) if tot else 0.0} for opt, cnt in sorted(counts_by_arm[k].items())},
                }
            option_labels = {str(opt["value"]): str(opt["label"]) for opt in (q.get("options") or [])}
            question_summaries.append(
                {
                    "id": qid,
                    "type": qtype,
                    "scope": scope,
                    "group": group,
                    "prompt": prompt,
                    "option_labels": option_labels,
                    "by_arm": dist_out,
                }
            )

        elif qtype == "pairwise":
            tally: dict[str, dict[str, int]] = {
                aid: {"wins": 0, "losses": 0, "ties": 0, "appearances": 0} for aid in all_arms
            }
            tie_credit: dict[str, float] = defaultdict(float)
            unit_pw: dict[str, dict[str, str]] = defaultdict(dict)
            for rec in l2_records:
                cid = str(rec["case_id"])
                rid = str(rec["rater_anon_id"])
                arm_order = [str(a) for a in (rec.get("arm_order") or [])]
                val = (rec.get("responses") or {}).get(qid)
                if not val:
                    continue
                sval = str(val)
                unit_pw[cid][rid] = sval
                for aid in arm_order:
                    tally.setdefault(aid, {"wins": 0, "losses": 0, "ties": 0, "appearances": 0})
                    tally[aid]["appearances"] += 1
                if sval == "tie":
                    weight = (1.0 / len(arm_order)) if arm_order else 0.0
                    for aid in arm_order:
                        tally[aid]["ties"] += 1
                        tie_credit[aid] += weight
                else:
                    tally.setdefault(sval, {"wins": 0, "losses": 0, "ties": 0, "appearances": 0})
                    tally[sval]["wins"] += 1
                    for aid in arm_order:
                        if aid != sval:
                            tally[aid]["losses"] += 1
            for aid, row in tally.items():
                app_n = row["appearances"]
                row["win_rate"] = round((row["wins"] + tie_credit.get(aid, 0.0)) / app_n, 4) if app_n > 0 else None  # type: ignore[assignment]
            question_summaries.append(
                {
                    "id": qid,
                    "type": qtype,
                    "scope": scope,
                    "group": group,
                    "prompt": prompt,
                    "by_arm": tally,
                }
            )
            irr = krippendorff_alpha([list(m.values()) for m in unit_pw.values()], level="nominal")
            irr_rows.append({"id": qid, "scope": scope, "level": "nominal", "prompt": prompt, **irr})
            for cid, rater_map in unit_pw.items():
                distinct = set(rater_map.values())
                if len(rater_map) >= 2 and len(distinct) >= 2:
                    disagreements.append(
                        {
                            "case_id": cid,
                            "question_id": qid,
                            "arm_id": "pairwise",
                            "kind": "pairwise_split",
                            "spread": float(len(distinct)),
                            "values_by_rater": dict(sorted(rater_map.items())),
                        }
                    )

        elif qtype == "ranking":
            ranks_by_arm: dict[str, list[int]] = defaultdict(list)
            for rec in l2_records:
                val = (rec.get("responses") or {}).get(qid)
                if isinstance(val, list):
                    for idx, aid in enumerate(val, start=1):
                        ranks_by_arm[str(aid)].append(idx)
            rank_out = {}
            for aid in [a for a in all_arms if a in ranks_by_arm] + [k for k in ranks_by_arm if k not in all_arms]:
                rs = ranks_by_arm[aid]
                rank_out[aid] = {
                    "n": len(rs),
                    "mean_rank": round(sum(rs) / len(rs), 3) if rs else None,
                    "first_place_rate": round(sum(1 for x in rs if x == 1) / len(rs), 4) if rs else None,
                }
            question_summaries.append(
                {
                    "id": qid,
                    "type": qtype,
                    "scope": scope,
                    "group": group,
                    "prompt": prompt,
                    "by_arm": rank_out,
                }
            )

    # Quality control signals
    fast_subs = [
        {"rater_anon_id": str(r["rater_anon_id"]), "case_id": str(r["case_id"]), "duration_ms": int(r["duration_ms"])}
        for r in l2_records
        if int(r.get("duration_ms") or 0) < threshold_ms
    ]

    recs_by_rater: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in l2_records:
        recs_by_rater[str(rec["rater_anon_id"])].append(rec)

    straight_lining: list[dict[str, Any]] = []
    for rid, rlist in sorted(recs_by_rater.items()):
        if len(rlist) < 5:
            continue
        for q in rubric.get("questions") or []:
            qid = str(q["id"])
            qtype = str(q["type"])
            scope = str(q.get("scope") or "case")
            if qtype not in ("likert", "single_choice", "pairwise"):
                continue
            vals: list[str] = []
            for rec in rlist:
                raw_v = (rec.get("responses") or {}).get(qid)
                if qtype == "pairwise":
                    arm_order = [str(a) for a in (rec.get("arm_order") or [])]
                    if raw_v in arm_order:
                        vals.append(f"slot_{arm_order.index(str(raw_v))}")
                    elif raw_v == "tie":
                        vals.append("tie")
                elif scope == "per_arm" and isinstance(raw_v, dict):
                    for v in raw_v.values():
                        if v is not None and v != "":
                            vals.append(str(v))
                elif raw_v is not None and raw_v != "":
                    vals.append(str(raw_v))
            if len(vals) < 5:
                continue
            top_val, top_cnt = Counter(vals).most_common(1)[0]
            ratio = top_cnt / len(vals)
            if ratio >= 0.9:
                straight_lining.append(
                    {
                        "rater_anon_id": rid,
                        "question_id": qid,
                        "dominant_value": top_val,
                        "ratio": round(ratio, 4),
                        "samples": len(vals),
                    }
                )

    disagreements.sort(key=lambda d: (-float(d["spread"]), d["case_id"], d["question_id"]))

    return {
        "schema_version": "opl_eval_analytics.v1",
        "rubric_version": str(rubric.get("rubric_version") or ""),
        "overview": {
            "total_submissions": len(l2_records),
            "unique_raters": len(raters),
            "unique_cases_scored": len(scored_cases),
            "median_duration_ms": int(statistics.median(durations)) if durations else None,
            "min_duration_ms_threshold": threshold_ms,
        },
        "arms": all_arms,
        "question_summaries": question_summaries,
        "inter_rater_reliability": irr_rows,
        "quality_control": {
            "fast_submissions_count": len(fast_subs),
            "fast_submissions": fast_subs[:25],
            "straight_lining_raters": straight_lining,
            "disagreed_cases_count": len(disagreements),
            "disagreed_cases": disagreements[:20],
        },
    }


def format_analytics_markdown(summary: dict[str, Any]) -> str:
    ov = summary["overview"]
    lines = [
        f"# Evaluation Analytics Summary (rubric {summary.get('rubric_version', '-')})",
        "",
        f"- Total submissions: **{ov['total_submissions']}** | Raters: **{ov['unique_raters']}** | Cases scored: **{ov['unique_cases_scored']}**",
        f"- Median dwell time: **{(ov['median_duration_ms'] / 1000.0):.1f}s**" if ov["median_duration_ms"] is not None else "- Median dwell time: N/A",
        "",
        "## Per-Dimension Scores",
        "",
    ]
    for qs in summary["question_summaries"]:
        title = f"### `{qs['id']}` ({qs['type']}, scope={qs['scope']})"
        lines.append(title)
        if qs["type"] == "likert":
            lines.append("| Arm | n | Mean ± SD | Median (IQR) | Min–Max |")
            lines.append("| --- | ---: | ---: | ---: | ---: |")
            for aid, st in (qs.get("by_arm") or {}).items():
                if st["n"] == 0:
                    continue
                lines.append(
                    f"| `{aid}` | {st['n']} | {st['mean']:.2f} ± {st['std']:.2f} | "
                    f"{st['median']:.2f} ({st['q1']:.2f}–{st['q3']:.2f}) | {st['min']:.0f}–{st['max']:.0f} |"
                )
        elif qs["type"] == "pairwise":
            lines.append("| Arm | Appearances | Wins | Ties | Losses | Win Rate |")
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
            for aid, st in (qs.get("by_arm") or {}).items():
                wr = f"{st['win_rate'] * 100:.1f}%" if st.get("win_rate") is not None else "N/A"
                lines.append(f"| `{aid}` | {st['appearances']} | {st['wins']} | {st['ties']} | {st['losses']} | {wr} |")
        elif qs["type"] == "ranking":
            lines.append("| Arm | n | Mean Rank | 1st Place Rate |")
            lines.append("| --- | ---: | ---: | ---: |")
            for aid, st in (qs.get("by_arm") or {}).items():
                fpr = f"{st['first_place_rate'] * 100:.1f}%" if st.get("first_place_rate") is not None else "N/A"
                lines.append(f"| `{aid}` | {st['n']} | {st['mean_rank']} | {fpr} |")
        elif qs["type"] in ("single_choice", "multi_choice"):
            opt_labels = qs.get("option_labels") or {}
            for aid, st in (qs.get("by_arm") or {}).items():
                parts = [
                    f"{opt_labels.get(opt, opt)}: {d['count']} ({d['pct'] * 100:.1f}%)"
                    for opt, d in st["options"].items()
                ]
                lines.append(f"- `{aid}` (n={st['n']}): " + (", ".join(parts) or "-"))
        elif qs["type"] == "text":
            lines.append(f"- Non-empty comments: {qs.get('non_empty_comments', 0)}")
        lines.append("")

    lines.append("## Inter-Rater Reliability (Krippendorff's α)")
    lines.append("")
    lines.append("| Question | Level | Paired Units | α | Exact | ±1 |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: |")
    for row in summary["inter_rater_reliability"]:
        alpha_s = f"{row['alpha']:.3f}" if row["alpha"] is not None else "N/A"
        ex_s = f"{row['exact_agreement'] * 100:.1f}%" if row["exact_agreement"] is not None else "N/A"
        w1_s = f"{row['within_one_agreement'] * 100:.1f}%" if row["within_one_agreement"] is not None else "-"
        lines.append(f"| `{row['id']}` | {row['level']} | {row['units_paired']} | {alpha_s} | {ex_s} | {w1_s} |")

    qc = summary["quality_control"]
    lines.extend(
        [
            "",
            "## Quality Control",
            "",
            f"- Fast submissions (< {ov['min_duration_ms_threshold'] / 1000.0:.1f}s): **{qc['fast_submissions_count']}**",
            f"- Straight-lining alerts: **{len(qc['straight_lining_raters'])}**",
            f"- Disagreed cases requiring review: **{qc['disagreed_cases_count']}**",
            "",
        ]
    )
    return "\n".join(lines)
