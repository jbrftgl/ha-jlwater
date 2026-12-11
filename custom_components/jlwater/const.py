"""Constants for the jlwater (南京水务) integration."""
from __future__ import annotations

DOMAIN = "jlwater"
PLATFORMS = ["sensor"]

# Config keys
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_OCR_URL = "ocr_url"
CONF_CONS_NO = "cons_no"
CONF_SCAN_INTERVAL = "scan_interval"

# Defaults (隐私保护：去掉了真实的户号和内网IP，请用户自行填写)
DEFAULT_OCR_URL = "http://YOUR_OCR_SERVER_IP:7777/classification"
DEFAULT_CONS_NO = ""
DEFAULT_SCAN_INTERVAL = 3600  # 秒

# 接口地址
LOGIN_URL = "https://www.jlwater.com/login.html"
CAPTCHA_URL = "https://www.jlwater.com/captcha"
AJAX_LOGIN_URL = "https://www.jlwater.com/user/ajaxLogin"

# 带 year 参数（本年度）
CHART_URL_YEAR = "https://www.jlwater.com/waterFee/charts?consNo={cons_no}&year={year}"
# 不带 year 参数（近6期）
CHART_URL_RECENT = "https://www.jlwater.com/waterFee/charts?consNo={cons_no}"
LADDER_URL = "https://www.jlwater.com/user/getUserLadderInfo"

MAX_LOGIN_RETRY = 3
