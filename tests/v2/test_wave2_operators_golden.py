"""Wave 2 golden tests for deterministic L3 operators: compliance_ops, refine_ops, visual_theme_ops."""

from __future__ import annotations

import base64
import importlib
import importlib.util
import json
import struct
import sys
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OPERATORS_ROOT = REPO_ROOT / "packages" / "operators"
for _path in (str(OPERATORS_ROOT), str(REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from packages.operators.base import (  # noqa: E402
    ContractViolationError,
    OperatorContext,
    validate_operator_input,
)
from packages.operators.compliance_ops import (  # noqa: E402
    METAFIELD_MAX_BYTES,
    CertificationRecord,
    ComplianceOpsOperator,
    ComplianceProductInput,
    ScopedFieldException,
    audit_product_compliance,
    resolve_field_exception,
)
from packages.operators.refine_ops import (  # noqa: E402
    CleaningRecipe,
    RefineOpsOperator,
    apply_recipe,
    cluster_values,
    facet_summary,
    fingerprint_key,
    levenshtein_distance,
    ngram_fingerprint_key,
    reconcile_taxonomy,
    revert_recipe,
)
from packages.operators.visual_theme_ops import (  # noqa: E402
    VisualThemeOpsOperator,
    audit_product_image,
    audit_theme_and_storefront,
)

REF_TIME = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
FUTURE = REF_TIME + timedelta(days=90)
PAST = REF_TIME - timedelta(days=1)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I4s", len(data), chunk_type) + data + struct.pack(">I", crc)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _apply_png_filter(raw_row: bytes, prev_row: bytes, filter_type: int, bpp: int) -> bytes:
    length = len(raw_row)
    if filter_type == 0:
        return bytes([0]) + raw_row
    out = bytearray(length)
    for i in range(length):
        left = raw_row[i - bpp] if i >= bpp else 0
        up = prev_row[i]
        up_left = prev_row[i - bpp] if i >= bpp else 0
        if filter_type == 1:
            out[i] = (raw_row[i] - left) & 0xFF
        elif filter_type == 2:
            out[i] = (raw_row[i] - up) & 0xFF
        elif filter_type == 3:
            out[i] = (raw_row[i] - ((left + up) >> 1)) & 0xFF
        elif filter_type == 4:
            out[i] = (raw_row[i] - _paeth(left, up, up_left)) & 0xFF
        else:
            raise ValueError(f"Unsupported filter_type={filter_type}")
    return bytes([filter_type]) + bytes(out)


def _encode_synthetic_png(
    width: int,
    height: int,
    *,
    color_type: int = 2,
    border_rgb: tuple[int, int, int] = (255, 255, 255),
    center_rgb: tuple[int, int, int] = (30, 57, 50),
    border_px: int = 10,
    filter_type: int = 0,
    pad_chunk_bytes: int = 0,
) -> bytes:
    """Pure-stdlib synthetic PNG generator supporting color types 0/2/3/4/6 and filter types 0..4."""
    palette_chunk = b""
    if color_type == 0:
        bpp = 1
        border_bytes = bytes([border_rgb[0]])
        center_bytes = bytes([center_rgb[0]])
    elif color_type == 2:
        bpp = 3
        border_bytes = bytes(border_rgb)
        center_bytes = bytes(center_rgb)
    elif color_type == 3:
        bpp = 1
        palette_chunk = _png_chunk(b"PLTE", bytes(border_rgb) + bytes(center_rgb))
        border_bytes = b"\x00"
        center_bytes = b"\x01"
    elif color_type == 4:
        bpp = 2
        border_bytes = bytes([border_rgb[0], 255])
        center_bytes = bytes([center_rgb[0], 255])
    elif color_type == 6:
        bpp = 4
        border_bytes = bytes([*border_rgb, 255])
        center_bytes = bytes([*center_rgb, 255])
    else:
        raise ValueError(f"Unsupported color_type={color_type}")

    full_border_row = border_bytes * width
    if width > border_px * 2:
        middle_row = (
            border_bytes * border_px
            + center_bytes * (width - border_px * 2)
            + border_bytes * border_px
        )
    else:
        middle_row = full_border_row

    prev = bytes(width * bpp)
    raw_lines = bytearray()
    for y in range(height):
        row = full_border_row if (y < border_px or y >= height - border_px) else middle_row
        f_type = filter_type if filter_type >= 0 else (y % 5)
        raw_lines.extend(_apply_png_filter(row, prev, f_type, bpp))
        prev = row

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    chunks = [
        b"\x89PNG\r\n\x1a\n",
        _png_chunk(b"IHDR", ihdr),
    ]
    if palette_chunk:
        chunks.append(palette_chunk)
    if pad_chunk_bytes > 0:
        chunks.append(_png_chunk(b"tEXt", b"Comment\x00" + b"A" * pad_chunk_bytes))
    chunks.append(_png_chunk(b"IDAT", zlib.compress(bytes(raw_lines), level=1)))
    chunks.append(_png_chunk(b"IEND", b""))
    return b"".join(chunks)


def _valid_compliance_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "tenant_id": "tnt_momcozy",
        "store_id": "str_momcozy_us",
        "sku": "MC-S12-PRO",
        "entity_gid": "gid://shopify/Product/9001001",
        "product_type": "Wearable Breast Pump",
        "title": "Momcozy S12 Pro Wearable Breast Pump",
        "description": "Hands-free electric breast pump compatible with Spectra 24mm adapters.",
        "price": "139.99",
        "inventory_quantity": 42,
        "target_markets": ["US", "EU"],
        "certifications": [
            {"cert_type": "FDA", "certificate_id": "FDA-2026-001", "market": "US", "expires_at": FUTURE.isoformat()},
            {"cert_type": "CPC", "certificate_id": "CPC-2026-001", "market": "US", "expires_at": FUTURE.isoformat()},
            {"cert_type": "CE", "certificate_id": "CE-2026-001", "market": "EU", "expires_at": FUTURE.isoformat()},
        ],
        "specs": {
            "material": "food-grade silicone",
            "bpa_free": True,
            "suction_mmhg": 300,
        },
        "verified_spec_source": {
            "material": "food-grade silicone",
            "bpa_free": True,
            "suction_mmhg": 300,
        },
        "required_specs": ["material", "bpa_free", "suction_mmhg"],
        "metafields": [
            {"namespace": "custom", "key": "spec_sheet", "value": {"suction_mmhg": 300}},
        ],
        "reference_time": REF_TIME.isoformat(),
    }
    payload.update(overrides)
    return payload


def _clean_theme_payload(**overrides: Any) -> dict[str, Any]:
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Momcozy S12 Pro</title>
  <script src="https://cdn.shopify.com/assets/theme.js" defer></script>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Product",
        "name": "Momcozy S12 Pro Wearable Breast Pump",
        "gtin13": "0697123456789"
      },
      {
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": "Is it BPA-free?"}]
      }
    ]
  }
  </script>
  <script type="application/webmcp+json">
  {"tools": [{"name": "get_product_specs"}]}
  </script>
