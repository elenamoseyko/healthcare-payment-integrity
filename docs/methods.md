# Methods and evidence

## What is being evaluated?

A retrospective payment integrity team ranks already paid claims each processing week. In the primary experiment, the target is a known intervention in a simulation. A flagged claim is a candidate for human review. It carries no finding about clinical appropriateness, billing intent or misconduct. No data in this project can justify a denial, referral or recoupment.

## Sources and reconciliation

The [CMS synthetic enrollment and fee-for-service collection](https://data.cms.gov/collection/synthetic-medicare-enrollment-fee-for-service-claims-and-prescription-drug-event) provides the structure and baseline payments. Read the [CMS synthetic RIF guide](https://data.cms.gov/sites/default/files/2023-05/d51e1218-68c3-4c7c-9598-0b81f22fe903/User%20Guide%20-%20CMS%20Synthetic%20RIF%20Files%20May%202023_AM508_v2.pdf) before adapting these files. The public claims do not contain verified fraud outcomes. [The input manifest](../integrity/sources.json) pins the exact five CMS downloads and one Kaggle archive. The loader fails if a source changes. Recheck the source and schema before regenerating any manifest entries.

| CMS claim file | Service lines | Distinct claims | Positive payments |
| --- | ---: | ---: | ---: |
| Carrier | 1,121,004 | 90,705 | 86,955 |
| Inpatient | 58,066 | 20,867 | 20,867 |
| Outpatient | 575,092 | 402,653 | 402,653 |
| Durable medical equipment | 103,828 | 37,782 | 18,977 |
| Total | 1,857,990 | 552,007 | 529,452 |

- Each input is pipe-delimited. Within each file, group by `CLM_ID`. Validate beneficiary, organization, weekly processing date and payment consistency. Use one `CLM_PMT_AMT` value in integer cents per claim. Exclude 22,555 zero-payment claims.
- Take the earliest start and latest end. There are 24 DME claims with more than one start date. Use line count and the first populated HCPCS code as a coarse service descriptor. Assign unknown when blank.
- The annual beneficiary archive spans 2015–25. It contains 10,000 distinct synthetic IDs across years, including 8,671 in 2022. Of the full archive, 8,708 people appear on positive claims in the four files. Each paid claim matches one beneficiary and service-start year. This checks linkage only.
- Use billing NPI on carrier files, provider NPI on DME and organization NPI for the two institutional files to construct histories. Demographics, source identifiers and provider codes never enter either model directly. Downloaded rows stay local. Review examples contain generated case IDs and derived evidence.

## Evaluation clock

Partition by `NCH_WKLY_PROC_DT` before simulating an issue. Keep a source claim and its copies in the same partition. Processing history carries forward without using adjudication outcomes. Providers and beneficiaries may recur.

| Period | Purpose | Source payments | Rows after injection | Injected issues |
| --- | --- | ---: | ---: | ---: |
| 2015–16 | Fixed price reference and initial histories | 89,549 | 89,549 | 0 |
| 2017–20 | Fit both learned methods | 247,239 | 249,863 | 5,247 |
| 2021 | Validation report | 91,105 | 92,072 | 1,934 |
| 2022 | Full-year comparison | 85,908 | 86,820 | 1,823 |
| 2023 through March 3 | Exploratory follow-up | 15,651 | 15,817 | 332 |

The parameters and 25-review policy are fixed for the main experiment. The validation scores are reported separately. The follow-up policy was specified after examining the 2022 comparison. No model fits on 2021–23 records.

## Simulation contract

[The generator](../integrity/simulation.py) targets a 2.1% injected issue rate by default. This is a scenario choice. The unmodified baseline has no injected issue by construction. A target of roughly half added copies and half edits sets the number of issues to the rounded value of `N × rate / (1 − rate / 2)`. Sampling is without replacement within a partition. The answer key remains separate from observations.

| Scenario | Intervention | Simulated excess | Found by XGBoost at 25/week in 2022 |
| --- | --- | --- | ---: |
| Duplicate | Add a second payment 1–4 processing weeks later, retaining the service dates | Full additional payment | 456 / 456 |
| Repeat | Add a payment and shift its service dates forward by the same 1–4 weeks | Full additional payment | 19 / 456 |
| Inflated | Raise one payment by a factor drawn uniformly from 1.2 to 3.5 and round up to cents | Increment only | 358 / 638 |
| Unobservable | Assume a service never occurred and leave all observed values intact | Full payment | 2 / 273 |

The copy delay is shortened near a partition boundary. The intentionally detectable duplicates make these scores easier to achieve. Most simulated repeat services blend into ordinary utilization. The unobservable group tests the limit of billing evidence. Chance selection of two such cases is no evidence that the model can verify service delivery.

## Ranking and financial assumptions

[Features](../integrity/features.py) use payment, line count, service duration, processing lag, claim type, prior provider volume, prior similar-claim count, recency and an exact-match flag. A similar claim shares the member, organization, file type and first service code. An exact match also shares service dates, line count and paid amount. Each history excludes the entire scoring week. The price multiple divides paid amount by a fixed 2015–16 median for file type, anchor code and line-count bucket (1, 2–3, 4–8, 9–20 or 21+). Cells with fewer than 20 records use the file-type median.

| Ranker | Definition |
| --- | --- |
| Point rules | 6 points for an earlier exact match, 2 for a similar payment within 14 days, 2 each at 2× and 4× the median, 1 for processing lag over 14 days |
| XGBoost | 130 trees, depth 4, learning rate 0.08, positive class weight equal to the square root of negative-to-positive odds. Scores define ordering and are uncalibrated. |
| Isolation Forest | 120 trees on unlabeled training rows, sampling up to 512 records per tree. Reverse the sample score so anomalies come first. |
| Expected excess, later window only | Fit squared-error XGBoost regression to injected excess divided by payment. Clip predictions to 0–1 and multiply by paid dollars. |

All queues break ties using the same seeded random case order. The top *k* rows from each week enter that queue. Precision measures the share of reviewed rows with issues. Recall measures the share of all injected issues found. Average precision uses the full period's scores before any capacity limit. The 2022 paired bootstrap resamples 52 matched weekly differences 3,000 times. The mean difference of 5.94 extra XGBoost hits per week has an empirical 95% range of 5.35–6.54. This assumes independent weeks and conditions on a single simulation. The five-seed check also changes model randomness and tie order.

The dashboard starts at 25 weekly reviews, $85 per review and 35% hypothetical recovery. Net value equals identified excess times assumed recovery less the cost of all reviews. This assumes reviewers correctly verify the simulated excess. It excludes fixed system costs, delays, disputes, case bundling and verification errors. **Identified dollars are neither collections nor realized savings.**

The example queue offers the last test week and the week containing the largest simulated excess. The latter was chosen to explain the ranking tradeoff. It is deliberately illustrative. XGBoost explanations show up to two positive TreeSHAP contributions on the raw margin, even when browsing another queue. These are partial model explanations. The simulation key is embedded in the offline review so it can be revealed locally. Reviewer choices have no external effect.

## Independent Kaggle benchmark

[Rohit Anand Gupta's Healthcare Provider Fraud Detection Analysis](https://www.kaggle.com/datasets/rohitrox/healthcare-provider-fraud-detection-analysis) supplies beneficiary, inpatient, outpatient and provider tables. Use only the four labeled training-side files. Validate claim uniqueness and beneficiary linkage, then aggregate 40,474 inpatient and 517,737 outpatient claims to one row per provider. Join `PotentialFraud` only at provider level. Neither provider nor patient IDs are model inputs. The unlabeled competition test files are unused.

The stratified provider split is 3,246 / 1,082 / 1,082 for training, validation and testing. Features summarize reimbursement, patient and clinician counts, utilization, missingness and inpatient mix. The provider rules award one point apiece at training-set 90th percentiles for volume, mean payment, claims per patient and claims per clinician. A volume-only ranking helps detect dependence on practice size. The learned models use the same configurations as the CMS study and fit independently.

This is a cross-sectional benchmark with possible overlap of patients and clinicians across providers. The source does not establish the provenance of every positive flag. The study measures reproduction of potential flags. It cannot confirm misconduct, value recovered, temporal generalization or real-world performance.

## Reproducibility and deployment boundary

Python 3.12 on Linux x86-64 was used for the recorded results. Seed 842 controls the main experiment. Other platforms may differ slightly in floating-point calculations. Repeated local runs gave identical JSON metric files and test rankings. No raw datasets, credentials or trained model files are needed for the offline review.

Before a real pilot, validate on later adjudicated cases with known review outcomes and actual collections. Include a random audit sample to measure missed issues, check for differences across specialties and provider sizes, and monitor reversals and reviewer time. Keep payment action outside this prototype.
