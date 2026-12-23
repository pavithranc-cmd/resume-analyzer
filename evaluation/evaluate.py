"""Score the saved model answers against the golden set (no model, 1 second).

    python evaluation/evaluate.py            table for extract_v3 and extract_v4
    python evaluation/evaluate.py -v         also lists every missed / wrong skill

Precision = correct skills / skills the pipeline returned.
Recall    = correct skills / skills expected. Both are summed over all resumes.
A resume whose extraction failed returns nothing, so all its skills count as
missed: that is what a user of the API would get.
Name and years = share of resumes where that fact is right."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
RESULTS = HERE / "results"
GOLD = json.loads((HERE / "golden_skills.json").read_text(encoding="utf-8"))
FACTS = json.loads((HERE / "golden_facts.json").read_text(encoding="utf-8"))


def norm(s):
    """'Python (scripting)' -> 'python', 'AWS-Glue' -> 'awsglue'"""
    return re.sub(r"[^a-z0-9+#]", "", re.sub(r"\(.*?\)", "", s.lower()))


def compare_skills(got, gold):
    """-> (correct, wrong, missed) as lists. Two spellings of one skill count once."""
    optional = {norm(o) for o in gold["optional"]}
    lookup = {norm(alias): i for i, aliases in enumerate(gold["expected"]) for alias in aliases}
    found, wrong = set(), []
    for skill in got:
        key = norm(skill)
        if key in lookup:
            found.add(lookup[key])
        elif key not in optional:
            wrong.append(skill)
    correct = [gold["expected"][i][0] for i in sorted(found)]
    missed = [a[0] for i, a in enumerate(gold["expected"]) if i not in found]
    return correct, wrong, missed


def fact_checks(data, facts):
    """Name and years, right or wrong. No data = wrong."""
    data = data or {}
    name, years = data.get("candidate_name"), data.get("years_of_experience")
    want = facts["name"]
    lo, hi = facts["years"]
    return {"name": (name is None and bool(data)) if want is None else norm(name or "") == norm(want),
            "years": years is not None and lo <= years <= hi}


def ratio(a, b):
    return a / b if b else 0.0


def evaluate(which, prompt, file=None):
    results = json.loads((RESULTS / f"{file or which}_{prompt}.json").read_text(encoding="utf-8"))
    tp = fp = fn = valid = 0
    facts = {"name": 0, "years": 0}
    rows = {}
    for name, gold in GOLD[which].items():
        r = results[name]
        valid += r["ok"]
        data = r["data"] if r["ok"] else None
        correct, wrong, missed = compare_skills(data["skills"] if data else [], gold)
        tp, fp, fn = tp + len(correct), fp + len(wrong), fn + len(missed)
        checks = fact_checks(data, FACTS[name])
        for k, ok in checks.items():
            facts[k] += ok
        rows[name] = {"ok": r["ok"], "correct": correct, "wrong": wrong, "missed": missed, **checks}
    n = len(rows)
    return {"n": n, "valid": valid, "tp": tp, "fp": fp, "fn": fn,
            "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn),
            "name_acc": ratio(facts["name"], n), "years_acc": ratio(facts["years"], n), "rows": rows}


def score_difference(pairs):
    """Mean absolute difference over (score, score) pairs."""
    return sum(abs(a - b) for a, b in pairs) / len(pairs) if pairs else None


def report_scores():
    order = json.loads((HERE.parent / "secondhalf/results/order_check.json").read_text(encoding="utf-8"))
    changes = [abs(r["change"]) for r in order if r.get("change") is not None]
    print("\nScore difference between 2 runs (0-100 scale)")
    for f in sorted(RESULTS.glob("scores_*.json")):
        runs = json.loads(f.read_text(encoding="utf-8")).values()
        ok = [(a["data"]["score"], b["data"]["score"]) for a, b in runs if a["ok"] and b["ok"]]
        print(f"  {f.stem[7:]}, same input twice: average {score_difference(ok):.1f} points "
              f"({len(ok)} of {len(runs)} resumes scored in both runs)")
    print(f"  Part 2 check (extract_v3), skills list reversed: average {sum(changes) / len(changes):.1f} points, "
          f"largest {max(changes)} ({len(changes)} pairs)")


def main():
    verbose = "-v" in sys.argv
    print(f"{'set':8} {'prompt':11} {'valid':>6} {'precision':>10} {'recall':>7} {'name':>6} {'years':>6}")
    # "day4" = the answers saved in Part 2, on the golden resumes
    for which, file in (("golden", "day4"), ("golden", "golden"), ("holdout", "holdout")):
        for prompt in ("extract_v3", "extract_v4"):
            if not (RESULTS / f"{file}_{prompt}.json").exists():
                continue
            e = evaluate(which, prompt, file)
            print(f"{file:8} {prompt:11} {e['valid']:>4}/{e['n']} {e['precision']:>10.2f} "
                  f"{e['recall']:>7.2f} {e['name_acc']:>6.0%} {e['years_acc']:>6.0%}")
            if verbose:
                for name, r in e["rows"].items():
                    print(f"    {name}: {'' if r['ok'] else 'FAILED, '}wrong {r['wrong']}, missed {r['missed']}"
                          f"{'' if r['name'] else ', NAME wrong'}{'' if r['years'] else ', YEARS wrong'}")
    report_scores()


if __name__ == "__main__":
    main()
