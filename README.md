# 南京水务 (jlwater) · Home Assistant 集成

把 [www.jlwater.com](https://www.jlwater.com)（南京水务）的户号水费数据接入 Home Assistant。

## 特性

- 图形化配置（Config Flow），无需 YAML
- 自动识别验证码（通过自建 OCR 服务，参考了https://github.com/crossgg/docker-images/tree/master/ddddocr-docker）
- 自动 Base64 密码、Session 复用、401 / 业务码 401 / 1001 自动重登
- 把 charts 接口返回的所有数值字段动态生成为 Sensor 实体
- 保留一个「原始数据」实体，`attributes` 内含完整 JSON
- 通过 Options 修改密码 / OCR 地址 / 户号 / 刷新间隔，保存后自动 reload

## 安装

### HACS（推荐）

1. HACS → 集成 → 右上角 ⋮ → **自定义存储库**
2. 添加本仓库 URL，类别选 **Integration**
3. 搜索「南京水务」安装，重启 Home Assistant

### 手动

把 `custom_components/jlwater/` 整个目录拷到 HA 的 `config/custom_components/jlwater/`，重启。

## 配置

设置 → 设备与服务 → 添加集成 → 搜索「南京水务」，填写：

| 字段 | 说明 | 示例 |
|---|---|---|
| 用户名 | 手机号 / 账号 | `180XXXXXXXX` |
| 密码 | 原始明文（程序自动 Base64） | `XXXXX` |
| OCR URL | 验证码识别接口 | `http://192.168.10.50:7777/classification` |
| 户号 | consNo | `XXXXXX` |
| 刷新间隔 | 秒，≥60 | `21600` |

提交时会**实时登录并拉取一次**，成功即创建配置条目。

## 实体

- 设备：`南京水务 (<账号>)`
- 动态 Sensor：charts 返回的各数值字段（余额、用量等）
- 固定 Sensor：`原始数据`，状态为 `update_time`，`attributes` 为完整 JSON

修改密码 / OCR / 户号 / 间隔：集成卡片 → **配置** → 保存后自动 reload。

## 依赖

- Home Assistant ≥ 2024.11
- 可访问 `www.jlwater.com`
- 自建 OCR 服务：接受 `POST {"image": "<base64>"}`，返回 `{"result": "<文本>"}`

## 截图

<img width="1912" height="922" alt="image" src="https://github.com/user-attachments/assets/93a82427-4fad-4928-ac44-0f29fcae03ef" />


## 许可

MIT
