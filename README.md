# Aether Arena Monorepo

Early-stage monorepo for Aether Arena, a planned 2D 5v5 MOBA. Most of the game is not built yet. This README describes what the code does today; everything else is under [Planned](#planned).

## What's here

| Part | Path | Status |
|---|---|---|
| Unreal Engine 5.3 game scaffold (C++, Paper2D, EOS, GAS plugins) | `AetherArena.uproject`, `Source/`, `Config/`, `Data/` | Scaffold only, not verified to compile |
| FastAPI API | `services/api` | Health check and a Neon usage meter |
| Next.js 16 web app | `apps/web` | One admin page that shows Neon usage |

### Unreal scaffold
- Game mode, player state (replicated lane and archetype), player controller and a Paper2D hero with X/Y movement.
- Data asset classes for weapons, ultimates and archetypes.
- `AeGameInstance` has stub EOS session calls (create a session with a join code, join by code, join any). Dev login is a log-only stub.
- `Data/*.csv` lists 17 archetypes, each naming 3 weapons and 1 ultimate. Only some of those are defined so far: `Weapons.csv` has 6 rows and `Ultimates.csv` has 4.
- `Content/` is empty: there are no maps or assets yet.
- `Config/DefaultEngine.ini` holds placeholder EOS values (`DEV_...`). Don't commit real EOS credentials there; keep them in an uncommitted config such as `Saved/Config` (gitignored).

### API (`services/api`)
- `GET /` returns `{"ok": true}`.
- `GET /billing/usage` returns this month's Neon compute (CU-hours) and storage against soft limits. It tries Neon's account-level consumption first and falls back to project-level aggregation (Free plans).
  - Requires `ADMIN_TOKEN`, sent as `Authorization: Bearer <token>`. If `ADMIN_TOKEN` isn't set, the endpoint is disabled.
  - Requires `NEON_API_KEY` and `NEON_ORG_ID`; `NEON_PROJECT_ID` is optional.
  - Soft limits: `NEON_LIMIT_CU_HOURS` (default 50) and `NEON_LIMIT_STORAGE_GB` (default 0.5).
  - Results are cached in memory for `USAGE_CACHE_SECONDS` (default 60).
- CORS allows only the origins listed in `CORS_ORIGINS` (comma-separated). No wildcard.

### Web (`apps/web`)
- `/admin/usage`: enter the admin token and it shows the `/billing/usage` numbers with progress bars. The token stays in the browser tab's sessionStorage. Set `NEXT_PUBLIC_API_BASE` to the API's URL.

## Setup

Requirements: Node 20.9+ (Node 22 recommended), Python 3.10+ (3.12 recommended), and Docker if you want the compose stack.

1. Copy `.env.example` to `.env` and fill in the values you need (`ADMIN_TOKEN`, `NEON_API_KEY`, `NEON_ORG_ID`).

### API
With Docker (starts Postgres, Redis and the API on http://localhost:8000; Postgres and Redis aren't used by the code yet):

```bash
docker compose -f docker-compose.dev.yml up
```

The compose file sets `ADMIN_TOKEN=dev_admin_token` unless your `.env` sets one.

Without Docker, from the repo root:

```bash
python3.12 -m venv services/api/.venv
services/api/.venv/bin/pip install -r services/api/requirements-dev.txt
ADMIN_TOKEN=dev_admin_token CORS_ORIGINS=http://localhost:3000 \
  services/api/.venv/bin/uvicorn services.api.app.main:app --reload --port 8000
```

Tests:

```bash
services/api/.venv/bin/python -m pytest services/api/tests
```

### Web

```bash
cd apps/web
npm ci
echo "NEXT_PUBLIC_API_BASE=http://localhost:8000" > .env.local
npm run dev        # http://localhost:3000/admin/usage
npm test           # vitest
npm run typecheck
npm run build
```

### Unreal
Open `AetherArena.uproject` with Unreal Engine 5.3. The project has not been built on this setup, so expect to fix compile and target issues first (see Known issues).

## Deploy
- API: Render, via `render.yaml` (installs `services/api/requirements.txt`, listens on `$PORT`). Set `ADMIN_TOKEN`, `CORS_ORIGINS`, `NEON_API_KEY` and `NEON_ORG_ID` in Render.
- Web: Vercel, with `apps/web` as the root directory and `NEXT_PUBLIC_API_BASE` set.

## Known issues
- The Unreal target files are in `Source/AetherArena/Targets/` and named `AetherArenaTarget.cs` / `AetherArenaServerTarget.cs`; Unreal Build Tool expects `Source/<Name>.Target.cs`, and there is no Editor target.
- Some headers include `AeEnums.h` without the `Data/` folder prefix.
- `AAePlayerState::ServerSelect` is not a server RPC yet, so client picks don't reach the server.
- Max players is 5 in `AetherArenaGameMode.h` and `Config/DefaultGame.ini`, and the `DefaultGame.ini` section headers lack the leading `/`.
- No maps exist, although the config points at `/Game/Maps/...`.

## Planned
- Accounts and auth (JWT, profanity-checked usernames, secure cookies).
- Lobbies with join codes, a quickplay matchmaking queue, and bots that fill empty slots.
- Real-time 5v5 play on a dedicated server (`AetherArenaServer` target; see `Tools/Server/README.md`).
- Postgres (Neon) and Redis (Upstash) storage for the API.
- The remaining weapon and ultimate definitions for all 17 archetypes.
