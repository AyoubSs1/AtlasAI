from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.customer import Customer

class CustomerRepository:

    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, customer_id:str) -> Customer | None:
        statement = select(Customer).where (
            Customer.customer_id == customer_id
        )
        result = self.session.execute(statement)

        customer = result.scalar_one_or_none()

        return customer
