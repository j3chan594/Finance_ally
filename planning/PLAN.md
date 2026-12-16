# FinAlly — AI Trading Workstation

## Project Specification

## 1. Vision

FinAlly (Finance Ally) is a visually stunning AI-powered trading workstation that streams live market data, lets users trade a simulated portfolio, and integrates an LLM chat assistant that can analyze positions and execute trades on the user's behalf. It looks and feels like a modern Bloomberg terminal with an AI copilot.

This is the capstone project for an agentic AI coding course. It is built entirely by Coding Agents demonstrating how orchestrated AI agents can produce a production-quality full-stack application. Agents interact through files in `planning/`.

## 2. User Experience

### First Launch

The user runs a single Docker command (or a provided start script), which opens `http://localhost:8000` in a browser. No login, no signup. They immediately see the default watchlist of 12 tickers with live prices, $10,000 in virtual cash, a dark data-rich terminal layout, and the AI chat panel. Details are in the sections below.

### What the User Can Do

- **Watch prices stream** — prices flash green (uptick) or red (downtick) with subtle CSS animations that fade
- **View sparkline mini-charts** — price action beside each ticker in the watchlist, accumulated on the frontend from the SSE stream since page load (sparklines fill in progressively)
- **Click a ticker** to see a larger detailed chart in the main chart area. Like the sparklines, its history starts empty on page load and fills from the live stream.
- **Buy and sell shares** — market orders only, instant fill at current price, no fees, no confirmation dialog
- **Monitor their portfolio** — a heatmap (treemap) showing positions sized by weight and colored by P&L, plus a P&L chart tracking total portfolio value over time
- **View a positions table** — ticker, quantity, average cost, current price, unrealized P&L, % change
- **Chat with the AI assistant** — ask about their portfolio, get analysis, and have the AI execute trades and manage the watchlist through natural language
- **Manage the watchlist** — add/remove tickers manually or via the AI chat

### Visual Design

- **Dark theme**: backgrounds around `#0d1117` or `#1a1a2e`, muted gray borders, no pure black
- **Price flash animations**: brief green/red background highlight on price change, fading over ~500ms via CSS transitions
- **Connection status indicator**: a small colored dot (green = connected, yellow = reconnecting, red = disconnected) visible in the header
- **Professional, data-dense layout**: inspired by Bloomberg/trading terminals — every pixel earns its place
- **Responsive but desktop-first**: optimized for wide screens, functional on tablet

### Color Scheme
- Accent Yellow: `#ecad0a`
- Blue Primary: `#209dd7`
- Purple Secondary: `#753991` (submit buttons)

## 3. Architecture Overview

### Single Container, Single Port

```
┌─────────────────────────────────────────────────┐
│  Docker Container (port 8000)                   │
│                                                 │
│  FastAPI (Python/uv)                            │
│  ├── /api/*          REST endpoints             │
│  ├── /api/stream/*   SSE streaming              │
│  └── /*              Static file serving         │
│                      (Next.js export)            │
│                                                 │
│  SQLite database (volume-mounted)               │
│  Background task: market data polling/sim        │
└─────────────────────────────────────────────────┘
```

- **Frontend**: Next.js with TypeScript, built as a static export (`output: 'export'`), served by FastAPI as static files
- **Backend**: FastAPI (Python), managed as a `uv` project
- **Database**: SQLite, single file at `db/finally.db`, volume-mounted for persistence
- **Real-time data**: Server-Sent Events (SSE) — simpler than WebSockets, one-way server→client push, works everywhere
- **AI integration**: LiteLLM → OpenRouter (Cerebras for fast inference), with structured outputs for trade execution
- **Market data**: Environment-variable driven — simulator by default, real data via Massive API if key provided

### Why These Choices

