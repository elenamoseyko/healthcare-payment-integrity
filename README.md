# Healthcare Fraud & Payment Integrity AI

[**Try the live demo**](https://elenamoseyko.github.io/healthcare-payment-integrity/) · [Study design](docs/methods.md) · [Applied AI Lab](https://elenamoseyko.github.io/#payment-integrity)

**A claims team can review 25 payments a week. Should it prioritize the number of problems found or the dollars at risk?**

I built a retrospective simulation using CMS synthetic Medicare claims to test that decision. Every method works through the same weekly batches with the same staffing limit. The output is a queue for human investigation. All payment issues and excess amounts are simulated.

![Results for 1,300 reviews. XGBoost identified 835 issues, rules identified 526 and Isolation Forest identified 267. Rules and XGBoost captured similar dollar amounts.](reports/comparison.svg)

## What I would do

**Use XGBoost as the challenger to a rules-based queue in a shadow evaluation.** Require a separate review of high-dollar misses before changing the policy. Keep investigators responsible for every disposition.

On 86,820 claims in the 2022 test simulation, 1,823 contained an injected issue. With 1,300 reviews, XGBoost found **309 more issues** than rules. The two methods identified almost the same total excess. One inflated payment carrying $226,121 of simulated excess ranked 19th under rules and 84th under XGBoost. Only the first queue included it at the 25-slot limit.

| Ranking | Issues found | False positives | Precision | Recall | Average precision | Simulated excess identified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| XGBoost | 835 | 465 | 64.2% | 45.8% | 0.535 | $1,475,944 |
| Rules | 526 | 774 | 40.5% | 28.9% | 0.301 | $1,479,473 |
| Isolation Forest | 267 | 1,033 | 20.5% | 14.6% | 0.080 | $1,350,782 |

Across [five simulation seeds](reports/robustness.json), XGBoost found 297–340 more issues than rules and identified more excess dollars in four runs. No actual savings or fraud rate can be inferred.

## Explore the demo

[Open the interactive simulation](https://elenamoseyko.github.io/healthcare-payment-integrity/) or open `docs/index.html` locally. The dashboard runs entirely in your browser. No server, account or API key is needed.

To generate a fresh standalone copy from the committed results, run the following from the repository root with Python 3.12. This step uses only the standard library.

```bash
python -m integrity.review
```

Open **Payment-Integrity-Review.html** in a browser.

1. In **Claims simulation**, change review capacity from 25 to 10 or 50. Switch the chart from issues found to excess identified. Select a method in the comparison table. Adjust recovery and cost assumptions or export the comparison as CSV.
2. In **Claim review**, inspect the claim evidence, rank under each method and largest positive XGBoost feature contributions. Decide whether to investigate, then reveal the simulated outcome.
3. In **Validation**, use **Inspect this case** to open the high-dollar example above. The review includes two inspection weeks. Annual metrics cover all 52 weeks.
4. In **Provider benchmark**, see how the target and unit of analysis change on a second dataset.

## What happens when the objective changes?

After reviewing 2022, I tested an additional ranking on the next **nine processing weeks**, January 6 through March 3, 2023. A separate XGBoost regression estimates the overpaid fraction of each payment. Multiplying that estimate by the paid amount prioritizes expected excess.

| Method at 25 weekly reviews | Issues found in 225 reviews | Excess identified | Share of simulated excess |
| --- | ---: | ---: | ---: |
| Rank by XGBoost issue score | 149 | $249,524 | 43.1% |
| Rank by expected excess | 100 | $366,566 | 63.3% |

The second queue found **49 fewer issues** and identified **$117,043 more simulated excess** using unrounded amounts. This short exploratory window motivates further testing. A payer would need adjudicated outcomes, actual recoveries and review costs to choose a policy.

## Separate provider benchmark

The [Kaggle study](reports/provider.json) uses 558,211 training claims from 5,410 providers. Of 1,082 held-out providers, 101 carry the supplied potential fraud flag. Among the first 100 reviewed, XGBoost selected **65** flagged providers, Isolation Forest and claim volume each selected **46**, and the provider rules selected **32**. The label applies to a provider. It cannot establish fraud on a claim or by any individual. These records never enter the CMS pipeline.

## Reproduce the results

Create a clean Python 3.12 virtual environment and activate it. The first run retrieves about 141 MiB of public files, verifies their exact sizes and SHA-256 digests, and keeps the inputs in the ignored `.cache/raw` directory. The replication run fits the models again for each seed.

```bash
python -m pip install -r requirements.txt
python -m integrity --download --details
python -m integrity.robustness
python -m integrity.figure
python -m integrity.review
python -m unittest discover -s tests -v
```

Use `python -m integrity --track cms --download` or `python -m integrity --track provider --download` to run a single dataset. The optional `--details` flag creates a local, compressed CSV of the 2022 outcomes and weekly ranks. For sensitivity experiments, use a different output folder to preserve the default review.

```bash
python -m integrity --track cms --seed 91 --rate 0.01 --out .cache/alternative
```

See [study design, sources and limitations](docs/methods.md), [weekly capacity results](reports/cms.json), [provider results](reports/provider.json), and [forward evaluation and replication](reports/robustness.json). The review never sends claims or decisions to an external service.


## Update the published demo

GitHub Pages serves `docs/` from the main branch. After changing the review template, styling, scripts or benchmark outputs, rebuild the page with `python -m integrity.review --output docs/index.html`. Run the tests before committing it. The [portfolio preview](https://elenamoseyko.github.io/#payment-integrity) passes weekly capacity and chart measure into the demo, for example [50 reviews per week by excess identified](https://elenamoseyko.github.io/healthcare-payment-integrity/?reviews=50&measure=captured_cents).
