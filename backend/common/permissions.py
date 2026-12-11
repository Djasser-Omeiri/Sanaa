from rest_framework.permissions import BasePermission


def token_roles(request) -> list[str]:
    """The roles carried by the caller's JWT (claim "roles"), or [] without a token.

    Services get the roles from here, never from the accounts database (M1.2).
    """
    token = request.auth  # the validated JWT; A1.1 adds the claim "roles": ["client", ...]
    if not token:
        return []
    return list(token.get("roles", []))


def _has_role(request, role: str) -> bool:
    return bool(request.user and request.user.is_authenticated and role in token_roles(request))


class IsClient(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, "client")


class IsWorker(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, "worker")


class IsStaff(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, "staff")
