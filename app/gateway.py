"""网关核心：统一调用 + 超时重试 + 结构化输出校验重试 + 用量/成本统计。"""
import json
import time

import httpx
from pydantic import BaseModel, Field, ValidationError

from .providers import PROVIDERS, Provider

# 测试时把这里换成 httpx.MockTransport 就能离线跑；平时为 None（真联网）
TRANSPORT: httpx.BaseTransport | None = None

# vendor -> 累计统计（进程内，重启清零；第 3 周学完存储再落盘）
STATS: dict[str, dict] = {}


class ClassifyResult(BaseModel):
    label: str = Field(pattern="^(positive|negative|neutral)$")
    confidence: float = Field(ge=0, le=1)
    reason: str


def _stat(vendor: str) -> dict:
    return STATS.setdefault(
        vendor,
        {"calls": 0, "errors": 0, "prompt_tokens": 0,
         "completion_tokens": 0, "cost_usd": 0.0},
    )


def _record(provider: Provider, usage: dict | None, ok: bool) -> float:
    st = _stat(provider.name)
    st["calls"] += 1
    if not ok:
        st["errors"] += 1
        return 0.0
    pt = (usage or {}).get("prompt_tokens", 0)
    ct = (usage or {}).get("completion_tokens", 0)
    cost = pt / 1e6 * provider.price_in_per_1m + ct / 1e6 * provider.price_out_per_1m
    st["prompt_tokens"] += pt
    st["completion_tokens"] += ct
    st["cost_usd"] = round(st["cost_usd"] + cost, 6)
    return cost


def chat_once(provider: Provider, messages: list, timeout: float = 30.0) -> dict:
    """调一家厂商的 /chat/completions。超时或 5xx 自动重试一次，再失败抛错。"""
    last_exc: Exception | None = None
    for attempt in (1, 2):
        try:
            with httpx.Client(timeout=timeout, transport=TRANSPORT) as client:
                resp = client.post(
                    f"{provider.url}/chat/completions",
                    headers={"Authorization": f"Bearer {provider.api_key}"},
                    json={
                        "model": provider.model_name,
                        "messages": messages,
                        "temperature": provider.temperature,
                        "response_format": {"type": "json_object"},
                    },
                )
            if resp.status_code >= 500:
                raise httpx.HTTPStatusError(
                    f"vendor {resp.status_code}", request=resp.request, response=resp
                )
            resp.raise_for_status()
            return resp.json()
        except (httpx.TimeoutException, httpx.HTTPStatusError) as e:
            last_exc = e
            if attempt == 1:
                time.sleep(0.5)
    raise RuntimeError(f"{provider.name} 调用失败（已重试）：{last_exc}")


def classify(vendor: str, text: str, timeout: float = 30.0) -> dict:
    """统一分类接口：换厂商只换 vendor 参数。输出过 Pydantic 校验，不合格喂回报错重试一次。"""
    if vendor not in PROVIDERS:
        raise RuntimeError(f"未知厂商：{vendor}（可选：{', '.join(PROVIDERS)}）")
    provider = PROVIDERS[vendor]
    if not provider.configured:
        raise RuntimeError(f"厂商 {vendor} 还没配 key（.env 里 GW_{vendor.upper()}_API_KEY 是空的）")

    messages = [
        {
            "role": "system",
            "content": (
                "你是情感分类器。请以 JSON 格式返回："
                '{"label": "positive|negative|neutral", "confidence": 0到1的数字, '
                '"reason": "一句话理由"}。只返回 JSON，不要解释。'
            ),
        },
        {"role": "user", "content": text},
    ]
    started = time.monotonic()
    for attempt in (1, 2):
        data = chat_once(provider, messages, timeout=timeout)
        raw = data["choices"][0]["message"]["content"]
        try:
            out = ClassifyResult.model_validate_json(raw)
        except ValidationError as e:
            if attempt == 2:
                _record(provider, data.get("usage"), ok=False)
                raise RuntimeError(f"{vendor} 两次输出都没通过校验：{e.errors()[0]['msg']}")
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {"role": "user",
                 "content": f"上面那段 JSON 没通过校验：{e}。请只返回修正后的 JSON。"}
            )
            continue
        cost = _record(provider, data.get("usage"), ok=True)
        return {
            "label": out.label,
            "confidence": out.confidence,
            "reason": out.reason,
            "vendor": vendor,
            "model": data.get("model", provider.model_name),
            "usage": data.get("usage") or {},
            "cost_usd": round(cost, 6),
            "latency_ms": round((time.monotonic() - started) * 1000, 1),
        }
    raise AssertionError("unreachable")
