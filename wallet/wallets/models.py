import uuid
from django.utils import timezone
from django.db import models


class Wallet(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, unique=True)
    balance = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def deposit(self, amount: int):
        self.balance += amount

    def withdraw(self, amount: int):
        self.balance -= amount

    # Added for more comfortability ...
    def __str__(self):
        return f"{self.id} - {self.balance}"

class Transaction(models.Model):

    class Type(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        WITHDRAW = "withdraw", "Withdraw"


    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"
        SCHEDULED = "scheduled" , "Scheduled" # Added this one for redis queue
        PROCESSING = "processing", "Processing" # Added this one for those time we are waiting for Third-Party Response
    amount = models.BigIntegerField()

    # ID for PK
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # FK to wallets
    wallet = models.ForeignKey(
        Wallet,
        on_delete=models.CASCADE,
        related_name="transactions",
        default=0,
    )

    # Transaction Type as ENUM
    t_type = models.CharField(
        max_length=20,
        choices=Type,
        default=Type.DEPOSIT,
    )

    # Transaction Status as ENUM
    status = models.CharField(
        max_length=20,
        choices=Status,
        default=Status.PENDING
    )

    # For withdraw requests, To be done at future
    execute_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Unix timestamp for scheduled execution"
    )

    # When it was created
    created_at = models.DateTimeField(
        null=True,
        blank=True
    )

    # Added this key for preventing duplicate requests
    idempotency_key = models.UUIDField(
        unique=True,
        null=True,
        blank=True
    )

    # Indexing in database for faster search when we want to use redis
    # status and execute_at are the most important attrs for this action
    class Meta:
        indexes = [
            models.Index(fields=["wallet"]),
            models.Index(fields=["status", "execute_at"]),
        ]

    ordering = ["-created_at"]


    # Changing status
    def mark_as_processing(self):
        self.status = self.Status.PENDING

    def mark_as_success(self):
        self.status = self.Status.SUCCESS
        self.processed_at = timezone.now()

    def mark_as_failed(self):
        self.status = self.Status.FAILED
        self.processed_at = timezone.now()

    # Again for you to be more comfortable
    def __str__(self):
        return f"{self.t_type} - {self.amount}"