"""视觉与主题规范算子引擎：纯标准库 PNG 解码（可选 Pillow）与 Liquid/HTML 双轨评分。"""

from __future__ import annotations

import base64
import io
import json
import re
import struct
import zlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
else:
    from base import ContractViolationError, validate_operator_input

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
METAFIELD_MAX_BYTES = 131_072  # 128 KiB UTF-8 byte ceiling

_COLOR_TYPE_CHANNELS: dict[int, int] = {
    0: 1,  # Grayscale
    2: 3,  # Truecolor RGB
    3: 1,  # Indexed palette
    4: 2,  # Grayscale + Alpha
    6: 4,  # Truecolor RGBA
}

_VALID_BIT_DEPTHS: dict[int, set[int]] = {
    0: {1, 2, 4, 8, 16},
    2: {8, 16},
    3: {1, 2, 4, 8},
    4: {8, 16},
    6: {8, 16},
}

_LIQUID_BLOCK_RE = re.compile(r"\{%-?\s*(.*?)\s*-?%\}", re.DOTALL)
_LIQUID_OUTPUT_RE = re.compile(r"\{\{-?\s*(.*?)\s*-?\}\}", re.DOTALL)
_DEPRECATED_IMG_URL_RE = re.compile(r"\|\s*img_url\b")
_GTIN_KEYS = ("gtin", "gtin8", "gtin12", "gtin13", "gtin14")


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class VisualThemeFinding(_StrictModel):
    """视觉或主题巡检单条确定性发现。"""

    rule_code: str = Field(min_length=1)
    dimension: Literal["product_image", "technical_cro", "seo_aeo_geo"]
    severity: Literal["BLOCKING", "WARNING"]
    penalty: int = Field(ge=0)
    message: str = Field(min_length=1)
    evidence: str | None = None


# ---------------------------------------------------------------------------
# 1) Pure-stdlib PNG Decoder (color types 0/2/3/4/6, filter types 0..4)
# ---------------------------------------------------------------------------


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_scanline(
    filter_type: int,
    raw_row: bytes,
    prev_row: bytearray,
    bpp: int,
) -> bytearray:
    length = len(raw_row)
    out = bytearray(length)
    if filter_type == 0:  # None
        out[:] = raw_row
    elif filter_type == 1:  # Sub
        for i in range(length):
            left = out[i - bpp] if i >= bpp else 0
            out[i] = (raw_row[i] + left) & 0xFF
    elif filter_type == 2:  # Up
        for i in range(length):
            out[i] = (raw_row[i] + prev_row[i]) & 0xFF
    elif filter_type == 3:  # Average
        for i in range(length):
            left = out[i - bpp] if i >= bpp else 0
            up = prev_row[i]
            out[i] = (raw_row[i] + ((left + up) >> 1)) & 0xFF
    elif filter_type == 4:  # Paeth
        for i in range(length):
            left = out[i - bpp] if i >= bpp else 0
            up = prev_row[i]
            up_left = prev_row[i - bpp] if i >= bpp else 0
            out[i] = (raw_row[i] + _paeth_predictor(left, up, up_left)) & 0xFF
    else:
        raise ContractViolationError(f"Unsupported PNG filter type: {filter_type}")
    return out


