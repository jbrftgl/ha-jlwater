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
CONF_FAMILY_SIZE = "family_size"

# Defaults
DEFAULT_OCR_URL = "http://YOUR_OCR_SERVER_IP:7777/classification"
DEFAULT_CONS_NO = ""
DEFAULT_SCAN_INTERVAL = 3600  # 秒
DEFAULT_FAMILY_SIZE = 3       # 3人及以下：第一阶梯200，第二阶梯270

# 接口地址
LOGIN_URL = "https://www.jlwater.com/login.html"
CAPTCHA_URL = "https://www.jlwater.com/captcha"
AJAX_LOGIN_URL = "https://www.jlwater.com/user/ajaxLogin"
CHART_URL_YEAR = "https://www.jlwater.com/waterFee/charts?consNo={cons_no}&year={year}"
CHART_URL_RECENT = "https://www.jlwater.com/waterFee/charts?consNo={cons_no}"
LADDER_URL = "https://www.jlwater.com/user/getUserLadderInfo"

MAX_LOGIN_RETRY = 3
