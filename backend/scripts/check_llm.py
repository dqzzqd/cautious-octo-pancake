"""检查真实大模型配置是否可用。

用法： .venv/Scripts/python.exe scripts/check_llm.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.services.llm import MockLLMProvider, get_provider  # noqa: E402


def main() -> int:
    settings = get_settings()
    provider = get_provider(settings)
    print(f"provider={provider.name} model={provider.model} base={settings.llm_base_url or '-'}")
    if isinstance(provider, MockLLMProvider):
        print("当前是 Mock。请在 backend/.env 设置：")
        print("LLM_PROVIDER=openai_compatible")
        print("LLM_BASE_URL=...")
        print("LLM_API_KEY=...")
        print("LLM_MODEL=...")
        return 1

    answer = provider.complete_text("你是一个简洁的助手。", "只回答两个字：正常")
    if answer is None:
        print(f"调用失败：{provider.last_error}（{provider.last_latency_ms}ms）")
        return 1
    print(f"调用成功：{answer.strip()!r}（{provider.last_latency_ms}ms）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
