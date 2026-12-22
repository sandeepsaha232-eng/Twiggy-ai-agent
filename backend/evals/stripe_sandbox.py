"""Serve Twiggy Stripe test checkout on loopback with a disposable SQLite DB."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766, choices=range(1024, 65536), metavar="1024–65535")
    args = parser.parse_args()
    key = os.getenv("STRIPE_SECRET_KEY") or os.getenv("STRIPE_API_KEY")
    if key and not key.startswith(("sk_test_", "rk_test_")):
        parser.error("A Stripe test-mode credential is required. Remove the live key from this shell.")
    origin = f"http://127.0.0.1:{args.port}"
    with tempfile.TemporaryDirectory(prefix="twiggy-stripe-") as scratch:
        env = os.environ | {
            "DATABASE_URL": f"sqlite:///{Path(scratch) / 'stripe.db'}",
            "LLM_API_KEY": "",
            "STRIPE_TEST_PAYMENTS": "true",
            "STRIPE_TEST_USE_CLI": "true",
            "DISABLE_ORDER_PLACEMENT": "true",
            "ENABLE_EVAL_TOKEN": "true",
            "AUTO_SEED_SYNTHETIC": "true",
            "TWIGGY_MANUAL_EVAL_CASE": "",
            "GENIE_MCP_URL": f"{origin}/mcp",
            "MCP_RESOURCE_URL": f"{origin}/mcp",
            "MCP_ISSUER_URL": origin,
            "MCP_ALLOWED_HOSTS": f"127.0.0.1:{args.port},localhost:{args.port}",
            "MCP_ALLOWED_ORIGINS": f"{origin},http://localhost:{args.port}",
        }
        print(f"Stripe test payments only | {origin} | Disposable synthetic database", flush=True)
        with subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(args.port)],
            cwd=ROOT, env=env,
        ) as server:
            try:
                return server.wait()
            except KeyboardInterrupt:
                server.terminate()
                return server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
