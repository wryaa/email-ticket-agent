#!/usr/bin/env python3
"""
智能邮件工单分发系统 - 多 Agent 协作
======================================
5 个专业 Agent 协作处理邮件工单：
  分类 -> 分发 -> 摘要 -> 通知 -> 归档

用法:
  python main.py                    # 交互模式，手动粘贴邮件
  python main.py --email-file test.eml   # 从文件读取一封邮件
  python main.py --demo             # 运行6封内置演示邮件
  python main.py --dashboard        # 查看仪表盘统计
"""
import sys
import os
import argparse
from dotenv import load_dotenv

load_dotenv()

from orchestrator import AgentOrchestrator


# ── 6 封内置演示邮件，覆盖全部6种类别和4种紧急程度 ──

DEMO_EMAILS = [
    # 1. 🔴 Critical - Bug Report
    """From: zhang.tech@company.com
Subject: URGENT: 支付系统宕机，所有用户无法下单

我们的支付网关在15分钟前突然全部返回502错误。所有用户都无法完成支付，损失每分钟都在增加。已经检查了上游 Stripe 状态页面显示正常。

错误日志：
2024-01-15 14:30:22 ERROR PaymentGateway: upstream timeout after 30000ms
2024-01-15 14:30:22 ERROR PaymentGateway: circuit breaker opened

请立即响应！""",

    # 2. 🟠 High - Feature Request
    """From: product.manager@company.com
Subject: 需要批量导出功能 - 下周客户演示要用

我们下周有一个重要客户演示（Acme Corp），他们强烈要求批量导出报表的功能。目前只能单个导出，每次要花2小时处理500条数据。

优先级很高，客户说没有这个功能就不签合同。请尽快评估排期。

期望：支持按日期范围、按标签筛选后批量导出为CSV/Excel。""",

    # 3. 🟡 Medium - Account Issue
    """From: liu.user@gmail.com
Subject: 登录失败 - 重置密码后仍然提示密码错误

我昨天重置了密码，收到重置邮件后设置了新密码。但今天登录时一直提示"密码错误"。已经确认没有开启大写锁定，浏览器也清了缓存。

用户名: liu.user
注册邮箱: liu.user@gmail.com

麻烦帮我看一下是什么问题。""",

    # 4. 🟡 Medium - Billing Inquiry
    """From: wang.cfo@client.com
Subject: 12月账单金额对不上，多了$350

我们12月的账单显示总额$2,850，但我们自己统计的API调用量对应的费用应该是$2,500左右。多了$350。

请提供12月的详细用量明细，我们需要核对。如果有误扣费，需要退款处理。""",

    # 5. 🟢 Low - Technical Support
    """From: dev.ops@partner.com
Subject: 如何配置 Webhook 重试策略？

我们在集成你们的API时发现偶尔会收到重复的webhook通知。文档里提到了幂等性但没说明重试策略。

请问：
1. Webhook 失败后的重试间隔是多少？
2. 最多重试几次？
3. 如何区分首次推送和重试推送？

不急，方便的时候回复就好。""",

    # 6. 🟢 Low - General Inquiry
    """From: intern.xiao@company.com
Subject: 新员工想问一下内部工具的使用权限申请流程

你好，我是本周刚入职的实习生 Xiao。想了解一下团队内部使用的 Jira、Confluence 和监控系统的权限如何申请？

另外，是否有新人 onboarding 文档可以参考？谢谢！""",
]


