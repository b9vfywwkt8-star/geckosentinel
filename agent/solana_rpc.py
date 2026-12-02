"""Live Solana Mainnet RPC on-chain SPL token security auditor (zero private keys)."""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

SOLANA_RPC_URL = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")


class SolanaAuditor:
    def __init__(self, rpc_url: str = SOLANA_RPC_URL) -> None:
        self.rpc_url = rpc_url

    def _rpc(self, method: str, params: list[Any]) -> Any:
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
        req = urllib.request.Request(
            self.rpc_url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "GeckoSentinel/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        if "error" in body:
            raise RuntimeError(str(body["error"]))
        return body.get("result")

    def audit_mint(self, mint_address: str) -> dict[str, Any]:
        """Inspect SPL mint account for mintAuthority, freezeAuthority, supply & top-holder concentration."""
        if not mint_address or len(mint_address) < 32:
            return {"verified": False, "error": "invalid_mint"}

        res: dict[str, Any] = {
            "mint": mint_address,
            "verified": False,
            "mint_authority_revoked": None,
            "freeze_authority_revoked": None,
            "supply_ui": None,
            "decimals": None,
            "top5_holder_pct": None,
            "risk_flags": [],
        }

        try:
            acct = self._rpc("getAccountInfo", [mint_address, {"encoding": "jsonParsed"}])
            val = (acct or {}).get("value") or {}
            parsed = (val.get("data") or {}).get("parsed") or {}
            info = parsed.get("info") or {}
            if info:
                res["verified"] = True
                mint_auth = info.get("mintAuthority")
                freeze_auth = info.get("freezeAuthority")
                res["mint_authority_revoked"] = mint_auth is None
                res["freeze_authority_revoked"] = freeze_auth is None
                res["decimals"] = info.get("decimals")
                try:
                    raw_sup = float(info.get("supply", 0))
                    dec = int(info.get("decimals") or 0)
                    res["supply_ui"] = raw_sup / (10 ** dec) if dec >= 0 else raw_sup
                except Exception:
                    pass
                if mint_auth is not None:
                    res["risk_flags"].append("MINT_AUTHORITY_ACTIVE")
                if freeze_auth is not None:
                    res["risk_flags"].append("FREEZE_AUTHORITY_ACTIVE")
        except Exception as exc:
            res["error"] = f"mint_rpc_error: {exc}"
            return res

        try:
            largest = self._rpc("getTokenLargestAccounts", [mint_address])
            holders = (largest or {}).get("value") or []
            if holders and res["supply_ui"] and res["supply_ui"] > 0:
                top5_sum = sum(float(h.get("uiAmount") or 0.0) for h in holders[:5])
                pct = round(100.0 * top5_sum / res["supply_ui"], 2)
                res["top5_holder_pct"] = min(pct, 100.0)
                if pct > 50.0:
                    res["risk_flags"].append(f"HIGH_CONCENTRATION_TOP5_{pct:.1f}%")
        except Exception:
            pass

        return res
