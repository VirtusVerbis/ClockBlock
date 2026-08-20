# My commands (PowerShell)

Project root: `D:\clockblock`

Open a terminal, `cd` there, activate the venv once per session, then run what you need below.

---

## One-time / fresh setup

```powershell
cd D:\clockblock
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

After `requirements.txt` changes:

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## Server

Activate venv, then start (foreground — logs in this window):

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python run.py
```

Stop: `Ctrl+C` in that terminal.

**Restart after code or data file changes** (`catalog_snapshot.json`, `tag_samples.json`, Python under `server/`). There is no separate compile step — stop the server and run `python run.py` again.

Test the server from a **second** terminal:

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python scripts\test_client.py 127.0.0.1
```

Optional env (same session, before `python run.py`):

```powershell
$env:BLOCKCLOCK_HOST = "0.0.0.0"
$env:BLOCKCLOCK_PORT = "21021"
$env:BLOCKCLOCK_LOG_LEVEL = "INFO"
$env:BLOCKCLOCK_DISPLAY_LOG = "true"
$env:BLOCKCLOCK_CM_ENABLED = "1"
```

---

## Crawler (Coinkite catalog + tag samples)

Full crawl (catalog + all tag values — ~20–40s for values):

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python scripts\crawl_coinkite.py
```

Other crawl variants:

```powershell
python scripts\crawl_coinkite.py --host na.blockclockmini.com
python scripts\crawl_coinkite.py --catalog-only
python scripts\crawl_coinkite.py --values-only --catalog data\catalog_snapshot.json
python scripts\crawl_coinkite.py --quiet
python scripts\crawl_coinkite.py --allow-partial
```

Outputs:

| File | Contents |
|------|----------|
| `data\catalog_snapshot.json` | Groups and tag lists |
| `data\tag_samples.json` | One `get_value` sample per tag |
| `data\crawl_report.json` | Run report and failures |

**After a crawl:** restart the server so it reloads `catalog_snapshot.json` / `tag_samples.json`.

Clark Moody WebSocket probe (fixture dump):

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python scripts\probe_cm_ws.py
```

Default output: `tests\fixtures\cm_mod_snapshot.json`

---

## Recompile / verify (tests & audit)

Python does not need a compile step. Use these after editing `server/` or `tests/`:

Run all CM format tests:

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python -m unittest tests.test_cm_format -v
```

Audit every catalog tag (writes `data\tag_audit.json`):

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python scripts\audit_tags.py
```

Useful filters:

```powershell
python scripts\audit_tags.py --group cm
python scripts\audit_tags.py --status SAMPLED
python scripts\audit_tags.py --status OK
python scripts\audit_tags.py --output data\tag_audit.json
```

Tag HTML smoke test:

```powershell
cd D:\clockblock
.\.venv\Scripts\Activate.ps1
python scripts\test_tag_html.py
```

Typical workflow after a code change:

1. `python -m unittest tests.test_cm_format -v`
2. Stop server (`Ctrl+C`) → `python run.py`
3. Optional: `python scripts\audit_tags.py --group cm`

---

## Quick reference

| Task | Command |
|------|---------|
| Activate venv | `.\.venv\Scripts\Activate.ps1` |
| Start server | `python run.py` |
| Restart server | `Ctrl+C` then `python run.py` |
| Test TCP client | `python scripts\test_client.py 127.0.0.1` |
| Crawl Coinkite | `python scripts\crawl_coinkite.py` |
| Crawl catalog only | `python scripts\crawl_coinkite.py --catalog-only` |
| Install deps | `pip install -r requirements.txt` |
| Unit tests | `python -m unittest tests.test_cm_format -v` |
| Tag audit | `python scripts\audit_tags.py` |
| CM WS probe | `python scripts\probe_cm_ws.py` |
