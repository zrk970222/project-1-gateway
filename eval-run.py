"""项目 1 网关评测器：把 eval-set.json 里的 10 条探针句逐家跑一遍，出对比表。

用法（在 Mac 上，网关要先在 8001 开着）：
    1. 把 eval-run.py 和 eval-set.json 一起拷进项目 1：
       cp eval-run.py eval-set.json ~/dev/project-1-gateway/
    2. 跑（只用标准库，不用再装包）：
       .venv/bin/python eval-run.py
    离线自测（不联网、不调真厂商，用假返回验脚本本身）：
       .venv/bin/python eval-run.py --fake

干什么：对每家已配置的厂商，把 10 条句子各调一次 /v1/classify，
逐条比对 label 和标准答案，最后打印一张表：
    厂商 | 判对几条 | 平均置信度 | 总成本 | 平均延迟
再把每家判错的句子单独列出来（原句、标准答案、它判成了什么）。

为什么做：昨晚三家同句对比只跑了 1 条反讽句，结论是"三家都没错"。
10 条跑完才知道每家到底稳不稳、反讽是不是都吃得住、短句和纯事实
会不会乱判。这是第 5 周「评测集」的种子，也是第 7 周「回归测试」
的雏形：以后换模型、改提示词，先跑这 10 条，看分数变没变差。
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8001")
API_KEY = os.environ.get("GW_API_KEY", "dev-only-change-me")
HERE = os.path.dirname(os.path.abspath(__file__))


def _http(method, path, body=None):
    """调网关：GET /v1/vendors 或 POST /v1/classify，返回解析好的 JSON。"""
    url = GATEWAY_URL + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("X-API-Key", API_KEY)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fake_classify(vendor, case):
    """--fake 模式：不调真厂商。故意把第 9 条（mixed-mostly-ok）判错，
    用来验证脚本的错题统计逻辑是不是真的在工作。"""
    label = case["expected"]
    if case["id"] == "mixed-mostly-ok":
        label = "negative"  # 假装这家把混合情绪判反了
    return {
        "label": label,
        "confidence": 0.9,
        "cost_usd": 0.00001,
        "latency_ms": 500.0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true", help="离线自测：不用真网关")
    args = parser.parse_args()

    with open(os.path.join(HERE, "eval-set.json"), encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    print(f"评测集：{len(cases)} 条探针句\n")

    if args.fake:
        vendors = ["deepseek", "bailian", "glm"]
        print("（--fake 离线模式：厂商返回是假的，只验脚本逻辑）\n")
    else:
        try:
            vendors = [v["name"] for v in _http("GET", "/v1/vendors") if v["configured"]]
        except (urllib.error.URLError, OSError) as e:
            print(f"连不上网关 {GATEWAY_URL}：{e}")
            print("先在另一个标签页起服务：.venv/bin/uvicorn app.main:app --port 8001")
            sys.exit(1)
        if not vendors:
            print("网关里一家厂商都没配置，.env 里先填 key。")
            sys.exit(1)
    print(f"参评厂商：{', '.join(vendors)}\n")

    results = {}
    for vendor in vendors:
        correct = 0
        conf_sum = 0.0
        cost_sum = 0.0
        lat_sum = 0.0
        wrong = []
        for case in cases:
            if args.fake:
                r = fake_classify(vendor, case)
            else:
                try:
                    r = _http("POST", "/v1/classify", {"text": case["text"], "vendor": vendor})
                except Exception as e:  # noqa: BLE001 - 单条失败不中断整轮
                    wrong.append((case, "请求失败", str(e)))
                    continue
            conf_sum += r["confidence"]
            cost_sum += r["cost_usd"]
            lat_sum += r["latency_ms"]
            if r["label"] == case["expected"]:
                correct += 1
            else:
                wrong.append((case, r["label"], r["confidence"]))
        n = len(cases)
        results[vendor] = {
            "correct": correct,
            "total": n,
            "avg_conf": conf_sum / n,
            "cost": cost_sum,
            "avg_lat": lat_sum / n,
            "wrong": wrong,
        }

    print("=" * 64)
    print(f"{'厂商':<10}{'判对':<8}{'平均置信度':<12}{'总成本':<12}{'平均延迟'}")
    print("-" * 64)
    for vendor, r in results.items():
        print(
            f"{vendor:<10}{r['correct']}/{r['total']:<7}"
            f"{r['avg_conf']:<12.2f}${r['cost']:<11.6f}{r['avg_lat']:.0f}ms"
        )
    print("=" * 64)

    for vendor, r in results.items():
        if not r["wrong"]:
            print(f"\n{vendor}：10 条全对 ✅")
            continue
        print(f"\n{vendor} 判错的 {len(r['wrong'])} 条：")
        for case, got, conf in r["wrong"]:
            print(f"  · {case['text']}")
            print(f"    标准答案 {case['expected']}，它判成 {got}（置信度 {conf}）")
            print(f"    考的是：{case['why']}")

    print("\n怎么读这张表：")
    print("  判对条数看谁更稳；平均置信度看谁更敢肯定；总成本看跑 10 条花了多少钱；")
    print("  GLM 免费所以成本是 0，但如果它判对条数也低，'免费'就不等于'划算'。")


if __name__ == "__main__":
    main()
