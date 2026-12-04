"""School-wide scheduling CLI. Research commands remain in run.py."""

import argparse
import json
import logging
from os.path import relpath
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from config import read, save
from pydantic import ValidationError
from school.audit import audit
from school.excel import import_placements, review_xlsx, timetable_xlsx
from school.prepare import review_template, synthetic
from school.schema import School, Timetable, schema_errors
from school.solver import solve
from school.validation import validate
from school.versions import InvalidPlacement, StaleVersion, Versions
from school.workbooks import approval_errors, audit_workbooks, reference_timetable


def print_json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def workbook_options(parser, required=False):
    parser.add_argument("--tariff", type=Path, required=required)
    parser.add_argument("--timetable", type=Path, required=required)
    parser.add_argument("--edition")


def source_for(args):
    if (args.tariff is None) != (args.timetable is None):
        raise ValueError("Supply both workbooks")
    return audit_workbooks(args.tariff, args.timetable, args.edition) if args.tariff else None


def store_options(parser, parent=True):
    parser.add_argument("--db", type=Path, required=True)
    if parent:
        parser.add_argument("--parent", type=int, required=True)


def solver_options(parser):
    parser.add_argument("--time-limit", type=float, default=600)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--log-search", action="store_true")


def run_search(args, data, reference, source, store=None, parent=None):
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Search output directory must be empty")
    result = solve(data, args.time_limit, args.workers, args.seed, reference, source, log_search=args.log_search,
                   stability_first=args.command == "reoptimize")
    placement = result.pop("timetable")
    code = 0 if placement is not None else 2
    if placement is not None:
        timetable = Timetable.model_validate(placement)
        # Persist the search outcome before the store can reject it as stale.
        save(out / "timetable.json", placement)
        if store is not None:
            try:
                result["revision"] = store.save(data, timetable, parent=parent, action="solve", source=source,
                                                reference=reference, search=result)
            except StaleVersion as error:
                result["revision_error"] = str(error)
                code = 3
        for language in ("ru", "kk"):
            (out / f"timetable-{language}.xlsx").write_bytes(timetable_xlsx(
                data, timetable, result["validation"], result["metrics"], result["reference_metrics"],
                language=language, revision=result.get("revision")))
    save(out / "result.json", result)
    print_json({key: value for key, value in result.items() if key not in ("reference_metrics", "metrics")})
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("import", help="Detect editions and generate workbook reconciliation")
    workbook_options(p, required=True)
    p.add_argument("--output", required=True, type=Path)
    p = commands.add_parser("synthetic", help="Generate a labelled draft from the historical class hours")
    p.add_argument("--output", type=Path, required=True)
    workbook_options(p)
    p = commands.add_parser("schema", help="Print normalized school JSON Schema")
    p = commands.add_parser("audit", help="Check normalized configuration")
    p.add_argument("--input", type=Path, required=True)
    workbook_options(p)
    p = commands.add_parser("solve", help="Solve the full school and export each verified result")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--reference", type=Path)
    p.add_argument("--output", type=Path, required=True)
    workbook_options(p)
    solver_options(p)
    p.add_argument("--db", type=Path)
    p.add_argument("--parent", type=int)
    p = commands.add_parser("validate", help="Validate an imported XLSX placement or JSON timetable")
    p.add_argument("--input", type=Path, required=True)
    placement = p.add_mutually_exclusive_group(required=True)
    placement.add_argument("--schedule", type=Path)
    placement.add_argument("--from-edition", action="store_true", help="Check normalized placements from the source grid")
    workbook_options(p)
    p = commands.add_parser("versions")
    store_options(p, parent=False)
    p = commands.add_parser("edit")
    store_options(p)
    p.add_argument("--moves", type=Path)
    p.add_argument("--pins", type=Path)
    p.add_argument("--xlsx", type=Path)
    p = commands.add_parser("reoptimize")
    store_options(p)
    solver_options(p)
    p.add_argument("--output", required=True, type=Path)
    p = commands.add_parser("restore")
    store_options(p)
    p.add_argument("--version", type=int, required=True)
    p = commands.add_parser("approve")
    store_options(p)
    p.add_argument("--record", required=True)
    p = commands.add_parser("export")
    store_options(p, parent=False)
    p.add_argument("--version", type=int)
    p.add_argument("--approved", action="store_true")
    p.add_argument("--language", choices=("ru", "kk"), default="ru")
    p.add_argument("--output", type=Path, required=True)
    p = commands.add_parser("serve")
    store_options(p, parent=False)
    p.add_argument("--port", type=int, default=8001)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.command == "schema":
        print_json(School.model_json_schema())
        return 0
    if args.command == "import":
        report = source_for(args)
        args.output.mkdir(parents=True, exist_ok=True)
        if any(args.output.iterdir()):
            raise ValueError("Import output directory must be empty")
        save(args.output / "audit.json", report)
        if report["selected"]:
            save(args.output / "review-template.json", review_template(report))
        links = {"tariff": relpath(args.tariff, args.output), "timetable": relpath(args.timetable, args.output)}
        for language in ("ru", "kk"):
            (args.output / f"review-{language}.xlsx").write_bytes(review_xlsx(report, language, links))
        if report.get("baseline"):
            save(args.output / "baseline-diagnostics.json", report["baseline"])
            save(args.output / "feasibility.json", report["baseline"]["necessary_checks"])
        print_json({"editions": report["editions"], "issue_count": len(report["issues"])})
        return 0
    if args.command == "synthetic":
        source = source_for(args)
        if source is not None and not source.get("confirmed_context"):
            raise ValueError("Select the confirmed workbook baseline for the experimental scenario")
        data, reference = synthetic(source=source)
        args.output.mkdir(parents=True, exist_ok=True)
        if any(args.output.iterdir()):
            raise ValueError("Synthetic input directory must be empty")
        save(args.output / "input.json", data.model_dump())
        save(args.output / "reference.json", reference.model_dump())
        return 0
    if args.command in ("solve", "validate", "audit"):
        data = School.model_validate(read(args.input))
        if args.command == "audit":
            report = audit(data)
            if report["valid"] and data.mode == "production":
                problems = approval_errors(data, source_for(args))
                report["errors"].extend({"code": "source_review", "location": "evidence", "detail": item}
                                        for item in problems)
                report["valid"] = not problems
            print_json(report)
            return 0 if report["valid"] else 2
        source = source_for(args)
        if args.command == "validate":
            if args.from_edition:
                if not source or not source["selected"]:
                    raise ValueError("Select a workbook edition for validation")
                input_report = audit(data)
                if not input_report["valid"]:
                    print_json(input_report)
                    return 2
                timetable = reference_timetable(data, source["selected"]["lessons"])
            elif args.schedule.suffix.lower() == ".xlsx":
                timetable, fixed = import_placements(args.schedule, data)
                data = School.model_validate(data.model_dump() | {"pins": fixed})
            else:
                timetable = Timetable.model_validate(read(args.schedule))
            report = validate(data, timetable, source)
            print_json(report)
            return 0 if report["valid"] else 2
        reference = (Timetable.model_validate(read(args.reference)) if args.reference else
                     reference_timetable(data, source["selected"]["lessons"])
                     if source and source["selected"] and audit(data)["valid"] else None)
        return run_search(args, data, reference, source, Versions(args.db) if args.db else None, args.parent)
    store = Versions(args.db)
    if args.command == "serve":
        from school.admin import serve
        serve(store, args.port)
    elif args.command == "versions":
        print_json(store.list())
    elif args.command == "edit":
        if args.xlsx and (args.moves or args.pins):
            raise ValueError("Choose either XLSX input or individual edits")
        if args.xlsx:
            data, _ = store.models(store.get(args.parent))
            placement, fixed = import_placements(args.xlsx, data)
            revision = store.revise(args.parent, imported_pins=fixed, placement=placement)
        else:
            revision = store.revise(args.parent, read(args.moves) if args.moves else None,
                                    read(args.pins) if args.pins else None)
        print_json({"revision": revision})
    elif args.command == "restore":
        print_json({"revision": store.restore(args.version, args.parent)})
    elif args.command == "approve":
        print_json({"revision": store.approve(args.parent, args.record)})
    elif args.command == "reoptimize":
        old = store.get(args.parent)
        data, reference = store.models(old)
        return run_search(args, data, reference, old["source"], store, args.parent)
    elif args.command == "export":
        old = store.get(args.version, approved=args.approved)
        if args.approved and not old["approved"]:
            raise ValueError("Requested version is still a draft")
        data, timetable = store.models(old)
        report = validate(data, timetable, old["source"])
        args.output.write_bytes(timetable_xlsx(data, timetable, report, old["metrics"], old["reference_metrics"],
                                             bool(old["approved"]), args.language, old["id"]))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValidationError as error:
        print_json({"status": "INPUT_INVALID", "errors": schema_errors(error)})
        sys.exit(2)
    except InvalidPlacement as error:
        print_json(error.report | {"operation": "REJECTED"})
        sys.exit(2)
    except (ValueError, OSError, KeyError) as error:
        print_json({"status": "ERROR", "detail": str(error)})
        sys.exit(2)
