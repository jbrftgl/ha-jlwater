"""动态 Sensor 实体：把南京水务 charts 返回的数值字段暴露成实体。"""
from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import JlwaterCoordinator

_LOGGER = logging.getLogger(__name__)

# 顶层不生成 sensor 的元字段
_SKIP_TOP_KEYS = {"code", "msg", "message", "success", "update_time"}


def _coerce(value: str) -> Any:
    """把字符串尝试转成 int / float，失败保留字符串。"""
    s = value.strip()
    if not s:
        return None
    try:
        if "." in s or "e" in s.lower():
            return float(s)
        return int(s)
    except ValueError:
        return s


def _flatten(data: Any, prefix: str = "") -> dict[str, Any]:
    """把嵌套 dict 扁平化为 key -> 标量。"""
    out: dict[str, Any] = {}
    if not isinstance(data, dict):
        return out
    for k, v in data.items():
        if prefix == "" and str(k) in _SKIP_TOP_KEYS:
            continue
        key = f"{prefix}_{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(_flatten(v, key))
        elif isinstance(v, list):
            continue
        elif isinstance(v, bool):
            continue
        elif isinstance(v, (int, float)):
            out[key] = v
        elif isinstance(v, str):
            coerced = _coerce(v)
            if coerced is not None:
                out[key] = coerced
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", text).lower()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: JlwaterCoordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _discover() -> None:
        if not coordinator.data:
            return
        new_entities: list[SensorEntity] = []
        for key in _flatten(coordinator.data):
            if key in known:
                continue
            known.add(key)
            new_entities.append(JlwaterSensor(coordinator, key))
        if new_entities:
            _LOGGER.debug("南京水务新增 %s 个 sensor", len(new_entities))
            async_add_entities(new_entities)

    async_add_entities([JlwaterRawSensor(coordinator)])
    _discover()
    entry.async_on_unload(coordinator.async_add_listener(_discover))


class _Base(CoordinatorEntity[JlwaterCoordinator]):
    _attr_has_entity_name = True

    @property
    def device_info(self) -> DeviceInfo:
        entry = self.coordinator.config_entry
        return DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"南京水务 ({entry.data.get('username', 'account')})",
            manufacturer="jlwater.com",
            model="水费账户",
            configuration_url="https://www.jlwater.com/index",
        )


class JlwaterSensor(_Base, SensorEntity):
    """每个数值字段对应一个 sensor。"""

    _attr_icon = "mdi:water"

    def __init__(self, coordinator: JlwaterCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{_slug(key)}"
        self._attr_name = key

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        return _flatten(self.coordinator.data).get(self._key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"update_time": (self.coordinator.data or {}).get("update_time")}


class JlwaterRawSensor(_Base, SensorEntity):
    """保留完整原始 JSON 方便调试。"""

    _attr_icon = "mdi:code-json"
    _attr_name = "原始数据"

    def __init__(self, coordinator: JlwaterCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_raw"

    @property
    def native_value(self) -> Any:
        return (self.coordinator.data or {}).get("update_time")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict(self.coordinator.data or {})