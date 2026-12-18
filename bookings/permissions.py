from rest_framework.permissions import BasePermission


class IsShopOwner(BasePermission):
    message = 'A shop-owner account is required.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, 'wash_shop'))
