"""项目 1 控制台（Streamlit）：网关的可视化前端。

跑法（在 project-1-gateway 目录）：
    .venv/bin/pip install streamlit
    .venv/bin/streamlit run streamlit_app.py
浏览器打开 http://127.0.0.1:8501。网关服务（8001 端口）要先起着。
"""
import os

import httpx
import streamlit as st

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8001")
API_KEY = os.environ.get("GW_API_KEY", "dev-only-change-me")


def _headers() -> dict:
    return {"X-API-Key": API_KEY, "Content-Type": "application/json"}


def fetch_vendors(base_url: str = GATEWAY_URL) -> list:
    with httpx.Client(timeout=10, trust_env=False) as client:
        r = client.get(f"{base_url}/v1/vendors", headers=_headers())
        r.raise_for_status()
        return r.json()


def fetch_stats(base_url: str = GATEWAY_URL) -> dict:
    with httpx.Client(timeout=10, trust_env=False) as client:
        r = client.get(f"{base_url}/v1/stats", headers=_headers())
        r.raise_for_status()
        return r.json()


def classify(base_url: str, vendor: str, text: str) -> dict:
    with httpx.Client(timeout=60, trust_env=False) as client:
        r = client.post(
            f"{base_url}/v1/classify",
            headers=_headers(),
            json={"text": text, "vendor": vendor},
        )
        r.raise_for_status()
        return r.json()


def main() -> None:
    st.set_page_config(page_title="多模型网关控制台", layout="wide")
    st.title("多模型网关控制台")

    try:
        vendors = fetch_vendors()
    except Exception as e:
        st.error(f"连不上网关（{GATEWAY_URL}）：{e}\n先在另一个终端起服务：.venv/bin/uvicorn app.main:app --port 8001")
        st.stop()

    configured = [v for v in vendors if v["configured"]]

    with st.sidebar:
        st.header("厂商状态")
        for v in vendors:
            st.write(("✅ " if v["configured"] else "❌ ") + f"{v['name']}（{v['model']}）")
        st.divider()
        st.header("累计统计")
        try:
            stats = fetch_stats()
            total = sum(s["cost_usd"] for s in stats.values())
            st.metric("累计估算成本", f"${total:.6f}")
            st.table(
                [
                    {
                        "厂商": name,
                        "调用": s["calls"],
                        "token": s["prompt_tokens"] + s["completion_tokens"],
                        "成本 $": s["cost_usd"],
                    }
                    for name, s in stats.items()
                ]
            )
        except Exception as e:
            st.write(f"统计读取失败：{e}")

    text = st.text_area(
        "要分类的句子",
        value="这家餐厅真是太好了，等位三小时，菜还是凉的",
        height=80,
    )

    col_a, col_b = st.columns(2)
    with col_a:
        vendor = st.selectbox(
            "选一家厂商", [v["name"] for v in configured] or ["deepseek"]
        )
        if st.button("单家分类"):
            try:
                res = classify(GATEWAY_URL, vendor, text)
                st.metric("label", res["label"])
                st.metric("confidence", res["confidence"])
                st.write("理由：", res["reason"])
                st.write(
                    f"model：{res['model']}　|　token：{res['usage'].get('total_tokens')}　|　"
                    f"成本：${res['cost_usd']}　|　延迟：{res['latency_ms']}ms"
                )
            except Exception as e:
                st.error(f"调用失败：{e}")

    with col_b:
        if st.button("三家同句对比"):
            rows = []
            for v in configured:
                try:
                    res = classify(GATEWAY_URL, v["name"], text)
                    rows.append(
                        {
                            "厂商": v["name"],
                            "model": res["model"],
                            "label": res["label"],
                            "confidence": res["confidence"],
                            "token": res["usage"].get("total_tokens"),
                            "成本 $": res["cost_usd"],
                            "延迟 ms": res["latency_ms"],
                        }
                    )
                except Exception as e:
                    rows.append({"厂商": v["name"], "label": f"失败：{e}"})
            st.table(rows)
            st.caption("三家跑同一句：label 是否一致、置信度、成本、延迟——面试讲厂商差异就用这张表。")


if __name__ == "__main__":
    main()
