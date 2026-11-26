# 项目 1 — 多模型网关（第 2 周主项目）

一个统一接口的后端：调 `POST /v1/classify` 时用 `vendor` 参数选厂商，
换厂商只改配置、不改业务代码。带结构化输出校验+重试、超时重试、
token 用量与成本统计。

## 接口

- `GET /health` — 健康检查
- `GET /v1/vendors` — 厂商列表与配置状态（要 X-API-Key）
- `POST /v1/classify` — `{"text": "...", "vendor": "deepseek"}`，vendor 可选 deepseek / bailian / glm / kimi（配了 key 的才能用）
- `GET /v1/stats` — 每家累计调用次数、token、估算成本（要 X-API-Key）

## 装与跑（Mac）

```bash
cd ~/dev
unzip ~/Downloads/project-1-gateway.zip
cd project-1-gateway
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# 用文本编辑打开 .env，把项目 0 的两把厂商 key 抄进来：
#   PROJECT0_LLM_API_KEY  -> GW_DEEPSEEK_API_KEY
#   PROJECT0_LLM2_API_KEY -> GW_BAILIAN_API_KEY
.venv/bin/python -m pytest -q          # 先跑离线测试，应为 6 passed
.venv/bin/uvicorn app.main:app --port 8001   # 端口 8001，跟项目 0 的 8000 分开
```

另开一个终端验证（新标签页 Command+T）：

```bash
curl -s http://127.0.0.1:8001/v1/vendors -H "X-API-Key: dev-only-change-me"
curl -s -X POST http://127.0.0.1:8001/v1/classify -H "X-API-Key: dev-only-change-me" -H "Content-Type: application/json" -d '{"text": "这家餐厅真是太好了，等位三小时，菜还是凉的", "vendor": "deepseek"}'
curl -s http://127.0.0.1:8001/v1/stats -H "X-API-Key: dev-only-change-me"
```

把 vendor 换成 bailian 再调一次同一句，对比 label / confidence / latency_ms / cost_usd。

## 结构

- `app/providers.py` — 厂商注册表（加厂商 = 加一行；key/地址/模型可被环境变量覆盖）
- `app/gateway.py` — 统一调用、超时重试、结构化校验重试、用量统计
- `app/main.py` — 端点与鉴权（沿用项目 0 的门卫/账本模式）
- `app/config.py` — 读 .env

## 本周后续

- 智谱 GLM、Kimi 逐个开号拿 key，填进 .env 即启用，攒齐至少三家实测差异
- 提示缓存与上下文管理（第 2 周 Day 4–5）
- 控制台前端（Streamlit）看 stats
