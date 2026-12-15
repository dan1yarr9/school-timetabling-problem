"""Loopback-only administrative service for the local school workspace."""

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile, ZipFile

from pydantic import ValidationError

from config import save

from .audit import audit
from .excel import import_placements, review_xlsx, timetable_xlsx
from .prepare import review_template, synthetic
from .schema import School, Timetable, days, fixed_times, schema_errors
from .solver import solve
from .validation import validate
from .versions import InvalidPlacement, StaleVersion
from .workbooks import approval_errors, audit_workbooks, reference_timetable

LOG = logging.getLogger("school.admin")
ASSETS = Path(__file__).resolve().parents[2] / "frontend/admin"
MAX_REQUEST = 24 * 1024 * 1024


MAX_UNCOMPRESSED = 100 * 1024 * 1024


def workbook_bytes(value):
    """Decode a workbook and measure its real decompressed size; zip headers are not trusted."""
    raw = b64decode(value, validate=True)
    total = 0
    with ZipFile(BytesIO(raw)) as package:
        for item in package.infolist():
            with package.open(item) as member:
                while chunk := member.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_UNCOMPRESSED:
                        raise ValueError("Uncompressed Excel workbook exceeds 100 MiB")
    return raw


def normalized(value):
    return School.model_validate_json(json.dumps(value, ensure_ascii=False))


def schedule_view(store, version):
    item = store.get(version)
    data, timetable = store.models(item)
    rows = []
    for block, slot_id in timetable.slots.items():
        slot = data.slots[slot_id]
        for binding in data.series[block.rsplit(":", 1)[0]].assignments:
            course = data.curriculum[binding.course]
            subject = data.subjects[course.subject]
            rows.append(dict(block=block, slot=slot_id, day=slot.day, period=slot.period, class_id=course.class_id,
                             subject=subject.ru, subject_kk=subject.kk, group=binding.group, teacher=binding.teacher, room=binding.room or timetable.rooms.get(block),
                             fixed=block in fixed_times(data), mandatory=block in data.fixed))
    rows.sort(key=lambda row: (row["day"], row["period"], row["class_id"], row["group"] or ""))
    return {key: item[key] for key in ("id", "parent", "approved", "validation", "metrics", "reference_metrics")} | {
        "rows": rows, "days": days(data), "classes": list(data.classes), "teachers": list(data.teachers),
        "rooms": list(data.rooms), "assumptions": data.assumptions,
    }


class Workspace:
    def __init__(self, store):
        self.store = store
        self.lock = Lock()
        self.source = None
        self.state = {"status": "IDLE"}
        self.started = None

    def status(self):
        with self.lock:
            return self.state | ({"elapsed": monotonic()-self.started} if self.started is not None else {})

    def update_progress(self, state):
        with self.lock:
            self.state.update(state | {"status": "RUNNING", "phase": state["status"]})

    def begin(self, body, retry=False):
        parent = body.get("parent")
        if retry:
            old = self.store.get(parent)
            data, reference = self.store.models(old)
            source = old["source"]
        elif body.get("synthetic") is True:
            data, reference = synthetic()
            source = None
        else:
            data = normalized(body["input"])
            source = self.source
            reference = (reference_timetable(data, source["selected"]["lessons"])
                         if source and source["selected"] and audit(data)["valid"] else None)
        workers, seed, limit = body.get("workers", 8), body.get("seed", 17), body.get("limit", 600)
        if type(limit) not in (int, float) or not 0 < limit <= 3600:
            raise ValueError("Time limit must be between 0 and 3600 seconds")
        with self.lock:
            if self.state["status"] == "RUNNING":
                raise StaleVersion("Optimization is already running")
            self.started = monotonic()
            self.state = {"status": "RUNNING", "stage": "preparing"}

        def execute():
            try:
                result = solve(data, limit, workers, seed, reference, source, progress=self.update_progress,
                               stability_first=retry)
                outcome = result.pop("timetable")
                if outcome is not None:
                    try:
                        result["revision"] = self.store.save(
                            data, Timetable.model_validate(outcome), parent=parent, action="solve",
                            source=source, reference=reference, search=result)
                    except StaleVersion as error:
                        # Keep the expensive result instead of discarding it.
                        result["unsaved"] = str(self.keep_unsaved(data, outcome, result))
                        result["revision_error"] = str(error)
                        result["status"] = "STALE"
            except ValueError as error:
                result = {"status": "ERROR", "detail": str(error)}
            except Exception:
                result = {"status": "ERROR", "detail": "Search failed before the result could be saved"}
            with self.lock:
                self.state = result | {"elapsed": monotonic()-self.started}
                self.started = None

        Thread(target=execute, daemon=True).start()
        return self.status()

    def keep_unsaved(self, data, outcome, result):
        path = self.store.path.parent / f"unsaved-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.json"
        save(path, dict(input=data.model_dump(), timetable=outcome, search=result))
        return path

    def import_files(self, body):
        with TemporaryDirectory(dir=self.store.path.parent) as directory:
            root = Path(directory)
            tariff, timetable = root / "tariff.xlsx", root / "timetable.xlsx"
            for key, path in (("tariff", tariff), ("timetable", timetable)):
                path.write_bytes(workbook_bytes(body[key]))
            report = audit_workbooks(tariff, timetable, body.get("edition"))
        self.source = report
        return {"editions": report["editions"], "issues": report["issues"], "selected": body.get("edition"),
                "template": review_template(report) if report["selected"] else None}

    def audit_input(self, body):
        data = normalized(body["input"])
        report = audit(data)
        if report["valid"] and data.mode == "production":
            problems = approval_errors(data, self.source)
            report["errors"].extend({"code": "source_review", "location": "evidence", "detail": p} for p in problems)
            report["valid"] = not problems
        return report


