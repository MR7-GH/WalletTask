from django.db import transaction
from wallets.models import Wallet


def deposit(wallet_uuid: str, amount: int) -> Wallet:

    if amount <= 0:
        raise ValueError("amount must be positive")

    with transaction.atomic():

        wallet = (
            Wallet.objects
            .select_for_update()
            .get(uuid=wallet_uuid)
        )

        wallet.deposit(amount)
        wallet.save()

    return wallet