"""Deprecated: use crawl_coinkite.py instead."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> None:
    print(
        "WARNING: crawl_catalog.py is deprecated. Use scripts/crawl_coinkite.py instead.",
        file=sys.stderr,
    )
    script = Path(__file__).resolve().parent / "crawl_coinkite.py"
    cmd = [sys.executable, str(script), "--catalog-only", *sys.argv[1:]]
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
