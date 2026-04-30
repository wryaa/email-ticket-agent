"""
LLM 客户端 - 统一的 AI 模型调用接口
支持 OpenAI / 兼容 API / 本地模型
"""
import os
import json
import time
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
import yaml

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """LLM 调用响应"""
    content: str
    tokens_used: int = 0
    model: str = ""
    duration_ms: float = 0.0


class LLMClient:
    """统一的 LLM 调用客户端"""
    
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
        
        llm_config = config["llm"]
        self.model = llm_config.get("model", "gpt-4o-mini")
        self.temperature = llm_config.get("temperature", 0.3)
        self.max_tokens = llm_config.get("max_tokens", 2048)
        self.base_url = llm_config.get("base_url", "")
        
        # API Key: 先读配置文件占位符，再读环境变量
        api_key_raw = llm_config.get("api_key", "")
        if api_key_raw.startswith("${") and api_key_raw.endswith("}"):
            env_var = api_key_raw[2:-1]
            api_key_raw = os.getenv(env_var, "")
        self.api_key = api_key_raw or os.getenv("OPENAI_API_KEY", "")
        
        if not self.api_key:
            logger.warning("未设置 API Key！请设置环境变量 OPENAI_API_KEY")
    
    def call(
        self,
        system_prompt: str,
        user_message: str,
        response_format: Optional[Dict[str, Any]] = None,
        temperature: Optional[float] = None,
    ) -> LLMResponse:
        """调用 LLM"""
        import openai
        
        start = time.perf_counter()
        
        client_kwargs = {"api_key": self.api_key}
        if self.base_url:
            client_kwargs["base_url"] = self.base_url
        
        client = openai.OpenAI(**client_kwargs)
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature or self.temperature,
            "max_tokens": self.max_tokens,
        }
        
        # DeepSeek 等兼容 API 不支持 response_format，改为在 system prompt 中要求 JSON
        # if response_format:
        #     kwargs["response_format"] = response_format
        
        try:
            response = client.chat.completions.create(**kwargs)
            elapsed = (time.perf_counter() - start) * 1000
            
            result = LLMResponse(
                content=response.choices[0].message.content or "",
                tokens_used=response.usage.total_tokens if response.usage else 0,
                model=response.model,
                duration_ms=elapsed,
            )
            logger.debug(f"LLM call: {result.tokens_used} tokens, {elapsed:.0f}ms")
            return result
            
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise
    
    def call_with_json_output(
        self,
        system_prompt: str,
        user_message: str,
        temperature: Optional[float] = None,
    ) -> tuple:
        """调用 LLM 并解析 JSON 输出，返回 (parsed_json, tokens_used)"""
        response = self.call(
            system_prompt=system_prompt,
            user_message=user_message,
            temperature=temperature,
        )
        tokens = response.tokens_used
        
        try:
            return json.loads(response.content), tokens
        except json.JSONDecodeError:
            # 尝试从文本中提取 JSON
            content = response.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            return json.loads(content.strip()), tokens
