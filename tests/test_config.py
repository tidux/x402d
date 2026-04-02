import pytest
from pathlib import Path
from textwrap import dedent


def write_toml(tmp_path: Path, content: str) -> Path:
    """Write TOML content to a temp file and return the path."""
    doc_root = tmp_path / "public"
    doc_root.mkdir()
    p = tmp_path / "x402d.toml"
    p.write_text(dedent(content))
    return p


class TestLoadConfig:
    def test_minimal_config(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'public'}"

            [server.ipv4]
            enabled = true
            host = "127.0.0.1"
            port = 9000

            [server.ipv6]
            enabled = false
            host = "::"
            port = 9000

            [x402]
            pay_to = "SomeAddress"
            """,
        )
        config = load_config(cfg_path)
        assert config.server.document_root == str(tmp_path / "public")
        assert config.server.ipv4.enabled is True
        assert config.server.ipv4.host == "127.0.0.1"
        assert config.server.ipv4.port == 9000
        assert config.server.ipv6.enabled is False
        assert config.x402.network == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
        assert config.x402.pay_to == "SomeAddress"
        assert config.x402.routes == []

    def test_config_with_routes(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'public'}"

            [server.ipv4]
            enabled = true
            host = "0.0.0.0"
            port = 8402

            [server.ipv6]
            enabled = false
            host = "::"
            port = 8402

            [x402]
            pay_to = "DefaultAddr"
            network = "eip155:84532"

            [[x402.routes]]
            path = "/premium/*"
            price = "$0.01"

            [[x402.routes]]
            path = "/reports/annual.pdf"
            price = "$1.00"
            pay_to = "OverrideAddr"
            """,
        )
        config = load_config(cfg_path)
        assert len(config.x402.routes) == 2
        assert config.x402.routes[0].path == "/premium/*"
        assert config.x402.routes[0].price == "$0.01"
        assert config.x402.routes[0].pay_to is None
        assert config.x402.routes[1].pay_to == "OverrideAddr"

    def test_invalid_network_raises(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'public'}"

            [server.ipv4]
            enabled = true
            host = "0.0.0.0"
            port = 8402

            [server.ipv6]
            enabled = false
            host = "::"
            port = 8402

            [x402]
            pay_to = "Addr"
            network = "eip155:999999"
            """,
        )
        with pytest.raises(ValueError, match="Unsupported network"):
            load_config(cfg_path)

    def test_missing_document_root_raises(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'nonexistent'}"

            [server.ipv4]
            enabled = true
            host = "0.0.0.0"
            port = 8402

            [server.ipv6]
            enabled = false
            host = "::"
            port = 8402

            [x402]
            pay_to = "Addr"
            """,
        )
        with pytest.raises(ValueError, match="document_root"):
            load_config(cfg_path)

    def test_no_listeners_enabled_raises(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'public'}"

            [server.ipv4]
            enabled = false
            host = "0.0.0.0"
            port = 8402

            [server.ipv6]
            enabled = false
            host = "::"
            port = 8402

            [x402]
            pay_to = "Addr"
            """,
        )
        with pytest.raises(ValueError, match="At least one .* must be enabled"):
            load_config(cfg_path)

    def test_missing_pay_to_raises(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'public'}"

            [server.ipv4]
            enabled = true
            host = "0.0.0.0"
            port = 8402

            [server.ipv6]
            enabled = false
            host = "::"
            port = 8402

            [x402]
            network = "eip155:84532"
            """,
        )
        with pytest.raises(ValueError, match="x402.pay_to is required"):
            load_config(cfg_path)

    def test_invalid_route_price_raises(self, tmp_path: Path):
        from x402d.config import load_config

        cfg_path = write_toml(
            tmp_path,
            f"""\
            [server]
            document_root = "{tmp_path / 'public'}"

            [server.ipv4]
            enabled = true
            host = "0.0.0.0"
            port = 8402

            [server.ipv6]
            enabled = false
            host = "::"
            port = 8402

            [x402]
            pay_to = "Addr"

            [[x402.routes]]
            path = "/premium/*"
            price = "free"
            """,
        )
        with pytest.raises(ValueError, match="Invalid price"):
            load_config(cfg_path)


class TestParsePrice:
    def test_dollar_string(self):
        from x402d.config import parse_price

        assert parse_price("$0.01") == 10000
        assert parse_price("$1.00") == 1000000
        assert parse_price("$0.001") == 1000

    def test_plain_number_string(self):
        from x402d.config import parse_price

        assert parse_price("0.50") == 500000

    def test_invalid_price_raises(self):
        from x402d.config import parse_price

        with pytest.raises(ValueError):
            parse_price("free")


class TestSupportedNetworks:
    def test_all_networks_present(self):
        from x402d.config import SUPPORTED_NETWORKS

        assert "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1" in SUPPORTED_NETWORKS
        assert "eip155:8453" in SUPPORTED_NETWORKS
        assert "eip155:84532" in SUPPORTED_NETWORKS
        assert "eip155:137" in SUPPORTED_NETWORKS
        assert "eip155:1" in SUPPORTED_NETWORKS
        assert "eip155:42161" in SUPPORTED_NETWORKS
        assert "eip155:10" in SUPPORTED_NETWORKS
        assert "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp" in SUPPORTED_NETWORKS

    def test_network_metadata(self):
        from x402d.config import SUPPORTED_NETWORKS

        sol_dev = SUPPORTED_NETWORKS["solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"]
        assert sol_dev.name == "Solana Devnet"
        assert sol_dev.kind == "svm"
        assert sol_dev.environment == "testnet"

        base = SUPPORTED_NETWORKS["eip155:8453"]
        assert base.name == "Base"
        assert base.kind == "evm"
        assert base.environment == "mainnet"
