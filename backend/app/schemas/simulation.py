from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

HorizonDays = Literal[7, 30, 90, 180, 365]

ScenarioType = Literal[
    # Personal
    "one_time_purchase",
    "monthly_savings_delta",
    "income_change_pct",
    "rent_change",
    "cancel_subscription",
    "medical_emergency",
    "delay_purchase",
    # Minor
    "minor_spend_now",
    "minor_goal_reachability",
    "allowance_runway",
    # Parent
    "parent_allowance_change",
    "family_budget_impact",
    "minor_pattern_repeat",
    # Business
    "business_revenue_change",
    "supplier_cost_increase",
    "delayed_customer_payment",
    "hire_employee",
    "inventory_purchase",
]


class SimulationPreviewRequest(BaseModel):
    scenario_type: ScenarioType
    horizon_days: HorizonDays = 30
    title: Optional[str] = Field(None, max_length=180)
    amount_minor: Optional[int] = Field(None, ge=0)
    amount_rupees: Optional[float] = Field(None, ge=0)
    monthly_delta_minor: Optional[int] = None
    monthly_delta_rupees: Optional[float] = None
    pct_change: Optional[float] = Field(None, ge=-100.0, le=500.0)
    delay_days: Optional[int] = Field(30, ge=0, le=365)
    target_goal_id: Optional[str] = None
    target_category_id: Optional[str] = None
    target_minor_workspace_id: Optional[str] = None
    subscription_name: Optional[str] = Field(None, max_length=120)
    repeat_count: Optional[int] = Field(1, ge=1, le=30)
    random_seed: int = 42
    include_monte_carlo: bool = True


class SimulationCompareRequest(BaseModel):
    horizon_days: HorizonDays = 30
    scenarios: list[SimulationPreviewRequest] = Field(..., min_length=1, max_length=5)


class SaveSimulationRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    scenario: SimulationPreviewRequest