| Decision | Rationale |
|---|---|
| SSE over WebSockets | One-way push is all we need; simpler, no bidirectional complexity, universal browser support |
| Static Next.js export | Single origin, no CORS issues, one port, one container, simple deployment |
| SQLite over Postgres | Single-user for now, with multi-user planned. SQLite needs no database server and is self-contained with zero config; the `user_id` columns keep the move to Postgres or multi-user straightforward |
| Single Docker container | Students run one command; no service orchestration. `docker-compose.yml` is an optional wrapper around the same container |
| uv for Python | Fast, modern Python project management; reproducible lockfile; what students should learn |
| Market orders only | Eliminates order book, limit order logic, partial fills — dramatically simpler portfolio math |

---

## 4. Directory Structure

```
finally/
├── frontend/                 # Next.js TypeScript static export; knows nothing about Python, talks only to /api/*
├── backend/                  # FastAPI uv project (Python); owns all server logic
│   └── schema/               # SQL schema, seed data, lazy init at startup
├── planning/                 # Project-wide documentation for agents
│   ├── PLAN.md               # This document
│   └── ...                   # Additional agent reference docs
├── scripts/
│   ├── start_mac.sh          # Launch Docker container (macOS/Linux)
│   ├── stop_mac.sh           # Stop Docker container (macOS/Linux)
│   ├── start_windows.ps1     # Launch Docker container (Windows PowerShell)
│   └── stop_windows.ps1      # Stop Docker container (Windows PowerShell)
├── test/                     # Playwright E2E tests + docker-compose.test.yml
├── db/                       # Local dev SQLite location (DB_PATH). Docker uses the named volume finally-data; finally.db is gitignored
├── Dockerfile                # Multi-stage build (Node → Python)
├── docker-compose.yml        # Optional convenience wrapper
├── .env                      # Environment variables (gitignored, .env.example committed)
└── .gitignore
```

Folder roles are noted in the tree above. Internal structure of `frontend/` and `backend/` is up to the agents that build them, as long as they talk only through `/api/*` and `/api/stream/*`. Unit tests live in `frontend/` and `backend/`; E2E tests live in `test/`.

---

## 5. Environment Variables

```bash
# Required: OpenRouter API key for LLM chat functionality
OPENROUTER_API_KEY=your-openrouter-api-key-here

# Optional: Massive (Polygon.io) API key for real market data
# If not set, the built-in market simulator is used (recommended for most users)
MASSIVE_API_KEY=

# Optional: Set to "true" for deterministic mock LLM responses (testing)
LLM_MOCK=false
```

### Behavior

- If `MASSIVE_API_KEY` is set and non-empty → backend uses Massive REST API for market data
- If `MASSIVE_API_KEY` is absent or empty → backend uses the built-in market simulator
- If `LLM_MOCK=true` → backend returns deterministic mock LLM responses (for E2E tests)
- The backend reads `.env` from the project root (mounted into the container or read via docker `--env-file`)

---

## 6. Market Data

### Two Implementations, One Interface

Both the simulator and the Massive client implement the same abstract interface. The backend selects which to use by the rules in Section 5. All downstream code (SSE streaming, price cache, frontend) is agnostic to the source.

### Simulator (Default)

- Generates prices using geometric Brownian motion (GBM) with configurable drift and volatility per ticker
- Updates at ~500ms intervals
- Correlated moves across tickers (e.g., tech stocks move together)
- Occasional random "events" — sudden 2-5% moves on a ticker for drama
- Seed values for the 10 default tickers in the table below (defined once in the simulator module, used by tests). QUBT and NBTX have no entry and use the fallback below:

| Ticker | Seed price | Drift (annual) | Volatility (annual) |
|---|---|---|---|
| AAPL | 190 | 0.05 | 0.22 |
| GOOGL | 175 | 0.05 | 0.25 |
| MSFT | 420 | 0.06 | 0.20 |
| AMZN | 185 | 0.05 | 0.27 |
| TSLA | 250 | 0.03 | 0.55 |
| NVDA | 130 | 0.08 | 0.45 |
| META | 500 | 0.05 | 0.32 |
| JPM | 200 | 0.04 | 0.20 |
| V | 280 | 0.05 | 0.18 |
| NFLX | 600 | 0.05 | 0.35 |

