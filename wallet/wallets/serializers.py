from django.utils import timezone
from rest_framework import serializers

from wallets.models import Wallet, Transaction


class WalletSerializer(serializers.ModelSerializer):
    class Meta:
        model = Wallet
        fields = (
            "uuid",
            "balance",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class DepositSerializer(serializers.Serializer):
    amount = serializers.IntegerField(min_value=1)
    idempotency_key = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class TransactionSerializer(serializers.ModelSerializer):

    wallet_uuid = serializers.UUIDField(
        source="wallet.uuid",
        read_only=True
    )

    class Meta:
        model = Transaction

        fields = (
            "id",
            "wallet_uuid",
            "t_type",
            "status",
            "amount",
            "idempotency_key",
            "execute_at",
            "created_at",
        )

        read_only_fields = fields

class ScheduleWithdrawSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    execute_at = serializers.DateTimeField()

    def validate(self, data):
        if data["execute_at"] <= timezone.now():
            raise serializers.ValidationError({
                "execute_at": "execute_at must be in the future"
            })

        if data["amount"] <= 0:
            raise serializers.ValidationError({
                "amount": "Amount must be positive"
            })

        return data