"""Independently check the key claims of the paper against the archived evidence.

Read-only: nothing under results/, data/ or docs/ is written. The school pilot
metrics are recomputed from the two grid CSVs with the functions of the archived
review-kit validator (results/school_pilot_2026-09-28/verify_metrics.py); its
main() is deliberately not called because it rewrites the stored outputs.
Exit status 0 means every claim matched; 1 lists each mismatch.

Usage: python scripts/verify_research_claims.py [--json]
"""
from collections import Counter
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
PILOT = ROOT / "results/school_pilot_2026-09-28"

# Claims as stated in the paper (RKNP_11B_QR). Rounded values are compared after
# rounding the exact recomputation, never the other way round.
PAPER = {
    "lessons": 197, "fixed": 63, "changed": 98, "W": 1674, "J": 180,
    "class_lessons": {"10а": 34, "10б": 32, "10в": 33, "11а": 34, "11б": 31, "11в": 33},
    "F": ("0.252984", "0.205616"), "D_K": ("142.8", "116.8"), "B": (1538, 1532), "Z": (47, 23),
    "F_improvement": "18.72", "F_improvement_6": "18.723496", "Z_share": "93.2",
    "status": "OPTIMAL", "objective": 166937860, "scale": 811890000, "time_limit": 45, "workers": 8,
    "best_class": "11б", "best_lessons": 31, "best_changed": 16, "best_F": ("0.261525", "0.184700"),
    "best_improvement": "29.38", "best_D_K": ("26.48", "13.44"), "best_B": (214, 228), "best_Z": (10, 3),
    "best_Z_drop": "70",
    "survey_responses": 225, "survey_items": 6, "alpha": "0.917687",
    "weights": {"wD": Fraction(819, 2425), "wB": Fraction(803, 2425), "wZ": Fraction(803, 2425)},
    "runs": 36, "valid": 22, "cp_sat": (17, 18), "scip": (5, 18), "pairs": 10, "instances": 8,
    "median": "30.41", "mean": "29.19", "minimum_F": "0.192574", "minimum_run": "S6_202_CP-SAT_optimization",
    "scip_gaps": {"S6_101": "0.729", "S6_202": "0.886"},
}
# Text the PDF must contain on the page of an anchor, or within a section
# (from its first page to the first page of the next section).
PAPER_TEXT = (
    ("annotation", "18,72%"), ("annotation", "47-ден 23-ке"), ("survey", "0,917687"),
    ("table-2", "819/2425"), ("table-3", "166 937 860"), ("2.2", "93,2%"),
    ("2.3", "29,38%"), ("2.3", "16 орын"), ("2.4", "36 есептеудің 22-сі"),
    ("2.4", "0,192574"), ("2.4", "0,729%"), ("conclusion", "30,41%"),
)


def rounded(value: Fraction, digits: int) -> str:
    scaled = abs(value) * 10 ** digits
    whole = int(scaled) + (scaled - int(scaled) >= Fraction(1, 2))
    text = f"{whole:0{digits + 1}d}"
    return ("-" if value < 0 else "") + (f"{text[:-digits]}.{text[-digits:]}" if digits else text)


class Checks:
    def __init__(self):
        self.rows = []

    def equal(self, claim, actual, expected):
        self.rows.append({"claim": claim, "ok": actual == expected, "actual": str(actual), "expected": str(expected)})

    def true(self, claim, condition, detail=""):
        self.rows.append({"claim": claim, "ok": bool(condition), "actual": detail or str(bool(condition)), "expected": "True"})

    @property
    def failures(self):
        return [row for row in self.rows if not row["ok"]]


