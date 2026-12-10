"""DataUpdateCoordinator + HTTP client for 南京水务 (jlwater)."""
from __future__ import annotations

import base64
import datetime
import logging
import re
import time
from datetime import timedelta
from typing import Any

import requests

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    AJAX_LOGIN_URL,
    CAPTCHA_URL,
    CHART_URL_TEMPLATE,
    DOMAIN,
    LADDER_URL,
    LOGIN_URL,
    MAX_LOGIN_RETRY,
)

_LOGGER = logging.getLogger(__name__)

_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class jlwaterClient:
    """同步客户端：登录 + 拉取 charts 和 阶梯数据。"""

    def __init__(
        self,
        username: str,
        password: str,
        ocr_url: str,
        cons_no: str,
    ) -> None:
        self.username = username
        self.password = password
        self.ocr_url = ocr_url
        self.cons_no = cons_no
        self._session: requests.Session | None = None

    def _new_session(self) -> requests.Session:
        s = requests.Session()
        s.headers.update({
            "User-Agent": _UA,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        return s

    def _ocr(self, img: bytes) -> str:
        b64 = base64.b64encode(img).decode()
        resp = requests.post(self.ocr_url, json={"image": b64}, timeout=10)
        resp.raise_for_status()
        raw = str(resp.json().get("result", "")).strip()
        return "".join(re.findall(r"\d", raw)[:4])

    def _login(self) -> requests.Session:
        session = self._new_session()
        try:
            session.get(LOGIN_URL, timeout=10)
        except Exception as err:
            raise RuntimeError(f"获取登录页失败: {err}") from err

        for attempt in range(MAX_LOGIN_RETRY):
            try:
                cap = session.get(
                    f"{CAPTCHA_URL}?t={int(time.time() * 1000)}", timeout=10
                )
                cap.raise_for_status()
                code = self._ocr(cap.content)
                if len(code) != 4:
                    _LOGGER.warning("验证码位数不对: %s", code)
                    continue

                payload = {
                    "mobile": self.username,
                    "password": base64.b64encode(self.password.encode()).decode(),
                    "code": code,
                    "url": "",
                }
                headers = {
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "Origin": "https://www.jlwater.com",
                    "Referer": LOGIN_URL,
                    "X-Requested-With": "XMLHttpRequest",
                }
                resp = session.post(
                    AJAX_LOGIN_URL, data=payload, headers=headers, timeout=10
                )
                resp.raise_for_status()
                data = resp.json()
                if str(data.get("code")) in ("0", "1000"):
                    _LOGGER.debug("南京水务登录成功")
                    return session
                _LOGGER.warning("登录失败(第 %s 次): %s", attempt + 1, data)
            except Exception as err:
                _LOGGER.warning("登录异常(第 %s 次): %s", attempt + 1, err)
            time.sleep(1)

        raise RuntimeError("登录重试全部失败")

    def fetch_chart(self, year: int | None = None) -> dict[str, Any]:
        """获取图表数据（支持带/不带 year 参数）。"""
        if self._session is None:
            self._session = self._login()

        headers = {
            "User-Agent": _UA,
            "Referer": "https://www.jlwater.com/index",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        }
        
        # 动态构建 URL
        if year:
            url = CHART_URL_TEMPLATE.format(cons_no=self.cons_no, year=year)
        else:
            # 替换掉 &year={year} 以获得仅带 consNo 的近期接口
            url = CHART_URL_TEMPLATE.replace("&year={year}", "").format(cons_no=self.cons_no)

        try:
            resp = self._session.get(url, headers=headers, timeout=15)
        except Exception as err:
            self._session = None
            raise RuntimeError(f"请求 charts 异常: {err}") from err

        if resp.status_code in (401, 403):
            self._session = None
            raise RuntimeError(f"HTTP {resp.status_code}，需要重新登录")
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")

        try:
            data = resp.json()
        except Exception as err:
            raise RuntimeError(f"响应非 JSON: {err}") from err

        code = str(data.get("code"))
        if code in ("401", "1001"):
            self._session = None
            raise RuntimeError(f"业务码 {code}，需要重新登录")
        if code != "0":
            raise RuntimeError(f"业务码 {code}: {data.get('msg')}")
        return data

    def fetch_ladder_info(self) -> dict[str, Any]:
        """获取阶梯信息，显式传入 consNo 参数。"""
        if self._session is None:
            self._session = self._login()

        headers = {
            "User-Agent": _UA,
            "Referer": "https://www.jlwater.com/index",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        }
        try:
            resp = self._session.get(
                LADDER_URL, 
                headers=headers, 
                params={"consNo": self.cons_no}, 
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                if str(data.get("code")) in ("200", "0"):
                    return data.get("data", {})
                else:
                    _LOGGER.warning("阶梯接口返回异常: %s", data)
            else:
                _LOGGER.warning("阶梯接口 HTTP 状态异常: %s", resp.status_code)
        except Exception as err:
            _LOGGER.warning("获取阶梯信息异常: %s", err)
        return {}


class jlwaterCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """定时轮询南京水务水费数据。"""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        username: str,
        password: str,
        ocr_url: str,
        cons_no: str,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
            config_entry=config_entry,
        )
        self.client = jlwaterClient(username, password, ocr_url, cons_no)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            # 获取当前年份
            current_year = datetime.datetime.now().year

            # 1. 请求近6期数据 (不带 year)
            recent_data = await self.hass.async_add_executor_job(
                self.client.fetch_chart, None
            )
            
            # 2. 请求本年度数据 (带 year)
            year_data = await self.hass.async_add_executor_job(
                self.client.fetch_chart, current_year
            )
            
            # 3. 获取阶梯数据
            ladder_data = await self.hass.async_add_executor_job(self.client.fetch_ladder_info)
            if ladder_data:
                year_data["ladder_info"] = ladder_data
                
            # 将两种数据用 recent 和 year 区分
            return {
                "recent": recent_data,
                "year": year_data,
                "update_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
            }
                
        except Exception as err:
            raise UpdateFailed(str(err)) from err
