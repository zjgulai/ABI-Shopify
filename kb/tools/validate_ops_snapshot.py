#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate a local operating-agent snapshot.

The validator is intentionally offline. It reads a JSON snapshot from disk,
checks the minimum schema and privacy boundaries, and optionally writes a
review summary with candidate read-only patrol tasks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


TOP_LEVEL_REQUIRED = [
    "schema_version",
    "evidence_level",
    "source_boundary",
    "time_window",
    "market",
    "currency",
    "targets",
    "constraints",
    "products",
]

BOUNDARY_REQUIRED = [
    "synthetic",
    "real_customer_data",
    "provider_call",
    "shopify_access",
    "ad_platform_access",
    "fulfillment_system_access",
]

CONSTRAINT_REQUIRED = [
    "external_write_allowed",
    "budget_change_requires_approval",
    "shopify_write_requires_approval",
    "customer_pii_included",
    "production_side_effect",
]

PRODUCT_REQUIRED = [
    "sku",
    "category",
    "market",
    "price",
    "gross_margin_rate",
    "inventory",
    "listing",
    "ads",
    "fulfillment",
    "voc",
    "compliance",
]

SENSITIVE_KEY_RE = re.compile(
    r"(email|phone|address|token|password|secret|api[_-]?key|private[_-]?key|"
    r"authorization|cookie|customer_id|order_id|payment)",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate a local sanitized operating-agent JSON snapshot."
    )
    parser.add_argument("snapshot", type=Path, help="Path to snapshot JSON.")
    parser.add_argument("--out", type=Path, help="Optional summary JSON output path.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when warnings are present.",
    )
    return parser.parse_args()


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def nested_get(obj: dict[str, Any], path: str) -> Any:
    cur: Any = obj
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def scan_sensitive(value: Any, path: str = "$") -> list[str]:
    issues: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if SENSITIVE_KEY_RE.search(str(key)):
                issues.append(f"sensitive key is present: {child_path}")
            issues.extend(scan_sensitive(child, child_path))
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            issues.extend(scan_sensitive(item, f"{path}[{idx}]"))
    elif isinstance(value, str) and EMAIL_RE.search(value):
        issues.append(f"email-like value is present: {path}")
    return issues


