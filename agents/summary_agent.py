"""
Agent 3 - 摘要 Agent
职责：生成工单的一句话摘要 + 500字背景简报 + 关键要点提取
帮助接手人快速理解问题全貌，减少信息获取成本
"""
import logging
from core.llm_client import LLMClient
from models.ticket import Ticket, TicketStatus
from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = """你是一个资深的客户支持分析师。请阅读以下工单，生成结构化摘要。

## 要求
1. one_liner: 一句话概述（30字以内）
2. background_brief: 背景简报，包含：
   - 用户遇到了什么问题
   - 问题的影响范围
   - 用户期望的解决方案
   - 是否有紧急时间要求
   - 相关的技术上下文
   控制在300-500字
3. key_points: 3-5个关键要点，每个不超过15字
4. related_history: 推测可能与哪些历史问题相关（如没有则写"无"）

## 输出格式（严格 JSON）
{"one_liner": "...", "background_brief": "...", "key_points": ["..."], "related_history": "..."}
"""


class SummaryAgent(BaseAgent):
    """工单摘要 Agent"""
    
    def __init__(self, llm_client: LLMClient):
        super().__init__("SummaryAgent", llm_client)
    
    def process(self, ticket: Ticket, **kwargs) -> Ticket:
        user_message = f"""
## 工单基本信息
工单ID: {ticket.ticket_id}
分类: {ticket.category.value if ticket.category else 'unknown'}
紧急程度: {ticket.urgency.value if ticket.urgency else 'unknown'}
指派人: {ticket.assigned_to or '未分配'}

## 邮件内容
发件人: {ticket.sender_name} <{ticket.sender_email}>
主题: {ticket.subject}
正文:
{ticket.body}
"""
        
        input_summary = f"subject={ticket.subject[:50]}, body_len={len(ticket.body)}"
        
        def do_summarize():
            return self.llm.call_with_json_output(
                system_prompt=SUMMARY_PROMPT,
                user_message=user_message,
            )
        
        result, elapsed, tokens, success, error = self._run_with_timing(
            ticket, do_summarize, input_summary
        )
        
        if success and result:
            ticket.summary = result.get("one_liner", "")
            ticket.background_brief = result.get("background_brief", "")
            ticket.key_points = result.get("key_points", [])
            output_summary = f"one_liner={ticket.summary[:50]}, key_points={len(ticket.key_points)}"
        else:
            ticket = self._fallback_summarize(ticket)
            output_summary = f"fallback: summary_len={len(ticket.summary)}"
        
        self._log(ticket, input_summary, output_summary, elapsed, tokens, success, error)
        return ticket
    
    def _fallback_summarize(self, ticket: Ticket) -> Ticket:
        """降级摘要：基于文本截取"""
        body = ticket.body
        ticket.summary = ticket.subject
        ticket.background_brief = (
            f"发件人 {ticket.sender_name} 通过邮件报告了关于 '{ticket.subject}' 的问题。"
            f"邮件正文共 {len(body)} 字符。"
            f"工单分类为 {ticket.category.value if ticket.category else 'unknown'}，"
            f"紧急程度 {ticket.urgency.value if ticket.urgency else 'unknown'}。"
        )
        ticket.key_points = [
            f"主题: {ticket.subject[:20]}",
            f"分类: {ticket.category.value if ticket.category else 'unknown'}",
            f"紧急: {ticket.urgency.value if ticket.urgency else 'unknown'}",
        ]
        return ticket
