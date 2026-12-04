from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext
from app.models.entities import AiConversation, AiMessage, AiToolRun
from app.services.ai.gemini_provider import GeminiUnavailableError, gemini_provider
from app.services.ai.prompts import WORKSPACE_GREETINGS
from app.services.ai.safety import (
    check_prompt_injection,
    enforce_ai_rate_limit,
    redact_output_secrets,
    sanitize_context_payload,
)
from app.services.ai.schemas import (
    AssistantChartData,
    AssistantChatResponse,
    AssistantEvidenceItem,
    AssistantRecommendationItem,
    AssistantSuggestedAction,
    ConversationSummary,
)
from app.services.ai.tool_registry import TOOL_BY_NAME, execute_authorized_tool, get_allowed_tools

logger = logging.getLogger(__name__)


def _route_tools_deterministic(message: str, workspace_type: str) -> list[tuple[str, dict[str, Any]]]:
    """Deterministic multi-agent router guaranteeing accurate tool selection even without Gemini."""
    q = (message or "").lower()
    picks: list[tuple[str, dict[str, Any]]] = []

    def _add(name: str, args: dict[str, Any] | None = None) -> None:
        reg = TOOL_BY_NAME.get(name)
        if reg and workspace_type in reg.allowed_workspaces and all(p[0] != name for p in picks):
            picks.append((name, args or {}))

    if workspace_type == "business":
        if any(k in q for k in ("profit", "loss", "p&l", "margin", "revenue", "cogs", "accrual", "cash basis")):
            _add("get_profit_loss", {"basis": "cash" if "cash basis" in q else "accrual"})
        if any(k in q for k in ("stock", "inventory", "restock", "sku", "product", "selling", "fast")):
            _add("get_inventory_summary")
        if any(k in q for k in ("invoice", "overdue", "receivable", "payable", "bill", "gst")):
            _add("get_overdue_invoices")
            _add("get_receivables_payables")
        if any(k in q for k in ("cash", "runway", "short", "forecast", "flow")):
            _add("get_cashflow_report")
        if any(k in q for k in ("sale", "order")):
            _add("get_sales_report", {"granularity": "daily"})
        if any(k in q for k in ("recommend", "advice", "improve", "unusual")):
            _add("get_business_recommendations")
        if not picks:
            _add("get_business_overview")
            _add("get_business_recommendations")
        return picks[:4]

    if workspace_type in {"parent", "minor"} and any(
        k in q for k in ("minor", "child", "approval", "pending", "allowance", "limit", "paused", "blocklist", "remaining")
    ):
        _add("get_authorized_linked_minors")
        if "approval" in q or "pending" in q:
            _add("get_pending_approvals")
        if "allowance" in q or "remain" in q:
            _add("get_allowance_history")
            _add("get_minor_financial_summary")
        if "limit" in q or "control" in q:
            _add("get_minor_spending_limits")
        if any(k in q for k in ("unusual", "anomaly", "flag")):
            _add("get_minor_anomalies")

    if workspace_type in {"minor", "parent"} and any(
        k in q for k in ("learn", "lesson", "quiz", "glossary", "needs", "wants", "scam", "module", "educat")
    ):
        _add("get_learning_progress")
        _add("get_learning_modules")
        if "glossary" in q or "needs" in q or "scam" in q:
            _add("get_financial_glossary")

    if any(k in q for k in ("subscription", "recurring", "auto-pay", "autopay")):
        _add("get_recurring_commitments")
    if any(k in q for k in ("unusual", "anomaly", "flag", "spike", "suspicious", "outlier")):
        _add("get_anomalies")
        _add("get_anomaly_evidence")
    if any(k in q for k in ("goal", "laptop", "target", "save toward", "achieve")):
        _add("calculate_goal_projection")
    if any(k in q for k in ("budget", "overspend", "daily limit")):
        _add("get_budget_utilization")
        _add("get_budget_suggestions")
    if any(k in q for k in ("forecast", "run short", "shortage", "projection", "cash flow", "what if")):
        _add("get_cashflow_projection")
    if any(k in q for k in ("categor", "review", "duplicate", "merchant", "transaction")):
        _add("search_transactions")
        if "duplicate" in q:
            _add("get_duplicate_candidates")
        if "categor" in q or "review" in q:
            _add("get_category_review_queue")
    if any(k in q for k in ("spend", "expense", "income", "save", "saving", "health", "increase", "most money")):
        _add("get_expense_analysis")
        _add("compare_periods")
    if any(k in q for k in ("recommend", "advice", "tip", "improve", "save ₹", "save rs")):
        _add("get_recommendations")

    if not picks:
        if workspace_type == "minor":
            _add("get_minor_financial_summary")
            _add("get_learning_progress")
        else:
            _add("get_financial_summary")
            _add("get_recommendations")
    return picks[:4]


