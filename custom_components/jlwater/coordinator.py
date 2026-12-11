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
    CHART_URL_RECENT,
    CHART_URL_YEAR,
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

    def fetch_chart(self, url: str) -> dict[str, Any]:
        """通用图表请求方法。"""
        if self._session is None:
            self._session = self._login()

        headers = {
            "User-Agent": _UA,
            "Referer": "https://www.jlwater.com/index",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        }

        try:
            resp = self._session.get(url, headers=headers, timeout=15)
        except Exception as err:
            self._session = None
            raise RuntimeError(f"请求 charts 异常: {err}") from err

        if resp.status_code in (401, 403):
            self._session = None
            raise RuntimeError(f"HTTP {resp.status_code}，需要重新登录")

        try:
            data = resp.json()
        except ValueError:
            text_preview = resp.text[:150].replace("\n", " ")
            _LOGGER.error("charts 接口返回非 JSON (HTTP %s)，内容预览: %s", resp.status_code, text_preview)
            self._session = None
            raise RuntimeError(f"响应非 JSON (可能 Session 过期)，即将重新登录") from None

        code = str(data.get("code"))
        if code in ("401", "1001"):
            self._session = None
            raise RuntimeError(f"业务码 {code}，需要重新登录")
        if code != "0":
            raise RuntimeError(f"业务码 {code}: {data.get('msg')}")
        return data

    def fetch_all_charts(self) -> dict[str, Any]:
        """获取本年度和近6期的图表数据。"""
        current_year = datetime.datetime.now().year
        
        # 1. 请求本年度数据
        url_year = CHART_URL_YEAR.format(cons_no=self.cons_no, year=current_year)
        year_data = self.fetch_chart(url_year)
        _LOGGER.info("本年度 charts 数据: %s", year_data)
        
        # 稍微停顿一下，防止并发被风控
        time.sleep(1)

        # 2. 请求近6期数据（不带 year）
        url_recent = CHART_URL_RECENT.format(cons_no=self.cons_no)
        recent_data = self.fetch_chart(url_recent)
        _LOGGER.info("近6期 charts 数据: %s", recent_data)

        return {
            "year_data": year_data,
            "recent_data": recent_data
        }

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
                try:
                    data = resp.json()
                except ValueError:
                    _LOGGER.warning("阶梯接口返回非 JSON，可能被拦截")
                    return {}
                    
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
            # 合并请求年度数据和近6期数据
            chart_data = await self.hass.async_add_executor_job(self.client.fetch_all_charts)
            
            data = {
                "year_data": chart_data.get("year_data", {}),
                "recent_data": chart_data.get("recent_data", {})
            }
            
            # 获取阶梯数据
            ladder_data = await self.hass.async_add_executor_job(self.client.fetch_ladder_info)
            if ladder_data:
                data["ladder_info"] = ladder_data
                
        except Exception as err:
            raise UpdateFailed(str(err)) from err
        
        data["update_time"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        return data
