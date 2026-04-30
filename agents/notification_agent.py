"""
Agent 4 - 通知 Agent
职责：将工单处理结果推送到各个通知渠道
支持：Console / Webhook (飞书/钉钉/企业微信) / Slack
"""
import json
import logging
import requests
from datetime import datetime
from typing import List
from core.llm_client import LLMClient
from models.ticket import Ticket
from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class NotificationAgent(BaseAgent):
    """通知推送 Agent"""
    
    # 飞书消息卡片模板
    FEISHU_TEMPLATE = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": ""},
                "template": ""
            },
            "elements": []
        }
    }
    
    def __init__(self, llm_client: LLMClient, config: dict = None):
        super().__init__("NotificationAgent", llm_client)
        self.config = config or {}
        self.channels = self.config.get("channels", ["console"])
        self.webhook_url = self.config.get("webhook_url", "")
    
    def process(self, ticket: Ticket, **kwargs) -> Ticket:
        input_summary = f"ticket_id={ticket.ticket_id}, channels={self.channels}"
        
        sent_channels = []
        all_success = True
        errors = []
        
        for channel in self.channels:
            try:
                if channel == "console":
                    self._notify_console(ticket)
                    sent_channels.append("console")
                elif channel == "webhook" and self.webhook_url:
                    self._notify_webhook(ticket)
                    sent_channels.append("webhook")
                elif channel == "slack":
                    self._notify_slack(ticket)
                    sent_channels.append("slack")
            except Exception as e:
                all_success = False
                errors.append(f"{channel}: {str(e)}")
                logger.error(f"Notification failed for {channel}: {e}")
        
        ticket.notification_sent = all_success
        ticket.notification_channels = sent_channels
        
        output_summary = f"sent_to={sent_channels}, all_success={all_success}"
        self._log(ticket, input_summary, output_summary, 0, 0, all_success, "; ".join(errors))
        return ticket
    
    def _notify_console(self, ticket: Ticket):
        """控制台输出 - 日志通知"""
        urgency_emoji = {
            "critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"
        }
        emoji = urgency_emoji.get(ticket.urgency.value if ticket.urgency else "medium", "⚪")
        
        print("\n" + "=" * 70)
        print(f"{emoji} 新工单通知 | {ticket.ticket_id}")
        print("=" * 70)
        print(f"  类别:     {ticket.category.value if ticket.category else 'N/A'}")
        print(f"  紧急程度: {ticket.urgency.value if ticket.urgency else 'N/A'}")
        print(f"  指派人:   {ticket.assigned_to or '待分配'}")
        print(f"  发件人:   {ticket.sender_name} <{ticket.sender_email}>")
        print(f"  主题:     {ticket.subject}")
        print(f"  摘要:     {ticket.summary}")
        if ticket.key_points:
            print(f"  关键要点:")
            for kp in ticket.key_points:
                print(f"    - {kp}")
        print("=" * 70 + "\n")
    
    def _notify_webhook(self, ticket: Ticket):
        """Webhook 通知（飞书/钉钉/企业微信）"""
        payload = {
            "msg_type": "text",
            "content": {
                "text": self._format_notification_text(ticket)
            }
        }
        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.info(f"Webhook sent: status={resp.status_code}")
        except requests.RequestException as e:
            logger.error(f"Webhook failed: {e}")
            raise
    
    def _notify_slack(self, ticket: Ticket):
        """Slack 通知"""
        if not self.webhook_url:
            logger.warning("Slack webhook URL not configured")
            return
        
        urgency_color = {
            "critical": "#FF0000", "high": "#FFA500",
            "medium": "#FFD700", "low": "#36A64F"
        }
        color = urgency_color.get(ticket.urgency.value if ticket.urgency else "medium", "#CCCCCC")
        
        payload = {
            "attachments": [{
                "color": color,
                "title": f"[{ticket.urgency.value.upper() if ticket.urgency else 'MEDIUM'}] {ticket.subject}",
                "title_link": f"https://tickets.example.com/{ticket.ticket_id}",
                "text": ticket.summary,
                "fields": [
                    {"title": "类别", "value": ticket.category.value if ticket.category else "N/A", "short": True},
                    {"title": "指派人", "value": ticket.assigned_to or "待分配", "short": True},
                    {"title": "发件人", "value": f"{ticket.sender_name} <{ticket.sender_email}>", "short": False},
                ],
                "footer": f"工单ID: {ticket.ticket_id}",
                "ts": int(datetime.now().timestamp())
            }]
        }
        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=10)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.error(f"Slack notification failed: {e}")
            raise
    
    def _format_notification_text(self, ticket: Ticket) -> str:
        urgency_label = {
            "critical": "🔴 紧急", "high": "🟠 高",
            "medium": "🟡 中", "low": "🟢 低"
        }
        ulabel = urgency_label.get(ticket.urgency.value if ticket.urgency else "medium", "⚪ 未知")
        
        lines = [
            f"📧 新工单通知",
            f"",
            f"工单ID: {ticket.ticket_id}",
            f"类别: {ticket.category.value if ticket.category else 'N/A'}",
            f"紧急: {ulabel}",
            f"指派人: {ticket.assigned_to or '待分配'}",
            f"发件人: {ticket.sender_name} <{ticket.sender_email}>",
            f"主题: {ticket.subject}",
        ]
        if ticket.summary:
            lines.append(f"摘要: {ticket.summary}")
        if ticket.background_brief:
            lines.append(f"背景: {ticket.background_brief[:200]}...")
        
        return "\n".join(lines)