def _extract_structured_artifacts(
    tool_outputs: dict[str, dict[str, Any]],
    workspace_type: str,
) -> tuple[
    list[AssistantEvidenceItem],
    list[AssistantRecommendationItem],
    list[AssistantSuggestedAction],
    Optional[AssistantChartData],
    list[str],
]:
    evidence: list[AssistantEvidenceItem] = []
    recs: list[AssistantRecommendationItem] = []
    actions: list[AssistantSuggestedAction] = []
    chart: Optional[AssistantChartData] = None
    warnings: list[str] = []

    def _add_action(label: str, route: str) -> None:
        if all(a.route != route for a in actions):
            actions.append(AssistantSuggestedAction(label=label, route=route))

    for tname, entry in tool_outputs.items():
        agent = entry["agent_name"]
        res = entry["result"]
        if not isinstance(res, dict) or "error" in res:
            continue

        if tname in {"get_financial_summary", "get_expense_analysis"}:
            s = res.get("summary") or {}
            if "total_expense" in s:
                evidence.append(AssistantEvidenceItem(label="Period Expenses", value=f"₹{s.get('total_expense', 0):,.2f}", source_tool=tname, agent_name=agent))
            if "total_income" in s:
                evidence.append(AssistantEvidenceItem(label="Period Income", value=f"₹{s.get('total_income', 0):,.2f}", source_tool=tname, agent_name=agent))
            if "savings_rate_pct" in s:
                evidence.append(AssistantEvidenceItem(label="Savings Rate", value=f"{s.get('savings_rate_pct', 0)}%", source_tool=tname, agent_name=agent))
            cats = res.get("highest_spending_categories") or []
            if cats:
                top = cats[0]
                evidence.append(AssistantEvidenceItem(label="Top Category", value=f"{top.get('category_name')} (₹{top.get('amount', 0):,.2f})", source_tool=tname, agent_name=agent))
            ls = res.get("line_series") or []
            if ls and chart is None:
                chart = AssistantChartData(
                    title="Income vs. Expense Trend",
                    x_key="label",
                    series=[{"key": "income", "label": "Income (₹)"}, {"key": "expense", "label": "Expense (₹)"}],
                    points=[{"label": p.get("label"), "income": p.get("income", 0), "expense": p.get("expense", 0)} for p in ls],
                )
            _add_action("Open Expense Analysis", "/expense-analysis")

        elif tname == "get_profit_loss":
            acc = res.get("accrual") or {}
            cash = res.get("cash") or {}
            evidence.append(AssistantEvidenceItem(label="Accrual Net Revenue (Excl. GST)", value=f"₹{acc.get('net_revenue', 0):,.2f}", source_tool=tname, agent_name=agent))
            evidence.append(AssistantEvidenceItem(label="Accrual Net Profit", value=f"₹{acc.get('net_profit', 0):,.2f}", source_tool=tname, agent_name=agent))
            evidence.append(AssistantEvidenceItem(label="Cash-Basis Net Profit", value=f"₹{cash.get('net_profit', 0):,.2f}", source_tool=tname, agent_name=agent))
            ls = res.get("line_series") or []
            if ls and chart is None:
                chart = AssistantChartData(
                    title="Business Revenue vs. Net Profit Trend",
                    x_key="date",
                    series=[{"key": "revenue", "label": "Revenue (₹)"}, {"key": "net_profit", "label": "Net Profit (₹)"}],
                    points=[{"date": p.get("date"), "revenue": p.get("revenue", 0), "net_profit": p.get("net_profit", 0)} for p in ls],
                )
            _add_action("View Profit & Loss", "/business/profit-loss")

        elif tname == "get_inventory_summary":
            summ = res.get("summary") or {}
            evidence.append(AssistantEvidenceItem(label="Active SKUs / Units", value=f"{summ.get('total_skus', 0)} SKUs / {summ.get('total_units', 0)} units", source_tool=tname, agent_name=agent))
            evidence.append(AssistantEvidenceItem(label="Low / Out of Stock", value=f"{summ.get('low_stock_count', 0)} low, {summ.get('out_of_stock_count', 0)} out", source_tool=tname, agent_name=agent))
            _add_action("Manage Inventory", "/business/inventory")

        elif tname == "get_overdue_invoices":
            evidence.append(AssistantEvidenceItem(label="Overdue Invoices", value=str(res.get("overdue_count", 0)), source_tool=tname, agent_name=agent))
            _add_action("Open Invoices", "/business/invoices")

        elif tname == "get_business_overview":
            kpis = res.get("kpis") or {}
            evidence.append(AssistantEvidenceItem(label="Business Cash Balance", value=f"₹{kpis.get('cash_balance', 0):,.2f}", source_tool=tname, agent_name=agent))
            evidence.append(AssistantEvidenceItem(label="30d Net Profit", value=f"₹{kpis.get('net_profit', 0):,.2f}", source_tool=tname, agent_name=agent))
            _add_action("Business Dashboard", "/business")

        elif tname == "get_cashflow_report":
            evidence.append(AssistantEvidenceItem(label="Closing Cash Balance", value=f"₹{res.get('closing_cash', 0):,.2f}", source_tool=tname, agent_name=agent))
            if res.get("low_cash_warning") and res.get("shortage_warning"):
                warnings.append(res["shortage_warning"])
            _add_action("Cash Flow & Runway", "/business/cash-flow")

        elif tname in {"get_cashflow_projection", "get_expense_forecast"}:
            if res.get("insufficient_data"):
                warnings.append(res.get("reason") or "Insufficient settled transaction history for statistical forecast.")
            else:
                evidence.append(AssistantEvidenceItem(label="Projected Month-End Balance", value=f"₹{res.get('month_end_balance', 0):,.2f}", source_tool=tname, agent_name=agent, note="Statistical estimate"))
                tl = res.get("timeline") or []
                if tl and chart is None:
                    chart = AssistantChartData(
                        title="Projected Balance Horizon",
                        x_key="date",
                        series=[{"key": "median_balance", "label": "Median Forecast (₹)"}],
                        points=[{"date": p.get("date"), "median_balance": p.get("median_balance", 0)} for p in tl[:30]],
                    )
            _add_action("View Forecasts", "/forecasts")

        elif tname == "get_pending_approvals":
            evidence.append(AssistantEvidenceItem(label="Pending Minor Approvals", value=str(res.get("pending_count", 0)), source_tool=tname, agent_name=agent))
            _add_action("Review Pending Approvals", "/parent/approvals" if workspace_type == "parent" else "/minor/approvals")

        elif tname == "get_minor_financial_summary":
            for sm in (res.get("summaries") or [])[:2]:
                if "available_balance_inr" in sm:
                    evidence.append(AssistantEvidenceItem(label="Minor Available Balance", value=f"₹{sm['available_balance_inr']:,.2f}", source_tool=tname, agent_name=agent))
            _add_action("View Minor Dashboard", "/minor" if workspace_type == "minor" else "/parent")

        elif tname == "calculate_goal_projection":
            for g in (res.get("projections") or [])[:3]:
                evidence.append(AssistantEvidenceItem(label=f"Goal: {g['name']}", value=f"{g['progress_percentage']}% ({g['status']})", source_tool=tname, agent_name=agent))
            _add_action("Manage Goals", "/goals")

        elif tname == "get_recurring_commitments":
            evidence.append(AssistantEvidenceItem(label="Monthly Subscriptions", value=f"₹{res.get('monthly_subscription_commitments_inr', 0):,.2f}", source_tool=tname, agent_name=agent))
            _add_action("View Subscriptions", "/subscriptions")

        elif tname in {"get_anomalies", "get_anomaly_evidence"}:
            cnt = res.get("total", len(res.get("items", [])))
            evidence.append(AssistantEvidenceItem(label="Flagged Unusual Items", value=str(cnt), source_tool=tname, agent_name=agent))
            _add_action("Inspect Unusual Spending", "/unusual-spending")

        elif tname == "get_recommendations":
            for r in (res.get("recommendations") or [])[:4]:
                recs.append(
                    AssistantRecommendationItem(
                        title=str(r.get("title", "Recommendation")),
                        description=str(r.get("description", "")),
                        severity=str(r.get("severity", "info")) if r.get("severity") in {"high", "medium", "low", "info"} else "info",
                    )
                )
            _add_action("Open Recommendations", "/recommendations")

        elif tname == "get_business_recommendations":
            for r in (res.get("recommendations") or [])[:4]:
                recs.append(
                    AssistantRecommendationItem(
                        title=str(r.get("title", "Business Insight")),
                        description=str(r.get("description", "")),
                        severity=str(r.get("severity", "info")) if r.get("severity") in {"high", "medium", "low", "info"} else "info",
                        action_route=r.get("action_route"),
                    )
                )

        elif tname in {"get_learning_progress", "get_learning_modules"}:
            sm = res.get("summary") or {}
            evidence.append(AssistantEvidenceItem(label="Modules Completed", value=f"{sm.get('completed_modules', 0)} / {sm.get('total_modules', 10)}", source_tool=tname, agent_name=agent))
            _add_action("Open Financial Learning", "/minor/learning")

    return evidence[:8], recs[:5], actions[:4], chart, warnings


