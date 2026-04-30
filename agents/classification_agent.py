"""
Agent 1 - 分类 Agent
职责：分析邮件内容，提取意图类别 + 紧急程度
使用 LLM 进行深度语义理解，支持降级规则引擎
"""
import json
import logging
from core.llm_client import LLMClient
from core.email_parser import EmailParser
from models.ticket import Ticket, TicketCategory, UrgencyLevel, TicketStatus
from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

CLASSIFICATION_PROMPT = """你是一个专业的客户支持工单分类专家。请分析以下邮件，返回 JSON 格式的分类结果。

## 分类类别
- bug_report: 系统缺陷、功能错误、报错异常
- feature_request: 功能建议、优化需求、新特性请求
- billing_inquiry: 账单问题、付款失败、退款、发票
- account_issue: 账号问题、登录失败、权限、密码重置
- technical_support: 技术咨询、配置帮助、集成问题
- general_inquiry: 一般咨询、其他问题

## 紧急程度
- critical: 核心系统宕机、数据丢失、安全漏洞、影响所有用户
- high: 主要功能不可用、严重影响业务、有明确截止时间
- medium: 功能受限、有临时解决方案、影响单个用户
- low: 一般咨询、建议、不影响使用的小问题

## 分类依据
1. 重点关注邮件中的动词和名词
2. 判断发件人的紧急程度信号（如 urgent, asap, 紧急）
3. 结合发件人身份（管理员 vs 普通用户）

## 输出格式（严格 JSON）
{"category": "类别", "urgency": "紧急程度", "confidence": 0.85, "reason": "分类理由（50字内）"}
"""


class ClassificationAgent(BaseAgent):
    """邮件分类 Agent"""
    
    def __init__(self, llm_client: LLMClient):
        super().__init__("ClassificationAgent", llm_client)
    
    def process(self, ticket: Ticket, **kwargs) -> Ticket:
        parsed = EmailParser.parse(ticket.raw_email)
        metadata = EmailParser.extract_metadata(parsed)
        
        user_message = f"""
## 邮件信息
发件人: {ticket.sender_name} <{ticket.sender_email}>
主题: {ticket.subject}
正文:
{ticket.body[:3000]}

## 辅助信息
含附件: {metadata['has_attachment']}
含错误日志: {metadata['contains_error_log']}
含链接: {metadata['contains_url']}
情绪信号: {metadata['sentiment_signals']}
"""
        
        input_summary = f"subject={ticket.subject[:50]}, sentiment={metadata['sentiment_signals']}"
        
        def do_classify():
            return self.llm.call_with_json_output(
                system_prompt=CLASSIFICATION_PROMPT,
                user_message=user_message,
            )
        
        result, elapsed, tokens, success, error = self._run_with_timing(
            ticket, do_classify, input_summary
        )
        
        if success and result:
            cat = result.get("category", "general_inquiry")
            urg = result.get("urgency", "medium")
            valid_cats = {e.value for e in TicketCategory}
            valid_urgs = {e.value for e in UrgencyLevel}
            ticket.category = TicketCategory(cat) if cat in valid_cats else TicketCategory.GENERAL_INQUIRY
            ticket.urgency = UrgencyLevel(urg) if urg in valid_urgs else UrgencyLevel.MEDIUM
            ticket.classification_confidence = result.get("confidence", 0.7)
            ticket.classification_reason = result.get("reason", "")
            ticket.status = TicketStatus.CLASSIFIED
            output_summary = f"category={ticket.category.value}, urgency={ticket.urgency.value}, conf={ticket.classification_confidence:.2f}"
        else:
            ticket = self._fallback_classify(ticket, metadata)
            output_summary = f"fallback: category={ticket.category.value}, urgency={ticket.urgency.value}"
        
        self._log(ticket, input_summary, output_summary, elapsed, tokens, success, error)
        return ticket
    
    def _fallback_classify(self, ticket: Ticket, metadata: dict) -> Ticket:
        """LLM 不可用时的规则降级分类"""
        body_lower = ticket.body.lower() + " " + ticket.subject.lower()
        
        if any(w in body_lower for w in ["bug", "error", "crash", "broken", "fail", "exception", "traceback"]):
            ticket.category = TicketCategory.BUG_REPORT
        elif any(w in body_lower for w in ["feature", "suggest", "improve", "wish", "希望"]):
            ticket.category = TicketCategory.FEATURE_REQUEST
        elif any(w in body_lower for w in ["billing", "invoice", "payment", "refund", "charge", "付款", "退款"]):
            ticket.category = TicketCategory.BILLING_INQUIRY
        elif any(w in body_lower for w in ["login", "password", "account", "cannot access", "登录", "密码"]):
            ticket.category = TicketCategory.ACCOUNT_ISSUE
        elif any(w in body_lower for w in ["how", "config", "setup", "install", "怎么", "如何"]):
            ticket.category = TicketCategory.TECHNICAL_SUPPORT
        else:
            ticket.category = TicketCategory.GENERAL_INQUIRY
        
        if metadata["sentiment_signals"] == "urgent" or any(
            w in body_lower for w in ["urgent", "critical", "p0", "down", "宕机", "紧急"]
        ):
            ticket.urgency = UrgencyLevel.CRITICAL
        elif any(w in body_lower for w in ["asap", "high priority", "尽快", "重要"]):
            ticket.urgency = UrgencyLevel.HIGH
        elif any(w in body_lower for w in ["whenever", "no rush", "不急"]):
            ticket.urgency = UrgencyLevel.LOW
        else:
            ticket.urgency = UrgencyLevel.MEDIUM
        
        ticket.classification_confidence = 0.5
        ticket.classification_reason = "Fallback rule-based classification"
        ticket.status = TicketStatus.CLASSIFIED
        return ticket
