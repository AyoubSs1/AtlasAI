from langchain.tools import tool

from app.database.session import SessionLocal
from app.repositories.payment_repository import PaymentRepository
from app.services.finance_service import FinanceService, PaymentComparison, PaymentSummary


@tool
def get_payment_summary(start_date: str, end_date: str) -> PaymentSummary:
    """Report recorded Olist payments across all order statuses for one purchase-date period.

    Includes the known amount, average per order with a known amount, payment count,
    and breakdown across all payment methods. Dates are inclusive YYYY-MM-DD.
    """
    with SessionLocal() as session:
        service = FinanceService(repository=PaymentRepository(session=session))
        return service.summarize_payments(start_date, end_date)


@tool
def compare_payment_totals(
    first_start_date: str,
    first_end_date: str,
    second_start_date: str,
    second_end_date: str,
) -> PaymentComparison:
    """Compare recorded Olist payment amounts across two purchase-date periods.

    Dates are inclusive YYYY-MM-DD. Keep the periods in the order requested.
    """
    with SessionLocal() as session:
        service = FinanceService(repository=PaymentRepository(session=session))
        return service.compare_payments(
            first_start_date, first_end_date, second_start_date, second_end_date
        )
