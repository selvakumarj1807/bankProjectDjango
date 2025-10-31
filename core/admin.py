from django.contrib import admin
from .models import CustomUser, BankAccount, Loan
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django import forms

class UserAdmin(BaseUserAdmin):
    list_display = ("email", "role", "customer_id", "is_staff", "is_superuser")
    search_fields = ("email", "customer_id")
    ordering = ("email",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("mobile_number", "customer_id", "role")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser")}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "mobile_number", "customer_id", "role", "password1", "password2"),
        }),
    )

admin.site.register(CustomUser, UserAdmin)
admin.site.register(BankAccount)
admin.site.register(Loan)
