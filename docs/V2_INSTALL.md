# StrategyForge v2 — installing the validation layer on Matrix

What this adds to `strategyforge`:

- `app/validation.py` — deflated Sharpe, embargoed walk-forward, Monte Carlo, plateau, cost stress, look-ahead test
- `app/adversary.py` — attacks a candidate with 8 tests, writes a verdict
- `app/lineage.py` — strategy family tree and the 5-rung promotion ladder
- `app/pine_export.py` — candidate → Pine Script v6
- `app/engine.py` — one additive change: `cfg["fill_delay_bars"]`, default 0 (existing behaviour unchanged)
- `app/analyze.py`, `app/main.py`, `app/optimizer.py` — one line each: `DB_PATH` can now be overridden with the `FORGE_DB` env var (default unchanged)
- `sf.sh` — runs any CLI from the share against the live DB, no rebuild (still valid for one-off runs; Claude Code now works from the `claude-dev` container, see below)
- `tests/test_validation.py` — 22 tests
- `docs/V2_PROMPT.md` — the scoped build prompt for the next phases

**No rebuild and no restart of the collector container is needed.** The running
`strategyforge` container was built from the old `app/` and still has it baked in;
that is fine, because the only thing it runs is `main.py`, which did not change in
any way that matters. The new modules are one-shot CLIs and run from the share.

## Steps

All commands run in a terminal on Matrix (SSH as root, or the Unraid web terminal).

1. Confirm the new files landed on the appdata share.

```
ls -la /mnt/user/appdata/strategyforge/ /mnt/user/appdata/strategyforge/app/ /mnt/user/appdata/strategyforge/tests/ /mnt/user/appdata/strategyforge/docs/
```

Success: `sf.sh` in the root; `validation.py`, `adversary.py`, `lineage.py`, `pine_export.py` in `app/`; `test_validation.py` in `tests/`; `V2_PROMPT.md` in `docs/`.
Failure: any file missing → re-copy from the chat attachment to `W:\strategyforge\` on your laptop.

2. Make the runner executable.

```
chmod +x /mnt/user/appdata/strategyforge/sf.sh
```

Success: no output.

3. Run the unit tests (no database needed).

```
/mnt/user/appdata/strategyforge/sf.sh -m unittest discover -s /src/tests
```

Success: `Ran 22 tests` then `OK`. The first run pulls nothing — `python:3.12-slim` is already on Matrix from the original build.
Failure: `Unable to find image` → run `docker pull python:3.12-slim` once, then retry. Any `FAIL` → paste the output into the chat.

4. Attack your best candidate.

```
/mnt/user/appdata/strategyforge/sf.sh adversary.py --candidate 1033
```

Success: a report ending in `VERDICT: REJECTED   hard fails ['A1', 'A2']` (yes — rejected is the correct result; see `docs/V2_PROMPT.md` §1 for why). About 20 s the first time (it caches 150 trial Sharpes in a new `sr_trials` table), ~8 s after.
Failure: `database is locked` → the collector was mid-commit; just run it again.

5. Attack the top ten at once.

```
/mnt/user/appdata/strategyforge/sf.sh adversary.py --top 10 --tf 1h
```

Success: a SUMMARY block listing 10 candidates with verdicts.

6. Register your two lead candidates in the lineage tree.

```
/mnt/user/appdata/strategyforge/sf.sh lineage.py register --candidate 1033 --name smrt-v41-btc-1033
```

```
/mnt/user/appdata/strategyforge/sf.sh lineage.py register --candidate 88 --name smrt-v41-btc-88
```

```
/mnt/user/appdata/strategyforge/sf.sh lineage.py tree
```

Success: two root strategies, each showing `backtest_winner` and `adv#N=REJECTED`.

7. Export a Pine script and run the parity check in TradingView.

```
/mnt/user/appdata/strategyforge/sf.sh pine_export.py --candidate 1033 --out /data/exports
```

Success: `wrote /data/exports/SF_c1033_BTC-USD_1h.pine (162 lines)`.
The file is at `W:\strategyforge\data\exports\SF_c1033_BTC-USD_1h.pine` on your laptop. Open TradingView → Pine Editor → paste → Add to chart (COINBASE:BTCUSD, 1h) → Strategy Tester → List of Trades. Compare against:

```
/mnt/user/appdata/strategyforge/sf.sh engine.py --pair BTC-USD --start 2025-01-01 --end 2026-10-01
```

Success: most entry timestamps and directions line up (the original V4.1 matched 73 of 87). Record the count in `docs/PINE_PARITY.md`.
Failure: if TradingView rejects the script with a compile error, paste the error line into the chat — Pine v6 cannot be compiled outside TradingView, so this is the first real compile.