- Any other ticker added to the watchlist starts at $100 with drift 0.05 and volatility 0.30.
- The previous close is set to the seed price at startup, so "daily change" starts at 0% and measures change since server start.
- Runs as an in-process background task — no external dependencies

### Massive API (Optional)

- REST API polling (not WebSocket) — simpler, works on all tiers
- Each poll makes one multi-ticker snapshot call (`/v2/snapshot/locale/us/markets/stocks/tickers`) for the union of watchlist and held tickers, on a configurable interval
- Adding a ticker that the snapshot does not return is rejected with 400
- Free tier (5 calls/min): poll every 15 seconds
- Paid tiers: poll every 2-15 seconds depending on tier
- Parses REST response into the same format as the simulator

### Shared Price Cache

- A single background task (simulator or Massive poller) writes to an in-memory price cache
- The cache holds the latest price, previous price, and timestamp for each ticker
- SSE streams read from this cache and push updates to connected clients
- This architecture supports future multi-user scenarios without changes to the data layer

### SSE Streaming

- Endpoint: `GET /api/stream/prices`
- Long-lived SSE connection; client uses native `EventSource` API
- The server sends one `price` event per ticker each time the cache changes, covering the union of watchlist and held tickers
- The simulator changes every ~500ms. Massive changes only when a poll returns a new price, so unchanged prices are not re-sent
- Event data is JSON: `{"ticker": "AAPL", "price": 191.23, "previous_price": 191.10, "timestamp": "2026-12-15T14:03:05.500Z", "direction": "up"}`. `direction` is `up`, `down`, or `flat`. `previous_price` is the prior cache value, not the prior day's close
- Client handles reconnection automatically (EventSource has built-in retry)

---

## 7. Database

### SQLite with Lazy Initialization

At app startup (FastAPI lifespan), before the price task or any request runs, the backend creates the schema and seeds default data if the file or tables are missing. This means:

- No separate migration step
- No manual database setup
- Fresh Docker volumes start with a clean, seeded database automatically

### Schema

Multi-user support is planned. All tables include a `user_id` column, and every query filters by it. The value is `"default"` until authentication exists, so adding users later needs no schema migration.

**users_profile** — User state (cash balance)
- `id` TEXT PRIMARY KEY (default: `"default"`)
- `cash_balance` REAL (default: `10000.0`)
- `created_at` TEXT (ISO timestamp)

**watchlist** — Tickers the user is watching
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `added_at` TEXT (ISO timestamp)
- PRIMARY KEY `(user_id, ticker)`

**positions** — Current holdings (one row per ticker per user)
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `quantity` REAL (fractional shares supported, up to 4 decimals)
- `avg_cost` REAL (unrounded)
- `updated_at` TEXT (ISO timestamp)
- PRIMARY KEY `(user_id, ticker)`
- A buy updates `avg_cost` as a weighted average. A sell leaves `avg_cost` unchanged. A sell that brings quantity to zero deletes the row, and a later buy starts a new average cost.

**trades** — Trade history (append-only log)
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `side` TEXT (`"buy"` or `"sell"`)
- `quantity` REAL (fractional shares supported)
- `price` REAL (fill price)
- `executed_at` TEXT (ISO timestamp)

Realized P&L is not shown in v1. The trade log holds what is needed to add it later.

**portfolio_snapshots** — Portfolio value over time (for P&L chart). Recorded at startup, every 30 seconds by a background task, and immediately after each trade execution. Rows older than 7 days are deleted hourly.
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `total_value` REAL
- `recorded_at` TEXT (ISO timestamp)

**chat_messages** — Conversation history with LLM
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `role` TEXT (`"user"` or `"assistant"`)
- `content` TEXT
- `actions` TEXT (JSON — trades executed, watchlist changes made; null for user messages)
- `created_at` TEXT (ISO timestamp)

### Default Seed Data

