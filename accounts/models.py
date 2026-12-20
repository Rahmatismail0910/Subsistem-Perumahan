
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

    nomor_telepon = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name="Nomor Telepon",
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
        DIBATALKAN = "DIBATALKAN", "Dibatalkan"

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
        verbose_name="Jumlah Pembayaran Karyawan",
    )

    jumlah_subsidi_perusahaan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Kontribusi Perusahaan",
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

    @property
    def total_cicilan(self):
        return self.jumlah_bayar + self.jumlah_subsidi_perusahaan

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



class PembiayaanRumah(models.Model):

    class Status(models.TextChoices):
        AKTIF = "AKTIF", "Aktif"
        LUNAS = "LUNAS", "Lunas"
        DIBATALKAN = "DIBATALKAN", "Dibatalkan"

    pegawai = models.OneToOneField(
        Pegawai,
        on_delete=models.PROTECT,
        related_name="pembiayaan_rumah",
        verbose_name="Pegawai",
    )

    harga_rumah = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        verbose_name="Harga Rumah",
    )

    uang_muka = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Uang Muka",
    )

    uang_muka_karyawan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Bagian DP Karyawan",
    )

    uang_muka_perusahaan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Bagian DP Perusahaan",
    )

    tenor_bulan = models.PositiveSmallIntegerField(
        verbose_name="Tenor (Bulan)",
    )

    total_pembiayaan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        editable=False,
        default=Decimal("0.00"),
        verbose_name="Total Pembiayaan",
    )

    cicilan_bulanan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        editable=False,
        default=Decimal("0.00"),
        verbose_name="Cicilan Bulanan",
    )

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.AKTIF,
        verbose_name="Status Pembiayaan",
    )

    tanggal_dibuat = models.DateTimeField(auto_now_add=True)
    tanggal_diperbarui = models.DateTimeField(auto_now=True)

    @property
    def potongan_karyawan(self):
        if not self.pegawai.status_aktif:
            return self.cicilan_bulanan.quantize(Decimal("0.01"))

        return (self.cicilan_bulanan * Decimal("0.40")).quantize(
            Decimal("0.01")
        )

    @property
    def subsidi_perusahaan(self):
        if not self.pegawai.status_aktif:
            return Decimal("0.00")

        return (self.cicilan_bulanan * Decimal("0.60")).quantize(
            Decimal("0.01")
        )

    def save(self, *args, **kwargs):
        if self.harga_rumah <= 0:
            raise ValueError("Harga rumah harus lebih dari nol.")

        if self.uang_muka < 0 or self.uang_muka >= self.harga_rumah:
            raise ValueError("Uang muka harus kurang dari harga rumah.")

        if self.tenor_bulan <= 0:
            raise ValueError("Tenor harus lebih dari nol.")

        self.total_pembiayaan = self.harga_rumah - self.uang_muka
        self.cicilan_bulanan = (
            self.total_pembiayaan / Decimal(self.tenor_bulan)
        ).quantize(Decimal("0.01"))

        # Pembagian DP dicatat saat pembiayaan pertama kali dibuat.
        # Nilai ini menjadi riwayat dan tidak berubah saat status pegawai berubah.
        if self._state.adding:
            if self.pegawai.status_aktif:
                self.uang_muka_karyawan = (
                    self.uang_muka * Decimal("0.40")
                ).quantize(Decimal("0.01"))
                self.uang_muka_perusahaan = (
                    self.uang_muka - self.uang_muka_karyawan
                )
            else:
                self.uang_muka_karyawan = self.uang_muka
                self.uang_muka_perusahaan = Decimal("0.00")

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Pembiayaan {self.pegawai.nama_lengkap}"

    class Meta:
        verbose_name = "Pembiayaan Rumah"
        verbose_name_plural = "Pembiayaan Rumah"
        ordering = ["pegawai__nama_lengkap"]

