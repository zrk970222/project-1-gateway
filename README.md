# 项目 1 — 多模型网关（第 2 周主项目）

一个统一接口的后端：调 `POST /v1/classify` 时用 `vendor` 参数选厂商，换厂商只改配置、不改业务代码。带结构化输出校验 + 失败重试、超时重试、token 用量与成本统计，另有 Streamlit 控制台与 10 句评测集。

## 接口

- `GET /health` — 健康检查
- `GET /v1/vendors` — 厂商列表与配置状态（要 X-API-Key）
- `POST /v1/classify` — `{"text": "...", "vendor": "deepseek"}`，vendor 可选 deepseek / bailian / glm / kimi（配了 key 的才能用）
- `GET /v1/stats` — 每家累计调用次数、token、估算成本（要 X-API-Key）

## 装与跑（Mac）

```bash
cd ~/dev/project-1-gateway
.venv/bin/uvicorn app.main:app --port 8001   # 网关，端口 8001
```

控制台（另开一个终端窗口，网关先开着）：

```bash
cd ~/dev/project-1-gateway
.venv/bin/pip install streamlit
.venv/bin/streamlit run streamlit_app.py   # 浏览器打开 localhost:8501
```

评测集（网关开着）：

```bash
cd ~/dev/project-1-gateway
.venv/bin/python eval-run.py   # 10 句 × 三家，跑完打印对比表
```

## 结构

- `app/providers.py` — 厂商注册表（加厂商 = 加一行；key/地址/模型可被环境变量覆盖）
- `app/gateway.py` — 统一调用、超时重试、结构化校验重试、用量统计
- `app/main.py` — 端点与鉴权（沿用项目 0 的门卫/账本模式）
- `app/config.py` — 读 .env
- `streamlit_app.py` — 控制台：左侧栏四家状态 + 累计统计，单家分类 + 三家同句对比
- `eval-run.py` / `eval-set.json` — 10 句评测集（反讽 3、明确正负、食品安全、纯事实中性 2、混合情绪 1）与跑分脚本

## 厂商状态（2026-11-30）

| 厂商 | 模型 | 状态 |
| --- | --- | --- |
| deepseek | deepseek-chat（实际应答 deepseek-flash） | ✅ 已配置 |
| bailian（百炼） | qwen-plus | ✅ 已配置 |
| glm（智谱） | glm-4-flash | ✅ 已配置 |
| kimi | moonshot-v1-8k | ⏳ 待开号 |

## 实测结果

### 同一句反讽，三家对比（探针句：「这家餐厅真是太好了，等位三小时，菜还是凉的」）

| 厂商 | label | 置信度 | token | 成本 | 延迟 |
| --- | --- | --- | --- | --- | --- |
| deepseek | negative | 0.98 | 121 | $0.000062 | 1166ms |
| bailian | negative | 0.95 | 124 | $0.000022 | 1488ms |
| glm | negative | 0.80 | 160 | $0（免费） | 3596ms |

结论：DeepSeek 最自信最快；百炼成本只有 DeepSeek 的约三分之一；GLM 免费但最慢、置信度最低。

### 10 句评测集 × 三家（2026-11-30 真机）

| 厂商 | 判对 | 平均置信度 | 总成本 | 平均延迟 |
| --- | --- | --- | --- | --- |
| deepseek | 9/10 | 0.93 | $0.000590 | 848ms |
| bailian | **10/10** | 0.89 | $0.000201 | 1415ms |
| glm | 9/10 | 0.82 | $0.000000 | 3105ms |

判错的两条都值得记：

- **deepseek** 错在混合情绪句「菜味道不错，就是价格有点贵，总体还能接受」——它判成 neutral，标准答案 positive。「总体还能接受」定调的一句被它低估了。
- **glm** 错在反讽句「五星级酒店的服务，一星期的工资就没了，真是太值了」——被表面的「太值了」骗成 positive，而且置信度给了 0.95。**置信度高 ≠ 判得对**，这是评测集里最有价值的一条。

### 选型取舍

- 准确率：百炼这轮全对；DeepSeek 与 GLM 各错一条，错法不同（混合情绪 vs 反讽）。
- 成本：GLM 免费，但延迟 3 秒且最不自信；付费里百炼最便宜，单价约 DeepSeek 的三分之一。
- 延迟：DeepSeek 最快（约 0.85 秒）；百炼居中；GLM 最慢。
- 口径：价格表是美元估算占位，按实测成本换算，不作账单依据。

## 踩坑记录

- 骨架交付时 requirements 漏写了 pytest，离线测试跑不起来；已补并重新打包。
- 网关实际应答的 model 名是 deepseek-flash（不是配置里的 deepseek-chat），网关如实记录返回的 model 名。
- `.env` 不进仓库（`.gitignore` 生效），只有 `.env.example`；key 只在本地。
