import pytest
from wallets.models import (Wallet)
from infrastructure.redis.client_test_object import redis_client


#Simple check of wallet creation and cashing that
@pytest.mark.django_db
def test_wallet_store_and_fetch_from_redis():
    # create wallet in DB
    wallet = Wallet.objects.create(
        balance=1000
    )

    key = f"wallet:{wallet.id}"

    # store in redis
    redis_client.set(key, wallet.balance)

    # fetch from redis
    cached_balance = redis_client.get(key)

    # check
    assert cached_balance is not None
    assert int(cached_balance) == wallet.balance