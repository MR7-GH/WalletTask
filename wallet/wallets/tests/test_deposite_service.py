import uuid

import pytest
from wallets.models import Wallet, Transaction
from wallets.services import deposit_service
import threading

@pytest.mark.django_db
def test_deposit_success():

    wallet = Wallet.objects.create(
        balance=1000,
    )

    tx = deposit_service.deposit(
        wallet_uuid=wallet.uuid,
        amount=500,
        idempotency_key=str(uuid.uuid4()),
    )

    wallet.refresh_from_db()

    assert wallet.balance == 1500
    assert tx.amount == 500
    assert tx.t_type == Transaction.Type.DEPOSIT
    assert tx.status == Transaction.Status.SUCCESS


@pytest.mark.django_db(transaction=True)
def test_concurrent_deposits():

    wallet = Wallet.objects.create(balance=1000)

    def make_deposit():
        deposit_service.deposit(
            wallet_uuid=wallet.uuid,
            amount=100,
            idempotency_key=str(uuid.uuid4()),
        )

    threads = []

    for _ in range(10):
        t = threading.Thread(target=make_deposit)
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    wallet.refresh_from_db()

    assert wallet.balance == 2000


@pytest.mark.django_db(transaction=True)
def test_heavy_concurrent_deposits():

    wallet = Wallet.objects.create(balance=0)

    def worker():
        deposit_service.deposit(
            wallet_uuid=wallet.uuid,
            amount=10,
            idempotency_key=str(uuid.uuid4()),
        )

    threads = [threading.Thread(target=worker) for _ in range(50)]

    for t in threads:
        t.start()

    for t in threads:
        t.join()

    wallet.refresh_from_db()

    assert wallet.balance == 500


@pytest.mark.django_db
def test_deposit_negative_amount():

    wallet = Wallet.objects.create(balance=1000)

    with pytest.raises(ValueError):
        deposit_service.deposit(
            wallet_uuid=wallet.uuid,
            amount=-500,
            idempotency_key=str(uuid.uuid4()),
        )

    wallet.refresh_from_db()

    assert wallet.balance == 1000