8. Hand off to Claude Code.

Claude Code runs on Matrix in the `claude-dev` container (see the next section). From a terminal on Matrix:

```
docker exec -it claude-dev claude
```

and start with:

```
Read docs/V2_PROMPT.md and follow section 11.
```

## Working from the claude-dev container (since 2026-10-29)

Claude Code no longer works from a laptop against the `W:\strategyforge` SMB share. It runs in a container on Matrix, next to the collector:

| inside `claude-dev` | on Matrix | access |
|---|---|---|
| `/work` | `/mnt/user/appdata/strategyforge` (the repo) | read-write |
| `/work/data/forge.db` (`FORGE_DB` points here) | `/mnt/user/appdata/strategyforge/data/forge.db`, the live DB the collector writes | read-write |
| `/bridge/signals.db` | davesbridge's `signals.db` | read-only |

Open a session with `docker exec -it claude-dev claude`. Inside it, every CLI runs directly from `/work/app` (`python adversary.py --candidate 4027`, `python optimizer.py --family core ...`), and the test suite is `python -m unittest discover -s tests` from `/work`.

What this changes:

- **Bulk writes no longer need `sf.sh`.** The DB is on local disk, not SMB, so SQLite locking is reliable and optimizer runs, backfills and re-annotation can run from the agent's shell.
- **They must still be polite to the collector.** The `strategyforge` container writes to the same file every hour, and SQLite has one writer at a time. Any job that writes thousands of rows commits in batches and holds the write lock briefly: compute first, then write; never keep a transaction open across a backtest. Rule §10.9 in `docs/V2_PROMPT.md` has the details.
- **`sf.sh` is still valid** for one-off runs from a Matrix terminal without opening a Claude session (`sf.sh adversary.py --candidate 4027`, `sf.sh lineage.py tree`). It starts a throwaway `python:3.12-slim` container with the same mounts, so the result is the same either way.
- The collector image still has to be rebuilt and recreated when `app/main.py` changes (next section). `claude-dev` cannot do that for you; it is a Matrix terminal step.
- **The ntfy topic is in the git history.** `docs/V2_PROMPT.md` §1 names it, and that line has been committed since the first commit. The remote is private, so it stays for now. ntfy.sh topics are public to anyone who knows the name, so if the repo is ever shared, or the topic starts receiving pushes you didn't send, rotate it. Pick a new random topic, subscribe to it in the ntfy app, set `NTFY_TOPIC` on the `strategyforge` collector container (Unraid Docker tab → edit → Apply), and update §1. No code changes are needed: `main.py`, `health.py`, `tsp_report.py` and `screen.py` read the topic only from `NTFY_TOPIC` (the insider digest has its own, in `insider_ntfy.env`). `sf.sh health.py` takes `--ntfy-topic` for one-off runs.

## Dashboard (Phase 7)

`app/web.py` is a read-only, standard-library web server: no image to build. It
runs in plain `python:3.12-slim` from the share, like `sf.sh`, as its own
long-running container. On Matrix:

1. Make a token and keep it somewhere safe (password manager):

```
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(32))"
```

2. Start the container (replace `<token>`):

```
docker run -d --name strategyforge-web --restart unless-stopped \
  -p 8093:8091 \
  -e WEB_TOKEN=<token> -e FORGE_DB=/data/forge.db \
  -v /mnt/user/appdata/strategyforge/app:/app:ro \
  -v /mnt/user/appdata/strategyforge/data:/data \
  -w /app python:3.12-slim python -u web.py
```

Port 8091 on Matrix belongs to another app, so the host side is 8093.
Success: `docker logs strategyforge-web` shows `web: read-only API on http://0.0.0.0:8091` (the port inside the container).
Failure `WEB_TOKEN must be set...`: the token is missing or shorter than 16 characters.

3. Open `http://matrix:8093/` on the LAN, or `http://<matrix tailscale name>:8093/`
   from a device on your tailnet. Paste the token into the box at the top right
   once per browser.

- **Nothing public.** Do not forward 8093 on the router and do not add a
  Cloudflare tunnel route for it. Tailscale is the only remote path.
- The database is opened with SQLite `mode=ro` on every request, so the
  dashboard cannot write. `/data` is mounted read-write only so that SQLite
  can read while the collector holds a journal. Since P9.4 (2026-11-27) it writes in exactly one place: `POST`/`DELETE /api/watchlist` (token required) insert or update rows of the `watchlist` table, through a separate connection whose SQLite authorizer refuses every other write, any `DELETE`, schema change, `PRAGMA` and `ATTACH`. Every other request is `mode=ro`.