</head>
<body>
  <p data-pdp-definition>Momcozy S12 Pro is a hands-free wearable electric breast pump made with BPA-free food-grade silicone and 300 mmHg max suction.</p>
  <img src="https://cdn.shopify.com/s12-pro.png" alt="Momcozy S12 Pro wearable breast pump front view">
</body>
</html>"""
    liquid = """
{% comment %}{{ product.featured_image | img_url: '400x' }}{% for x in a %}{% for y in b %}{% endfor %}{% endfor %}{% endcomment %}
<img src="{{ product.featured_image | image_url: width: 1200 }}" alt="{{ product.title }}">
{% for image in product.images %}
  <span>{{ image.alt }}</span>
{% endfor %}
"""
    payload: dict[str, Any] = {
        "liquid_source": liquid,
        "rendered_html": html,
        "has_gtin": True,
        "first_party_hosts": ["cdn.shopify.com"],
        "third_party_script_budget": 0,
        "metafields": [
            {"namespace": "custom", "key": "faq", "value": {"items": ["BPA-free"]}},
        ],
    }
    payload.update(overrides)
    return payload


class TestWave2DualImportCompatibility(unittest.TestCase):
    def test_top_level_and_package_imports_both_work(self) -> None:
        direct_comp = importlib.import_module("compliance_ops")
        direct_refine = importlib.import_module("refine_ops")
        direct_visual = importlib.import_module("visual_theme_ops")
        direct_base = importlib.import_module("base")

        self.assertTrue(hasattr(direct_base, "ContractViolationError"))
        self.assertEqual(direct_comp.ComplianceOpsOperator().describe().domain, "compliance_ops")
        self.assertEqual(direct_refine.RefineOpsOperator().describe().domain, "refine_ops")
        self.assertEqual(direct_visual.VisualThemeOpsOperator().describe().domain, "visual_theme_ops")


class TestWave2ContractViolation(unittest.TestCase):
    def test_missing_required_blank_type_and_extra_fields_rejected(self) -> None:
        # Missing critical key
        missing = _valid_compliance_payload()
        del missing["price"]
        with self.assertRaises(ContractViolationError):
            validate_operator_input(ComplianceProductInput, missing)

        # Blank required string
        with self.assertRaises(ContractViolationError):
            validate_operator_input(ComplianceProductInput, _valid_compliance_payload(title="   "))

        # Bool passed as int / price
        with self.assertRaises(ContractViolationError):
            validate_operator_input(ComplianceProductInput, _valid_compliance_payload(inventory_quantity=True))
        with self.assertRaises(ContractViolationError):
            validate_operator_input(ComplianceProductInput, _valid_compliance_payload(price=False))

        # Extra unknown field forbidden
        with self.assertRaises(ContractViolationError):
            validate_operator_input(
                ComplianceProductInput,
                _valid_compliance_payload(unknown_injected_key="nope"),
            )

        # Cross-tenant payload rejected by operator execute
        op = ComplianceOpsOperator()
        ctx = OperatorContext(tenant_id="tnt_other", store_id="str_momcozy_us")
        with self.assertRaises(ContractViolationError):
            op.execute(ctx, _valid_compliance_payload())

        # Wildcard exception rejected
        with self.assertRaises(ContractViolationError):
            resolve_field_exception(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                entity_attrs={"sku": "FLANGE-KIT-GIFT"},
                rule_code="PRICE_NON_POSITIVE",
                target_field="*",
                exceptions=[],
                reference_time=REF_TIME,
            )


class TestWave2ComplianceOpsGolden(unittest.TestCase):
    def test_golden_pass(self) -> None:
        op = ComplianceOpsOperator()
        ctx = OperatorContext(tenant_id="tnt_momcozy", store_id="str_momcozy_us")
        result = op.execute(ctx, _valid_compliance_payload())
        self.assertEqual(result.status, "PASS")
        self.assertTrue(result.payload["passed"])
        self.assertEqual(result.payload["blocking_violations"], [])
        self.assertEqual(result.payload["waived_violations"], [])

    def test_missing_and_expired_certs_claims_specs_and_128kb(self) -> None:
        oversized_utf8 = "母" * (METAFIELD_MAX_BYTES // 3 + 10)  # > 131072 UTF-8 bytes
        bad = _valid_compliance_payload(
            title="Official Medela Alternative - Cure Mastitis Fast",
            description="Clinically proven to cure mastitis and prevent SIDS. FDA approved treatment. Better than Elvie.",
            certifications=[
                {"cert_type": "FDA", "certificate_id": "FDA-EXP", "market": "US", "expires_at": PAST.isoformat()},
            ],
            specs={"material": "plastic", "bpa_free": True},
            verified_spec_source={"material": "food-grade silicone", "bpa_free": True, "suction_mmhg": 300},
            metafields=[{"namespace": "custom", "key": "huge", "value": oversized_utf8}],
        )
        out = audit_product_compliance(bad)
        self.assertFalse(out.passed)
        codes = {v.rule_code for v in out.blocking_violations}
        self.assertIn("CERT_EXPIRED", codes)
        self.assertIn("CERT_CPC_MISSING", codes)
        self.assertIn("CERT_CE_MISSING", codes)
        self.assertIn("MEDICAL_CLAIM_PROHIBITED", codes)
        self.assertIn("TRADEMARK_INFRINGEMENT_CLAIM", codes)
        self.assertIn("SPEC_PROVENANCE_MISMATCH", codes)
        self.assertIn("SPEC_REQUIRED_MISSING", codes)
        self.assertIn("METAFIELD_128KB_EXCEEDED", codes)
        self.assertGreater(out.metafield_byte_sizes["custom.huge"], METAFIELD_MAX_BYTES)

    def test_r042_gift_sku_4d_exception_decoupling(self) -> None:
        """Golden invariant #R-042: waiving PRICE_NON_POSITIVE on price never masks inventory or medical claims."""
        exc_r042 = ScopedFieldException(
            exception_id="R-042",
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            entity_selector={"sku": "FLANGE-KIT-GIFT"},
            rule_code="PRICE_NON_POSITIVE",
            target_field="price",
            reason_code="PROMO_GIFT_SKU",
            approved_by="ops_lead",
            expires_at=FUTURE,
        )
        gift_payload = _valid_compliance_payload(
            sku="FLANGE-KIT-GIFT",
            title="Flange Kit Gift",
            description="Special gift kit claimed to cure mastitis overnight.",
            price="0",
            inventory_quantity=-2,
            exceptions=[exc_r042.model_dump(mode="json")],
        )
        out = audit_product_compliance(gift_payload)
        self.assertFalse(out.passed)
        waived_codes = [(v.rule_code, v.target_field, v.exception_id) for v in out.waived_violations]
        blocking_codes = {v.rule_code for v in out.blocking_violations}
        self.assertEqual(waived_codes, [("PRICE_NON_POSITIVE", "price", "R-042")])
        self.assertIn("INVENTORY_NEGATIVE", blocking_codes)
        self.assertIn("MEDICAL_CLAIM_PROHIBITED", blocking_codes)
        self.assertNotIn("PRICE_NON_POSITIVE", blocking_codes)

        # Expired exception must NOT waive price
        expired_exc = exc_r042.model_copy(update={"expires_at": REF_TIME})
        resolved = resolve_field_exception(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            entity_attrs={"sku": "FLANGE-KIT-GIFT"},
            rule_code="PRICE_NON_POSITIVE",
            target_field="price",
            exceptions=[expired_exc],
            reference_time=REF_TIME,
        )
        self.assertIsNone(resolved)

        # Cross-store exception must NOT match
        other_store_exc = exc_r042.model_copy(update={"store_id": "str_momcozy_eu"})
        self.assertIsNone(
            resolve_field_exception(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                entity_attrs={"sku": "FLANGE-KIT-GIFT"},
                rule_code="PRICE_NON_POSITIVE",
                target_field="price",
                exceptions=[other_store_exc],
                reference_time=REF_TIME,
            )
        )


