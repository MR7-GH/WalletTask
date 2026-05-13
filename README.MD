# Wallet Service – Asynchronous Withdraw System

## Overview

A simple and robust wallet system that supports deposits and scheduled withdrawals with asynchronous processing. The main goal is to build a safe financial workflow that prevents race conditions, ensures idempotency, and integrates with external payment providers while handling unreliable network behavior.

**Built with:**

- Django
- Django REST Framework
- PostgreSQL
- Celery
- Redis

Withdrawals are not executed immediately. Instead, they are scheduled and processed asynchronously by Celery workers. This design allows the system to remain responsive while safely communicating with external payment providers.

**Key engineering features:**

- Atomic database operations
- Concurrency control
- Retry mechanisms
- Idempotent transactions
- Fault tolerance when calling external services

---

## Project Architecture

### API Layer

Handles incoming HTTP requests using Django REST Framework.

**Responsibilities:**

- Validating input
- Returning serialized responses
- Delegating business logic to services

The API layer **does not contain business logic**.

### Service Layer

Contains the business logic for the wallet system:

- Deposit processing
- Scheduling withdrawals
- Finalizing transactions
- Interacting with payment providers

This separation keeps the code modular and easier to test.

### Celery Workers

Responsible for background job processing. Celery workers execute withdrawal transactions asynchronously, preventing blocking API requests while waiting for external payment provider responses.

**Two main tasks:**

- Scanning pending withdrawals
- Executing withdrawals

### Database

PostgreSQL is used as the primary database.

**Important entities:**

- Wallet
- Transaction

Transactions represent both deposits and withdrawals.

---

## Database Models

### Wallet

Each user owns a wallet containing their balance.

**Fields:**

- `uuid`
- `balance`
- `created_at`
- `updated_at`

**Important rule:** Balance updates must always happen inside database transactions to avoid race conditions.

```python
class Wallet(models.Model):
    uuid = models.UUIDField(unique=True)
    balance = models.DecimalField(max_digits=20, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

```

### Transaction

Transactions represent wallet operations.

**Supported types:**

- `deposit`
- `withdraw`

**Possible statuses:**

- `pending`
- `scheduled`
- `processing`
- `success`
- `failed`

```python
class Transaction(models.Model):
class Type(models.TextChoices):
DEPOSIT = "deposit"
WITHDRAW = "withdraw"

    class Status(models.TextChoices):
        PENDING = "pending"
        SCHEDULED = "scheduled"
        PROCESSING = "processing"
        SUCCESS = "success"
        FAILED = "failed"

    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    t_type = models.CharField(max_length=20, choices=Type.choices)
    status = models.CharField(max_length=20, choices=Status.choices)
    idempotency_key = models.CharField(max_length=255, unique=True)
    execute_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

```

## Deposit Flow

Deposit operations are synchronous.

**When a deposit request arrives:**

1. Validate request data
2. Ensure amount is positive
3. Apply idempotency check
4. Lock wallet row using `select_for_update`
5. Update wallet balance
6. Create transaction record

**Important Point:** The codes in this MD file are not exact codes. They are simplified for you to understand the concepts.

```python
@transaction.atomic
def deposit(wallet_uuid, amount, idempotency_key):

    wallet = Wallet.objects.select_for_update().get(uuid=wallet_uuid)
    wallet.balance += amount
    wallet.save(update_fields=["balance"])

    tx = Transaction.objects.create(
        wallet=wallet,
        amount=amount,
        t_type=Transaction.Type.DEPOSIT,
        status=Transaction.Status.SUCCESS,
        idempotency_key=idempotency_key
    )

    return tx
```

The `select_for_update` lock prevents concurrent deposits from corrupting the balance.

---

## Withdrawal Flow

Withdrawals are executed asynchronously.

### Step 1 — Create withdrawal request

When the API receives a withdrawal request:

- A transaction is created with status `PENDING`
- An execution time may be assigned

