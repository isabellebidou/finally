"""Run the demo: `uv run python -m demo [--port 8000]`."""

import argparse
import logging

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="FinAlly live market data demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    print(f"\n  FinAlly market data demo → http://localhost:{args.port}\n")
    # Single worker: the price cache and background task live in this process.
    uvicorn.run("demo.server:app", host=args.host, port=args.port, workers=1)


if __name__ == "__main__":
    main()
