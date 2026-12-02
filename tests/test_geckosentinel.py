"""Unit tests for GeckoSentinel quantitative scoring and Solana audit edge cases."""
import unittest
from agent.analyzer import score_pool


class TestGeckoSentinelAnalyzer(unittest.TestCase):
    def test_healthy_pool_low_risk(self):
        pool = {
            "pool_address": "pool1",
            "name": "SOL / USDC",
            "dex": "Raydium",
            "base_mint": "So11111111111111111111111111111111111111112",
            "base_symbol": "SOL",
            "reserve_usd": 500_000.0,
            "fdv_usd": 5_000_000.0,
            "vol_h1_usd": 450_000.0,
            "vol_h24_usd": 3_000_000.0,
            "buys_h1": 180,
            "sells_h1": 90,
            "buyers_h1": 120,
            "sellers_h1": 60,
            "chg_h1": 12.5,
            "chg_h24": 35.0,
        }
        onchain = {
            "verified": True,
            "mint_authority_revoked": True,
            "freeze_authority_revoked": True,
            "top5_holder_pct": 18.5,
        }
        res = score_pool(pool, onchain)
        self.assertEqual(res["risk_grade"], "LOW")
        self.assertEqual(res["decision"], "ACCUMULATE_CANDIDATE")
        self.assertGreaterEqual(res["alpha_score"], 68.0)

    def test_rug_trap_active_mint_and_thin_liq(self):
        pool = {
            "pool_address": "pool2",
            "name": "SCAM / SOL",
            "dex": "PumpFun",
            "base_mint": "FakeMint11111111111111111111111111111111111",
            "base_symbol": "SCAM",
            "reserve_usd": 3_500.0,
            "fdv_usd": 900_000.0,
            "vol_h1_usd": 12_000.0,
            "vol_h24_usd": 15_000.0,
            "buys_h1": 20,
            "sells_h1": 25,
            "buyers_h1": 10,
            "sellers_h1": 15,
            "chg_h1": 150.0,
            "chg_h24": 800.0,
        }
        onchain = {
            "verified": True,
            "mint_authority_revoked": False,
            "freeze_authority_revoked": False,
            "top5_holder_pct": 78.0,
        }
        res = score_pool(pool, onchain)
        self.assertEqual(res["risk_grade"], "CRITICAL")
        self.assertEqual(res["decision"], "AVOID")


if __name__ == "__main__":
    unittest.main()
