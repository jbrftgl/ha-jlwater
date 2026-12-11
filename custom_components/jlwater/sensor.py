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

_ENTITY_TYPES = {
    # --- 能源面板 / 核心用水实体 ---
    "total_water_usage": {
        "name": "累计用水量", 
        "unit": "m³",
        "icon": "mdi:water",
        "state_class": SensorStateClass.TOTAL_INCREASING,
        "device_class": SensorDeviceClass.WATER,
    },
    # --- 阶梯与计费实体 ---
    "current_ladder": {
        "name": "当前阶梯",
        "unit": None,
        "icon": "mdi:stairs-up",
        "state_class": None,
    },
    "current_price": {
        "name": "当前阶梯单价",
        "unit": "元/m³",
        "icon": "mdi:currency-cny",
        "state_class": SensorStateClass.MEASUREMENT,
    },
    "estimated_fee": {
        "name": "周期预估水费",
        "unit": "元",
        "icon": "mdi:cash-multiple",
        "state_class": SensorStateClass.TOTAL,
    },
    "accuWq": {
        "name": "阶梯周期内累计用水",
        "unit": "m³",
        "icon": "mdi:water-percent",
        "state_class": SensorStateClass.MEASUREMENT,
    },
    "level1": {
        "name": "第一阶梯上限",
        "unit": "m³",
        "icon": "mdi:stairs",
        "state_class": None,
    },
    "level2": {
        "name": "第二阶梯上限",
        "unit": "m³",
        "icon": "mdi:stairs",
        "state_class": None,
    },
    "lastMeterData": {
        "name": "上次抄表底数",
        "unit": "m³",
        "icon": "mdi:counter",
        "state_class": SensorStateClass.TOTAL_INCREASING,
    },
    "ladder_period": {
        "name": "阶梯计费周期",
        "unit": None,
        "icon": "mdi:calendar-range",
        "state_class": None,
    },
    # --- 本年度业务数据 ---
    "waterFee4Year": {
        "name": "本年度水费总额",
        "unit": "元",
        "icon": "mdi:currency-cny",
        "state_class": SensorStateClass.TOTAL,
    },
    "water4Year": {
        "name": "本年度总用水量",
        "unit": "m³",
        "icon": "mdi:water",
        "state_class": SensorStateClass.TOTAL,
    },
    "garbageFee4Year": {
        "name": "本年度垃圾费",
        "unit": "元",
        "icon": "mdi:trash-can",
        "state_class": SensorStateClass.TOTAL,
    },
    "latest_date": {
        "name": "最近抄表日期",
        "unit": None,
        "icon": "mdi:calendar",
        "state_class": None,
    },
    # --- 历史图表数据实体 ---
    "history_current_year": {
        "name": "本年度历史账单",
        "unit": "期",
        "icon": "mdi:chart-timeline-variant",
        "state_class": SensorStateClass.MEASUREMENT,
    },
    "history_recent_6": {
        "name": "近6期历史账单",
        "unit": "期",
        "icon": "mdi:history",
        "state_class": SensorStateClass.MEASUREMENT,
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
}


def _parse_raw_data(raw: dict[str, Any]) -> dict[str, Any]:
    """解析原始 JSON，提取需要的字段。"""
    data = {}

    # 1. 提取主图表数据
    data["waterFee4Year"] = raw.get("waterFee4Year", 0.0)
    data["water4Year"] = raw.get("water4Year", 0.0)
    data["garbageFee4Year"] = raw.get("garbageFee4Year", 0.0)
    data["total_water_usage"] = raw.get("water4Year", 0.0)

    months = raw.get("months", [])
    sums = raw.get("waterSums", [])

    if months and sums and len(months) == len(sums):
        data["latest_date"] = months[-1]
        try:
            data["latest_amount"] = float(sums[-1]) if sums[-1] else 0.0
        except ValueError:
            data["latest_amount"] = 0.0

        if len(sums) > 1:
            try:
                data["previous_amount"] = float(sums[-2]) if sums[-2] else 0.0
            except ValueError:
                data["previous_amount"] = 0.0
    else:
        data["latest_date"] = "暂无数据"
        data["latest_amount"] = 0.0
        data["previous_amount"] = 0.0

    # 2. 提取阶梯数据及计费计算
    ladder = raw.get("ladder_info", {})
    
    if ladder:
        accuWq = float(ladder.get("accuWq") or 0)
        lvl1 = float(ladder.get("level1") or 200)
        lvl2 = float(ladder.get("level2") or 270)
        last_meter = float(ladder.get("lastMeterData") or 0)
        
        data["accuWq"] = accuWq
        data["level1"] = lvl1
        data["level2"] = lvl2
        data["lastMeterData"] = last_meter
        
        # 计算水表总读数 = 上次底数 + 阶梯周期内累计用水
        data["total_water_usage"] = round(last_meter + accuWq, 2)
        
        b_date = str(ladder.get("beginDate", ""))
        e_date = str(ladder.get("endDate", ""))
        if len(b_date) == 8 and len(e_date) == 8:
            b_str = f"{b_date[:4]}-{b_date[4:6]}-{b_date[6:]}"
            e_str = f"{e_date[:4]}-{e_date[4:6]}-{e_date[6:]}"
            data["ladder_period"] = f"{b_str} 至 {e_str}"
        else:
            data["ladder_period"] = "格式错误"
    else:
        # 降级估算
        accuWq = float(raw.get("water4Year") or 0)
        lvl1 = 200.0
        lvl2 = 270.0
        data["accuWq"] = accuWq
        data["level1"] = lvl1
        data["level2"] = lvl2
        data["lastMeterData"] = 0.0
        data["ladder_period"] = "未获取到(估算)"

    # 3. 计算阶梯水价
    price1 = 3.42
    price2 = 4.32
    price3 = 7.02

    if accuWq <= lvl1:
        data["current_ladder"] = "第一阶梯"
        data["current_price"] = price1
        data["estimated_fee"] = round(accuWq * price1, 2)
    elif accuWq <= lvl2:
        data["current_ladder"] = "第二阶梯"
        data["current_price"] = price2
        data["estimated_fee"] = round(lvl1 * price1 + (accuWq - lvl1) * price2, 2)
    else:
        data["current_ladder"] = "第三阶梯"
        data["current_price"] = price3
        data["estimated_fee"] = round(lvl1 * price1 + (lvl2 - lvl1) * price2 + (accuWq - lvl2) * price3, 2)

    return data


def _build_history(raw_data: dict) -> list:
    """构建前端需要的 history 列表格式。"""
    months = raw_data.get("months", [])
    sums = raw_data.get("waterSums", [])
    history = []
    if months and sums and len(months) == len(sums):
        for m, s in zip(months, sums):
            try:
                history.append({"date": m, "amount": float(s)})
            except ValueError:
                continue
    return history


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
            return 0.0
            
        year_data = self.coordinator.data.get("year_data", {})
        recent_data = self.coordinator.data.get("recent_data", {})
        
        # 图表实体的状态返回期数
        if self._key == "history_recent_6":
            return len(recent_data.get("months", []))
        if self._key == "history_current_year":
            return len(year_data.get("months", []))

        # 基础业务数据从 year_data 取，同时把 ladder_info 合并进去用于阶梯计算
        raw_for_base = dict(year_data)
        if "ladder_info" in self.coordinator.data:
            raw_for_base["ladder_info"] = self.coordinator.data["ladder_info"]
            
        parsed = _parse_raw_data(raw_for_base)
        
        # 如果是最近一期和上一期，优先从 recent_data 获取（因为它肯定包含最新的）
        if self._key in ["latest_amount", "previous_amount", "latest_date"]:
            recent_parsed = _parse_raw_data(recent_data)
            if recent_parsed.get(self._key) is not None:
                return recent_parsed.get(self._key)

        return parsed.get(self._key, 0.0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not self.coordinator.data:
            return {}

        year_data = self.coordinator.data.get("year_data", {})
        recent_data = self.coordinator.data.get("recent_data", {})

        if self._key == "history_recent_6":
            return {"history": _build_history(recent_data)}

        if self._key == "history_current_year":
            return {"history": _build_history(year_data)}

        if self._key == "latest_amount":
            # 优先挂载近6期的图表数据
            return {"history": _build_history(recent_data)}

        return {}


class jlwaterRawSensor(_Base, SensorEntity):
    """保留完整原始 JSON 方便调试，已改名为 更新时间。"""

    _attr_icon = "mdi:code-json"
    _attr_name = "更新时间"

    def __init__(self, coordinator: jlwaterCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_raw"

    @property
    def native_value(self) -> Any:
        return (self.coordinator.data or {}).get("update_time")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict(self.coordinator.data or {})
