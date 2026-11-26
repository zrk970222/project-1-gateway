from pydantic import BaseModel, Field


class ClassifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    vendor: str = "deepseek"


class ClassifyResponse(BaseModel):
    label: str
    confidence: float
    reason: str
    vendor: str
    model: str
    usage: dict
    cost_usd: float
    latency_ms: float


class HealthResponse(BaseModel):
    status: str
    service: str
