import requests


class ProviderTimeoutException(Exception):
    pass


class PaymentProvider:

    BASE_URL = "http://127.0.0.1:8010"

    # Sending a Post request with some imaginary data
    # Returning the whole json to the function which called this one
    @classmethod
    def withdraw(cls, transaction_id, amount):

        try:
            response = requests.post(
                cls.BASE_URL,
                json={
                    # "transaction_id": str(transaction_id),
                    "amount": str(amount),
                },
                timeout=3,
            )

            response.raise_for_status()

            return response.json()

        except requests.Timeout:
            raise ProviderTimeoutException()

    # Considered A different API for checking the result of money transfer (just like that)
    @classmethod
    def check_transaction(cls, transaction_id):

        try:
            response = requests.post(
                cls.BASE_URL,
                json={
                    "transaction_id": "EXAMPLE",
                },
                timeout=3,
            )

            response.raise_for_status()

            return response.json()

        except requests.Timeout:
            raise ProviderTimeoutException()
