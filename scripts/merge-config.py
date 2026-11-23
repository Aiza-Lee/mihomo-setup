#!/usr/bin/env python3
"""Merge subscription proxies/groups/rules with local custom-rules.yaml."""

import argparse
import os
import yaml


def dedupe_rules(rules):
    """Preserve order while removing duplicate rule strings."""
    seen = set()
    result = []
    for item in rules:
        if not isinstance(item, str):
            continue
        key = item.strip()
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result


def detect_match_target(rules):
    """Extract the fallback proxy group name from the trailing MATCH rule."""
    for item in reversed(rules):
        s = str(item).strip()
        if s.upper().startswith("MATCH,"):
            parts = s.split(",", 1)
            if len(parts) == 2 and parts[1].strip():
                return parts[1].strip()
    return "DIRECT"


def render_rules(rule_list, match_target):
    """Substitute {MATCH_TARGET} placeholder in custom rules."""
    return [str(r).replace("{MATCH_TARGET}", match_target) for r in rule_list]


def merge_rules(sub_rules, custom_cfg, match_target):
    """Insert prepend rules at top and append_before_match rules before GEOIP,CN / MATCH."""
    prepend = render_rules(custom_cfg.get("prepend") or [], match_target)
    append_before_match = render_rules(custom_cfg.get("append_before_match") or [], match_target)

    # Separate trailing GEOIP,CN / MATCH fallback rules from subscription rules
    tail_idx = len(sub_rules)
    for idx in range(len(sub_rules) - 1, -1, -1):
        upper = str(sub_rules[idx]).strip().upper()
        if upper.startswith("MATCH,") or upper.startswith("GEOIP,CN,"):
            tail_idx = idx
        else:
            break

    head_rules = list(sub_rules[:tail_idx])
    tail_rules = list(sub_rules[tail_idx:])

    merged = prepend + head_rules + append_before_match + tail_rules
    return dedupe_rules(merged)


def merge_nameserver_policy(existing_policy, sub_policy, custom_policy, match_target):
    """Order custom direct DNS policies before broad geosite rules and route DoH via proxy."""
    merged = {}
    if isinstance(custom_policy, dict):
        merged.update(custom_policy)

    # Fresh subscription entries can rotate DNS endpoints and credentials.
    for src in (sub_policy, existing_policy):
        if not isinstance(src, dict):
            continue
        for k, v in src.items():
            if k in merged:
                continue
            if k == "geosite:geolocation-!cn,gfw" and isinstance(v, list) and match_target != "DIRECT":
                patched = []
                for ns in v:
                    s = str(ns)
                    if s.startswith("https://") and ("1.1.1.1" in s or "8.8.8.8" in s) and "#" not in s:
                        patched.append(f"{s}#{match_target}")
                    else:
                        patched.append(s)
                merged[k] = patched
            else:
                merged[k] = v
    return merged


def main():
    parser = argparse.ArgumentParser(description="Merge Mihomo subscription and custom rules")
    parser.add_argument("--sub", required=True, help="Path to downloaded subscription YAML")
    parser.add_argument("--config", required=True, help="Path to target config.yaml")
    parser.add_argument("--custom", default="", help="Path to custom-rules.yaml (optional)")
    parser.add_argument("--sub-url", default="", help="Subscription URL to persist in proxy-providers")
    args = parser.parse_args()

    with open(args.sub, "r", encoding="utf-8") as f:
        sub = yaml.safe_load(f) or {}

    if os.path.exists(args.config):
        with open(args.config, "r", encoding="utf-8") as f:
            cur = yaml.safe_load(f) or {}
    else:
        cur = {}

    custom_cfg = {}
    if args.custom and os.path.exists(args.custom):
        with open(args.custom, "r", encoding="utf-8") as f:
            custom_cfg = yaml.safe_load(f) or {}

    if sub.get("proxies"):
        cur["proxies"] = sub["proxies"]
    if sub.get("proxy-groups"):
        cur["proxy-groups"] = sub["proxy-groups"]

    base_rules = sub.get("rules") or cur.get("rules") or []
    match_target = detect_match_target(base_rules)
    cur["rules"] = merge_rules(base_rules, custom_cfg, match_target)

    cur.setdefault("dns", {})
    sub_policy = sub["dns"].get("nameserver-policy") if isinstance(sub.get("dns"), dict) else None
    cur["dns"]["nameserver-policy"] = merge_nameserver_policy(
        cur["dns"].get("nameserver-policy"),
        sub_policy,
        custom_cfg.get("dns_nameserver_policy"),
        match_target,
    )

    if args.sub_url:
        if not isinstance(cur.get("proxy-providers"), dict):
            cur["proxy-providers"] = {}
        if "my-subscription" not in cur["proxy-providers"]:
            cur["proxy-providers"]["my-subscription"] = {
                "type": "http",
                "path": "./providers/my-subscription.yaml",
                "interval": 86400,
                "health-check": {
                    "enable": True,
                    "interval": 300,
                    "url": "https://www.gstatic.com/generate_204",
                },
            }
        cur["proxy-providers"]["my-subscription"]["url"] = args.sub_url

    with open(args.config, "w", encoding="utf-8") as f:
        yaml.dump(cur, f, allow_unicode=True, sort_keys=False)


if __name__ == "__main__":
    main()
