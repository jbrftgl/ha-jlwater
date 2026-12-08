"""Config / Options flow for 南京水务 (Jlwater)."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import (
    CONF_CONS_NO,
    CONF_OCR_URL,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_CONS_NO,
    DEFAULT_OCR_URL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import JlwaterClient

_LOGGER = logging.getLogger(__name__)


class JlwaterConfigFlow(ConfigFlow, domain=DOMAIN):
    """首次配置流程。"""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            # 使用账号+户号作为唯一标识，防止同一个账号绑定多个相同户号
            unique = f"{user_input[CONF_USERNAME]}_{user_input[CONF_CONS_NO]}"
            await self.async_set_unique_id(unique)
            self._abort_if_unique_id_configured()

            try:
                # 提交时实时验证登录并拉取数据
                await self.hass.async_add_executor_job(
                    self._validate,
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_OCR_URL],
                    user_input[CONF_CONS_NO],
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("校验南京水务账号失败: %s", err)
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=f"南京水务 {user_input[CONF_USERNAME]}",
                    data=user_input,
                )

        # 配置表单：户号 CONF_CONS_NO 设为必填项
        schema = vol.Schema({
            vol.Required(CONF_USERNAME): str,
            vol.Required(CONF_PASSWORD): str,
            vol.Required(CONF_OCR_URL, default=DEFAULT_OCR_URL): str,
            vol.Required(CONF_CONS_NO): str,  # 这里去掉了默认值，强制用户自己填写
            vol.Optional(
                CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
            ): vol.All(int, vol.Range(min=60)),
        })
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    @staticmethod
    def _validate(username: str, password: str, ocr_url: str, cons_no: str) -> None:
        """验证账号密码是否有效。"""
        JlwaterClient(username, password, ocr_url, cons_no).fetch_chart()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """返回修改选项的 Flow。"""
        return JlwaterOptionsFlow()


class JlwaterOptionsFlow(OptionsFlow):
    """修改配置（用户名固定不可改，其他可改）。"""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        entry = self.config_entry
        current = {**entry.data, **entry.options}

        # Options 表单：默认填入用户之前填的值
        schema = vol.Schema({
            vol.Optional(
                CONF_PASSWORD, default=current.get(CONF_PASSWORD, "")
            ): str,
            vol.Optional(
                CONF_OCR_URL, default=current.get(CONF_OCR_URL, DEFAULT_OCR_URL)
            ): str,
            vol.Required(
                CONF_CONS_NO, default=current.get(CONF_CONS_NO, DEFAULT_CONS_NO)
            ): str,  # 户号仍然是必填，但会默认填入之前配置好的值
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.All(int, vol.Range(min=60)),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
