# OMOP Trial Frontier

**For trial feasibility teams and OMOP analysts deciding which research sites to open.** Compare activation costs with the number of candidate records site teams could review in 90 days. Then test whether a missing survey mapping would change your shortlist.

[**Open the interactive demo**](https://omop-trial-frontier.timelyplatypus17.chatgpt.site) · [Download offline ZIP](https://github.com/p-talapova/OMOP-Trial-Frontier/raw/refs/heads/main/downloads/TrialFrontier.zip) · [Read the methods](docs/methods.md) · [Inspect the results](demo/) · [Run the code](#run-it-locally)

The demo runs in your browser with synthetic data. No account or installation is required. To use it offline, extract the ZIP and open `TrialFrontier.html` in your browser.

## Three sites show zero candidates. Would you rule them out?

In this simulated type 1 diabetes trial, candidates must report using a continuous glucose monitor. Five sites record an affirmative answer as `Yes`. The other three use a newer questionnaire with a different item code and the answer `Y`.

Map only the first version and the last three sites have **zero computable candidates**. Map both versions and those same three sites become the best combination for chart review.

| Survey mappings | Sites selected | Activation cost | Records reviewable in 90 days |
|---|---|---:|---:|
| V1 only | B, C, H | €109,000 | 305 |
| V1 + V2 | D, E, G | €110,000 | 343 |

The same 2,980 synthetic people, clinical criteria, staff capacity, €110,000 budget and three-site limit produce two entirely different shortlists. The second plan covers **38 more records for €1,000 more**. Only the survey dictionary changed.

[![The interactive report shows sites D, E and G at €110,000, a 343-record review ceiling and 23 efficient plans including the selected one.](docs/preview.png)](https://omop-trial-frontier.timelyplatypus17.chatgpt.site)

## Try three decisions

1. **Can you trust a zero?** Switch to **V1 only** and open **Site audit**. At site E, 268 responses lack a mapping and 11 are missing. Switch back to **V1 + V2**. Now 181 people have a recorded Yes, and staff have 152 review slots.
2. **What would you give up to spend less?** Select **See the next cheaper plan**. Sites C, E and G save €5,000 at the cost of 28 fewer records. Explore any other green point or choose from the menu.
3. **Would a tighter budget change the decision?** Reset, then reduce the budget by €1,000. With both versions mapped, the best plan now covers 315 records for €105,000. Compared with V1 alone at this budget, that is **10 more records for €4,000 less**.

**Export plans** saves the current efficient choices and marks both the selected plan and the maximum-reach plan. **Export sites** saves the site audit, including unmapped, missing, unknown and conflicting answers. The comparison panel always shows the best plan in each scenario.

## How it works

- **Cohort.** [Python](synthetic.py) creates records in memory using selected fields from five OMOP CDM v5.4 tables. [SQL](sql/prescreen.sql) identifies 1,812 people in the base cohort and evaluates each person’s latest CGM response. A positive response to a different device question cannot satisfy the criterion.
- **Capacity.** Each site contributes the smaller of its affirmative count and its 90-day review slots. A spare slot at one site cannot absorb another site's workload.
- **Optimization.** The [solver](trial.py) evaluates all 255 nonempty combinations of eight sites. It minimizes activation cost and maximizes reviewable records under the budget and site limit. The Pareto frontier keeps every plan for which improving either objective requires sacrificing the other. Ties stay visible.
- **Benchmark.** A volume-first strategy picks sites in descending order of affirmative counts while respecting both limits. With both versions mapped it picks A and D, reaching 271 records for €94,000. At that same spend, the frontier offers 280 records at B, C and G.

The [methods and audit guide](docs/methods.md) documents the time windows, exact concept, mapping precedence, optimization equations and tie rules. A [separate research proposal](docs/survey.md) asks how survey representations affect reusable phenotypes.

## Run it locally

Use Python 3.10 or later with SQLite 3.25 or later. The analysis has no third-party Python dependencies.

```sh
git clone https://github.com/p-talapova/OMOP-Trial-Frontier.git
cd OMOP-Trial-Frontier
python trial.py
```

Open `build/TrialFrontier.html`. The same directory contains the site counts and efficient plans for each mapping scenario. The four CSV files reflect the initial settings. Browser downloads reflect the settings you choose.

```sh
python trial.py --budget 109000 --max-sites 3 --seed 17 --out alternative
```

To change the experiment, edit the [site assumptions](inputs/sites.csv) or remove a row from the [survey dictionary](inputs/survey_rules.csv) to simulate a mapping gap, then rebuild. The generator supports 1–16 sites. See the [input definitions](docs/methods.md#change-the-simulation) before editing. Keep inputs synthetic.

### Verify the results

```sh
python -m unittest discover -s tests -v
python trial.py
node tests/report.cjs
```

Use the original inputs for these regression checks. The optional report test uses Node.js 18+ and no npm packages. Python checks the SQL boundaries, response states, input validation, site caps, ties and reproducibility. The JavaScript test compares 144 combinations of mapping coverage, budget and site limit against an independent dominance calculation.

The [prebuilt demo](demo/) uses seed 17. Regenerate it with `python trial.py --out demo`. Update the offline download with `python -m zipfile -c downloads/TrialFrontier.zip demo/TrialFrontier.html` after rebuilding the demo. The HTML builder embeds the [layout](report.html), [styles](report.css), [interaction logic](report.js) and aggregate data in one file.

## Scope and evidence

This is a synthetic research demonstration. It estimates a **chart-review ceiling**. Clinical eligibility, patient contact, consent, enrollment and retention are outside the model. The example assumes disjoint populations, fixed staffing and no cost for harmonization. It deliberately makes site selection sensitive to mapping coverage. The difference between scenarios is specific to this example.

The [schema](sql/schema.sql) is a small projection of the CDM. No real patient records, licensed vocabulary files or external data services are required. The phenotype has no clinical validation.

### Further reading

- OHDSI. [OMOP Common Data Model v5.4](https://ohdsi.github.io/CommonDataModel/cdm54.html).
- Hulstaert L, Twick I, Sarsour K, Verstraete H. [Enhancing site selection strategies in clinical trial recruitment using real-world data modeling](https://doi.org/10.1371/journal.pone.0300109). PLOS ONE. 2024.
- Ninh A, Vu L, Butler D. [Beyond prediction: an evidenced-based framework for assessing site selection decisions](https://doi.org/10.1007/s43441-026-01043-6). 2026.

These sources provide background. The synthetic assumptions, dictionary and decision model belong to this independent project. No endorsement is implied.

[Apache License 2.0](LICENSE)
