from .settings import *

DEBUG = False

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "myproject",
        "USER": "myuser",
        "PASSWORD": "mypassword",
        "HOST": "127.0.0.1",
        "PORT": "5432",

    }
}

# For increasing the speed Ive changed the password hasher.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# This setup was for blocking the tests space for sending the email
# we dont send any email in this project but I just used that as normal
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"



# Redis tests space (I found that DB number 15 mostly be used for testing)
REDIS_URL = "infrastructure://127.0.0.1:6379/15"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

# Redis for being used as a Broker (For celery)
REDIS_HOST = "127.0.0.1"
REDIS_PORT = 6379
REDIS_TRANSACTION_DB = 15


# CELERY options
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL

CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_EAGER_PROPAGATES = True


# Logging settings
LOGGING = {
    "version": 1,
    "disable_existing_loggers": True,
}