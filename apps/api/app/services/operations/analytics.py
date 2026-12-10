"""Server-aggregated operational analytics and injection-safe CSV export."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import timedelta

from app.db.repositories.audit_repository import AuditRepository
from app.db.repositories.conversation_repository import ConversationRepository
from app.db.repositories.operations_repository import OperationsRepository
from app.models.user import utc_now
from app.schemas.operations import AnalyticsOverviewPayload
from app.services.operations.sla import evaluate_ticket_sla


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection characters (=, +, -, @, tab, CR)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


class AnalyticsService:
    """Aggregates genuine metrics across conversations, issues, tickets, SLA & AI events."""

    def __init__(
        self,
        *,
        ops_repo: OperationsRepository,
        conv_repo: ConversationRepository,
        audit_repo: AuditRepository,
    ) -> None:
        self._ops = ops_repo
        self._conv = conv_repo
        self._audit = audit_repo

    async def get_overview(self, *, window_days: int = 30) -> AnalyticsOverviewPayload:
        now = utc_now()
        since = now - timedelta(days=window_days)

        convs = await self._conv.list_conversations_since(since=since, limit=2000)
        issues = await self._conv.list_issues_since(since=since, limit=2000)
        escalations = await self._conv.list_escalations_since(since=since, limit=2000)
        messages = await self._conv.list_messages_since(since=since, limit=5000)
        tickets = await self._ops.list_all_tickets_since(since=since, limit=2000)
        policy = await self._ops.get_sla_policy()
        failure_logs, _ = await self._audit.query_events(
            outcome="failure", date_from=since, page=1, page_size=500
        )

        total_convs = len(convs)
        active_convs = sum(1 for c in convs if c.status == "active")
        ended_convs = sum(1 for c in convs if c.status == "ended")
        human_esc_convs = sum(1 for c in convs if c.escalation_id is not None)
        ai_handled_convs = max(0, total_convs - human_esc_convs)

        customer_confirmed_ai = sum(1 for i in issues if i.confirmed_by_customer)
        ai_proposed_cnt = sum(
            1 for i in issues if i.status == "RESOLUTION_PROPOSED" or i.confirmed_by_customer
        )
        human_resolved_tickets = sum(1 for t in tickets if t.status in {"RESOLVED", "CLOSED"})

        # Conversation resolution rate: resolved/closed count divided by total conversations
        resolved_convs = sum(1 for c in convs if c.resolution_status in {"RESOLVED", "CLOSED"})
        conv_res_rate = (
            round((resolved_convs / total_convs) * 100.0, 1) if total_convs > 0 else None
        )
        esc_rate = round((human_esc_convs / total_convs) * 100.0, 1) if total_convs > 0 else None

        cat_counts = Counter(i.category for i in issues)
        status_counts = Counter(i.status for i in issues)
        esc_reason_counts = Counter(e.reason[:80] for e in escalations)

        fr_samples: list[float] = []
        res_samples: list[float] = []
        sla_met = 0
        sla_breached = 0
        for t in tickets:
            sla = evaluate_ticket_sla(t, policy, now=now)
            if sla.overall_state == "breached":
                sla_breached += 1
            elif sla.overall_state == "met":
                sla_met += 1
            if t.first_response_at is not None:
                fr_samples.append(max(0.0, (t.first_response_at - t.created_at).total_seconds()))
            if t.resolved_at is not None:
                res_samples.append(
                    max(
                        0.0,
                        (t.resolved_at - t.created_at).total_seconds() - t.total_waiting_seconds,
                    )
                )

        ai_msgs = [m for m in messages if m.message_type == "AI_TEXT"]
        kb_covered_turns = sum(1 for m in ai_msgs if len(m.referenced_article_ids) > 0)
        reopened_count = sum(
            1 for t in tickets if any(h.new_status == "REOPENED" for h in t.status_history)
        )
        provider_failures = sum(
            1
            for log in failure_logs
            if any(k in log.event_type.lower() for k in ("gemini", "groq", "piper", "voice", "ai"))
        )

        return AnalyticsOverviewPayload(
            window_days=window_days,
            generated_at=now,
            total_conversations=total_convs,
            active_conversations=active_convs,
            ended_conversations=ended_convs,
            ai_handled_conversations=ai_handled_convs,
            human_escalated_conversations=human_esc_convs,
            conversation_resolution_rate_percent=conv_res_rate,
            issues_by_category=dict(cat_counts),
            issues_by_status=dict(status_counts),
            reopened_tickets_count=reopened_count,
            escalation_reasons_top=dict(esc_reason_counts.most_common(5)),
            total_tickets=len(tickets),
            human_resolved_tickets=human_resolved_tickets,
            avg_first_response_seconds=(
                round(sum(fr_samples) / len(fr_samples), 1) if fr_samples else None
            ),
            avg_resolution_seconds=(
                round(sum(res_samples) / len(res_samples), 1) if res_samples else None
            ),
            sla_met_count=sla_met,
            sla_breached_count=sla_breached,
            ai_generated_responses_count=len(ai_msgs),
            ai_proposed_resolutions_count=ai_proposed_cnt,
            customer_confirmed_ai_resolutions_count=customer_confirmed_ai,
            human_escalation_rate_percent=esc_rate,
            knowledge_retrieval_covered_turns=kb_covered_turns,
            provider_failure_events_count=provider_failures,
        )

    async def export_summary_csv(self, *, window_days: int = 30) -> str:
        """Render a formula-injection-safe CSV summary report."""
        overview = await self.get_overview(window_days=window_days)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Metric", "Value", "Window Days"])
        rows: list[tuple[str, object]] = [
            ("total_conversations", overview.total_conversations),
            ("ai_handled_conversations", overview.ai_handled_conversations),
            ("human_escalated_conversations", overview.human_escalated_conversations),
            ("ai_generated_responses_count", overview.ai_generated_responses_count),
            ("ai_proposed_resolutions_count", overview.ai_proposed_resolutions_count),
            (
                "customer_confirmed_ai_resolutions_count",
                overview.customer_confirmed_ai_resolutions_count,
            ),
            ("total_tickets", overview.total_tickets),
            ("human_resolved_tickets", overview.human_resolved_tickets),
            ("reopened_tickets_count", overview.reopened_tickets_count),
            ("sla_met_count", overview.sla_met_count),
            ("sla_breached_count", overview.sla_breached_count),
            ("knowledge_retrieval_covered_turns", overview.knowledge_retrieval_covered_turns),
            ("avg_first_response_seconds", overview.avg_first_response_seconds),
            ("avg_resolution_seconds", overview.avg_resolution_seconds),
        ]
        for metric, value in rows:
            writer.writerow(
                [
                    sanitize_csv_cell(metric),
                    sanitize_csv_cell(value),
                    sanitize_csv_cell(window_days),
                ]
            )
        for category, count in sorted(overview.issues_by_category.items()):
            writer.writerow(
                [
                    sanitize_csv_cell(f"category:{category}"),
                    sanitize_csv_cell(count),
                    sanitize_csv_cell(window_days),
                ]
            )
        for reason, count in sorted(overview.escalation_reasons_top.items()):
            writer.writerow(
                [
                    sanitize_csv_cell(f"escalation_reason:{reason}"),
                    sanitize_csv_cell(count),
                    sanitize_csv_cell(window_days),
                ]
            )
        return buf.getvalue()
