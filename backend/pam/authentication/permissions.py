from rest_framework.permissions import BasePermission

from pam.authentication.owner import is_owner


class IsOwner(BasePermission):
    def has_permission(self, request, view):
        return is_owner(request.user)
