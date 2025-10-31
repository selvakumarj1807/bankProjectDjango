from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, generics
from django.shortcuts import get_object_or_404
from .models import BankAccount, Loan, CustomUser
from .serializers import BankAccountSerializer, PayLoanSerializer, CreateUserSerializer
from .permissions import IsManager, IsEmployeeOrManager
from rest_framework.permissions import IsAuthenticated
from decimal import Decimal
from .tasks import apply_interest_task

from .serializers import AddLoanSerializer, UpdateBalanceSerializer
from django.db import transaction


class AccountDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        # Fetch account by customer_id
        account = get_object_or_404(BankAccount, user__customer_id=customer_id)
        # Role-based access:
        if request.user.role == "customer":
            # customer can view only their own account
            if account.user != request.user:
                return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        elif request.user.role == "employee":
            # employee can view accounts but cannot view other employees (employees are users too)
            # employees can NOT view other employees' own user details (we interpret spec as: employee can't view employee users' accounts)
            if account.user.role == "employee":
                return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        elif request.user.role == "manager":
            pass
        else:
            return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        serializer = BankAccountSerializer(account)
        return Response(serializer.data)

class PayLoanView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PayLoanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer_id = serializer.validated_data["customer_id"]
        amount = serializer.validated_data["amount"]
        # Validate amount positive
        if amount <= Decimal("0"):
            return Response({"detail": "Invalid amount"}, status=status.HTTP_400_BAD_REQUEST)

        # Who can pay: manager/employee can pay on behalf? Spec: customer can pay loan (we enforce customers can pay own loans; managers/employees can pay too)
        try:
            user = CustomUser.objects.get(customer_id=customer_id)
        except CustomUser.DoesNotExist:
            return Response({"detail": "Customer not found"}, status=status.HTTP_404_NOT_FOUND)

        # permission: if requester is customer ensure it's their own account
        if request.user.role == "customer" and request.user != user:
            return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        account = getattr(user, "account", None)
        if not account:
            return Response({"detail": "Account not found"}, status=status.HTTP_404_NOT_FOUND)

        # Find active/pending loan for the account
        loan = account.loans.filter(status="pending").order_by("created_at").first()
        if not loan:
            return Response({"detail": "No active loan"}, status=status.HTTP_400_BAD_REQUEST)

        pending = loan.pending_amount()
        if amount > pending:
            return Response({"detail": "Overpayment not allowed", "pending_amount": pending}, status=status.HTTP_400_BAD_REQUEST)

        # Deduct amount from loan.amount_paid and optionally from account balance if needed (spec didn't say to debit account, only to update loan)
        loan.amount_paid += amount
        if loan.amount_paid >= loan.total_amount:
            loan.status = "completed"
        loan.save()

        return Response({"loan_id": loan.id, "pending_amount": loan.pending_amount()}, status=status.HTTP_200_OK)

import logging
logger = logging.getLogger(__name__)

