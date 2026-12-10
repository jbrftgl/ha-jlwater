    def fetch_chart(self, year: int | None = None) -> dict[str, Any]:
        """获取图表数据。传入 year 则获取本年，不传则获取近期。"""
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
            # 兼容不带 year 的 URL，如果你的 CHART_URL_TEMPLATE 强依赖 format，可以直接进行字符串拼接
            url = CHART_URL_TEMPLATE.format(cons_no=self.cons_no, year="").replace("&year=", "")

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