class TestWave2RefineOpsGolden(unittest.TestCase):
    def test_facet_summary_exact_counts(self) -> None:
        rows = [
            {"category": "Pump", "bpa_free": True},
            {"category": "Pump", "bpa_free": True},
            {"category": "Bra", "bpa_free": "   "},
            {"category": None, "bpa_free": False},
            {"bpa_free": 1},
        ]
        out = facet_summary({"rows": rows, "fields": ["category", "bpa_free"]})
        self.assertEqual(out.row_count, 5)
        cat = out.facets["category"]
        self.assertEqual(cat.null_or_blank_count, 2)
        self.assertEqual(cat.non_null_count, 3)
        self.assertEqual(cat.unique_count, 2)
        self.assertEqual(cat.value_counts, {"Pump": 2, "Bra": 1})
        # bool True vs int 1 remain distinct in unique_count
        self.assertEqual(out.facets["bpa_free"].unique_count, 3)

    def test_dual_track_clustering_and_edit_distance(self) -> None:
        self.assertEqual(fingerprint_key("Breast-Pump, Wearable!"), fingerprint_key("wearable breast pump"))
        self.assertEqual(ngram_fingerprint_key("Café Pump", n=2), ngram_fingerprint_key("cafe-pump!", n=2))
        self.assertEqual(levenshtein_distance("kitten", "sitting"), 3)

        fp_out = cluster_values(
            {
                "values": ["Breast Pump", "pump, breast!", "Breast-Pump", "Baby Monitor"],
                "method": "fingerprint",
            }
        )
        self.assertEqual(len(fp_out.clusters), 1)
        self.assertEqual(fp_out.clusters[0].total_count, 3)
        self.assertEqual(fp_out.singleton_count, 1)

        ng_out = cluster_values(
            {
                "values": ["Nursing Bra", "nursing-bra!", "Nursing  Bra", "Diaper Bag"],
                "method": "ngram_fingerprint",
                "ngram_size": 2,
            }
        )
        self.assertEqual(len(ng_out.clusters), 1)
        self.assertEqual(ng_out.clusters[0].total_count, 3)

        nn_out = cluster_values(
            {
                "values": ["breast pump", "brest pump", "breast pumps", "bottle warmer"],
                "method": "nearest_neighbor",
                "radius": 2,
            }
        )
        self.assertEqual(len(nn_out.clusters), 1)
        self.assertEqual(set(nn_out.clusters[0].members.keys()), {"breast pump", "brest pump", "breast pumps"})

    def test_cleaning_recipe_json_roundtrip_and_exact_revert(self) -> None:
        rows = [
            {"sku": " S12-1 ", "category": "pump", "flange": "2.4 cm", "volume": "5 fl oz"},
            {"sku": "S12-1", "category": "PUMP", "flange": "24 mm", "volume": "100 ml"},
            {"sku": " BR-9 ", "category": "bra", "flange": "1 in", "volume": "28.3495 g"},
        ]
        recipe_dict = {
            "recipe_id": "rcp-momcozy-clean-01",
            "version": "1.0",
            "operations": [
                {"op": "trim_whitespace", "fields": ["sku"]},
                {"op": "map_values", "field": "category", "mapping": {"pump": "Breast Pump", "bra": "Nursing Bra"}, "case_insensitive": True},
                {"op": "normalize_unit", "field": "flange", "target_unit": "mm"},
                {"op": "normalize_unit", "field": "volume", "target_unit": "ml"},
                {"op": "deduplicate_records", "key_fields": ["sku"], "keep": "first"},
            ],
        }
        recipe = CleaningRecipe.model_validate_json(json.dumps(recipe_dict))
        bundle = apply_recipe(rows, recipe)
        self.assertEqual(bundle.rows_before, 3)
        self.assertEqual(bundle.rows_after, 2)
        self.assertEqual(bundle.removed_duplicate_count, 1)
        self.assertEqual(bundle.after_rows[0]["sku"], "S12-1")
        self.assertEqual(bundle.after_rows[0]["category"], "Breast Pump")
        self.assertEqual(bundle.after_rows[0]["flange"], "24 mm")
        self.assertEqual(bundle.after_rows[0]["volume"], "147.87 ml")
        self.assertEqual(bundle.after_rows[1]["flange"], "25.4 mm")

        # JSON roundtrip + exact restoration
        bundle_json = bundle.model_dump_json()
        restored = revert_recipe(bundle_json)
        self.assertEqual(restored, rows)
        self.assertEqual(json.dumps(restored, ensure_ascii=False), json.dumps(rows, ensure_ascii=False))

        # Tampered checksum rejected
        tampered = bundle.model_copy(update={"before_sha256": "0" * 64})
        with self.assertRaises(ContractViolationError):
            revert_recipe(tampered)

    def test_reconcile_taxonomy_and_operator_dispatch(self) -> None:
        out = reconcile_taxonomy(
            {
                "queries": [
                    "wearable breast pump",
                    "flange replacement kit",
                    "maternity u shaped pregnancy pillow",
                    "quantum spacecraft widget",
                ]
            }
        )
        self.assertEqual(out.total_queries, 4)
        self.assertEqual(out.matches[0].match_type, "exact")
        self.assertEqual(out.matches[0].shopify_taxonomy_id, "gid://shopify/TaxonomyCategory/bt-8-2")
        self.assertEqual(out.matches[1].taxonomy_key, "breast pump parts")
        self.assertTrue(out.matches[2].matched)
        self.assertEqual(out.matches[2].taxonomy_key, "pregnancy pillow")
        self.assertFalse(out.matches[3].matched)

        op = RefineOpsOperator()
        ctx = OperatorContext(tenant_id="tnt_momcozy", store_id="str_momcozy_us")
        res = op.execute(ctx, {"action": "facet_summary", "rows": [{"a": 1}, {"a": None}], "fields": ["a"]})
        self.assertEqual(res.status, "COMPLETED")
        self.assertEqual(res.payload["result"]["facets"]["a"]["null_or_blank_count"], 1)

        with self.assertRaises(ContractViolationError):
            op.execute(ctx, {"action": "unknown_action"})


