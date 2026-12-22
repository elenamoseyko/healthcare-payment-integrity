"""Fixed weekly budgets, matched comparisons, blinded case evidence."""

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from xgboost import DMatrix

from .features import claim_rules, evidence
from .models import METHODS, fit_and_score
from .simulation import SCHEMES, simulate

CAPACITIES = (5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100)
DEFAULT = 25


def ranks(week, identifier, scores):
    # Deterministic jitter-free ordering. Equal scores share the same random tie key.
    order = pd.DataFrame({"week": week, "id": identifier, "score": scores})
    order = order.sort_values(["week", "score", "id"], ascending=[True, False, True])
    return (order.groupby("week").cumcount() + 1).reindex(week.index)


def metrics(key, rank, budget):
    chosen = rank <= budget
    selected = key.loc[chosen]
    tp = int((selected.scenario != "baseline").sum())
    positive = int((key.scenario != "baseline").sum())
    captured = int(selected.excess.sum())
    return {
        "reviews": len(selected),
        "hits": tp,
        "false_positives": len(selected) - tp,
        "precision": round(tp / len(selected), 6),
        "recall": round(tp / positive, 6),
        "captured_cents": captured,
        "excess_share": round(captured / int(key.excess.sum()), 6),
        "by_scheme": {s: int(selected.scenario.eq(s).sum()) for s in SCHEMES},
    }


def paired_weeks(frame, seed):
    """Resample matched weekly counts. Conditional on a single synthetic run."""
    weekly = {}
    for m in METHODS:
        weekly[m] = (
            ((frame[m] <= DEFAULT) & frame.scenario.ne("baseline"))
            .groupby(frame.week)
            .sum()
            .to_numpy()
        )
    diff = weekly["xgboost"] - weekly["rules"]
    boot = (
        np.random.default_rng(seed)
        .choice(diff, (3000, len(diff)), replace=True)
        .mean(axis=1)
    )
    return {
        "mean_extra_hits_per_week": round(float(diff.mean()), 3),
        "percentile95": [round(float(v), 3) for v in np.quantile(boot, [0.025, 0.975])],
    }


def summarize(frame, scores, seed):
    key = frame[["scenario", "excess"]]
    y = key.scenario.ne("baseline")
    counts = frame.week.value_counts()
    if counts.min() < max(CAPACITIES):
        raise ValueError("A week is too small for the largest review policy")
    result = {
        "claims": len(frame),
        "weeks": len(counts),
        "positives": int(y.sum()),
        "by_scheme": {s: int(key.scenario.eq(s).sum()) for s in SCHEMES},
        "excess_cents": int(key.excess.sum()),
        "methods": {},
    }
    for method, score in scores.items():
        rank = ranks(frame.week, frame.case, score)
        frame[method] = rank
        result["methods"][method] = {
            "ap": round(float(average_precision_score(y, score)), 6),
            "budgets": {str(k): metrics(key, rank, k) for k in CAPACITIES},
        }
    result["paired"] = paired_weeks(frame, seed)
    return result


def sample_week(frame, features, model, week):
    """Display only the union of the three queues. Do not expose raw source keys, NPIs or patients."""
    sample = frame.loc[
        frame.week.eq(week)
        & (
            frame[list(METHODS)].min(axis=1).le(max(CAPACITIES))
            | frame.excess.eq(frame.excess.max())
        )
    ]
    shap = model.get_booster().predict(
        DMatrix(features.loc[sample.index]), pred_contribs=True
    )
    output = []
    for (idx, row), effects in zip(sample.iterrows(), shap, strict=True):
        x = features.loc[idx]
        reasons = np.argsort(-effects[:-1])[:2]
        output.append(
            {
                "id": f"C-{row['case']:06}",
                "kind": str(row.kind),
                "paid": int(row.amount),
                "multiple": round(float(x.peer_multiple), 3),
                "lag": int(x.processing_lag),
                "prior": int(x.history_count),
                "days": int(x.days_since_match),
                "matched": int(x.matched_before),
                "lines": int(x.lines),
                "duration": int(x.service_days),
                "volume": int(x.provider_volume),
                "drivers": [
                    [features.columns[j], round(float(effects[j]), 3)]
                    for j in reasons
                    if effects[j] > 0
                ],
                "ranks": [int(row[m]) for m in METHODS],
                "outcome": row.scenario,
                "excess": int(row.excess),
            }
        )
    return {"week": str(week.date()), "cases": output}


def run_claims(base, audit, seed, rate, detail_path=None):
    rows, key = simulate(base, rate, seed)
    ref = key.period.eq("reference")
    train = key.period.eq("train")
    ev = key.period.isin(["validation", "test"])
    x = evidence(rows, ref)
    scores, model = fit_and_score(
        x.loc[train],
        key.loc[train, "scenario"].ne("baseline"),
        x.loc[ev],
        claim_rules(x.loc[ev]),
        seed,
    )
    out = {
        "audit": audit,
        "reference": int(ref.sum()),
        "train": {
            "claims": int(train.sum()),
            "positives": int(key.loc[train, "scenario"].ne("baseline").sum()),
        },
        "excluded_partial_2023": int((base.week.dt.year == 2023).sum()),
        "features": list(x.columns),
    }
    for name in ["validation", "test"]:
        subset = key.loc[ev, "period"].eq(name).to_numpy()
        mask = key.period.eq(name)
        frame = key.loc[mask, ["case", "scenario", "excess"]].join(
            rows.loc[mask, ["week", "amount", "kind"]]
        )
        out[name] = summarize(frame, {k: v[subset] for k, v in scores.items()}, seed)
        if name == "test":
            largest = frame.loc[frame.excess.idxmax()]
            picks = list(dict.fromkeys([frame.week.max(), largest.week]))
            casebook = {
                "largest_case": f"C-{largest['case']:06}",
                "windows": [sample_week(frame, x, model, week) for week in picks],
            }
            if detail_path:
                details = frame.rename(
                    columns={
                        "amount": "paid_cents",
                        "excess": "excess_cents",
                        **{m: m + "_rank" for m in METHODS},
                    }
                )
                details.to_csv(
                    detail_path, index=False, compression={"method": "gzip", "mtime": 0}
                )
    return out, casebook
