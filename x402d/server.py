from __future__ import annotations

from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from x402.http import HTTPFacilitatorClient, FacilitatorConfig, RouteConfig as X402RouteConfig, PaymentOption
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.server import x402ResourceServer
from x402.mechanisms.evm.exact import ExactEvmServerScheme
from x402.mechanisms.svm.exact import ExactSvmServerScheme

from x402d.config import Config, SUPPORTED_NETWORKS


def _build_x402_server(config: Config) -> x402ResourceServer:
    """Create and configure the x402 resource server."""
    facilitator = HTTPFacilitatorClient(
        FacilitatorConfig(url=config.x402.facilitator_url)
    )
    server = x402ResourceServer(facilitator)

    network = config.x402.network
    network_info = SUPPORTED_NETWORKS[network]

    if network_info.kind == "evm":
        server.register(network, ExactEvmServerScheme())
    else:
        server.register(network, ExactSvmServerScheme())

    # Initialization (fetching /supported from facilitator) is handled lazily
    # by PaymentMiddlewareASGI on the first protected request.
    return server


def _build_routes(config: Config) -> dict[str, X402RouteConfig]:
    """Build the x402 routes dict from config."""
    routes: dict[str, X402RouteConfig] = {}
    for route in config.x402.routes:
        pay_to = route.pay_to or config.x402.pay_to
        key = f"GET {route.path}"
        routes[key] = X402RouteConfig(
            accepts=PaymentOption(
                scheme="exact",
                pay_to=pay_to,
                price=route.price,
                network=config.x402.network,
            ),
        )
    return routes


def create_app(config: Config) -> Starlette:
    """Create the Starlette application with x402 middleware and static files."""
    routes = [
        Mount("/", app=StaticFiles(directory=config.server.document_root), name="static"),
    ]

    app = Starlette(routes=routes)

    if config.x402.routes:
        x402_server = _build_x402_server(config)
        x402_routes = _build_routes(config)
        app.add_middleware(
            PaymentMiddlewareASGI,
            routes=x402_routes,
            server=x402_server,
        )

    return app