class ApplyInterestView(APIView):
    permission_classes = [IsAuthenticated, IsManager]

    def post(self, request):
        percent = request.data.get("interest_percent")
        try:
            percent = Decimal(str(percent))
        except Exception:
            return Response({"detail": "Invalid interest_percent"}, status=status.HTTP_400_BAD_REQUEST)
        if percent <= 0:
            return Response({"detail": "Interest percent must be positive"}, status=status.HTTP_400_BAD_REQUEST)

        # Try to dispatch async task; if broker unavailable, fall back to synchronous call
        try:
            task = apply_interest_task.delay(float(percent))
            return Response({"task_id": task.id, "detail": "Interest application scheduled (async)"}, status=status.HTTP_202_ACCEPTED)
        except Exception as e:
            # Log the error for debugging
            logger.exception("Celery broker unavailable, running apply_interest synchronously: %s", e)
            # Run synchronously so the API still works (blocking)
            try:
                # apply(...) returns an AsyncResult-like; .get() returns result
                result = apply_interest_task.apply(args=(float(percent),)).get(timeout=30)
            except Exception as sync_exc:
                logger.exception("Synchronous apply_interest failed: %s", sync_exc)
                return Response({"detail": "Failed to apply interest (broker unavailable and sync fallback failed).", "error": str(sync_exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

            return Response({"detail": "Interest applied synchronously (broker unavailable).", "result": result}, status=status.HTTP_200_OK)

# core/views.py (snippet)
from rest_framework import status
from rest_framework.response import Response

class CreateUserView(generics.CreateAPIView):
    permission_classes = [IsAuthenticated, IsManager]
    serializer_class = CreateUserSerializer

    def create(self, request, *args, **kwargs):
        data = request.data
        email = data.get("email")
        customer_id = data.get("customer_id")
        from core.models import CustomUser, BankAccount
        user = None
        if email:
            user = CustomUser.objects.filter(email=email).first()
        if not user and customer_id:
            user = CustomUser.objects.filter(customer_id=customer_id).first()
        if user:
            # ensure account exists
            BankAccount.objects.get_or_create(user=user, defaults={"balance": 0})
            serializer = self.get_serializer(user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return super().create(request, *args, **kwargs)


class AddLoanView(APIView):
    """
    Create a loan for a customer. Employee or Manager can create loans.
    Optionally disburse loan amount to customer's bank account balance.
    """
    permission_classes = [IsAuthenticated, IsEmployeeOrManager]

    def post(self, request):
        serializer = AddLoanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = CustomUser.objects.get(customer_id=data["customer_id"])
        except CustomUser.DoesNotExist:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)

        # Only create loans for actual customers (not employees/managers)
        if user.role != "customer":
            return Response({"detail": "Loans can only be created for customers."}, status=status.HTTP_400_BAD_REQUEST)

        acc, _ = BankAccount.objects.get_or_create(user=user, defaults={"balance": Decimal("0.00")})

        # Atomic: create loan and optionally update balance (disburse)
        with transaction.atomic():
            loan = Loan.objects.create(
                account=acc,
                total_amount=data["total_amount"],
                amount_paid=data.get("amount_paid", Decimal("0.00")),
                status="pending"
            )

            # If disburse_to_balance True, increase account balance by loan total minus any amount_paid (disbursed amount)
            if data.get("disburse_to_balance", True):
                # amount disbursed = total_amount - amount_paid
                disbursed = Decimal(data["total_amount"]) - Decimal(data.get("amount_paid", Decimal("0.00")))
                if disbursed < 0:
                    disbursed = Decimal("0.00")
                acc.balance = (acc.balance or Decimal("0.00")) + disbursed
                acc.save(update_fields=["balance"])

        resp = {
            "loan_id": loan.id,
            "customer_id": user.customer_id,
            "total_amount": str(loan.total_amount),
            "amount_paid": str(loan.amount_paid),
            "status": loan.status,
            "account_balance": str(acc.balance),
        }
        return Response(resp, status=status.HTTP_201_CREATED)


class UpdateBalanceView(APIView):
    """
    Deposit or withdraw from a customer's BankAccount.
    Employees and Managers can perform updates.
    Withdrawals will fail if insufficient balance.
    """
    permission_classes = [IsAuthenticated, IsEmployeeOrManager]

    def post(self, request):
        serializer = UpdateBalanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = CustomUser.objects.get(customer_id=data["customer_id"])
        except CustomUser.DoesNotExist:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)

        acc, _ = BankAccount.objects.get_or_create(user=user, defaults={"balance": Decimal("0.00")})

        amount = Decimal(data["amount"])
        operation = data["operation"]

        with transaction.atomic():
            if operation == "deposit":
                acc.balance = (acc.balance or Decimal("0.00")) + amount
                acc.save(update_fields=["balance"])
                return Response({
                    "detail": "Deposit successful.",
                    "customer_id": user.customer_id,
                    "new_balance": str(acc.balance)
                }, status=status.HTTP_200_OK)

            elif operation == "withdraw":
                if acc.balance is None:
                    acc.balance = Decimal("0.00")
                if amount > acc.balance:
                    return Response({"detail": "Insufficient balance.", "current_balance": str(acc.balance)}, status=status.HTTP_400_BAD_REQUEST)
                acc.balance = acc.balance - amount
                acc.save(update_fields=["balance"])
                return Response({
                    "detail": "Withdrawal successful.",
                    "customer_id": user.customer_id,
                    "new_balance": str(acc.balance)
                }, status=status.HTTP_200_OK)

        # fallback
        return Response({"detail": "Operation failed."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)