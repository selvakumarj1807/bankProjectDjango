from rest_framework import permissions

class IsManager(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.role == "manager"

class IsEmployeeOrManager(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and (request.user.role in ["employee", "manager"])

class IsCustomerSelf(permissions.BasePermission):
    """
    Allows access only to the customer for their own resources.
    Use in view-level logic combined with other roles.
    """
    def has_object_permission(self, request, view, obj):
        # obj expected to be a BankAccount
        return request.user.role == "customer" and obj.user == request.user
