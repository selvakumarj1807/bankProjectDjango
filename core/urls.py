from django.urls import path
from .views import AccountDetailView, AddLoanView, PayLoanView, ApplyInterestView, CreateUserView, UpdateBalanceView

urlpatterns = [
    path("loan/pay/", PayLoanView.as_view(), name="loan-pay"),
    path("account/apply_interest/", ApplyInterestView.as_view(), name="apply-interest"),
    path("user/create/", CreateUserView.as_view(), name="create-user"),
    path("account/update_balance/", UpdateBalanceView.as_view(), name="update-balance"),
    path("loan/add/", AddLoanView.as_view(), name="add-loan"),
    path("account/<str:customer_id>/", AccountDetailView.as_view(), name="account-detail"),

]
