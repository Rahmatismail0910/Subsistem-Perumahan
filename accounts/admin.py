
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Pegawai, CustomUser, PembayaranCicilan


@admin.register(Pegawai)
class PegawaiAdmin(admin.ModelAdmin):

    list_display = (
        "id_karyawan",
        "nama_lengkap",
        "nomor_telepon",
        "tanggal_masuk",
        "gaji",
        "jenis_akun",
        "status_aktif",
        "masa_kerja",
        "memenuhi_syarat_perumahan",
    )

    search_fields = (
        "id_karyawan",
        "nama_lengkap",
        "nomor_telepon",
    )

    list_filter = (
        "jenis_akun",
        "status_aktif",
        "tanggal_masuk",
    )

    ordering = ("id_karyawan",)

    fields = (
        "id_karyawan",
        "nama_lengkap",
        "nomor_telepon",
        "tanggal_masuk",
        "gaji",
        "jenis_akun",
        "status_aktif",
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)

        # Sinkronkan akun pegawai, tetapi jangan mengubah akun Superuser.
        CustomUser.objects.filter(
            employee=obj,
            is_superuser=False,
        ).update(is_active=obj.status_aktif)

    class Media:
        js = ("js/pegawai_date_picker.js",)
        css = {"all": ("css/pegawai_date_picker.css",)}


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):

    model = CustomUser
    ordering = ("email",)

    list_display = (
        "email",
        "username",
        "employee",
        "is_active",
        "is_staff",
        "is_superuser",
    )

    search_fields = ("email", "username")

    list_filter = ("is_active", "is_staff", "is_superuser")

    fieldsets = (
        ("Informasi Akun", {
            "fields": ("username", "email", "password", "employee")
        }),
        ("Hak Akses", {
            "fields": (
                "is_active", "is_staff", "is_superuser",
                "groups", "user_permissions",
            )
        }),
        ("Informasi Sistem", {
            "fields": ("last_login", "date_joined")
        }),
    )

    readonly_fields = (
        "email", "password", "employee", "last_login", "date_joined",
        "username", "is_active", "is_staff", "is_superuser",
        "groups", "user_permissions",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(PembayaranCicilan)
class PembayaranCicilanAdmin(admin.ModelAdmin):

    list_display = (
        "pegawai",
        "periode",
        "jumlah_bayar",
        "status",
        "tanggal_pembayaran",
    )

    list_filter = (
        "status",
        "periode",
    )

    search_fields = (
        "pegawai__id_karyawan",
        "pegawai__nama_lengkap",
    )

    ordering = ("-periode", "pegawai__nama_lengkap")

    date_hierarchy = "periode"

