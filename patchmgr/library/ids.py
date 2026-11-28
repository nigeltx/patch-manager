"""Patch IDs (0.12): every sound gets an ID made of two letters for its type and a number, e.g. "KK001" for a kick —
the same idea as the Sample Manager's sample IDs.

In plain steps:
1. The type is the one you set (Set type…), or else the guess from the name, tags and folders (ptypes.py).
   A patch with more than one type uses the first.
2. Numbers count up per type code across all synths and are never given out twice, even when a patch is gone
   (table pid_last keeps the highest number ever used per code).
3. The ID belongs to the sound (its hash), so it survives a rescan, a move or a rename.
   When the type changes, the sound gets a new ID under its new code; the old number is not reused.
4. New IDs are handed out in a fixed order (code, synth, name), so a fresh library numbers the same way each time.
5. A copy is kept in the library (_Patch Manager\\ids.json), so another PC (or a new database) shows the same IDs.
Projects and whole-synth backups have no type and get no ID.
"""
from __future__ import annotations

import json
import os
import re

from . import ptypes

CODES = {
    "Bass": "BS", "Lead": "LD", "Pad": "PD", "Keys": "KY", "Pluck": "PL", "Arp/Seq": "AR", "Strings": "ST",
    "Brass": "BR", "Bells": "BL", "FX": "FX",
    "Kick": "KK", "Snare": "SN", "Clap": "CP", "Hat": "HH", "Cymbal": "CY", "Tom": "TM", "Percussion": "PC",
    ptypes.UNKNOWN: "UN",
}
ID_RX = re.compile(r"^[A-Z]{2}\d{3,}$")
FILE = "ids.json"


def code_for(types: list[str]) -> str:
    """The two letters for a patch with these types (the first type counts)."""
    for t in types or []:
        if t in CODES:
            return CODES[t]
    return CODES[ptypes.UNKNOWN]


def fmt(code: str, num: int) -> str:
    """('KK', 1) → 'KK001' (four digits once a type passes 999)."""
    return f"{code}{num:03d}"


def type_of(code: str) -> str:
    return next((t for t, c in CODES.items() if c == code), ptypes.UNKNOWN)


def json_path(root):
    from .layout import app_dir
    return app_dir(root, FILE)


def save(db, root):
    """Write every ID and the highest number per code to _Patch Manager\\ids.json."""
    if not root or not os.path.isdir(root):
        return
    from .layout import app_dir
    old, old_last = read(root)                 # keep what another PC knows about sounds this one doesn't have
    mine = {r["hash"]: fmt(r["code"], r["num"]) for r in db.q("SELECT * FROM pid")}
    every = {h: fmt(*v) for h, v in old.items() if h not in mine} | mine
    last = dict(old_last)
    for r in db.q("SELECT * FROM pid_last"):
        last[r["code"]] = max(last.get(r["code"], 0), r["last"])
    data = {"ids": dict(sorted(every.items())), "last": dict(sorted(last.items()))}
    os.makedirs(app_dir(root), exist_ok=True)
    tmp = json_path(root) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=0)
    os.replace(tmp, json_path(root))


def read(root) -> tuple[dict[str, tuple[str, int]], dict[str, int]]:
    """({hash: (code, num)}, {code: last}) from ids.json, or empty when there is none (or it can't be read)."""
    p = json_path(root) if root else None
    if not p or not os.path.isfile(p):
        return {}, {}
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}, {}
    out = {}
    for h, i in (data.get("ids") or {}).items():
        if isinstance(i, str) and ID_RX.match(i):
            out[h] = (i[:2], int(i[2:]))
    last = {c: n for c, n in (data.get("last") or {}).items() if isinstance(n, int)}
    return out, last
