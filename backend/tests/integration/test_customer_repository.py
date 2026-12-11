from sqlalchemy import select

from app.database.models.customer import Customer
from app.database.session import SessionLocal
from app.repositories.customer_repository import CustomerRepository


def test_get_customer_by_id():
    session = SessionLocal()

    try:
        # 1. Récupérer un customer_id existant dans la DB
        statement = select(Customer.customer_id).limit(1)

        customer_id = session.execute(statement).scalar_one_or_none()

        assert customer_id is not None, "La table customers est vide"

        # 2. Créer le repository
        repository = CustomerRepository(session)

        # 3. Appeler la méthode que nous voulons tester
        customer = repository.get_by_id(customer_id)

        # 4. Vérifications
        assert customer is not None
        assert customer.customer_id == customer_id

    finally:
        session.close()
