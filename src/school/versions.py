"""Transactional immutable versions for a local administrative workspace."""

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from .measure import measure
from .schema import School, Timetable
from .validation import validate


class InvalidPlacement(ValueError):
    def __init__(self, report):
        self.report = report
        super().__init__("Independent validation rejected the placement")


class StaleVersion(ValueError):
    pass


class Versions:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS versions (
                id INTEGER PRIMARY KEY, parent INTEGER REFERENCES versions(id), created TEXT NOT NULL,
                action TEXT NOT NULL, approved INTEGER NOT NULL, payload TEXT NOT NULL)""")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id, parent, created, action, approved FROM versions ORDER BY id DESC")]

    def get(self, version=None, approved=False):
        with closing(self.connect()) as db:
            if version is not None:
                row = db.execute("SELECT * FROM versions WHERE id=?", (version,)).fetchone()
            else:
                row = db.execute("SELECT * FROM versions WHERE approved >= ? ORDER BY id DESC LIMIT 1",
                                 (int(approved),)).fetchone()
        if row is None:
            raise ValueError("Requested schedule version does not exist")
        result = dict(row)
        result.update(json.loads(result.pop("payload")))
        return result

    def save(self, data, timetable, *, parent, action, source=None, reference=None, approval=None, search=None):
        report = validate(data, timetable, source)
        if not report["valid"] or (action == "approve" and (not report["approvable"] or not approval)):
            raise InvalidPlacement(report)
        payload = dict(input=data.model_dump(), timetable=timetable.model_dump(), validation=report,
                       source=source, reference=reference.model_dump() if reference is not None else None,
                       metrics=measure(data, timetable, reference),
                       reference_metrics=measure(data, reference) if reference is not None else None,
                       approval=approval, search=search)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            head = db.execute("SELECT MAX(id) FROM versions").fetchone()[0]
            if head != parent:
                raise StaleVersion("Schedule changed during the operation. Reload the latest version.")
            row = db.execute("INSERT INTO versions(parent,created,action,approved,payload) VALUES(?,?,?,?,?)",
                             (parent, datetime.now(timezone.utc).isoformat(timespec="seconds"), action,
                              int(action == "approve"), json.dumps(payload, ensure_ascii=False)))
            return row.lastrowid

    @staticmethod
    def models(version):
        return School.model_validate(version["input"]), Timetable.model_validate(version["timetable"])

    def revise(self, parent, moves=None, pins=None, imported_pins=None, placement=None):
        old = self.get(parent)
        data, timetable = self.models(old)
        moves, pins = moves or {}, pins or {}
        if imported_pins is not None and (pins or moves or placement is None):
            raise ValueError("Supply either atomic cell edits or an imported placement")
        if any(type(value) is not bool for value in pins.values()):
            raise ValueError("Pin changes must contain boolean values")
        placed = placement.slots if placement is not None else timetable.slots | moves
        if imported_pins is None:
            new_pins = data.pins.copy()
            for block, lock in pins.items():
                if block not in placed:
                    raise ValueError(f"Unknown block: {block}")
                if block in data.fixed:
                    raise ValueError("A school fixed lesson can only be changed in the approved input")
                if lock:
                    if block in new_pins and new_pins[block] != placed[block]:
                        raise ValueError("Unlock this block before moving it")
                    new_pins[block] = placed[block]
                else:
                    new_pins.pop(block, None)
        else:
            if any(placed.get(key) != slot for key, slot in data.fixed.items()):
                raise ValueError("A school fixed lesson cannot be moved by import")
            new_pins = imported_pins
        updated = School.model_validate(data.model_dump() | {"pins": new_pins})
        return self.save(updated, Timetable(slots=placed, rooms=placement.rooms if placement is not None else timetable.rooms), parent=parent, action="edit", source=old["source"],
                         reference=timetable)

    def restore(self, version, parent):
        previous = self.get(version)
        data, timetable = self.models(previous)
        reference = Timetable.model_validate(previous["reference"]) if previous["reference"] is not None else None
        return self.save(data, timetable, parent=parent, action="restore", source=previous["source"], reference=reference)

    def approve(self, parent, record):
        if not isinstance(record, str):
            raise ValueError("Provide a school approval record of 1–300 characters")
        record = record.strip()
        if not record or len(record) > 300:
            raise ValueError("Provide a school approval record of 1–300 characters")
        old = self.get(parent)
        data, timetable = self.models(old)
        reference = Timetable.model_validate(old["reference"]) if old["reference"] is not None else None
        return self.save(data, timetable, parent=parent, action="approve", source=old["source"], reference=reference,
                         approval=record)