def validate_boundaries(data: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    boundary = data.get("source_boundary")
    constraints = data.get("constraints")
    if not isinstance(boundary, dict):
        errors.append("source_boundary must be an object")
        return
    if not isinstance(constraints, dict):
        errors.append("constraints must be an object")
        return

    for key in BOUNDARY_REQUIRED:
        if key not in boundary:
            errors.append(f"source_boundary.{key} is required")
    for key in CONSTRAINT_REQUIRED:
        if key not in constraints:
            errors.append(f"constraints.{key} is required")

    if boundary.get("real_customer_data") is not False:
        errors.append("source_boundary.real_customer_data must be false for intake validation")
    if boundary.get("provider_call") is not False:
        errors.append("source_boundary.provider_call must be false")
    if constraints.get("customer_pii_included") is not False:
        errors.append("constraints.customer_pii_included must be false")
    if constraints.get("external_write_allowed") is not False:
        errors.append("constraints.external_write_allowed must be false")
    if constraints.get("production_side_effect") != "none":
        errors.append("constraints.production_side_effect must be 'none'")

    for key in ["shopify_access", "ad_platform_access", "fulfillment_system_access"]:
        if boundary.get(key) is True:
            warnings.append(
                f"source_boundary.{key}=true: confirm the snapshot is an offline sanitized export"
            )


def validate_product(product: Any, idx: int, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(product, dict):
        errors.append(f"products[{idx}] must be an object")
        return
    for key in PRODUCT_REQUIRED:
        if key not in product:
            errors.append(f"products[{idx}].{key} is required")

    sku = product.get("sku")
    if not isinstance(sku, str) or not sku.strip():
        errors.append(f"products[{idx}].sku must be a non-empty string")

    for path in [
        "price",
        "gross_margin_rate",
        "inventory.available_units",
        "inventory.reserved_promo_units",
        "inventory.safety_stock_units",
        "inventory.days_cover",
        "listing.pdp_completion",
        "listing.faq_missing_count",
        "fulfillment.on_time_ship_rate",
        "fulfillment.late_orders",
        "fulfillment.avg_delivery_days",
        "voc.negative_rate",
        "voc.urgent_count",
        "compliance.asset_auth_coverage",
    ]:
        value = nested_get(product, path)
        if value is None:
            errors.append(f"products[{idx}].{path} is required")
        elif not is_number(value):
            errors.append(f"products[{idx}].{path} must be numeric")

    ads = product.get("ads")
    if not isinstance(ads, list):
        errors.append(f"products[{idx}].ads must be a list")
        return
    if not ads:
        warnings.append(f"products[{idx}].ads is empty")
    for ad_idx, ad in enumerate(ads):
        if not isinstance(ad, dict):
            errors.append(f"products[{idx}].ads[{ad_idx}] must be an object")
            continue
        for path in ["platform", "campaign_id", "spend", "revenue", "roas", "ctr", "cvr"]:
            if path not in ad:
                errors.append(f"products[{idx}].ads[{ad_idx}].{path} is required")
        for path in ["spend", "revenue", "roas", "ctr", "cvr"]:
            if path in ad and not is_number(ad[path]):
                errors.append(f"products[{idx}].ads[{ad_idx}].{path} must be numeric")


def make_tasks(data: dict[str, Any]) -> list[dict[str, Any]]:
    targets = data.get("targets", {})
    min_roas = targets.get("min_roas", 2.5)
    min_days = targets.get("min_inventory_days_cover", 7)
    max_voc = targets.get("max_negative_voc_rate", 0.15)
    min_pdp = targets.get("min_pdp_completion", 0.9)
    min_auth = targets.get("min_asset_auth_coverage", 0.95)
    tasks: list[dict[str, Any]] = []

    for product in data.get("products", []):
        if not isinstance(product, dict):
            continue
        sku = product.get("sku", "unknown")
        for ad in product.get("ads", []):
            if isinstance(ad, dict) and is_number(ad.get("roas")) and ad["roas"] < min_roas:
                tasks.append(
                    {
                        "task_type": "ad_roi_review",
                        "sku": sku,
                        "severity": "high" if ad["roas"] < min_roas * 0.7 else "medium",
                        "evidence": {
                            "platform": ad.get("platform"),
                            "campaign_id": ad.get("campaign_id"),
                            "spend": ad.get("spend"),
                            "roas": ad.get("roas"),
                        },
                        "approval_required": True,
                        "allowed_action": "diagnosis_draft_only",
                    }
                )

        inventory = product.get("inventory", {})
        if isinstance(inventory, dict):
            days_cover = inventory.get("days_cover")
            available = inventory.get("available_units")
            reserved = inventory.get("reserved_promo_units", 0)
            safety = inventory.get("safety_stock_units")
            low_cover = is_number(days_cover) and days_cover < min_days
            below_safety = (
                is_number(available)
                and is_number(reserved)
                and is_number(safety)
                and available - reserved < safety
            )
            if low_cover or below_safety:
                tasks.append(
                    {
                        "task_type": "activity_stock_guard",
                        "sku": sku,
                        "severity": "high",
                        "evidence": {
                            "days_cover": days_cover,
                            "available_units": available,
                            "reserved_promo_units": reserved,
                            "safety_stock_units": safety,
                        },
                        "approval_required": True,
                        "allowed_action": "stock_risk_brief_only",
                    }
                )

        listing = product.get("listing", {})
        if isinstance(listing, dict):
            pdp = listing.get("pdp_completion")
            faq_missing = listing.get("faq_missing_count")
            localized = listing.get("localized_assets_ready")
            if (
                (is_number(pdp) and pdp < min_pdp)
                or (is_number(faq_missing) and faq_missing > 0)
                or localized is False
            ):
                tasks.append(
                    {
                        "task_type": "listing_localization_review",
                        "sku": sku,
                        "severity": "medium",
                        "evidence": {
                            "locale": listing.get("locale"),
                            "pdp_completion": pdp,
                            "faq_missing_count": faq_missing,
                            "localized_assets_ready": localized,
                        },
                        "approval_required": False,
                        "allowed_action": "content_gap_brief_only",
                    }
                )

        voc = product.get("voc", {})
        if isinstance(voc, dict):
            negative_rate = voc.get("negative_rate")
            urgent_count = voc.get("urgent_count")
            if (is_number(negative_rate) and negative_rate > max_voc) or (
                is_number(urgent_count) and urgent_count > 0
            ):
                tasks.append(
                    {
                        "task_type": "voc_service_risk_review",
                        "sku": sku,
                        "severity": "high",
                        "evidence": {
                            "negative_rate": negative_rate,
                            "urgent_count": urgent_count,
                            "top_issues": voc.get("top_issues", []),
                        },
                        "approval_required": True,
                        "allowed_action": "risk_register_draft_only",
                    }
                )

        compliance = product.get("compliance", {})
        if isinstance(compliance, dict):
            auth = compliance.get("asset_auth_coverage")
            review_status = compliance.get("claim_review_status")
            risk_terms = compliance.get("risk_terms", [])
            if review_status != "passed" or (is_number(auth) and auth < min_auth) or risk_terms:
                tasks.append(
                    {
                        "task_type": "compliance_claim_asset_review",
                        "sku": sku,
                        "severity": "high",
                        "evidence": {
                            "claim_review_status": review_status,
                            "asset_auth_coverage": auth,
                            "risk_terms": risk_terms,
                        },
                        "approval_required": True,
                        "allowed_action": "manual_review_packet_only",
                    }
                )
    return tasks


def validate(data: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return {
            "status": "blocked_invalid_snapshot",
            "errors": ["snapshot root must be an object"],
            "warnings": [],
        }

    for key in TOP_LEVEL_REQUIRED:
        if key not in data:
            errors.append(f"{key} is required")

    validate_boundaries(data, errors, warnings)
    products = data.get("products")
    if not isinstance(products, list):
        errors.append("products must be a list")
        products = []
    if not products:
        errors.append("products must contain at least one item")

    for idx, product in enumerate(products):
        validate_product(product, idx, errors, warnings)

    sensitive_issues = scan_sensitive(data)
    errors.extend(sensitive_issues)
    tasks = make_tasks(data) if not errors else []
    task_counts = dict(Counter(task["task_type"] for task in tasks))
    boundary = data.get("source_boundary", {}) if isinstance(data, dict) else {}
    constraints = data.get("constraints", {}) if isinstance(data, dict) else {}

    synthetic = bool(boundary.get("synthetic"))
    if errors:
        status = "blocked_invalid_snapshot"
    elif warnings:
        status = "synthetic_intake_ready_with_warnings" if synthetic else "sanitized_intake_ready_with_warnings"
    else:
        status = "synthetic_intake_passed" if synthetic else "sanitized_intake_passed"

    return {
        "status": status,
        "schema_version": data.get("schema_version"),
        "evidence_level": data.get("evidence_level"),
        "errors": errors,
        "warnings": warnings,
        "product_count": len(products),
        "task_count": len(tasks),
        "task_counts_by_type": task_counts,
        "boundary": {
            "synthetic": boundary.get("synthetic"),
            "real_customer_data": boundary.get("real_customer_data"),
            "provider_call": boundary.get("provider_call"),
            "shopify_access": boundary.get("shopify_access"),
            "ad_platform_access": boundary.get("ad_platform_access"),
            "fulfillment_system_access": boundary.get("fulfillment_system_access"),
            "external_write_allowed": constraints.get("external_write_allowed"),
            "customer_pii_included": constraints.get("customer_pii_included"),
            "production_side_effect": constraints.get("production_side_effect"),
        },
        "tasks": tasks,
    }


def main() -> int:
    args = parse_args()
    data = load_json(args.snapshot)
    summary = validate(data)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary["errors"] or (args.strict and summary["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
