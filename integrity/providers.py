"""Independent Kaggle experiment. One provider = one outcome."""

from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from sklearn.model_selection import train_test_split

from .models import fit_and_score


def provider_table(archive):
    with ZipFile(archive) as z:

        def read(prefix, cols):
            [name] = [n for n in z.namelist() if n.startswith(prefix)]
            with z.open(name) as f:
                return pd.read_csv(f, usecols=cols)

        labels = read("Train-", ["Provider", "PotentialFraud"])
        bene = read("Train_Beneficiary", ["BeneID"])
        cols = [
            "BeneID",
            "ClaimID",
            "Provider",
            "InscClaimAmtReimbursed",
            "ClaimStartDt",
            "ClaimEndDt",
            "AttendingPhysician",
            "ClmDiagnosisCode_1",
        ]
        ip = read("Train_Inpatient", cols).assign(ip=1)
        op = read("Train_Outpatient", cols).assign(ip=0)
    claims = pd.concat([ip, op], ignore_index=True)
    if (
        claims.ClaimID.duplicated().any()
        or bene.BeneID.duplicated().any()
        or not claims.BeneID.isin(bene.BeneID).all()
    ):
        raise ValueError("Unexpected claim or beneficiary key")
    if (
        labels.Provider.duplicated().any()
        or set(labels.Provider) != set(claims.Provider)
        or set(labels.PotentialFraud) != {"Yes", "No"}
    ):
        raise ValueError("Invalid provider labels")
    claims["duration"] = (
        pd.to_datetime(claims.ClaimEndDt) - pd.to_datetime(claims.ClaimStartDt)
    ).dt.days + 1
    claims["zero"] = claims.InscClaimAmtReimbursed.eq(0)
    claims["missing_attending"] = claims.AttendingPhysician.isna()
    claims["missing_dx"] = claims.ClmDiagnosisCode_1.isna()
    x = claims.groupby("Provider", sort=True).agg(
        volume=("ClaimID", "size"),
        patients=("BeneID", "nunique"),
        inpatient_share=("ip", "mean"),
        mean_paid=("InscClaimAmtReimbursed", "mean"),
        median_paid=("InscClaimAmtReimbursed", "median"),
        max_paid=("InscClaimAmtReimbursed", "max"),
        zero_paid_share=("zero", "mean"),
        mean_days=("duration", "mean"),
        distinct_dx=("ClmDiagnosisCode_1", "nunique"),
        clinicians=("AttendingPhysician", "nunique"),
        missing_physician_share=("missing_attending", "mean"),
        missing_dx_share=("missing_dx", "mean"),
    )
    x["visits_per_person"] = x.volume / x.patients
    x["claims_per_clinician"] = x.volume / x.clinicians.clip(lower=1)
    x["dx_diversity"] = x.distinct_dx / x.volume
    y = (
        labels.set_index("Provider")
        .loc[x.index, "PotentialFraud"]
        .eq("Yes")
        .astype(int)
    )
    return (
        x,
        y,
        {
            "beneficiaries": len(bene),
            "inpatient": len(ip),
            "outpatient": len(op),
            "claims": len(claims),
            "providers": len(x),
            "flagged": int(y.sum()),
        },
    )


def provider_rules(train, score):
    # Frequency, reimbursement and repeat-use screens relative to training providers.
    cols = ["volume", "mean_paid", "visits_per_person", "claims_per_clinician"]
    return (score[cols] >= train[cols].quantile(0.9)).sum(axis=1).to_numpy()


def provider_split(y, seed):
    fitting, held_out = train_test_split(
        y.index, test_size=0.4, stratify=y, random_state=seed
    )
    validation, test = train_test_split(
        held_out, test_size=0.5, stratify=y.loc[held_out], random_state=seed + 1
    )
    return fitting, validation, test


def run_provider(cache, seed):
    x, y, audit = provider_table(cache / "kaggle.zip")
    train, val, test = provider_split(y, seed)
    ev = val.append(test)
    scores, _ = fit_and_score(
        x.loc[train],
        y.loc[train],
        x.loc[ev],
        provider_rules(x.loc[train], x.loc[ev]),
        seed,
    )
    scores["volume"] = x.loc[ev, "volume"].values
    out = {
        "audit": audit,
        "train": {"providers": len(train), "flagged": int(y.loc[train].sum())},
    }
    tie = np.random.default_rng(seed).permutation(len(ev))
    for name, idx in [("validation", val), ("test", test)]:
        mask = ev.isin(idx)
        truth = y.loc[idx].to_numpy()
        section = {"providers": len(idx), "flagged": int(truth.sum()), "methods": {}}
        for method, s in scores.items():
            a = s[mask]
            order = np.lexsort((tie[mask], -a))
            hits = int(truth[order[:100]].sum())
            section["methods"][method] = {
                "ap": round(float(average_precision_score(truth, a)), 6),
                "hits": hits,
                "precision": hits / 100,
                "recall": round(hits / int(truth.sum()), 6),
            }
        out[name] = section
    return out
