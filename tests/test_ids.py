"""Patch IDs (0.12): type code + number, one per sound, never reused, kept in the library's ids.json."""
import json

from patchmgr.library import ids, search
from patchmgr.library.db import DB
from patchmgr.library.scanner import Scanner
from tests.test_library import t5_program


def _library(tmp_path, names):
    root = tmp_path / "Patches"
    (root / "Take 5" / "Paid" / "Pack").mkdir(parents=True)
    (root / "Take 5" / "Paid" / "Pack" / "bank.syx").write_bytes(
        b"".join(t5_program(0, p, n) for p, n in enumerate(names)))
    return root


def _ids(db):
    return {r["name"]: r["pid"] for r in db.q(*search.build(""))}


def test_codes_and_format():
    assert ids.code_for(["Kick"]) == "KK" and ids.code_for(["Bass", "Arp/Seq"]) == "BS"
    assert ids.code_for([]) == "UN" and ids.fmt("KK", 1) == "KK001" and ids.fmt("PD", 1234) == "PD1234"
    assert len(set(ids.CODES.values())) == len(ids.CODES)          # no two types share a code


def test_ids_from_types_and_never_reused(tmp_path):
    root = _library(tmp_path, ["Kick 1", "Kick 2", "Fat Bass", "Mystery"])
    dbp = str(tmp_path / "l.db")
    db = DB(dbp); db.set_setting("library_root", str(root)); db.con.close()
    Scanner(dbp, [(str(root), "library")]).run()
    db = DB(dbp)
    got = _ids(db)
    assert got == {"Kick 1": "KK001", "Kick 2": "KK002", "Fat Bass": "BS001", "Mystery": "UN001"}
    assert [r["name"] for r in db.q(*search.build("kk002"))] == ["Kick 2"]        # the ID is searchable
    h = db.q(*search.build("Mystery"))[0]["hash"]
    db.set_user_type([h], ["Pad"])                     # a type you set is used: a new ID under the new code
    assert _ids(db)["Mystery"] == "PD001"
    db.clear_user_type([h])                            # back to Unknown: a new number, UN001 is not given again
    assert _ids(db)["Mystery"] == "UN002"
    assert db.assign_ids() == 0                        # nothing changes when nothing changed
    saved = json.load(open(ids.json_path(str(root))))
    assert saved["ids"][h] == "UN002" and saved["last"]["UN"] == 2


def test_another_pc_keeps_the_same_ids(tmp_path):
    root = _library(tmp_path, ["Kick 1", "Kick 2", "Fat Bass"])
    dbp = str(tmp_path / "a.db")
    db = DB(dbp); db.set_setting("library_root", str(root)); db.con.close()
    Scanner(dbp, [(str(root), "library")]).run()
    db = DB(dbp)
    h = db.q(*search.build("Kick 1"))[0]["hash"]
    db.set_user_type([h], ["Percussion"])              # Kick 1 → PC001; KK001 stays used
    from patchmgr.library import layout
    layout.save_types(db, str(root))                   # as the window does after Set type…
    first = _ids(db)
    dbp2 = str(tmp_path / "b.db")                      # a new PC: a new database, the same library
    db2 = DB(dbp2); db2.set_setting("library_root", str(root)); db2.con.close()
    Scanner(dbp2, [(str(root), "library")]).run()
    db2 = DB(dbp2)
    assert _ids(db2) == first
    assert db2.one("SELECT last FROM pid_last WHERE code='KK'") == 2


def test_clearing_a_type_sticks(tmp_path):
    root = _library(tmp_path, ["Mystery"])
    dbp = str(tmp_path / "l.db")
    db = DB(dbp); db.set_setting("library_root", str(root)); db.con.close()
    Scanner(dbp, [(str(root), "library")]).run()
    db = DB(dbp)
    from patchmgr.library import layout
    h = db.q(*search.build("Mystery"))[0]["hash"]
    db.set_user_type([h], ["Pad"]); layout.save_types(db, str(root))
    db.clear_user_type([h]); layout.save_types(db, str(root))
    assert _ids(db)["Mystery"] == "UN002"


def test_index_for_studio_manager(tmp_path):
    """0.13: _Patch Manager\\index.json lists every patch with its ID, for Studio Manager's song cards."""
    from patchmgr.library import index
    root = _library(tmp_path, ["Kick 1", "Fat Bass"])
    dbp = str(tmp_path / "l.db")
    db = DB(dbp); db.set_setting("library_root", str(root)); db.con.close()
    Scanner(dbp, [(str(root), "library")]).run()
    db = DB(dbp)
    data = json.load(open(index.path(str(root)), encoding="utf-8"))
    assert data["format"] == "patch-manager-index" and data["schema"] == 1
    got = {p["id"]: (p["name"], p["synth"], p["type"]) for p in data["patches"]}
    assert got == {"KK001": ("Kick 1", "take5", "Kick"), "BS001": ("Fat Bass", "take5", "Bass")}
    h = data["patches"][0]["hash"]
    db.set_slots("take5", [{"bank": 15, "slot": 14, "place": "U16-15", "name": "Kick 1", "hash": h}])
    data = json.load(open(index.path(str(root)), encoding="utf-8"))
    row = next(p for p in data["patches"] if p["hash"] == h)
    assert row["slots"] == [{"bank": 15, "slot": 14, "place": "U16-15", "name": "Kick 1"}]
