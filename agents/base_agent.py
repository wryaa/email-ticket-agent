"""
Agent 基类 - 所有 Agent 的抽象基类
提供统一的日志、计时、错误处理
"""
import time
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict
from core.llm_client import LLMClient
from models.ticket import Ticket, AgentLog

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Agent 基类"""
    
    def __init__(self, name: str, llm_client: LLMClient):
        self.name = name
        self.llm = llm_client
    
    @abstractmethod
    def process(self, ticket: Ticket, **kwargs) -> Ticket:
        """处理工单，返回更新后的工单"""
        pass
    
    def _log(self, ticket: Ticket, input_summary: str, output_summary: str,
             duration_ms: float, tokens_used: int, success: bool = True,
             error_message: str = ""):
        """记录执行日志"""
        log_entry = AgentLog(
            agent_name=self.name,
            input_summary=input_summary,
            output_summary=output_summary,
            duration_ms=duration_ms,
            tokens_used=tokens_used,
            success=success,
            error_message=error_message,
        )
        ticket.agent_logs.append(log_entry)
        logger.info(f"[{self.name}] done in {duration_ms:.0f}ms, tokens={tokens_used}, success={success}")
    
    def _run_with_timing(self, ticket: Ticket, fn, input_summary: str) -> tuple:
        """执行并计时"""
        start = time.perf_counter()
        tokens = 0
        try:
            result, tokens = fn()
            elapsed = (time.perf_counter() - start) * 1000
            return result, elapsed, tokens, True, ""
        except Exception as e:
            elapsed = (time.perf_counter() - start) * 1000
            logger.error(f"[{self.name}] failed: {e}")
            return None, elapsed, tokens, False, str(e)
