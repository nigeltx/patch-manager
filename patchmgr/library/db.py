"""The library database (spec 8.4). One SQLite file on the PC; it can always be rebuilt by rescanning,
except for what you add yourself (ratings, tags, notes, crates), which is keyed by the sound's hash and so
survives a rescan or a pack being moved."""
from __future__ import annotations

import os
import sqlite3
import time

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS source (
    id INTEGER PRIMARY KEY, root TEXT NOT NULL, synth TEXT, type TEXT NOT NULL, pack TEXT,
    last_scan REAL, UNIQUE(root, synth, type, pack));
CREATE TABLE IF NOT EXISTS source_file (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id) ON DELETE CASCADE,
    path TEXT NOT NULL UNIQUE, rel TEXT NOT NULL, size INTEGER, mtime REAL, status TEXT NOT NULL, problem TEXT);
CREATE TABLE IF NOT EXISTS patch (
    id INTEGER PRIMARY KEY, synth TEXT NOT NULL, name TEXT NOT NULL, hash TEXT NOT NULL UNIQUE,
    data BLOB NOT NULL, fmt TEXT, kind TEXT NOT NULL DEFAULT 'sound', first_seen REAL);
CREATE TABLE IF NOT EXISTS patch_origin (
    patch_id INTEGER NOT NULL REFERENCES patch(id) ON DELETE CASCADE,
    file_id INTEGER NOT NULL REFERENCES source_file(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL, name TEXT, bank INTEGER, slot INTEGER, PRIMARY KEY(file_id, idx));
CREATE INDEX IF NOT EXISTS origin_patch ON patch_origin(patch_id);
CREATE TABLE IF NOT EXISTS tag (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, grp TEXT);
CREATE TABLE IF NOT EXISTS patch_tag (
    hash TEXT NOT NULL, tag_id INTEGER NOT NULL REFERENCES tag(id) ON DELETE CASCADE,
    origin TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(hash, tag_id));
CREATE TABLE IF NOT EXISTS meta (
    hash TEXT PRIMARY KEY, rating INTEGER, notes TEXT, last_heard REAL, times_heard INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS crate (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, query TEXT);
CREATE TABLE IF NOT EXISTS crate_patch (
    crate_id INTEGER NOT NULL REFERENCES crate(id) ON DELETE CASCADE, hash TEXT NOT NULL, pos INTEGER,
    PRIMARY KEY(crate_id, hash));
CREATE TABLE IF NOT EXISTS preview (
    hash TEXT NOT NULL, path TEXT NOT NULL, kind TEXT NOT NULL, PRIMARY KEY(hash, path));
CREATE TABLE IF NOT EXISTS slot_state (synth TEXT, bank INTEGER, slot INTEGER, hash TEXT, read_at REAL,
    PRIMARY KEY(synth, bank, slot));
CREATE TABLE IF NOT EXISTS journal (op_id INTEGER PRIMARY KEY, time REAL, synth TEXT, bank INTEGER, slot INTEGER,
    before_hash TEXT, after_hash TEXT, backup_path TEXT, step TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS setting (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS type_guess (hash TEXT PRIMARY KEY, types TEXT, why TEXT, rules INTEGER);
CREATE TABLE IF NOT EXISTS type_user (hash TEXT PRIMARY KEY, types TEXT);
-- patch IDs (ids.py): one per sound; pid_last keeps the highest number ever given per type code
CREATE TABLE IF NOT EXISTS pid (hash TEXT PRIMARY KEY, code TEXT NOT NULL, num INTEGER NOT NULL, UNIQUE(code, num));
CREATE TABLE IF NOT EXISTS pid_last (code TEXT PRIMARY KEY, last INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS patch_file (path TEXT PRIMARY KEY, synth TEXT NOT NULL, hash TEXT NOT NULL,
    folder TEXT, size INTEGER, mtime REAL, written_at REAL);
CREATE TABLE IF NOT EXISTS dup_aside (hash TEXT NOT NULL, rel TEXT NOT NULL, idx INTEGER NOT NULL,
    PRIMARY KEY(hash, rel, idx));
DROP VIEW IF EXISTS live_origin;
CREATE VIEW live_origin AS
    SELECT po.* FROM patch_origin po JOIN patch p ON p.id=po.patch_id JOIN source_file sf ON sf.id=po.file_id
    WHERE NOT EXISTS(SELECT 1 FROM dup_aside da WHERE da.hash=p.hash AND da.rel=sf.rel AND da.idx=po.idx)
       OR NOT EXISTS(SELECT 1 FROM patch_origin k JOIN source_file ksf ON ksf.id=k.file_id
                     WHERE k.patch_id=po.patch_id AND NOT EXISTS(SELECT 1 FROM dup_aside d2
                         WHERE d2.hash=p.hash AND d2.rel=ksf.rel AND d2.idx=k.idx));
CREATE TABLE IF NOT EXISTS synth_init (id INTEGER PRIMARY KEY, synth TEXT NOT NULL, model TEXT, firmware TEXT,
    run_at REAL, slots_read INTEGER, marked_factory INTEGER, backup TEXT);
"""

# Columns added after the first release; added to an existing library.db when it is opened.
MIGRATIONS = {
    "patch": [("factory", "TEXT"), ("blank", "INTEGER NOT NULL DEFAULT 0")],
    "slot_state": [("place", "TEXT"), ("name", "TEXT"), ("how", "TEXT"), ("info", "TEXT")],
    "source_file": [("sha1", "TEXT"), ("state", "TEXT NOT NULL DEFAULT 'ok'"), ("new_sha1", "TEXT")],
}

# Banks that hold factory presets, as the synth's panel numbers them (spec 4.7, 5.5). Take 5: U = user, F = factory.
FACTORY_BANKS_DEFAULT = {"take5": "F1-F16", "sub37": "1-9", "syntakt": "A-G", "deluge": ""}

# A patch is factory when Initialize marked it, or when it is in a Factory folder in Sources. A blank sound counts only
# by the second route: the Take 5's Basic Program kept in Sources › Factory › Init program is a factory patch
# (Nigel, 27 Nov 2026), while blank fills found in a read never are.
FACTORY_SQL = ("(COALESCE(p.factory, '') != 'no' AND ((p.blank = 0 AND p.factory = 'read') OR EXISTS("
               "SELECT 1 FROM live_origin po JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
               "WHERE po.patch_id=p.id AND s.type='factory')))")

STARTER_TAGS = {
    "role": ["bass", "lead", "pad", "pluck", "keys", "seq", "fx", "drum"],
    "style": ["psytrance", "psychill", "psybient", "techno", "trance", "ambient"],
    "character": ["dark", "bright", "warm", "wide", "dry", "evolving"],
}


def default_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, "PatchManager")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "library.db")


class DB:
    def __init__(self, path: str | None = None):
        self.path = path or default_path()
        self.con = sqlite3.connect(self.path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        for table, cols in MIGRATIONS.items():
            have = {r[1] for r in self.con.execute(f"PRAGMA table_info({table})")}
            for name, decl in cols:
                if name not in have:
                    self.con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        for grp, names in STARTER_TAGS.items():
            for n in names:
                self.con.execute("INSERT OR IGNORE INTO tag(name, grp) VALUES(?, ?)", (n, grp))
        self.con.commit()
        self._migrate_identity()

    # ---------------------------------------------------------------- identity changes (spec 4.3)
    HASH_TABLES = [("meta", "hash"), ("patch_tag", "hash"), ("crate_patch", "hash"), ("preview", "hash"),
                   ("slot_state", "hash"), ("type_guess", "hash"), ("type_user", "hash"), ("pid", "hash"), ("patch_file", "hash"),
                   ("journal", "before_hash"), ("journal", "after_hash")]

    def _migrate_identity(self):
        """0.7.1: a Syntakt sound's identity leaves out the pool slot it was saved from and includes its name.
        Every Syntakt sound is re-identified from its stored data; ratings, tags, crates, types and green rows follow
        it, and sounds that turn out to be the same are merged."""
        if self.setting("identity_syntakt", "1") == "2":
            return
        from .formats import FormatError, read_elektron
        rows = self.q("SELECT id, hash, data FROM patch WHERE synth='syntakt' AND kind='sound'")
        for r in rows:
            try:
                new = read_elektron(bytes(r["data"]), "x.stsnd")[0].sound_hash
            except (FormatError, IndexError):
                continue
            if new == r["hash"]:
                continue
            keep = self.one("SELECT id FROM patch WHERE hash=?", (new,))
            if keep is None:
                self.con.execute("UPDATE patch SET hash=? WHERE id=?", (new, r["id"]))
            else:                                   # the same sound under another slot: merge into it
                self.con.execute("UPDATE OR IGNORE patch_origin SET patch_id=? WHERE patch_id=?", (keep, r["id"]))
                self.con.execute("DELETE FROM patch WHERE id=?", (r["id"],))
            for table, col in self.HASH_TABLES:
                self.con.execute(f"UPDATE OR IGNORE {table} SET {col}=? WHERE {col}=?", (new, r["hash"]))
                if table != "journal":
                    self.con.execute(f"DELETE FROM {table} WHERE {col}=?", (r["hash"],))
        self.con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES('identity_syntakt', '2')")
        self.con.commit()

    # ---------------------------------------------------------------- generic
    def q(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        r = self.con.execute(sql, args).fetchone()
        return r[0] if r else None

    def setting(self, key, default=None):
        v = self.one("SELECT value FROM setting WHERE key=?", (key,))
        return default if v is None else v

    def set_setting(self, key, value):
        self.con.execute("INSERT OR REPLACE INTO setting VALUES(?, ?)", (key, str(value)))
        self.con.commit()

    # ---------------------------------------------------------------- tags
    def tag_id(self, name, grp=None):
        name = name.strip().lower()
        self.con.execute("INSERT OR IGNORE INTO tag(name, grp) VALUES(?, ?)", (name, grp))
        return self.one("SELECT id FROM tag WHERE name=?", (name,))

    def tags_for(self, h):
        return self.q("SELECT t.name, t.grp, pt.origin, pt.confirmed FROM patch_tag pt JOIN tag t ON t.id=pt.tag_id "
                      "WHERE pt.hash=? ORDER BY pt.confirmed DESC, t.name", (h,))

    def set_tag(self, h, name, on=True):
        tid = self.tag_id(name)
        if on:
            self.con.execute("INSERT INTO patch_tag(hash, tag_id, origin, confirmed) VALUES(?, ?, 'you', 1) "
                             "ON CONFLICT(hash, tag_id) DO UPDATE SET confirmed=1", (h, tid))
        else:
            self.con.execute("DELETE FROM patch_tag WHERE hash=? AND tag_id=?", (h, tid))
        self.con.commit()

    def suggest_tag(self, h, name, origin):
        tid = self.tag_id(name)
        self.con.execute("INSERT OR IGNORE INTO patch_tag(hash, tag_id, origin, confirmed) VALUES(?, ?, ?, 0)",
                         (h, tid, origin))

    def all_tags(self):
        return self.q("SELECT t.name, t.grp, COUNT(pt.hash) n FROM tag t LEFT JOIN patch_tag pt ON pt.tag_id=t.id "
                      "GROUP BY t.id ORDER BY t.grp IS NULL, t.grp, t.name")

    # ---------------------------------------------------------------- meta
    def meta(self, h):
        r = self.q("SELECT rating, notes, last_heard, times_heard FROM meta WHERE hash=?", (h,))
        return r[0] if r else None

    def set_rating(self, h, stars):
        self.con.execute("INSERT INTO meta(hash, rating) VALUES(?, ?) ON CONFLICT(hash) DO UPDATE SET rating=excluded.rating",
                         (h, stars or None))
        self.con.commit()

    def set_notes(self, h, text):
        self.con.execute("INSERT INTO meta(hash, notes) VALUES(?, ?) ON CONFLICT(hash) DO UPDATE SET notes=excluded.notes",
                         (h, text))
        self.con.commit()

    def mark_heard(self, h):
        self.con.execute("INSERT INTO meta(hash, last_heard, times_heard) VALUES(?, ?, 1) ON CONFLICT(hash) DO UPDATE "
                         "SET last_heard=excluded.last_heard, times_heard=COALESCE(times_heard, 0)+1", (h, time.time()))
        self.con.commit()

    # ---------------------------------------------------------------- crates
    def crates(self):
        return self.q("SELECT c.id, c.name, c.query, COUNT(cp.hash) n FROM crate c LEFT JOIN crate_patch cp "
                      "ON cp.crate_id=c.id GROUP BY c.id ORDER BY c.query IS NOT NULL, c.name COLLATE NOCASE")

    def new_crate(self, name, query=None):
        self.con.execute("INSERT INTO crate(name, query) VALUES(?, ?)", (name.strip(), query))
        self.con.commit()
        return self.one("SELECT id FROM crate WHERE name=?", (name.strip(),))

    def delete_crate(self, cid):
        self.con.execute("DELETE FROM crate WHERE id=?", (cid,))
        self.con.commit()

    def rename_crate(self, cid, name):
        self.con.execute("UPDATE crate SET name=? WHERE id=?", (name.strip(), cid))
        self.con.commit()

    def crate_add(self, cid, hashes):
        pos = self.one("SELECT COALESCE(MAX(pos), 0) FROM crate_patch WHERE crate_id=?", (cid,)) or 0
        for h in hashes:
            pos += 1
            self.con.execute("INSERT OR IGNORE INTO crate_patch VALUES(?, ?, ?)", (cid, h, pos))
        self.con.commit()

    def crate_remove(self, cid, hashes):
        self.con.executemany("DELETE FROM crate_patch WHERE crate_id=? AND hash=?", [(cid, h) for h in hashes])
        self.con.commit()

    def crates_of(self, h):
        return [r[0] for r in self.q("SELECT c.name FROM crate_patch cp JOIN crate c ON c.id=cp.crate_id "
                                     "WHERE cp.hash=? ORDER BY c.name", (h,))]

    # ---------------------------------------------------------------- patches
    def origins(self, patch_id):
        return self.q("SELECT sf.path, sf.rel, s.type, s.pack, s.root, po.idx, po.bank, po.slot, po.name "
                      "FROM patch_origin po JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
                      "WHERE po.patch_id=? ORDER BY s.type, sf.rel, po.idx", (patch_id,))

    def previews(self, h):
        return self.q("SELECT path, kind FROM preview WHERE hash=? ORDER BY kind", (h,))

    def problems(self):
        return self.q("SELECT sf.path, sf.rel, sf.problem, s.synth FROM source_file sf JOIN source s ON s.id=sf.source_id "
                      "WHERE sf.status='problem' ORDER BY sf.rel")

    # ---------------------------------------------------------------- what is on each synth (spec 4.8)
    def set_slots(self, synth, rows, how="read", replace_all=False, when=None):
        """rows: dicts with bank, slot, place, name, hash, info. replace_all forgets slots not in rows (a full read)."""
        when = when or time.time()
        if replace_all:
            self.con.execute("DELETE FROM slot_state WHERE synth=?", (synth,))
        self.con.executemany(
            "INSERT OR REPLACE INTO slot_state(synth, bank, slot, hash, read_at, place, name, how, info) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            [(synth, r["bank"], r["slot"], r["hash"], when, r.get("place"), r.get("name"), how, r.get("info"))
             for r in rows])
        self.con.commit()
        from . import index
        index.write(self)                        # Studio Manager's copy of where each sound is (0.13)

    def clear_slots(self, synth, keys):
        self.con.executemany("DELETE FROM slot_state WHERE synth=? AND bank=? AND slot=?", [(synth, b, s) for b, s in keys])
        self.con.commit()

    def slot_rows(self, synth):
        return self.q("SELECT * FROM slot_state WHERE synth=? ORDER BY bank, slot", (synth,))

    def slots_of(self, h):
        return self.q("SELECT synth, bank, slot, place, name, read_at, how FROM slot_state WHERE hash=? "
                      "ORDER BY synth, bank, slot", (h,))

    # ---------------------------------------------------------------- factory presets (spec 4.7)
    def factory_banks(self, synth):
        v = self.setting(f"factory_banks_{synth}", FACTORY_BANKS_DEFAULT.get(synth, ""))
        if synth == "syntakt" and v == "A":          # the 0.4.0/0.4.1 default; Nigel's Syntakt has factory sounds in A-G
            v = FACTORY_BANKS_DEFAULT["syntakt"]
        return v

    def is_factory(self, patch_id):
        return bool(self.one(f"SELECT {FACTORY_SQL} FROM patch p WHERE p.id=?", (patch_id,)))

    def set_factory(self, hashes, value):
        """value: 'read' (Initialize marked it), 'no' (you unticked it), or None (back to the maker's-set rule)."""
        self.con.executemany("UPDATE patch SET factory=? WHERE hash=?", [(value, h) for h in hashes])
        self.con.commit()

    def set_blank(self, hashes):
        self.con.executemany("UPDATE patch SET blank=1 WHERE hash=?", [(h,) for h in hashes])
        self.con.commit()

    def maker_hashes(self, synth):
        return {r[0] for r in self.q(
            "SELECT DISTINCT p.hash FROM patch p JOIN live_origin po ON po.patch_id=p.id JOIN source_file sf "
            "ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE p.synth=? AND s.type='factory'", (synth,))}

    def maker_pack(self, h):
        return self.one("SELECT COALESCE(NULLIF(s.pack, ''), 'Factory') FROM patch p JOIN live_origin po ON po.patch_id=p.id "
                        "JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
                        "WHERE p.hash=? AND s.type='factory' LIMIT 1", (h,))

    def record_init(self, synth, model, firmware, slots_read, marked, backup):
        self.con.execute("INSERT INTO synth_init(synth, model, firmware, run_at, slots_read, marked_factory, backup) "
                         "VALUES(?,?,?,?,?,?,?)", (synth, model, firmware, time.time(), slots_read, marked, backup))
        self.con.commit()

    def last_init(self, synth):
        r = self.q("SELECT * FROM synth_init WHERE synth=? ORDER BY run_at DESC LIMIT 1", (synth,))
        return r[0] if r else None

    # ---------------------------------------------------------------- patch types (BY TYPE)
    def update_type_guesses(self, force=False):
        """Work out the type of every patch that has no guess yet (or whose guess used older rules)."""
        from . import ptypes
        todo = self.q("SELECT p.id, p.hash, p.name FROM patch p LEFT JOIN type_guess g ON g.hash=p.hash "
                      "WHERE p.kind='sound' AND (? OR g.hash IS NULL OR g.rules IS NOT ?)", (int(force), ptypes.RULES_VERSION))
        rows = []
        for r in todo:
            tags = [t["name"] for t in self.q("SELECT t.name FROM patch_tag pt JOIN tag t ON t.id=pt.tag_id "
                                              "WHERE pt.hash=? AND pt.origin='file'", (r["hash"],))]
            o = self.q("SELECT sf.rel, po.name FROM patch_origin po JOIN source_file sf ON sf.id=po.file_id "
                       "WHERE po.patch_id=? ORDER BY sf.rel LIMIT 1", (r["id"],))
            folders = o[0]["rel"].replace("\\", "/").split("/")[:-1] if o else []
            names = [r["name"]] + ([o[0]["name"]] if o and o[0]["name"] and o[0]["name"] != r["name"] else [])
            types, why = ptypes.guess(" ".join(names), tags, folders)
            rows.append((r["hash"], ptypes.pack(types), why, ptypes.RULES_VERSION))
        self.con.executemany("INSERT OR REPLACE INTO type_guess(hash, types, why, rules) VALUES(?,?,?,?)", rows)
        self.con.commit()
        self.assign_ids()
        return len(rows)

    def set_user_type(self, hashes, types):
        from . import ptypes
        self.con.executemany("INSERT OR REPLACE INTO type_user(hash, types) VALUES(?,?)",
                             [(h, ptypes.pack(types)) for h in hashes])
        self.con.commit()
        self.assign_ids()

    def clear_user_type(self, hashes):
        self.con.executemany("DELETE FROM type_user WHERE hash=?", [(h,) for h in hashes])
        self.con.commit()
        self.assign_ids()

    # ---------------------------------------------------------------- patch IDs (ids.py)
    def assign_ids(self, root=None) -> int:
        """Give every sound an ID, and a new one when its type code changed. IDs kept in the library's ids.json
        (another PC's) are taken first; numbers are never reused. Returns how many IDs were new or changed."""
        from . import ids, layout, ptypes
        root = root or self.setting("library_root")
        if root and os.path.isdir(root) and not getattr(self, "_types_loaded", False):
            layout.load_types(self, root)          # once: types you set on another PC first, so the codes agree
            self._types_loaded = True
        have = {r["hash"]: (r["code"], r["num"]) for r in self.q("SELECT * FROM pid")}
        last = {r["code"]: r["last"] for r in self.q("SELECT * FROM pid_last")}
        kept, kept_last = ids.read(root)
        for c, n in kept_last.items():
            last[c] = max(last.get(c, 0), n)
        taken = {v for v in have.values()}
        todo, changed = [], 0
        rows = self.q("SELECT p.hash, p.synth, p.name, COALESCE(tu.types, tg.types) AS types FROM patch p "
                      "LEFT JOIN type_guess tg ON tg.hash=p.hash LEFT JOIN type_user tu ON tu.hash=p.hash "
                      "WHERE p.kind='sound'")
        for r in rows:
            code = ids.code_for(ptypes.unpack(r["types"]))
            old = have.get(r["hash"])
            if old and old[0] == code:
                continue
            k = kept.get(r["hash"])
            if k and k[0] == code and k not in taken:                 # the ID another PC gave it
                self.con.execute("INSERT OR REPLACE INTO pid(hash, code, num) VALUES(?,?,?)", (r["hash"], code, k[1]))
                taken.add(k); last[code] = max(last.get(code, 0), k[1]); changed += 1
                continue
            todo.append((code, r["synth"], (r["name"] or "").lower(), r["hash"]))
        for c, n in taken:
            last[c] = max(last.get(c, 0), n)
        for code, _s, _n, h in sorted(todo):
            last[code] = last.get(code, 0) + 1
            self.con.execute("INSERT OR REPLACE INTO pid(hash, code, num) VALUES(?,?,?)", (h, code, last[code]))
        self.con.executemany("INSERT OR REPLACE INTO pid_last(code, last) VALUES(?,?)", list(last.items()))
        self.con.commit()
        changed += len(todo)
        if changed or (root and os.path.isdir(root) and not os.path.isfile(ids.json_path(root)) and have):
            ids.save(self, root)
        from . import index
        index.write(self, root)                  # Studio Manager reads the IDs from here (0.13)
        return changed

    def patch_id(self, h) -> str:
        """'KK001', or '' for a patch with no ID (projects, backups)."""
        from . import ids
        r = self.q("SELECT code, num FROM pid WHERE hash=?", (h,))
        return ids.fmt(r[0]["code"], r[0]["num"]) if r else ""

    # ---------------------------------------------------------------- sources changed or missing (spec 4.4)
    def source_alerts(self):
        """Files in Sources that changed or disappeared behind the app's back."""
        return self.q("SELECT sf.id, sf.path, sf.rel, sf.state, s.synth, s.type, s.pack, "
                      "(SELECT COUNT(*) FROM patch_origin po WHERE po.file_id=sf.id) n FROM source_file sf "
                      "JOIN source s ON s.id=sf.source_id WHERE sf.state IN ('changed','missing') ORDER BY sf.rel")

    def accept_change(self, file_id):
        """Use the new version of a changed file: its fingerprint becomes the new one and the next scan reads it."""
        self.con.execute("UPDATE source_file SET sha1=NULL, new_sha1=NULL, state='ok', mtime=0 WHERE id=? "
                         "AND state='changed'", (file_id,))
        self.con.commit()

    def accept_missing(self, file_id):
        """The file was meant to go: forget it (its sounds leave Patches at the next rebuild unless found elsewhere)."""
        path = self.one("SELECT path FROM source_file WHERE id=?", (file_id,))
        if path is None:
            return
        self.con.execute("DELETE FROM source_file WHERE id=? OR substr(path, 1, ?)=?", (file_id, len(path) + 2, path + "::"))
        self.con.execute("DELETE FROM source WHERE id NOT IN (SELECT DISTINCT source_id FROM source_file)")
        self.con.commit()

    def type_counts(self, synth=None):
        """{type: number of patches} for the BY TYPE section (sounds only; a patch with two types counts in both)."""
        from . import ptypes
        rows = self.q("SELECT COALESCE(u.types, g.types, ',Unknown,') t FROM patch p LEFT JOIN type_guess g ON g.hash=p.hash "
                      "LEFT JOIN type_user u ON u.hash=p.hash WHERE p.kind='sound'" + (" AND p.synth=?" if synth else ""),
                      (synth,) if synth else ())
        out = {}
        for r in rows:
            for t in ptypes.unpack(r["t"]) or [ptypes.UNKNOWN]:
                out[t] = out.get(t, 0) + 1
        out["Drums"] = sum(1 for r in rows if any(t in ptypes.DRUMS for t in ptypes.unpack(r["t"])))
        return out
