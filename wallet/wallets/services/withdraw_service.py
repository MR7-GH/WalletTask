import time
from datetime import timedelta
from decimal import Decimal
from celery import shared_task
from django.utils import timezone
from django.db import transaction
from wallets.models import Transaction, Wallet
from django.core.exceptions import ObjectDoesNotExist
from wallets.services.provider_service import (
PaymentProvider, ProviderTimeoutException
)

#Just creating the withdrawal transaction for later
def create_scheduled_withdraw(
        wallet_uuid,
        amount: Decimal,
        execute_at,
)-> Transaction:
    try:
        wallet = Wallet.objects.get(uuid=wallet_uuid)

    except Wallet.DoesNotExist:
        raise ObjectDoesNotExist("Wallet not found")

    if amount <= 0:
        raise ValueError("Amount must be positive")

    if execute_at <= timezone.now():
        raise ValueError("execute_at must be in future")

    transaction = Transaction.objects.create(
        wallet=wallet,
        amount=amount,
        type=Transaction.Type.WITHDRAW,
        status=Transaction.Status.PENDING,
        execute_at=execute_at,
    )

    return transaction


@shared_task
def scan_pending_withdraws():
    # 1 minute later!
    now = timezone.now()
    window = now + timedelta(minutes=1)

    # We indexed the database on transaction status before ... so scanning will be easier
    pending_transactions = Transaction.objects.filter(
        status=Transaction.Status.PENDING,
        execute_at__lte=window, # Found this one interesting! execute_at__lte is execute_at <= !
    )

    for tx in pending_transactions:

        with transaction.atomic():
            # Locking transaction
            locked_tx = (
                Transaction.objects
                .select_for_update()
                .get(id=tx.id)
            )

            if locked_tx.status != Transaction.Status.PENDING:
                continue

            locked_tx.status = Transaction.Status.SCHEDULED
            locked_tx.save(update_fields=["status"])
            # Using celery - First go to queue
            execute_withdraw.apply_async(
                args=[locked_tx.id],
                eta=locked_tx.execute_at,
            )


@shared_task
def execute_withdraw(transaction_id):

    # Checking the situation and lowering the balance
    with transaction.atomic():
        # Locking wallet to update
        tx = (
            Transaction.objects
            .select_for_update()
            .select_related("wallet")
            .get(id=transaction_id)
        )

        if tx.status != Transaction.Status.SCHEDULED:
            return

        wallet = (
            Wallet.objects
            .select_for_update()
            .get(id=tx.wallet.id)
        )

        # Comparing the balance and the withdrawal amount
        if wallet.balance < tx.amount:
            tx.status = Transaction.Status.FAILED
            tx.save(
                update_fields=[
                    "status",
                ]
            )

            return

        wallet.balance -= tx.amount
        wallet.save(update_fields=["balance"])
        tx.status = Transaction.Status.PROCESSING
        tx.save(
            update_fields=[
                "status",
            ]
        )

    # Now checking if withdrawal transaction has been done successfully or not!
    finalize_transaction(tx)

def finalize_transaction(tx):
    if tx.status != Transaction.Status.PROCESSING:
        return
    # Sending a request for money transfer
    try:
        response = PaymentProvider.withdraw(
            transaction_id=tx.id,
            amount=tx.amount,
        )
    # if we had timeout :
    except ProviderTimeoutException:
        for _ in range(12): # Then we send another request to validate the transfer
            response = PaymentProvider.check_transaction(
                transaction_id=tx.id
            )
            if response:
                break  # if we got response we go to next step
            # and if we still had timeout , wait and then try again
            self.retry(countdown=5)

    # Now finalizing the transaction with the result gained from response
    with transaction.atomic():
        #Locking transaction
        tx = (
            Transaction.objects
            .select_for_update()
            .get(id=tx.id)
        )
        #Locking wallet
        wallet = (
            Wallet.objects
            .select_for_update()
            .get(id=tx.wallet_id)
        )
        # Finish the task by labeling success
        if response["status"] == "SUCCESS":
            tx.status = Transaction.Status.SUCCESS
            tx.save(update_fields=["status"])
        # We should pay back!
        else:
            wallet.balance += tx.amount
            tx.status = Transaction.Status.FAILED
            wallet.save(update_fields=["balance"])
            tx.save(update_fields=["status"])