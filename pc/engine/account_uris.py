from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address
import re


APP_SCHEME = "androidapp"
DEFAULT_PORTS = {"http": 80, "https": 443}
MAX_PORT = 65535
MAX_HOST_LENGTH = 253
MAX_LABEL_LENGTH = 63
PACKAGE_PART = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
DNS_LABEL = re.compile(r"[A-Za-z0-9-]+")
NUMERIC_LABEL = re.compile(r"(?:[0-9]+|0x[0-9a-f]*)")
PREFIX = re.compile(r"([A-Za-z]+)://")
AUTHORITY = re.compile(r"(\[[0-9A-Fa-f:]+]|[A-Za-z0-9.-]+)(?::([0-9]+))?")
INVALID_INPUT = re.compile(r'[\s\x00-\x1f\x7f-\x9f\ud800-\udfff\\"<>^`{}|]|%(?![0-9A-Fa-f]{2})')


@dataclass(frozen=True)
class AccountUri:
    scheme: str
    host: str
    port: int | None = None


def _web_host(value):
    if value.startswith("["):
        try:
            return f"[{IPv6Address(value[1:-1]).exploded}]"
        except ValueError:
            return None
    host = value.removesuffix(".").lower()
    if len(host) > MAX_HOST_LENGTH:
        return None
    labels = host.split(".")
    if NUMERIC_LABEL.fullmatch(labels[-1]):
        try:
            return str(IPv4Address(host))
        except ValueError:
            return None
    if all(len(label) <= MAX_LABEL_LENGTH and DNS_LABEL.fullmatch(label)
           and not label.startswith("-") and not label.endswith("-") for label in labels):
        return host
    return None


def normalize_uri(value: str) -> AccountUri | None:
    if not isinstance(value, str) or INVALID_INPUT.search(value) or value.count("#") > 1:
        return None
    prefix = PREFIX.match(value)
    scheme = prefix[1].lower() if prefix else ""
    target = value[prefix.end():] if prefix else value
    if scheme == APP_SCHEME:
        if all(PACKAGE_PART.fullmatch(part) for part in target.split(".")):
            return AccountUri(scheme, target)
        return None
    if scheme and scheme not in DEFAULT_PORTS:
        return None
    authority = re.split(r"[/#?]", target, maxsplit=1)[0]
    match = AUTHORITY.fullmatch(authority)
    if not match or not (host := _web_host(match[1])):
        return None
    port = None
    if match[2]:
        digits = match[2].lstrip("0")
        if not digits or len(digits) > len(str(MAX_PORT)) or int(digits) > MAX_PORT:
            return None
        port = int(digits)
    return AccountUri(scheme, host, None if port == DEFAULT_PORTS.get(scheme) else port)


def uri_matches(saved: str, target: str) -> bool:
    entry = normalize_uri(saved)
    request = normalize_uri(target)
    if not entry or not request or entry.port != request.port:
        return False
    if entry.scheme != request.scheme and not (entry.scheme == "" and request.scheme == "https"):
        return False
    if entry.host == request.host:
        return True
    return (entry.scheme != APP_SCHEME and "." in entry.host and not entry.host.rsplit(".", 1)[-1].isdigit()
            and request.host.endswith("." + entry.host))
