import time

import pytest
from wallets.models import (Wallet)

@pytest.mark.django_db

def test_wallet_creation(transaction=True):
    wallet = Wallet.objects.create(balance=100)
    assert Wallet.objects.count() == 1
    assert wallet.id is not None
    db_wallet = Wallet.objects.get(id=wallet.id)
    assert db_wallet.balance == 100