- One user profile: `id="default"`, `cash_balance=10000.0`
- Twelve watchlist entries: AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX, QUBT, NBTX

---

## 8. API Endpoints

### Market Data
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stream/prices` | SSE stream of live price updates |

### Portfolio
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/portfolio` | Current positions, cash balance, total value, unrealized P&L |
| POST | `/api/portfolio/trade` | Execute a trade: `{ticker, quantity, side}` |
| GET | `/api/portfolio/history` | Portfolio value snapshots over time (for P&L chart) |

### Watchlist
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/watchlist` | Current watchlist tickers with last known price (for the first render; live updates come from SSE) |
| POST | `/api/watchlist` | Add a ticker: `{ticker}` |
| DELETE | `/api/watchlist/{ticker}` | Remove a ticker |

### Chat
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/chat` | Send a message, receive complete JSON response (message + proposed trades and watchlist actions) |
| POST | `/api/chat/trades/{id}/confirm` | Execute a pending chat trade at the current price |
| POST | `/api/chat/trades/{id}/reject` | Discard a pending chat trade |
| GET | `/api/chat/history` | Last 50 chat messages, for the panel on page load |

### System
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check (for Docker/deployment) |

### Response Shapes

`POST /api/portfolio/trade` returns the executed trade and the updated balances:

```json
{"trade": {"ticker": "AAPL", "side": "buy", "quantity": 10, "price": 190.12},
 "cash_balance": 8098.8, "position": {"ticker": "AAPL", "quantity": 10, "avg_cost": 190.12}}
```

`POST /api/chat` returns the assistant message and the result of each action:

```json
{
  "message": "Bought 10 AAPL at $190.12.",
  "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 10, "status": "executed", "price": 190.12, "error": null}],
  "watchlist_changes": [{"ticker": "PYPL", "action": "add", "status": "failed", "error": "Unknown ticker"}]
}
```

### Error Codes

| Status | When |
|---|---|
| 400 | Invalid ticker or quantity, unknown ticker, insufficient cash or shares |
| 404 | Removing a ticker that is not on the watchlist |
| 409 | Adding a ticker that is already on the watchlist |
| 502 | LLM call failed, timed out (30 s), or returned unparseable output |
| 503 | No price yet for the requested ticker (first ticks after startup) |

Errors use the body `{"error": "<code>", "detail": "<message>"}`.

---

## 9. LLM Integration

The backend calls the `openrouter/openai/gpt-oss-120b` model through LiteLLM, pinned to Cerebras as the inference provider, and requests structured output to parse the reply.

*Build-time note for coding agents:* follow the cerebras-inference skill when writing this call. The running app does not use the skill.

There is an OPENROUTER_API_KEY in the .env file in the project root.

### How It Works

When the user sends a chat message, the backend:

1. Loads the user's current portfolio context (cash, positions with P&L, watchlist with live prices, total portfolio value)
2. Loads recent conversation history from the `chat_messages` table
3. Constructs a prompt with a system message, portfolio context, conversation history, and the user's new message
4. Calls the LLM via LiteLLM → OpenRouter (Cerebras provider), requesting structured output. The last 20 messages from `chat_messages` are included, and the call times out after 30 seconds
5. Parses the complete structured JSON response
6. Auto-executes any trades or watchlist changes specified in the response
7. Stores the message and executed actions in `chat_messages`
8. Returns the complete JSON response to the frontend (no token-by-token streaming — Cerebras inference is fast enough that a loading indicator is sufficient)

Order of operations and failure handling:
- The user message is stored before the LLM call.
- If the LLM call fails, times out, or returns output that does not parse, the endpoint returns 502. Nothing is executed. The user message stays stored.
- Otherwise, watchlist changes run in order, each trade is stored as a pending trade, and the assistant message and its actions are stored and returned.
- Pending trades execute only when the user confirms them (`POST /api/chat/trades/{id}/confirm`) or is rejected (`POST /api/chat/trades/{id}/reject`). Confirming runs the same validation as a manual trade at the current price. A failed confirm sets the trade's `status` to `failed` and its `error`, and the frontend shows that inline. The inline result is authoritative.
- If the provider rejects the JSON schema format, fall back to JSON mode and validate with Pydantic. A validation failure returns 502.

