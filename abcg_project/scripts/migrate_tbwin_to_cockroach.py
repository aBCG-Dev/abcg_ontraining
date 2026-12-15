"""
Stream the TB-WIN lookup tables from a local PostgreSQL database into CockroachDB Cloud
in resumable, fixed-size CSV batches and apply search indexes afterwards.

Usage (PowerShell):
  $env:SOURCE_DSN="postgresql://postgres:LOCAL_PASS@127.0.0.1:5432/tbwin_db"
  $env:TARGET_DSN="postgresql://abcg:COCKROACH_PASS@<host>.cockroachlabs.cloud:26257/defaultdb?sslmode=verify-full"
  python abcg_project/scripts/migrate_tbwin_to_cockroach.py
"""

import argparse
import csv
import io
import os
import sys
import time
from pathlib import Path

import psycopg2

SCRIPT_DIR = Path(__file__).resolve().parent
SCHEMA_SQL = SCRIPT_DIR / "tbwin_cockroach_schema.sql"
INDEX_SQL = SCRIPT_DIR / "tbwin_cockroach_indexes.sql"

TABLES = [
    (
        "m_cold_chain_point",
        [
            "cold_chain_id", "cold_chain_name", "cold_chain_category", "cold_chain_level",
            "cold_chain_type", "material_id", "state_id", "district_id", "block_id",
            "address", "pincode", "latitude", "longitude", "date_created", "date_modified",
            "fc_lg_code", "fc_nhrr_code", "no_of_vaccin_available", "created_by", "updated_by",
            "cold_chain_is_active", "site_id", "fac_source", "state_code", "district_code",
            "block_code", "ccp_type", "ccp_sub_type", "licence_type_id", "national_pmjay_id",
            "nin_number", "is_delivery_point", "ccp_category_id", "ulb_id", "subdistrict_id",
            "subdistrict_code", "is_sc_access", "ward_id", "abdm_facility_id", "hprid",
            "hospital_id", "hprid_external", "evin_store_id", "additional_block_id",
            "additional_ulb_id", "evin_store_name", "uniqueid",
        ],
    ),
    (
        "tbwin_beneficiary_registration_prod_latest",
        [
            "beneficiary_id", "exceeded_attempts", "district_id", "vaccination_doses_due",
            "added_from", "ben_mobile_number", "dose_scheduled", "ben_gender",
            "beneficiary_gender", "date", "appointment_status", "photo_id_url",
            "registration_mode", "dob", "offline_mode", "state_id", "age", "benefit_id",
            "approved_by", "beneficiary_type_category_id", "pincode", "vaccination_status",
            "beneficiary_type_name", "ben_status", "vaccination_notdone_reason", "address",
            "date_created", "comorbidity_ind", "ben_yob", "session_allocated_flag",
            "beneficiary_type_category_name", "beneficiary_type_name_other", "date_modified",
            "user_id", "ben_mob", "last_name", "platform", "facility_id", "verifiedusing",
            "first_name", "month", "year", "ben_dob", "beneficiary_reference_id",
            "ben_type_id", "site_id",
        ],
    ),
    (
        "tbwin_vaccination_prod",
        [
            "uip_vaccination_id", "beneficiary_reference_id", "batch_number", "district_id",
            "is_vaccinated", "dose", "material_id", "bcg_vaccination_taken_at_birth",
            "date_created", "vaccinator_id", "manufacturer_id", "vaccination_date",
            "session_id", "village_name", "session_type_id", "vaccinator_name",
            "manufacturer_name", "state_id", "session_site_id", "village_id", "material_name",
        ],
    ),
]


def _quote_col(name: str) -> str:
    return f'"{name}"'


def _split_defaultdb_dsn(dsn: str):
    import urllib.parse
    parsed = urllib.parse.urlsplit(dsn)
    return parsed._replace(path="/defaultdb").geturl(), parsed.path.lstrip("/")


