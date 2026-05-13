import uuid

from rest_framework import status
from rest_framework.generics import CreateAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from wallets.models import Wallet
from wallets.serializers import WalletSerializer, DepositSerializer, TransactionSerializer, ScheduleWithdrawSerializer
from wallets.services.deposit_service import deposit
from wallets.services.withdraw_service import create_scheduled_withdraw


class CreateWalletView(CreateAPIView):
    serializer_class = WalletSerializer


class RetrieveWalletView(RetrieveAPIView):
    serializer_class = WalletSerializer
    queryset = Wallet.objects.all()
    lookup_field = "uuid"


class CreateDepositView(APIView):
    def post(self, request, *args, **kwargs):
        wallet_uuid = kwargs.get("uuid")
        # Checking the existence of wallet uuid with this function
        # wallet = get_object_or_404(Wallet, uuid=wallet_uuid)
        serializer = DepositSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        wallet_uuid = kwargs["uuid"]
        amount = serializer.validated_data["amount"]
        idempotency_key = serializer.validated_data.get("idempotency_key")
        # Loaded to prevent bugs for running
        if not idempotency_key:
            idempotency_key = str(uuid.uuid4()) # This was an imaginary thing
        tx = deposit(
            wallet_uuid=wallet_uuid,
            amount=amount,
            idempotency_key=idempotency_key
        )
        return Response(
            TransactionSerializer(tx).data,
            status=status.HTTP_201_CREATED
        )


class ScheduleWithdrawView(APIView):
    def post(self, request, *args, **kwargs):
        wallet_uuid = kwargs.get("uuid")
        serializer = ScheduleWithdrawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        tx = create_scheduled_withdraw(
            wallet_uuid=wallet_uuid,
            amount=serializer.validated_data["amount"],
            execute_at=serializer.validated_data["execute_at"],
        )

        return Response(
            TransactionSerializer(tx).data,
            status=status.HTTP_201_CREATED
        )

