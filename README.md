# GeckoSentinel — Autonomous Solana Long-Tail Alpha & Rug-Guard AI Agent

Built for the **CoinGecko × Superteam Earn Long Tail Hackathon** (*Track: AI Agents with CoinGecko Data*).

> **Safety Notice:** GeckoSentinel provides **real-time on-chain analytics, risk monitoring, and read-only swap route simulations only**. It is strictly non-custodial, never accesses private keys or seed phrases, and never executes real-money trades.

---

## Why GeckoSentinel?
Solana's long-tail DEX ecosystem launches thousands of pools daily across Raydium, Orca, Meteora, and Pump.fun. Traders and AI agents face two major problems:
1. **Fragmented long-tail market data** (liquidity depth, 1h orderflow imbalance, FDV ratios, OHLCV momentum).
2. **Silent on-chain rug risks** (active Mint Authority, active Freeze Authority, extreme top-holder concentration).

**GeckoSentinel** solves both in a zero-dependency, pure-Python autonomous agent + **native MCP (Model Context Protocol) Server** powered by live **CoinGecko / GeckoTerminal API** data and **Solana Mainnet JSON-RPC** verification.

---

## Key Capabilities
- **Live CoinGecko & GeckoTerminal Long-Tail Scanner** (`agent/coingecko_client.py`): Streams live Solana trending pools, newly created pools, 15m/1h OHLCV candles, and SOL/BTC/ETH/JUP/BONK macro context with TTL caching.
- **Direct Solana Mainnet RPC SPL Auditor** (`agent/solana_rpc.py`): Verifies `mintAuthority` revocation, `freezeAuthority` revocation, token supply, and top-5 holder concentration directly via Solana JSON-RPC (`getAccountInfo`, `getTokenLargestAccounts`).
- **Transparent Alpha & Rug-Guard Scoring Engine** (`agent/analyzer.py`): Computes a composite **Alpha Score (0–100)**, **Rug-Risk Grade (`LOW / MEDIUM / HIGH / CRITICAL`)**, and **Decision (`ACCUMULATE_CANDIDATE / WATCH / NEUTRAL / AVOID`)** with human-readable reasoning.
- **Native Stdio MCP Server** (`mcp_server/server.py`): Exposes 4 live JSON-RPC 2.0 tools so any MCP-compatible AI agent (Antigravity, Claude Desktop, Cursor) can call GeckoSentinel directly:
  - `scan_solana_longtail`
  - `audit_solana_token`
  - `get_ohlcv_momentum`
  - `get_jupiter_swap_quote` (read-only route simulation)
- **Interactive Web Radar + Autonomous Alert Loop** (`server.py`, `web/index.html`, `agent/autonomous_loop.py`): Live dark-mode dashboard with on-demand SPL audit, read-only 0.1 SOL Jupiter route simulator, optional read-only Phantom wallet connect, and SQLite persistent alert history.

---

## Quickstart (Zero Paid Dependencies)

```bash
# 1. Run unit tests
python -m unittest discover -s tests

# 2. Run live end-to-end verification against CoinGecko + Solana Mainnet RPC
python test_live.py

# 3. Run one autonomous scan cycle (persists alerts to local SQLite)
python agent/autonomous_loop.py --once

# 4. Launch the interactive Web Dashboard
python server.py 8899
# Open http://127.0.0.1:8899

# 5. Run as a native MCP Server (stdio JSON-RPC 2.0)
python mcp_server/server.py
```

### Optional Environment Variables
- `COINGECKO_API_KEY`: Optional CoinGecko Demo/Pro API key (works out of the box with public endpoints when unset).
- `SOLANA_RPC_URL`: Custom Solana Mainnet RPC endpoint (defaults to `https://api.mainnet-beta.solana.com`).

---

## Demo Video
A 105-second narrated 1080p walkthrough is included in the repository release / submission (`demo/geckosentinel_demo.mp4`).

## License
MIT License — see [LICENSE](LICENSE).
