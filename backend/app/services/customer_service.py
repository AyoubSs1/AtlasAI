from app.database.models.customer import Customer
from app.repositories.customer_repository import CustomerRepository


class CustomerService:

    def __init__(self, repository: CustomerRepository):
        self.repository = repository

    def get_customer(self, customer_id: str) -> Customer | None:
        return self.repository.get_by_id(customer_id)