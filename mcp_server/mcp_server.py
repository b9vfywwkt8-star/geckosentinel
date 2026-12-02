"""GeckoSentinel MCP Server (stdio JSON-RPC 2.0).

Exposes live CoinGecko + GeckoTerminal + Solana Mainnet RPC tools directly to AI agents
(Antigravity, Claude Desktop, Cursor, etc.).
"""
from __future__ import annotations

import json
import sys
import urllib.request
from typing import Any

from agent.analyzer import score_pool
from agent.coingecko_client import CoinGeckoClient
from agent.solana_rpc import SolanaAuditor

cg = CoinGeckoClient()
sol = SolanaAuditor()

TOOLS = [
    {
        "name": "scan_solana_longtail",
        "description": "Scan live Solana long-tail DEX pools from CoinGecko/GeckoTerminal, run Solana RPC mint/freeze audits, and rank by Alpha Score and Rug-Risk Grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feed": {"type": "string", "enum": ["trending", "new"], "default": "trending"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
                "audit_top_n": {"type": "integer", "minimum": 0, "maximum": 10, "default": 5},
            },
        },
    },
    {
        "name": "audit_solana_token",
        "description": "Audit a Solana SPL token mint directly on Solana Mainnet RPC (Mint Authority, Freeze Authority, supply, top-5 holder concentration).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mint": {"type": "string", "description": "Solana SPL token mint address (base58)"},
            },
            "required": ["mint"],
        },
    },
    {
        "name": "get_ohlcv_momentum",
        "description": "Fetch live GeckoTerminal OHLCV candles for a Solana pool and compute realized volatility, drawdown, and breakout momentum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pool_address": {"type": "string", "description": "Solana DEX pool address"},
                "timeframe": {"type": "string", "enum": ["minute", "hour", "day"], "default": "minute"},
                "aggregate": {"type": "integer", "default": 15},
            },
            "required": ["pool_address"],
        },
    },
    {
        "name": "get_jupiter_swap_quote",
        "description": "Get a live non-custodial Jupiter DEX aggregator swap quote on Solana (read-only quote, no signing).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_mint": {"type": "string", "default": "So11111111111111111111111111111111111111112"},
                "output_mint": {"type": "string"},
                "amount_lamports": {"type": "integer", "default": 100000000},
                "slippage_bps": {"type": "integer", "default": 100},
            },
            "required": ["output_mint"],
        },
    },
]


def call_tool(name: str, args: dict[str, Any]) -> Any:
    if name == "scan_solana_longtail":
        feed = args.get("feed", "trending")
        limit = int(args.get("limit", 8))
        audit_n = int(args.get("audit_top_n", 5))
        pools = cg.get_solana_new_pools() if feed == "new" else cg.get_solana_trending_pools()
        pools = pools[:limit]
        scored = []
        for idx, p in enumerate(pools):
            onchain = sol.audit_mint(p["base_mint"]) if idx < audit_n else None
            scored.append(score_pool(p, onchain))
        scored.sort(key=lambda x: x["alpha_score"], reverse=True)
        return {"macro": cg.get_sol_macro(), "feed": feed, "results": scored}

    if name == "audit_solana_token":
        return sol.audit_mint(args["mint"])

    if name == "get_ohlcv_momentum":
        candles = cg.get_pool_ohlcv(
            args["pool_address"],
            timeframe=args.get("timeframe", "minute"),
            aggregate=int(args.get("aggregate", 15)),
            limit=48,
        )
        if not candles:
            return {"pool_address": args["pool_address"], "candles": 0}
        closes = [c[4] for c in reversed(candles)]
        hi = max(c[2] for c in candles)
        lo = min(c[3] for c in candles)
        drawdown = round(100.0 * (closes[-1] - hi) / hi, 2) if hi > 0 else 0.0
        ret = round(100.0 * (closes[-1] - closes[0]) / closes[0], 2) if closes[0] > 0 else 0.0
        return {
            "pool_address": args["pool_address"],
            "candles": len(candles),
            "last_close_usd": closes[-1],
            "period_high_usd": hi,
            "period_low_usd": lo,
            "period_return_pct": ret,
            "drawdown_from_high_pct": drawdown,
        }

    if name == "get_jupiter_swap_quote":
        in_m = args.get("input_mint", "So11111111111111111111111111111111111111112")
        out_m = args["output_mint"]
        amt = int(args.get("amount_lamports", 100000000))
        slip = int(args.get("slippage_bps", 100))
        url = f"https://lite-api.jup.ag/swap/v1/quote?inputMint={in_m}&outputMint={out_m}&amount={amt}&slippageBps={slip}"
        req = urllib.request.Request(url, headers={"User-Agent": "GeckoSentinel/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method", "")
            params = req.get("params") or {}

            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "geckosentinel-mcp", "version": "1.0.0"},
                }
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                out = call_tool(params["name"], params.get("arguments") or {})
                result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
            else:
                if req_id is None:
                    continue
                result = {}

            if req_id is not None:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            if "req" in locals() and req.get("id") is not None:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32000, "message": str(exc)}}) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    main()
