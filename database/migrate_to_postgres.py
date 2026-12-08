"""Copy every table of the SQLite database into PostgreSQL (one-time migration).

    python -m database.migrate_to_postgres --to "postgresql://user:pass@host:5432/db?sslmode=require"
    python -m database.migrate_to_postgres --from data/fic_control_tower.db --to "$FIC_DATABASE_URL" --dry-run

What it does
  1. Reads the SQLite file (default: config.DB_PATH). The SQLite file is opened read-only and never changed.
  2. Creates the schema in PostgreSQL (generated from database/schema.sql).
  3. Refuses to continue if any PostgreSQL table already holds rows (no merge, no overwrite)
     unless --replace is given, which empties those tables first.
  4. Copies all rows in foreign-key order inside ONE transaction, keeping ids, is_demo flags and timestamps.
  5. Moves every id sequence past the highest copied id.
  6. Verifies: row count per table and a checksum of every numeric column must match. Any mismatch -> rollback.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from pathlib import Path

import config
from database import db, pg
from database.export_data import ORDER


def _sqlite_rows(path: Path, table: str):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        cur = con.execute(f"SELECT * FROM {table}")
        cols = [d[0] for d in cur.description]
        return cols, cur.fetchall()
    finally:
        con.close()


def _sqlite_tables(path: Path) -> set[str]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")} - {"sqlite_sequence"}
    finally:
        con.close()


def _checksum(rows, cols):
    """Per numeric column: (count of non-null, rounded sum) - compared between the two databases."""
    out = {}
    for i, c in enumerate(cols):
        vals = [r[i] for r in rows if isinstance(r[i], (int, float)) and not isinstance(r[i], bool)]
        if vals:
            out[c] = (len(vals), round(math.fsum(vals), 6))
    return out


def migrate(sqlite_path: Path, url: str, replace: bool = False, dry_run: bool = False, log=print) -> dict:
    sqlite_path = Path(sqlite_path)
    if not sqlite_path.exists():
        raise SystemExit(f"SQLite 파일이 없습니다: {sqlite_path}")
    if not dry_run and not pg.is_url(url):
        raise SystemExit("PostgreSQL 주소는 postgresql:// 로 시작해야 합니다.")
    src_tables = _sqlite_tables(sqlite_path)
    unknown = src_tables - set(ORDER)
    if unknown:
        raise SystemExit(f"이전 순서(ORDER)에 없는 테이블: {sorted(unknown)}")

    # a table missing from an older SQLite file is simply empty
    data = {t: (_sqlite_rows(sqlite_path, t) if t in src_tables else ([], [])) for t in ORDER}
    report = {t: len(rows) for t, (_, rows) in data.items()}
    log(f"원본 SQLite: {sqlite_path}  ({sum(report.values())} rows, {len(ORDER)} tables)")
    if dry_run:
        for t in ORDER:
            log(f"  {t:26s} {report[t]:>6}")
        log("dry-run: PostgreSQL 에는 아무것도 쓰지 않았습니다.")
        return report

    db.init_db(url)                    # create tables + default lookups
    raw = pg.raw_connect(url)
    try:
        conn = pg.Connection(raw)
        occupied = {}
        for t in ORDER:
            n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            if n:
                occupied[t] = n
        # init_db seeds the 4 lookup tables; identical defaults are not "user data"
        lookups = {"industries", "facility_types", "cost_categories", "equipment_types"}
        blocking = {t: n for t, n in occupied.items() if t not in lookups}
        if blocking and not replace:
            raw.rollback()
            raise SystemExit("PostgreSQL 에 이미 데이터가 있습니다 (덮어쓰지 않음): "
                             + ", ".join(f"{t}={n}" for t, n in blocking.items())
                             + "\n  비우고 다시 옮기려면 --replace 를 붙이세요.")
        for t in reversed(ORDER):
            conn.execute(f"DELETE FROM {t}")
        for t in ORDER:
            cols, rows = data[t]
            if rows:
                ph = ",".join(["%s"] * len(cols))
                with raw.cursor() as cur:
                    cur.executemany(f"INSERT INTO {t}({','.join(cols)}) VALUES ({ph})", [list(r) for r in rows])
            if "id" in cols:
                pg.reset_identity(conn, t)
        # verify before commit
        problems = []
        for t in ORDER:
            cols, rows = data[t]
            with raw.cursor() as cur:
                cur.execute(f"SELECT {','.join(cols)} FROM {t}")
                got = cur.fetchall()
            if len(got) != len(rows):
                problems.append(f"{t}: rows {len(rows)} -> {len(got)}")
            elif _checksum(rows, cols) != _checksum(got, cols):
                problems.append(f"{t}: 숫자 합계 불일치")
        if problems:
            raw.rollback()
            raise SystemExit("검증 실패 - 롤백했습니다:\n  " + "\n  ".join(problems))
        raw.commit()
    finally:
        raw.close()
    for t in ORDER:
        log(f"  {t:26s} {report[t]:>6}  OK")
    log(f"완료: {sum(report.values())} rows 이전, 행 수·숫자 합계 검증 통과.")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="SQLite -> PostgreSQL 데이터 이전")
    ap.add_argument("--from", dest="src", default=str(config.DB_PATH), help="SQLite 파일 (기본: data/fic_control_tower.db)")
    ap.add_argument("--to", dest="url", default=config.DATABASE_URL, help="PostgreSQL 주소 (기본: FIC_DATABASE_URL)")
    ap.add_argument("--replace", action="store_true", help="PostgreSQL 테이블을 비우고 다시 이전")
    ap.add_argument("--dry-run", action="store_true", help="읽기만 하고 건수만 출력")
    a = ap.parse_args(argv)
    if not a.url and not a.dry_run:
        ap.error("--to 또는 환경변수 FIC_DATABASE_URL 이 필요합니다.")
    migrate(Path(a.src), a.url, replace=a.replace, dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