def load_validator():
    # Importing must not leave a bytecode cache inside the archived evidence.
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("pilot_verify_metrics", PILOT / "verify_metrics.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_integrity(checks):
    for line in (PILOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        actual = hashlib.sha256((PILOT / name).read_bytes()).hexdigest()
        checks.equal(f"SHA-256 {name}", actual, digest)


def check_pilot(checks):
    validator = load_validator()
    instance = validator.read_json("instance.json")
    result = validator.read_json("result.json")
    grids = {stage: validator.read_display_grid(name, instance)
             for stage, name in (("before", "original_grid.csv"), ("after", "optimized_grid.csv"))}
    metrics = {stage: validator.metrics_for_grid(instance, grid) for stage, grid in grids.items()}
    before, after = metrics["before"]["total"], metrics["after"]["total"]

    checks.equal("Pilot: weekly lessons before", before["hours"], PAPER["lessons"])
    checks.equal("Pilot: weekly lessons after", after["hours"], PAPER["lessons"])
    checks.equal("Pilot: lessons per class", {c: m["hours"] for c, m in metrics["after"]["classes"].items()},
                 PAPER["class_lessons"])
    checks.equal("Pilot: fixed lessons", len(instance["fixed"]), PAPER["fixed"])
    checks.true("Pilot: fixed lessons keep their subject",
                all(grids[s][f["class"], f["day"], f["period"]] == f["subject"] for s in grids for f in instance["fixed"]))
    checks.equal("Pilot: occupied slots preserved", set(grids["before"]) == set(grids["after"]), True)
    checks.equal("Pilot: weekly hours of each class and subject preserved",
                 Counter((c, s) for (c, _, _), s in grids["before"].items()),
                 Counter((c, s) for (c, _, _), s in grids["after"].items()))
    changed = [key for key in grids["before"] if grids["before"][key] != grids["after"][key]]
    checks.equal("Pilot: slots with a changed subject", len(changed), PAPER["changed"])
    checks.equal("Pilot: total load W", before["W"], PAPER["W"])
    checks.equal("Pilot: adjacency count J", 6 * sum(len(p) - 1 for p in instance["days"].values()), PAPER["J"])
    for key, digits in (("F", 6), ("D_K", 1)):
        checks.equal(f"Pilot: {key} before → after", (rounded(before[key], digits), rounded(after[key], digits)), PAPER[key])
    for key in ("B", "Z"):
        checks.equal(f"Pilot: {key} before → after", (before[key], after[key]), PAPER[key])
    improvement = (before["F"] - after["F"]) / before["F"] * 100
    checks.equal("Pilot: F reduction, %", rounded(improvement, 2), PAPER["F_improvement"])
    checks.equal("Pilot: F reduction, % (6 digits)", rounded(improvement, 6), PAPER["F_improvement_6"])
    w_d, w_b, w_z = map(Fraction, instance["weights"])
    z_share = w_z * Fraction(before["Z"] - after["Z"], PAPER["J"]) / (before["F"] - after["F"]) * 100
    checks.equal("Pilot: share of the F reduction from Z, %", rounded(z_share, 1), PAPER["Z_share"])
    stored = json.loads((PILOT / "metrics_exact.json").read_text(encoding="utf-8"))
    for stage, total in (("before", before), ("after", after)):
        checks.equal(f"Pilot: stored metrics_exact.json {stage} F", Fraction(stored[stage]["F"]), total["F"])

    # Optimality certificate: the solver log, the archived result and the recomputed F.
    log = (PILOT / "solver_excerpt.txt").read_text(encoding="utf-8")
    certificate = dict(re.findall(r"^(status|objective|best_bound): (\S+)$", log, re.MULTILINE))
    scale = Fraction(result["result"]["scale"]["U"])
    checks.equal("Pilot: CP-SAT status", certificate["status"], PAPER["status"])
    checks.equal("Pilot: objective = best bound", (int(certificate["objective"]), int(certificate["best_bound"])),
                 (PAPER["objective"], PAPER["objective"]))
    checks.equal("Pilot: objective scale U", scale, PAPER["scale"])
    checks.equal("Pilot: objective = U · F(after)", scale * after["F"], PAPER["objective"])
    checks.equal("Pilot: time limit and workers", (result["result"]["time_limit"], result["result"]["workers"]),
                 (PAPER["time_limit"], PAPER["workers"]))

    # Best class by relative F reduction.
    classes = {c: (metrics["before"]["classes"][c], metrics["after"]["classes"][c]) for c in metrics["after"]["classes"]}
    relative = {c: (b["F"] - a["F"]) / b["F"] * 100 for c, (b, a) in classes.items()}
    best = max(relative, key=relative.get)
    b, a = classes[best]
    checks.equal("Class: best relative F reduction", best, PAPER["best_class"])
    checks.equal("Class 11б: lessons", a["hours"], PAPER["best_lessons"])
    checks.equal("Class 11б: changed slots", sum(1 for key in changed if key[0] == best), PAPER["best_changed"])
    checks.equal("Class 11б: F", (rounded(b["F"], 6), rounded(a["F"], 6)), PAPER["best_F"])
    checks.equal("Class 11б: F reduction, %", rounded(relative[best], 2), PAPER["best_improvement"])
    checks.equal("Class 11б: D_K", (rounded(b["D_K"], 2), rounded(a["D_K"], 2)), PAPER["best_D_K"])
    checks.equal("Class 11б: B", (b["B"], a["B"]), PAPER["best_B"])
    checks.equal("Class 11б: Z", (b["Z"], a["Z"]), PAPER["best_Z"])
    checks.equal("Class 11б: Z reduction, %", rounded(Fraction(b["Z"] - a["Z"], b["Z"]) * 100, 0), PAPER["best_Z_drop"])
    checks.true("Class 11б: every F is below its start", all(a["F"] < b["F"] for b, a in classes.values()))

    # The browser and the assistant read the same derived summary.
    from pilot_evidence import build_summary

    summary = build_summary(ROOT)
    checks.equal("Interface: default class", summary["defaultClass"], best)
    checks.equal("Interface: 11б F reduction", summary["classDerived"][best]["F_improvement_percent"],
                 rounded(relative[best], 6))
    checks.equal("Interface: changed slots per class",
                 {c: len(v["changed_slots"]) for c, v in summary["classDerived"].items()},
                 dict(Counter(key[0] for key in changed)))
    return instance


def check_survey(checks, instance):
    from survey import analyze

    result, weights = analyze(ROOT / "data/survey.csv")
    checks.equal("Survey: responses", result["N"], PAPER["survey_responses"])
    checks.equal("Survey: unique items", result["unique_items"], PAPER["survey_items"])
    checks.equal("Survey: Cronbach alpha", rounded(Fraction(result["alpha_exact"]), 6), PAPER["alpha"])
    exact = {key: Fraction(value) for key, value in weights["weights_exact"].items()}
    checks.equal("Survey: weights", exact, PAPER["weights"])
    checks.equal("Survey: weights sum to 1", sum(exact.values()), 1)
    checks.equal("Pilot: weights used by the model", list(map(Fraction, instance["weights"])),
                 [PAPER["weights"][key] for key in ("wD", "wB", "wZ")])


def check_synthetic(checks):
    from benchmark import load_runs, presentation

    runs = load_runs(verify=True)
    stats = presentation(runs)["stats"]
    valid = [r for r in runs if r["validation_status"] == "VALID"]
    count = lambda backend, rows: sum(r["backend"] == backend for r in rows)
    checks.equal("Synthetic: runs", len(runs), PAPER["runs"])
    checks.equal("Synthetic: VALID", len(valid), PAPER["valid"])
    checks.equal("Synthetic: CP-SAT VALID/total", (count("CP-SAT", valid), count("CP-SAT", runs)), PAPER["cp_sat"])
    checks.equal("Synthetic: SCIP VALID/total", (count("SCIP", valid), count("SCIP", runs)), PAPER["scip"])
    allowed = {"VALID": {"OPTIMAL", "FEASIBLE"}, "NO_SOLUTION": {"NOT_SOLVED", "UNKNOWN", "INFEASIBLE"}}
    checks.true("Synthetic: statuses are consistent",
                all(r["native_status"] in allowed.get(r["validation_status"], ()) for r in runs))
    checks.true("Synthetic: no optimization run claims a proven optimum",
                all(r["native_status"] != "OPTIMAL" for r in runs if r["mode"] == "optimization"))
    pairs = stats["pairs"]
    improvements = [Fraction(p["improvement_exact"]) for p in pairs]
    by_id = {r["run_id"]: r for r in runs}
    for pair in pairs:
        base, opt = by_id[pair["baseline"]], by_id[pair["optimization"]]
        recomputed = (Fraction(base["F"]) - Fraction(opt["F"])) / Fraction(base["F"]) * 100
        checks.equal(f"Synthetic: improvement {pair['instance_id']} {pair['backend']}",
                     recomputed, Fraction(pair["improvement_exact"]))
    checks.equal("Synthetic: comparable pairs", len(pairs), PAPER["pairs"])
    checks.equal("Synthetic: unique instances in pairs", len({p["instance_id"] for p in pairs}), PAPER["instances"])
    checks.true("Synthetic: every pair improves", all(value > 0 for value in improvements))
    checks.equal("Synthetic: median improvement, %", rounded(median(improvements), 2), PAPER["median"])
    checks.equal("Synthetic: mean improvement, %", rounded(sum(improvements) / len(improvements), 2), PAPER["mean"])
    minimum = min(valid, key=lambda r: Fraction(r["F"]))
    checks.equal("Synthetic: minimum F", (rounded(Fraction(minimum["F"]), 6), minimum["run_id"]),
                 (PAPER["minimum_F"], PAPER["minimum_run"]))
    for instance_id, gap in PAPER["scip_gaps"].items():
        run = by_id[f"{instance_id}_SCIP_optimization"]
        checks.equal(f"Synthetic: SCIP gap {instance_id}, %", rounded(Fraction(str(run["gap"])) * 100, 3), gap)
    checks.true("Synthetic: first solution recorded for every VALID CP-SAT run",
                all(r["first_solution_time"] is not None for r in valid if r["backend"] == "CP-SAT"))
    checks.true("Synthetic: solve time within the 600 s limit plus 1 s",
                all(0 < r["solve_time"] <= r["time_limit"] + 1 for r in runs))


def check_paper(checks):
    from scripts.prepare_paper import build

    pdf = ROOT / "docs/final paper.pdf"
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    provenance = json.loads((ROOT / "results/provenance/papers.json").read_text(encoding="utf-8"))
    for name, record in provenance["papers"].items():
        if name.startswith("git:"):
            continue  # superseded copies are kept in Git history, not as files
        checks.equal(f"Paper: SHA-256 {name}", hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), record["sha256"])
    stored = json.loads((ROOT / "src/paper_context.json").read_text(encoding="utf-8"))
    checks.equal("Paper: assistant context hash = distributed PDF", stored["sha256"], digest)
    checks.true("Paper: assistant context is up to date with the PDF", stored == build(ROOT))
    pages = {page["page"]: " ".join(page["text"].split()) for page in stored["pages"]}
    spans = {entry["id"]: (entry["page"], entry["page"]) for entry in stored["anchors"]}
    sections = stored["sections"]
    for index, entry in enumerate(sections):
        end = sections[index + 1]["page"] if index + 1 < len(sections) else len(pages)
        spans[entry["id"]] = (entry["page"], max(entry["page"], end))
    for reference, text in PAPER_TEXT:
        first, last = spans[reference]
        found = [page for page in range(first, last + 1) if text in pages[page]]
        label = f"p.{first}" if first == last else f"pp.{first}–{last}"
        checks.true(f"Paper {label} ({reference}) states {text!r}", found, f"pages {found}")
    from pypdf import PdfReader

    metadata = PdfReader(pdf).metadata or {}
    checks.true("Paper: no author in PDF metadata", not metadata.get("/Author"), str(metadata.get("/Author")))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    checks = Checks()
    check_integrity(checks)
    instance = check_pilot(checks)
    check_survey(checks, instance)
    check_synthetic(checks)
    check_paper(checks)
    if "--json" in argv:
        print(json.dumps(checks.rows, ensure_ascii=False, indent=2))
    else:
        for row in checks.rows:
            mark = "OK  " if row["ok"] else "FAIL"
            detail = "" if row["ok"] else f"  (actual {row['actual']}, expected {row['expected']})"
            print(f"{mark} {row['claim']}{detail}")
    failures = checks.failures
    print(f"\n{len(checks.rows) - len(failures)}/{len(checks.rows)} claims verified", file=sys.stderr)
    if failures:
        print("Research claims do not match the evidence:", file=sys.stderr)
        for row in failures:
            print(f"  - {row['claim']}: actual {row['actual']}, expected {row['expected']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
