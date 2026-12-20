"""Start the API server: ``uv run python -m app [--reload] [--port 8000]``.

Equivalent to ``uvicorn app.main:app --no-proxy-headers``. Proxy-header
handling is switched off in uvicorn because uvicorn's default trusts
``X-Forwarded-For`` from 127.0.0.1, which is exactly where the Next.js dev
proxy connects from, and Next.js forwards that header unchanged from the
browser. The application resolves client IPs itself, from TRUSTED_PROXY_IPS
(see app/core/client_ip.py).
"""

from __future__ import annotations

import argparse
import os

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        proxy_headers=False,
        server_header=False,
    )


if __name__ == "__main__":
    main()
