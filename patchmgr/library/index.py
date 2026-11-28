"""The library index for Studio Manager (0.13): _Patch Manager\\index.json, one line per patch with its ID.

Studio Manager's Songs section (spec 0.1, section 2.5) reads this file to offer patches by ID on a song card and to
link back to them. It is written after IDs are handed out (db.assign_ids, so after every scan) and after a synth's
slots are read or written (db.set_slots). It is only a copy: nothing in this app reads it.

Each line: id, name, synth, type, hash, factory, file (in Patches, if one was written), slots (where the sound was
last seen on the synth: bank, slot, place, name).
"""
from __future__ import annotations

import json
import logging
import os
import time

log = logging.getLogger("patchmgr.index")
FILE = "index.json"


def path(root) -> str:
    from .layout import app_dir
    return app_dir(root, FILE)


def build(db) -> list[dict]:
    from . import ids, ptypes
    from .db import FACTORY_SQL
    rows = db.q(f"SELECT p.hash, p.synth, p.name, {FACTORY_SQL} AS factory, pid.code, pid.num, "
                "COALESCE(tu.types, tg.types) AS types FROM patch p JOIN pid ON pid.hash=p.hash "
                "LEFT JOIN type_guess tg ON tg.hash=p.hash LEFT JOIN type_user tu ON tu.hash=p.hash "
                "WHERE p.kind='sound' ORDER BY pid.code, pid.num")
    files = {}
    for r in db.q("SELECT hash, path FROM patch_file ORDER BY path"):
        files.setdefault(r["hash"], r["path"])
    slots: dict = {}
    for r in db.q("SELECT synth, bank, slot, hash, place, name FROM slot_state WHERE hash IS NOT NULL "
                  "ORDER BY synth, bank, slot"):
        slots.setdefault(r["hash"], []).append({"bank": r["bank"], "slot": r["slot"], "place": r["place"] or "",
                                                "name": r["name"] or ""})
    out = []
    for r in rows:
        t = ptypes.unpack(r["types"])
        out.append({"id": ids.fmt(r["code"], r["num"]), "name": r["name"], "synth": r["synth"],
                    "type": t[0] if t else ptypes.UNKNOWN, "hash": r["hash"], "factory": bool(r["factory"]),
                    "file": files.get(r["hash"], ""), "slots": slots.get(r["hash"], [])})
    return out


def write(db, root=None) -> bool:
    """Write the index into the library; never raises (the index is a convenience for Studio Manager)."""
    try:
        root = root or db.setting("library_root")
        if not root or not os.path.isdir(root):
            return False
        from patchmgr import __version__
        data = {"format": "patch-manager-index", "schema": 1, "app": __version__,
                "written": time.strftime("%Y-%m-%dT%H:%M:%S"), "patches": build(db)}
        p = path(root)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=0, ensure_ascii=False)
        os.replace(tmp, p)
        return True
    except Exception:  # noqa: BLE001
        log.exception("Could not write the library index")
        return False