### Structured Output Schema

The LLM is instructed to respond with JSON matching this schema:

```json
{
  "message": "Your conversational response to the user",
  "trades": [
    {"ticker": "AAPL", "side": "buy", "quantity": 10}
  ],
  "watchlist_changes": [
    {"ticker": "PYPL", "action": "add"}
  ]
}
```

- `message` (required): The conversational text shown to the user
- `trades` (optional): Array of trades proposed to the user. Each one waits for confirmation and then goes through the same validation as manual trades (sufficient cash for buys, sufficient shares for sells)
- `watchlist_changes` (optional): Array of watchlist modifications

### Human Confirmation

Trades specified by the LLM are proposals. Each one appears in the chat with Confirm and Reject buttons, and nothing is bought or sold until the user clicks Confirm. Watchlist changes still run automatically.
- The user stays in control of every trade, even with fake money
- A confirmed trade fills at the current market price, using the same checks as a manual trade
- A failed confirm (e.g., insufficient cash) shows its error inline on the trade; the trade is not retried

The LLM is told that trades are proposals, so its wording says "I suggest buying" rather than "Bought".

### System Prompt Guidance

The LLM should be prompted as "FinAlly, an AI trading assistant" with instructions to:
- Analyze portfolio composition, risk concentration, and P&L
- Suggest trades with reasoning
- Propose trades when the user asks or agrees (the user confirms each one)
- Manage the watchlist proactively
- Be concise and data-driven in responses
- Always respond with valid structured JSON

### LLM Mock Mode

When `LLM_MOCK=true`, the backend returns deterministic mock responses instead of calling OpenRouter. This enables:
- Fast, free, reproducible E2E tests
- Development without an API key
- CI/CD pipelines

Mock fixtures (tests assert on these):
- Any message containing `buy 10 AAPL` returns one buy of 10 AAPL at the current price.
- Any other message returns a fixed reply, with no trades and no watchlist changes.

Trade size is limited only by cash and share checks. There is no per-trade cap in v1.

---

## 10. Frontend Design

### Layout

The frontend is a single-page application with a dense, terminal-inspired layout. The specific component architecture and layout system is up to the Frontend Engineer, but the UI should include these elements:

- **Watchlist panel** — grid/table of watched tickers with: ticker symbol, current price (flashing green/red on change), daily change % (vs previous close, see Section 6), and a sparkline mini-chart (accumulated from SSE since page load)
- **Main chart area** — larger chart for the currently selected ticker, with at minimum price over time. Clicking a ticker in the watchlist selects it here.
- **Portfolio heatmap** — treemap visualization where each rectangle is a position, sized by portfolio weight, colored by P&L (green = profit, red = loss). Color saturates at ±5% unrealized P&L versus average cost. Cash is not shown in the treemap
- **P&L chart** — line chart showing total portfolio value over time, using data from `portfolio_snapshots`
- **Positions table** — tabular view of all positions: ticker, quantity, avg cost, current price, unrealized P&L, % change (vs average cost)
- **Trade bar** — simple input area: ticker field, quantity field, buy button, sell button. Market orders, instant fill.
- **AI chat panel** — docked/collapsible sidebar. Message input, scrolling conversation history, loading indicator while waiting for LLM response. Trade executions and watchlist changes shown inline as confirmations.
- **Header** — portfolio total value (updating live), connection status indicator, cash balance. Total value is computed in the browser as cash + sum(quantity × latest SSE price), which is the same formula the server uses for snapshots and `/api/portfolio`

**Empty states:** with no positions, the positions table shows "No positions" and the treemap shows a short prompt to trade. The P&L chart shows the single startup snapshot as one point. With no chat history, the panel shows a short greeting.

### Technical Notes

