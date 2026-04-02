from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

import uvicorn

from x402d.config import load_config
from x402d.server import create_app

logger = logging.getLogger("x402d")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="x402d",
        description="Async static file server with x402 paywall support",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("x402d.toml"),
        help="Path to configuration file (default: x402d.toml)",
    )
    return parser.parse_args(argv)


async def serve(config_path: Path) -> None:
    config = load_config(config_path)
    app = create_app(config)

    servers: list[asyncio.Task] = []

    for listener in [config.server.ipv4, config.server.ipv6]:
        if not listener.enabled:
            continue
        uv_config = uvicorn.Config(
            app=app,
            host=listener.host,
            port=listener.port,
            log_level="info",
        )
        server = uvicorn.Server(uv_config)
        servers.append(asyncio.create_task(server.serve()))
        logger.info("Listening on %s:%d", listener.host, listener.port)

    await asyncio.gather(*servers)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )
    args = parse_args(argv)

    if not args.config.exists():
        logger.error("Config file not found: %s", args.config)
        sys.exit(1)

    try:
        asyncio.run(serve(args.config))
    except ValueError as e:
        logger.error("%s", e)
        sys.exit(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
