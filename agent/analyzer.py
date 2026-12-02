"""Autonomous Quantitative Alpha & Rug-Guard Scoring Engine for Solana Long-Tail Pools."""
from __future__ import annotations

import math
from typing import Any


def score_pool(pool: dict[str, Any], onchain: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute transparent Alpha Score (0-100), Rug Risk Grade, and Agent Decision."""
    reserve = pool.get("reserve_usd", 0.0)
    fdv = pool.get("fdv_usd", 0.0)
    vol_h1 = pool.get("vol_h1_usd", 0.0)
    vol_h24 = pool.get("vol_h24_usd", 0.0)
    buys_h1 = pool.get("buys_h1", 0)
    sells_h1 = pool.get("sells_h1", 0)
    buyers_h1 = pool.get("buyers_h1", 0)
    sellers_h1 = pool.get("sellers_h1", 0)
    chg_h1 = pool.get("chg_h1", 0.0)
    chg_h24 = pool.get("chg_h24", 0.0)

    reasons: list[str] = []
    risk_score = 0.0  # 0 = safest, 100 = extreme rug risk

    # 1. Liquidity & Depth Check
    if reserve < 10_000:
        risk_score += 40
        reasons.append(f"Thin liquidity (${reserve:,.0f} < $10k)")
    elif reserve < 50_000:
        risk_score += 20
        reasons.append(f"Moderate-low liquidity (${reserve:,.0f})")
    else:
        reasons.append(f"Healthy DEX depth (${reserve:,.0f})")

    liq_fdv = (reserve / fdv) if fdv > 0 else 0.0
    if fdv > 0 and liq_fdv < 0.02:
        risk_score += 20
        reasons.append(f"Low Liquidity/FDV ratio ({liq_fdv*100:.2f}%)")

    # 2. Orderflow & Organic Participation
    total_tx_h1 = buys_h1 + sells_h1
    buy_ratio = (buys_h1 / total_tx_h1) if total_tx_h1 > 0 else 0.5
    unique_ratio = (buyers_h1 / max(sellers_h1, 1)) if buyers_h1 > 0 else 0.0

    # 3. On-chain Solana SPL Audit Penalties
    if onchain and onchain.get("verified"):
        if onchain.get("mint_authority_revoked") is False:
            risk_score += 35
            reasons.append("CRITICAL: Solana Mint Authority NOT revoked")
        elif onchain.get("mint_authority_revoked") is True:
            reasons.append("Verified: Mint Authority revoked on Solana")
        if onchain.get("freeze_authority_revoked") is False:
            risk_score += 30
            reasons.append("CRITICAL: Solana Freeze Authority NOT revoked")
        top5 = onchain.get("top5_holder_pct")
        if top5 is not None and top5 > 55.0:
            risk_score += 20
            reasons.append(f"High top-5 holder concentration ({top5:.1f}%)")

    # 4. Alpha Score (0-100): liquidity quality + volume velocity + buy pressure + healthy momentum
    liq_pts = min(25.0, max(0.0, (math.log10(max(reserve, 1.0)) - 3.5) * 10.0))
    vel_pts = min(25.0, (vol_h1 / max(reserve, 1.0)) * 20.0) if reserve > 1000 else 0.0
    flow_pts = min(25.0, max(0.0, (buy_ratio - 0.35) * 60.0)) + min(5.0, unique_ratio * 2.0)
    mom_pts = 15.0 if (2.0 <= chg_h1 <= 45.0) else (8.0 if (-5.0 <= chg_h1 < 2.0) else 4.0)
    if chg_h24 > 500:
        risk_score += 15
        reasons.append(f"Parabolic exhaustion risk (+{chg_h24:.0f}% 24h)")

    alpha_score = round(max(0.0, min(100.0, liq_pts + vel_pts + flow_pts + mom_pts - risk_score * 0.45)), 1)
    risk_score = round(min(100.0, risk_score), 1)

    if risk_score >= 60:
        risk_grade = "CRITICAL"
    elif risk_score >= 35:
        risk_grade = "HIGH"
    elif risk_score >= 18:
        risk_grade = "MEDIUM"
    else:
        risk_grade = "LOW"

    if risk_grade in ("CRITICAL", "HIGH"):
        decision = "AVOID"
    elif alpha_score >= 68 and risk_grade == "LOW":
        decision = "ACCUMULATE_CANDIDATE"
    elif alpha_score >= 52:
        decision = "WATCH"
    else:
        decision = "NEUTRAL"

    return {
        **pool,
        "liq_fdv_pct": round(liq_fdv * 100.0, 2),
        "buy_ratio_h1": round(buy_ratio * 100.0, 1),
        "vol_to_liq_h1": round(vol_h1 / max(reserve, 1.0), 2),
        "alpha_score": alpha_score,
        "risk_score": risk_score,
        "risk_grade": risk_grade,
        "decision": decision,
        "reasons": reasons,
        "onchain": onchain or {"verified": False},
    }
