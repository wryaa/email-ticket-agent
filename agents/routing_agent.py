"""
Agent 2 - 路由/分发 Agent
职责：根据分类结果 + 团队技能矩阵，将工单分发给最合适的成员
考虑：技能匹配度、当前工作量、历史处理记录
"""
import json
import logging
from typing import List, Dict, Any
from core.llm_client import LLMClient
from core.database import TicketDatabase
from models.ticket import Ticket, TicketStatus
from agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

ROUTING_PROMPT = """你是一个智能工单分发助手。根据工单内容和团队成员的技能，选择最合适的处理人。

## 分发原则
1. 核心技能匹配度优先（类别对应角色）
2. 当前工作量均衡（避免过载）
3. bug_report 优先分配后端开发
4. feature_request 优先分配前端或对应领域
5. billing_inquiry 优先分配客服/财务
6. account_issue 可分配后端或客服
7. critical/high 紧急工单优先分配给技能最匹配且当前负载最低的人

## 输出格式（严格 JSON）
{"assigned_to": "成员名字", "reason": "分发理由（30字内）", "confidence": 0.85, "alternative_assignees": ["备选1", "备选2"]}
"""


class RoutingAgent(BaseAgent):
    """工单分发 Agent"""
    
    def __init__(self, llm_client: LLMClient, database: TicketDatabase):
        super().__init__("RoutingAgent", llm_client)
        self.db = database
    
    def process(self, ticket: Ticket, **kwargs) -> Ticket:
        # 获取团队信息
        team = self.db.get_team_workload()
        
        if not team:
            logger.warning("No team members found, using fallback")
            return self._fallback_route(ticket, team)
        
        team_desc = "\n".join([
            f"- {m['name']}: 角色={m['roles']}, 技能={m['skills']}, 当前负载={m['current_workload']}/{m['workload_capacity']}"
            for m in team
        ])
        
        user_message = f"""
## 工单信息
工单ID: {ticket.ticket_id}
分类: {ticket.category.value if ticket.category else 'unknown'}
紧急程度: {ticket.urgency.value if ticket.urgency else 'unknown'}
发件人: {ticket.sender_name} <{ticket.sender_email}>
主题: {ticket.subject}
正文摘要: {ticket.body[:800]}

## 团队成员及当前负载
{team_desc}

请选择最合适的处理人。
"""
        
        input_summary = f"category={ticket.category}, urgency={ticket.urgency}, team_size={len(team)}"
        
        def do_route():
            return self.llm.call_with_json_output(
                system_prompt=ROUTING_PROMPT,
                user_message=user_message,
            )
        
        result, elapsed, tokens, success, error = self._run_with_timing(
            ticket, do_route, input_summary
        )
        
        if success and result:
            assigned = result.get("assigned_to", "")
            # 验证指派人是否在团队中
            team_names = [m["name"] for m in team]
            if assigned not in team_names:
                assigned = self._smart_fallback(ticket, team)
            
            ticket.assigned_to = assigned
            ticket.routing_reason = result.get("reason", "")
            ticket.routing_confidence = result.get("confidence", 0.7)
            ticket.status = TicketStatus.ROUTED
            output_summary = f"assigned_to={ticket.assigned_to}, reason={ticket.routing_reason[:30]}"
        else:
            ticket = self._fallback_route(ticket, team)
            output_summary = f"fallback: assigned_to={ticket.assigned_to}"
        
        self._log(ticket, input_summary, output_summary, elapsed, tokens, success, error)
        return ticket
    
    def _smart_fallback(self, ticket: Ticket, team: List[Dict]) -> str:
        """智能降级：基于规则匹配"""
        cat = ticket.category.value if ticket.category else "general_inquiry"
        
        # 类别到角色的映射
        cat_role_map = {
            "bug_report": ["backend", "devops"],
            "feature_request": ["frontend", "backend", "mobile"],
            "billing_inquiry": ["billing", "customer_support"],
            "account_issue": ["backend", "customer_support"],
            "technical_support": ["backend", "devops"],
            "general_inquiry": ["customer_support"],
        }
        
        target_roles = cat_role_map.get(cat, ["customer_support"])
        
        best_match = None
        best_score = -1
        
        for member in team:
            roles = json.loads(member["roles"]) if isinstance(member["roles"], str) else member["roles"]
            skills = json.loads(member["skills"]) if isinstance(member["skills"], str) else member["skills"]
            
            # 技能匹配度
            role_match = len(set(roles) & set(target_roles))
            skill_count = len(skills)
            
            # 负载因子：剩余容量比例
            capacity = member["workload_capacity"]
            workload = member["current_workload"]
            load_factor = max(0, capacity - workload) / max(1, capacity)
            
            # 综合评分
            score = role_match * 10 + skill_count * 2 + load_factor * 5
            
            if score > best_score:
                best_score = score
                best_match = member["name"]
        
        return best_match or team[0]["name"]
    
    def _fallback_route(self, ticket: Ticket, team: List[Dict]) -> Ticket:
        if team:
            ticket.assigned_to = self._smart_fallback(ticket, team)
        else:
            ticket.assigned_to = "未分配"
        ticket.routing_reason = "Fallback rule-based routing"
        ticket.routing_confidence = 0.5
        ticket.status = TicketStatus.ROUTED
        return ticket
