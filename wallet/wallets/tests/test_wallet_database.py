import pytest
from wallets.models import (Wallet)

@pytest.mark.django_db

#Simple check of wallet creation in database
def test_wallet_creation():
    wallet = Wallet.objects.create(balance=100)
    assert Wallet.objects.count() == 1
    assert wallet.id is not None
    db_wallet = Wallet.objects.get(id=wallet.id)
    assert db_wallet.balance == 100




