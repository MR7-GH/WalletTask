from django.db import transaction
from wallets.models import Wallet, Transaction
from django.utils import timezone


@transaction.atomic
def deposit(wallet_uuid: str, amount: int, idempotency_key: str | None = None,) -> Transaction:
    if amount <= 0:
        raise ValueError("amount must be positive")

    # Checking if we had this transaction before ...
    if idempotency_key:
        existing_transaction = Transaction.objects.filter(
            idempotency_key=idempotency_key
        ).first()

        if existing_transaction:
            return existing_transaction

    # Lock wallet row
    wallet = (
        Wallet.objects
        .select_for_update()
        .get(id=wallet_uuid)
    )


    # Update wallet balance
    wallet.deposit(amount)
    wallet.updated_at = timezone.now()
    wallet.save(update_fields=["balance", "updated_at"])

    # Create transaction record
    tx = Transaction.objects.create(
        created_at=timezone.now(),
        wallet=wallet,
        type=Transaction.Type.DEPOSIT,
        status=Transaction.Status.SUCCESS,
        amount=amount,
        idempotency_key=idempotency_key,
        processed_at=timezone.now(),
    )

    return tx