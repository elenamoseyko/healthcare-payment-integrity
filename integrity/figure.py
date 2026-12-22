"""Rebuild the repository's inline comparison from the default CMS report."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def figure(section, k=25):
    queue = {m: d["budgets"][str(k)] for m, d in section["methods"].items()}
    slots = k * section["weeks"]
    total = section["excess_cents"]
    svg = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 364" role="img" aria-labelledby="t desc">
<title id="t">Simulated issues found and excess payment identified</title>
<desc id="desc">Each method selects {k} claims in each of {section["weeks"]} processing weeks. Bars represent the shares of all injected issues and all simulated excess identified. Values are in the accompanying table.</desc>
<rect width="1080" height="364" fill="#f8f4f0" rx="17"/>
<g font-family="Arial, Helvetica, sans-serif" fill="#493449">
<text x="40" y="42" font-size="14" font-weight="bold" letter-spacing="2">CMS SIMULATION   /   2022 TEST YEAR</text>
<text x="40" y="86" font-size="34" font-family="Georgia, serif">{slots:,} reviews per method</text>
<text x="1040" y="82" text-anchor="end" font-size="17">{section["claims"]:,} claims  &#183;  {section["positives"]:,} injected issues</text>
<path d="M40 110H1040" stroke="#d8cbcc"/>
<g font-size="16" font-weight="bold"><text x="40" y="143">Ranking method</text><text x="244" y="143">Share of issues found</text><text x="666" y="143">Share of excess identified</text></g>"""
    ]
    for i, (m, label, color) in enumerate(
        [
            ("xgboost", "XGBoost", "#543757"),
            ("rules", "Rules", "#a2631b"),
            ("isolation", "Isolation Forest", "#16786e"),
        ]
    ):
        y = 183 + 48 * i
        s = queue[m]
        svg.append(f'<text x="40" y="{y + 5}" font-size="18">{label}</text>')
        for x, v, summary in [
            (244, s["hits"] / section["positives"], str(s["hits"])),
            (666, s["captured_cents"] / total, f"${s['captured_cents'] / 100:,.0f}"),
        ]:
            svg.append(
                f'<rect x="{x}" y="{y - 9}" width="213" height="18" rx="4" fill="#e7dfdf"/>'
            )
            svg.append(
                f'<rect x="{x}" y="{y - 9}" width="{213 * v:.2f}" height="18" rx="4" fill="{color}"/>'
            )
            svg.append(
                f'<text x="{x + 230}" y="{y + 5}" font-size="16">{v:.1%} &#183; {summary}</text>'
            )
    svg.append(
        '<text x="40" y="335" font-size="15" fill="#635762">Each bar runs from 0 to 100%. Excess is the simulated amount above the baseline payment. No dollars were recovered.</text></g></svg>'
    )
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    folder = ROOT / "reports"
    data = json.loads((folder / "cms.json").read_text(encoding="utf-8"))
    (folder / "comparison.svg").write_text(figure(data["test"]), encoding="utf-8")
