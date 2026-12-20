from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from accounts.views import (
    register_view,
    password_reset_direct,
    dashboard_redirect,
    admin_dashboard,
    data_karyawan,
    rekap_karyawan,
    detail_rekap_karyawan,
    laporan_tahunan,
    laporan_pelunasan,
    pembiayaan_rumah,
    data_cicilan,
    pembayaran_admin,
    kelola_rumah,
    detail_rumah_admin,
    aturan_pembiayaan_admin,
    superuser_dashboard,
    user_dashboard,
    user_history,
    download_laporan_pencicilan,
    user_notifications,
    admin_notifications,
    user_profile,
    daftar_rumah_user,
    detail_rumah_user,
)

urlpatterns = [
    path("admin/", admin.site.urls),

    path("user-daftar-perumahan/", daftar_rumah_user, name="daftar_rumah_user"),
    path("user-daftar-perumahan/<int:rumah_id>/", detail_rumah_user, name="detail_rumah_user"),
    path("user-dashboard/", user_dashboard, name="user_dashboard"),
    path("user-history/", user_history, name="user_history"),
    path(
        "user-history/download/",
        download_laporan_pencicilan,
        name="download_laporan_pencicilan",
    ),
    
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
        password_reset_direct,
        name="password_reset",
    ),

    path("register/", register_view, name="register"),

    path("admin-dashboard/", admin_dashboard, name="admin_dashboard"),

    path("admin-dashboard/karyawan/", data_karyawan, name="data_karyawan"),
    path("admin-dashboard/rekap-karyawan/", rekap_karyawan, name="rekap_karyawan"),
    path("admin-dashboard/rekap-karyawan/<int:pegawai_id>/", detail_rekap_karyawan, name="detail_rekap_karyawan"),
    path("admin-dashboard/laporan-tahunan/", laporan_tahunan, name="laporan_tahunan"),
    path("admin-dashboard/laporan-pelunasan/", laporan_pelunasan, name="laporan_pelunasan"),
    path("admin-dashboard/pembiayaan-rumah/", pembiayaan_rumah, name="pembiayaan_rumah"),
    path("admin-dashboard/data-cicilan/", data_cicilan, name="data_cicilan"),
    path("admin-dashboard/pembayaran/", pembayaran_admin, name="pembayaran_admin"),
    path(
        "admin-dashboard/notifikasi/",
        admin_notifications,
        name="admin_notifications",
    ),
    path("admin-dashboard/katalog-rumah/", kelola_rumah, name="kelola_rumah"),
    path("admin-dashboard/katalog-rumah/<int:rumah_id>/", detail_rumah_admin, name="detail_rumah_admin"),
    path("admin-dashboard/aturan-pembiayaan/", aturan_pembiayaan_admin, name="aturan_pembiayaan_admin"),
]







if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


