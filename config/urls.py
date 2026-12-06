from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from accounts.views import (
    register_view,
    dashboard_redirect,
    admin_dashboard,
    data_karyawan,
    superuser_dashboard,
    user_dashboard,
    user_history,
    user_notifications,
    user_profile,
)

urlpatterns = [
    path("admin/", admin.site.urls),

    path("user-dashboard/", user_dashboard, name="user_dashboard"),
    path("user-history/", user_history, name="user_history"),
    
    path(
        "user-notifikasi/",
        user_notifications,
        name="user_notifications",
    ),

    path(
        "user-profil/",
        user_profile,
        name="user_profile",
    ),

    path("", RedirectView.as_view(url="/login/", permanent=False), name="home"),

    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),

    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("dashboard/redirect/", dashboard_redirect, name="dashboard_redirect"),

    path("superuser-dashboard/", superuser_dashboard, name="superuser_dashboard"),

    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="registration/password_reset.html",
            email_template_name="registration/password_reset_email.html",
            success_url="/password-reset/done/",
        ),
        name="password_reset",
    ),

    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="registration/password_reset_done.html",
        ),
        name="password_reset_done",
    ),

    path("register/", register_view, name="register"),

    path("admin-dashboard/", admin_dashboard, name="admin_dashboard"),

    path("admin-dashboard/karyawan/", data_karyawan, name="data_karyawan"),
]