def _sample_to_u8(val: int, bit_depth: int) -> int:
    if bit_depth == 8:
        return val
    if bit_depth == 16:
        return val >> 8
    max_val = (1 << bit_depth) - 1
    return (val * 255 + max_val // 2) // max_val


def _decode_row_rgba(
    row: bytearray,
    width: int,
    color_type: int,
    bit_depth: int,
    palette: list[tuple[int, int, int]] | None,
    trns_palette_alpha: list[int] | None,
    trns_gray: int | None,
    trns_rgb: tuple[int, int, int] | None,
    x_indices: range | list[int],
) -> list[tuple[int, int, int, int]]:
    pixels: list[tuple[int, int, int, int]] = []
    if color_type == 3:
        if palette is None:
            raise ContractViolationError("Indexed PNG (color_type=3) missing PLTE chunk")
        mask = (1 << bit_depth) - 1
        samples_per_byte = 8 // bit_depth
        for x in x_indices:
            if bit_depth == 8:
                idx = row[x]
            else:
                byte_val = row[x // samples_per_byte]
                shift = 8 - bit_depth * ((x % samples_per_byte) + 1)
                idx = (byte_val >> shift) & mask
            if idx >= len(palette):
                raise ContractViolationError(f"PNG palette index out of bounds: {idx}")
            r, g, b = palette[idx]
            a = trns_palette_alpha[idx] if trns_palette_alpha and idx < len(trns_palette_alpha) else 255
            pixels.append((r, g, b, a))
    elif color_type == 0:
        if bit_depth < 8:
            mask = (1 << bit_depth) - 1
            samples_per_byte = 8 // bit_depth
            for x in x_indices:
                byte_val = row[x // samples_per_byte]
                shift = 8 - bit_depth * ((x % samples_per_byte) + 1)
                raw = (byte_val >> shift) & mask
                v = _sample_to_u8(raw, bit_depth)
                a = 0 if (trns_gray is not None and raw == trns_gray) else 255
                pixels.append((v, v, v, a))
        elif bit_depth == 8:
            for x in x_indices:
                raw = row[x]
                a = 0 if (trns_gray is not None and raw == trns_gray) else 255
                pixels.append((raw, raw, raw, a))
        else:
            for x in x_indices:
                offset = x * 2
                raw = (row[offset] << 8) | row[offset + 1]
                v = raw >> 8
                a = 0 if (trns_gray is not None and raw == trns_gray) else 255
                pixels.append((v, v, v, a))
    elif color_type == 2:
        if bit_depth == 8:
            for x in x_indices:
                offset = x * 3
                r, g, b = row[offset], row[offset + 1], row[offset + 2]
                a = 0 if (trns_rgb is not None and (r, g, b) == trns_rgb) else 255
                pixels.append((r, g, b, a))
        else:
            for x in x_indices:
                offset = x * 6
                rr = (row[offset] << 8) | row[offset + 1]
                gg = (row[offset + 2] << 8) | row[offset + 3]
                bb = (row[offset + 4] << 8) | row[offset + 5]
                a = 0 if (trns_rgb is not None and (rr, gg, bb) == trns_rgb) else 255
                pixels.append((rr >> 8, gg >> 8, bb >> 8, a))
    elif color_type == 4:
        if bit_depth == 8:
            for x in x_indices:
                offset = x * 2
                v, a = row[offset], row[offset + 1]
                pixels.append((v, v, v, a))
        else:
            for x in x_indices:
                offset = x * 4
                v, a = row[offset], row[offset + 2]
                pixels.append((v, v, v, a))
    elif color_type == 6:
        if bit_depth == 8:
            for x in x_indices:
                offset = x * 4
                pixels.append((row[offset], row[offset + 1], row[offset + 2], row[offset + 3]))
        else:
            for x in x_indices:
                offset = x * 8
                pixels.append((row[offset], row[offset + 2], row[offset + 4], row[offset + 6]))
    else:  # pragma: no cover - validated at IHDR parse
        raise ContractViolationError(f"Unsupported PNG color type: {color_type}")
    return pixels


def _pillow_available() -> bool:
    try:
        import PIL.Image  # type: ignore[import-not-found]  # noqa: F401

        return True
    except Exception:
        return False


def _is_white_pixel(
    rgba: tuple[int, int, int, int],
    threshold: int,
    alpha_transparent_as_white: bool,
) -> bool:
    r, g, b, a = rgba
    if a < 128:
        return alpha_transparent_as_white
    return r >= threshold and g >= threshold and b >= threshold and a >= 250


def _decode_and_measure_border_stdlib(
    data: bytes,
    *,
    border_thickness_px: int,
    white_channel_threshold: int,
    alpha_transparent_as_white: bool,
) -> tuple[int, int, int, int, float]:
    """纯标准库流式解码 PNG，返回 (width, height, color_type, bit_depth, border_white_ratio)。"""
    if not data.startswith(PNG_SIGNATURE):
        raise ContractViolationError("Invalid PNG signature")

    pos = len(PNG_SIGNATURE)
    width = height = bit_depth = color_type = 0
    saw_ihdr = False
    saw_iend = False
    palette: list[tuple[int, int, int]] | None = None
    trns_palette_alpha: list[int] | None = None
    trns_gray: int | None = None
    trns_rgb: tuple[int, int, int] | None = None
    idat_chunks: list[bytes] = []

    while pos < len(data):
        if pos + 8 > len(data):
            raise ContractViolationError("Truncated PNG chunk header")
        length, chunk_type = struct.unpack(">I4s", data[pos : pos + 8])
        pos += 8
        if pos + length + 4 > len(data):
            raise ContractViolationError(f"Truncated PNG chunk body for {chunk_type!r}")
        chunk_data = data[pos : pos + length]
        pos += length
        expected_crc = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4
        actual_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise ContractViolationError(f"PNG CRC mismatch in chunk {chunk_type!r}")

        if chunk_type == b"IHDR":
            if length != 13:
                raise ContractViolationError("Invalid PNG IHDR chunk length")
            width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(
                ">IIBBBBB", chunk_data
            )
            if width <= 0 or height <= 0:
                raise ContractViolationError("PNG dimensions must be positive")
            if color_type not in _COLOR_TYPE_CHANNELS or bit_depth not in _VALID_BIT_DEPTHS[color_type]:
                raise ContractViolationError(
                    f"Unsupported PNG color_type={color_type} / bit_depth={bit_depth}"
                )
            if compression != 0 or filter_method != 0:
                raise ContractViolationError("Unsupported PNG compression or filter method")
            if interlace != 0:
                raise ContractViolationError("Interlaced PNG is not supported by stdlib_png backend")
            saw_ihdr = True
        elif chunk_type == b"PLTE":
            if length == 0 or length % 3 != 0:
                raise ContractViolationError("Invalid PNG PLTE chunk length")
            palette = [
                (chunk_data[i], chunk_data[i + 1], chunk_data[i + 2])
                for i in range(0, length, 3)
            ]
        elif chunk_type == b"tRNS":
            if color_type == 3:
                trns_palette_alpha = list(chunk_data)
            elif color_type == 0 and length == 2:
                trns_gray = struct.unpack(">H", chunk_data)[0]
            elif color_type == 2 and length == 6:
                trns_rgb = struct.unpack(">HHH", chunk_data)
        elif chunk_type == b"IDAT":
            idat_chunks.append(chunk_data)
        elif chunk_type == b"IEND":
            saw_iend = True
            break

    if not saw_ihdr or not saw_iend or not idat_chunks:
        raise ContractViolationError("Incomplete PNG structure (missing IHDR, IDAT, or IEND)")

    try:
        raw_stream = zlib.decompress(b"".join(idat_chunks))
    except zlib.error as exc:
        raise ContractViolationError(f"Corrupt PNG IDAT zlib stream: {exc}") from exc

    channels = _COLOR_TYPE_CHANNELS[color_type]
    bits_per_pixel = channels * bit_depth
    row_bytes = (width * bits_per_pixel + 7) // 8
    bpp = max(1, (bits_per_pixel + 7) // 8)
    expected_len = height * (1 + row_bytes)
    if len(raw_stream) != expected_len:
        raise ContractViolationError(
            f"Unexpected PNG decoded stream length: expected {expected_len}, got {len(raw_stream)}"
        )

    prev_row = bytearray(row_bytes)
    thickness = min(border_thickness_px, max(1, min(width, height) // 2))
    side_xs = sorted(set(range(thickness)) | set(range(max(0, width - thickness), width)))
    all_xs = range(width)

    border_total = 0
    border_white = 0
    offset = 0
    for y in range(height):
        filter_type = raw_stream[offset]
        scanline = raw_stream[offset + 1 : offset + 1 + row_bytes]
        offset += 1 + row_bytes
        curr_row = _unfilter_scanline(filter_type, scanline, prev_row, bpp)
        prev_row = curr_row

        is_top_or_bottom = y < thickness or y >= height - thickness
        xs_to_check = all_xs if is_top_or_bottom else side_xs
        rgba_pixels = _decode_row_rgba(
            curr_row,
            width,
            color_type,
            bit_depth,
            palette,
            trns_palette_alpha,
            trns_gray,
            trns_rgb,
            xs_to_check,
        )
        border_total += len(rgba_pixels)
        border_white += sum(
            1
            for px in rgba_pixels
            if _is_white_pixel(px, white_channel_threshold, alpha_transparent_as_white)
        )

    ratio = (border_white / border_total) if border_total > 0 else 0.0
    return width, height, color_type, bit_depth, round(ratio, 6)


def _decode_and_measure_border_pillow(
    data: bytes,
    *,
    border_thickness_px: int,
    white_channel_threshold: int,
    alpha_transparent_as_white: bool,
) -> tuple[int, int, int | None, int | None, float]:
    from PIL import Image  # type: ignore[import-not-found]

    with Image.open(io.BytesIO(data)) as img:
        rgba = img.convert("RGBA")
        width, height = rgba.size
        pixels = rgba.load()
        thickness = min(border_thickness_px, max(1, min(width, height) // 2))
        border_total = 0
        border_white = 0
        for y in range(height):
            if y < thickness or y >= height - thickness:
                xs: Any = range(width)
            else:
                xs = sorted(set(range(thickness)) | set(range(max(0, width - thickness), width)))
            for x in xs:
                border_total += 1
                if _is_white_pixel(pixels[x, y], white_channel_threshold, alpha_transparent_as_white):
                    border_white += 1
        ratio = (border_white / border_total) if border_total > 0 else 0.0
        return width, height, None, None, round(ratio, 6)


# ---------------------------------------------------------------------------
# 2) Product Image Audit
# ---------------------------------------------------------------------------


class ProductImageAuditRequest(_StrictModel):
    image_bytes: bytes | None = None
    image_bytes_b64: str | None = None
    image_path: str | None = None
    min_width: int = Field(default=1000, ge=1)
    min_height: int = Field(default=1000, ge=1)
    target_aspect_ratio: float = Field(default=1.0, gt=0)
    aspect_ratio_tolerance: float = Field(default=0.05, ge=0.0, le=1.0)
    min_border_white_ratio: float = Field(default=0.90, ge=0.0, le=1.0)
    white_channel_threshold: int = Field(default=245, ge=0, le=255)
    alpha_transparent_as_white: bool = False
    max_bytes: int = Field(default=2 * 1024 * 1024, ge=1)
    border_thickness_px: int = Field(default=2, ge=1, le=50)
    backend: Literal["auto", "stdlib_png", "pillow"] = "auto"

    @model_validator(mode="after")
    def _validate_single_source(self) -> ProductImageAuditRequest:
        sources = [
            self.image_bytes is not None,
            self.image_bytes_b64 is not None,
            self.image_path is not None,
        ]
        if sum(sources) != 1:
            raise ValueError("Provide exactly one of image_bytes, image_bytes_b64, or image_path")
        if self.image_path is not None and not self.image_path.strip():
            raise ValueError("image_path must not be blank")
        if self.image_bytes_b64 is not None and not self.image_bytes_b64.strip():
            raise ValueError("image_bytes_b64 must not be blank")
        return self


class ProductImageAuditOutput(_StrictModel):
    passed: bool
    image_backend: Literal["stdlib_png", "pillow"]
    width: int
    height: int
    color_type: int | None
    bit_depth: int | None
    file_size_bytes: int
    aspect_ratio: float
    border_white_ratio: float
    findings: list[VisualThemeFinding]


def _load_image_bytes(req: ProductImageAuditRequest) -> bytes:
    if req.image_bytes is not None:
        return req.image_bytes
    if req.image_bytes_b64 is not None:
        try:
            return base64.b64decode(req.image_bytes_b64, validate=True)
        except Exception as exc:
            raise ContractViolationError(f"Invalid base64 image payload: {exc}") from exc
    assert req.image_path is not None
    if req.image_path.startswith(("http://", "https://")):
        raise ContractViolationError("Network URLs are forbidden; pass local image_path or bytes")
    path = Path(req.image_path)
    if not path.is_file():
        raise ContractViolationError(f"Image file not found: {req.image_path}")
    return path.read_bytes()


def audit_product_image(
    raw_request: ProductImageAuditRequest | dict[str, Any],
) -> ProductImageAuditOutput:
    """确定性巡检商品主图分辨率、纵横比、边缘纯白率与字节上限。"""
    req = validate_operator_input(ProductImageAuditRequest, raw_request)
    data = _load_image_bytes(req)
    file_size = len(data)

    use_pillow = req.backend == "pillow" or (req.backend == "auto" and _pillow_available())
    if use_pillow:
        if not _pillow_available():
            raise ContractViolationError("Requested backend 'pillow' is not installed")
        backend: Literal["stdlib_png", "pillow"] = "pillow"
        width, height, color_type, bit_depth, border_white_ratio = _decode_and_measure_border_pillow(
            data,
            border_thickness_px=req.border_thickness_px,
            white_channel_threshold=req.white_channel_threshold,
            alpha_transparent_as_white=req.alpha_transparent_as_white,
        )
    else:
        backend = "stdlib_png"
        width, height, color_type, bit_depth, border_white_ratio = _decode_and_measure_border_stdlib(
            data,
            border_thickness_px=req.border_thickness_px,
            white_channel_threshold=req.white_channel_threshold,
            alpha_transparent_as_white=req.alpha_transparent_as_white,
        )

    aspect_ratio = round(width / height, 6)
    findings: list[VisualThemeFinding] = []

    if width < req.min_width or height < req.min_height:
        findings.append(
            VisualThemeFinding(
                rule_code="IMAGE_RESOLUTION_TOO_LOW",
                dimension="product_image",
                severity="BLOCKING",
                penalty=25,
                message=f"Image resolution {width}x{height} is below minimum {req.min_width}x{req.min_height}.",
                evidence=f"{width}x{height}",
            )
        )
    if abs(aspect_ratio - req.target_aspect_ratio) > req.aspect_ratio_tolerance:
        findings.append(
            VisualThemeFinding(
                rule_code="IMAGE_ASPECT_RATIO_OUT_OF_TOLERANCE",
                dimension="product_image",
                severity="BLOCKING",
                penalty=20,
                message=(
                    f"Aspect ratio {aspect_ratio} deviates from target {req.target_aspect_ratio} "
                    f"by more than {req.aspect_ratio_tolerance}."
                ),
                evidence=str(aspect_ratio),
            )
        )
    if border_white_ratio < req.min_border_white_ratio:
        findings.append(
            VisualThemeFinding(
                rule_code="IMAGE_BORDER_NOT_PURE_WHITE",
                dimension="product_image",
                severity="BLOCKING",
                penalty=25,
                message=(
                    f"Border white/light purity ratio {border_white_ratio:.4f} is below "
                    f"threshold {req.min_border_white_ratio:.4f}."
                ),
                evidence=f"{border_white_ratio:.4f}",
            )
        )
    if file_size > req.max_bytes:
        findings.append(
            VisualThemeFinding(
                rule_code="IMAGE_FILE_SIZE_EXCEEDED",
                dimension="product_image",
                severity="BLOCKING",
                penalty=15,
                message=f"Image byte size {file_size} exceeds ceiling {req.max_bytes}.",
                evidence=str(file_size),
            )
        )

    return ProductImageAuditOutput(
        passed=len(findings) == 0,
        image_backend=backend,
        width=width,
        height=height,
        color_type=color_type,
        bit_depth=bit_depth,
        file_size_bytes=file_size,
        aspect_ratio=aspect_ratio,
        border_white_ratio=border_white_ratio,
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 3) Dual-Track Liquid + Rendered HTML Storefront Audit
# ---------------------------------------------------------------------------


class _StorefrontHTMLParser(HTMLParser):
    """标准库 HTML 解析器，收集 head 脚本、第三方脚本、JSON-LD、图片 alt 与 WebMCP 标记。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_head = False
        self.in_script = False
        self.in_p = False
        self.script_attrs: dict[str, str | None] = {}
        self.script_chunks: list[str] = []
        self.p_attrs: dict[str, str | None] = {}
        self.p_chunks: list[str] = []

        self.head_scripts: list[dict[str, str | None]] = []
        self.all_external_scripts: list[str] = []
        self.jsonld_blocks: list[str] = []
        self.webmcp_blocks: list[str] = []
        self.webmcp_attr_detected = False
        self.img_total = 0
        self.img_missing_alt = 0
        self.paragraphs: list[tuple[dict[str, str | None], str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): v for k, v in attrs}
        if "data-webmcp-tool" in attr_map or "data-webmcp-manifest" in attr_map:
            self.webmcp_attr_detected = True

        if t == "head":
            self.in_head = True
        elif t == "script":
            self.in_script = True
            self.script_attrs = attr_map
            self.script_chunks = []
            src = attr_map.get("src")
            if src and src.strip():
                self.all_external_scripts.append(src.strip())
            if self.in_head:
                self.head_scripts.append(attr_map)
        elif t == "img":
            self.img_total += 1
            alt_val = attr_map.get("alt")
            if alt_val is None or not alt_val.strip():
                self.img_missing_alt += 1
        elif t == "p":
            self.in_p = True
            self.p_attrs = attr_map
            self.p_chunks = []
        elif t == "link":
            rel = (attr_map.get("rel") or "").lower()
            if "webmcp" in rel:
                self.webmcp_attr_detected = True

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() in {"script", "p"}:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "head":
            self.in_head = False
        elif t == "script" and self.in_script:
            script_type = (self.script_attrs.get("type") or "").strip().lower()
            body = "".join(self.script_chunks).strip()
            if script_type == "application/ld+json" and body:
                self.jsonld_blocks.append(body)
            elif script_type == "application/webmcp+json" and body:
                self.webmcp_blocks.append(body)
            elif "webmcp" in body.lower():
                if "registertool" in body.lower() or "window.webmcp" in body.lower() or "navigator.modelcontext" in body.lower():
                    self.webmcp_attr_detected = True
            self.in_script = False
            self.script_attrs = {}
            self.script_chunks = []
        elif t == "p" and self.in_p:
            text = " ".join("".join(self.p_chunks).split())
            self.paragraphs.append((self.p_attrs, text))
            self.in_p = False
            self.p_attrs = {}
            self.p_chunks = []

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.script_chunks.append(data)
        elif self.in_p:
            self.p_chunks.append(data)


def _strip_liquid_comments(liquid_source: str) -> str:
    tokens = _LIQUID_BLOCK_RE.split(liquid_source)
    out: list[str] = []
    in_comment = False
    for idx, part in enumerate(tokens):
        is_tag = idx % 2 == 1
        if is_tag:
            keyword = part.strip().split(None, 1)[0].lower() if part.strip() else ""
            if keyword == "comment":
                in_comment = True
            elif keyword == "endcomment":
                in_comment = False
            elif not in_comment:
                out.append(f"{{% {part} %}}")
        elif not in_comment:
            out.append(part)
    return "".join(out)


def _analyze_liquid(liquid_source: str) -> tuple[bool, int]:
    """返回 (uses_deprecated_img_url, max_for_loop_nesting_depth)。"""
    cleaned = _strip_liquid_comments(liquid_source)
    uses_img_url = any(
        _DEPRECATED_IMG_URL_RE.search(expr) for expr in _LIQUID_OUTPUT_RE.findall(cleaned)
    )
    depth = 0
    max_depth = 0
    for tag in _LIQUID_BLOCK_RE.findall(cleaned):
        stripped = tag.strip()
        if not stripped:
            continue
        keyword = stripped.split(None, 1)[0].lower()
        if keyword == "for":
            depth += 1
            if depth > max_depth:
                max_depth = depth
        elif keyword == "endfor" and depth > 0:
            depth -= 1
    return uses_img_url, max_depth


def _extract_jsonld_info(blocks: list[str]) -> tuple[set[str], bool]:
    """递归解析 JSON-LD @type 集合与是否存在 Product GTIN 字段。"""
    types: set[str] = set()
    has_gtin = False

    def walk(node: Any, in_product: bool = False) -> None:
        nonlocal has_gtin
        if isinstance(node, list):
            for item in node:
                walk(item, in_product=in_product)
            return
        if not isinstance(node, dict):
            return
        node_types_raw = node.get("@type")
        node_types: set[str] = set()
        if isinstance(node_types_raw, str):
            node_types.add(node_types_raw)
        elif isinstance(node_types_raw, list):
            node_types.update(t for t in node_types_raw if isinstance(t, str))
        types.update(node_types)
        is_prod = in_product or ("Product" in node_types)
        if is_prod:
            for gtin_key in _GTIN_KEYS:
                val = node.get(gtin_key)
                if isinstance(val, str) and val.strip():
                    has_gtin = True
                elif isinstance(val, int) and val > 0:
                    has_gtin = True
        for value in node.values():
            if isinstance(value, (dict, list)):
                walk(value, in_product=is_prod)

    for block in blocks:
        try:
            parsed = json.loads(block)
        except json.JSONDecodeError:
            continue
        walk(parsed)
    return types, has_gtin


def _metafield_utf8_bytes(value: Any) -> int:
    if isinstance(value, str):
        return len(value.encode("utf-8"))
    try:
        return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise ContractViolationError(f"Theme metafield value is not JSON-serializable: {exc}") from exc


class ThemeMetafieldInput(_StrictModel):
    namespace: str = Field(min_length=1)
    key: str = Field(min_length=1)
    value: Any


class ThemeStorefrontAuditRequest(_StrictModel):
    liquid_source: str
    rendered_html: str
    has_gtin: bool
    metafields: list[ThemeMetafieldInput] = Field(default_factory=list)
    first_party_hosts: tuple[str, ...] = ()
    third_party_script_budget: int = Field(default=0, ge=0)
    pdp_opening_definition: str | None = None
    webmcp_contract_declared: bool | None = None


class ThemeStorefrontAuditOutput(_StrictModel):
    technical_cro_score: int = Field(ge=0, le=100)
    seo_aeo_geo_score: int = Field(ge=0, le=100)
    findings: list[VisualThemeFinding]
    detected_jsonld_types: tuple[str, ...]
    third_party_script_urls: tuple[str, ...]
    render_blocking_script_urls: tuple[str, ...]
    missing_alt_img_count: int
    nested_for_loop_depth: int
    webmcp_ready: bool
    metafield_byte_sizes: dict[str, int]


def audit_theme_and_storefront(
    raw_request: ThemeStorefrontAuditRequest | dict[str, Any],
) -> ThemeStorefrontAuditOutput:
    """双轨（Liquid 源码 + 渲染 HTML DOM + Metafields）确定性技术/CRO 与 SEO/AEO/GEO 评分。"""
    req = validate_operator_input(ThemeStorefrontAuditRequest, raw_request)
    parser = _StorefrontHTMLParser()
    parser.feed(req.rendered_html)
    parser.close()

    tech_score = 100
    seo_score = 100
    findings: list[VisualThemeFinding] = []

    def add_finding(finding: VisualThemeFinding) -> None:
        nonlocal tech_score, seo_score
        findings.append(finding)
        if finding.dimension == "technical_cro":
            tech_score = max(0, tech_score - finding.penalty)
        elif finding.dimension == "seo_aeo_geo":
            seo_score = max(0, seo_score - finding.penalty)

    # 1) <head> 渲染阻塞外链脚本（不含 defer/async/module/JSON）
    render_blocking_urls: list[str] = []
    for attrs in parser.head_scripts:
        src = (attrs.get("src") or "").strip()
        if not src:
            continue
        script_type = (attrs.get("type") or "").strip().lower()
        if script_type in {"application/ld+json", "application/json", "application/webmcp+json", "module"}:
            continue
        if "defer" in attrs or "async" in attrs:
            continue
        render_blocking_urls.append(src)
    if render_blocking_urls:
        add_finding(
            VisualThemeFinding(
                rule_code="HEAD_RENDER_BLOCKING_SCRIPT",
                dimension="technical_cro",
                severity="BLOCKING",
                penalty=20,
                message=f"Detected {len(render_blocking_urls)} render-blocking <head> script(s) without defer/async.",
                evidence=", ".join(render_blocking_urls),
            )
        )

    # 2) & 3) Liquid 废弃 img_url 过滤器 + 嵌套 {% for %} 循环 N+1 风险
    uses_img_url, max_for_depth = _analyze_liquid(req.liquid_source)
    if uses_img_url:
        add_finding(
            VisualThemeFinding(
                rule_code="LIQUID_DEPRECATED_IMG_URL",
                dimension="technical_cro",
                severity="WARNING",
                penalty=15,
                message="Deprecated Liquid filter 'img_url' detected; migrate to 'image_url'.",
            )
        )
    if max_for_depth >= 2:
        add_finding(
            VisualThemeFinding(
                rule_code="LIQUID_NESTED_FOR_LOOP",
                dimension="technical_cro",
                severity="BLOCKING",
                penalty=20,
                message=f"Nested Liquid 'for' loop detected (max depth={max_for_depth}), creating N+1 render risk.",
                evidence=f"depth={max_for_depth}",
            )
        )

    # 4) 第三方应用脚本性能税
    first_party = {host.casefold() for host in req.first_party_hosts if host.strip()}
    third_party_urls: list[str] = []
    for src in parser.all_external_scripts:
        parsed_url = urlparse(src)
        if parsed_url.scheme in {"http", "https"} and parsed_url.hostname:
            if parsed_url.hostname.casefold() not in first_party:
                third_party_urls.append(src)
    if len(third_party_urls) > req.third_party_script_budget:
        add_finding(
            VisualThemeFinding(
                rule_code="THIRD_PARTY_SCRIPT_TAX",
                dimension="technical_cro",
                severity="WARNING",
                penalty=15,
                message=(
                    f"Third-party script count {len(third_party_urls)} exceeds budget "
                    f"{req.third_party_script_budget}."
                ),
                evidence=", ".join(third_party_urls),
            )
        )

    # 5) JSON-LD Product / FAQPage 缺失
    jsonld_types, jsonld_has_gtin = _extract_jsonld_info(parser.jsonld_blocks)
    if "Product" not in jsonld_types:
        add_finding(
            VisualThemeFinding(
                rule_code="JSONLD_PRODUCT_MISSING",
                dimension="seo_aeo_geo",
                severity="BLOCKING",
                penalty=25,
                message="Missing Product JSON-LD structured data.",
            )
        )
    if "FAQPage" not in jsonld_types:
        add_finding(
            VisualThemeFinding(
                rule_code="JSONLD_FAQ_MISSING",
                dimension="seo_aeo_geo",
                severity="WARNING",
                penalty=15,
                message="Missing FAQPage JSON-LD structured data.",
            )
        )

    # 6) GTIN 与 <img> alt 缺失
    if not (req.has_gtin or jsonld_has_gtin):
        add_finding(
            VisualThemeFinding(
                rule_code="GTIN_MISSING",
                dimension="seo_aeo_geo",
                severity="BLOCKING",
                penalty=15,
                message="Product GTIN is missing from both input metadata and Product JSON-LD.",
            )
        )
    if parser.img_missing_alt > 0:
        add_finding(
            VisualThemeFinding(
                rule_code="IMG_ALT_MISSING",
                dimension="seo_aeo_geo",
                severity="WARNING",
                penalty=15,
                message=f"Found {parser.img_missing_alt} <img> tag(s) missing non-blank alt text.",
                evidence=f"missing_alt={parser.img_missing_alt}",
            )
        )

    # 7) PDP 首段事实性定义缺失
    opening_def = req.pdp_opening_definition
    if opening_def is None:
        tagged = [text for attrs, text in parser.paragraphs if "data-pdp-definition" in attrs and text]
        if tagged:
            opening_def = tagged[0]
        elif parser.paragraphs:
            opening_def = parser.paragraphs[0][1]
    if not opening_def or len(opening_def.strip()) < 20:
        add_finding(
            VisualThemeFinding(
                rule_code="PDP_OPENING_DEFINITION_MISSING",
                dimension="seo_aeo_geo",
                severity="WARNING",
                penalty=15,
                message="Missing factual PDP opening definition (>= 20 chars).",
            )
        )

    # 8) WebMCP 工具契约就绪检查
    if req.webmcp_contract_declared is not None:
        webmcp_ready = req.webmcp_contract_declared
    else:
        webmcp_ready = bool(parser.webmcp_blocks) or parser.webmcp_attr_detected
    if not webmcp_ready:
        add_finding(
            VisualThemeFinding(
                rule_code="WEBMCP_CONTRACT_MISSING",
                dimension="seo_aeo_geo",
                severity="WARNING",
                penalty=15,
                message="WebMCP tool contract declaration is missing.",
            )
        )

    # 9) Shopify 128KB Metafield 字节上限
    metafield_byte_sizes: dict[str, int] = {}
    oversized_keys: list[str] = []
    for item in req.metafields:
        full_key = f"{item.namespace}.{item.key}"
        byte_len = _metafield_utf8_bytes(item.value)
        metafield_byte_sizes[full_key] = byte_len
        if byte_len > METAFIELD_MAX_BYTES:
            oversized_keys.append(f"{full_key}={byte_len}B")
    if oversized_keys:
        add_finding(
            VisualThemeFinding(
                rule_code="METAFIELD_128KB_EXCEEDED",
                dimension="technical_cro",
                severity="BLOCKING",
                penalty=15,
                message=f"Metafield(s) exceed Shopify 128KB ({METAFIELD_MAX_BYTES}B) UTF-8 limit.",
                evidence=", ".join(oversized_keys),
            )
        )

    return ThemeStorefrontAuditOutput(
        technical_cro_score=tech_score,
        seo_aeo_geo_score=seo_score,
        findings=findings,
        detected_jsonld_types=tuple(sorted(jsonld_types)),
        third_party_script_urls=tuple(third_party_urls),
        render_blocking_script_urls=tuple(render_blocking_urls),
        missing_alt_img_count=parser.img_missing_alt,
        nested_for_loop_depth=max_for_depth,
        webmcp_ready=webmcp_ready,
        metafield_byte_sizes=metafield_byte_sizes,
    )


# ---------------------------------------------------------------------------
# Operator Dispatch Requests
# ---------------------------------------------------------------------------


class AuditProductImageAction(_StrictModel):
    action: Literal["audit_product_image"]
    image_bytes: bytes | None = None
    image_bytes_b64: str | None = None
    image_path: str | None = None
    min_width: int = Field(default=1000, ge=1)
    min_height: int = Field(default=1000, ge=1)
    target_aspect_ratio: float = Field(default=1.0, gt=0)
    aspect_ratio_tolerance: float = Field(default=0.05, ge=0.0, le=1.0)
    min_border_white_ratio: float = Field(default=0.90, ge=0.0, le=1.0)
    white_channel_threshold: int = Field(default=245, ge=0, le=255)
    alpha_transparent_as_white: bool = False
    max_bytes: int = Field(default=2 * 1024 * 1024, ge=1)
    border_thickness_px: int = Field(default=2, ge=1, le=50)
    backend: Literal["auto", "stdlib_png", "pillow"] = "auto"


class AuditThemeAction(_StrictModel):
    action: Literal["audit_theme_and_storefront"]
    liquid_source: str
    rendered_html: str
    has_gtin: bool
    metafields: list[ThemeMetafieldInput] = Field(default_factory=list)
    first_party_hosts: tuple[str, ...] = ()
    third_party_script_budget: int = Field(default=0, ge=0)
    pdp_opening_definition: str | None = None
    webmcp_contract_declared: bool | None = None


class VisualThemeActionEnvelope(_StrictModel):
    """视觉主题算子统一分发信封。"""

    request: Annotated[
        AuditProductImageAction | AuditThemeAction,
        Field(discriminator="action"),
    ]

    @model_validator(mode="before")
    @classmethod
    def _wrap_flat_payload(cls, data: Any) -> Any:
        if isinstance(data, dict) and "request" not in data:
            return {"request": data}
        return data
