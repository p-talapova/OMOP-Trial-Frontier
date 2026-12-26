# Proposed Survey2Evidence experiment

## Which survey assertions deserve a reusable representation?

The OMOP Trial Frontier demo measures the consequences of mapping coverage. The proposed extension below would optimize the representation of already mapped items. It has not been implemented in this release.

### Decision

Preserve every original item, answer, time, instrument version and provenance. For each clinically reviewed assertion, choose a query-time derivation or a stable reusable representation. Prefer an existing concept when it captures the full meaning. New local concepts can be modeled as a separate experimental option. Do not change an official vocabulary.

### Test fixture

Use two fictional instrument versions and two sites. Generate person-level ground truth before coding questionnaire responses. Keep a held-out instrument version for evaluation. Include people with opposite answers to the CGM and connected-pen questions, repeated forms, conflicting answers, unknowns and skipped items. Add a separate family-history item to detect mistaken attribution to the respondent.

### Policies to compare

1. Item–answer pairs with version-aware derivation at query time.
2. A hybrid with selected stable representations and traceable links to original items.
3. A stable representation for each approved assertion, keeping all original items.

A stored derived assertion and a newly created vocabulary concept are separate decisions. Count them separately. A derived copy never counts as independent clinical confirmation.

### Evaluation

- Maximize the share of predefined phenotype queries that return the correct positive, negative and unresolved sets across sites and versions without query edits.
- Minimize the number of additional local concepts and the number of mapping or derivation rules that have to change after a version update.
- Require source traceability, temporal fidelity and preservation of uncertainty. If meaning changes across versions, flag it for expert review. Do not merge it automatically.
- Evaluate both a pair-aware SQL consumer and a consumer restricted to single concepts. Report these results separately so that an interface limitation is visible.
- Compare strategies with all mappings available first, then introduce a controlled gap at one site. Estimate the downstream effect on the site-selection frontier in OMOP Trial Frontier.

The hybrid approach is a hypothesis. A simpler representation wins if it produces the same correct cohorts with less maintenance.
