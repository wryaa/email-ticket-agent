"""
多 Agent 编排器 - 协调5个专业 Agent 完成邮件工单全流程处理

核心逻辑流（长链推理 + 多Agent协作）：
  Agent 1 (分类) -> Agent 2 (分发) -> Agent 3 (摘要) -> Agent 4 (通知) -> Agent 5 (归档)
  
每个 Agent 的输出是下一个 Agent 的输入，构成完整的 DAG（有向无环图）Pipeline。
支持单个 Agent 故障时的优雅降级，保证流程不中断。
"""
import uuid
import time
import logging
import yaml
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

from core.llm_client import LLMClient
from core.database import TicketDatabase
from core.email_parser import EmailParser
from models.ticket import Ticket, TicketStatus
from agents.classification_agent import ClassificationAgent
from agents.routing_agent import RoutingAgent
from agents.summary_agent import SummaryAgent
from agents.notification_agent import NotificationAgent
from agents.archiving_agent import ArchivingAgent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("Orchestrator")


@dataclass
class PipelineResult:
    """编排执行结果"""
    ticket: Ticket
    pipeline_duration_ms: float
    agents_executed: List[str]
    agents_skipped: List[str]
    total_tokens_used: int
    success: bool
    error_message: str = ""


class AgentOrchestrator:
    """多 Agent 编排器 - 串联5个 Agent 形成完整 Pipeline"""
    
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path, "r", encoding="utf-8") as f:
            self.config = yaml.safe_load(f)
        
        self.llm_client = LLMClient(config_path)
        self.database = TicketDatabase(
            self.config.get("agents", {}).get("archiving", {}).get("database_path", "data/tickets.db")
        )
        
        agent_config = self.config.get("agents", {})
        
        # 实例化所有 Agent
        self.agents = {}
        if agent_config.get("classification", {}).get("enabled", True):
            self.agents["classification"] = ClassificationAgent(self.llm_client)
        if agent_config.get("routing", {}).get("enabled", True):
            self.agents["routing"] = RoutingAgent(self.llm_client, self.database)
        if agent_config.get("summary", {}).get("enabled", True):
            self.agents["summary"] = SummaryAgent(self.llm_client)
        if agent_config.get("notification", {}).get("enabled", True):
            notify_config = agent_config.get("notification", {})
            self.agents["notification"] = NotificationAgent(self.llm_client, notify_config)
        if agent_config.get("archiving", {}).get("enabled", True):
            self.agents["archiving"] = ArchivingAgent(self.llm_client, self.database)
        
        self.max_retries = self.config.get("orchestrator", {}).get("max_retries", 3)
        self.timeout_seconds = self.config.get("orchestrator", {}).get("timeout_seconds", 60)
        self.execution_mode = self.config.get("orchestrator", {}).get("execution_mode", "sequential")
        
        logger.info(f"Orchestrator initialized with agents: {list(self.agents.keys())}")
        logger.info(f"Execution mode: {self.execution_mode}")
    
    def process_email(self, raw_email: str, ticket_id: Optional[str] = None) -> PipelineResult:
        """
        处理单封邮件，执行完整的5步 Pipeline。
        
        参数:
            raw_email: 原始邮件文本
            ticket_id: 可选的工单ID，不提供则自动生成
        
        返回:
            PipelineResult: 包含处理后工单和执行统计
        """
        start_time = time.perf_counter()
        ticket_id = ticket_id or f"TKT-{uuid.uuid4().hex[:12].upper()}"
        
        # 解析邮件
        parsed = EmailParser.parse(raw_email)
        ticket = Ticket(
            ticket_id=ticket_id,
            raw_email=raw_email,
            sender_email=parsed.sender_email,
            sender_name=parsed.sender_name,
            subject=parsed.subject,
            body=parsed.body,
            attachments=parsed.attachments,
        )
        
        logger.info(f"[Pipeline Start] {ticket_id} | subject='{ticket.subject[:60]}'")
        
        agents_executed = []
        agents_skipped = []
        total_tokens = 0
        
        # ========== Step 1: 分类 Agent ==========
        if "classification" in self.agents:
            logger.info(f"[Step 1/5] Classification Agent 开始...")
            try:
                ticket = self.agents["classification"].process(ticket)
                agents_executed.append("classification")
                logger.info(f"[Step 1/5] 完成 -> category={ticket.category.value if ticket.category else 'N/A'}, urgency={ticket.urgency.value if ticket.urgency else 'N/A'}")
            except Exception as e:
                logger.error(f"[Step 1/5] Classification failed: {e}")
                agents_skipped.append("classification")
        else:
            agents_skipped.append("classification")
        
        # ========== Step 2: 分发 Agent ==========
        if "routing" in self.agents:
            logger.info(f"[Step 2/5] Routing Agent 开始...")
            try:
                ticket = self.agents["routing"].process(ticket)
                agents_executed.append("routing")
                logger.info(f"[Step 2/5] 完成 -> assigned_to={ticket.assigned_to}")
            except Exception as e:
                logger.error(f"[Step 2/5] Routing failed: {e}")
                agents_skipped.append("routing")
        else:
            agents_skipped.append("routing")
        
        # ========== Step 3: 摘要 Agent ==========
        if "summary" in self.agents:
            logger.info(f"[Step 3/5] Summary Agent 开始...")
            try:
                ticket = self.agents["summary"].process(ticket)
                agents_executed.append("summary")
                logger.info(f"[Step 3/5] 完成 -> summary='{ticket.summary[:60]}'")
            except Exception as e:
                logger.error(f"[Step 3/5] Summary failed: {e}")
                agents_skipped.append("summary")
        else:
            agents_skipped.append("summary")
        
        # ========== Step 4: 通知 Agent ==========
        if "notification" in self.agents:
            logger.info(f"[Step 4/5] Notification Agent 开始...")
            try:
                ticket = self.agents["notification"].process(ticket)
                agents_executed.append("notification")
                logger.info(f"[Step 4/5] 完成 -> channels={ticket.notification_channels}")
            except Exception as e:
                logger.error(f"[Step 4/5] Notification failed: {e}")
                agents_skipped.append("notification")
        else:
            agents_skipped.append("notification")
        
        # ========== Step 5: 归档 Agent ==========
        if "archiving" in self.agents:
            logger.info(f"[Step 5/5] Archiving Agent 开始...")
            try:
                ticket = self.agents["archiving"].process(ticket)
                agents_executed.append("archiving")
                logger.info(f"[Step 5/5] 完成 -> archived={ticket.archived}")
            except Exception as e:
                logger.error(f"[Step 5/5] Archiving failed: {e}")
                agents_skipped.append("archiving")
        else:
            agents_skipped.append("archiving")
        
        elapsed = (time.perf_counter() - start_time) * 1000
        
        # 汇总 Token 消耗
        for log_entry in ticket.agent_logs:
            total_tokens += log_entry.tokens_used
        
        logger.info(
            f"[Pipeline Complete] {ticket_id} | "
            f"executed={agents_executed}, skipped={agents_skipped}, "
            f"tokens={total_tokens}, duration={elapsed:.0f}ms"
        )
        
        return PipelineResult(
            ticket=ticket,
            pipeline_duration_ms=elapsed,
            agents_executed=agents_executed,
            agents_skipped=agents_skipped,
            total_tokens_used=total_tokens,
            success=len(agents_executed) > 0,
        )
    
    def process_batch(self, emails: List[str]) -> List[PipelineResult]:
        """批量处理邮件"""
        results = []
        for i, raw_email in enumerate(emails):
            logger.info(f"\n{'='*50}\n  Batch [{i+1}/{len(emails)}]\n{'='*50}")
            result = self.process_email(raw_email)
            results.append(result)
        return results
    
    def get_dashboard_data(self) -> Dict[str, Any]:
        """获取仪表盘数据"""
        stats = self.database.get_stats()
        team = self.database.get_team_workload()
        return {
            "stats": stats,
            "team_workload": team,
            "agents_registered": list(self.agents.keys()),
        }
