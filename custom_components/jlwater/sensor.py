"""针对南京水务 charts 接口的专用 Sensor 实体。"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
    SensorDeviceClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import jlwaterCoordinator

_LOGGER = logging.getLogger(__name__)

# 定义我们要生成的实体及其属性 (4 = for)
_ENTITY_TYPES = {
    # 1. 接入能源面板的专属实体（必须带 device_class=WATER）
    "total_water_usage": {
        "name": "累计用水量",
        "unit": "m³",
        "icon": "mdi:water",
        "state_class": SensorStateClass.TOTAL_INCREASING,
        "device_class": SensorDeviceClass.WATER,
    },
    # 2. 普通传感器
    "waterFee4Year": {
        "name": "年度水费总额",
        "unit": "元",
        "icon": "mdi:currency-cny",
        "state_class": SensorStateClass.TOTAL,
    },
    "water4Year": {
        "name": "年度总用水量",
        "unit": "m³",
        "icon": "mdi:water",
        "state_class": SensorStateClass.TOTAL,
    },
    "garbageFee4Year": {
        "name": "年度垃圾费",
        "unit": "元",
        "icon": "mdi:trash-can",
        "state_class": SensorStateClass.TOTAL,
    },
    "latest_amount": {
        "name": "最近一期用水量",
        "unit": "m³",
        "icon": "mdi:water-outline",
        "state_class": SensorStateClass.MEASUREMENT,
    },
    "previous_amount": {
        "name": "上一期用水量",
        "unit": "m³",
        "icon": "mdi:water-outline",
        "state_class": SensorStateClass.MEASUREMENT,
    },
    "latest_date": {
        "name": "最近抄表日期",
        "unit": None,
        "icon": "mdi:calendar",
        "state_class": None,
    },
}


def _parse_raw_data(raw: dict[str, Any]) -> dict[str, Any]:
    """解析原始 JSON，提取需要的字段。"""
    data = {}

    # 1. 提取顶层汇总数据 (4 = for, 代表本年度)
    for k in ["waterFee4Year", "water4Year", "garbageFee4Year"]:
        if k in raw:
            data[k] = raw[k]

    # 将 water4Year 直接赋值给能源面板专用的 total_water_usage
    if "water4Year" in data:
        data["total_water_usage"] = data["water4Year"]

    # 2. 提取数组数据（假设按时间正序，最后一条为最新）
    months = raw.get("months", [])
    sums = raw.get("waterSums", [])

    if months and sums and len(months) == len(sums):
        # 最新一期
        data["latest_date"] = months[-1]
        try:
            data["latest_amount"] = float(sums[-1]) if sums[-1] else None
        except ValueError:
            data["latest_amount"] = None

        # 上一期（倒数第二条）
        if len(sums) > 1:
            try:
                data["previous_amount"] = float(sums[-2]) if sums[-2] else None
            except ValueError:
                data["previous_amount"] = None

    return data


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: jlwaterCoordinator = entry.runtime_data

    entities = [
        jlwaterSensor(coordinator, key, info)
        for key, info in _ENTITY_TYPES.items()
    ]
    entities.append(jlwaterRawSensor(coordinator))

    async_add_entities(entities)


class _Base(CoordinatorEntity[jlwaterCoordinator]):
    _attr_has_entity_name = True

    @property
    def device_info(self) -> DeviceInfo:
        entry = self.coordinator.config_entry
        return DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"南京水务 {entry.data.get('username', 'account')}",
            manufacturer="jlwater.com",
            model="水费账户",
            configuration_url="https://www.jlwater.com/index",
        )


class jlwaterSensor(_Base, SensorEntity):
    """具体的数值 Sensor。"""

    def __init__(self, coordinator: jlwaterCoordinator, key: str, info: dict) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_name = info["name"]
        self._attr_icon = info["icon"]
        self._attr_native_unit_of_measurement = info.get("unit")
        self._attr_state_class = info.get("state_class")
        if "device_class" in info:
            self._attr_device_class = info["device_class"]

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        parsed = _parse_raw_data(self.coordinator.data)
        return parsed.get(self._key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self._key == "latest_amount" and self.coordinator.data:
            raw = self.coordinator.data
            months = raw.get("months", [])
            sums = raw.get("waterSums", [])
            if months and sums:
                history = []
                for m, s in zip(months, sums):
                    try:
                        history.append({"date": m, "amount": float(s)})
                    except ValueError:
                        continue
                return {"history": history}
        return {}


class jlwaterRawSensor(_Base, SensorEntity):
    """保留完整原始 JSON 方便调试，已改名为 更新时间。"""

    _attr_icon = "mdi:code-json"
    _attr_name = "更新时间"  # 修改名称

    def __init__(self, coordinator: jlwaterCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_raw"

    @property
    def native_value(self) -> Any:
        return (self.coordinator.data or {}).get("update_time")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict(self.coordinator.data or {})
