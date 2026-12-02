"""Live end-to-end verification of GeckoSentinel (CoinGecko + GeckoTerminal + Solana Mainnet RPC)."""
from agent.coingecko_client import CoinGeckoClient
from agent.solana_rpc import SolanaAuditor
from agent.analyzer import score_pool

cg = CoinGeckoClient()
sol = SolanaAuditor()

macro = cg.get_sol_macro()
print("SOL Macro:", macro.get("solana"))

pools = cg.get_solana_trending_pools(page=1)
print(f"Fetched {len(pools)} live Solana trending pools from GeckoTerminal.")

scored = []
for p in pools[:5]:
    audit = sol.audit_mint(p["base_mint"])
    res = score_pool(p, audit)
    scored.append(res)

scored.sort(key=lambda x: x["alpha_score"], reverse=True)
print("\n=== TOP 5 LIVE SCORED SOLANA LONG-TAIL POOLS ===")
for r in scored:
    oc = r["onchain"]
    print(
        f"  {r['name']:22s} | Alpha={r['alpha_score']:5.1f} | Risk={r['risk_grade']:8s} ({r['risk_score']:4.1f}) "
        f"| {r['decision']:20s} | Liq=${r['reserve_usd']:,.0f} | MintRevoked={oc.get('mint_authority_revoked')} "
        f"| Top5={oc.get('top5_holder_pct')}%"
    )
