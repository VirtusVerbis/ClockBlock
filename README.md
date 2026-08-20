# clockblock

Self-hosted pull backend for the [BLOCKCLOCK mini](https://blockclockmini.com/). Implements the TCP/CBOR protocol on port **21021** so your clock can use your server instead of Coinkite's cloud.

Cursor AI was used in the creation of this application.

## Quick start (Windows or Linux / Raspberry Pi)

```powershell
cd D:\clockblock
python -m venv .venv
.\.venv\Scripts\Activate.ps1    # Linux/Pi: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Test from another terminal:

```powershell
python scripts\test_client.py 127.0.0.1
```

## Point your clock at this server

**Option A (recommended):** Clock web UI → **Preferences** → Backend URL → your server IP (e.g. `192.168.1.50`) → **Test Connection**.

**Option B:** Local DNS override so `na.blockclockmini.com` resolves to your server IP (Pi-hole, router, dnsmasq).

## Optional: crawl catalog and tag samples from Coinkite

While Coinkite is still online, run the unified crawler (catalog + `get_value` samples for every tag):

```powershell
python scripts\crawl_coinkite.py
python scripts\crawl_coinkite.py --host na.blockclockmini.com
python scripts\crawl_coinkite.py --catalog-only
python scripts\crawl_coinkite.py --values-only --catalog data\catalog_snapshot.json
```

**Output files:**

| File | Contents |
|---|---|
| `data/catalog_snapshot.json` | Groups, common tags, and tag lists per group |
| `data/tag_samples.json` | One `get_value` sample per tag (`static` / `live` / `error`) |
| `data/crawl_report.json` | Run metadata, failures, connection status |

**Exit codes:** `0` = full success, `1` = partial (timeouts/failures), `2` = connection lost mid-crawl.

The values phase prints a scrollable capture log (`Group \ Tag \ Value`) and takes roughly 20–40s for ~273 tags at the default 75ms delay. Use `--quiet` to hide per-line output.

`scripts\crawl_catalog.py` is a deprecated wrapper for `--catalog-only`. Restart the server after updating `catalog_snapshot.json` to load it.

## Supported tags (MVP)

Core tags with live data come from the [Clark Moody dashboard](https://bitcoin.clarkmoody.com/dashboard/) WebSocket snapshot (`cm.*` tags), plus `coinbase.BTC-USD.spot`, `memes.moscow_time`, and `datetime.world.a`.

When Clark Moody is unreachable, the server keeps serving the **last successful snapshot** indefinitely. Tags that have never been fetched live fall back to captured Coinkite samples in `data/tag_samples.json`.

All **28 static group tags** (`static.bitcoin`, `static.b-best`, `static.sell.*`, etc.) are replayed from captured Coinkite samples in `data/tag_samples.json`. Re-run `python scripts\crawl_coinkite.py` to refresh samples; restart the server to pick up a new file.

### Clark Moody live data

| Item | Detail |
|---|---|
| Source | `wss://bitcoin.clarkmoody.com/dashboard/ws` (`mod` + `sta` channels) |
| Refresh | Every 120s by default (`BLOCKCLOCK_CM_REFRESH_SECONDS`) |
| Circuit breaker | **Always on** when CM is enabled — backs off after failures, hard rate cap (30 attempts/hour) |
| Disable CM | `BLOCKCLOCK_CM_ENABLED=0` reverts to CoinGecko + mempool.space for 4 core `cm.*` tags |
| Probe tool | `python scripts\probe_cm_ws.py` dumps a fixture to `tests\fixtures\cm_mod_snapshot.json` |

Key env vars: `BLOCKCLOCK_CM_CIRCUIT_FAILURE_THRESHOLD` (default 3), `BLOCKCLOCK_CM_CIRCUIT_COOLDOWN_SECONDS` (default 900), `BLOCKCLOCK_CM_MAX_ATTEMPTS_PER_HOUR` (default 30), `BLOCKCLOCK_CM_MIN_INTERVAL_SECONDS` (default 60).

Unknown tags (not in the catalog) still return `is_error` on `get_value`. Use `python scripts\audit_tags.py --status SAMPLED` to list tags waiting for a live renderer.

## Implementing missing tags (files to know)

clockblock does **not** aim to live-render every tag in the Coinkite catalog. Most tags are replayed from captured samples so they remain addable on the clock; a smaller set has real renderers; a few are explicit placeholders. If you want live data for a tag that is not implemented yet, start with the files below.

### Tag statuses

| Status | Meaning |
|---|---|
| `OK` | Live renderer in `server/render.py` (listed in `IMPLEMENTED_TAGS`) |
| `PLACEHOLDER` | Stub renderer — returns a fixed layout, not live data (listed in `PLACEHOLDER_TAGS`) |
| `SAMPLED` | Replayed from a Coinkite capture in `data/tag_samples.json` — addable, but not live |
| `MISSING_DATA` | Live renderer exists, but upstream data was unavailable for this request |
| `UNIMPLEMENTED` | In the catalog, but no sample and no renderer (shows error panels) |
| `UNKNOWN` | Not in the catalog at all |

Run `python scripts\audit_tags.py` to classify every catalog tag and write `data\tag_audit.json`. Filter with `--status SAMPLED` or `--group cm` to narrow the list.

### Where groups and tags are defined

| File | What to look for |
|---|---|
| `data/catalog_snapshot.json` | **Full group catalog** from Coinkite: `all_groups`, `common_tags`, and `group_tags` (which tags belong to which group). Loaded at runtime by `server/catalog.py`. Re-crawl with `python scripts\crawl_coinkite.py --catalog-only`. |
| `server/catalog.py` | Built-in fallback catalog (`DEFAULT_GROUPS`, `DEFAULT_GROUP_TAGS`, `COMMON_TAGS`) used when no snapshot exists. `all_known_tags()` is the authoritative set of tags the server recognizes. |
| `data/tag_samples.json` | **Captured `get_value` responses** per tag (`tags.<id>.tag_value`). Tags with `inferred_kind: "static"` are treated as static replay; all other successful samples are used as fallbacks for unimplemented tags. Re-crawl with `python scripts\crawl_coinkite.py`. |
| `server/static_samples.py` | Loads `tag_samples.json`. `get_static_tag_value()` and `get_fallback_tag_value()` are what `render_tag_value()` calls when there is no live branch. |

### Where renderers are implemented

| File | What to look for |
|---|---|
| `server/render.py` | **Primary implementation file.** `render_tag_value()` serves `cm.*` tags from the CM cache when enabled; non-`cm` live tags use explicit branches. Unmatched tags fall through to `get_fallback_tag_value()` (sample replay). |
| `server/data.py` | `MarketSnapshot` and `DataCache` — Clark Moody WebSocket refresh, mandatory circuit breaker, last-good cache |
| `server/cm_client.py` | WebSocket connect/subscribe and `sta` value extraction |
| `server/cm_format.py` | Map Clark Moody labels to `cm.*` tags and format 7-panel `tag_value` dicts |
| `server/cm_circuit.py` | Mandatory circuit breaker and hourly rate cap |
| `server/display_log.py` | `TagStatus` enum and `classify_result()` — maps a rendered value to `OK` / `PLACEHOLDER` / `SAMPLED` / etc. Update if you add a new status category. |
| `server/tag_html.py` | HTML preview for the clock Display UI (derived from `tag_value`). Usually no changes needed for a new tag unless the layout is unusual. |

### Typical workflow to add a live tag

1. **Find the tag** — search `data/catalog_snapshot.json` or run `python scripts\audit_tags.py --status SAMPLED`.
2. **Inspect the target shape** — open `data/tag_samples.json` for that tag's `tag_value` (`contents`, `label`, `number`, etc.).
3. **Add live logic** — in `server/render.py`, add a branch in `render_tag_value()` and register the tag in `IMPLEMENTED_TAGS`. Fetch new data in `server/data.py` if needed.
4. **Verify** — restart the server, request the tag (or run `python scripts\audit_tags.py --status OK`), and check display logs for `status=OK`.

For a stub you do not plan to implement soon, add the tag to `PLACEHOLDER_TAGS` and return a fixed layout (see `halvening.expected` in `render.py`) instead of relying on sample replay.

## Pull protocol commands

| Command | Reply | Purpose |
|---|---|---|
| `get_groups` | `common_tags`, `all_groups` (push) | Group catalog |
| `get_group` | `group_info` | Tags in one group |
| `get_value` | `tag_value` | Rendered value for display |
| `get_html` | `tag_html` | HTML preview for the clock Display UI (generated from `tag_value`) |
| `search` / `find` | `group_info` | Tag search (3+ chars, `-token` excludes) |
| `ping` | `pong` | Heartbeat |

## Display diagnostics

When `BLOCKCLOCK_DISPLAY_LOG=true` (default), each `get_value` request logs a line mirroring what the clock shows:

**Working tag (orange compact display prefix):**
```
2026-08-19 20:06:32 [BTC/USD$69306] uuid=VABSUMHRYA tag=cm.markets.price group=cm/Coinkite Metrics status=OK panels=[/BTC/USD][$][69306][.][  ][  ][  ] number=69306.0 label="Market price of Bitcoin"
```

**Sampled catalog tag (orange prefix, `status=SAMPLED` — addable, not live yet):**
```
2026-08-19 20:06:32 [3am/HERE3am/UTC4am/BST] uuid=VABSUMHRYA tag=datetime.world.b group=datetime/Date/Time status=SAMPLED panels=[/3am/HERE][/3am/UTC][/4am/BST][/11pm/EDT][/10pm/CDT][/8pm/MST][/8pm/PDT] number=null label="World Time (Group B)"
```

**Unknown tag (red `ERROR` prefix):**
```
2026-08-19 20:06:32 ERROR uuid=VABSUMHRYA tag=not.a.real.tag group=unknown/Unknown status=UNKNOWN panels=[-][-][-][-][-][-][-]
```

Field labels (`uuid=`, `tag=`, etc.) are white; values are grey when `BLOCKCLOCK_COLOR_LOG=true` and the terminal supports ANSI (auto-off when not a TTY).

**Bulk audit** (separate from live logs, plain text):

```powershell
python scripts\audit_tags.py
python scripts\audit_tags.py --output data\tag_audit.json
python scripts\audit_tags.py --group cm
python scripts\audit_tags.py --status SAMPLED
```

## Environment

| Variable | Default | Description |
|---|---|---|
| `BLOCKCLOCK_HOST` | `0.0.0.0` | Bind address |
| `BLOCKCLOCK_PORT` | `21021` | TCP port |
| `BLOCKCLOCK_LOG_LEVEL` | `INFO` | Log level |
| `BLOCKCLOCK_DISPLAY_LOG` | `true` | Log each tag value sent to the clock |
| `BLOCKCLOCK_COLOR_LOG` | `true` | ANSI colors in display log lines |
| `BLOCKCLOCK_MAX_CONNECTIONS` | `16` | Max concurrent TCP client sessions |
| `BLOCKCLOCK_HANDSHAKE_TIMEOUT` | `30` | Seconds allowed to complete auth after connect |
| `BLOCKCLOCK_IDLE_TIMEOUT` | `120` | Seconds of idle read before disconnecting a client |
| `BLOCKCLOCK_MAX_UNAUTH_FRAMES` | `3` | Max non-auth frames before disconnecting |

## Security

clockblock speaks the Coinkite pull protocol (cleartext TCP/CBOR on port **21021**). Treat that port as LAN-only:

- **Firewall** port 21021 to trusted hosts (your clock / local network). Do not port-forward it to the internet.
- The ECDSA handshake key is **firmware-shared** across all BLOCKCLOCK mini devices — it proves protocol compatibility, not per-device identity. Anyone who can reach the port and knows the public protocol can authenticate.
- Connection limits, read timeouts, CBOR nesting limits, and input length caps reduce unauthenticated DoS risk, but they are not a substitute for network isolation.
- Clark Moody / CoinGecko fetches use HTTPS/WSS with size caps; override URLs only with trusted `https://` / `wss://` endpoints.

## Acknowledgements

clockblock is an independent project and is not affiliated with Coinkite. It exists so BLOCKCLOCK mini owners can keep using their clocks if Coinkite's cloud backend goes offline.

### Hardware & protocol

| Source | Role |
|---|---|
| [BLOCKCLOCK mini](https://blockclockmini.com/) (Coinkite) | The device this server replaces the cloud backend for. |
| [Coinkite pull backend](https://blockclockmini.com/) (`na.blockclockmini.com:21021`) | Original cloud service. Catalog metadata and static tag samples in `data/` were captured from this backend with `scripts/crawl_coinkite.py`. |
| [dsbaars — Block Clock backend protocol gist](https://gist.github.com/dsbaars/33ace96982773b5dc79d46551f64d467) | Reverse-engineered TCP/CBOR wire spec: framing (`0xBC`), handshake/auth, command set, and `tag_value` shape. Includes `BACKEND_PROTOCOL.md`, `DISPLAY_MODES.md`, and `poc_query_backend.py`. |

### Clock documentation (reference)

| Source | Role |
|---|---|
| [Block Clock Push API](https://blockclockmini.com/api) | Coinkite's documented **local HTTP** API for pushing values directly to the clock on your LAN. Complementary to the pull backend clockblock implements; not required to run this server. |

### Live data APIs

| Source | Role |
|---|---|
| [Clark Moody dashboard WebSocket](https://bitcoin.clarkmoody.com/dashboard/) | Primary live source for `cm.*` tags (one snapshot per refresh) |
| [CoinGecko API](https://www.coingecko.com/en/api) | `coinbase.BTC-USD.spot` fallback price when CM price unavailable |

### Python libraries

[cbor2](https://pypi.org/project/cbor2/) (CBOR framing), [ecdsa](https://pypi.org/project/ecdsa/) (handshake verification), [colorama](https://pypi.org/project/colorama/) (terminal colors), [tzdata](https://pypi.org/project/tzdata/) (timezone data for `datetime.world.a` and `memes.moscow_time`).

### Related community project

[BlockPilot](https://github.com/w3bbd3v/blockpilot) — open-source dashboard that drives the clock via the **Push API** rather than implementing the TCP pull backend. Useful context when comparing push vs. pull architectures; not a dependency of clockblock.