def run_demo(orchestrator: AgentOrchestrator):
    """运行6封内置演示邮件"""
    print("\n" + "█" * 60)
    print("█  智能邮件工单分发系统 - 多Agent协作演示")
    print("█  5 Agent Pipeline: 分类 -> 分发 -> 摘要 -> 通知 -> 归档")
    print("█" * 60)

    results = orchestrator.process_batch(DEMO_EMAILS)

    # 汇总报告
    print("\n\n" + "=" * 70)
    print("                     📊 批量处理汇总报告")
    print("=" * 70)

    total_tokens = 0
    total_time = 0
    for i, r in enumerate(results):
        t = r.ticket
        print(f"\n{'─' * 50}")
        print(f"  [{i+1}/6] {t.ticket_id}")
        print(f"  发件人: {t.sender_name} <{t.sender_email}>")
        print(f"  主题:   {t.subject[:60]}")
        print(f"  分类:   {t.category.value if t.category else 'N/A'}")
        print(f"  紧急:   {t.urgency.value if t.urgency else 'N/A'}")
        print(f"  指派人: {t.assigned_to or '未分配'}")
        print(f"  摘要:   {t.summary[:60] if t.summary else 'N/A'}")
        print(f"  Agent链: {' -> '.join(r.agents_executed)}")
        total_tokens += r.total_tokens_used
        total_time += r.pipeline_duration_ms

    print(f"\n{'=' * 70}")
    print(f"  总计处理: {len(results)} 封邮件")
    print(f"  总 Token: {total_tokens}")
    print(f"  总耗时:   {total_time:.0f}ms")
    print(f"  平均每封: {total_time/len(results):.0f}ms")
    print("=" * 70)


def run_interactive(orchestrator: AgentOrchestrator):
    """交互模式：手动粘贴邮件"""
    print("\n智能邮件工单分发系统 - 交互模式")
    print("请粘贴邮件内容（输入 END 结束，Ctrl+C 退出）：\n")

    lines = []
    try:
        while True:
            try:
                line = input()
                if line.strip() == "END":
                    break
                lines.append(line)
            except EOFError:
                break
    except KeyboardInterrupt:
        print("\n\n已取消。")
        return

    if not lines:
        print("未输入任何内容。")
        return

    raw_email = "\n".join(lines)
    result = orchestrator.process_email(raw_email)

    print("\n处理完成！工单详情请查看上方 Agent 日志。")


def run_file(orchestrator: AgentOrchestrator, filepath: str):
    """从文件读取邮件"""
    if not os.path.exists(filepath):
        print(f"错误：文件不存在 - {filepath}")
        sys.exit(1)

    with open(filepath, "r", encoding="utf-8") as f:
        raw_email = f.read()

    result = orchestrator.process_email(raw_email)
    print(f"\n处理完成！工单ID: {result.ticket.ticket_id}")


def show_dashboard(orchestrator: AgentOrchestrator):
    """显示仪表盘"""
    data = orchestrator.get_dashboard_data()

    print("\n" + "=" * 50)
    print("            📊 工单系统仪表盘")
    print("=" * 50)

    stats = data["stats"]
    print(f"\n总工单数: {stats['total_tickets']}")
    print(f"\n按状态分布:")
    for status, count in stats.get("by_status", {}).items():
        print(f"  {status}: {count}")
    print(f"\n按类别分布:")
    for cat, count in stats.get("by_category", {}).items():
        print(f"  {cat}: {count}")
    print(f"\n按紧急程度分布:")
    for urg, count in stats.get("by_urgency", {}).items():
        print(f"  {urg}: {count}")

    print(f"\n团队成员负载:")
    for m in data["team_workload"]:
        print(f"  {m['name']}: {m['current_workload']}/{m['workload_capacity']}")

    print(f"\n已注册 Agent: {', '.join(data['agents_registered'])}")
    print("=" * 50)


def main():
    parser = argparse.ArgumentParser(
        description="智能邮件工单分发系统 - 多Agent协作",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--demo", action="store_true", help="运行6封内置演示邮件")
    parser.add_argument("--email-file", type=str, help="从文件读取一封邮件")
    parser.add_argument("--dashboard", action="store_true", help="查看仪表盘统计")
    parser.add_argument("--config", type=str, default="config.yaml", help="配置文件路径")

    args = parser.parse_args()

    print("初始化 Agent 系统...")
    orchestrator = AgentOrchestrator(config_path=args.config)
    print("就绪！\n")

    if args.demo:
        run_demo(orchestrator)
    elif args.email_file:
        run_file(orchestrator, args.email_file)
    elif args.dashboard:
        show_dashboard(orchestrator)
    else:
        run_interactive(orchestrator)


if __name__ == "__main__":
    main()
