# OMOP Trial Frontier · Methods and audit guide

Would a site with zero candidates still look unpromising if you could interpret its questionnaire? OMOP Trial Frontier lets feasibility teams trace a site selection decision back to the source items, cohort rules and local review limits that produced it.

The outcome is **reach**, the maximum number of distinct candidate records the selected sites could review in 90 days. The model makes no prediction about consent, confirmed eligibility, enrollment or retention.

## Hold the study fixed and change the dictionary

The [generator](../synthetic.py) creates one synthetic population in memory. Both runs use the same records, cutoff, clinical criteria, [site costs and capacities](../inputs/sites.csv). Only the enabled [survey mappings](../inputs/survey_rules.csv) change.

| Site group | Item for continuous glucose monitor (CGM) use | Source answers | V1 only | V1 + V2 |
|---|---|---|---|---|
| A, B, C, F, H | `v1.cgm` | Yes, No, Unknown | Mapped | Mapped |
| D, E, G | `v2.sensor` | Y, N, U | Unmapped | Mapped |

The [SQLite schema](../sql/schema.sql) projects selected OMOP CDM v5.4 fields from five tables. Survey records use EHR provenance, `observation_concept_id = 0` and local item and answer codes in `observation_source_value` and `value_source_value`. The study dictionary sits outside the CDM. The query recognizes both CGM items even when the V2 answer mappings are disabled. This distinction makes a mapping gap visible.

### Change the simulation

Edit [sites.csv](../inputs/sites.csv) and run `python trial.py` again. Site IDs must start with a letter or digit and can also contain dots, underscores and hyphens. Each row has one instrument, `v1` or `v2`. The other inputs describe the site before prescreening.

| Column | Meaning |
|---|---|
| `activation_eur` | Fixed cost of opening the site in whole euros, greater than zero |
| `capacity_90d` | Maximum number of charts the site can review over 90 days |
| `people` | Number of synthetic people before applying the cohort criteria |
| `answer_probability` | Probability of a definite CGM answer, either Yes or No |
| `yes_probability` | Probability of Yes given a definite answer |

Both probabilities range from 0 to 1. Of those without a definite answer, the generator assigns an explicit unknown with probability 0.55 and otherwise omits the item. It generates at most one CGM answer per person. Repeated dates and conflicts are exercised in separate test cases.

To isolate a mapping failure, remove one row from [survey_rules.csv](../inputs/survey_rules.csv), keep the seed and site inputs fixed and rebuild. Restore the row before running the reference tests. The validator rejects contradictory item–answer definitions. The V1 + V2 scenario enables all rows still present, so a deliberately omitted rule stays unmapped.

## Reconstruct the cohort

The [prescreening SQL](../sql/prescreen.sql) applies three criteria at **31 December 2025**.

1. Age 18–75 inclusive. Birth year suffices at this year-end cutoff.
2. One observation period covering all 365 days from 1 January through 31 December 2025.
3. Type 1 diabetes concept `201254` on at least two distinct days in that window. Same-day duplicates count once. The query includes no descendants.

For each person in this base cohort, inspect the latest CGM response date in the 90 days from 3 October through 31 December 2025, inclusive. A connected-pen response never qualifies as a CGM response.

| Evidence on the latest applicable date | Assigned state |
|---|---|
| No CGM record anywhere in the window | `missing` |
| Any answer lacks an enabled mapping, even alongside contradictory mapped answers | `unmapped` |
| All answers map but yield more than one distinct value | `conflict` |
| All answers map to the same value, including duplicates | `yes`, `no` or `unknown` |

Only `yes` contributes to reach. An earlier positive answer cannot override a later unresolved response. Each person contributes one state at one site. Check that **base = yes + no + unresolved**, where unresolved includes missing, unmapped, conflicting and explicitly unknown responses.

## Apply each site's capacity before adding sites

For site *i*, let *nᵢ* be the affirmative count, *kᵢ* the 90-day review capacity, *aᵢ* the activation cost and *xᵢ* a binary activation decision. The [optimizer](../trial.py) maximizes reach and minimizes cost.

- **Reach** = Σ xᵢ min(nᵢ, kᵢ)
- **Cost** = Σ xᵢ aᵢ

For example, B, C and H have 323 affirmative responses and 308 review slots. They can review **305 records** because B cannot transfer its three unused slots to C or H.

| Site | Affirmative responses | Review slots | Reviewable records |
|---|---:|---:|---:|
| B | 117 | 120 | 117 |
| C | 94 | 78 | 78 |
| H | 112 | 110 | 110 |

The optimizer enumerates all 255 nonempty combinations of eight sites. A feasible plan stays within both limits and reaches at least one record. If none qualifies, the result is *no feasible plan*. Enumeration grows exponentially and is limited to 16 sites.

A plan dominates another if it costs no more and reaches at least as many records, with a strict improvement in either objective. The Pareto frontier retains every undominated plan, including ties. The default selection favors maximum reach, then minimum cost, then the fewest sites, then the lexicographically earliest sorted list of site IDs.

The **volume-first benchmark** ranks sites by uncapped affirmative count, breaking ties by lower cost and then site ID. It skips sites with zero reach or insufficient remaining budget and stops at the site limit. The same local caps apply when scoring the resulting plan.

## Audit the reference run

Seed 17 produces 2,980 people and a base cohort of 1,812. Enabling V2 resolves 668 previously unmapped answers into 441 yes, 197 no and 30 explicit unknowns. Those 30 remain unresolved for prescreening. The 128 missing responses stay missing.

| Budget | Mappings | Selected sites | Actual cost | Reach | Volume-first reach and cost |
|---|---|---|---:|---:|---:|
| €110,000 | V1 only | B, C, H | €109,000 | 305 | 282 at €103,000 |
| €110,000 | V1 + V2 | D, E, G | €110,000 | 343 | 271 at €94,000 |
| €109,000 | V1 only | B, C, H | €109,000 | 305 | 282 at €103,000 |
| €109,000 | V1 + V2 | C, E, G | €105,000 | 315 | 271 at €94,000 |

With a three-site limit and a €110,000 budget, the two runs yield 55 and 62 feasible plans, respectively. Of these, 17 and 23 lie on their respective frontiers. The second plan reaches **38 more records for €1,000 more**. Tighten the budget by €1,000 and the comparison changes to **10 more records for €4,000 less**. Staff capacity stays fixed throughout.

## Interpretation limits

The example deliberately makes site selection sensitive to mapping coverage. All populations, survey items, costs and capacities are synthetic. The model assigns no cost to harmonization and assumes each site's review slots are available. The results cannot estimate a real network's return on mapping work.

Before using a similar design with real data, validate the phenotype and vocabulary release, check item equivalence across instrument versions, investigate missingness by site and assess overlap between populations. Local person IDs cannot establish identity across institutions. The [tests](../tests/test_trial.py) check the computational rules and compare the frontier with an independent pairwise dominance calculation. Clinical validation remains a separate task.