def _ensure_target_db(target_dsn: str):
    try:
        return psycopg2.connect(target_dsn)
    except psycopg2.OperationalError as exc:
        if "does not exist" not in str(exc).lower():
            raise
        default_dsn, db_name = _split_defaultdb_dsn(target_dsn)
        if not db_name:
            raise
        admin_conn = psycopg2.connect(default_dsn)
        admin_conn.autocommit = True
        try:
            with admin_conn.cursor() as cur:
                safe_db = db_name.replace('"', '""')
                cur.execute(f'CREATE DATABASE IF NOT EXISTS "{safe_db}"')
            print(f'[OK] Created target database "{db_name}"')
        finally:
            admin_conn.close()
        return psycopg2.connect(target_dsn)


def _run_sql_file(conn, sql_path: Path, label: str):
    sql_text = sql_path.read_text(encoding="utf-8")
    statements = []
    for chunk in sql_text.split(";"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        cleaned = "\n".join(lines).strip()
        if cleaned:
            statements.append(cleaned)
    with conn.cursor() as cur:
        for stmt in statements:
            cur.execute(stmt)
    conn.commit()
    print(f"[OK] Applied {label} ({len(statements)} statements)")


def _copy_batch(dst_conn_box, target_dsn: str, table: str, cols: list[str], rows: list[tuple]):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    payload = buf.getvalue()
    col_sql = ", ".join(_quote_col(c) for c in cols)
    copy_sql = f"COPY {table} ({col_sql}) FROM STDIN WITH (FORMAT csv, NULL '')"

    last_err = None
    for attempt in range(1, 4):
        try:
            conn = dst_conn_box[0]
            if conn is None or conn.closed:
                conn = psycopg2.connect(target_dsn)
                dst_conn_box[0] = conn
            with conn.cursor() as cur:
                cur.copy_expert(copy_sql, io.StringIO(payload))
            conn.commit()
            return
        except Exception as exc:
            last_err = exc
            print(f"  [WARN] {table} batch retry {attempt}/3 after error: {exc}", flush=True)
            try:
                if dst_conn_box[0] is not None:
                    dst_conn_box[0].close()
            except Exception:
                pass
            dst_conn_box[0] = None
            time.sleep(2 * attempt)
    raise last_err


def stream_table(src_conn, dst_conn_box, target_dsn: str, table: str, cols: list[str], batch_size: int, resume: bool = False):
    with dst_conn_box[0].cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        existing_cnt = cur.fetchone()[0]
    skip_rows = 0
    if existing_cnt > 0:
        if resume:
            skip_rows = existing_cnt
            print(f"[RESUME] {table} has {existing_cnt:,} rows; fast-forwarding source cursor past {skip_rows:,} rows...")
        else:
            print(f"[SKIP] {table} already has {existing_cnt:,} rows in target (pass --resume to continue partial upload).")
            return

    col_sql = ", ".join(_quote_col(c) for c in cols)
    t0 = time.time()
    loaded = 0
    seen = 0

    src_cur = src_conn.cursor(name=f"stream_{table}")
    src_cur.itersize = batch_size
    src_cur.execute(f"SELECT {col_sql} FROM {table}")

    try:
        while True:
            rows = src_cur.fetchmany(batch_size)
            if not rows:
                break
            seen += len(rows)
            if seen <= skip_rows:
                continue
            if seen - len(rows) < skip_rows:
                rows = rows[skip_rows - (seen - len(rows)):]
            _copy_batch(dst_conn_box, target_dsn, table, cols, rows)
            loaded += len(rows)
            elapsed = max(0.1, time.time() - t0)
            rate = loaded / elapsed
            print(f"  [{table}] loaded={loaded:,} rows ({rate:,.0f} rows/sec)", flush=True)
    finally:
        src_cur.close()

    print(f"[DONE] {table}: {loaded:,} rows streamed in {time.time() - t0:.1f}s")


EXPECTED_INDEXES = {
    "idx_tbwin_reg_ben_ref_id",
    "idx_tbwin_reg_ben_id",
    "idx_tbwin_reg_mobile",
    "idx_tbwin_reg_pincode",
    "idx_tbwin_reg_lower_name",
    "idx_tbwin_reg_pincode_lower_first",
    "idx_tbwin_vacc_ben_ref_id",
    "idx_m_cold_chain_site_id",
}


def verify_target(conn):
    print("\n=== CockroachDB Row Counts ===")
    with conn.cursor() as cur:
        for table_name, _ in TABLES:
            cur.execute(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_name = %s)",
                (table_name,),
            )
            exists = cur.fetchone()[0]
            if not exists:
                print(f"  [MISSING TABLE] {table_name}")
                continue
            cur.execute(f"SELECT COUNT(*) FROM {table_name}")
            cnt = cur.fetchone()[0]
            print(f"  {table_name}: {cnt:,} rows")

        print("\n=== CockroachDB Indexes ===")
        cur.execute(
            "SELECT tablename, indexname FROM pg_indexes "
            "WHERE schemaname = 'public' "
            "AND tablename IN ('m_cold_chain_point', 'tbwin_beneficiary_registration_prod_latest', 'tbwin_vaccination_prod') "
            "ORDER BY tablename, indexname"
        )
        found = set()
        for tbl, idx in cur.fetchall():
            found.add(idx)
            print(f"  {tbl}: {idx}")

        missing = sorted(EXPECTED_INDEXES - found)
        if missing:
            print("\n  [MISSING INDEXES]:", ", ".join(missing))
            print("  Run with --indexes-only to create missing indexes.")
        else:
            print("\n  [OK] All 8 required CockroachDB lookup indexes are present!")


