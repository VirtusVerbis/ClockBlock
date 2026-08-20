# clockblock

Self-hosted pull backend for the [BLOCKCLOCK mini](https://blockclockmini.com/). Implements the TCP/CBOR protocol on port **21021** so your clock can use your server instead of Coinkite's cloud.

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

Core tags with live data: `cm.markets.price`, `cm.blockchain.block_height`, `cm.markets.sats_per_dollar`, `cm.nextblock.median_fee`, `coinbase.BTC-USD.spot`, `memes.moscow_time`, `datetime.world.a`.

All **28 static group tags** (`static.bitcoin`, `static.b-best`, `static.sell.*`, etc.) are replayed from captured Coinkite samples in `data/tag_samples.json`. Re-run `python scripts\crawl_coinkite.py` to refresh those samples; restart the server to pick up a new file.

Other catalog tags return `is_error` until renderers are added.

## Display diagnostics

When `BLOCKCLOCK_DISPLAY_LOG=true` (default), each `get_value` request logs a line mirroring what the clock shows:

**Working tag (orange compact display prefix):**
```
2026-08-19 20:06:32 [BTC/USD$69306] uuid=VABSUMHRYA tag=cm.markets.price group=cm/Coinkite Metrics status=OK panels=[/BTC/USD][$][69306][.][  ][  ][  ] number=69306.0 label="Market price of Bitcoin"
```

**Broken tag (red `ERROR` prefix):**
```
2026-08-19 20:06:32 ERROR uuid=VABSUMHRYA tag=bitstamp.BTC-USD.vwap group=bitstamp/Bitstamp status=UNIMPLEMENTED panels=[-][-][-][-][-][-][-]
```

Field labels (`uuid=`, `tag=`, etc.) are white; values are grey when `BLOCKCLOCK_COLOR_LOG=true` and the terminal supports ANSI (auto-off when not a TTY).

**Bulk audit** (separate from live logs, plain text):

```powershell
python scripts\audit_tags.py
python scripts\audit_tags.py --output data\tag_audit.json
python scripts\audit_tags.py --group cm
python scripts\audit_tags.py --status UNIMPLEMENTED
```

## Environment

| Variable | Default | Description |
|---|---|---|
| `BLOCKCLOCK_HOST` | `0.0.0.0` | Bind address |
| `BLOCKCLOCK_PORT` | `21021` | TCP port |
| `BLOCKCLOCK_LOG_LEVEL` | `INFO` | Log level |
| `BLOCKCLOCK_DISPLAY_LOG` | `true` | Log each tag value sent to the clock |
| `BLOCKCLOCK_COLOR_LOG` | `true` | ANSI colors in display log lines |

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
| [CoinGecko API](https://www.coingecko.com/en/api) | Bitcoin/USD spot price (`cm.markets.price`, `coinbase.BTC-USD.spot`). |
| [mempool.space API](https://mempool.space/docs/api) | Bitcoin block height (`cm.blockchain.block_height`) and recommended feerates (`cm.nextblock.median_fee`). |

### Python libraries

[cbor2](https://pypi.org/project/cbor2/) (CBOR framing), [ecdsa](https://pypi.org/project/ecdsa/) (handshake verification), [colorama](https://pypi.org/project/colorama/) (terminal colors), [tzdata](https://pypi.org/project/tzdata/) (timezone data for `datetime.world.a` and `memes.moscow_time`).

### Related community project

[BlockPilot](https://github.com/w3bbd3v/blockpilot) — open-source dashboard that drives the clock via the **Push API** rather than implementing the TCP pull backend. Useful context when comparing push vs. pull architectures; not a dependency of clockblock.
