"""Tiny in-memory fixtures. No downloads or patient records."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from integrity.cms import collapse
from integrity.evaluation import metrics, ranks
from integrity.features import claim_rules, evidence, prior
from integrity.models import fit_and_score
from integrity.providers import provider_split
from integrity.simulation import SCHEMES, inject, simulate
from integrity.sources import verify


def fixture():
    n = 250
    blocks = []
    for year in (2016, 2019, 2021, 2022):
        rows = pd.DataFrame(
            {
                "week": pd.Timestamp(f"{year}-01-08")
                + pd.to_timedelta((np.arange(n) % 40) * 7, unit="D"),
                "member": np.arange(n) % 12,
                "provider": np.arange(n) % 7,
                "kind": "carrier",
                "amount": 1000 + np.arange(n),
                "code": 3,
                "lines": 1,
            }
        )
        rows["start"] = rows.week - pd.Timedelta(days=4)
        rows["end"] = rows.start
        blocks.append(rows)
    d = pd.concat(blocks, ignore_index=True)
    d["claim"] = np.arange(len(d))
    return d


class Integrity(unittest.TestCase):
    def test_repeated_line_payments_count_once(self):
        lines = pd.concat([fixture().iloc[:1]] * 3, ignore_index=True)
        lines["amount"] = 843.97
        lines["code"] = [" ", "B1234", "G55"]
        lines.loc[1, "start"] -= pd.Timedelta(days=2)
        row, audit = collapse(lines, "dme")
        self.assertEqual(audit["lines"], 3)
        self.assertEqual(audit["multi_start"], 1)
        self.assertEqual(row.iloc[0].code, "B1234")
        self.assertEqual(audit["paid_cents"], 84397)
        lines.loc[1, "amount"] = 42
        with self.assertRaises(ValueError):
            collapse(lines, "dme")

    def test_simulation_has_no_answer_key_in_observations(self):
        obs, key = simulate(fixture(), 0.10, 45)
        obs2, key2 = simulate(fixture(), 0.10, 45)
        pd.testing.assert_frame_equal(obs, obs2)
        pd.testing.assert_frame_equal(key, key2)
        self.assertFalse(key.equals(simulate(fixture(), 0.10, 46)[1]))
        self.assertFalse(set(obs) & (set(key) | {"claim"}))
        self.assertFalse(key.case.duplicated().any())
        self.assertEqual(key.groupby("source").period.nunique().max(), 1)
        self.assertEqual(set(key.scenario), set(SCHEMES) | {"baseline"})
        self.assertTrue(
            key.loc[key.period == "reference", "scenario"].eq("baseline").all()
        )
        self.assertTrue(key.excess.between(0, obs.amount).all())
        self.assertEqual(
            key.excess.gt(0).tolist(), key.scenario.ne("baseline").tolist()
        )

    def test_scenarios_have_auditable_excess(self):
        src = fixture().iloc[:250]
        injected = inject(src, 0.14, 75)
        for row in injected.itertuples():
            old = src.loc[row.source]
            if row.scenario == "inflated":
                self.assertEqual(row.amount - old.amount, row.excess)
            if row.scenario == "unobservable":
                self.assertEqual(
                    (row.amount, row.start, row.week), (old.amount, old.start, old.week)
                )
            if row.scenario in ("duplicate", "repeat"):
                self.assertGreater(row.week, old.week)
                self.assertEqual(row.amount, row.excess)
                self.assertEqual(row.scenario == "duplicate", old.start == row.start)
            self.assertLessEqual(row.week, src.week.max())

    def test_same_week_never_counts_as_prior(self):
        d = pd.DataFrame(
            {
                "member": [1, 1, 2, 1, 2, 1],
                "week": pd.to_datetime(["2020-01-01"] * 3 + ["2020-01-08"] * 3),
            }
        )
        result = prior(d, ["member"])
        self.assertEqual(result.prior.tolist(), [0, 0, 0, 2, 1, 2])
        self.assertEqual(result.days.iloc[-1], 7)

    def test_future_payment_cannot_affect_earlier_features(self):
        obs, key = simulate(fixture(), 0.1, 15)
        ref = key.period.eq("reference")
        f = evidence(obs, ref)
        self.assertFalse(set(f) & (set(key) | {"member", "provider", "claim", "code"}))
        obs.loc[key.period.eq("test"), "amount"] *= 90
        pd.testing.assert_frame_equal(
            f.loc[key.period != "test"], evidence(obs, ref).loc[key.period != "test"]
        )

    def test_balanced_queue_and_ties(self):
        weeks = pd.Series([1, 1, 1, 2, 2], index=range(8, 13))
        cases = pd.Series([50, 30, 12, 40, 15], index=weeks.index)
        rank = ranks(weeks, cases, [2, 6, 6, 3, 1])
        self.assertEqual(rank.tolist(), [3, 2, 1, 1, 2])
        key = pd.DataFrame(
            {
                "scenario": ["baseline", "inflated", "duplicate", "baseline", "repeat"],
                "excess": [0, 10, 20, 0, 40],
            },
            index=weeks.index,
        )
        s = metrics(key, rank, 1)
        self.assertEqual((s["reviews"], s["hits"], s["captured_cents"]), (2, 1, 20))
        self.assertEqual(s["precision"], 0.5)

    def test_provider_splits_do_not_overlap(self):
        y = pd.Series([0, 0, 0, 0, 1] * 100)
        a, b, c = map(set, provider_split(y, 842))
        self.assertFalse((a & b) | (b & c) | (a & c))
        self.assertEqual(len(a | b | c), len(y))

    def test_three_models_fit_and_predict(self):
        obs, key = simulate(fixture(), 0.1, 842)
        x = evidence(obs, key.period == "reference")
        train = key.period == "train"
        test = key.period == "test"
        scores, _ = fit_and_score(
            x[train],
            key.scenario[train].ne("baseline"),
            x[test],
            claim_rules(x[test]),
            842,
        )
        self.assertEqual(set(scores), {"rules", "xgboost", "isolation"})
        for score in scores.values():
            self.assertEqual(len(score), test.sum())
            self.assertTrue(np.isfinite(score).all())

    def test_reject_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.csv"
            path.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                verify(path, {"bytes": 3, "sha256": "0" * 64})


if __name__ == "__main__":
    unittest.main()
