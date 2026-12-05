from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext
from app.services.ai.agents import (
    calculate_goal_projection,
    calculate_required_contribution,
    compare_merchant_history,
    compare_periods,
    estimate_daily_spending_limit,
    evaluate_quiz_answers,
    get_allowance_history,
    get_anomalies,
    get_anomaly_evidence,
    get_authorized_linked_minors,
    get_budget_suggestions,
    get_budget_utilization,
    get_budgets,
    get_business_overview,
    get_business_recommendations,
    get_cashflow_projection,
    get_cashflow_report,
    get_category_outliers,
    get_category_review_queue,
    get_category_suggestion,
    get_duplicate_candidates,
    get_expense_analysis,
    get_expense_forecast,
    get_financial_glossary,
    get_financial_health_score,
    get_financial_summary,
    get_goal_progress,
    get_goals,
    get_inventory_summary,
    get_learning_modules,
    get_learning_progress,
    get_minor_anomalies,
    get_minor_financial_summary,
    get_minor_spending_limits,
    get_overdue_invoices,
    get_pending_approvals,
    get_profit_loss,
    get_receivables_payables,
    get_recommendations,
    get_recurring_commitments,
    get_sales_report,
    get_spending_by_category,
    get_transaction_details,
    search_transactions,
    simulate_spending_scenario,
)
from app.services.ai.agents.v2_tools import (
    get_explainable_health_score_tool,
    get_minor_risk_explanation_tool,
    get_proactive_insights_feed_tool,
    get_receipt_allocations_summary_tool,
    run_digital_twin_preview_tool,
    simulate_business_cashflow_scenario_tool,
)

