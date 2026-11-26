"""项目 1 — 多模型网关。

统一接口后端：POST /v1/classify 带 vendor 参数切换厂商，业务代码不感知厂商差异。
带 API Key 鉴权、结构化输出校验+重试、超时重试、token 用量与成本统计。
"""
import json
import logging
import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from . import gateway
from .config import settings
from .providers import PROVIDERS
from .schemas import ClassifyRequest, ClassifyResponse, HealthResponse

logger = logging.getLogger("gateway")


def configure_logging() -> None:
    class JsonFormatter(logging.Formatter):
        def format(self, record: logging.LogRecord) -> str:
            payload = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
                "level": record.levelname,
                "logger": record.name,
                "msg": record.getMessage(),
            }
            if record.exc_info:
                payload["exc"] = self.formatException(record.exc_info)
            return json.dumps(payload, ensure_ascii=False)

    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)


configure_logging()

app = FastAPI(title="project-1-gateway", version="0.1.0")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    if api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="invalid or missing API key")
    return api_key


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    start = time.monotonic()
    response = await call_next(request)
    logger.info(
        "request %s %s -> %s in %.1fms request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        (time.monotonic() - start) * 1000,
        request_id,
    )
    response.headers["X-Request-Id"] = request_id
    return response


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="project-1-gateway")


@app.get("/v1/vendors")
def vendors(_: str = Depends(verify_api_key)) -> list[dict]:
    """每家厂商的配置状态：configured=False 的是还没配 key。"""
    return [
        {
            "name": p.name,
            "model": p.model_name,
            "base_url": p.url,
            "configured": p.configured,
        }
        for p in PROVIDERS.values()
    ]


@app.post("/v1/classify", response_model=ClassifyResponse)
def classify(body: ClassifyRequest, _: str = Depends(verify_api_key)) -> ClassifyResponse:
    try:
        result = gateway.classify(body.vendor, body.text, timeout=settings.timeout)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    logger.info(
        "classify vendor=%s label=%s confidence=%.2f cost=$%.6f",
        result["vendor"], result["label"], result["confidence"], result["cost_usd"],
    )
    return ClassifyResponse(**result)


@app.get("/v1/stats")
def stats(_: str = Depends(verify_api_key)) -> dict:
    """进程内累计：每家调了多少次、花了多少 token、估算多少钱。"""
    return gateway.STATS
