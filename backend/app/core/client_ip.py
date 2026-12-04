"""Resolve the real client IP behind trusted reverse proxies.

``X-Forwarded-For`` is a list each proxy *appends* to: ``client, proxy1, proxy2``.
Anyone can send the header, so only entries added by proxies we trust mean
anything. The algorithm (same as nginx ``real_ip_recursive``):

1. If the TCP peer is not a trusted proxy, the peer *is* the client; the
   header is ignored entirely.
2. Otherwise walk the list from the right, skipping trusted proxies; the first
   untrusted address is the client. Entries to its left were supplied by the
   client and are never used.

Note on Next.js: its rewrite proxy forwards ``X-Forwarded-For`` *unchanged*
(it does not append the browser's address), so Next.js alone can never be a
trustworthy source. In production an edge proxy in front of Next.js (nginx,
a load balancer) must append the client address, and both the edge proxy and
the Next.js server go in ``TRUSTED_PROXY_IPS``.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable

type IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def parse_trusted_proxies(values: Iterable[str]) -> tuple[IPNetwork, ...]:
    """Parse addresses or CIDR ranges (``10.0.0.5``, ``10.0.0.0/8``, ``::1``)."""
    return tuple(ipaddress.ip_network(value.strip(), strict=False) for value in values)


def _parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_trusted(address: str, trusted: tuple[IPNetwork, ...]) -> bool:
    ip = _parse_ip(address)
    return ip is not None and any(ip in network for network in trusted)


def resolve_client_ip(
    peer: str | None, forwarded_for: str | None, trusted: tuple[IPNetwork, ...]
) -> str:
    """Return the client address to use for rate limiting and logging."""
    peer = peer or "unknown"
    if not trusted or not forwarded_for or not _is_trusted(peer, trusted):
        return peer

    hops = [hop.strip() for hop in forwarded_for.split(",") if hop.strip()]
    for hop in reversed(hops):
        if _parse_ip(hop) is None:
            # Garbage in a position a trusted proxy wrote: refuse to guess and
            # fall back to the proxy itself (conservative: shared bucket).
            return peer
        if not _is_trusted(hop, trusted):
            return hop
    # Every hop is a trusted proxy (e.g. an internal health checker).
    return hops[0] if hops else peer