class Rumah(models.Model):
    nama_rumah = models.CharField(max_length=150)
    tipe_rumah = models.CharField(max_length=50)
    deskripsi = models.TextField(blank=True)

    # Informasi tambahan rumah dan pemilik.
    nama_pemilik = models.CharField(max_length=150, blank=True)
    telepon_pemilik = models.CharField(max_length=30, blank=True)
    alamat = models.TextField(blank=True)
    luas_tanah = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    luas_bangunan = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    jumlah_kamar_tidur = models.PositiveSmallIntegerField(
        null=True, blank=True
    )
    jumlah_kamar_mandi = models.PositiveSmallIntegerField(
        null=True, blank=True
    )
    fasilitas = models.TextField(blank=True)

    harga = models.DecimalField(max_digits=15, decimal_places=2)
    foto = models.FileField(upload_to="rumah/")
    tersedia = models.BooleanField(default=True)

    # Kosong untuk rumah katalog ADMIN; terisi untuk rumah hasil pengajuan USER.
    pengaju = models.ForeignKey(
        Pegawai,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="rumah_diajukan",
    )

    tanggal_dibuat = models.DateTimeField(auto_now_add=True)
    tanggal_diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Rumah"
        verbose_name_plural = "Katalog Rumah"
        ordering = ["nama_rumah"]

    def __str__(self):
        return f"{self.nama_rumah} - {self.tipe_rumah}"


class PengajuanRumahUser(models.Model):

    class Status(models.TextChoices):
        MENUNGGU = "MENUNGGU", "Menunggu Pemeriksaan"
        DITINJAU = "DITINJAU", "Sedang Ditinjau"
        DISETUJUI = "DISETUJUI", "Disetujui"
        DITOLAK = "DITOLAK", "Ditolak"

    pegawai = models.ForeignKey(
        Pegawai,
        on_delete=models.PROTECT,
        related_name="pengajuan_rumah",
    )

    nama_rumah = models.CharField(max_length=150)
    tipe_rumah = models.CharField(max_length=50)
    deskripsi = models.TextField(blank=True)

    nama_pemilik = models.CharField(max_length=150)
    telepon_pemilik = models.CharField(max_length=30)
    alamat = models.TextField()

    harga = models.DecimalField(max_digits=15, decimal_places=2)
    luas_tanah = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    luas_bangunan = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    jumlah_kamar_tidur = models.PositiveSmallIntegerField(
        null=True, blank=True
    )
    jumlah_kamar_mandi = models.PositiveSmallIntegerField(
        null=True, blank=True
    )
    fasilitas = models.TextField(blank=True)

    foto = models.FileField(upload_to="pengajuan_rumah/")

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.MENUNGGU,
    )
    catatan_admin = models.TextField(blank=True)

    rumah_disetujui = models.OneToOneField(
        "Rumah",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pengajuan_asal",
    )

    tanggal_diajukan = models.DateTimeField(auto_now_add=True)
    tanggal_diperbarui = models.DateTimeField(auto_now=True)
    tanggal_diperiksa = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Pengajuan Rumah USER"
        verbose_name_plural = "Pengajuan Rumah USER"
        ordering = ["-tanggal_diajukan"]

    def __str__(self):
        return f"{self.nama_rumah} - {self.pegawai.nama_lengkap}"


class FotoGaleriRumah(models.Model):
    rumah = models.ForeignKey(
        Rumah,
        on_delete=models.CASCADE,
        related_name="foto_galeri",
    )
    foto = models.FileField(upload_to="rumah/galeri/")
    keterangan = models.CharField(max_length=100, blank=True)
    tanggal_dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Foto Galeri Rumah"
        verbose_name_plural = "Foto Galeri Rumah"
        ordering = ["id"]

    def __str__(self):
        return f"Foto {self.rumah.nama_rumah}"

class AturanPembiayaanRumah(models.Model):

    class Golongan(models.TextChoices):
        I = "I", "Golongan I"
        II = "II", "Golongan II"
        III = "III", "Golongan III"
        IV = "IV", "Golongan IV"

    golongan = models.CharField(
        max_length=3,
        choices=Golongan.choices,
        unique=True,
    )

    persentase_dp = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        verbose_name="Persentase DP",
    )

    tenor_bulan = models.PositiveSmallIntegerField(
        verbose_name="Tenor (Bulan)",
    )

    tanggal_jatuh_tempo = models.PositiveSmallIntegerField(
        default=25,
        verbose_name="Tanggal Jatuh Tempo",
    )

    tanggal_diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Aturan Pembiayaan Rumah"
        verbose_name_plural = "Aturan Pembiayaan Rumah"
        ordering = ["golongan"]

    def __str__(self):
        return f"Aturan Pembiayaan Golongan {self.golongan}"


class PemilihanRumah(models.Model):
    pegawai = models.OneToOneField(
        Pegawai,
        on_delete=models.PROTECT,
        related_name="pemilihan_rumah",
    )

    rumah = models.OneToOneField(
        Rumah,
        on_delete=models.PROTECT,
        related_name="pemilihan",
    )

    tanggal_pemilihan = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Pemilihan Rumah"
        verbose_name_plural = "Pemilihan Rumah"
        ordering = ["-tanggal_pemilihan"]

    def __str__(self):
        return f"{self.pegawai.nama_lengkap} - {self.rumah.nama_rumah}"


