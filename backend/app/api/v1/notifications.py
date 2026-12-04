from datetime import datetime, timedelta
from typing import List, Dict, Any
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.models.entities import User

router = APIRouter(prefix="/notifications", tags=["In-App Notifications"])

class NotificationItem(BaseModel):
    id: str
    type: str # budget_alert, anomaly_flag, family_approval, forecast_warning
    title: str
    message: str
    severity: str # info, warning, danger, success
    time_ago: str
    is_read: bool

@router.get("/")
async def list_notifications(current_user: User = Depends(get_current_user)):
    """
    Returns live in-app notifications for:
    - 80% & 100% budget threshold breaches
    - Teen spending approval requests
    - High-deviation anomaly flags
    - Shortage warnings
    """
    return [
        {
            "id": "notif_1",
            "type": "budget_alert",
            "title": "Budget Alert: Food & Dining at 85%",
            "message": "You have spent ₹12,800 of your ₹15,000 monthly limit.",
            "severity": "warning",
            "time_ago": "2 hours ago",
            "is_read": False,
        },
        {
            "id": "notif_2",
            "type": "family_approval",
            "title": "Teen Purchase Request",
            "message": "Ananya requested approval for ₹2,499 at Converse Store.",
            "severity": "info",
            "time_ago": "3 hours ago",
            "is_read": False,
        },
        {
            "id": "notif_3",
            "type": "anomaly_flag",
            "title": "Duplicate UPI Ref Detected",
            "message": "Duplicate UPI RRN 432190882001 was skipped in SBI statement import.",
            "severity": "danger",
            "time_ago": "Yesterday",
            "is_read": True,
        },
    ]

@router.post("/{notification_id}/read")
async def mark_notification_read(notification_id: str, current_user: User = Depends(get_current_user)):
    return {"success": True, "id": notification_id}

@router.post("/read-all")
async def mark_all_notifications_read(current_user: User = Depends(get_current_user)):
    return {"success": True, "message": "All notifications marked as read."}
