"""商品输入模型。注意 DraftProductInput 没有 status 字段 —— 这是 DRAFT 边界的一部分。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProductOption(BaseModel):
    name: str = Field(description="选项名，如 尺码 / 颜色")
    values: list[str] = Field(description="该选项的取值，顺序即变体顺序")


class Variant(BaseModel):
    option_values: list[str] = Field(description="与 product_options 同序的取值组合，如 [\"M\",\"红\"]")
    price: str = Field(description="售价，字符串形式的十进制数，如 \"129.00\"")
    sku: str | None = Field(default=None, description="SKU；不填则由 Shopify 留空")
    compare_at_price: str | None = Field(default=None, description="划线价")


class Media(BaseModel):
    url: str = Field(description="图片外链 URL（不要传本地路径）")
    alt: str | None = Field(default=None, description="alt 文本")


class Metafield(BaseModel):
    namespace: str
    key: str
    value: str
    type: str = Field(description="如 single_line_text_field / number_integer")


class DraftProductInput(BaseModel):
    pack_id: str | None = Field(
        default=None,
        description="上游资料包标识，可选。账本用它把一次创建追溯到具体的 pack，gate 拦截时也能定位来源",
    )
    title: str = Field(description="商品标题")
    description_html: str = Field(description="商品描述 HTML")
    vendor: str = Field(description="品牌/供应商")
    handle: str | None = Field(
        default=None,
        description="URL 段。不填则由 Shopify 按标题生成。多渠道并用时必须显式指定以免撞车",
    )
    product_type: str = Field(description="商品类型")
    tags: list[str] = Field(default_factory=list)
    product_options: list[ProductOption] = Field(default_factory=list, description="有变体时必填")
    variants: list[Variant] = Field(default_factory=list, description="有变体时必填；单变体可只给一个")
    media: list[Media] = Field(default_factory=list)
    metafields: list[Metafield] = Field(default_factory=list)
