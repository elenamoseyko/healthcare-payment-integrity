"""Collapse CMS line files to one payment per claim, then link enrollment."""

from zipfile import ZipFile

import numpy as np
import pandas as pd

FORMATS = {
    "carrier": ("carrier.zip", "CARR_CLM_BLG_NPI_NUM"),
    "inpatient": ("inpatient.csv", "ORG_NPI_NUM"),
    "outpatient": ("outpatient.zip", "ORG_NPI_NUM"),
    "dme": ("dme.csv", "PRVDR_NPI"),
}


def collapse(lines, kind):
    """Keep one claim-level paid total. Respect multiple service dates on DME."""
    required = ["member", "claim", "provider", "start", "end", "week", "amount"]
    if lines[required].isna().any().any() or not np.isfinite(lines.amount).all():
        raise ValueError(f"Missing claim key, date or payment in {kind}")
    lines = lines.copy()
    lines["amount"] = np.rint(lines.amount * 100).astype("int64")
    lines["code"] = lines["code"].str.strip().replace("", None)
    g = lines.groupby("claim", sort=False)
    # Service dates may legitimately span multiple rows. Other keys must agree.
    if (g[["member", "provider", "amount", "week"]].nunique() > 1).any().any():
        raise ValueError(f"Inconsistent claim header in {kind}")
    claim = g.agg(
        member=("member", "first"),
        provider=("provider", "first"),
        amount=("amount", "first"),
        week=("week", "first"),
        start=("start", "min"),
        end=("end", "max"),
        code=("code", "first"),
        lines=("claim", "size"),
    ).reset_index()
    claim["code"] = claim.code.fillna("UNK")
    claim["kind"] = kind
    if ((claim.end < claim.start) | (claim.week < claim.end)).any():
        raise ValueError(f"Illogical dates in {kind}")
    audit = {
        "lines": len(lines),
        "claims": len(claim),
        "paid": int((claim.amount > 0).sum()),
        "multi_start": int((g.start.nunique() > 1).sum()),
        "paid_cents": int(claim.amount.clip(lower=0).sum()),
    }
    return claim.loc[claim.amount > 0].copy(), audit


def load_claims(cache):
    with ZipFile(cache / "beneficiary.zip") as z:
        enrollment = pd.concat(
            [
                pd.read_csv(
                    z.open(n), sep="|", usecols=["BENE_ID", "BENE_ENROLLMT_REF_YR"]
                )
                for n in sorted(z.namelist())
                if n.startswith("beneficiary_") and n.endswith(".csv")
            ],
            ignore_index=True,
        )
    enrollment = enrollment.rename(
        columns={"BENE_ID": "member", "BENE_ENROLLMT_REF_YR": "year"}
    )
    if enrollment.duplicated().any() or enrollment.isna().any().any():
        raise ValueError("Invalid enrollment key")
    audit = {
        "enrolled_people": int(enrollment.member.nunique()),
        "enrollment_by_year": {
            str(k): int(v)
            for k, v in enrollment.year.value_counts().sort_index().items()
        },
        "files": {},
    }
    frames = []
    for kind, (name, provider) in FORMATS.items():
        columns = {
            "BENE_ID": "member",
            "CLM_ID": "claim",
            provider: "provider",
            "CLM_FROM_DT": "start",
            "CLM_THRU_DT": "end",
            "NCH_WKLY_PROC_DT": "week",
            "CLM_PMT_AMT": "amount",
            "HCPCS_CD": "code",
        }
        lines = pd.read_csv(
            cache / name,
            sep="|",
            usecols=list(columns),
            dtype={"HCPCS_CD": "string"},
            low_memory=False,
        ).rename(columns=columns)
        for col in ["start", "end", "week"]:
            lines[col] = pd.to_datetime(lines[col], format="%d-%b-%Y", errors="raise")
        claims, counts = collapse(lines, kind)
        audit["files"][kind] = counts
        frames.append(claims)
        del lines
    rows = pd.concat(frames, ignore_index=True)
    rows["year"] = rows.start.dt.year
    rows = rows.merge(
        enrollment.assign(matched=True),
        on=["member", "year"],
        how="left",
        validate="many_to_one",
    )
    audit["unmatched_service_years"] = int(rows.matched.isna().sum())
    audit["people_with_paid_claims"] = int(rows.member.nunique())
    if audit["unmatched_service_years"]:
        raise ValueError("Some paid claims lack a beneficiary-year match")
    if rows.duplicated(["kind", "claim"]).any():
        raise ValueError("Duplicate claims after linkage")
    rows = (
        rows.drop(columns=["year", "matched"])
        .sort_values(["week", "kind", "claim"])
        .reset_index(drop=True)
    )
    # Keys support grouping only. Replace them before simulation and export.
    for col in ["member", "provider", "code"]:
        rows[col] = pd.factorize(rows[col], sort=True)[0].astype("int32")
    rows["claim"] = np.arange(len(rows))
    rows["kind"] = rows.kind.astype("category")
    return rows, audit