class TestWave2VisualThemeOpsGolden(unittest.TestCase):
    def test_png_decoder_all_color_types_and_filters(self) -> None:
        for color_type in (0, 2, 3, 4, 6):
            for filter_type in (0, 1, 2, 3, 4):
                with self.subTest(color_type=color_type, filter_type=filter_type):
                    png = _encode_synthetic_png(
                        16,
                        16,
                        color_type=color_type,
                        border_rgb=(255, 255, 255),
                        center_rgb=(20, 40, 30),
                        border_px=2,
                        filter_type=filter_type,
                    )
                    out = audit_product_image(
                        {
                            "image_bytes": png,
                            "min_width": 16,
                            "min_height": 16,
                            "border_thickness_px": 2,
                            "backend": "stdlib_png",
                        }
                    )
                    self.assertTrue(out.passed, f"Unexpected findings: {out.findings}")
                    self.assertEqual(out.image_backend, "stdlib_png")
                    self.assertEqual(out.color_type, color_type)
                    self.assertEqual(out.border_white_ratio, 1.0)

    def test_high_res_pure_vs_low_res_dirty_and_oversized(self) -> None:
        good_png = _encode_synthetic_png(1000, 1000, color_type=2, border_px=4, filter_type=1)
        good_out = audit_product_image({"image_bytes_b64": base64.b64encode(good_png).decode("ascii")})
        self.assertTrue(good_out.passed)
        expected_backend = "pillow" if importlib.util.find_spec("PIL") is not None else "stdlib_png"
        self.assertEqual(good_out.image_backend, expected_backend)
        self.assertEqual(good_out.border_white_ratio, 1.0)
        self.assertEqual(good_out.aspect_ratio, 1.0)

        bad_png = _encode_synthetic_png(
            400,
            200,
            color_type=6,
            border_rgb=(80, 90, 100),
            center_rgb=(30, 57, 50),
            border_px=4,
            filter_type=4,
            pad_chunk_bytes=25_000,
        )
        bad_out = audit_product_image({"image_bytes": bad_png, "max_bytes": 10_000})
        self.assertFalse(bad_out.passed)
        codes = {f.rule_code for f in bad_out.findings}
        self.assertEqual(
            codes,
            {
                "IMAGE_RESOLUTION_TOO_LOW",
                "IMAGE_ASPECT_RATIO_OUT_OF_TOLERANCE",
                "IMAGE_BORDER_NOT_PURE_WHITE",
                "IMAGE_FILE_SIZE_EXCEEDED",
            },
        )

    def test_clean_theme_100_vs_flawed_theme_exact_deductions(self) -> None:
        clean_out = audit_theme_and_storefront(_clean_theme_payload())
        self.assertEqual(clean_out.technical_cro_score, 100)
        self.assertEqual(clean_out.seo_aeo_geo_score, 100)
        self.assertEqual(clean_out.findings, [])
        self.assertTrue(clean_out.webmcp_ready)

        flawed_html = """<!doctype html>
<html>
<head>
  <script src="https://apps.example.com/blocking.js"></script>
</head>
<body>
  <p>Short.</p>
  <img src="https://cdn.shopify.com/no-alt.png">
</body>
</html>"""
        flawed_liquid = """
<img src="{{ product.featured_image | img_url: '500x' }}">
{% for p in collections.all.products %}
  {% for v in p.variants %}
    {{ v.title }}
  {% endfor %}
{% endfor %}
"""
        flawed_out = audit_theme_and_storefront(
            {
                "liquid_source": flawed_liquid,
                "rendered_html": flawed_html,
                "has_gtin": False,
                "third_party_script_budget": 0,
                "metafields": [
                    {"namespace": "custom", "key": "blob", "value": "x" * (METAFIELD_MAX_BYTES + 1)},
                ],
            }
        )
        # Technical/CRO deductions: -20 (blocking head) -15 (img_url) -20 (nested for) -15 (3P script) -15 (128KB) = 15
        self.assertEqual(flawed_out.technical_cro_score, 15)
        # SEO/AEO/GEO deductions: -25 (Product) -15 (FAQPage) -15 (GTIN) -15 (img alt) -15 (PDP def) -15 (WebMCP) = 0
        self.assertEqual(flawed_out.seo_aeo_geo_score, 0)
        codes = {f.rule_code for f in flawed_out.findings}
        self.assertEqual(
            codes,
            {
                "HEAD_RENDER_BLOCKING_SCRIPT",
                "LIQUID_DEPRECATED_IMG_URL",
                "LIQUID_NESTED_FOR_LOOP",
                "THIRD_PARTY_SCRIPT_TAX",
                "METAFIELD_128KB_EXCEEDED",
                "JSONLD_PRODUCT_MISSING",
                "JSONLD_FAQ_MISSING",
                "GTIN_MISSING",
                "IMG_ALT_MISSING",
                "PDP_OPENING_DEFINITION_MISSING",
                "WEBMCP_CONTRACT_MISSING",
            },
        )

        op = VisualThemeOpsOperator()
        ctx = OperatorContext(tenant_id="tnt_momcozy", store_id="str_momcozy_us")
        res = op.execute(ctx, {"action": "audit_theme_and_storefront", **_clean_theme_payload()})
        self.assertEqual(res.status, "PASS")
        self.assertEqual(res.payload["result"]["technical_cro_score"], 100)


if __name__ == "__main__":
    unittest.main()