ToolHandler = Callable[[AsyncSession, WorkspaceContext, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    agent_name: str
    description: str
    allowed_workspaces: frozenset[str]
    parameters_schema: dict[str, Any]
    handler: ToolHandler


def _empty_schema() -> dict[str, Any]:
    return {"type": "OBJECT", "properties": {}}


def _query_schema(prop: str, desc: str) -> dict[str, Any]:
    return {
        "type": "OBJECT",
        "properties": {prop: {"type": "STRING", "description": desc}},
    }


def _period_schema() -> dict[str, Any]:
    return {
        "type": "OBJECT",
        "properties": {
            "period": {
                "type": "STRING",
                "description": "Timeframe: daily, weekly, monthly, or yearly.",
            }
        },
    }


ALL_WS = frozenset({"personal", "minor", "parent", "business"})
PERSONAL_STD = frozenset({"personal", "minor", "parent"})
FAMILY_WS = frozenset({"parent", "minor"})
BUSINESS_WS = frozenset({"business"})
LEARNING_WS = frozenset({"minor", "parent"})

TOOL_DEFINITIONS: list[RegisteredTool] = [
    # Agent 1: Personal Finance Agent
    RegisteredTool("get_financial_summary", "PersonalFinanceAgent", "Get total income, expenses, savings rate, and net cash flow for the workspace.", ALL_WS, _period_schema(), get_financial_summary),
    RegisteredTool("get_expense_analysis", "PersonalFinanceAgent", "Analyze highest spending categories, top merchants, and daily expense trends.", ALL_WS, _period_schema(), get_expense_analysis),
    RegisteredTool("get_spending_by_category", "PersonalFinanceAgent", "Get category-wise expenditure breakdown in INR.", ALL_WS, _period_schema(), get_spending_by_category),
    RegisteredTool("compare_periods", "PersonalFinanceAgent", "Compare current period vs previous period expenses and recurring vs discretionary share.", ALL_WS, _period_schema(), compare_periods),
    RegisteredTool("get_financial_health_score", "PersonalFinanceAgent", "Compute deterministic workspace financial health score and factor breakdown.", PERSONAL_STD, _empty_schema(), get_financial_health_score),

    # Agent 2: Transaction Intelligence Agent
    RegisteredTool("search_transactions", "TransactionIntelligenceAgent", "Search sanitized workspace transactions by merchant or category keyword.", ALL_WS, _query_schema("query", "Merchant or category keyword"), search_transactions),
    RegisteredTool("get_transaction_details", "TransactionIntelligenceAgent", "Fetch details and AI explanation for a single transaction ID.", ALL_WS, _query_schema("transaction_id", "Transaction UUID"), get_transaction_details),
    RegisteredTool("get_category_suggestion", "TransactionIntelligenceAgent", "Get AI category suggestions, confidence, and rationale for transactions needing review.", ALL_WS, _query_schema("transaction_id", "Optional transaction UUID"), get_category_suggestion),
    RegisteredTool("get_duplicate_candidates", "TransactionIntelligenceAgent", "List flagged duplicate candidate transactions awaiting user review.", ALL_WS, _empty_schema(), get_duplicate_candidates),
    RegisteredTool("get_category_review_queue", "TransactionIntelligenceAgent", "List low-confidence transactions queued for category review.", ALL_WS, _empty_schema(), get_category_review_queue),

    # Agent 3: Budget Management Agent
    RegisteredTool("get_budgets", "BudgetManagementAgent", "List active workspace category and overall monthly budgets.", PERSONAL_STD, _empty_schema(), get_budgets),
    RegisteredTool("get_budget_utilization", "BudgetManagementAgent", "Inspect current budget utilization and warning/over-budget alerts.", PERSONAL_STD, _empty_schema(), get_budget_utilization),
    RegisteredTool("get_budget_suggestions", "BudgetManagementAgent", "Compute adaptive 90-day median category budget recommendations.", PERSONAL_STD, _empty_schema(), get_budget_suggestions),
    RegisteredTool("estimate_daily_spending_limit", "BudgetManagementAgent", "Calculate safe remaining daily spending allowance until month end.", PERSONAL_STD, _empty_schema(), estimate_daily_spending_limit),

    # Agent 4: Financial Goal Agent
    RegisteredTool("get_goals", "FinancialGoalAgent", "List active savings goals, balances, and completion status.", ALL_WS, _empty_schema(), get_goals),
    RegisteredTool("get_goal_progress", "FinancialGoalAgent", "Inspect progress percentage and remaining amount for active goals.", ALL_WS, _query_schema("goal_name", "Optional goal name filter"), get_goal_progress),
    RegisteredTool("calculate_goal_projection", "FinancialGoalAgent", "Compute estimated completion dates and monthly savings required for active goals.", ALL_WS, _empty_schema(), calculate_goal_projection),
    RegisteredTool("calculate_required_contribution", "FinancialGoalAgent", "Compute required monthly contribution to finish goals on schedule.", ALL_WS, _empty_schema(), calculate_required_contribution),

    # Agent 5: Forecasting Agent
    RegisteredTool("get_expense_forecast", "ForecastingAgent", "Generate 7d/30d/90d EWMA expenditure and balance projections.", ALL_WS, _empty_schema(), get_expense_forecast),
    RegisteredTool("get_cashflow_projection", "ForecastingAgent", "Project ending balances and detect shortage risks (or return insufficient_data).", ALL_WS, _empty_schema(), get_cashflow_projection),
    RegisteredTool("simulate_spending_scenario", "ForecastingAgent", "Simulate what-if discretionary spend reduction percentage on forecast.", PERSONAL_STD, {"type": "OBJECT", "properties": {"what_if_spend_reduction_pct": {"type": "NUMBER", "description": "Percent reduction (-50 to 50)"}}}, simulate_spending_scenario),
    RegisteredTool("get_recurring_commitments", "ForecastingAgent", "Detect recurring subscriptions, bills, and regular income streams.", ALL_WS, _empty_schema(), get_recurring_commitments),

    # Agent 6: Anomaly Detection Agent
    RegisteredTool("get_anomalies", "AnomalyDetectionAgent", "Detect statistical category outliers, odd-hour debits, and anomalous spending.", ALL_WS, _empty_schema(), get_anomalies),
    RegisteredTool("get_anomaly_evidence", "AnomalyDetectionAgent", "Explain statistical/IsolationForest anomaly evidence for flagged transactions.", ALL_WS, _query_schema("transaction_id", "Optional transaction UUID"), get_anomaly_evidence),
    RegisteredTool("compare_merchant_history", "AnomalyDetectionAgent", "Compare average and peak historical spend for a merchant.", ALL_WS, _query_schema("merchant", "Merchant name substring"), compare_merchant_history),
    RegisteredTool("get_category_outliers", "AnomalyDetectionAgent", "Identify unusual spending spikes relative to category norms.", ALL_WS, _empty_schema(), get_category_outliers),

    # Agent 7: Parent-Minor Financial Agent
    RegisteredTool("get_authorized_linked_minors", "ParentMinorFinancialAgent", "List active authorized parent-minor links and summary limits.", FAMILY_WS, _empty_schema(), get_authorized_linked_minors),
    RegisteredTool("get_minor_financial_summary", "ParentMinorFinancialAgent", "Get available, posted, and held balances for authorized linked minors.", FAMILY_WS, _query_schema("minor_workspace_id", "Optional minor workspace ID"), get_minor_financial_summary),
    RegisteredTool("get_minor_spending_limits", "ParentMinorFinancialAgent", "Get configured approval threshold, daily/weekly/monthly limits, and blocklists.", FAMILY_WS, _query_schema("minor_workspace_id", "Optional minor workspace ID"), get_minor_spending_limits),
    RegisteredTool("get_pending_approvals", "ParentMinorFinancialAgent", "List pending minor payment approval requests awaiting parent decision.", FAMILY_WS, _query_schema("minor_workspace_id", "Optional minor workspace ID"), get_pending_approvals),
    RegisteredTool("get_allowance_history", "ParentMinorFinancialAgent", "Get configured recurring allowance and recent allocation history.", FAMILY_WS, _query_schema("minor_workspace_id", "Optional minor workspace ID"), get_allowance_history),
    RegisteredTool("get_minor_anomalies", "ParentMinorFinancialAgent", "List unusual or flagged spending alerts on authorized minor accounts.", FAMILY_WS, _query_schema("minor_workspace_id", "Optional minor workspace ID"), get_minor_anomalies),

    # Agent 8: Business Finance Agent
    RegisteredTool("get_business_overview", "BusinessFinanceAgent", "Get consolidated Business dashboard KPIs: cash, revenue, profit, AR/AP, and stock valuation.", BUSINESS_WS, _empty_schema(), get_business_overview),
    RegisteredTool("get_sales_report", "BusinessFinanceAgent", "Get daily/weekly/monthly business sales, taxable revenue, GST, and COGS summary.", BUSINESS_WS, {"type": "OBJECT", "properties": {"granularity": {"type": "STRING", "description": "daily, weekly, or monthly"}}}, get_sales_report),
    RegisteredTool("get_inventory_summary", "BusinessFinanceAgent", "Get inventory valuation, fast-selling SKUs, slow-moving stock, and low/out-of-stock replenishment alerts.", BUSINESS_WS, _empty_schema(), get_inventory_summary),
    RegisteredTool("get_profit_loss", "BusinessFinanceAgent", "Compute Business P&L statement distinguishing Accrual vs Cash basis and output/input GST.", BUSINESS_WS, {"type": "OBJECT", "properties": {"basis": {"type": "STRING", "description": "accrual or cash"}}}, get_profit_loss),
    RegisteredTool("get_cashflow_report", "BusinessFinanceAgent", "Get Business cash inflows/outflows, working capital, 30/60/90d cash positions, and shortage warning.", BUSINESS_WS, _empty_schema(), get_cashflow_report),
    RegisteredTool("get_receivables_payables", "BusinessFinanceAgent", "Get customer receivables and supplier payables aging brackets.", BUSINESS_WS, _empty_schema(), get_receivables_payables),
    RegisteredTool("get_overdue_invoices", "BusinessFinanceAgent", "List overdue business invoices and unpaid balances.", BUSINESS_WS, _empty_schema(), get_overdue_invoices),
    RegisteredTool("get_business_recommendations", "BusinessFinanceAgent", "Get business intelligence recommendations on restocking, margins, opex, and receivables.", BUSINESS_WS, _empty_schema(), get_business_recommendations),

    # Agent 9: Recommendation Agent
    RegisteredTool("get_recommendations", "RecommendationAgent", "Generate workspace-aware financial recommendations backed by analytics, budgets, and goals.", ALL_WS, _empty_schema(), get_recommendations),

    # Agent 10: Financial Learning Agent
    RegisteredTool("get_learning_modules", "FinancialLearningAgent", "List interactive financial literacy modules and completion status.", LEARNING_WS, _empty_schema(), get_learning_modules),
    RegisteredTool("get_learning_progress", "FinancialLearningAgent", "Get minor financial learning completion progress and unlocked achievements.", LEARNING_WS, _empty_schema(), get_learning_progress),
    RegisteredTool("get_financial_glossary", "FinancialLearningAgent", "Explain core financial literacy terms in age-appropriate language.", LEARNING_WS, _empty_schema(), get_financial_glossary),
    RegisteredTool("evaluate_quiz_answers", "FinancialLearningAgent", "Get read-only summary of quiz progress and learning recommendations.", LEARNING_WS, _empty_schema(), evaluate_quiz_answers),

    # v2.0 Intelligence Tools (Read-Only, Workspace-Authorized)
    RegisteredTool("get_explainable_health_score", "PersonalFinanceAgent", "Get 7-factor explainable financial health score, coverage %, and improvement opportunities.", ALL_WS, _empty_schema(), get_explainable_health_score_tool),
    RegisteredTool("get_receipt_allocations_summary", "TransactionIntelligenceAgent", "List uploaded receipts, extracted line items, and split category allocations.", ALL_WS, _empty_schema(), get_receipt_allocations_summary_tool),
    RegisteredTool("run_digital_twin_preview", "ForecastingAgent", "Run a read-only What-If Financial Digital Twin scenario simulation without mutating balances.", ALL_WS, {"type": "OBJECT", "properties": {"scenario_type": {"type": "STRING", "description": "Scenario type e.g. one_time_purchase, monthly_savings_delta, delay_purchase"}, "horizon_days": {"type": "INTEGER", "description": "7, 30, 90, 180, or 365"}, "amount_rupees": {"type": "NUMBER", "description": "One-time amount in INR"}}}, run_digital_twin_preview_tool),
    RegisteredTool("get_minor_risk_explanation", "ParentMinorFinancialAgent", "Explain parental policy and behavioral risk assessment for a proposed minor transaction.", FAMILY_WS, {"type": "OBJECT", "properties": {"minor_workspace_id": {"type": "STRING", "description": "Minor workspace UUID"}, "amount_rupees": {"type": "NUMBER", "description": "Proposed amount in INR"}, "payee_merchant": {"type": "STRING", "description": "Payee merchant name"}}}, get_minor_risk_explanation_tool),
    RegisteredTool("simulate_business_cashflow_scenario", "BusinessFinanceAgent", "Simulate business cash-flow scenarios (delayed customer payment, supplier cost increase, hiring, inventory).", BUSINESS_WS, {"type": "OBJECT", "properties": {"scenario_type": {"type": "STRING", "description": "delayed_customer_payment, supplier_cost_increase, hire_employee, inventory_purchase, business_revenue_change"}, "horizon_days": {"type": "INTEGER", "description": "7, 30, 90, 180, or 365"}, "amount_rupees": {"type": "NUMBER", "description": "Amount in INR"}}}, simulate_business_cashflow_scenario_tool),
    RegisteredTool("get_proactive_insights_feed", "RecommendationAgent", "Fetch active deduplicated proactive financial insights and recommended actions.", ALL_WS, _empty_schema(), get_proactive_insights_feed_tool),
]

TOOL_BY_NAME: dict[str, RegisteredTool] = {t.name: t for t in TOOL_DEFINITIONS}
AGENT_NAMES: tuple[str, ...] = tuple(sorted({t.agent_name for t in TOOL_DEFINITIONS}))


def get_allowed_tools(workspace_type: str) -> list[RegisteredTool]:
    return [t for t in TOOL_DEFINITIONS if workspace_type in t.allowed_workspaces]


async def execute_authorized_tool(
    db: AsyncSession,
    *,
    ctx: WorkspaceContext,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> tuple[str, str, dict[str, Any], int]:
    """
    Execute a named tool strictly validating workspace RBAC & argument cleanliness.
    Returns (agent_name, status, result_dict, execution_ms).
    """
    t0 = time.perf_counter()
    reg = TOOL_BY_NAME.get(tool_name)
    if not reg:
        raise PermissionError(f"Unknown or unapproved AI tool '{tool_name}'.")
    if ctx.workspace.workspace_type not in reg.allowed_workspaces:
        raise PermissionError(
            f"Tool '{tool_name}' ({reg.agent_name}) is not authorized for {ctx.workspace.workspace_type} workspaces."
        )
    clean_args = {str(k): v for k, v in (args or {}).items() if isinstance(v, (str, int, float, bool)) or v is None}
    try:
        res = await reg.handler(db, ctx, clean_args)
        ms = int((time.perf_counter() - t0) * 1000)
        return reg.agent_name, "success", res, ms
    except PermissionError:
        raise
    except Exception as exc:
        ms = int((time.perf_counter() - t0) * 1000)
        return reg.agent_name, "error", {"error": str(exc)}, ms
