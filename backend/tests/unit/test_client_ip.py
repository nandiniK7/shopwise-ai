"""Tests for trusted-proxy client IP resolution (app/core/client_ip.py)."""

from __future__ import annotations

import pytest

from app.core.client_ip import parse_trusted_proxies, resolve_client_ip

NEXT_SERVER = "10.0.0.5"
EDGE_PROXY = "10.0.0.9"
TRUSTED = parse_trusted_proxies([NEXT_SERVER, EDGE_PROXY])


def test_without_trusted_proxies_the_peer_is_the_client() -> None:
    assert resolve_client_ip("203.0.113.7", "198.51.100.1", ()) == "203.0.113.7"


def test_forwarded_for_from_an_untrusted_peer_is_ignored() -> None:
    # A client talking to us directly cannot pick its own address.
    assert resolve_client_ip("203.0.113.7", "1.2.3.4", TRUSTED) == "203.0.113.7"


def test_rightmost_untrusted_hop_is_the_client() -> None:
    # Browser 198.51.100.1 sent a forged "1.2.3.4"; the edge appended the real
    # address; Next.js forwarded the header unchanged.
    header = "1.2.3.4, 198.51.100.1, 10.0.0.9"
    assert resolve_client_ip(NEXT_SERVER, header, TRUSTED) == "198.51.100.1"


def test_forged_entries_cannot_be_chosen_by_adding_more_of_them() -> None:
    header = "9.9.9.9, 8.8.8.8, 198.51.100.1"
    assert resolve_client_ip(NEXT_SERVER, header, TRUSTED) == "198.51.100.1"


def test_trusted_peer_without_header_is_used_as_is() -> None:
    assert resolve_client_ip(NEXT_SERVER, None, TRUSTED) == NEXT_SERVER
    assert resolve_client_ip(NEXT_SERVER, " , ", TRUSTED) == NEXT_SERVER


def test_garbage_written_after_a_trusted_hop_falls_back_to_the_peer() -> None:
    assert resolve_client_ip(NEXT_SERVER, "198.51.100.1, not-an-ip", TRUSTED) == NEXT_SERVER


def test_all_hops_trusted_returns_the_leftmost() -> None:
    assert resolve_client_ip(NEXT_SERVER, f"{EDGE_PROXY}, {NEXT_SERVER}", TRUSTED) == EDGE_PROXY


def test_cidr_ranges_and_ipv6_are_supported() -> None:
    trusted = parse_trusted_proxies(["10.0.0.0/8", "::1"])
    assert resolve_client_ip("::1", "2001:db8::7", trusted) == "2001:db8::7"
    assert resolve_client_ip("10.1.2.3", "198.51.100.1, 10.9.9.9", trusted) == "198.51.100.1"


@pytest.mark.parametrize("peer", [None, "testclient", "unix:/tmp/sock"])
def test_non_ip_peers_are_never_trusted(peer: str | None) -> None:
    assert resolve_client_ip(peer, "1.2.3.4", TRUSTED) == (peer or "unknown")
