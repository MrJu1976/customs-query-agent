"""阿里云百炼 DashScope 调用封装。密钥仅从环境变量读取。"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from customs_agent.config import Settings, get_settings


class DashScopeClient:
    """Qwen 对话封装；无 API Key 时返回明确错误，不静默编造。"""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._available: Optional[bool] = None

    @property
    def available(self) -> bool:
        return self.settings.has_api_key

    def chat(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        if not self.settings.has_api_key:
            raise RuntimeError(
                "未配置 DASHSCOPE_API_KEY。请复制 .env.example 为 .env 并填入百炼 API Key。"
            )

        # 延迟导入，便于无 Key 时做结构检查
        import dashscope
        from dashscope import Generation

        dashscope.api_key = self.settings.dashscope_api_key
        resp = Generation.call(
            model=self.settings.dashscope_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            result_format="message",
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"DashScope 调用失败: status={resp.status_code} code={getattr(resp, 'code', None)} "
                f"message={getattr(resp, 'message', None)}"
            )
        content = resp.output.choices[0].message.content
        return content if isinstance(content, str) else str(content)

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        """要求模型返回 JSON；解析失败时抛错。"""
        text = self.chat(
            system + "\n\n请严格输出一个 JSON 对象，不要 Markdown 代码围栏以外的说明文字。",
            user,
            temperature=temperature,
        )
        return parse_json_loose(text)


def parse_json_loose(text: str) -> dict[str, Any]:
    """尽量从模型输出中提取 JSON 对象。"""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 提取 ```json ... ``` 或首个 { ... }
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        return json.loads(fence.group(1).strip())
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError(f"无法解析模型 JSON 输出: {text[:200]}...")
