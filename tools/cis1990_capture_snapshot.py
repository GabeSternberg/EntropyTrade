"""Capture the documented public Kalshi/NWS snapshot used by every CIS 1990 eval case.

Uses the same bounded, allowlisted fetch and parsing as the live agent. When the machine
must reach the internet through an HTTPS proxy, set CIS1990_PROXY=1 to route the same
allowlisted requests through HTTPS_PROXY. Usage:
    uv run --locked python tools/cis1990_capture_snapshot.py docs/cis1990/eval/snapshots/NAME.json
"""

import asyncio
import json
import os
import ssl
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from entropytrade.agents.course_sources import fetch_course_sources


async def main(path: Path) -> None:
    transport = None
    if os.environ.get("CIS1990_PROXY") == "1":
        context = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE"))
        transport = httpx.AsyncHTTPTransport(
            retries=0, proxy=os.environ["HTTPS_PROXY"], verify=context
        )
    sources = await fetch_course_sources(transport=transport)
    sources["capture"] = {
        "captured_at": datetime.now(UTC).isoformat(),
        "method": "entropytrade.agents.course_sources.fetch_course_sources (anonymous GETs)",
        "proxy": os.environ.get("CIS1990_PROXY") == "1",
    }
    path.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v["status"] for k, v in sources.items() if "status" in v}))


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
