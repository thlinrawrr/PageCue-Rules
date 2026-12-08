#!/usr/bin/env python3
"""Aggregate pagination rules from curated_rules.json, Pagetual, Super-preloader, and AutoPagerize."""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CURATED_PATH = ROOT / "curated_rules.json"
OUTPUT_PATH = ROOT / "rules.json"

PAGETUAL_URL = "https://raw.githubusercontent.com/hoothin/UserScripts/master/Pagetual/pagetualRules.json"
SUPER_PRELOADER_URL = "https://raw.githubusercontent.com/machsix/Super-preloader/master/dist/mydata.json"
AUTOPAGERIZE_URL = "http://wedata.net/databases/AutoPagerize/items.json"

OVERLY_BROAD_PATTERNS = {"^https?://.*", "^https?://.", ".*", "^https?://", "^http://.*"}


def fetch_json(url: str, timeout: int = 20) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "PageCue-Rules-Importer/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def is_valid_regex(pattern: str) -> bool:
    if not pattern or pattern.strip() in OVERLY_BROAD_PATTERNS:
        return False
    try:
        re.compile(pattern)
        return True
    except re.error:
        return False


def is_xpath(expr: str) -> bool:
    stripped = expr.strip()
    return stripped.startswith(("/", "./", "(//", "id("))


def extract_domain_hint(url_pattern: str) -> str:
    m = re.search(r"([a-z0-9-]+(?:\\?\.[a-z0-9-]+)+)", url_pattern, re.IGNORECASE)
    if not m:
        return ""
    return m.group(1).replace("\\.", ".")


def normalize_rule(
    source: str,
    name: str,
    url_pattern: str,
    next_link: str,
    prefer_click: bool = False,
) -> dict[str, Any] | None:
    if not isinstance(url_pattern, str) or not isinstance(next_link, str):
        return None
    url_pattern = url_pattern.strip()
    next_link = next_link.strip()
    if not next_link or not is_valid_regex(url_pattern):
        return None

    rule: dict[str, Any] = {
        "id": f"{source}:{name[:40]}" if name else source,
        "domain": extract_domain_hint(url_pattern),
        "urlPattern": url_pattern,
        "nextSelector": None if is_xpath(next_link) else next_link,
        "nextXPath": next_link if is_xpath(next_link) else None,
        "preferClick": bool(prefer_click),
    }
    return rule


def load_curated() -> list[dict[str, Any]]:
    if not CURATED_PATH.exists():
        return []
    return json.loads(CURATED_PATH.read_text(encoding="utf-8"))


def import_pagetual() -> list[dict[str, Any]]:
    items = fetch_json(PAGETUAL_URL)
    out: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        rule = normalize_rule(
            source="pagetual",
            name=str(item.get("name") or ""),
            url_pattern=item.get("url"),
            next_link=item.get("nextLink"),
            prefer_click=item.get("action") == 1,
        )
        if rule:
            out.append(rule)
    return out


def import_super_preloader() -> list[dict[str, Any]]:
    items = fetch_json(SUPER_PRELOADER_URL)
    out: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        rule = normalize_rule(
            source="super-preloader",
            name=str(item.get("name") or ""),
            url_pattern=item.get("url"),
            next_link=item.get("nextLink"),
            prefer_click=False,
        )
        if rule:
            out.append(rule)
    return out


def import_autopagerize() -> list[dict[str, Any]]:
    items = fetch_json(AUTOPAGERIZE_URL, timeout=15)
    out: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        data = item.get("data") or {}
        if not isinstance(data, dict):
            continue
        rule = normalize_rule(
            source="autopagerize",
            name=str(item.get("name") or ""),
            url_pattern=data.get("url"),
            next_link=data.get("nextLink"),
            prefer_click=False,
        )
        if rule:
            out.append(rule)
    return out


def main() -> None:
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    def add_rules(rules: list[dict[str, Any]], label: str) -> int:
        added = 0
        for r in rules:
            key = (
                r.get("urlPattern") or "",
                r.get("nextSelector") or "",
                r.get("nextXPath") or "",
            )
            if key in seen:
                continue
            seen.add(key)
            merged.append(r)
            added += 1
        print(f"{label}: +{added} rules (total {len(merged)})")
        return added

    add_rules(load_curated(), "curated")

    for name, fn in (
        ("pagetual", import_pagetual),
        ("super-preloader", import_super_preloader),
        ("autopagerize", import_autopagerize),
    ):
        try:
            add_rules(fn(), name)
        except Exception as exc:  # noqa: BLE001
            print(f"{name}: skipped due to error: {exc}")

    payload = {
        "version": 1,
        "updatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(merged),
        "rules": merged,
    }
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(merged)} rules to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
