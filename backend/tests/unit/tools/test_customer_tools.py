from unittest.mock import patch

from app.database.models.customer import Customer
from app.tools.customer_tools import get_customer


@patch("app.tools.customer_tools.CustomerService")
def test_get_customer(mock_service_class):

    # 1. Faux customer
    customer = Customer(
        customer_id="test_customer_123",
        customer_unique_id="unique_123",
        customer_zip_code_prefix=12345,
        customer_city="franca",
        customer_state="SP",
    )

    # 2. Faux Service
    mock_service = mock_service_class.return_value

    # 3. Configurer le mock
    mock_service.get_customer.return_value = customer

    # 4. Appeler le Tool
    result = get_customer.invoke({
        "customer_id": "test_customer_123"
    })

    # 5. Vérifier le résultat
    assert result["found"] is True
    assert result["customer_id"] == "test_customer_123"
    assert result["customer_city"] == "franca"
    assert result["customer_state"] == "SP"

    # 6. Vérifier que le Service a bien été appelé
    mock_service.get_customer.assert_called_once_with(
        customer_id="test_customer_123"
    )