The transaction is not executed immediately.

### Step 2 — Scan pending withdrawals

A Celery task periodically scans transactions that are ready to execute.(in a close timeline - in this example Im checking for next 1 minute tasks)

```python
@shared_task
def scan_pending_withdraws():
    now = timezone.now()
    window = now + timedelta(minutes=1)

    pending_transactions = Transaction.objects.filter(
        status=Transaction.Status.PENDING,
        execute_at__lte=window, # Found this one interesting! execute_at__lte is execute_at <= !
    )

    for tx in pending:
        tx.status = Transaction.Status.SCHEDULED
        tx.save(update_fields=["status"])

        execute_withdraw.delay(tx.id)
```

This task moves transactions from `PENDING` to `SCHEDULED` and dispatches execution jobs.

### Step 3 — Execute withdrawal

A Celery worker receives the transaction ID and performs the withdrawal process.

**Important steps:**

- Lock the wallet
- Check balance
- Deduct funds
- Call payment provider
- Finalize transaction status

```python
@shared_task(bind=True, max_retries=5)
def execute_withdraw(self, transaction_id):

    with transaction.atomic():
        tx = Transaction.objects.select_for_update().get(id=transaction_id)
        if tx.status != Transaction.Status.SCHEDULED:
            return

        wallet = Wallet.objects.select_for_update().get(id=tx.wallet_id)

        if wallet.balance < tx.amount:
            tx.status = Transaction.Status.FAILED
            tx.save(update_fields=["status"])
            return

        wallet.balance -= tx.amount
        wallet.save(update_fields=["balance"])

        tx.status = Transaction.Status.PROCESSING
        tx.save(update_fields=["status"])

    try:
        response = finalize_transaction(tx)
    except ProviderTimeoutException:
        raise self.retry(countdown=5)

```

## Handling External Payment Providers

External payment providers may behave unpredictably.

**Possible failures:**

- Timeouts
- Network failures
- Delayed transaction confirmation

To handle this, the system uses a **withdraw + polling strategy**.

The worker first sends a withdraw request. If the provider times out, the system polls the provider to check the transaction status.

```python
def finalize_transaction(tx):

    ...

    try:
        response = PaymentProvider.withdraw(
        transaction_id=str(tx.id),
        amount=tx.amount
        )
        return response

    except ProviderTimeoutException:
        for _ in range(12):
            response = PaymentProvider.check_transaction(
                transaction_id=str(tx.id)
                )

            if response:
                return response

            time.sleep(5)


```

This approach ensures that temporary provider failures do not immediately cause transaction failures.

---

## Finalizing Transactions

Once the payment provider returns a response, the transaction must be finalized in the database.

**Two outcomes are possible:**

- Withdrawal succeeded
- Withdrawal failed

If the withdrawal fails, the deducted wallet balance must be refunded.

```python
with transaction.atomic():
    tx = Transaction.objects.select_for_update().get(id=tx_id)
    wallet = Wallet.objects.select_for_update().get(id=tx.wallet_id)

        if response["status"] == "SUCCESS":
            tx.status = Transaction.Status.SUCCESS
            tx.save(update_fields=["status"])
        else:
            wallet.balance += tx.amount
            wallet.save(update_fields=["balance"])

            tx.status = Transaction.Status.FAILED
            tx.save(update_fields=["status"])

```

Using `select_for_update` guarantees that no concurrent worker can modify the wallet or transaction at the same time.

---

## Concurrency Control

Handling money requires strong concurrency guarantees.

### Row Level Locking

Django's `select_for_update` locks wallet rows during balance updates.

```python
wallet = Wallet.objects.select_for_update().get(id=wallet_id)
```

This prevents two withdrawals from deducting funds simultaneously.

### Atomic Transactions

Critical operations are wrapped inside database transactions.

```python
with transaction.atomic(): # operations here
```

This ensures that either all changes are committed or none are applied.

### Transaction Status Checks

