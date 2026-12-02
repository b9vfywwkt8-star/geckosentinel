"""Autonomous background monitor loop for GeckoSentinel.

Periodically scans Solana long-tail DEX pools via CoinGecko/GeckoTerminal, audits top SPL mints
on Solana Mainnet RPC, persists snapshots & high-conviction alerts to SQLite.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from agent.analyzer import score_pool
from agent.coingecko_client import CoinGeckoClient
from agent.solana_rpc import SolanaAuditor

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "geckosentinel.db"


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_at TEXT NOT NULL,
                feed TEXT NOT NULL,
                sol_usd REAL,
                pools_scanned INTEGER,
                top_symbol TEXT,
                top_alpha REAL
            );
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                pool_address TEXT NOT NULL,
                symbol TEXT NOT NULL,
                alpha_score REAL NOT NULL,
                risk_grade TEXT NOT NULL,
                decision TEXT NOT NULL,
                reserve_usd REAL,
                payload_json TEXT NOT NULL
            );
            """
        )


def run_once(feed: str = "trending", audit_top_n: int = 6) -> dict:
    init_db()
    cg = CoinGeckoClient(cache_ttl_sec=10)
    sol = SolanaAuditor()
    macro = cg.get_sol_macro()
    sol_usd = float((macro.get("solana") or {}).get("usd") or 0.0)
    pools = cg.get_solana_new_pools() if feed == "new" else cg.get_solana_trending_pools()

    scored = []
    for idx, p in enumerate(pools[:15]):
        oc = sol.audit_mint(p["base_mint"]) if idx < audit_top_n else None
        scored.append(score_pool(p, oc))
    scored.sort(key=lambda x: x["alpha_score"], reverse=True)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    top = scored[0] if scored else {}
    alerts_written = 0
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO scans (scanned_at, feed, sol_usd, pools_scanned, top_symbol, top_alpha) VALUES (?, ?, ?, ?, ?, ?)",
            (now, feed, sol_usd, len(scored), top.get("base_symbol", ""), float(top.get("alpha_score", 0.0))),
        )
        for item in scored:
            if item["decision"] in ("ACCUMULATE_CANDIDATE", "WATCH") or item["risk_grade"] == "CRITICAL":
                conn.execute(
                    """INSERT INTO alerts (created_at, pool_address, symbol, alpha_score, risk_grade, decision, reserve_usd, payload_json)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        now,
                        item["pool_address"],
                        item["base_symbol"],
                        item["alpha_score"],
                        item["risk_grade"],
                        item["decision"],
                        item["reserve_usd"],
                        json.dumps(item, ensure_ascii=False),
                    ),
                )
                alerts_written += 1
        conn.commit()
    return {"scanned_at": now, "sol_usd": sol_usd, "pools": len(scored), "alerts": alerts_written, "top": top.get("name")}


if __name__ == "__main__":
    once = "--once" in sys.argv
    interval = 120
    while True:
        res = run_once("trending")
        print(json.dumps(res, ensure_ascii=False), flush=True)
        if once:
            break
        time.sleep(interval)
