from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class NetworkInfo:
    name: str
    kind: str  # "evm" or "svm"
    environment: str  # "mainnet" or "testnet"


SUPPORTED_NETWORKS: dict[str, NetworkInfo] = {
    "eip155:8453": NetworkInfo("Base", "evm", "mainnet"),
    "eip155:84532": NetworkInfo("Base Sepolia", "evm", "testnet"),
    "eip155:137": NetworkInfo("Polygon", "evm", "mainnet"),
    "eip155:1": NetworkInfo("Ethereum", "evm", "mainnet"),
    "eip155:42161": NetworkInfo("Arbitrum One", "evm", "mainnet"),
    "eip155:10": NetworkInfo("Optimism", "evm", "mainnet"),
    "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp": NetworkInfo("Solana", "svm", "mainnet"),
    "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1": NetworkInfo("Solana Devnet", "svm", "testnet"),
}

DEFAULT_NETWORK = "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
DEFAULT_FACILITATOR_URL = "https://x402.org/facilitator"


def parse_price(price_str: str) -> int:
    """Parse a price string like '$0.01' into USDC smallest units (6 decimals)."""
    s = price_str.strip().lstrip("$")
    try:
        amount = Decimal(s)
    except Exception:
        raise ValueError(f"Invalid price: {price_str!r}")
    return int(amount * Decimal("1000000"))


@dataclass(frozen=True)
class RouteConfig:
    path: str
    price: str
    pay_to: str | None = None


@dataclass(frozen=True)
class ListenerConfig:
    enabled: bool
    host: str
    port: int


@dataclass(frozen=True)
class ServerConfig:
    document_root: str
    ipv4: ListenerConfig
    ipv6: ListenerConfig


@dataclass(frozen=True)
class X402Config:
    pay_to: str
    facilitator_url: str = DEFAULT_FACILITATOR_URL
    network: str = DEFAULT_NETWORK
    routes: list[RouteConfig] = field(default_factory=list)


@dataclass(frozen=True)
class Config:
    server: ServerConfig
    x402: X402Config


def load_config(path: Path) -> Config:
    """Load and validate configuration from a TOML file."""
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    server_raw = raw.get("server", {})
    ipv4_raw = server_raw.get("ipv4", {})
    ipv6_raw = server_raw.get("ipv6", {})

    ipv4 = ListenerConfig(
        enabled=ipv4_raw.get("enabled", True),
        host=ipv4_raw.get("host", "0.0.0.0"),
        port=ipv4_raw.get("port", 8402),
    )
    ipv6 = ListenerConfig(
        enabled=ipv6_raw.get("enabled", False),
        host=ipv6_raw.get("host", "::"),
        port=ipv6_raw.get("port", 8402),
    )

    if not ipv4.enabled and not ipv6.enabled:
        raise ValueError("At least one listener (IPv4 or IPv6) must be enabled")

    document_root = server_raw.get("document_root", "./public")
    if not Path(document_root).is_dir():
        raise ValueError(f"document_root does not exist: {document_root}")

    server = ServerConfig(document_root=document_root, ipv4=ipv4, ipv6=ipv6)

    x402_raw = raw.get("x402", {})
    network = x402_raw.get("network", DEFAULT_NETWORK)
    if network not in SUPPORTED_NETWORKS:
        raise ValueError(
            f"Unsupported network: {network!r}. "
            f"Valid networks: {', '.join(sorted(SUPPORTED_NETWORKS))}"
        )

    routes = []
    for r in x402_raw.get("routes", []):
        parse_price(r["price"])
        routes.append(
            RouteConfig(
                path=r["path"],
                price=r["price"],
                pay_to=r.get("pay_to"),
            )
        )

    if "pay_to" not in x402_raw:
        raise ValueError("x402.pay_to is required")

    x402 = X402Config(
        pay_to=x402_raw["pay_to"],
        facilitator_url=x402_raw.get("facilitator_url", DEFAULT_FACILITATOR_URL),
        network=network,
        routes=routes,
    )

    return Config(server=server, x402=x402)
