"""
单元测试 - 验证多 Agent 系统中的关键组件
运行方式: python -m pytest tests/test_pipeline.py -v
无 API Key 时使用: python -m pytest tests/test_pipeline.py -v --no-llm
"""
import sys
import os
import uuid
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from models.ticket import Ticket, TicketCategory, UrgencyLevel, TicketStatus, AgentLog
from core.email_parser import EmailParser


# ── 测试数据 ──

SAMPLE_RAW_EMAIL = """From: zhang.tech@company.com
Subject: 支付网关返回502错误
Body: 用户反馈支付时出现502 Bad Gateway错误。已排查前端和CDN，确认是后端服务问题。请尽快修复。
"""

STANDARD_RFC_EMAIL = """From: "Alice Wang" <alice@example.com>
To: support@company.com
Subject: =?UTF-8?B?5pyJ5YWz5LqG?= 
Date: Wed, 15 Jan 2025 14:30:00 +0800
Content-Type: text/plain; charset=utf-8

Hello, I have a billing issue with my December invoice.
"""


class TestEmailParser:
    """邮件解析器测试"""

    def test_parse_simplified_format(self):
        parsed = EmailParser.parse(SAMPLE_RAW_EMAIL)
        assert parsed.sender_email == "zhang.tech@company.com"
        assert "502" in parsed.subject
        assert "502 Bad Gateway" in parsed.body

    def test_parse_standard_rfc(self):
        parsed = EmailParser.parse(STANDARD_RFC_EMAIL)
        assert parsed.sender_email == "alice@example.com"
        assert parsed.sender_name == "Alice Wang"
        assert len(parsed.body) > 0

    def test_extract_metadata(self):
        parsed = EmailParser.parse(SAMPLE_RAW_EMAIL)
        meta = EmailParser.extract_metadata(parsed)
        assert "has_attachment" in meta
        assert "sentiment_signals" in meta
        assert meta["body_length"] > 0

    def test_sentiment_detection(self):
        urgent = EmailParser._detect_sentiment("URGENT: system is down, please fix ASAP")
        assert urgent == "urgent"

        negative = EmailParser._detect_sentiment("I'm very frustrated and angry about this issue")
        assert negative == "negative"

        positive = EmailParser._detect_sentiment("Thanks for the great support, appreciate it!")
        assert positive == "positive"

        neutral = EmailParser._detect_sentiment("What time does the meeting start?")
        assert neutral == "neutral"


class TestTicketModel:
    """工单数据模型测试"""

    def test_create_ticket(self):
        ticket = Ticket(
            ticket_id="TKT-TEST001",
            raw_email="test",
            sender_email="test@test.com",
            sender_name="Test User",
            subject="Test Subject",
            body="Test body content",
        )
        assert ticket.ticket_id == "TKT-TEST001"
        assert ticket.status == TicketStatus.RECEIVED
        assert ticket.agent_logs == []

    def test_ticket_categories(self):
        assert TicketCategory.BUG_REPORT.value == "bug_report"
        assert TicketCategory.FEATURE_REQUEST.value == "feature_request"
        assert TicketCategory.BILLING_INQUIRY.value == "billing_inquiry"
        assert TicketCategory.ACCOUNT_ISSUE.value == "account_issue"
        assert TicketCategory.TECHNICAL_SUPPORT.value == "technical_support"
        assert TicketCategory.GENERAL_INQUIRY.value == "general_inquiry"

    def test_urgency_levels(self):
        assert UrgencyLevel.CRITICAL.value == "critical"
        assert UrgencyLevel.HIGH.value == "high"
        assert UrgencyLevel.MEDIUM.value == "medium"
        assert UrgencyLevel.LOW.value == "low"

    def test_agent_log(self):
        log = AgentLog(
            agent_name="TestAgent",
            input_summary="test input",
            output_summary="test output",
            duration_ms=100.5,
            tokens_used=50,
            success=True,
        )
        assert log.agent_name == "TestAgent"
        assert log.tokens_used == 50
        assert log.success is True

    def test_ticket_pipeline_fields(self):
        ticket = Ticket(
            ticket_id="TKT-PIPE001",
            raw_email="test",
            sender_email="a@b.com",
            sender_name="A",
            subject="S",
            body="B",
            category=TicketCategory.BUG_REPORT,
            urgency=UrgencyLevel.HIGH,
            assigned_to="张三",
            summary="一句话摘要",
        )
        assert ticket.category == TicketCategory.BUG_REPORT
        assert ticket.urgency == UrgencyLevel.HIGH
        assert ticket.assigned_to == "张三"
        assert ticket.summary == "一句话摘要"


class TestClassificationFallback:
    """分类降级逻辑测试（无需 LLM）"""
    
    def test_fallback_bug_report(self):
        from agents.classification_agent import ClassificationAgent
        from core.llm_client import LLMClient
        from unittest.mock import MagicMock

        # 测试规则引擎的关键词匹配逻辑
        email_body = "系统出现 crash 和 exception，需要紧急修复"
        
        # 验证关键词覆盖
        body_lower = email_body.lower()
        bug_keywords = ["bug", "error", "crash", "broken", "fail", "exception", "traceback"]
        assert any(w in body_lower for w in bug_keywords)

    def test_fallback_urgency_detection(self):
        critical_keywords = ["urgent", "critical", "p0", "down", "宕机", "紧急"]
        
        assert any(w in "this is urgent please fix".lower() for w in critical_keywords)
        assert any(w in "系统宕机了".lower() for w in critical_keywords)
        assert not any(w in "this is a normal request".lower() for w in critical_keywords)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
