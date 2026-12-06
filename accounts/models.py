
from django.db import models
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.utils import timezone
from decimal import Decimal
from django.db.models.functions import Lower
from django.contrib.postgres.indexes import OpClass


class Pegawai(models.Model):

    class JenisAkun(models.TextChoices):
        USER = "USER", "User"
        ADMIN = "ADMIN", "Admin"

    id_karyawan = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="ID Karyawan",
    )

    nama_lengkap = models.CharField(
        max_length=150,
        verbose_name="Nama Lengkap",
    )

    tahun_masuk = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name="Tahun Masuk (Data Lama)",
    )

    tanggal_masuk = models.DateField(
        null=True,
        blank=True,
        verbose_name="Tanggal Mulai Bekerja",
    )

    gaji = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        verbose_name="Gaji",
    )

    nama_bank = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="Nama Bank",
    )

    nomor_rekening = models.CharField(
        max_length=50,
        blank=True,
        default="",
        verbose_name="Nomor Rekening",
    )

    cicilan_bulanan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Cicilan Pembiayaan Bulanan",
    )

    jenis_akun = models.CharField(
        max_length=10,
        choices=JenisAkun.choices,
        default=JenisAkun.USER,
        verbose_name="Jenis Akun",
    )

    status_aktif = models.BooleanField(default=True)

    tanggal_dibuat = models.DateTimeField(auto_now_add=True)

    @property
    def golongan(self):
        gaji = self.gaji or Decimal("0.00")

        if gaji < Decimal("5000000"):
            return "I"
        elif gaji < Decimal("7500000"):
            return "II"
        elif gaji < Decimal("10000000"):
            return "III"
        else:
            return "IV"


    @property
    def potongan_karyawan(self):
        return (self.gaji or Decimal("0.00")) * Decimal("0.40")


    @property
    def subsidi_perusahaan(self):
        return (self.gaji or Decimal("0.00")) * Decimal("0.60")


    @property
    def subsidi_perusahaan(self):
        return (self.gaji or Decimal("0.00")) * Decimal("0.60")


    def __str__(self):
        return f"{self.id_karyawan} - {self.nama_lengkap}"

    @property
    def masa_kerja(self):
        tanggal_sekarang = timezone.localdate()

        if self.tanggal_masuk:
            tahun = tanggal_sekarang.year - self.tanggal_masuk.year

            if (
                tanggal_sekarang.month,
                tanggal_sekarang.day,
            ) < (
                self.tanggal_masuk.month,
                self.tanggal_masuk.day,
            ):
                tahun -= 1

            return max(0, tahun)

        if self.tahun_masuk:
            return max(0, tanggal_sekarang.year - self.tahun_masuk)

        return 0

    @property
    def memenuhi_syarat_perumahan(self):
        return (
            self.status_aktif
            and self.jenis_akun == self.JenisAkun.USER
            and self.masa_kerja >= 5
        )

    @property
    def potongan_karyawan(self):
        cicilan = self.cicilan_bulanan or Decimal("0.00")
        return cicilan * Decimal("0.40")

    @property
    def subsidi_perusahaan(self):
        cicilan = self.cicilan_bulanan or Decimal("0.00")
        return cicilan * Decimal("0.60")

    class Meta:
        indexes = [
            models.Index(
                Lower("nama_lengkap"),
                name="pegawai_nama_lower_idx",
            ),
        ]


class CustomUserManager(BaseUserManager):

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email wajib diisi.")

        email = self.normalize_email(email)

        user = self.model(
            email=email,
            **extra_fields,
        )

        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser harus memiliki is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser harus memiliki is_superuser=True.")

        return self.create_user(
            email,
            password,
            **extra_fields,
        )



class PembayaranCicilan(models.Model):

    class Status(models.TextChoices):
        LUNAS = "LUNAS", "Lunas"
        BELUM_LUNAS = "BELUM_LUNAS", "Belum Lunas"

    pegawai = models.ForeignKey(
        Pegawai,
        on_delete=models.PROTECT,
        related_name="riwayat_pembayaran",
        verbose_name="Karyawan",
    )

    periode = models.DateField(
        verbose_name="Periode Bulan",
        help_text="Gunakan tanggal pertama pada bulan pembayaran.",
    )

    jumlah_bayar = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=0,
        verbose_name="Jumlah Pembayaran",
    )

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.BELUM_LUNAS,
        verbose_name="Status Pembayaran",
    )

    tanggal_pembayaran = models.DateField(
        null=True,
        blank=True,
        verbose_name="Tanggal Pembayaran",
    )

    tanggal_dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-periode", "pegawai__nama_lengkap"]
        constraints = [
            models.UniqueConstraint(
                fields=["pegawai", "periode"],
                name="unik_pembayaran_pegawai_periode",
            ),
        ]

    def __str__(self):
        return f"{self.pegawai.nama_lengkap} - {self.periode:%B %Y}"

class CustomUser(AbstractBaseUser, PermissionsMixin):

    username = models.CharField(
        max_length=150,
        unique=True,
        verbose_name="Nama Pengguna",
    )

    email = models.EmailField(
        unique=True,
        verbose_name="Alamat Email",
    )

    employee = models.OneToOneField(
        Pegawai,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="user_account",
        verbose_name="Data Pegawai",
    )

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    date_joined = models.DateTimeField(default=timezone.now)

    objects = CustomUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    def __str__(self):
        return self.email

    @property
    def jenis_akun(self):
        if self.employee:
            return self.employee.jenis_akun
        return None

    class Meta:
        verbose_name = "Akun Pengguna"
        verbose_name_plural = "Akun Pengguna"
        ordering = ["email"]

