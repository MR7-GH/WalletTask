import redis
from wallet import settings_test

# Creating a singleton-like object of the redis client
# preferred to use singleton because of lowering the risk of multiple managers of celeries (plural of celery :) )
_pool = redis.ConnectionPool(
    host=settings_test.REDIS_HOST,
    port=settings_test.REDIS_PORT,
    db=settings_test.REDIS_TRANSACTION_DB,
    decode_responses=True,
)


redis_client = redis.Redis(connection_pool=_pool)