def handler_for(workspace):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, payload, status=200, mime="application/json; charset=utf-8", filename=None):
            if not isinstance(payload, bytes):
                payload = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(payload)

        def dispatch(self, method):
            expected = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != expected:
                return self.reply({"detail": "Use the loopback URL shown at startup"}, 403)
            if method == "POST" and (self.headers.get("Origin") != f"http://{expected}"
                                     or self.headers.get_content_type() != "application/json"):
                return self.reply({"detail": "This endpoint only accepts requests from the local admin interface"}, 403)
            try:
                path = urlsplit(self.path)
                params = parse_qs(path.query)
                store = workspace.store
                route = path.path
                if method == "GET":
                    asset = {"/": ("index.html", "text/html"), "/admin.js": ("admin.js", "text/javascript"),
                             "/admin.css": ("admin.css", "text/css")}.get(route)
                    if asset:
                        return self.reply((ASSETS / asset[0]).read_bytes(), mime=asset[1]+"; charset=utf-8")
                    if route == "/api/versions":
                        return self.reply(store.list())
                    if route == "/api/status":
                        return self.reply(workspace.status())
                    if route == "/api/schedule":
                        return self.reply(schedule_view(store, int(params["version"][0])))
                    if route == "/api/review":
                        language = "kk" if params.get("lang") == ["kk"] else "ru"
                        if workspace.source is None:
                            raise ValueError("Import a workbook pair first")
                        return self.reply(review_xlsx(workspace.source, language),
                                          mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                          filename=f"review-{language}.xlsx")
                    if route == "/api/export":
                        version = store.get(int(params["version"][0]))
                        data, timetable = store.models(version)
                        report = validate(data, timetable, version["source"])
                        language = "kk" if params.get("lang") == ["kk"] else "ru"
                        content = timetable_xlsx(data, timetable, report, version["metrics"], version["reference_metrics"],
                                                 bool(version["approved"]), language, version["id"])
                        return self.reply(content, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                          filename=f"timetable-{version['id']}-{language}.xlsx")
                else:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= MAX_REQUEST:
                        return self.reply({"detail": "Invalid request size"}, 413)
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise ValueError("Expected a JSON object")
                    if route == "/api/import":
                        return self.reply(workspace.import_files(body))
                    if route == "/api/audit":
                        return self.reply(workspace.audit_input(body))
                    if route in ("/api/solve", "/api/reoptimize"):
                        return self.reply(workspace.begin(body, retry=route.endswith("reoptimize")), 202)
                    if route == "/api/edit":
                        parent = body["parent"]
                        if "workbook" in body:
                            data, _ = store.models(store.get(parent))
                            timetable, fixed = import_placements(BytesIO(workbook_bytes(body["workbook"])), data)
                            revision = store.revise(parent, placement=timetable, imported_pins=fixed)
                        else:
                            revision = store.revise(parent, body.get("moves"), body.get("pins"))
                        return self.reply({"revision": revision})
                    if route == "/api/restore":
                        return self.reply({"revision": store.restore(body["version"], body["parent"])})
                    if route == "/api/approve":
                        return self.reply({"revision": store.approve(body["parent"], body["record"])})
                return self.reply({"detail": "Unknown route"}, 404)
            except InvalidPlacement as error:
                return self.reply(error.report | {"detail": "Placement rejected"}, 422)
            except ValidationError as error:
                return self.reply({"detail": "Input data needs correction", "errors": schema_errors(error)}, 422)
            except StaleVersion as error:
                return self.reply({"detail": str(error)}, 409)
            except (KeyError, ValueError, OSError, BadZipFile, TypeError, AttributeError) as error:
                return self.reply({"detail": str(error)}, 400)
            except Exception:
                LOG.exception("Unhandled admin request failure")
                return self.reply({"detail": "Internal error; see the server log"}, 500)

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

    return Handler


def serve(store, port):
    with ThreadingHTTPServer(("127.0.0.1", port), handler_for(Workspace(store))) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
