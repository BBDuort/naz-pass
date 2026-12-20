from dataclasses import dataclass
from enum import IntEnum
import re

from . import engine


MIN_MATCH_LENGTH = 3
COMMON_SUFFIX_PARTS = {"ac", "co", "com", "edu", "gov", "net", "org"}
COUNTRY_SUFFIX_LENGTH = 2
HOST_TOKEN = re.compile(r"(?<![\w.@/-])(?:https?://)?([\w.-]+)(?![\w.@-])")
WORD_BOUNDARY = r"[\w.@/-]"


@dataclass(frozen=True)
class Target:
    hwnd: int
    pid: int
    title: str
    process: str
    elevated: bool | None
    uipi: bool = False


class Match(IntEnum):
    NONE = 0
    LABEL = 1
    PROCESS = 2
    STEM = 3
    HOST = 4


def accounts(node):
    if node["type"] == "account":
        yield node
    else:
        for child in node["children"]:
            yield from accounts(child)


def domain_stem(host):
    *parents, suffix = host.split(".")
    if suffix.isdigit() or host.startswith("["):
        return ""
    if len(suffix) == COUNTRY_SUFFIX_LENGTH and parents and parents[-1] in COMMON_SUFFIX_PARTS:
        parents.pop()
    return parents[-1] if parents else suffix


def strong(value):
    return sum(ch.isalnum() for ch in value) >= MIN_MATCH_LENGTH


def rank_accounts(root, target):
    title = target.title.casefold()
    hosts = {match.rstrip(".") for match in HOST_TOKEN.findall(title)}
    executable = target.process.casefold().removesuffix(".exe")

    def score(account):
        label = account["label"].strip().casefold()
        result = Match.NONE
        if strong(label):
            if strong(executable) and label.removesuffix(".exe") == executable:
                result = Match.PROCESS
            elif re.search(rf"(?<!{WORD_BOUNDARY}){re.escape(label)}(?!{WORD_BOUNDARY})", title):
                result = Match.LABEL
        for value in account.get("uris", ()):
            uri = engine.normalize_uri(value)
            if not uri or uri.scheme == engine.account_uris.APP_SCHEME:
                continue
            host = uri.host
            if strong(host) and host in hosts:
                return Match.HOST
            stem = domain_stem(host)
            if strong(stem):
                if stem in hosts:
                    result = max(result, Match.STEM)
                elif stem == executable:
                    result = max(result, Match.PROCESS)
        return result

    return sorted(accounts(root), key=score, reverse=True)


def search_accounts(ranked, query):
    text = query.strip().casefold()
    return [item for item in ranked if any(
        text in field.casefold() for field in (item["label"], item["identifier"], *item.get("uris", ()))
    )]