- Use `EventSource` for SSE connection to `/api/stream/prices`
- Charts use Recharts: price chart, P&L chart, sparklines, and the portfolio treemap (Recharts has a Treemap component). Recharts renders SVG, which is fast enough for a few hundred points per chart. Lightweight Charts is not used because it does not draw treemaps
- Price flash effect: on receiving a new price, briefly apply a CSS class with background color transition, then remove it
- All API calls go to the same origin (`/api/*`) — no CORS configuration needed
- Tailwind CSS for styling with a custom dark theme

---

## 11. Docker & Deployment

### Multi-Stage Dockerfile

```
Stage 1: Node 20 slim
  - Copy frontend/
  - npm install && npm run build (produces static export)

Stage 2: Python 3.12 slim
  - Install uv
  - Copy backend/
  - uv sync (install Python dependencies from lockfile)
  - Copy frontend build output into a static/ directory
  - Expose port 8000
  - CMD: uvicorn serving FastAPI app
```

FastAPI serves the static frontend files and all API routes on port 8000.

### Docker Volume

The SQLite database persists via a named Docker volume:

```bash
docker run -v finally-data:/app/db -p 8000:8000 --env-file .env finally
```

The named volume `finally-data` mounts at `/app/db` in the container, and the backend writes `finally.db` there. The project-root `db/` folder is only used for local development (`DB_PATH`).

### Start/Stop Scripts

**`scripts/start_mac.sh`** (macOS/Linux):
- Builds the Docker image if not already built (or if `--build` flag passed)
- Runs the container with the volume mount, port mapping, and `.env` file
- Prints the URL to access the app
- Opens the browser by default; `--no-browser` skips it

**`scripts/stop_mac.sh`** (macOS/Linux):
- Stops and removes the running container
- Does NOT remove the volume (data persists)

**`scripts/start_windows.ps1`** / **`scripts/stop_windows.ps1`**: PowerShell equivalents for Windows.

All scripts should be idempotent — safe to run multiple times. The Windows script accepts `-NoBrowser` in place of `--no-browser`.

`docker-compose.yml` is an optional wrapper around the same container and volume. The scripts do not depend on it.

### Optional Cloud Deployment

The container is designed to deploy to AWS App Runner, Render, or any container platform. A Terraform configuration for App Runner may be provided in a `deploy/` directory as a stretch goal, but is not part of the core build.

---

## 12. Testing Strategy

### Unit Tests (within `frontend/` and `backend/`)

**Backend (pytest)**:
- Market data: simulator generates valid prices, GBM math is correct, Massive API response parsing works, both implementations conform to the abstract interface
- Portfolio: trade execution logic, P&L calculations, edge cases (selling more than owned, buying with insufficient cash, selling at a loss)
- LLM: structured output parsing handles all valid schemas, graceful handling of malformed responses, trade validation within chat flow
- API routes: correct status codes, response shapes, error handling

**Frontend (React Testing Library or similar)**:
- Component rendering with mock data
- Price flash animation triggers correctly on price changes
- Watchlist CRUD operations
- Portfolio display calculations
- Chat message rendering and loading state

### E2E Tests (in `test/`)

**Infrastructure**: A separate `docker-compose.test.yml` in `test/` that spins up the app container plus a Playwright container. This keeps browser dependencies out of the production image.

**Environment**: Tests run with `LLM_MOCK=true` by default for speed and determinism. Mock fixtures are defined in Section 9.

**Key Scenarios**:
- Fresh start: default watchlist appears, $10k balance shown, prices are streaming
- Add and remove a ticker from the watchlist
- Buy shares: cash decreases, position appears, portfolio updates
- Sell shares: cash increases, position updates or disappears
- Portfolio visualization: heatmap renders with correct colors, P&L chart has data points
- AI chat (mocked): send a message, receive a response, trade execution appears inline
- SSE resilience: Playwright aborts the `/api/stream/prices` route for 5 seconds (`page.route`), then releases it. The status dot turns yellow, then green once the stream reconnects
