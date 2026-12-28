#!/usr/bin/env python3
"""
Office Linux server (bcg-server) sync bridge between:
  1. aBCG web application APIs (Vercel + Neon Postgres)
  2. Nikshay Azure SQL MI (Nikshay-Reporting)
  3. Optional local PostgreSQL mirror (abcg_nikshay on bcg-server)

All secrets and connection details MUST be supplied via environment variables
(or an optional untracked .env file passed with --env-file).

Environment variables:
  ABCG_BASE_URL          e.g. https://abcg-training.vercel.app
  NIKSHAY_SYNC_TOKEN     Shared Bearer token matching Django NIKSHAY_SYNC_TOKEN
  NIKSHAY_SQL_SERVER     e.g. sqlmi-nikshay-prod-db-01-paas.public.1729b29f3685.database.windows.net
  NIKSHAY_SQL_PORT       Default: 3342
  NIKSHAY_SQL_DB         Default: Nikshay-Reporting
  NIKSHAY_SQL_USER       SQL login user
  NIKSHAY_SQL_PASSWORD   SQL login password
  NIKSHAY_SQL_DRIVER     Optional ODBC driver name (auto-detects 18 or 17)
  NIKSHAY_REQUESTED_BY   Default: NIRD_ABCG_SYNC
  OFFICE_PG_DSN          Optional PostgreSQL DSN for local abcg_nikshay mirror

Usage examples:
  python3 nikshay_office_sync.py pull-results
  python3 nikshay_office_sync.py push-pending --limit 500
  python3 nikshay_office_sync.py sync-all
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import json
import logging
import os
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

LOG = logging.getLogger("nikshay_office_sync")


def load_env_file(env_path: str | None) -> None:
    """Load simple KEY=VALUE lines into os.environ without overriding existing vars."""
    if not env_path:
        return
    path = Path(env_path)
    if not path.is_file():
        raise FileNotFoundError(f"Env file not found: {env_path}")
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def json_safe(value: Any) -> Any:
    """Convert SQL / Python values to JSON-serializable primitives."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, decimal.Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dt.time):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    return str(value)


