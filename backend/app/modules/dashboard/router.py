from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.db.models.user import User
from app.modules.dashboard.schemas import DashboardOverviewResponse
from app.modules.dashboard.services.dashboard_service import get_dashboard_overview

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve unified dashboard analytics, filtered charts, calendar, and insights.",
)
async def get_overview(
    period: Literal[
        "all",
        "today",
        "7d",
        "30d",
        "90d",
        "this_week",
        "this_month",
        "this_year",
        "custom",
    ] = Query("all", description="Date filter period"),
    start_date: Optional[str] = Query(
        None,
        description="Custom range start date (YYYY-MM-DD, inclusive) when period=custom",
    ),
    end_date: Optional[str] = Query(
        None,
        description="Custom range end date (YYYY-MM-DD, inclusive) when period=custom",
    ),
    tz_offset: int = Query(
        0,
        ge=-840,
        le=720,
        description="Client timezone offset in minutes behind UTC (JS Date.getTimezoneOffset(), e.g. -330 for IST)",
    ),
    calendar_month: Optional[str] = Query(
        None,
        description="Target month for the activity calendar (YYYY-MM). Defaults to current local month.",
    ),
    range: Literal["4w", "8w", "6m", "all"] = Query(
        "8w",
        description="Bucket range for the Preparation Progress chart",
    ),
    history_type: Literal["all", "ats", "coding", "interview"] = Query(
        "all",
        description="Filter assessment history by category",
    ),
    history_page: int = Query(1, ge=1, description="1-indexed page for assessment history"),
    history_limit: int = Query(10, ge=1, le=50, description="Items per page for assessment history"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Fetch comprehensive dashboard metrics, daily/weekly/monthly/topic/difficulty performance charts,
    interactive monthly activity calendar, comparisons, insights, and paginated assessment history.
    """
    return await get_dashboard_overview(
        db=db,
        user_id=current_user.id,
        period=period,
        start_date=start_date,
        end_date=end_date,
        tz_offset=tz_offset,
        calendar_month=calendar_month,
        range_param=range,
        history_type=history_type,
        history_page=history_page,
        history_limit=history_limit,
    )
