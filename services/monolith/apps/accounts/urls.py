from django.urls import path

from . import apis

urlpatterns = [
    path("auth/register", apis.RegisterApi.as_view(), name="auth-register"),
    path("auth/login", apis.LoginApi.as_view(), name="auth-login"),
    path("auth/refresh", apis.RefreshApi.as_view(), name="auth-refresh"),
    path("me", apis.MeApi.as_view(), name="me"),
]

# Mounted under /internal/ by config/urls.py, outside /api/v1/ (M1.1).
internal_urlpatterns = [
    path("users", apis.InternalUsersApi.as_view(), name="internal-users"),
]
