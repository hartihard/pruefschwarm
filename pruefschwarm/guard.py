"""Limits for what a check may touch: files below one root, hosts on the local network."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from urllib.parse import urlsplit


# Metadata services of cloud machines that use private IPv6 addresses.
METADATA_ADDRESSES = {ipaddress.ip_address("fd00:ec2::254"), ipaddress.ip_address("fd20:ce::254")}


class Blocked(ValueError):
    """The target lies outside the allowed area."""


class Guard:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)

    def path(self, target: str | Path) -> Path:
        """Return the real path, or raise if it leaves the root (also through symlinks)."""
        try:
            real = (self.root / target).resolve()
        except (OSError, ValueError, RuntimeError) as exc:
            raise Blocked(f"invalid path: {exc}") from exc
        # Compares whole path parts: /data/shop-private is not inside /data/shop.
        if not real.is_relative_to(self.root):
            raise Blocked(f"outside of root: {target}")
        return real


def check_local_host(host: str) -> str:
    """Allow localhost and private IP addresses. Other names are never resolved."""
    if host.lower() == "localhost":
        return host
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        raise Blocked(f"host name not allowed: {host!r}") from None
    # ::ffff:8.8.8.8 is just another spelling of 8.8.8.8.
    address = getattr(address, "ipv4_mapped", None) or address
    if getattr(address, "scope_id", None) or address in METADATA_ADDRESSES:
        raise Blocked(f"address not allowed: {host}")
    # Link-local is private too, but it holds the metadata service of cloud machines.
    if not address.is_private or address.is_link_local or address.is_unspecified:
        raise Blocked(f"address is not local: {host}")
    return host


def check_local_url(url: str) -> str:
    # URL parsers disagree about these characters, so the request could go to another host.
    if any(char in url.partition("?")[0] for char in "\\ \t\r\n") or not url.isprintable():
        raise Blocked(f"unusual characters in URL: {url!r}")
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError as exc:
        raise Blocked(f"invalid URL: {exc}") from exc
    if parts.scheme not in ("http", "https") or not host or "%" in parts.netloc:
        raise Blocked(f"not an http(s) URL: {url!r}")
    check_local_host(host)
    return url
