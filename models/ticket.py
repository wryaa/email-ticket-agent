"""
邮件工单数据模型
定义所有 Agent 之间传递的数据结构
"""
from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class UrgencyLevel(str, Enum):
    """紧急程度"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketCategory(str, Enum):
    """工单类别"""
    BUG_REPORT = "bug_report"
    FEATURE_REQUEST = "feature_request"
    BILLING_INQUIRY = "billing_inquiry"
    ACCOUNT_ISSUE = "account_issue"
    TECHNICAL_SUPPORT = "technical_support"
    GENERAL_INQUIRY = "general_inquiry"


class TicketStatus(str, Enum):
    """工单状态"""
    RECEIVED = "received"          # 已接收
    CLASSIFIED = "classified"      # 已分类
    ROUTED = "routed"             # 已分发
    IN_PROGRESS = "in_progress"   # 处理中
    RESOLVED = "resolved"         # 已解决
    CLOSED = "closed"             # 已关闭


class Ticket(BaseModel):
    """邮件工单 - 贯穿所有 Agent 的核心数据结构"""
    ticket_id: str = Field(description="工单唯一ID")
    
    # 原始邮件信息
    raw_email: str = Field(description="原始邮件全文")
    sender_email: str = Field(description="发件人邮箱")
    sender_name: str = Field(default="未知", description="发件人姓名")
    subject: str = Field(description="邮件主题")
    body: str = Field(description="邮件正文（纯文本）")
    received_at: datetime = Field(default_factory=datetime.now, description="接收时间")
    attachments: List[str] = Field(default_factory=list, description="附件列表")
    
    # Agent 1 产出
    category: Optional[TicketCategory] = Field(default=None, description="分类结果")
    urgency: Optional[UrgencyLevel] = Field(default=None, description="紧急程度")
    classification_confidence: float = Field(default=0.0, description="分类置信度")
    classification_reason: str = Field(default="", description="分类理由")
    
    # Agent 2 产出
    assigned_to: Optional[str] = Field(default=None, description="指派人")
    routing_reason: str = Field(default="", description="分发理由")
    routing_confidence: float = Field(default=0.0, description="分发置信度")
    
    # Agent 3 产出
    summary: str = Field(default="", description="工单摘要")
    background_brief: str = Field(default="", description="背景简报（500字）")
    key_points: List[str] = Field(default_factory=list, description="关键要点")
    
    # Agent 4 产出
    notification_sent: bool = Field(default=False, description="通知是否已发送")
    notification_channels: List[str] = Field(default_factory=list, description="已通知渠道")
    
    # Agent 5 产出
    archived: bool = Field(default=False, description="是否已归档")
    
    # 追踪
    status: TicketStatus = Field(default=TicketStatus.RECEIVED)
    agent_logs: List[AgentLog] = Field(default_factory=list, description="Agent 执行日志")
    
    class Config:
        use_enum_values = True


class ClassificationResult(BaseModel):
    """Agent 1 分类结果"""
    category: TicketCategory
    urgency: UrgencyLevel
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


class RoutingResult(BaseModel):
    """Agent 2 分发结果"""
    assigned_to: str
    reason: str
    confidence: float = Field(ge=0.0, le=1.0)
    alternative_assignees: List[str] = Field(default_factory=list)


class SummaryResult(BaseModel):
    """Agent 3 摘要结果"""
    one_liner: str = Field(description="一句话摘要")
    background_brief: str = Field(description="背景简报")
    key_points: List[str] = Field(description="关键要点（3-5条）")
    related_history: str = Field(default="", description="关联历史工单")


class AgentLog(BaseModel):
    """Agent 执行日志"""
    agent_name: str
    timestamp: datetime = Field(default_factory=datetime.now)
    input_summary: str = Field(default="")
    output_summary: str = Field(default="")
    duration_ms: float = Field(default=0.0)
    tokens_used: int = Field(default=0)
    success: bool = Field(default=True)
    error_message: str = Field(default="")
