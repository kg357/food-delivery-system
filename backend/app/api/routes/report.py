from fastapi import APIRouter, Depends

from app.api.dependencies import require_role
from app.schemas.report import (
    RevenueReport,
    MenuItemReport,
    OrderStatusReport,
)
from app.services.report_service import (
    get_revenue_report,
    get_menu_item_report,
    get_order_status_report,
)

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
    dependencies=[Depends(require_role("admin"))]
)


@router.get("/revenue", response_model=RevenueReport)
def revenue_report():
    return get_revenue_report()


@router.get("/menu-items", response_model=MenuItemReport)
def menu_item_report():
    return get_menu_item_report()


@router.get("/orders", response_model=OrderStatusReport)
def order_status_report():
    return get_order_status_report()