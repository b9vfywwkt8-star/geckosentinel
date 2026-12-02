"""GeckoSentinel Web Dashboard, Live Simulation API & Autonomous Alert Server."""
from __future__ import annotations

import json
import sqlite3
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from agent.analyzer import score_pool
from agent.autonomous_loop import DB_PATH, init_db, run_once
from agent.coingecko_client import CoinGeckoClient
from agent.solana_rpc import SolanaAuditor

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"

cg = CoinGeckoClient(cache_ttl_sec=45)
sol = SolanaAuditor()


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, obj: object, code: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path in ("/", "/index.html"):
            html = (WEB_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        try:
            if parsed.path == "/api/scan":
                feed = qs.get("feed", ["trending"])[0]
                audit_n = int(qs.get("audit", ["6"])[0])
                pools = cg.get_solana_new_pools() if feed == "new" else cg.get_solana_trending_pools()
                scored = []
                for idx, p in enumerate(pools[:15]):
                    oc = sol.audit_mint(p["base_mint"]) if idx < audit_n else None
                    scored.append(score_pool(p, oc))
                scored.sort(key=lambda x: x["alpha_score"], reverse=True)
                self._send_json({"macro": cg.get_sol_macro(), "feed": feed, "pools": scored})
                return

            if parsed.path == "/api/audit":
                mint = qs.get("mint", [""])[0].strip()
                self._send_json(sol.audit_mint(mint))
                return

            if parsed.path == "/api/ohlcv":
                pool = qs.get("pool", [""])[0].strip()
                candles = cg.get_pool_ohlcv(pool, timeframe="minute", aggregate=15, limit=32)
                self._send_json({"pool": pool, "candles": candles})
                return

            if parsed.path == "/api/quote":
                # Read-only Jupiter swap simulation quote (no signing, no real trading)
                out_mint = qs.get("mint", [""])[0].strip()
                lamports = int(qs.get("lamports", ["100000000"])[0])  # default 0.1 SOL
                in_mint = "So11111111111111111111111111111111111111112"
                url = (
                    f"https://lite-api.jup.ag/swap/v1/quote"
                    f"?inputMint={in_mint}&outputMint={out_mint}&amount={lamports}&slippageBps=100"
                )
                req = urllib.request.Request(url, headers={"User-Agent": "GeckoSentinel/1.0"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    q = json.loads(resp.read().decode("utf-8"))
                self._send_json({
                    "simulation_only": True,
                    "input_sol": lamports / 1e9,
                    "out_amount_raw": q.get("outAmount"),
                    "price_impact_pct": q.get("priceImpactPct"),
                    "route_hops": len(q.get("routePlan") or []),
                })
                return

            if parsed.path == "/api/alerts":
                init_db()
                with sqlite3.connect(DB_PATH) as conn:
                    conn.row_factory = sqlite3.Row
                    rows = conn.execute(
                        "SELECT created_at, symbol, alpha_score, risk_grade, decision, reserve_usd FROM alerts ORDER BY id DESC LIMIT 12"
                    ).fetchall()
                    scans = conn.execute("SELECT COUNT(*) AS c FROM scans").fetchone()["c"]
                self._send_json({"total_scans": scans, "alerts": [dict(r) for r in rows]})
                return

            if parsed.path == "/api/run-cycle":
                res = run_once(qs.get("feed", ["trending"])[0])
                self._send_json(res)
                return

            self._send_json({"error": "not_found"}, 404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)

    def log_message(self, fmt: str, *args: object) -> None:
        return


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8899
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"GeckoSentinel running at http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