def normalize_episode_id(raw: Any) -> str:
    """Trim whitespace around an Episode / Nikshay ID."""
    return str(raw or "").strip()


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def http_json(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    """Perform an authenticated JSON HTTP call against aBCG sync APIs."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "aBCG-Nikshay-Office-Sync/1.0",
    }
    data_bytes = None
    if payload is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(url=url, data=data_bytes, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} calling {url}: {err_body}") from exc


def connect_nikshay_sql():
    """Open a pyodbc connection to Nikshay-Reporting Azure SQL MI."""
    try:
        import pyodbc  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "pyodbc is required on bcg-server. Install with: pip install pyodbc"
        ) from exc

    server = require_env("NIKSHAY_SQL_SERVER")
    port = os.environ.get("NIKSHAY_SQL_PORT", "3342").strip() or "3342"
    database = os.environ.get("NIKSHAY_SQL_DB", "Nikshay-Reporting").strip() or "Nikshay-Reporting"
    user = require_env("NIKSHAY_SQL_USER")
    password = require_env("NIKSHAY_SQL_PASSWORD")

    driver = os.environ.get("NIKSHAY_SQL_DRIVER", "").strip()
    if not driver:
        installed = pyodbc.drivers()
        for candidate in (
            "ODBC Driver 18 for SQL Server",
            "ODBC Driver 17 for SQL Server",
            "FreeTDS",
        ):
            if candidate in installed:
                driver = candidate
                break
        if not driver:
            raise RuntimeError(
                f"No supported SQL Server ODBC driver found. Installed drivers: {installed}"
            )

    conn_str = (
        f"DRIVER={{{driver}}};"
        f"SERVER=tcp:{server},{port};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
        "Connection Timeout=30;"
    )
    return pyodbc.connect(conn_str, autocommit=False)


def open_office_pg():
    """Open optional local PostgreSQL connection (abcg_nikshay) if OFFICE_PG_DSN is configured."""
    dsn = os.environ.get("OFFICE_PG_DSN", "").strip()
    if not dsn:
        return None

    for mod_name in ("psycopg", "psycopg2"):
        try:
            mod = __import__(mod_name)
            return mod.connect(dsn)
        except ImportError:
            continue

    LOG.warning("OFFICE_PG_DSN is set, but neither psycopg nor psycopg2 is installed; skipping PG mirror.")
    return None


def ensure_office_pg_schema(pg_conn) -> None:
    """Create local mirror tables in abcg_nikshay if they do not exist yet."""
    if pg_conn is None:
        return
    ddl = """
    CREATE TABLE IF NOT EXISTS office_nikshay_requests (
        episode_id VARCHAR(100) PRIMARY KEY,
        request_id BIGINT NULL,
        request_status VARCHAR(40) NOT NULL,
        requested_by VARCHAR(100) NULL,
        requested_on TIMESTAMPTZ NULL,
        processed_on TIMESTAMPTZ NULL,
        error_message TEXT NULL,
        pushed_from_abcg BOOLEAN NOT NULL DEFAULT FALSE,
        synced_to_abcg_at TIMESTAMPTZ NULL,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS office_nikshay_case_data (
        episode_id VARCHAR(100) PRIMARY KEY,
        destination_id BIGINT NULL,
        payload JSONB NOT NULL,
        history JSONB NOT NULL DEFAULT '[]'::jsonb,
        fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS office_nikshay_sync_runs (
        id BIGSERIAL PRIMARY KEY,
        direction VARCHAR(32) NOT NULL,
        host_name VARCHAR(120) NOT NULL,
        processed_count INTEGER NOT NULL DEFAULT 0,
        status VARCHAR(32) NOT NULL DEFAULT 'SUCCESS',
        notes TEXT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """
    with pg_conn.cursor() as cur:
        cur.execute(ddl)
    pg_conn.commit()


def mirror_requests_to_pg(pg_conn, request_rows: list[dict[str, Any]], synced_to_abcg: bool) -> None:
    if pg_conn is None or not request_rows:
        return
    sql = """
    INSERT INTO office_nikshay_requests (
        episode_id, request_id, request_status, requested_by,
        requested_on, processed_on, error_message, pushed_from_abcg,
        synced_to_abcg_at, updated_at
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
    ON CONFLICT (episode_id) DO UPDATE SET
        request_id = COALESCE(EXCLUDED.request_id, office_nikshay_requests.request_id),
        request_status = EXCLUDED.request_status,
        requested_by = COALESCE(EXCLUDED.requested_by, office_nikshay_requests.requested_by),
        requested_on = COALESCE(EXCLUDED.requested_on, office_nikshay_requests.requested_on),
        processed_on = COALESCE(EXCLUDED.processed_on, office_nikshay_requests.processed_on),
        error_message = EXCLUDED.error_message,
        pushed_from_abcg = office_nikshay_requests.pushed_from_abcg OR EXCLUDED.pushed_from_abcg,
        synced_to_abcg_at = COALESCE(EXCLUDED.synced_to_abcg_at, office_nikshay_requests.synced_to_abcg_at),
        updated_at = NOW();
    """
    synced_ts = dt.datetime.now(dt.timezone.utc).isoformat() if synced_to_abcg else None
    with pg_conn.cursor() as cur:
        for row in request_rows:
            cur.execute(
                sql,
                (
                    row["episode_id"],
                    row.get("request_id"),
                    row.get("request_status") or "PENDING",
                    row.get("requested_by"),
                    row.get("requested_on"),
                    row.get("processed_on"),
                    row.get("error_message"),
                    bool(row.get("pushed_from_abcg", False)),
                    synced_ts,
                ),
            )
    pg_conn.commit()


def mirror_case_data_to_pg(pg_conn, items: list[dict[str, Any]]) -> None:
    if pg_conn is None or not items:
        return
    sql = """
    INSERT INTO office_nikshay_case_data (episode_id, destination_id, payload, history, fetched_at)
    VALUES (%s, %s, %s::jsonb, %s::jsonb, NOW())
    ON CONFLICT (episode_id) DO UPDATE SET
        destination_id = COALESCE(EXCLUDED.destination_id, office_nikshay_case_data.destination_id),
        payload = EXCLUDED.payload,
        history = EXCLUDED.history,
        fetched_at = NOW();
    """
    with pg_conn.cursor() as cur:
        for item in items:
            payload = item.get("payload") or {}
            if not payload:
                continue
            cur.execute(
                sql,
                (
                    item["episode_id"],
                    item.get("destination_id"),
                    json.dumps(payload, ensure_ascii=False),
                    json.dumps(item.get("history") or [], ensure_ascii=False),
                ),
            )
    pg_conn.commit()


def log_pg_run(pg_conn, direction: str, processed_count: int, status: str, notes: str = "") -> None:
    if pg_conn is None:
        return
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO office_nikshay_sync_runs (direction, host_name, processed_count, status, notes)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (direction, socket.gethostname(), processed_count, status, notes),
        )
    pg_conn.commit()


def fetch_cursor_dicts(cursor) -> list[dict[str, Any]]:
    columns = [col[0] for col in cursor.description]
    rows: list[dict[str, Any]] = []
    for raw_row in cursor.fetchall():
        rows.append({col: json_safe(val) for col, val in zip(columns, raw_row)})
    return rows


def get_episode_id_nird_insert_mode(sql_conn) -> dict[str, Any]:
    """Inspect dbo.Episode_ID_NIRD columns so inserts respect identity/default constraints."""
    cur = sql_conn.cursor()
    cur.execute(
        """
        SELECT c.name, c.is_identity, dc.definition
        FROM sys.columns c
        LEFT JOIN sys.default_constraints dc
            ON c.default_object_id = dc.object_id
        WHERE c.object_id = OBJECT_ID('dbo.Episode_ID_NIRD')
        """
    )
    info: dict[str, dict[str, Any]] = {}
    for name, is_identity, default_def in cur.fetchall():
        info[str(name)] = {
            "is_identity": bool(is_identity),
            "has_default": default_def is not None,
        }
    return info


def push_pending(
    base_url: str,
    token: str,
    limit: int = 500,
    dry_run: bool = False,
    pg_conn=None,
) -> dict[str, Any]:
    """Fetch unsubmitted Nikshay IDs from aBCG outbox and queue them in dbo.Episode_ID_NIRD."""
    outbox_url = f"{base_url.rstrip('/')}/api/nikshay/sync/outbox/?limit={int(limit)}"
    outbox = http_json("GET", outbox_url, token)
    raw_items = outbox.get("items") or []

    deduped_ids: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        ep = normalize_episode_id(item.get("episode_id"))
        # Skip malformed multi-ID or free-text entries that would fail SQL insert/processing
        if ep and "," not in ep and " " not in ep and ep not in seen:
            seen.add(ep)
            deduped_ids.append(ep)

    LOG.info(
        "Outbox returned %d items (swept=%s, unique=%d).",
        len(raw_items),
        outbox.get("swept_count"),
        len(deduped_ids),
    )
    if not deduped_ids:
        return {"queued": 0, "relinked": 0, "dry_run": dry_run}

    sql_conn = connect_nikshay_sql()
    submitted_payload: list[dict[str, Any]] = []
    pg_rows: list[dict[str, Any]] = []
    queued_count = 0
    relinked_count = 0

    try:
        col_meta = get_episode_id_nird_insert_mode(sql_conn)
        cur = sql_conn.cursor()

        # Check existing rows in chunks so we never insert duplicate Episode_IDs.
        existing_map: dict[str, dict[str, Any]] = {}
        chunk_size = 200
        for i in range(0, len(deduped_ids), chunk_size):
            chunk = deduped_ids[i : i + chunk_size]
            placeholders = ", ".join(["?"] * len(chunk))
            cur.execute(
                f"""
                SELECT Request_ID, Episode_ID, Request_Status, Requested_By, Requested_On, Processed_On, Error_Message
                FROM dbo.Episode_ID_NIRD
                WHERE LTRIM(RTRIM(Episode_ID)) IN ({placeholders})
                ORDER BY Request_ID DESC
                """,
                chunk,
            )
            for row in fetch_cursor_dicts(cur):
                ep = normalize_episode_id(row.get("Episode_ID"))
                if ep and ep not in existing_map:
                    existing_map[ep] = row

        requested_by = os.environ.get("NIKSHAY_REQUESTED_BY", "NIRD_ABCG_SYNC").strip() or "NIRD_ABCG_SYNC"
        req_id_meta = col_meta.get("Request_ID", {})
        req_id_auto = req_id_meta.get("is_identity", True) or req_id_meta.get("has_default", False)
        next_manual_req_id = None
        if not req_id_auto:
            cur.execute("SELECT COALESCE(MAX(Request_ID), 0) FROM dbo.Episode_ID_NIRD")
            next_manual_req_id = int(cur.fetchone()[0] or 0)

        for ep in deduped_ids:
            existing = existing_map.get(ep)
            if existing:
                submitted_payload.append(
                    {
                        "episode_id": ep,
                        "request_id": existing.get("Request_ID"),
                    }
                )
                pg_rows.append(
                    {
                        "episode_id": ep,
                        "request_id": existing.get("Request_ID"),
                        "request_status": existing.get("Request_Status") or "PENDING",
                        "requested_by": existing.get("Requested_By"),
                        "requested_on": existing.get("Requested_On"),
                        "processed_on": existing.get("Processed_On"),
                        "error_message": existing.get("Error_Message"),
                        "pushed_from_abcg": True,
                    }
                )
                relinked_count += 1
                continue

            if dry_run:
                submitted_payload.append({"episode_id": ep, "request_id": None})
                queued_count += 1
                continue

            now_utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            if req_id_auto:
                cur.execute(
                    """
                    INSERT INTO dbo.Episode_ID_NIRD (Episode_ID, Request_Status, Requested_By, Requested_On)
                    OUTPUT INSERTED.Request_ID
                    VALUES (?, 'PENDING', ?, ?)
                    """,
                    (ep, requested_by, now_utc),
                )
                row = cur.fetchone()
                inserted_req_id = int(row[0]) if row and row[0] is not None else None
            else:
                next_manual_req_id += 1
                inserted_req_id = next_manual_req_id
                cur.execute(
                    """
                    INSERT INTO dbo.Episode_ID_NIRD (Request_ID, Episode_ID, Request_Status, Requested_By, Requested_On)
                    VALUES (?, ?, 'PENDING', ?, ?)
                    """,
                    (inserted_req_id, ep, requested_by, now_utc),
                )

            submitted_payload.append({"episode_id": ep, "request_id": inserted_req_id})
            pg_rows.append(
                {
                    "episode_id": ep,
                    "request_id": inserted_req_id,
                    "request_status": "PENDING",
                    "requested_by": requested_by,
                    "requested_on": now_utc.isoformat(),
                    "processed_on": None,
                    "error_message": None,
                    "pushed_from_abcg": True,
                }
            )
            queued_count += 1

        if not dry_run:
            sql_conn.commit()
    except Exception:
        sql_conn.rollback()
        raise
    finally:
        sql_conn.close()

    if not dry_run and submitted_payload:
        mark_url = f"{base_url.rstrip('/')}/api/nikshay/sync/mark-submitted/"
        http_json(
            "POST",
            mark_url,
            token,
            {
                "items": submitted_payload,
                "source_host": socket.gethostname(),
                "notes": f"Queued {queued_count}, linked existing {relinked_count}",
            },
        )
        mirror_requests_to_pg(pg_conn, pg_rows, synced_to_abcg=False)
        log_pg_run(pg_conn, "OUTBOUND", queued_count + relinked_count, "SUCCESS", f"queued={queued_count}, existing={relinked_count}")

    LOG.info("Push pending complete: queued=%d, already_in_nikshay=%d, dry_run=%s", queued_count, relinked_count, dry_run)
    return {"queued": queued_count, "relinked": relinked_count, "dry_run": dry_run}


def pull_results(
    base_url: str,
    token: str,
    batch_size: int = 100,
    include_pending: bool = False,
    dry_run: bool = False,
    pg_conn=None,
) -> dict[str, Any]:
    """Pull processed rows from Nikshay-Reporting (Episode_ID_NIRD + DRTBCaseData_V3_NIRD + History) and ingest into aBCG."""
    sql_conn = connect_nikshay_sql()
    try:
        cur = sql_conn.cursor()

        status_filter = "" if include_pending else "WHERE Request_Status <> 'PENDING'"
        cur.execute(
            f"""
            SELECT Request_ID, Episode_ID, Request_Status, Requested_By, Requested_On, Processed_On, Error_Message
            FROM dbo.Episode_ID_NIRD
            {status_filter}
            ORDER BY Request_ID ASC
            """
        )
        request_rows = fetch_cursor_dicts(cur)

        cur.execute("SELECT * FROM dbo.DRTBCaseData_V3_NIRD")
        case_rows = fetch_cursor_dicts(cur)

        cur.execute("SELECT * FROM dbo.DRTBCaseData_V3_NIRD_History")
        history_rows = fetch_cursor_dicts(cur)
    finally:
        sql_conn.close()

    case_by_episode: dict[str, dict[str, Any]] = {}
    for crow in case_rows:
        ep = normalize_episode_id(crow.get("Episode_ID"))
        if ep:
            case_by_episode[ep] = crow

    history_by_episode: dict[str, list[dict[str, Any]]] = {}
    history_by_req_id: dict[int, list[dict[str, Any]]] = {}
    for hrow in history_rows:
        ep = normalize_episode_id(hrow.get("Episode_ID"))
        if ep:
            history_by_episode.setdefault(ep, []).append(hrow)
        h_req_id = hrow.get("Request_ID")
        if h_req_id is not None:
            try:
                history_by_req_id.setdefault(int(h_req_id), []).append(hrow)
            except (TypeError, ValueError):
                pass

    # Merge request status rows with DRTBCaseData_V3_NIRD rows (including any returned rows missing from Episode_ID_NIRD)
    latest_req_by_episode: dict[str, dict[str, Any]] = {}
    for rrow in request_rows:
        ep = normalize_episode_id(rrow.get("Episode_ID"))
        if not ep:
            continue
        prev = latest_req_by_episode.get(ep)
        if prev is None or (rrow.get("Request_ID") or 0) >= (prev.get("Request_ID") or 0):
            latest_req_by_episode[ep] = rrow

    all_episodes = list(latest_req_by_episode.keys())
    for ep in case_by_episode.keys():
        if ep not in latest_req_by_episode:
            all_episodes.append(ep)

    ingest_items: list[dict[str, Any]] = []
    pg_req_rows: list[dict[str, Any]] = []
    for ep in all_episodes:
        req = latest_req_by_episode.get(ep) or {}
        case_payload = case_by_episode.get(ep) or {}
        dest_id = case_payload.get("Id") if case_payload.get("Id") is not None else case_payload.get("DestinationID")
        req_id = req.get("Request_ID")

        item_history = list(history_by_episode.get(ep, []))
        if not item_history and req_id is not None:
            try:
                item_history = list(history_by_req_id.get(int(req_id), []))
            except (TypeError, ValueError):
                item_history = []

        req_status = str(req.get("Request_Status") or ("COMPLETED" if case_payload else "PENDING")).strip().upper()
        ingest_items.append(
            {
                "episode_id": ep,
                "request_id": req.get("Request_ID"),
                "request_status": req_status,
                "requested_by": req.get("Requested_By"),
                "requested_on": req.get("Requested_On"),
                "processed_on": req.get("Processed_On"),
                "error_message": req.get("Error_Message"),
                "destination_id": dest_id,
                "payload": case_payload,
                "history": item_history,
            }
        )
        pg_req_rows.append(
            {
                "episode_id": ep,
                "request_id": req.get("Request_ID"),
                "request_status": req_status,
                "requested_by": req.get("Requested_By"),
                "requested_on": req.get("Requested_On"),
                "processed_on": req.get("Processed_On"),
                "error_message": req.get("Error_Message"),
                "pushed_from_abcg": False,
            }
        )

    LOG.info(
        "Fetched %d Episode_ID_NIRD rows, %d DRTBCaseData_V3_NIRD rows, %d total items to ingest.",
        len(request_rows),
        len(case_rows),
        len(ingest_items),
    )

    if dry_run or not ingest_items:
        return {"total_items": len(ingest_items), "batches": 0, "dry_run": dry_run}

    ingest_url = f"{base_url.rstrip('/')}/api/nikshay/sync/ingest/"
    batch_count = 0
    total_ingested = 0
    for i in range(0, len(ingest_items), max(1, int(batch_size))):
        chunk = ingest_items[i : i + max(1, int(batch_size))]
        resp = http_json(
            "POST",
            ingest_url,
            token,
            {
                "items": chunk,
                "source_host": socket.gethostname(),
                "notes": f"Batch {batch_count + 1} ({len(chunk)} items)",
            },
            timeout=90,
        )
        batch_count += 1
        total_ingested += int(resp.get("processed", len(chunk)))
        LOG.info(
            "Ingested batch %d (%d items): processed=%s completed=%s mismatched=%s",
            batch_count,
            len(chunk),
            resp.get("processed"),
            resp.get("completed"),
            resp.get("mismatched"),
        )

    mirror_requests_to_pg(pg_conn, pg_req_rows, synced_to_abcg=True)
    mirror_case_data_to_pg(pg_conn, ingest_items)
    log_pg_run(pg_conn, "INBOUND", total_ingested, "SUCCESS", f"batches={batch_count}")

    return {"total_items": total_ingested, "batches": batch_count, "dry_run": dry_run}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="aBCG <-> Office Server <-> Nikshay SQL Sync Worker")
    parser.add_argument("--env-file", help="Optional path to .env file with credentials", default=None)
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")

    sub = parser.add_subparsers(dest="command", required=True)

    p_pull = sub.add_parser("pull-results", help="Pull processed records from Nikshay-Reporting into aBCG")
    p_pull.add_argument("--batch-size", type=int, default=100, help="Records per HTTP batch to /ingest/ (default: 100)")
    p_pull.add_argument("--include-pending", action="store_true", help="Also sync PENDING status timestamps")
    p_pull.add_argument("--dry-run", action="store_true", help="Fetch and count only without posting to aBCG")

    p_push = sub.add_parser("push-pending", help="Push unsubmitted aBCG Nikshay IDs into dbo.Episode_ID_NIRD")
    p_push.add_argument("--limit", type=int, default=500, help="Maximum outbox records per run (default: 500)")
    p_push.add_argument("--dry-run", action="store_true", help="Inspect outbox without writing to Nikshay")

    p_all = sub.add_parser("sync-all", help="Run full round-trip sync: pull existing results, push new IDs, then refresh")
    p_all.add_argument("--batch-size", type=int, default=100)
    p_all.add_argument("--limit", type=int, default=500)
    p_all.add_argument("--dry-run", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    load_env_file(args.env_file)
    base_url = require_env("ABCG_BASE_URL")
    token = require_env("NIKSHAY_SYNC_TOKEN")

    pg_conn = open_office_pg()
    if pg_conn is not None:
        ensure_office_pg_schema(pg_conn)

    try:
        if args.command == "pull-results":
            res = pull_results(
                base_url=base_url,
                token=token,
                batch_size=args.batch_size,
                include_pending=args.include_pending,
                dry_run=args.dry_run,
                pg_conn=pg_conn,
            )
            LOG.info("Summary: %s", res)
        elif args.command == "push-pending":
            res = push_pending(
                base_url=base_url,
                token=token,
                limit=args.limit,
                dry_run=args.dry_run,
                pg_conn=pg_conn,
            )
            LOG.info("Summary: %s", res)
        elif args.command == "sync-all":
            # Step 1: Pull existing COMPLETED/NOT_FOUND records first so anything already processed is ingested cleanly.
            pull_res = pull_results(
                base_url=base_url,
                token=token,
                batch_size=args.batch_size,
                include_pending=False,
                dry_run=args.dry_run,
                pg_conn=pg_conn,
            )
            # Step 2: Push newly collected IDs from aBCG outbox into Nikshay dbo.Episode_ID_NIRD.
            push_res = push_pending(
                base_url=base_url,
                token=token,
                limit=args.limit,
                dry_run=args.dry_run,
                pg_conn=pg_conn,
            )
            LOG.info("Sync-All Summary: pull=%s, push=%s", pull_res, push_res)
        return 0
    finally:
        if pg_conn is not None:
            pg_conn.close()


if __name__ == "__main__":
    sys.exit(main())