def _build_deterministic_answer(
    *,
    workspace_type: str,
    evidence: list[AssistantEvidenceItem],
    recs: list[AssistantRecommendationItem],
    warnings: list[str],
    tool_outputs: dict[str, dict[str, Any]],
) -> str:
    if not evidence and not recs and not warnings:
        return (
            f"I inspected your {workspace_type} workspace data. There is limited activity yet to summarize—once you add transactions or business records, I can give detailed breakdowns. "
            + WORKSPACE_GREETINGS.get(workspace_type, "")
        )
    parts: list[str] = [f"Based on verified records in your {workspace_type} workspace:"]
    if evidence:
        parts.append("• Key metrics: " + "; ".join(f"{e.label}: {e.value}" for e in evidence) + ".")
    # Add specific helpful detail when available
    if "get_inventory_summary" in tool_outputs:
        rep = tool_outputs["get_inventory_summary"]["result"].get("stock_replenishment") or []
        if rep:
            names = ", ".join(f"{r['name']} ({r['sku']}, {r['quantity_on_hand']} left)" for r in rep[:3])
            parts.append(f"• Low/out-of-stock SKUs requiring restock: {names}.")
    if "get_pending_approvals" in tool_outputs:
        apps = tool_outputs["get_pending_approvals"]["result"].get("approvals") or []
        if apps:
            parts.append(f"• Pending approval requests: " + ", ".join(f"{a['merchant']} (₹{a['amount_inr']:,.2f})" for a in apps[:3]) + ".")
    if warnings:
        parts.append("• Notice: " + " ".join(warnings))
    if recs:
        parts.append("• Top action: " + recs[0].title + " — " + recs[0].description)
    return "\n".join(parts)


