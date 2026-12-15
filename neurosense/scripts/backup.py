"""
Back up and restore everything the app stores: one zip per backup.

    python scripts/backup.py                          # writes backups/neurosense-backup-<UTC time>.zip
    python scripts/backup.py --out D:/safe/place
    python scripts/backup.py --restore backups/neurosense-backup-20261126T101500Z.zip   # into an EMPTY store

What goes in:
  - PostgreSQL (DATABASE_URL set): every app table as CSV (COPY), with a manifest of row counts and applied migrations.
    Login sessions are left out on purpose: a restore must not bring old logins back to life.
  - Files (no DATABASE_URL): the data folder, without login sessions, voice cache or temporary files.
  - Both: the uploaded scan images.

A restore refuses a store that already holds patients unless --force is given, and runs in one transaction on
PostgreSQL, so it either completes or changes nothing.

The zip holds health data. Keep it encrypted and access-controlled (an encrypted disk or bucket), and delete old ones
under a retention rule. On Neon, point-in-time restore covers the database as well; this zip adds the scan images,
which live on the server's disk, and a portable copy.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import settings  # noqa: E402
import storage  # noqa: E402

FORMAT = 1
# Load order respects foreign keys (patients ↔ users is circular: handled in restore_pg). auth_sessions is never copied.
PG_TABLES = ["patients", "users", "scans", "sessions", "session_events", "rehab_logs", "audit_log"]
SERIAL_TABLES = ["session_events", "rehab_logs", "audit_log"]
JSON_SKIP_DIRS = {"voice_cache", "scans"}  # scans: images go in images/, records are picked up below
JSON_SKIP_FILES = {"auth/sessions.json"}


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _add_images(z: zipfile.ZipFile, images_dir: Path) -> int:
    n = 0
    if images_dir.is_dir():
        for p in sorted(images_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".dcm"}:
                z.write(p, f"images/{p.name}")
                n += 1
    return n


# ---- PostgreSQL -----------------------------------------------------------------------------------------------------
def backup_pg(store: storage.PgStore, images_dir: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"neurosense-backup-{_stamp()}.zip"
    counts: dict[str, int] = {}
    with store._conn() as conn, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for t in PG_TABLES:
            buf = io.BytesIO()
            with conn.cursor().copy(
                f'COPY (SELECT * FROM "{store.schema}"."{t}" ORDER BY 1) TO STDOUT WITH (FORMAT csv, HEADER true)'
            ) as cp:
                for chunk in cp:
                    buf.write(chunk)
            z.writestr(f"tables/{t}.csv", buf.getvalue())
            counts[t] = conn.execute(f'SELECT count(*) AS n FROM "{store.schema}"."{t}"').fetchone()["n"]
        migrations = [r["name"] for r in conn.execute(
            f'SELECT name FROM "{store.schema}".schema_migrations ORDER BY version').fetchall()]
        images = _add_images(z, images_dir)
        z.writestr("manifest.json", json.dumps({
            "format": FORMAT, "storage": "postgres", "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "app_version": settings.get("APP_VERSION") or "dev", "migrations": migrations, "rows": counts, "images": images,
        }, indent=2))
    return target


def restore_pg(zip_path: Path, store: storage.PgStore, images_dir: Path, force: bool = False) -> dict[str, int]:
    store.migrate()
    with zipfile.ZipFile(zip_path) as z:
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("storage") != "postgres":
            raise SystemExit("[restore] this backup was made from file storage; restore it with DATABASE_URL unset")
        q = lambda t: f'"{store.schema}"."{t}"'  # noqa: E731
        with store._conn() as conn, conn.transaction():
            applied = {r["name"] for r in conn.execute(f"SELECT name FROM {q('schema_migrations')}").fetchall()}
            missing = set(manifest["migrations"]) - applied
            if missing:
                raise SystemExit(f"[restore] the backup needs newer migrations than this code has: {sorted(missing)}")
            if conn.execute(f"SELECT count(*) AS n FROM {q('patients')}").fetchone()["n"] and not force:
                raise SystemExit("[restore] the target database already holds patients; use an empty one or --force")
            if force:
                conn.execute(f"TRUNCATE {q('patients')}, {q('users')}, {q('audit_log')} CASCADE")

            def load(table: str, target: str) -> None:
                data = z.read(f"tables/{table}.csv")
                header = next(csv.reader(io.StringIO(data.decode("utf-8").split("\n", 1)[0])))
                cols = ", ".join(f'"{c}"' for c in header)
                with conn.cursor().copy(f"COPY {target} ({cols}) FROM STDIN WITH (FORMAT csv, HEADER true)") as cp:
                    cp.write(data)

            # patients and users point at each other: patients first without their therapist, users, then the links
            conn.execute(f"CREATE TEMP TABLE restore_patients (LIKE {q('patients')}) ON COMMIT DROP")
            load("patients", "restore_patients")
            conn.execute("CREATE TEMP TABLE restore_links ON COMMIT DROP AS SELECT id, therapist_id FROM restore_patients")
            conn.execute("UPDATE restore_patients SET therapist_id = NULL")
            conn.execute(f"INSERT INTO {q('patients')} SELECT * FROM restore_patients")
            for t in PG_TABLES[1:]:
                load(t, q(t))
            conn.execute(f"UPDATE {q('patients')} p SET therapist_id = l.therapist_id FROM restore_links l WHERE p.id = l.id")
            for t in SERIAL_TABLES:
                conn.execute(
                    f"SELECT setval(pg_get_serial_sequence(%s, 'id'), (SELECT coalesce(max(id), 0) + 1 FROM {q(t)}), false)",
                    (f'"{store.schema}".{t}',),
                )
        images = _extract_images(z, images_dir)
    return {**manifest["rows"], "images": images}


# ---- files ----------------------------------------------------------------------------------------------------------
def backup_json(data_dir: Path, images_dir: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"neurosense-backup-{_stamp()}.zip"
    files = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(data_dir.rglob("*")):
            rel = p.relative_to(data_dir).as_posix()
            if not p.is_file() or p.name.endswith(".tmp") or rel in JSON_SKIP_FILES or rel.split("/")[0] in JSON_SKIP_DIRS:
                continue
            z.write(p, f"data/{rel}")
            files += 1
        scans = data_dir / "scans"
        for p in sorted(scans.glob("*.json")) if scans.is_dir() else []:
            z.write(p, f"data/scans/{p.name}")
            files += 1
        images = _add_images(z, images_dir)
        z.writestr("manifest.json", json.dumps({
            "format": FORMAT, "storage": "json", "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "app_version": settings.get("APP_VERSION") or "dev", "files": files, "images": images,
        }, indent=2))
    return target


def restore_json(zip_path: Path, data_dir: Path, images_dir: Path, force: bool = False) -> dict[str, int]:
    with zipfile.ZipFile(zip_path) as z:
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("storage") != "json":
            raise SystemExit("[restore] this backup was made from PostgreSQL; set DATABASE_URL to restore it")
        if storage.JsonStore(data_dir).list_patients() and not force:
            raise SystemExit("[restore] the data folder already holds patients; use an empty one or --force")
        root = data_dir.resolve()
        n = 0
        for name in z.namelist():
            if not name.startswith("data/") or name.endswith("/"):
                continue
            dest = (root / name[len("data/"):]).resolve()
            dest.relative_to(root)  # never write outside the data folder
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(name))
            n += 1
        images = _extract_images(z, images_dir)
    return {"files": n, "images": images}


def _extract_images(z: zipfile.ZipFile, images_dir: Path) -> int:
    images_dir.mkdir(parents=True, exist_ok=True)
    root = images_dir.resolve()
    n = 0
    for name in z.namelist():
        if name.startswith("images/") and not name.endswith("/"):
            dest = (root / Path(name).name).resolve()
            dest.relative_to(root)
            dest.write_bytes(z.read(name))
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Back up or restore NeuroSense data")
    ap.add_argument("--out", type=Path, default=settings.BASE_DIR / "backups", help="folder for new backups")
    ap.add_argument("--restore", type=Path, help="a backup zip to restore into an empty store")
    ap.add_argument("--force", action="store_true", help="restore even if the store already holds patients")
    args = ap.parse_args(argv)

    data_dir = settings.BASE_DIR / "data"
    images_dir = data_dir / "scans"
    store = storage.make_store()
    if args.restore:
        if isinstance(store, storage.PgStore):
            out = restore_pg(args.restore, store, images_dir, args.force)
        else:
            out = restore_json(args.restore, data_dir, images_dir, args.force)
        print(f"[restore] done: {out}")
        return 0
    path = backup_pg(store, images_dir, args.out) if isinstance(store, storage.PgStore) else backup_json(data_dir, images_dir, args.out)
    print(f"[backup] wrote {path} ({path.stat().st_size // 1024} KB). It holds health data: store it encrypted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
