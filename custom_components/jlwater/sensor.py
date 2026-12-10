"""针对南京水务 charts 接口的专用 Sensor 实体。"""
from __future__ import annotations

import datetime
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

# 定义我们要生成的实体及其属性
_ENTITY_TYPES = {
    # --- 能源面板 / 核心用水实体 ---
    "total_water_usage": {
        "name": "水表总读数",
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
    # --- 基础业务数据 (动态名称) ---
    "current_year_water": {
        "name": "本年度总用水量",
        "unit": "m³",
        "icon": "mdi:water",
        "state_class": SensorStateClass.TOTAL,
    },
    "recent_12m_water": {
        "name": "近12个月累计用水",
        "unit": "m³",
        "icon": "mdi:water",
        "state_class": SensorStateClass.TOTAL,
    },
    "waterFee_current": {
        "name": "本年度水费总额",
        "unit": "元",
        "icon": "mdi:currency-cny",
        "state_class": SensorStateClass.TOTAL,
    },
    "waterFee_prev": {
        "name": "上年度水费总额",
        "unit": "元",
        "icon": "mdi:currency-cny",
        "state_class": SensorStateClass.TOTAL,
    },
    "garbageFee_current": {
        "name": "本年度垃圾费",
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
    
    current_year = raw.get("current_year", datetime.datetime.now().year)
    curr = raw.get("current_data", {})
    prev = raw.get("previous_data", {})
    
    # 1. 基础年度数据提取
    data["current_year_water"] = curr.get("water4Year")
    data["waterFee_current"] = curr.get("waterFee4Year")
    data["garbageFee_current"] = curr.get("garbageFee4Year")
    if prev:
        data["waterFee_prev"] = prev.get("waterFee4Year")

    # 2. 合并两年数据，准备计算“近12个月”
    all_records = []
    for y_data in [prev, curr]:
        months = y_data.get("months", [])
        sums = y_data.get("waterSums", [])
        for m, s in zip(months, sums):
            try:
                dt = datetime.datetime.strptime(m, "%Y-%m-%d")
                all_records.append({"date": m, "dt": dt, "amount": float(s)})
            except ValueError:
                pass
                
    # 按时间排序
    all_records.sort(key=lambda x: x["dt"])
    
    if all_records:
        # 以“最新一条数据的时间”作为基准，往前推365天
        latest_dt = all_records[-1]["dt"]
        one_year_ago = latest_dt - datetime.timedelta(days=365)
        
        # 过滤出过去12个月内的记录并求和
        recent_12m_sum = sum(r["amount"] for r in all_records if r["dt"] >= one_year_ago)
        data["recent_12m_water"] = round(recent_12m_sum, 2)
        
        # 提取最近两期数据
        data["latest_date"] = all_records[-1]["date"]
        data["latest_amount"] = all_records[-1]["amount"]
        if len(all_records) > 1:
            data["previous_amount"] = all_records[-2]["amount"]
            
        # 将全量历史存入，供前端画图
        data["history"] = [{"date": r["date"], "amount": r["amount"]} for r in all_records]

    # 3. 提取阶梯数据及计费计算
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
        
        # 计算水表总读数 (底数 + 周期累计)
        data["total_water_usage"] = round(last_meter + accuWq, 2)
        
        b_date = str(ladder.get("beginDate", ""))
        e_date = str(ladder.get("endDate", ""))
        if len(b_date) == 8 and len(e_date) == 8:
            b_str = f"{b_date[:4]}-{b_date[4:6]}-{b_date[6:]}"
            e_str = f"{e_date[:4]}-{e_date[4:6]}-{e_date[6:]}"
            data["ladder_period"] = f"{b_str} 至 {e_str}"
    else:
        # 接口失败降级处理
        accuWq = float(data.get("recent_12m_water") or 0)
        lvl1 = 200.0
        lvl2 = 270.0
        data["accuWq"] = accuWq
        data["level1"] = lvl1
        data["level2"] = lvl2
        data["lastMeterData"] = None
        data["ladder_period"] = "未获取到(估算)"
        data["total_water_usage"] = accuWq

    # 4. 计算阶梯水价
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
    def name(self) -> str:
        # 动态修改带年份的名称
        if not self.coordinator.data:
            return self._attr_name
            
        year = self.coordinator.data.get("current_year", datetime.datetime.now().year)
        if self._key == "current_year_water":
            return f"{year}年度总用水量"
        if self._key == "waterFee_current":
            return f"{year}年度水费总额"
        if self._key == "waterFee_prev":
            return f"{year-1}年度水费总额"
        if self._key == "garbageFee_current":
            return f"{year}年度垃圾费"
            
        return self._attr_name

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        parsed = _parse_raw_data(self.coordinator.data)
        return parsed.get(self._key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # 在“最近一期用水量”这个实体上挂载完整的历史记录，方便用 ApexCharts 画图
        if self._key == "latest_amount" and self.coordinator.data:
            parsed = _parse_raw_data(self.coordinator.data)
            return {"history": parsed.get("history", [])}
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
