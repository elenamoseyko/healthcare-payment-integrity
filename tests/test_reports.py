"""Contract checks for the checked-in benchmark and offline review."""

import json
import unittest
from pathlib import Path

from integrity.evaluation import CAPACITIES, METHODS
from integrity.review import build
from integrity.sources import SOURCES

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "reports"


def load(name):
    return json.loads((FILES / f"{name}.json").read_text(encoding="utf-8"))


class SavedResults(unittest.TestCase):
    def test_data_contract(self):
        report = load("cms")
        files = report["audit"]["files"]
        self.assertEqual(sum(f["lines"] for f in files.values()), 1857990)
        self.assertEqual(sum(f["claims"] for f in files.values()), 552007)
        self.assertEqual(sum(f["paid"] for f in files.values()), 529452)
        self.assertEqual(report["audit"]["unmatched_service_years"], 0)
        provider = load("provider")
        hashes = {**report["sha256"], "kaggle.zip": provider["sha256"]}
        self.assertEqual(hashes, {n: d["sha256"] for n, d in SOURCES.items()})
        audit = provider["audit"]
        self.assertEqual(audit["claims"], audit["inpatient"] + audit["outpatient"])
        for col in ["providers", "flagged"]:
            self.assertEqual(
                audit[col],
                sum(provider[p][col] for p in ("train", "validation", "test")),
            )
        self.assertNotIn("kaggle.zip", report["sha256"])

    def test_every_budget_reconciles(self):
        for part in ["validation", "test"]:
            d = load("cms")[part]
            self.assertEqual(sum(d["by_scheme"].values()), d["positives"])
            for m in METHODS:
                last_hits = last_excess = 0
                for k in CAPACITIES:
                    v = d["methods"][m]["budgets"][str(k)]
                    self.assertEqual(v["reviews"], d["weeks"] * k)
                    self.assertEqual(v["hits"] + v["false_positives"], v["reviews"])
                    self.assertEqual(sum(v["by_scheme"].values()), v["hits"])
                    self.assertLessEqual(last_hits, v["hits"])
                    self.assertLessEqual(last_excess, v["captured_cents"])
                    self.assertLessEqual(v["captured_cents"], d["excess_cents"])
                    self.assertAlmostEqual(
                        v["precision"], v["hits"] / v["reviews"], places=5
                    )
                    self.assertAlmostEqual(
                        v["recall"], v["hits"] / d["positives"], places=5
                    )
                    last_hits, last_excess = v["hits"], v["captured_cents"]

    def test_review_queues_include_every_rank_and_no_raw_ids(self):
        data = load("examples")
        self.assertEqual(len(data["windows"]), 2)
        for week in data["windows"]:
            rows = week["cases"]
            for row in rows:
                self.assertTrue(row["id"].startswith("C-"))
                self.assertFalse(
                    {"provider", "claim", "member", "source", "BENE_ID", "CLM_ID"}
                    & set(row)
                )
                self.assertLessEqual(row["excess"], row["paid"])
            for pos in range(len(METHODS)):
                ranks = sorted(r["ranks"][pos] for r in rows)
                self.assertEqual(ranks[:100], list(range(1, 101)))
        largest = max(
            [r for w in data["windows"] for r in w["cases"]], key=lambda r: r["excess"]
        )
        self.assertEqual(largest["id"], data["largest_case"])

    def test_stress_test_is_separate(self):
        result = load("robustness")
        self.assertEqual(len(result["replicates"]), 5)
        self.assertEqual(result["forward"]["weeks"], 9)
        for v in result["forward"]["methods"].values():
            self.assertEqual(v["reviews"], 9 * result["capacity"])
        self.assertNotIn("estimated_dollars", load("cms")["test"]["methods"])

    def test_public_demo_matches_sources(self):
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertEqual(page, build(FILES))
        self.assertNotIn("Private review", page)
        self.assertIn("Synthetic Medicare claims", page)
        self.assertIn("https://elenamoseyko.github.io/#payment-integrity", page)
        self.assertIn(
            "https://github.com/elenamoseyko/healthcare-payment-integrity", page
        )

    def test_offline_bundle(self):
        html = build(FILES)
        for leftover in [
            "/* APP */",
            "/* STYLE */",
            "<!-- PAYLOAD -->",
            "<script src=",
            "<link rel=",
        ]:
            self.assertNotIn(leftover, html)
        embedded = html.split('id="data">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(embedded)["cms"], load("cms"))


if __name__ == "__main__":
    unittest.main()
