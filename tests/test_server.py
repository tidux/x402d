import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock

from httpx import ASGITransport, AsyncClient
from starlette.requests import Request
from starlette.responses import JSONResponse

from x402d.config import (
    Config,
    ServerConfig,
    ListenerConfig,
    X402Config,
    RouteConfig,
)


def make_config(tmp_path: Path, routes: list[RouteConfig] | None = None) -> Config:
    """Create a Config pointing at a tmp document root."""
    doc_root = tmp_path / "public"
    doc_root.mkdir(exist_ok=True)
    return Config(
        server=ServerConfig(
            document_root=str(doc_root),
            ipv4=ListenerConfig(enabled=True, host="127.0.0.1", port=9000),
            ipv6=ListenerConfig(enabled=False, host="::", port=9000),
        ),
        x402=X402Config(
            pay_to="TestAddr",
            network="solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
            routes=routes or [],
        ),
    )


def _fake_payment_middleware(routes, server, paywall_config=None, paywall_provider=None, sync_facilitator_on_start=True):
    """Return a middleware that returns 402 for routes matching the configured patterns."""
    import re

    # Parse route patterns into (verb, regex) pairs
    compiled = []
    for pattern in routes:
        parts = pattern.split(None, 1)
        if len(parts) == 2:
            verb, path = parts[0].upper(), parts[1]
        else:
            verb, path = "*", pattern
        regex_pattern = "^" + re.escape(path).replace(r"\*", ".*?") + "$"
        compiled.append((verb, re.compile(regex_pattern, re.IGNORECASE)))

    async def middleware(request: Request, call_next):
        for verb, regex in compiled:
            if (verb == "*" or verb == request.method.upper()) and regex.match(request.url.path):
                return JSONResponse(
                    content={"error": "Payment required"},
                    status_code=402,
                    headers={"payment-required": "test"},
                )
        return await call_next(request)

    return middleware


@pytest.mark.asyncio
class TestCreateApp:
    async def test_serves_static_file(self, tmp_path: Path):
        from x402d.server import create_app

        doc_root = tmp_path / "public"
        doc_root.mkdir(exist_ok=True)
        (doc_root / "hello.txt").write_text("hello world")

        config = make_config(tmp_path)
        app = create_app(config)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/hello.txt")
            assert resp.status_code == 200
            assert resp.text == "hello world"

    async def test_returns_404_for_missing_file(self, tmp_path: Path):
        from x402d.server import create_app

        config = make_config(tmp_path)
        app = create_app(config)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/nonexistent.txt")
            assert resp.status_code == 404

    async def test_paywall_returns_402(self, tmp_path: Path):
        from x402d.server import create_app

        doc_root = tmp_path / "public"
        doc_root.mkdir(exist_ok=True)
        premium_dir = doc_root / "premium"
        premium_dir.mkdir()
        (premium_dir / "secret.txt").write_text("paid content")

        config = make_config(
            tmp_path,
            routes=[RouteConfig(path="/premium/*", price="$0.01")],
        )

        with patch(
            "x402.http.middleware.fastapi.payment_middleware",
            side_effect=_fake_payment_middleware,
        ):
            app = create_app(config)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/premium/secret.txt")
            assert resp.status_code == 402
            assert "payment-required" in resp.headers

    async def test_non_paywalled_route_serves_normally(self, tmp_path: Path):
        from x402d.server import create_app

        doc_root = tmp_path / "public"
        doc_root.mkdir(exist_ok=True)
        (doc_root / "free.txt").write_text("free content")

        config = make_config(
            tmp_path,
            routes=[RouteConfig(path="/premium/*", price="$0.01")],
        )

        with patch(
            "x402.http.middleware.fastapi.payment_middleware",
            side_effect=_fake_payment_middleware,
        ):
            app = create_app(config)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/free.txt")
            assert resp.status_code == 200
            assert resp.text == "free content"


@pytest.mark.asyncio
async def test_full_config_to_app(tmp_path: Path):
    """Integration test: load TOML config, create app, serve a static file."""
    from x402d.config import load_config
    from x402d.server import create_app

    doc_root = tmp_path / "public"
    doc_root.mkdir()
    (doc_root / "index.html").write_text("<h1>Welcome</h1>")

    config_content = f"""\
[server]
document_root = "{doc_root}"

[server.ipv4]
enabled = true
host = "127.0.0.1"
port = 9999

[server.ipv6]
enabled = false
host = "::"
port = 9999

[x402]
pay_to = "TestAddr"
"""
    cfg_path = tmp_path / "x402d.toml"
    cfg_path.write_text(config_content)

    config = load_config(cfg_path)
    app = create_app(config)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/index.html")
        assert resp.status_code == 200
        assert "<h1>Welcome</h1>" in resp.text
