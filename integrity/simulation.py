"""Create known outcomes *after* partitioning, with a separate answer key."""

import numpy as np
import pandas as pd

SCHEMES = ("duplicate", "repeat", "inflated", "unobservable")
PERIODS = {
    "reference": (2015, 2016),
    "train": (2017, 2020),
    "validation": (2021, 2021),
    "test": (2022, 2022),
}
KEY = ["scenario", "excess", "source", "case", "period"]


def inject(block, rate, seed):
    """Add delayed duplicate/repeat rows and modify other rows without overlap.

    Within the positives, target 25% duplicates, 25% repeats, 35% amount
    inflation, 15% unobservable. With half the issues producing a new row,
    positives/(N + positives/2) approximates the requested final prevalence.
    """
    if not 0 <= rate <= 0.15:
        raise ValueError("The simulation rate must be in [0, 0.15]")
    rng = np.random.default_rng(seed)
    base = block.copy().reset_index(drop=True)
    base["scenario"] = "baseline"
    base["excess"] = 0
    base["source"] = base.claim
    n = round(len(base) * rate / (1 - rate / 2))
    copies = round(n / 2)
    # Only copy a source if its new processing week lies in the same partition.
    eligible = base.index[base.week < base.week.max()]
    if copies > len(eligible):
        raise ValueError("Too few earlier processing weeks")
    parents = rng.choice(eligible, copies, replace=False)
    chosen = rng.choice(base.index.difference(parents), n - copies, replace=False)
    increased = chosen[: round(0.7 * len(chosen))]
    invisible = chosen[len(increased) :]
    new = np.ceil(
        base.loc[increased, "amount"].to_numpy() * rng.uniform(1.2, 3.5, len(increased))
    ).astype("int64")
    base.loc[increased, "scenario"] = "inflated"
    base.loc[increased, "excess"] = new - base.loc[increased, "amount"].to_numpy()
    base.loc[increased, "amount"] = new
    # Negative control for observability. The billed service is assumed absent,
    # with no change to the transaction record or its feature values.
    base.loc[invisible, "scenario"] = "unobservable"
    base.loc[invisible, "excess"] = base.loc[invisible, "amount"]
    extra = base.iloc[parents].copy().reset_index(drop=True)
    remain = ((base.week.max() - extra.week).dt.days // 7).to_numpy()
    delay = pd.to_timedelta(7 * rng.integers(1, np.minimum(4, remain) + 1), unit="D")
    extra["week"] += delay
    extra["scenario"] = "duplicate"
    is_repeat = np.arange(copies) >= copies // 2
    extra.loc[is_repeat, "scenario"] = "repeat"
    for col in ["start", "end"]:
        extra.loc[is_repeat, col] += delay[is_repeat]
    extra["excess"] = extra.amount
    return pd.concat([base, extra], ignore_index=True)


def simulate(rows, rate=0.021, seed=842):
    blocks = []
    for name, (start, end) in PERIODS.items():
        period = rows.loc[rows.week.dt.year.between(start, end)]
        if period.empty:
            raise ValueError(f"Empty split: {name}")
        block = inject(period, 0 if name == "reference" else rate, seed + start)
        block["period"] = name
        blocks.append(block)
    full = pd.concat(blocks, ignore_index=True)
    # Random identifiers break score ties independently of file or insertion order.
    full["case"] = np.random.default_rng(seed).permutation(len(full)) + 1
    full = full.sort_values(["week", "case"]).reset_index(drop=True)
    if full.groupby("source").period.nunique().max() != 1:
        raise ValueError("A simulation family straddles two periods")
    return full.drop(columns=KEY + ["claim"]), full[KEY].copy()
