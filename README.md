# 智能邮件工单分发系统 - 多 Agent 协作

## 项目概述

基于 **5 个专业 AI Agent 协作** 的智能邮件工单分发系统。每个 Agent 负责一个独立环节，通过长链推理 Pipeline 串联，实现从收到邮件到归档的全自动化处理。

## 核心架构

```
原始邮件
  │
  ▼
Agent 1: 分类 Agent ──→ 意图识别 + 紧急程度判断 (LLM + 规则降级)
  │
  ▼
Agent 2: 分发 Agent ──→ 技能匹配 + 负载均衡 → 选择最佳处理人
  │
  ▼
Agent 3: 摘要 Agent ──→ 生成一句话摘要 + 500字背景简报 + 关键要点
  │
  ▼
Agent 4: 通知 Agent ──→ Console / Webhook(飞书/钉钉) / Slack 多渠道推送
  │
  ▼
Agent 5: 归档 Agent ──→ SQLite 持久化 + 审计日志 + 统计报表
```

## 核心痛点解决

- **人工分类低效**：每天数十封邮件需人工判断类别和紧急度 → Agent 自动分类，置信度评分
- **分发不均衡**：凭感觉分配导致有人过载有人空闲 → 技能矩阵 + 负载因子算法精准匹配
- **信息获取成本高**：接手人需通读全文才能理解问题 → 自动生成结构化摘要和关键要点
- **紧急工单遗漏**：critical 邮件可能被淹没 → 多渠道分级通知，高优工单特殊标记

## 快速开始

### 1. 安装依赖

```bash
cd email-ticket-agent
pip install -r requirements.txt
```

### 2. 配置 API Key

```bash
cp .env.example .env
# 编辑 .env 填入你的 OPENAI_API_KEY
```

### 3. 运行

```bash
# 演示模式：处理6封内置示例邮件
python main.py --demo

# 查看仪表盘统计
python main.py --dashboard

# 从文件读取邮件
python main.py --email-file sample_emails/bug_report.eml

# 交互模式：手动粘贴
python main.py
```

## 项目结构

```
email-ticket-agent/
├── main.py                  # CLI 入口
├── orchestrator.py          # 多Agent编排器（Pipeline核心）
├── config.yaml              # 配置文件（模型/团队/渠道）
├── requirements.txt
├── .env.example
│
├── agents/                  # 5个专业Agent
│   ├── base_agent.py        # 基类（日志/计时/错误处理）
│   ├── classification_agent.py  # Agent 1: 分类
│   ├── routing_agent.py     # Agent 2: 分发
│   ├── summary_agent.py     # Agent 3: 摘要
│   ├── notification_agent.py    # Agent 4: 通知
│   └── archiving_agent.py   # Agent 5: 归档
│
├── core/                    # 核心基础设施
│   ├── llm_client.py        # 统一LLM调用接口
│   ├── email_parser.py      # 邮件解析器（RFC 2822）
│   └── database.py          # SQLite持久化层
│
├── models/
│   └── ticket.py            # 工单数据模型（Pydantic）
│
├── data/                    # 数据库文件（自动生成）
├── sample_emails/           # 示例邮件
└── tests/                   # 测试用例
```

## 关键特性

- **优雅降级**：LLM 不可用时自动切换规则引擎，流程不中断
- **Agent 日志追踪**：每个 Agent 的执行时间、Token 消耗、输入输出全记录
- **可配置团队**：`config.yaml` 中自定义团队成员、角色、技能、负载容量
- **多通知渠道**：控制台 / Webhook（飞书/钉钉/企业微信）/ Slack
- **6种工单类别 × 4级紧急程度**：覆盖全场景

## 技术栈

- **AI**: OpenAI API (兼容任何 OpenAI 格式的 API)
- **编排**: 自定义 Pipeline Orchestrator
- **数据**: SQLite + Pydantic
- **配置**: YAML + dotenv

## License

MIT
