from unittest.mock import Mock

from app.database.models.customer import Customer
from app.services.customer_service import CustomerService


def test_get_customer():
    # 1. Créer un faux repository
    repository = Mock()

    # 2. Créer un faux customer
    customer = Customer(
        customer_id="test_customer_123"
    )

    # 3. Dire au mock quoi retourner
    repository.get_by_id.return_value = customer

    # 4. Créer le service
    service = CustomerService(repository)

    # 5. Appeler le service
    result = service.get_customer("test_customer_123")

    # 6. Vérifier le résultat
    assert result is customer

    # 7. Vérifier que le repository a bien été appelé
    repository.get_by_id.assert_called_once_with(
        "test_customer_123"
    )