from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "singtech.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS companies (
    company_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('hunting', 'farming')),
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    industry TEXT NOT NULL,
    employee_count INTEGER NOT NULL,
    annual_revenue_usd_m REAL NOT NULL,
    corridor_fit TEXT NOT NULL CHECK (corridor_fit IN ('india_to_sea', 'mnc_india_sg', 'domestic_only')),
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    website TEXT NOT NULL,
    exec_role TEXT NOT NULL,
    exec_name TEXT NOT NULL,
    warm_network_notes TEXT NOT NULL DEFAULT '',
    account_tier TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS raw_signals (
    signal_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    published_date TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_name TEXT NOT NULL,
    strength INTEGER NOT NULL CHECK (strength BETWEEN 1 AND 10),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS singtel_catalog (
    sku_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    pillar TEXT NOT NULL,
    description TEXT NOT NULL,
    typical_acv_sgd INTEGER NOT NULL,
    target_signals TEXT NOT NULL,
    target_industries TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customer_holdings (
    holding_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    sku_id TEXT NOT NULL,
    annual_contract_value_sgd INTEGER NOT NULL,
    contract_start_date TEXT NOT NULL,
    contract_end_date TEXT NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE,
    FOREIGN KEY (sku_id) REFERENCES singtel_catalog(sku_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS market_briefs (
    city TEXT PRIMARY KEY,
    region TEXT NOT NULL,
    regulatory_alignment TEXT NOT NULL,
    data_localization_norms TEXT NOT NULL,
    local_competitors TEXT NOT NULL,
    buying_norms TEXT NOT NULL,
    singtel_differentiators TEXT NOT NULL,
    partner_ecosystem_note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    run_mode TEXT NOT NULL,
    model_name TEXT NOT NULL,
    total_score INTEGER NOT NULL,
    tier TEXT NOT NULL,
    bundle_acv_sgd INTEGER NOT NULL,
    has_signals INTEGER NOT NULL,
    critic_passed INTEGER NOT NULL,
    retries INTEGER NOT NULL,
    latency_ms INTEGER NOT NULL,
    result_json TEXT NOT NULL,
    trace_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sales_feedback (
    feedback_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    run_id TEXT,
    industry TEXT NOT NULL,
    city TEXT NOT NULL,
    corridor_fit TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('Good Lead', 'Bad Lead', 'Won', 'Lost')),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);
"""


def resolve_db_path(db_path: Path | None = None) -> Path:
    return Path(db_path) if db_path is not None else DEFAULT_DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | None = None) -> Path:
    target = resolve_db_path(db_path)
    with get_connection(target) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    return target


def list_companies(
    mode: str | None = None,
    city: str | None = None,
    industry: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if mode:
        clauses.append("mode = ?")
        params.append(mode)
    if city:
        clauses.append("city = ?")
        params.append(city)
    if industry:
        clauses.append("industry = ?")
        params.append(industry)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM companies {where} ORDER BY company_id"
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_company(company_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM companies WHERE company_id = ?",
            (company_id,),
        ).fetchone()
    return dict(row) if row else None


def get_raw_signals(company_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM raw_signals WHERE company_id = ? ORDER BY published_date DESC, strength DESC",
            (company_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_catalog(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM singtel_catalog ORDER BY pillar, sku_id"
        ).fetchall()
    return [dict(r) for r in rows]


def get_eligible_catalog_rows(company_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT c.*
    FROM singtel_catalog c
    WHERE c.sku_id NOT IN (
        SELECT h.sku_id
        FROM customer_holdings h
        WHERE h.company_id = ?
    )
    ORDER BY c.pillar, c.sku_id
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, (company_id,)).fetchall()
    return [dict(r) for r in rows]


def get_customer_holdings(company_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT h.*, c.name AS sku_name, c.pillar, c.description AS sku_description
    FROM customer_holdings h
    JOIN singtel_catalog c ON c.sku_id = h.sku_id
    WHERE h.company_id = ?
    ORDER BY h.contract_end_date ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, (company_id,)).fetchall()
    return [dict(r) for r in rows]


def get_market_brief(city: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM market_briefs WHERE city = ?",
            (city,),
        ).fetchone()
    return dict(row) if row else None


def list_market_briefs(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM market_briefs ORDER BY city"
        ).fetchall()
    return [dict(r) for r in rows]


def save_agent_run(
    company_id: str,
    mode: str,
    run_mode: str,
    model_name: str,
    total_score: int,
    tier: str,
    bundle_acv_sgd: int,
    has_signals: bool,
    critic_passed: bool,
    retries: int,
    latency_ms: int,
    result_dict: dict[str, Any],
    trace_list: list[dict[str, Any]],
    run_id: str | None = None,
    db_path: Path | None = None,
) -> str:
    rid = run_id or f"RUN-{uuid.uuid4().hex[:10].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO agent_runs (
                run_id, company_id, mode, run_mode, model_name,
                total_score, tier, bundle_acv_sgd, has_signals,
                critic_passed, retries, latency_ms, result_json,
                trace_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid,
                company_id,
                mode,
                run_mode,
                model_name,
                int(total_score),
                tier,
                int(bundle_acv_sgd),
                1 if has_signals else 0,
                1 if critic_passed else 0,
                int(retries),
                int(latency_ms),
                json.dumps(result_dict),
                json.dumps(trace_list),
                created_at,
            ),
        )
        conn.commit()
    return rid


def _deserialize_run_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["has_signals"] = bool(data["has_signals"])
    data["critic_passed"] = bool(data["critic_passed"])
    data["result"] = json.loads(data["result_json"])
    data["trace"] = json.loads(data["trace_json"])
    return data


def get_latest_agent_runs(
    mode: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    sql = """
    SELECT ar.*
    FROM agent_runs ar
    INNER JOIN (
        SELECT company_id, MAX(created_at) AS max_created
        FROM agent_runs
        GROUP BY company_id
    ) latest
        ON ar.company_id = latest.company_id
        AND ar.created_at = latest.max_created
    """
    params: list[Any] = []
    if mode:
        sql += " WHERE ar.mode = ?"
        params.append(mode)
    sql += " ORDER BY ar.total_score DESC, ar.bundle_acv_sgd DESC"
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_deserialize_run_row(r) for r in rows]


def get_latest_run_for_company(
    company_id: str,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM agent_runs
            WHERE company_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (company_id,),
        ).fetchone()
    return _deserialize_run_row(row) if row else None


def record_sales_feedback(
    company_id: str,
    outcome: str,
    run_id: str | None = None,
    notes: str = "",
    db_path: Path | None = None,
) -> str:
    company = get_company(company_id, db_path=db_path)
    if company is None:
        raise ValueError(f"Unknown company_id: {company_id}")
    fid = f"FB-{uuid.uuid4().hex[:10].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO sales_feedback (
                feedback_id, company_id, run_id, industry, city,
                corridor_fit, outcome, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fid,
                company_id,
                run_id,
                company["industry"],
                company["city"],
                company["corridor_fit"],
                outcome,
                notes,
                created_at,
            ),
        )
        conn.commit()
    return fid


def delete_sales_feedback(feedback_id: str, db_path: Path | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM sales_feedback WHERE feedback_id = ?", (feedback_id,))
        conn.commit()


def list_sales_feedback(db_path: Path | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT f.*, c.name AS company_name, c.mode AS company_mode
    FROM sales_feedback f
    JOIN companies c ON c.company_id = f.company_id
    ORDER BY f.created_at DESC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    return [dict(r) for r in rows]


def get_feedback_stats(
    company_id: str | None = None,
    industry: str | None = None,
    city: str | None = None,
    corridor_fit: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    outcomes = ("Good Lead", "Bad Lead", "Won", "Lost")
    company_counts = {o: 0 for o in outcomes}
    segment_counts = {o: 0 for o in outcomes}
    total_counts = {o: 0 for o in outcomes}

    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM sales_feedback").fetchall()

    for r in rows:
        o = r["outcome"]
        if o in total_counts:
            total_counts[o] += 1
        if company_id and r["company_id"] == company_id:
            company_counts[o] += 1
        elif (
            (industry and r["industry"] == industry)
            or (city and r["city"] == city)
            or (corridor_fit and r["corridor_fit"] == corridor_fit)
        ):
            segment_counts[o] += 1

    return {
        "company_counts": company_counts,
        "segment_counts": segment_counts,
        "total_counts": total_counts,
        "total_records": len(rows),
    }
