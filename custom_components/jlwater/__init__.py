"""南京水务 Home Assistant 集成."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_CONS_NO,
    CONF_FAMILY_SIZE,
    CONF_OCR_URL,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_CONS_NO,
    DEFAULT_FAMILY_SIZE,
    DEFAULT_OCR_URL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    PLATFORMS,
)
from .coordinator import jlwaterCoordinator

_LOGGER = logging.getLogger(__name__)


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """data/options 变化时重新加载集成。"""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """设置集成入口。"""
    data = {**entry.data, **entry.options}
    coordinator = jlwaterCoordinator(
        hass,
        entry,
        username=data[CONF_USERNAME],
        password=data[CONF_PASSWORD],
        ocr_url=data.get(CONF_OCR_URL, DEFAULT_OCR_URL),
        cons_no=data.get(CONF_CONS_NO, DEFAULT_CONS_NO),
        scan_interval=int(data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        family_size=int(data.get(CONF_FAMILY_SIZE, DEFAULT_FAMILY_SIZE)),
    )
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """卸载集成。"""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