async def list_conversations(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    include_archived: bool = False,
) -> list[ConversationSummary]:
    stmt = select(AiConversation).where(
        AiConversation.workspace_id == workspace_id,
        AiConversation.user_id == user_id,
    )
    if not include_archived:
        stmt = stmt.where(AiConversation.is_archived == False)
    convs = (await db.execute(stmt.order_by(AiConversation.updated_at.desc()).limit(50))).scalars().all()
    if not convs:
        return []
    conv_ids = [c.id for c in convs]
    msgs = (await db.execute(select(AiMessage.conversation_id).where(AiMessage.conversation_id.in_(conv_ids)))).scalars().all()
    counts: dict[str, int] = {}
    for cid in msgs:
        counts[cid] = counts.get(cid, 0) + 1
    return [
        ConversationSummary(
            id=c.id,
            workspace_id=c.workspace_id,
            title=c.title,
            is_archived=bool(c.is_archived),
            created_at=c.created_at.isoformat(),
            updated_at=c.updated_at.isoformat(),
            message_count=counts.get(c.id, 0),
        )
        for c in convs
    ]


async def create_conversation(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    title: Optional[str] = None,
) -> ConversationSummary:
    conv = AiConversation(
        workspace_id=workspace_id,
        user_id=user_id,
        title=(title or "FinSight Assistant").strip()[:180],
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationSummary(
        id=conv.id,
        workspace_id=conv.workspace_id,
        title=conv.title,
        is_archived=False,
        created_at=conv.created_at.isoformat(),
        updated_at=conv.updated_at.isoformat(),
        message_count=0,
    )


async def get_conversation_detail(
    db: AsyncSession,
    *,
    conversation_id: str,
    workspace_id: str,
    user_id: str,
) -> dict[str, Any]:
    conv = (
        await db.execute(
            select(AiConversation).where(
                AiConversation.id == conversation_id,
                AiConversation.workspace_id == workspace_id,
                AiConversation.user_id == user_id,
            )
        )
    ).scalars().first()
    if not conv:
        raise LookupError("Conversation not found in active workspace.")
    msgs = (
        await db.execute(
            select(AiMessage)
            .where(AiMessage.conversation_id == conv.id)
            .order_by(AiMessage.created_at.asc())
        )
    ).scalars().all()
    return {
        "conversation": ConversationSummary(
            id=conv.id,
            workspace_id=conv.workspace_id,
            title=conv.title,
            is_archived=bool(conv.is_archived),
            created_at=conv.created_at.isoformat(),
            updated_at=conv.updated_at.isoformat(),
            message_count=len(msgs),
        ).model_dump(),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "structured_response": m.structured_response,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


async def archive_conversation(
    db: AsyncSession,
    *,
    conversation_id: str,
    workspace_id: str,
    user_id: str,
) -> ConversationSummary:
    conv = (
        await db.execute(
            select(AiConversation).where(
                AiConversation.id == conversation_id,
                AiConversation.workspace_id == workspace_id,
                AiConversation.user_id == user_id,
            )
        )
    ).scalars().first()
    if not conv:
        raise LookupError("Conversation not found in active workspace.")
    conv.is_archived = True
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return ConversationSummary(
        id=conv.id,
        workspace_id=conv.workspace_id,
        title=conv.title,
        is_archived=True,
        created_at=conv.created_at.isoformat(),
        updated_at=conv.updated_at.isoformat(),
    )


async def delete_conversation(
    db: AsyncSession,
    *,
    conversation_id: str,
    workspace_id: str,
    user_id: str,
) -> None:
    conv = (
        await db.execute(
            select(AiConversation).where(
                AiConversation.id == conversation_id,
                AiConversation.workspace_id == workspace_id,
                AiConversation.user_id == user_id,
            )
        )
    ).scalars().first()
    if not conv:
        raise LookupError("Conversation not found in active workspace.")
    await db.delete(conv)
    await db.commit()


async def process_assistant_chat(
    db: AsyncSession,
    *,
    ctx: WorkspaceContext,
    message: str,
    conversation_id: Optional[str] = None,
    allow_external_ai: bool = True,
) -> AssistantChatResponse:
    enforce_ai_rate_limit(ctx.user.id)

    now = datetime.now(timezone.utc)
    ws_type = ctx.workspace.workspace_type

    # Resolve or create conversation strictly scoped to (workspace_id, user_id)
    conv: Optional[AiConversation] = None
    if conversation_id:
        conv = (
            await db.execute(
                select(AiConversation).where(
                    AiConversation.id == conversation_id,
                    AiConversation.workspace_id == ctx.workspace.id,
                    AiConversation.user_id == ctx.user.id,
                )
            )
        ).scalars().first()
        if not conv:
            raise LookupError("Conversation not found in active workspace.")
    else:
        title_snippet = message.strip().replace("\n", " ")[:60] or "FinSight Assistant"
        conv = AiConversation(workspace_id=ctx.workspace.id, user_id=ctx.user.id, title=title_snippet)
        db.add(conv)
        await db.flush()

    blocked, block_reason = check_prompt_injection(message)
    if blocked:
        user_msg = AiMessage(conversation_id=conv.id, workspace_id=ctx.workspace.id, role="user", content=message[:1000])
        db.add(user_msg)
        resp_obj = AssistantChatResponse(
            conversation_id=conv.id,
            message_id="blocked",
            answer=block_reason or "Request blocked by security policy.",
            agents_used=[],
            warnings=["Security guardrail triggered: untrusted instruction/secret pattern blocked."],
            data_as_of=now.isoformat(),
            ai_provider_mode="deterministic_fallback",
            status="blocked",
        )
        asst_msg = AiMessage(
            conversation_id=conv.id,
            workspace_id=ctx.workspace.id,
            role="assistant",
            content=resp_obj.answer,
            structured_response=resp_obj.model_dump(),
        )
        db.add(asst_msg)
        await db.commit()
        await db.refresh(asst_msg)
        resp_obj.message_id = asst_msg.id
        return resp_obj

    # Load prior conversation turns cleanly before adding current message
    prior_msgs = (
        await db.execute(
            select(AiMessage)
            .where(AiMessage.conversation_id == conv.id)
            .order_by(AiMessage.created_at.asc())
        )
    ).scalars().all()
    recent_history = [{"role": m.role, "content": m.content[:300]} for m in prior_msgs[-4:]]

    user_msg = AiMessage(conversation_id=conv.id, workspace_id=ctx.workspace.id, role="user", content=message)
    db.add(user_msg)
    await db.flush()

    # Step 3-4: Intent & bounded authorized tool selection (Gemini tool calling + deterministic safety fallback)
    allowed_tools = get_allowed_tools(ws_type)
    selected_calls: list[tuple[str, dict[str, Any]]] = []
    if allow_external_ai and gemini_provider.is_configured:
        try:
            selected_calls = await gemini_provider.select_tools(
                user_message=message,
                workspace_type=ws_type,
                allowed_tools=[
                    {
                        "name": t.name,
                        "description": t.description,
                        "parameters_schema": t.parameters_schema,
                    }
                    for t in allowed_tools
                ],
            )
        except GeminiUnavailableError:
            selected_calls = []

    if not selected_calls:
        selected_calls = _route_tools_deterministic(message, ws_type)

    # Step 5-6: Execute ONLY authorized tools cleanly with audit log records
    tool_outputs: dict[str, dict[str, Any]] = {}
    tool_run_records: list[AiToolRun] = []
    agents_used: list[str] = []

    for tool_name, tool_args in selected_calls[:5]:
        try:
            agent_name, st, result, ms = await execute_authorized_tool(
                db, ctx=ctx, tool_name=tool_name, args=tool_args
            )
        except PermissionError as exc:
            reg = TOOL_BY_NAME.get(tool_name)
            agent_name = reg.agent_name if reg else "SecurityGuard"
            st = "denied"
            result = {"error": str(exc)}
            ms = 0

        if agent_name not in agents_used:
            agents_used.append(agent_name)
        sanitized_res = sanitize_context_payload(result)
        tool_outputs[tool_name] = {"agent_name": agent_name, "status": st, "result": sanitized_res}
        tool_run_records.append(
            AiToolRun(
                conversation_id=conv.id,
                message_id=user_msg.id,
                workspace_id=ctx.workspace.id,
                agent_name=agent_name,
                tool_name=tool_name,
                sanitized_arguments=sanitize_context_payload(tool_args),
                status=st,
                execution_ms=ms,
            )
        )

    # Step 7: Deterministic evidence, recommendations, actions & chart extraction
    evidence, recs, actions, chart, warnings = _extract_structured_artifacts(tool_outputs, ws_type)

    # Step 8-10: Gemini synthesis grounded purely on sanitized verified tool outputs, or honest deterministic fallback
    ai_mode = "deterministic_fallback"
    model_used: Optional[str] = None
    final_status = "insufficient_data" if any(
        isinstance(e["result"], dict) and e["result"].get("insufficient_data") for e in tool_outputs.values()
    ) else "success"

    answer_text: Optional[str] = None
    if allow_external_ai and gemini_provider.is_configured:
        try:
            synth = await gemini_provider.synthesize_answer(
                user_message=message,
                workspace_type=ws_type,
                tool_results={k: v["result"] for k, v in tool_outputs.items()},
                recent_history=recent_history,
            )
            answer_text = redact_output_secrets(synth.answer)
            if not recs and synth.recommendations:
                recs = synth.recommendations[:4]
            for w in synth.warnings:
                if w not in warnings:
                    warnings.append(w)
            ai_mode = "gemini"
            model_used = gemini_provider.model_name
        except GeminiUnavailableError:
            warnings.append("Gemini API was temporarily unavailable; showing deterministic financial summary instead.")
            if final_status == "success":
                final_status = "gemini_unavailable"

    if not answer_text:
        answer_text = _build_deterministic_answer(
            workspace_type=ws_type,
            evidence=evidence,
            recs=recs,
            warnings=warnings,
            tool_outputs=tool_outputs,
        )

    asst_msg = AiMessage(
        conversation_id=conv.id,
        workspace_id=ctx.workspace.id,
        role="assistant",
        content=answer_text,
        structured_response=None,
    )
    db.add(asst_msg)
    await db.flush()

    for tr in tool_run_records:
        tr.message_id = asst_msg.id
        db.add(tr)

    response_payload = AssistantChatResponse(
        conversation_id=conv.id,
        message_id=asst_msg.id,
        answer=answer_text,
        agents_used=agents_used,
        evidence=evidence,
        recommendations=recs,
        suggested_actions=actions,
        chart_data=chart,
        warnings=warnings,
        data_as_of=now.isoformat(),
        ai_provider_mode=ai_mode,
        model_used=model_used,
        status=final_status,
    )
    asst_msg.structured_response = response_payload.model_dump()
    conv.updated_at = now
    await db.commit()
    return response_payload
