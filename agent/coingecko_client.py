"""Live CoinGecko + GeckoTerminal Solana Long-Tail API Client with caching & rate-limit safety."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

GECKO_TERMINAL_BASE = "https://api.geckoterminal.com/api/v2"
COINGECKO_BASE = "https://api.coingecko.com/api/v3"


class CoinGeckoClient:
    def __init__(self, cache_ttl_sec: int = 45) -> None:
        self.cache_ttl_sec = cache_ttl_sec
        self._cache: dict[str, tuple[float, Any]] = {}
        self.cg_api_key = os.environ.get("COINGECKO_API_KEY", "").strip()

    def _get_json(self, url: str, use_cg_key: bool = False) -> Any:
        now = time.time()
        hit = self._cache.get(url)
        if hit and now - hit[0] < self.cache_ttl_sec:
            return hit[1]

        headers = {
            "User-Agent": "GeckoSentinel/1.0 (+https://github.com/sophia-yan/geckosentinel)",
            "Accept": "application/json",
        }
        if use_cg_key and self.cg_api_key:
            headers["x-cg-demo-api-key"] = self.cg_api_key

        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self._cache[url] = (now, data)
        return data

    def get_sol_macro(self) -> dict[str, Any]:
        url = (
            f"{COINGECKO_BASE}/simple/price"
            "?ids=solana,bitcoin,ethereum,jupiter-exchange-solana,bonk"
            "&vs_currencies=usd&include_24hr_change=true&include_24hr_vol=true"
        )
        return self._get_json(url, use_cg_key=True)

    def get_solana_trending_pools(self, page: int = 1) -> list[dict[str, Any]]:
        url = f"{GECKO_TERMINAL_BASE}/networks/solana/trending_pools?page={page}&include=base_token,quote_token,dex"
        data = self._get_json(url)
        return self._normalize_pools(data)

    def get_solana_new_pools(self, page: int = 1) -> list[dict[str, Any]]:
        url = f"{GECKO_TERMINAL_BASE}/networks/solana/new_pools?page={page}&include=base_token,quote_token,dex"
        data = self._get_json(url)
        return self._normalize_pools(data)

    def get_pool_ohlcv(self, pool_address: str, timeframe: str = "minute", aggregate: int = 15, limit: int = 48) -> list[list[float]]:
        url = (
            f"{GECKO_TERMINAL_BASE}/networks/solana/pools/{pool_address}/ohlcv/{timeframe}"
            f"?aggregate={aggregate}&limit={limit}&currency=usd"
        )
        data = self._get_json(url)
        return data.get("data", {}).get("attributes", {}).get("ohlcv_list", [])

    def _normalize_pools(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        included = {
            (item.get("type"), item.get("id")): item.get("attributes", {})
            for item in payload.get("included", [])
        }
        out: list[dict[str, Any]] = []
        for row in payload.get("data", []):
            attrs = row.get("attributes", {})
            rels = row.get("relationships", {})
            base_id = rels.get("base_token", {}).get("data", {}).get("id", "")
            quote_id = rels.get("quote_token", {}).get("data", {}).get("id", "")
            dex_id = rels.get("dex", {}).get("data", {}).get("id", "")
            base_meta = included.get(("token", base_id), {})
            dex_meta = included.get(("dex", dex_id), {})

            txns = attrs.get("transactions", {})
            h1 = txns.get("h1", {})
            h24 = txns.get("h24", {})
            pch = attrs.get("price_change_percentage", {})
            vol = attrs.get("volume_usd", {})

            def _f(v: Any) -> float:
                try:
                    return float(v) if v is not None else 0.0
                except (TypeError, ValueError):
                    return 0.0

            out.append({
                "pool_address": attrs.get("address", ""),
                "name": attrs.get("name", ""),
                "dex": dex_meta.get("name") or dex_id,
                "base_mint": base_meta.get("address") or (base_id.split("_", 1)[1] if "_" in base_id else ""),
                "base_symbol": base_meta.get("symbol") or attrs.get("name", "").split("/")[0].strip(),
                "base_name": base_meta.get("name", ""),
                "quote_symbol": quote_id.split("_", 1)[1] if "_" in quote_id else "",
                "price_usd": _f(attrs.get("base_token_price_usd")),
                "fdv_usd": _f(attrs.get("fdv_usd")),
                "market_cap_usd": _f(attrs.get("market_cap_usd")),
                "reserve_usd": _f(attrs.get("reserve_in_usd")),
                "pool_created_at": attrs.get("pool_created_at", ""),
                "vol_h1_usd": _f(vol.get("h1")),
                "vol_h24_usd": _f(vol.get("h24")),
                "chg_m5": _f(pch.get("m5")),
                "chg_h1": _f(pch.get("h1")),
                "chg_h6": _f(pch.get("h6")),
                "chg_h24": _f(pch.get("h24")),
                "buys_h1": int(h1.get("buys") or 0),
                "sells_h1": int(h1.get("sells") or 0),
                "buyers_h1": int(h1.get("buyers") or 0),
                "sellers_h1": int(h1.get("sellers") or 0),
                "buys_h24": int(h24.get("buys") or 0),
                "sells_h24": int(h24.get("sells") or 0),
            })
        return out