- Code changes to `web.py` or `static/index.html` need `docker restart strategyforge-web`
  (it reads `/app` from the share, so no rebuild).
- To rotate the token: `docker rm -f strategyforge-web`, then step 2 with the new one.

## Engine signals to davesbridge (P4.6)

`live_signals.py` posts each forward-test entry and exit to davesbridge's
webhook. It reads `/mnt/user/appdata/strategyforge/data/bridge.env`
(`/data/bridge.env` in the collector; gitignored, never in the repo):

```
BRIDGE_URL=http://<Matrix LAN IP>:8090/<davesbridge webhook path>
BRIDGE_SECRET=<the webhook secret davesbridge checks>
BRIDGE_SECRET_IN=json:<field>        # or header:<Header-Name>, or query:<param>
```

`BRIDGE_SECRET_IN` says where davesbridge expects the secret (the field a
TradingView alert puts it in, if that is how it is checked). Without the file
signals are logged in `signals_log` as `not_configured` and pushed via ntfy.
`docker exec strategyforge python live_signals.py --dry` prints what it
would evaluate, writing nothing.

## When a rebuild IS needed

When `app/main.py` changes, or any module the scheduled jobs run: the image bakes in a copy of `app/` (`COPY app/ /app/`), so the collector's jobs run that copy, not the share. Then, on Matrix:

```
cd /mnt/user/appdata/strategyforge && docker build -t strategyforge:latest .
```

then recreate the container from the new image. Its settings live in `/mnt/user/appdata/strategyforge/data/collector.env` (`BACKFILL_DAYS`, `NTFY_TOPIC`; gitignored, created 2026-11-10 after the container was removed once and its settings could not be read back). `docker restart` alone does **not** pick up a rebuilt image. The whole sequence is in `rebuild.sh` at the top of the share (2026-12-22: pasting the commands failed twice, once on spaces after `\` and once on a long line the terminal wrapped, each time removing the old container without starting the new one). In the Matrix terminal:

```
sh /mnt/user/appdata/strategyforge/rebuild.sh
```

What it runs, for reference:

```
cd /mnt/user/appdata/strategyforge && docker build -t strategyforge:latest . && docker rm -f strategyforge && docker run -d --name strategyforge --restart unless-stopped --network bridge --env-file /mnt/user/appdata/strategyforge/data/collector.env -v /mnt/user/appdata/strategyforge/data:/data -v /mnt/user/appdata/davesbridge/data:/bridge:ro strategyforge:latest
docker restart strategyforge-web
docker ps --filter name=strategyforge
```

## Undo

Every new module is additive. To roll back, delete the four new `app/*.py` files and `sf.sh`, restore `engine.py` from the tarball you sent (`strategyforge_src.tgz`). The new tables (`sr_trials`, `adversarial_reports`, `strategies`, `promotions`) are harmless if left in place.

## Is everything running the current code?

The dashboard checks this itself (`app/code_version.py`, 2026-12-15). A red
"Out of date" banner at the top of the page appears when:

- **the collector** runs older code than the share: rebuild it with the block
  above. It records its code at start-up, so the banner clears once the new
  container is up. Before the first rebuild after this check was added, the
  banner says the collector "has not reported": rebuild once.
- **the dashboard server** loaded older code: `docker restart strategyforge-web`.

Changes to `app/static/` (the page, explain.json, glossary.json) need neither:
reload the page.


## Weekly research scout (P20.3)

The scout runs in claude-dev, the only container with Claude Code. Schedule it on Matrix with the User Scripts plugin (Settings → User Scripts → Add New Script, name `strategyforge-scout`), with this script:

```sh
#!/bin/sh
mkdir -p /mnt/user/appdata/strategyforge/data/logs
docker exec claude-dev sh -c 'cd /work/app && python scout.py --run' >> /mnt/user/appdata/strategyforge/data/logs/scout.log 2>&1
```

Set the schedule to Custom, `0 3 * * 1`. User Scripts uses Matrix's local time, so if Matrix is not on UTC, shift the hour to match 03:00 UTC.

**What it changes:** only `docs/backlog.yaml` (new items with status `proposed`) and the regenerated `docs/RESEARCH_BACKLOG.md`. It commits nothing: read the proposals in `git diff` and commit or discard them.

**Spend:** capped by `budget_usd` in `docs/scout_sources.yaml`, $2 by default, and logged in forge.db `research_scout`.

**Dry check, spending nothing:** `python scout.py --print-prompt`.
