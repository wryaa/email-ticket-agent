"""
Agent 5 - 归档 Agent
职责：将处理完成的工单持久化到数据库，生成审计日志
这是多 Agent 流程的终点
"""
import json
import logging
from datetime import datetime
from core.llm_client import LLMClient
from core.database import TicketDatabase
from models.ticket import Ticket
from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class ArchivingAgent(BaseAgent):
    """工单归档 Agent"""
    
    def __init__(self, llm_client: LLMClient, database: TicketDatabase):
        super().__init__("ArchivingAgent", llm_client)
        self.db = database
    
    def process(self, ticket: Ticket, **kwargs) -> Ticket:
        input_summary = f"ticket_id={ticket.ticket_id}, status={ticket.status.value if ticket.status else 'unknown'}"
        
        try:
            # 将 Agent 执行日志序列化为 JSON
            agent_logs_json = json.dumps(
                [log.model_dump(mode="json") for log in ticket.agent_logs],
                ensure_ascii=False,
                default=str
            )
            
            # 准备数据库更新
            updates = {
                "category": ticket.category.value if ticket.category else None,
                "urgency": ticket.urgency.value if ticket.urgency else None,
                "classification_confidence": ticket.classification_confidence,
                "classification_reason": ticket.classification_reason,
                "assigned_to": ticket.assigned_to,
                "routing_reason": ticket.routing_reason,
                "routing_confidence": ticket.routing_confidence,
                "summary": ticket.summary,
                "background_brief": ticket.background_brief,
                "key_points": json.dumps(ticket.key_points, ensure_ascii=False),
                "notification_sent": 1 if ticket.notification_sent else 0,
                "notification_channels": json.dumps(ticket.notification_channels, ensure_ascii=False),
                "archived": 1,
                "status": ticket.status.value if ticket.status else "received",
                "agent_logs": agent_logs_json,
            }
            
            # 检查工单是否已存在
            existing = self.db.get_ticket(ticket.ticket_id)
            if existing:
                self.db.update_ticket(ticket.ticket_id, updates)
                logger.info(f"Ticket {ticket.ticket_id} updated in database")
            else:
                # 插入新工单
                ticket_data = {
                    "ticket_id": ticket.ticket_id,
                    "sender_email": ticket.sender_email,
                    "sender_name": ticket.sender_name,
                    "subject": ticket.subject,
                    "body": ticket.body,
                    "raw_email": ticket.raw_email,
                }
                self.db.insert_ticket(ticket_data)
                self.db.update_ticket(ticket.ticket_id, updates)
                logger.info(f"Ticket {ticket.ticket_id} inserted into database")
            
            ticket.archived = True
            output_summary = f"archived successfully, agent_logs_count={len(ticket.agent_logs)}"
            success = True
            
        except Exception as e:
            logger.error(f"Archive failed: {e}")
            output_summary = f"archive failed: {str(e)}"
            success = False
        
        self._log(ticket, input_summary, output_summary, 0, 0, success)
        return ticket
