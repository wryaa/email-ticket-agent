"""
数据库层 - SQLite 工单持久化
支持工单 CRUD、审计日志、团队管理、统计分析
"""
import sqlite3
import json
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class TicketDatabase:
    """工单数据库管理"""
    
    def __init__(self, db_path: str = "data/tickets.db"):
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        self.db_path = db_path
        self._init_db()
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn
    
    def _init_db(self):
        with self._get_conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    sender_email TEXT NOT NULL,
                    sender_name TEXT DEFAULT 'unknown',
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    raw_email TEXT NOT NULL,
                    received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    category TEXT,
                    urgency TEXT,
                    classification_confidence REAL DEFAULT 0.0,
                    classification_reason TEXT DEFAULT '',
                    assigned_to TEXT,
                    routing_reason TEXT DEFAULT '',
                    routing_confidence REAL DEFAULT 0.0,
                    summary TEXT DEFAULT '',
                    background_brief TEXT DEFAULT '',
                    key_points TEXT DEFAULT '[]',
                    notification_sent INTEGER DEFAULT 0,
                    notification_channels TEXT DEFAULT '[]',
                    archived INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'received',
                    agent_logs TEXT DEFAULT '[]',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                
                CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
                CREATE INDEX IF NOT EXISTS idx_tickets_category ON tickets(category);
                CREATE INDEX IF NOT EXISTS idx_tickets_urgency ON tickets(urgency);
                CREATE INDEX IF NOT EXISTS idx_tickets_assigned ON tickets(assigned_to);
                CREATE INDEX IF NOT EXISTS idx_tickets_received ON tickets(received_at);
                
                CREATE TABLE IF NOT EXISTS team_members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    roles TEXT NOT NULL DEFAULT '[]',
                    skills TEXT NOT NULL DEFAULT '[]',
                    workload_capacity INTEGER DEFAULT 5,
                    current_workload INTEGER DEFAULT 0,
                    active INTEGER DEFAULT 1
                );
                
                CREATE TABLE IF NOT EXISTS ticket_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id)
                );
            """)
            
            # 初始化团队成员
            conn.execute("DELETE FROM team_members")
            members = [
                ("张三", '["backend", "database"]', '["Python", "PostgreSQL", "Redis"]', 5, 0),
                ("李四", '["frontend", "mobile"]', '["React", "Flutter", "UI/UX"]', 4, 0),
                ("王五", '["devops", "security"]', '["Docker", "K8s", "AWS", "CI/CD"]', 3, 0),
                ("赵六", '["customer_support", "billing"]', '["CRM", "Stripe", "customer_communication"]', 6, 0),
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO team_members (name, roles, skills, workload_capacity, current_workload) VALUES (?,?,?,?,?)",
                members
            )
            logger.info(f"Database initialized at {self.db_path}")
    
    def insert_ticket(self, ticket_data: Dict[str, Any]) -> bool:
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO tickets (ticket_id, sender_email, sender_name, subject, body, raw_email)
                VALUES (:ticket_id, :sender_email, :sender_name, :subject, :body, :raw_email)
            """, ticket_data)
            self._audit_log(conn, ticket_data["ticket_id"], "System", "created")
        return True
    
    def update_ticket(self, ticket_id: str, updates: Dict[str, Any]) -> bool:
        if not updates:
            return False
        set_clause = ", ".join(f"{k} = :{k}" for k in updates)
        updates["ticket_id"] = ticket_id
        updates["updated_at"] = datetime.now().isoformat()
        with self._get_conn() as conn:
            conn.execute(
                f"UPDATE tickets SET {set_clause}, updated_at = :updated_at WHERE ticket_id = :ticket_id",
                updates
            )
        return True
    
    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            return dict(row) if row else None
    
    def get_tickets_by_status(self, status: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM tickets WHERE status = ? ORDER BY received_at DESC LIMIT ?",
                (status, limit)
            ).fetchall()
            return [dict(r) for r in rows]
    
    def get_team_workload(self) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT name, roles, skills, workload_capacity, current_workload FROM team_members WHERE active = 1"
            ).fetchall()
            return [dict(r) for r in rows]
    
    def get_stats(self) -> Dict[str, Any]:
        with self._get_conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            by_status = conn.execute("SELECT status, COUNT(*) as cnt FROM tickets GROUP BY status").fetchall()
            by_category = conn.execute("SELECT category, COUNT(*) as cnt FROM tickets WHERE category IS NOT NULL GROUP BY category").fetchall()
            by_urgency = conn.execute("SELECT urgency, COUNT(*) as cnt FROM tickets WHERE urgency IS NOT NULL GROUP BY urgency").fetchall()
            return {
                "total_tickets": total,
                "by_status": {r["status"]: r["cnt"] for r in by_status},
                "by_category": {r["category"]: r["cnt"] for r in by_category},
                "by_urgency": {r["urgency"]: r["cnt"] for r in by_urgency},
            }
    
    def _audit_log(self, conn, ticket_id: str, agent_name: str, action: str, details: str = ""):
        conn.execute(
            "INSERT INTO ticket_audit_log (ticket_id, agent_name, action, details) VALUES (?,?,?,?)",
            (ticket_id, agent_name, action, details)
        )
