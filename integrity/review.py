"""Build the offline decision review using the standard library only."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(folder):
    source = ROOT / "review"
    bundle = {
        item: json.loads((folder / f"{item}.json").read_text(encoding="utf-8"))
        for item in ("cms", "provider", "examples", "robustness")
    }
    a, b, c, r = (bundle[n] for n in ("cms", "provider", "examples", "robustness"))
    if not (
        a["seed"] == b["seed"] == c["seed"] == r["forward_seed"]
        and a["rate"] == c["rate"] == r["rate"]
    ):
        raise ValueError(
            "Use the matching default run for this review. Keep custom runs in separate folders."
        )
    for method, expected in r["replicates"][str(a["seed"])].items():
        actual = a["test"]["methods"][method]["budgets"][str(r["capacity"])]
        if any(actual[k] != v for k, v in expected.items()):
            raise ValueError("Main and replication runs do not agree")
    payload = json.dumps(bundle, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    html = (source / "template.html").read_text(encoding="utf-8")
    return (
        html.replace("/* STYLE */", (source / "style.css").read_text(encoding="utf-8"))
        .replace("/* APP */", (source / "app.js").read_text(encoding="utf-8"))
        .replace("<!-- PAYLOAD -->", payload)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument(
        "--output", type=Path, default=Path("Payment-Integrity-Review.html")
    )
    options = parser.parse_args()
    options.output.write_text(build(options.reports), encoding="utf-8")
    print(f"Open {options.output} in a browser. No server required.")
