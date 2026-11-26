"""配置：先把同目录上一层的 .env 读进环境变量（已有的不覆盖），再取值。"""
import os
from pathlib import Path


def _load_dotenv() -> None:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


class Settings:
    # 网关自己的门禁 key（跟项目 0 一样，本地默认 dev-only-change-me）
    api_key: str = os.environ.get("GW_API_KEY", "dev-only-change-me")
    timeout: float = float(os.environ.get("GW_TIMEOUT", "30"))


settings = Settings()