class RincianPembiayaanRumah(models.Model):
    class Status(models.TextChoices):
        AKTIF = "AKTIF", "Aktif"
        LUNAS = "LUNAS", "Lunas"

    pemilihan = models.OneToOneField(
        PemilihanRumah,
        on_delete=models.PROTECT,
        related_name="rincian_pembiayaan",
    )

    pegawai = models.OneToOneField(
        Pegawai,
        on_delete=models.PROTECT,
        related_name="rincian_pembiayaan_rumah",
    )

    harga_rumah = models.DecimalField(max_digits=15, decimal_places=2)
    persentase_dp = models.DecimalField(max_digits=5, decimal_places=2)
    uang_muka = models.DecimalField(max_digits=15, decimal_places=2)

    uang_muka_karyawan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Bagian DP Karyawan",
    )
    uang_muka_perusahaan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Bagian DP Perusahaan",
    )

    total_pembiayaan = models.DecimalField(max_digits=15, decimal_places=2)

    tenor_bulan = models.PositiveSmallIntegerField()
    cicilan_total_bulanan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
    )
    potongan_karyawan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
    )
    subsidi_perusahaan = models.DecimalField(
        max_digits=15,
        decimal_places=2,
    )

    jumlah_cicilan = models.PositiveSmallIntegerField()
    tanggal_mulai = models.DateField()
    tanggal_jatuh_tempo_pertama = models.DateField()

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.AKTIF,
    )

    tanggal_dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Rincian Pembiayaan Rumah"
        verbose_name_plural = "Rincian Pembiayaan Rumah"
        ordering = ["pegawai__nama_lengkap"]

    def __str__(self):
        return f"Pembiayaan {self.pegawai.nama_lengkap}"




class Notifikasi(models.Model):

    class Kategori(models.TextChoices):
        PEMBAYARAN_BELUM_LUNAS = (
            "PEMBAYARAN_BELUM_LUNAS",
            "Pembayaran Belum Lunas",
        )
        PEMBAYARAN_LUNAS = (
            "PEMBAYARAN_LUNAS",
            "Pembayaran Lunas",
        )
        PEMBAYARAN_DIBATALKAN = (
            "PEMBAYARAN_DIBATALKAN",
            "Pembayaran Dibatalkan",
        )
        PENGINGAT = "PENGINGAT", "Pengingat"
        PENGAJUAN_DIAJUKAN = "PENGAJUAN_DIAJUKAN", "Pengajuan Rumah Diajukan"
        PENGAJUAN_DITINJAU = "PENGAJUAN_DITINJAU", "Pengajuan Rumah Ditinjau"
        PENGAJUAN_DISETUJUI = "PENGAJUAN_DISETUJUI", "Pengajuan Rumah Disetujui"
        PENGAJUAN_DITOLAK = "PENGAJUAN_DITOLAK", "Pengajuan Rumah Ditolak"

    penerima = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="notifikasi",
        verbose_name="Penerima",
    )

    pembayaran = models.ForeignKey(
        PembayaranCicilan,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifikasi",
        verbose_name="Pembayaran Terkait",
    )

    pengajuan = models.ForeignKey(
        PengajuanRumahUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifikasi",
        verbose_name="Pengajuan Rumah Terkait",
    )

    kategori = models.CharField(
        max_length=30,
        choices=Kategori.choices,
        verbose_name="Kategori",
    )

    judul = models.CharField(
        max_length=200,
        verbose_name="Judul Notifikasi",
    )

    pesan = models.TextField(
        verbose_name="Isi Notifikasi",
    )

    sudah_dibaca = models.BooleanField(
        default=False,
        verbose_name="Sudah Dibaca",
    )

    tanggal_dibuat = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Notifikasi"
        verbose_name_plural = "Notifikasi"
        ordering = ["-tanggal_dibuat"]
        constraints = [
            models.UniqueConstraint(
                fields=["penerima", "pembayaran", "kategori"],
                name="unik_notifikasi_penerima_pembayaran_kategori",
            ),
            models.UniqueConstraint(
                fields=["penerima", "pengajuan", "kategori"],
                name="unik_notifikasi_penerima_pengajuan_kategori",
            ),
        ]

    def __str__(self):
        return f"{self.judul} - {self.penerima.username}"
