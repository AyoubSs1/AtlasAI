from langchain.tools import tool

from app.database.session import SessionLocal
from app.repositories.order_repository import OrderRepository
from app.services.sales_service import (
    OrderCount,
    OrderCountByStatus,
    OrderCountComparison,
    SalesService,
)


@tool
def count_orders(start_date: str, end_date: str) -> OrderCount:
    """Return only the overall order count between two inclusive YYYY-MM-DD dates.

    For a breakdown by status, use count_orders_by_status.
    """
    with SessionLocal() as session:
        service = SalesService(repository=OrderRepository(session=session))
        return service.count_orders(start_date, end_date)


@tool
def count_orders_by_status(start_date: str, end_date: str) -> OrderCountByStatus:
    """Return order counts by status and overall for two inclusive YYYY-MM-DD dates.

    Use for a per-status breakdown, including when the user also asks for the total.
    """
    with SessionLocal() as session:
        service = SalesService(repository=OrderRepository(session=session))
        return service.count_orders_by_status(start_date, end_date)


@tool
def compare_order_counts(
    first_start_date: str,
    first_end_date: str,
    second_start_date: str,
    second_end_date: str,
) -> OrderCountComparison:
    """Compare overall order counts for two periods with inclusive YYYY-MM-DD dates.

    Use for order volumes across two periods. Preserve their order in the request.
    """
    with SessionLocal() as session:
        service = SalesService(repository=OrderRepository(session=session))
        return service.compare_order_counts(
            first_start_date, first_end_date, second_start_date, second_end_date
        )
