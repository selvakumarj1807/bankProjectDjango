# core/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import CustomUser, BankAccount

@receiver(post_save, sender=CustomUser)
def create_bank_account_for_user(sender, instance, created, **kwargs):
    if created:
        # Create account only if not already present
        BankAccount.objects.get_or_create(user=instance, defaults={"balance": 0})
