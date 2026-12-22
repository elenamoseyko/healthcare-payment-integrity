"""Evidence available by the processing week in a retrospective audit."""

import numpy as np
import pandas as pd


def prior(rows, keys):
    """For each group, get counts and recency strictly before this week."""
    week_keys = keys + ["week"]
    weekly = (
        rows.groupby(week_keys, sort=False, observed=True)
        .size()
        .rename("n")
        .reset_index()
    )
    history = weekly.groupby(keys, sort=False, observed=True)
    weekly["prior"] = history.n.cumsum() - weekly.n
    weekly["days"] = (weekly.week - history.week.shift()).dt.days
    return rows[week_keys].merge(
        weekly[week_keys + ["prior", "days"]],
        on=week_keys,
        how="left",
        sort=False,
        validate="many_to_one",
    )


def evidence(rows, reference):
    if not rows.week.is_monotonic_increasing or not rows.index.equals(
        pd.RangeIndex(len(rows))
    ):
        raise ValueError("Sort claims by processing week and reset the index")
    if (
        not reference.any()
        or rows.loc[reference, "week"].max() >= rows.loc[~reference, "week"].min()
    ):
        raise ValueError("The price reference must precede scoring")
    # Price tables are frozen before fitting or scoring. Shrink sparse cells
    # to a claim-type median to avoid single-record baselines.
    d = rows.copy()
    d["size"] = pd.cut(d.lines, [0, 1, 3, 8, 20, float("inf")], labels=False)
    ref = d.loc[reference]
    keys = ["kind", "code", "size"]
    price = (
        ref.groupby(keys, observed=True)
        .amount.agg(["median", "size"])
        .rename(columns={"size": "support"})
    )
    med = d[keys].join(price, on=keys)
    fallback = d.kind.map(ref.groupby("kind", observed=True).amount.median()).astype(
        float
    )
    usual = med["median"].where(med.support >= 20, fallback)
    if usual.isna().any() or (usual <= 0).any():
        raise ValueError("Missing positive claim-type benchmark")
    matching = ["kind", "member", "provider", "code"]
    prev = prior(d, matching)
    exact = prior(d, matching + ["start", "end", "amount", "lines"])
    org = prior(d, ["provider", "kind"])
    x = pd.DataFrame(
        {
            "paid_usd": d.amount / 100,
            "peer_multiple": d.amount / usual,
            "lines": d.lines,
            "service_days": (d.end - d.start).dt.days + 1,
            "processing_lag": (d.week - d.end).dt.days,
            "matched_before": exact.prior.gt(0).astype(int),
            "history_count": prev.prior,
            "days_since_match": prev.days.fillna(366).clip(upper=366),
            "provider_volume": org.prior,
        }
    )
    x = pd.concat([x, pd.get_dummies(d.kind, prefix="file", dtype=int)], axis=1)
    if not np.isfinite(x.to_numpy()).all():
        raise ValueError("Non-finite features")
    return x.astype("float32")


def claim_rules(x):
    """Rank by a fixed point schedule. No outcomes or fitted cutoffs."""
    return (
        6 * x.matched_before
        + 2 * (x.days_since_match <= 14).astype(int)
        + 2 * (x.peer_multiple >= 2).astype(int)
        + 2 * (x.peer_multiple >= 4).astype(int)
        + (x.processing_lag > 14).astype(int)
    ).to_numpy()
