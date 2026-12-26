"""OMOP Trial Frontier | Compare site activation cost and 90-day review capacity."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from synthetic import (CUTOFF, ROOT, generate, prescreen, read_csv,
                       validate_site_ids, whole_number)

DEFAULT = (110000, 3)
STATES = {"yes", "no", "unmapped", "missing", "unknown", "conflict"}
MAX_SAFE_INTEGER = 2**53 - 1  # Largest integer the browser can handle exactly.


def validate_limits(budget, limit):
    if type(budget) is not int or not 0 <= budget <= MAX_SAFE_INTEGER:
        raise ValueError(f"Budget must be an integer between 0 and {MAX_SAFE_INTEGER}")
    if type(limit) is not int or not 1 <= limit <= MAX_SAFE_INTEGER:
        raise ValueError("Site limit must be a positive, browser-safe integer")


def summarize(sites, records):
    valid_ids = validate_site_ids(sites)
    by_site = defaultdict(Counter)
    seen = set()
    for site, pid, state in records:
        if site not in valid_ids:
            raise ValueError(f"Unknown site ID {site!r}")
        if state not in STATES:
            raise ValueError(f"Unrecognized prescreening state {state!r}")
        if pid is None:
            raise ValueError("Missing person ID")
        if pid in seen:
            raise ValueError("A candidate must have a single site and one status")
        seen.add(pid)
        by_site[site][state] += 1
    result = []
    for spec in sorted(sites, key=lambda s: s["site"]):
        name = spec["site"]
        c = by_site[name]
        cap = whole_number(spec["capacity_90d"], "capacity_90d")
        cost = whole_number(spec["activation_eur"], "activation_eur", 1)
        if cap > MAX_SAFE_INTEGER:
            raise ValueError(f"Site {name}: capacity exceeds browser precision")
        result.append(dict(site=name, form=spec["form"], cost=cost, cap=cap,
                           base=c.total(), yes=c["yes"], no=c["no"],
                           unresolved=c.total() - c["yes"] - c["no"],
                           unmapped=c["unmapped"], missing=c["missing"],
                           unknown=c["unknown"], conflict=c["conflict"],
                           reach=min(c["yes"], cap)))
    return result


def plan_order(plan):
    return plan["cost"], -plan["reach"], len(plan["sites"]), plan["sites"]


def enumerate_plans(sites):
    """Exact subset enumeration for this small, disjoint synthetic network."""
    validate_site_ids(sites)
    sites = sorted(sites, key=lambda s: s["site"])
    for field, minimum in [("cost", 1), ("reach", 0)]:
        if any(type(s.get(field)) is not int or s[field] < minimum for s in sites):
            raise ValueError(f"Site {field} must be an integer of at least {minimum}")
        if sum(s[field] for s in sites) > MAX_SAFE_INTEGER:
            raise ValueError(f"Total {field} exceeds browser precision")
    plans = []
    for n in range(1, len(sites) + 1):
        for group in combinations(sites, n):
            plans.append(dict(sites=[s["site"] for s in group],
                              cost=sum(s["cost"] for s in group),
                              reach=sum(s["reach"] for s in group)))
    plans.sort(key=plan_order)
    return plans


def frontier(plans, budget, limit):
    """Retain all tied, non-dominated plans with at least one candidate."""
    validate_limits(budget, limit)
    result = []
    best = 0
    for plan in sorted(plans, key=plan_order):
        if plan["cost"] > budget:
            break
        if len(plan["sites"]) > limit or plan["reach"] <= 0:
            continue
        tied = result and plan["cost"] == result[-1]["cost"] and plan["reach"] == best
        if plan["reach"] > best or tied:
            result.append(plan)
            best = plan["reach"]
    return result


def recommend(plans):
    """Break exact ties by fewer sites, then ASCII site order, for display only."""
    return min(plans, key=lambda p: (-p["reach"], p["cost"], len(p["sites"]), p["sites"]),
               default=None)


def greedy(sites, budget, limit):
    """Baseline: visit sites by descending observed yes counts, skip if too costly."""
    validate_limits(budget, limit)
    chosen = []
    for s in sorted(sites, key=lambda x: (-x["yes"], x["cost"], x["site"])):
        if s["reach"] and s["cost"] <= budget and len(chosen) < limit:
            chosen.append(s)
            budget -= s["cost"]
    return dict(sites=[s["site"] for s in chosen],
                cost=sum(s["cost"] for s in chosen), reach=sum(s["reach"] for s in chosen))


def build(seed=17):
    if type(seed) is not int or abs(seed) > MAX_SAFE_INTEGER:
        raise ValueError("Seed must be an integer the browser can represent exactly")
    sites = read_csv("sites.csv")
    db = generate(sites, seed)
    try:
        data = {"cutoff": CUTOFF.isoformat(), "seed": seed,
                "people": db.execute("SELECT COUNT(*) FROM person").fetchone()[0]}
        for key, both in [("partial", False), ("harmonized", True)]:
            summaries = summarize(sites, prescreen(db, both))
            plans = enumerate_plans(summaries)
            data[key] = {"sites": summaries, "plans": plans}
    finally:
        db.close()
    return data


def save(data, out, budget, limit):
    validate_limits(budget, limit)
    page = (ROOT / "report.html").read_text(encoding="utf-8")
    for marker in ("__TRIAL_CSS__", "__TRIAL_JS__", "__TRIAL_DATA__"):
        if page.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker} placeholder in report.html")
    page = page.replace("__TRIAL_CSS__", (ROOT / "report.css").read_text(encoding="utf-8"))
    page = page.replace("__TRIAL_JS__", (ROOT / "report.js").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    data["budget"] = budget
    data["limit"] = limit
    for key in ("partial", "harmonized"):
        s = data[key]
        optimal = frontier(s["plans"], budget, limit)
        print(key, "max reach:", recommend(optimal) or "infeasible",
              "greedy:", greedy(s["sites"], budget, limit))
        for label, rows, fields in [
            ("sites", s["sites"], list(s["sites"][0])),
            ("frontier", optimal, ["sites", "cost", "reach"]),
        ]:
            with (out / f"{key}_{label}.csv").open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
                writer.writeheader()
                for row in rows:
                    writer.writerow({k: "+".join(v) if isinstance(v, list) else v
                                     for k, v in row.items()})
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    (out / "TrialFrontier.html").write_text(page.replace("__TRIAL_DATA__", payload),
                                             encoding="utf-8", newline="\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--budget", type=int, default=DEFAULT[0],
                   help="Activation budget in whole euros (default: %(default)s)")
    p.add_argument("--max-sites", type=int, default=DEFAULT[1],
                   help="Maximum number of sites to activate (default: %(default)s)")
    p.add_argument("--seed", type=int, default=17,
                   help="Seed for generating synthetic records (default: %(default)s)")
    p.add_argument("--out", type=Path, default=ROOT / "build",
                   help="Directory for the offline report and CSV files (default: build)")
    args = p.parse_args()
    try:
        validate_limits(args.budget, args.max_sites)
        save(build(args.seed), args.out, args.budget, args.max_sites)
    except (ValueError, OSError, csv.Error) as exc:
        p.error(str(exc))
    print(args.out / "TrialFrontier.html")


if __name__ == "__main__":
    main()
