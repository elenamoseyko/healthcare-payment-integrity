"""Re-draw the scenarios and check one exploratory policy on later weeks."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from .cms import load_claims
from .evaluation import DEFAULT, metrics, ranks, run_claims
from .features import claim_rules, evidence
from .models import fit_and_score
from .simulation import KEY, inject, simulate
from .sources import prepare


def forward(rows, seed, rate):
    """Do not change the original partitions, random permutations or tie keys."""
    past, labels = simulate(rows, rate, seed)
    q = inject(rows.loc[rows.week.dt.year == 2023], rate, seed + 2023)
    q["case"] = np.random.default_rng(seed + 1).permutation(len(q)) + 1 + len(past)
    q["period"] = "forward"
    q = q.sort_values(["week", "case"]).reset_index(drop=True)
    obs = pd.concat([past, q.drop(columns=KEY + ["claim"])], ignore_index=True)
    labels = pd.concat([labels, q[KEY]], ignore_index=True)
    x = evidence(obs, labels.period.eq("reference"))
    train = labels.period.eq("train")
    final = labels.period.eq("forward")
    scores, _ = fit_and_score(
        x.loc[train],
        labels.loc[train, "scenario"].ne("baseline"),
        x.loc[final],
        claim_rules(x.loc[final]),
        seed,
    )
    model = XGBRegressor(
        n_estimators=130,
        max_depth=4,
        min_child_weight=8,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.9,
        tree_method="hist",
        n_jobs=2,
        random_state=seed,
    )
    # Expected fraction rather than the probability that any issue is present.
    # No ground truth from the scoring weeks enters this priority function.
    target = labels.loc[train, "excess"] / obs.loc[train, "amount"]
    model.fit(x.loc[train], target)
    scores["estimated_dollars"] = (
        np.clip(model.predict(x.loc[final]), 0, 1) * q.amount.to_numpy()
    )
    if q.week.value_counts().min() < DEFAULT:
        raise ValueError("Incomplete review window")
    return {
        "start": str(q.week.min().date()),
        "end": str(q.week.max().date()),
        "weeks": int(q.week.nunique()),
        "claims": len(q),
        "excess_cents": int(q.excess.sum()),
        "positives": int(q.scenario.ne("baseline").sum()),
        "methods": {
            m: metrics(q, ranks(q.week, q.case, s), DEFAULT) for m, s in scores.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(
        description="Replicate the default setting and evaluate a separate forward policy."
    )
    parser.add_argument("--cache", type=Path, default=Path(".cache/raw"))
    parser.add_argument("--out", type=Path, default=Path("reports"))
    opts = parser.parse_args()
    prepare(opts.cache, "cms", False)
    base, audit = load_claims(opts.cache)
    rate = 0.021
    opts.out.mkdir(exist_ok=True, parents=True)
    result = {
        "capacity": DEFAULT,
        "rate": rate,
        "forward_seed": 842,
        "forward": forward(base, 842, rate),
        "replicates": {},
    }
    print("Later window:", result["forward"], flush=True)
    for seed in range(842, 847):
        report, _ = run_claims(base, audit, seed, rate)
        methods = report["test"]["methods"]
        summary = {
            m: {
                k: v["budgets"][str(DEFAULT)][k]
                for k in ["hits", "captured_cents", "precision", "recall"]
            }
            for m, v in methods.items()
        }
        result["replicates"][str(seed)] = summary
        print(seed, summary, flush=True)
    (opts.out / "robustness.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
