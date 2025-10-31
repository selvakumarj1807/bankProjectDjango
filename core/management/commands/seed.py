# core/management/commands/seed.py
from django.core.management.base import BaseCommand
from core.models import CustomUser, BankAccount, Loan
from decimal import Decimal

class Command(BaseCommand):
    help = "Seed demo users, accounts and loans"

    def handle(self, *args, **options):
        if CustomUser.objects.filter(email="manager@bank.com").exists():
            self.stdout.write(self.style.WARNING("Seed appears to have been run already."))
            return

        manager = CustomUser.objects.create_superuser(email="manager@bank.com", mobile_number="9000000000", password="managerpass")
        manager.customer_id = "MGR001"
        manager.save()

        employee, _ = CustomUser.objects.get_or_create(email="employee@bank.com", defaults={
            "mobile_number": "9111111111", "role": "employee", "customer_id": "EMP001", "password": "employeepass"
        })
        # if you used create_user you need to set password properly, better to create then set_password

        # ensure account creation is safe
        BankAccount.objects.get_or_create(user=employee, defaults={"balance": Decimal("30000")})

        # customer
        customer, created = CustomUser.objects.get_or_create(
            email="customer@bank.com",
            defaults={"mobile_number":"9222222222", "role":"customer", "customer_id":"CUST001"}
        )
        # ensure password for created user
        if created:
            customer.set_password("customerpass")
            customer.save()

        acc, _ = BankAccount.objects.get_or_create(user=customer, defaults={"balance": Decimal("50000")})
        # create loan only if not exists
        Loan.objects.get_or_create(account=acc, defaults={"total_amount": Decimal("100000"), "amount_paid": Decimal("20000")})

        self.stdout.write(self.style.SUCCESS("Seeded manager, employee, customer, accounts, and loan."))
