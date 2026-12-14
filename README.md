# 南京水务 (jlwater) · Home Assistant 集成

把 [www.jlwater.com](https://www.jlwater.com)（南京水务）的户号水费数据接入 Home Assistant。

## 特性

- 图形化配置（Config Flow）与选项（Options），无需 YAML
- 自动识别登录验证码（依赖自建 OCR 服务，参考了 https://github.com/crossgg/docker-images/tree/master/ddddocr-docker），识别结果取前 4 位数字，失败自动重试
- 登录密码自动 Base64，`requests.Session` 复用
- Session 失效（HTTP 401/403、业务码 401/1001、返回非 JSON）时丢弃会话，下次轮询自动重新登录
- 每次轮询依次获取：本年度 charts（带 `year`）→ 间隔 1 秒 → 近 6 期 charts → 阶梯信息（`getUserLadderInfo`）
- 阶梯上限按家庭人口计算，默认按 **3 人及以下**标准：第一阶梯 `200 m³/年`、第二阶梯 `270 m³/年`（忽略接口返回的 180/238）
- 当前阶梯优先按 `getUserLadderInfo` 的 `ladderFlag` 判定，缺失时按阶梯周期累计用水兜底
- 16 个数值传感器 + 1 个「更新时间」传感器（`attributes` 含完整原始 JSON）
- 已移除「周期预估水费」实体（单期水费改由「当期用水量 × 阶梯单价」计算，支持跨阶梯累进）
- 支持通过 Options 修改密码 / OCR 地址 / 户号 / 家庭人口数 / 刷新间隔（用户名固定），保存后自动 reload

## 安装

### HACS（推荐）

1. HACS → 集成 → 右上角 ⋮ → **自定义存储库**
2. 添加 `https://github.com/jbrftgl/ha-jlwater`，类别选 **Integration**
3. 搜索「南京水务」安装，重启 Home Assistant

### 手动

把 `custom_components/jlwater/` 整个目录拷到 HA 的 `config/custom_components/jlwater/`，重启。

## 配置

设置 → 设备与服务 → 添加集成 → 搜索「南京水务」，填写：

| 字段 | 必填 | 默认值 | 说明 | 示例 |
|---|---|---|---|---|
| 用户名 | 是 | – | 手机号 / 账号（配置后不可在 Options 修改） | `180XXXXXXXX` |
| 密码 | 是 | – | 原始明文（程序自动 Base64） | `XXXXX` |
| OCR URL | 是 | `http://YOUR_OCR_SERVER_IP:7777/classification` | 验证码识别接口，**占位符必须改为自己的地址** | `http://192.168.10.50:7777/classification` |
| 户号 | 是 | 空 | 水费户号 consNo | `XXXXXX` |
| 家庭人口数 | 否 | `3` | 1–10；3 人及以下用 200/270，4 人及以上按每人 65/85 计算 | `3` |
| 刷新间隔 | 否 | `3600` | 秒，最小 60 | `21600`（6 小时） |

- 提交时会**实时登录并拉取一次近 6 期图表数据**用于校验，成功即创建配置条目
- 唯一标识为 `用户名_户号`，同一账号 + 户号不能重复配置
- 设备名：`南京水务 <用户名>`

修改密码 / OCR / 户号 / 家庭人口数 / 间隔：集成卡片 → **配置** → 保存后自动 reload（用户名不可改）。

## 实体

设备：`南京水务 <用户名>`（manufacturer `jbrftgl`，model `水费账户`）

### 数值传感器（16 个）

| 名称 | 单位 | 说明 |
|---|---|---|
| 累计用水量 | m³ | 上次抄表底数 + 阶梯周期内累计用水；无阶梯数据时退化为本年度总用水量。`device_class=water`、`TOTAL_INCREASING`，可用作能源面板 water |
| 当前阶梯 | – | 第一 / 第二 / 第三阶梯（优先 `ladderFlag`，缺失时按累计用水与上限判断） |
| 当前阶梯单价 | 元/m³ | 3.42 / 4.32 / 7.02 |
| 阶梯周期内累计用水 | m³ | 接口字段 `accuWq` |
| 第一阶梯上限（默认3人） | m³ | 3 人及以下固定 **200**；4 人及以上为 `65 × 人数`。属性含 `family_size` / `rule` / `period_rule` |
| 第二阶梯上限（默认3人） | m³ | 3 人及以下固定 **270**；4 人及以上为 `85 × 人数`。属性含 `family_size` / `rule` / `period_rule` |
| 上次抄表底数 | m³ | 接口字段 `lastMeterData` |
| 阶梯计费周期 | – | `YYYY-MM-DD 至 YYYY-MM-DD`（由 `beginDate`/`endDate` 拼接）。常规 1 月 1 日–12 月 31 日；新开户按开户月首日至当年 12 月 31 日 |
| 本年度水费总额 | 元 | 本年度 charts 字段 `waterFee4Year` |
| 本年度总用水量 | m³ | 本年度 charts 字段 `water4Year` |
| 本年度垃圾费 | 元 | 本年度 charts 字段 `garbageFee4Year` |
| 最近抄表日期 | – | 最近账期月份，优先取近 6 期接口；无数据为「暂无数据」 |
| 本年度历史账单 | 期 | 状态 = 本年度账期数；`attributes.history` 为明细列表 |
| 近6期历史账单 | 期 | 状态 = 近 6 期账期数；`attributes.history` 为明细列表 |
| 最近一期用水量 | m³ | 优先取近 6 期接口最后一期；`attributes.history` 为近 6 期明细 |
| 上一期用水量 | m³ | 优先取近 6 期接口倒数第二期 |

> **已移除**：`周期预估水费`（`estimated_fee`）。升级后请到 HA「设置 → 设备与服务 → 实体」搜索「周期预估水费」手动删除旧实体。

### 原始数据传感器（1 个）

| 名称 | 状态 | 说明 |
|---|---|---|
| 更新时间 | `update_time`（`YYYY-MM-DD HH:MM:SS`） | `attributes` 为完整原始数据：`year_data`、`recent_data`、`ladder_info`（若有）、`update_time` |

### `history` 属性格式

`历史账单` 类实体的 `attributes.history` 为列表，每项：

```json
{"date": "2026-10", "amount": 12.5}