Before executing a withdrawal, the system verifies the transaction status.

```python
if tx.status != Transaction.Status.SCHEDULED:
return
```

This prevents duplicate execution.

---

## Idempotency

Idempotency ensures that repeated API requests do not create duplicate transactions.

Each transaction includes an `idempotency_key`. Before creating a new transaction, the system checks if the key already exists.

```python
existing = Transaction.objects.filter(
idempotency_key=idempotency_key
).first()

if existing:
return existing
```

This guarantees that retrying the same request will not create duplicate deposits.

---

## Error Handling Strategy

### Provider Timeout

If the payment provider times out:

- The system retries the request
- Celery retry mechanism is used

```python
raise self.retry(countdown=5)
```

### Insufficient Balance

If the wallet balance is insufficient:

- Transaction is marked as `FAILED`
- Withdrawal is aborted

### Provider Failure

If the provider returns a failure status:

- The wallet balance is refunded
- The transaction is marked as failed

---

## Celery Configuration

Celery is used for background task processing. Redis is used as the message broker.

### Installing dependencies

bash
pip install celery redis

### Celery configuration

Create `celery.py`:

python

```import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "wallet.settings")

app = Celery("wallet")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
```

### settings.py configuration

```python
CELERY_BROKER_URL = "redis://localhost:6379/0"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
```

---

## Running the Project

### 1. Clone repository

```bash
git clone https://github.com/MR7-GH/WalletTask.git
cd wallet-service
```

### 2. Create virtual environment

```bash
python -m venv venv
```

**Activate environment:**

Linux / macOS:

```bash
source venv/bin/activate
```

Windows:

```bash
venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

and if you want to develope or test, also :

```bash
pip install -r requirements-dev.txt
```

### 4. Setup PostgreSQL

Create database:

```sql
CREATE DATABASE wallet_db;
```

Update database configuration in `settings.py`:

```python
DATABASES = {
"default": {
"ENGINE": "django.db.backends.postgresql",
"NAME": "wallet_db",
"USER": "postgres",
"PASSWORD": "password",
"HOST": "localhost",
"PORT": "5432",
}
}
```

### 5. Run migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 6. Create superuser

```bash
python manage.py createsuperuser
```

### 7. Start Redis

```bash
redis-server
```

### 8. Start Celery worker

```bash
celery -A wallet worker -l info
```

### 9. Start Celery beat (optional for periodic scans)

```bash
celery -A wallet beat -l info
```

### 10. Run Django server

```bash
python manage.py runserver
```

---

### 11. Run Third-Party app

```bash
python run app.py
```

## Testing the System

### Example deposit request

```http
POST /api/wallets/{uuid}/deposit
Content-Type: application/json

{
"amount": 100
}
```

### Example withdrawal request

```http
POST /api/wallets/{uuid}/withdraw
Content-Type: application/json

{
"amount": 50
}
```

The withdrawal will be scheduled and processed asynchronously by Celery workers.

---

## Lessons Learned

### Never call external services inside database transactions

External API calls can take an unpredictable amount of time. Holding database locks during these calls can severely degrade system performance.

### Always design financial systems for concurrency

Multiple workers and API requests may attempt to modify balances simultaneously. Row level locking and atomic transactions are essential to avoid data corruption.

### External services are unreliable

Timeouts and partial failures must always be expected. Retry mechanisms and polling strategies help ensure system robustness.

---

## Future Improvements

- Distributed locking
- Rate limiting
- Transaction audit logs
- Monitoring and alerting
- Provider failover strategies

---

## Conclusion

This project demonstrates how to build a robust wallet system capable of handling financial transactions safely. By combining Django, Celery, PostgreSQL, and Redis, the system achieves reliable asynchronous withdrawal processing while maintaining strong data consistency guarantees.

The architecture ensures that even in the presence of network failures or concurrent requests, wallet balances and transaction states remain correct.

---

## License

[Add your license here]
