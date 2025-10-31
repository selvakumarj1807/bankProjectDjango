from celery import shared_task
from decimal import Decimal
from .models import BankAccount
import logging

logger = logging.getLogger(__name__)

@shared_task
def apply_interest_task(interest_percent: float):
    """
    Apply interest_percent to all BankAccount.balance
    Logs updated balances and returns a summary list.
    """
    updated = []
    accounts = BankAccount.objects.select_related("user").all()
    for acc in accounts:
        old = acc.balance
        # new_balance = old + (old * percent / 100)
        new_balance = (old * Decimal(1)) + (old * Decimal(str(interest_percent)) / Decimal(100))
        acc.balance = new_balance.quantize(Decimal("0.01"))
        acc.save(update_fields=["balance"])
        updated.append({"customer_id": acc.user.customer_id, "new_balance": str(acc.balance)})
        logger.info(f"Applied {interest_percent}% to {acc.user.customer_id}: {old} -> {acc.balance}")
    return {"updated_accounts": updated}