def main():
    parser = argparse.ArgumentParser(description="Migrate TB-WIN lookup tables from local PostgreSQL to CockroachDB.")
    parser.add_argument("--source-dsn", default=os.environ.get("SOURCE_DSN", ""))
    parser.add_argument("--target-dsn", default=os.environ.get("TARGET_DSN", ""))
    parser.add_argument("--batch-size", type=int, default=50000)
    parser.add_argument("--tables", nargs="*", help="Subset of table names to migrate")
    parser.add_argument("--resume", action="store_true", help="Resume partially loaded tables from existing row count")
    parser.add_argument("--skip-indexes", action="store_true")
    parser.add_argument("--indexes-only", action="store_true")
    parser.add_argument("--verify", action="store_true", help="Check target row counts and indexes only")
    args = parser.parse_args()

    if not args.target_dsn:
        print("ERROR: --target-dsn or TARGET_DSN env var is required.", file=sys.stderr)
        sys.exit(1)

    dst_conn_box = [_ensure_target_db(args.target_dsn)]
    try:
        if args.verify:
            verify_target(dst_conn_box[0])
            return

        _run_sql_file(dst_conn_box[0], SCHEMA_SQL, "schema")
        if args.indexes_only:
            _run_sql_file(dst_conn_box[0], INDEX_SQL, "indexes")
            return

        if not args.source_dsn:
            print("ERROR: --source-dsn or SOURCE_DSN env var is required to stream data.", file=sys.stderr)
            sys.exit(1)

        src_conn = psycopg2.connect(args.source_dsn)
        try:
            selected = set(args.tables) if args.tables else {t[0] for t in TABLES}
            for table_name, cols in TABLES:
                if table_name in selected:
                    stream_table(src_conn, dst_conn_box, args.target_dsn, table_name, cols, batch_size=args.batch_size, resume=args.resume)
        finally:
            src_conn.close()

        if not args.skip_indexes:
            if dst_conn_box[0] is None or dst_conn_box[0].closed:
                dst_conn_box[0] = psycopg2.connect(args.target_dsn)
            print("[INFO] Building CockroachDB lookup indexes (may take several minutes for 2.43 crore rows)...")
            _run_sql_file(dst_conn_box[0], INDEX_SQL, "indexes")
    finally:
        if dst_conn_box[0] is not None:
            dst_conn_box[0].close()


if __name__ == "__main__":
    main()
