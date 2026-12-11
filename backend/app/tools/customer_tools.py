from app.database.session import SessionLocal
from app.repositories.customer_repository import CustomerRepository
from app.services.customer_service import CustomerService
from langchain.tools import tool

@tool
def get_customer(customer_id: str) -> dict:
    """Retrieve a customer from the database using their customer ID."""

    session = SessionLocal()

    try:
        repository = CustomerRepository(session=session)
        service = CustomerService(repository=repository)
        customer = service.get_customer(customer_id=customer_id)
        if customer is None:
            return {
                "found": False,
                "customer_id": customer_id,
                "message": "Customer not found."
            }

        # 5. Convert the ORM object into a simple dictionary
        return {
            "found": True,
            "customer_id": customer.customer_id,
            "customer_unique_id": customer.customer_unique_id,
            "customer_zip_code_prefix": customer.customer_zip_code_prefix,
            "customer_city": customer.customer_city,
            "customer_state": customer.customer_state,
        }
    finally:
        session.close()