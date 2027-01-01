"""外部数据源新鲜度追踪器：按 (tenant_id, store_id) 隔离并执行 SLA 超时阻断。"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from .models import (
    DataSourceFreshnessItem,
    DataSourceFreshnessReport,
    ensure_aware_utc,
    require_non_blank,
    utc_now,
)

EXTERNAL_SOURCE_SPECS: tuple[tuple[str, str, int, int], ...] = (
    ("shopify_orders_products", "Shopify 订单与商品", 15, 2),
    ("ads_meta_google", "Meta / Google 广告", 30, 15),
    ("ga4_funnel", "GA4 转化漏斗", 60, 28),
    ("warehouse_3pl", "3PL 海外仓库存", 120, 60),
    ("competitor_360_crawler", "10 竞品与站内采集", 360, 120),
)

EXTERNAL_SOURCE_SLA_MINUTES: dict[str, int] = {
    source_id: sla for source_id, _label, sla, _seed_age in EXTERNAL_SOURCE_SPECS
}
EXTERNAL_SOURCE_LABELS: dict[str, str] = {
    source_id: label for source_id, label, _sla, _seed_age in EXTERNAL_SOURCE_SPECS
}
CANONICAL_SOURCE_IDS: tuple[str, ...] = tuple(
    source_id for source_id, _label, _sla, _seed_age in EXTERNAL_SOURCE_SPECS
)


def _format_age_plain(age_minutes: Decimal, is_stale: bool, sla_minutes: int) -> str:
    if age_minutes < Decimal("1"):
        age_text = "刚刚同步"
    elif age_minutes < Decimal("60"):
        age_text = f"{age_minutes.quantize(Decimal('1'), rounding=ROUND_HALF_UP)} 分钟前同步"
    else:
        hours = (age_minutes / Decimal("60")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        age_text = f"{hours} 小时前同步"
    if is_stale:
        return f"{age_text} · 已超时（上限 {sla_minutes} 分钟）"
    return f"{age_text} · 正常"


class FreshnessTracker:
    """按 (tenant_id, store_id) 维护 5 个外部数据源同步时间戳与 SLA 状态。"""

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock: Callable[[], datetime] = clock or utc_now
        self._lock = threading.RLock()
        self._synced_by_store: dict[tuple[str, str], dict[str, datetime]] = {}

    def _now(self) -> datetime:
        return ensure_aware_utc(self._clock(), "clock()")

    def _store_key(self, tenant_id: str, store_id: str) -> tuple[str, str]:
        return (
            require_non_blank(tenant_id, "tenant_id"),
            require_non_blank(store_id, "store_id"),
        )

    def _ensure_store_locked(self, key: tuple[str, str], now: datetime) -> dict[str, datetime]:
        state = self._synced_by_store.get(key)
        if state is None:
            state = {
                source_id: now - timedelta(minutes=seed_age)
                for source_id, _label, _sla, seed_age in EXTERNAL_SOURCE_SPECS
            }
            self._synced_by_store[key] = state
        return state

    def _validate_source_id(self, source_id: str) -> str:
        cleaned = require_non_blank(source_id, "source_id")
        if cleaned not in EXTERNAL_SOURCE_SLA_MINUTES:
            raise KeyError(f"Unknown external data source: '{cleaned}'")
        return cleaned

    def _build_item(
        self,
        source_id: str,
        synced_at: datetime,
        now: datetime,
    ) -> DataSourceFreshnessItem:
        sla_minutes = EXTERNAL_SOURCE_SLA_MINUTES[source_id]
        label = EXTERNAL_SOURCE_LABELS[source_id]
        delta = now - synced_at
        is_stale = delta > timedelta(minutes=sla_minutes)
        raw_seconds = max(0.0, delta.total_seconds())
        age_minutes = (Decimal(str(raw_seconds)) / Decimal("60")).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        return DataSourceFreshnessItem(
            source_id=source_id,
            plain_label=label,
            sla_minutes=sla_minutes,
            synced_at=synced_at,
            age_minutes=age_minutes,
            is_stale=is_stale,
            status_plain=_format_age_plain(age_minutes, is_stale, sla_minutes),
        )

    def get_freshness_status(
        self,
        tenant_id: str,
        store_id: str,
    ) -> DataSourceFreshnessReport:
        """返回指定店铺 5 个外部数据源的当前新鲜度报告。"""
        key = self._store_key(tenant_id, store_id)
        now = self._now()
        with self._lock:
            state = self._ensure_store_locked(key, now)
            items = tuple(
                self._build_item(source_id, state[source_id], now)
                for source_id in CANONICAL_SOURCE_IDS
            )
        stale_ids = tuple(item.source_id for item in items if item.is_stale)
        return DataSourceFreshnessReport(
            tenant_id=key[0],
            store_id=key[1],
            evaluated_at=now,
            total_sources=len(items),
            stale_count=len(stale_ids),
            all_fresh=len(stale_ids) == 0,
            sources=items,
            stale_source_ids=stale_ids,
        )

    def set_source_synced_at(
        self,
        tenant_id: str,
        store_id: str,
        source_id: str,
        synced_at: datetime,
    ) -> DataSourceFreshnessItem:
        """显式更新指定数据源最近成功同步时间（UTC 时区感知）。"""
        key = self._store_key(tenant_id, store_id)
        validated_source = self._validate_source_id(source_id)
        synced_utc = ensure_aware_utc(synced_at, "synced_at")
        now = self._now()
        with self._lock:
            state = self._ensure_store_locked(key, now)
            state[validated_source] = synced_utc
        return self._build_item(validated_source, synced_utc, now)

    def sync_all_sources(
        self,
        tenant_id: str,
        store_id: str,
    ) -> DataSourceFreshnessReport:
        """将指定店铺全部 5 个外部数据源同步至当前时钟并返回最新报告。"""
        key = self._store_key(tenant_id, store_id)
        now = self._now()
        with self._lock:
            state = self._ensure_store_locked(key, now)
            for source_id in CANONICAL_SOURCE_IDS:
                state[source_id] = now
        return self.get_freshness_status(key[0], key[1])

    def check_required_sources(
        self,
        tenant_id: str,
        store_id: str,
        source_ids: Sequence[str],
    ) -> tuple[DataSourceFreshnessItem, ...]:
        """检查给定数据源集合是否全部满足 SLA，返回已超时的数据源条目元组。"""
        key = self._store_key(tenant_id, store_id)
        validated_ids = [self._validate_source_id(source_id) for source_id in source_ids]
        if not validated_ids:
            return ()
        now = self._now()
        with self._lock:
            state = self._ensure_store_locked(key, now)
            stale: list[DataSourceFreshnessItem] = []
            seen: set[str] = set()
            for source_id in validated_ids:
                if source_id in seen:
                    continue
                seen.add(source_id)
                item = self._build_item(source_id, state[source_id], now)
                if item.is_stale:
                    stale.append(item)
            return tuple(stale)


__all__ = [
    "CANONICAL_SOURCE_IDS",
    "EXTERNAL_SOURCE_LABELS",
    "EXTERNAL_SOURCE_SLA_MINUTES",
    "EXTERNAL_SOURCE_SPECS",
    "FreshnessTracker",
]
