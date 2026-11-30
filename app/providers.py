"""项目 1：多模型网关 —— 厂商注册表。

加一家厂商 = 在 PROVIDERS 里加一行，业务代码不动。
每家的 key / 地址 / 模型都能用环境变量覆盖：
  GW_<厂商名大写>_API_KEY / GW_<厂商名大写>_BASE_URL / GW_<厂商名大写>_MODEL
价格是估算占位（美元 / 每百万 token），按各家官网现价改，别当账单依据。
"""
import os
from dataclasses import dataclass


@dataclass
class Provider:
    name: str
    base_url: str
    model: str
    price_in_per_1m: float
    price_out_per_1m: float
    # 采样温度按厂商配：多数家 0 最稳；Kimi 的推理模型只接受 1，写死 0 会被上游 400
    temperature: float = 0.0

    def _env(self, suffix: str, default: str) -> str:
        return os.environ.get(f"GW_{self.name.upper()}_{suffix}", default)

    @property
    def api_key(self) -> str:
        return self._env("API_KEY", "")

    @property
    def url(self) -> str:
        return self._env("BASE_URL", self.base_url)

    @property
    def model_name(self) -> str:
        return self._env("MODEL", self.model)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


PROVIDERS = {
    "deepseek": Provider(
        "deepseek", "https://api.deepseek.com/v1", "deepseek-chat", 0.27, 1.10
    ),
    "bailian": Provider(
        "bailian",
        "https://ws-4aovgbsjvezipp09.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "qwen-plus",
        0.11,
        0.28,
    ),
    # 下面两家是本周要逐个开号的目标：注册拿 key 后填进 .env 就自动启用
    "glm": Provider(
        "glm", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash", 0.0, 0.0
    ),
    "kimi": Provider(
        "kimi", "https://api.moonshot.cn/v1", "kimi-k3", 1.65, 1.65,
        temperature=1.0,
    ),
}
