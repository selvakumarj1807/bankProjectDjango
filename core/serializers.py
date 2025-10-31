from rest_framework import serializers
from .models import CustomUser, BankAccount, Loan
from decimal import Decimal

class LoanSerializer(serializers.ModelSerializer):
    pending_amount = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = ("id", "total_amount", "amount_paid", "status", "pending_amount")

    def get_pending_amount(self, obj):
        return obj.pending_amount()

class BankAccountSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True)
    customer_id = serializers.CharField(source="user.customer_id", read_only=True)
    loans = LoanSerializer(many=True, read_only=True)

    class Meta:
        model = BankAccount
        fields = ("customer_id", "user_email", "balance", "loans")

class CreateUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    class Meta:
        model = CustomUser
        fields = ("email", "mobile_number", "customer_id", "role", "password")

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = CustomUser.objects.create_user(**validated_data, password=password)
        # safe: only create if not present
        from .models import BankAccount
        BankAccount.objects.get_or_create(user=user, defaults={"balance": Decimal("0.00")})
        return user

class PayLoanSerializer(serializers.Serializer):
    customer_id = serializers.CharField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)


class AddLoanSerializer(serializers.Serializer):
    customer_id = serializers.CharField()
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=Decimal("0.00"))
    disburse_to_balance = serializers.BooleanField(required=False, default=True)
    # optional note
    note = serializers.CharField(required=False, allow_blank=True)

    def validate_total_amount(self, value):
        if value <= Decimal("0"):
            raise serializers.ValidationError("total_amount must be positive.")
        return value

    def validate_amount_paid(self, value):
        if value < Decimal("0"):
            raise serializers.ValidationError("amount_paid cannot be negative.")
        return value

class UpdateBalanceSerializer(serializers.Serializer):
    customer_id = serializers.CharField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    operation = serializers.ChoiceField(choices=("deposit", "withdraw"))  # deposit or withdraw
    reason = serializers.CharField(required=False, allow_blank=True)

    def validate_amount(self, value):
        if value <= Decimal("0"):
            raise serializers.ValidationError("amount must be positive.")
        return value