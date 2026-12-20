from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import (
    AturanPembiayaanRumah,
    CustomUser,
    Notifikasi,
    Pegawai,
    PengajuanRumahUser,
    PemilihanRumah,
    RincianPembiayaanRumah,
    Rumah,
)


class IntegrasiPemilihanRumahTest(TestCase):
    def setUp(self):
        self.pegawai = Pegawai.objects.create(
            id_karyawan="TEST001",
            nama_lengkap="Pegawai Pengujian",
            tanggal_masuk=date(date.today().year - 7, 1, 1),
            gaji=Decimal("6000000.00"),
            jenis_akun=Pegawai.JenisAkun.USER,
            status_aktif=True,
        )

        self.user = CustomUser.objects.create_user(
            email="testuser@example.com",
            username="TEST001",
            password="TestPassword123!",
            employee=self.pegawai,
        )

        self.client.force_login(self.user)

        self.aturan = AturanPembiayaanRumah.objects.create(
            golongan=self.pegawai.golongan,
            persentase_dp=Decimal("20.00"),
            tenor_bulan=120,
            tanggal_jatuh_tempo=25,
        )

        self.rumah = Rumah.objects.create(
            nama_rumah="Rumah Pengujian",
            tipe_rumah="Tipe 36",
            harga=Decimal("200000000.00"),
            foto=SimpleUploadedFile(
                "rumah-test.jpg",
                b"file-pengujian",
                content_type="image/jpeg",
            ),
            tersedia=True,
        )

    def url_detail(self, rumah=None):
        rumah = rumah or self.rumah
        return reverse(
            "detail_rumah_user",
            kwargs={"rumah_id": rumah.pk},
        )

    def konfirmasi(self, rumah=None):
        return self.client.post(
            self.url_detail(rumah),
            {"aksi": "konfirmasi_pemilihan"},
        )

    def buat_pengajuan(self, status, rumah_disetujui=None):
        return PengajuanRumahUser.objects.create(
            pegawai=self.pegawai,
            nama_rumah="Rumah Pengajuan",
            tipe_rumah="Tipe 45",
            nama_pemilik="Pemilik Pengujian",
            telepon_pemilik="081234567890",
            alamat="Alamat Pengujian",
            harga=Decimal("250000000.00"),
            foto=SimpleUploadedFile(
                "pengajuan-test.jpg",
                b"file-pengujian",
                content_type="image/jpeg",
            ),
            status=status,
            rumah_disetujui=rumah_disetujui,
        )

    def test_user_memenuhi_syarat_dapat_membuka_detail_rumah(self):
        response = self.client.get(self.url_detail())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["memenuhi_syarat"])
        self.assertTrue(response.context["boleh_memilih_rumah"])

    def test_pengajuan_menunggu_mengunci_pemilihan(self):
        self.buat_pengajuan(PengajuanRumahUser.Status.MENUNGGU)

        response = self.konfirmasi()

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            PemilihanRumah.objects.filter(
                pegawai=self.pegawai
            ).exists()
        )

    def test_pengajuan_ditinjau_mengunci_pemilihan(self):
        self.buat_pengajuan(PengajuanRumahUser.Status.DITINJAU)

        response = self.konfirmasi()

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            PemilihanRumah.objects.filter(
                pegawai=self.pegawai
            ).exists()
        )

    def test_pengajuan_disetujui_hanya_boleh_memilih_rumah_disetujui(self):
        rumah_disetujui = Rumah.objects.create(
            nama_rumah="Rumah Disetujui",
            tipe_rumah="Tipe 45",
            harga=Decimal("250000000.00"),
            foto=SimpleUploadedFile(
                "rumah-disetujui.jpg",
                b"file-pengujian",
                content_type="image/jpeg",
            ),
            tersedia=True,
            pengaju=self.pegawai,
        )

        self.buat_pengajuan(
            PengajuanRumahUser.Status.DISETUJUI,
            rumah_disetujui=rumah_disetujui,
        )

        response = self.konfirmasi(self.rumah)

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            PemilihanRumah.objects.filter(
                pegawai=self.pegawai
            ).exists()
        )

    def test_pengajuan_ditolak_tidak_mengunci_pemilihan(self):
        self.buat_pengajuan(PengajuanRumahUser.Status.DITOLAK)

        response = self.konfirmasi()

        self.assertRedirects(
            response,
            self.url_detail(),
            fetch_redirect_response=False,
        )

        pemilihan = PemilihanRumah.objects.get(
            pegawai=self.pegawai
        )
        rincian = RincianPembiayaanRumah.objects.get(
            pegawai=self.pegawai
        )

        self.assertEqual(pemilihan.rumah, self.rumah)
        self.assertEqual(
            rincian.harga_rumah,
            Decimal("200000000.00"),
        )
        self.assertEqual(
            rincian.uang_muka,
            Decimal("40000000.00"),
        )
        self.assertEqual(
            rincian.total_pembiayaan,
            Decimal("160000000.00"),
        )
        self.assertEqual(
            rincian.potongan_karyawan,
            Decimal("533333.33"),
        )
        self.assertFalse(
            Rumah.objects.get(pk=self.rumah.pk).tersedia
        )

    def test_rumah_tidak_tersedia_tidak_dapat_dipilih(self):
        self.rumah.tersedia = False
        self.rumah.save(update_fields=["tersedia"])

        response = self.konfirmasi()

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            PemilihanRumah.objects.filter(
                pegawai=self.pegawai
            ).exists()
        )


    def test_simulasi_pegawai_aktif_menggunakan_pembagian_40_60(self):
        response = self.client.get(self.url_detail())

        self.assertEqual(response.status_code, 200)

        simulasi = response.context["simulasi"]

        self.assertEqual(simulasi["persentase_karyawan"], 40)
        self.assertEqual(simulasi["persentase_perusahaan"], 60)
        self.assertEqual(
            simulasi["potongan_karyawan"],
            Decimal("533333.33"),
        )
        self.assertEqual(
            simulasi["subsidi_perusahaan"],
            Decimal("800000.00"),
        )

    def test_simulasi_pegawai_tidak_aktif_menggunakan_pembagian_100_0(self):
        self.pegawai.status_aktif = False
        self.pegawai.save(update_fields=["status_aktif"])

        response = self.client.get(self.url_detail())

        self.assertEqual(response.status_code, 200)

        simulasi = response.context["simulasi"]

        self.assertEqual(simulasi["persentase_karyawan"], 100)
        self.assertEqual(simulasi["persentase_perusahaan"], 0)
        self.assertEqual(
            simulasi["potongan_karyawan"],
            Decimal("1333333.33"),
        )
        self.assertEqual(
            simulasi["subsidi_perusahaan"],
            Decimal("0.00"),
        )

class IntegrasiPengajuanRumahAdminTest(TestCase):
    def setUp(self):
        self.pegawai = Pegawai.objects.create(
            id_karyawan="USRADMINTEST",
            nama_lengkap="Pegawai Pengaju Pengujian",
            tanggal_masuk=date(date.today().year - 7, 1, 1),
            gaji=Decimal("6000000.00"),
            jenis_akun=Pegawai.JenisAkun.USER,
            status_aktif=True,
        )

        self.user = CustomUser.objects.create_user(
            email="pengaju-admin-test@example.com",
            username="USRADMINTEST",
            password="TestPassword123!",
            employee=self.pegawai,
        )

        self.pegawai_admin = Pegawai.objects.create(
            id_karyawan="ADMINTEST001",
            nama_lengkap="ADMIN Pengujian",
            tanggal_masuk=date(date.today().year - 7, 1, 1),
            gaji=Decimal("8000000.00"),
            jenis_akun=Pegawai.JenisAkun.ADMIN,
            status_aktif=True,
        )

        self.admin = CustomUser.objects.create_user(
            email="admin-rumah-test@example.com",
            username="ADMINTEST001",
            password="TestPassword123!",
            employee=self.pegawai_admin,
        )

        self.client.force_login(self.admin)
        self.url_admin = reverse("kelola_rumah")

        self.pengajuan = self.buat_pengajuan()

    def buat_pengajuan(self):
        return PengajuanRumahUser.objects.create(
            pegawai=self.pegawai,
            nama_rumah="Rumah Pengajuan Integrasi",
            tipe_rumah="Tipe 45",
            deskripsi="Rumah untuk pengujian integrasi.",
            nama_pemilik="Pemilik Pengujian",
            telepon_pemilik="081234567890",
            alamat="Alamat Pengujian",
            harga=Decimal("250000000.00"),
            luas_tanah=Decimal("90.00"),
            luas_bangunan=Decimal("45.00"),
            jumlah_kamar_tidur=2,
            jumlah_kamar_mandi=1,
            fasilitas="Carport dan taman",
            foto=SimpleUploadedFile(
                "rumah-admin-test.jpg",
                b"file-pengujian-admin",
                content_type="image/jpeg",
            ),
            status=PengajuanRumahUser.Status.MENUNGGU,
        )

    def post_admin(self, aksi, **tambahan):
        data = {
            "aksi": aksi,
            "pengajuan_id": self.pengajuan.pk,
        }
        data.update(tambahan)
        return self.client.post(self.url_admin, data)

    def test_admin_dapat_memulai_peninjauan_pengajuan(self):
        response = self.post_admin("tinjau_pengajuan")

        self.assertEqual(response.status_code, 302)

        self.pengajuan.refresh_from_db()
        self.assertEqual(
            self.pengajuan.status,
            PengajuanRumahUser.Status.DITINJAU,
        )
        self.assertTrue(
            Notifikasi.objects.filter(
                penerima=self.user,
                pengajuan=self.pengajuan,
                kategori=Notifikasi.Kategori.PENGAJUAN_DITINJAU,
            ).exists()
        )

    def test_admin_dapat_menyetujui_pengajuan_dan_membuat_rumah(self):
        response = self.post_admin("setujui_pengajuan")

        self.assertEqual(response.status_code, 302)

        self.pengajuan.refresh_from_db()
        self.assertEqual(
            self.pengajuan.status,
            PengajuanRumahUser.Status.DISETUJUI,
        )
        self.assertIsNotNone(self.pengajuan.rumah_disetujui)

        rumah = self.pengajuan.rumah_disetujui
        self.assertEqual(rumah.pengaju, self.pegawai)
        self.assertEqual(rumah.nama_rumah, self.pengajuan.nama_rumah)
        self.assertEqual(rumah.harga, self.pengajuan.harga)
        self.assertTrue(rumah.tersedia)

        self.assertTrue(
            Notifikasi.objects.filter(
                penerima=self.user,
                pengajuan=self.pengajuan,
                kategori=Notifikasi.Kategori.PENGAJUAN_DISETUJUI,
            ).exists()
        )

    def test_admin_dapat_menolak_pengajuan_dengan_catatan(self):
        response = self.post_admin(
            "tolak_pengajuan",
            catatan_admin="Dokumen kepemilikan belum lengkap.",
        )

        self.assertEqual(response.status_code, 302)

        self.pengajuan.refresh_from_db()
        self.assertEqual(
            self.pengajuan.status,
            PengajuanRumahUser.Status.DITOLAK,
        )
        self.assertEqual(
            self.pengajuan.catatan_admin,
            "Dokumen kepemilikan belum lengkap.",
        )
        self.assertTrue(
            Notifikasi.objects.filter(
                penerima=self.user,
                pengajuan=self.pengajuan,
                kategori=Notifikasi.Kategori.PENGAJUAN_DITOLAK,
            ).exists()
        )

    def test_admin_tidak_dapat_menolak_tanpa_catatan(self):
        response = self.post_admin("tolak_pengajuan")

        self.assertEqual(response.status_code, 403)

        self.pengajuan.refresh_from_db()
        self.assertEqual(
            self.pengajuan.status,
            PengajuanRumahUser.Status.MENUNGGU,
        )

    def test_pengajuan_final_tidak_dapat_diproses_ulang(self):
        response = self.post_admin("setujui_pengajuan")
        self.assertEqual(response.status_code, 302)

        self.pengajuan.refresh_from_db()
        rumah_disetujui = self.pengajuan.rumah_disetujui

        response_ulang = self.post_admin("tinjau_pengajuan")

        self.assertEqual(response_ulang.status_code, 403)

        self.pengajuan.refresh_from_db()
        self.assertEqual(
            self.pengajuan.status,
            PengajuanRumahUser.Status.DISETUJUI,
        )
        self.assertEqual(
            self.pengajuan.rumah_disetujui,
            rumah_disetujui,
        )

from datetime import timedelta
from django.utils import timezone
from accounts.models import PembayaranCicilan, PembiayaanRumah


class IntegrasiPembayaranAdminTest(TestCase):
    def setUp(self):
        self.pegawai = Pegawai.objects.create(
            id_karyawan="BAYARTEST001",
            nama_lengkap="Pegawai Pembayaran Test",
            tanggal_masuk=date(date.today().year - 7, 1, 1),
            gaji=Decimal("6000000.00"),
            jenis_akun=Pegawai.JenisAkun.USER,
            status_aktif=True,
        )

        self.user = CustomUser.objects.create_user(
            email="pembayaran-user-test@example.com",
            username="BAYARTEST001",
            password="TestPassword123!",
            employee=self.pegawai,
        )

        self.pegawai_admin = Pegawai.objects.create(
            id_karyawan="BAYARADMIN001",
            nama_lengkap="ADMIN Pembayaran Test",
            tanggal_masuk=date(date.today().year - 7, 1, 1),
            gaji=Decimal("8000000.00"),
            jenis_akun=Pegawai.JenisAkun.ADMIN,
            status_aktif=True,
        )

        self.admin = CustomUser.objects.create_user(
            email="pembayaran-admin-test@example.com",
            username="BAYARADMIN001",
            password="TestPassword123!",
            employee=self.pegawai_admin,
        )

        self.pembiayaan = PembiayaanRumah.objects.create(
            pegawai=self.pegawai,
            harga_rumah=Decimal("120000.00"),
            uang_muka=Decimal("0.00"),
            tenor_bulan=3,
        )

        self.url_pembayaran = reverse("pembayaran_admin")
        self.client.force_login(self.admin)

    def buat_tagihan(self, periode, status):
        return PembayaranCicilan.objects.create(
            pegawai=self.pegawai,
            periode=periode,
            jumlah_bayar=Decimal("16000.00"),
            jumlah_subsidi_perusahaan=Decimal("24000.00"),
            status=status,
            tanggal_pembayaran=(
                timezone.localdate()
                if status == PembayaranCicilan.Status.LUNAS
                else None
            ),
        )

    def periode_bulan_lalu(self, jumlah):
        sekarang = timezone.localdate()
        indeks = sekarang.year * 12 + sekarang.month - 1 - jumlah
        return date(indeks // 12, indeks % 12 + 1, 1)

    def test_tagihan_dibatalkan_tampil_dan_tidak_dapat_dikonfirmasi(self):
        tagihan = self.buat_tagihan(
            self.periode_bulan_lalu(1),
            PembayaranCicilan.Status.DIBATALKAN,
        )

        response = self.client.post(
            self.url_pembayaran,
            {
                "aksi": "tandai_lunas",
                "pembayaran_id": tagihan.pk,
            },
            follow=True,
        )

        tagihan.refresh_from_db()

        self.assertEqual(
            tagihan.status,
            PembayaranCicilan.Status.DIBATALKAN,
        )
        self.assertContains(response, "Dibatalkan")

    def test_admin_membuka_pembayaran_membuat_tagihan_periode_berjalan(self):
        response = self.client.get(self.url_pembayaran)

        self.assertEqual(response.status_code, 200)

        periode = timezone.localdate().replace(day=1)
        tagihan = PembayaranCicilan.objects.filter(
            pegawai=self.pegawai,
            periode=periode,
        )

        self.assertEqual(tagihan.count(), 1)
        self.assertEqual(
            tagihan.first().status,
            PembayaranCicilan.Status.BELUM_LUNAS,
        )

    def test_membuka_halaman_berulang_tidak_membuat_tagihan_duplikat(self):
        self.client.get(self.url_pembayaran)
        self.client.get(self.url_pembayaran)

        periode = timezone.localdate().replace(day=1)

        self.assertEqual(
            PembayaranCicilan.objects.filter(
                pegawai=self.pegawai,
                periode=periode,
            ).count(),
            1,
        )

    def test_admin_dapat_mengonfirmasi_tagihan_menjadi_lunas(self):
        self.client.get(self.url_pembayaran)

        periode = timezone.localdate().replace(day=1)
        tagihan = PembayaranCicilan.objects.get(
            pegawai=self.pegawai,
            periode=periode,
        )

        response = self.client.post(
            self.url_pembayaran,
            {
                "aksi": "tandai_lunas",
                "pembayaran_id": tagihan.pk,
            },
        )

        self.assertEqual(response.status_code, 302)

        tagihan.refresh_from_db()
        self.assertEqual(
            tagihan.status,
            PembayaranCicilan.Status.LUNAS,
        )
        self.assertEqual(
            tagihan.tanggal_pembayaran,
            timezone.localdate(),
        )

    def test_konfirmasi_berulang_tidak_membuat_notifikasi_lunas_duplikat(self):
        self.client.get(self.url_pembayaran)

        periode = timezone.localdate().replace(day=1)
        tagihan = PembayaranCicilan.objects.get(
            pegawai=self.pegawai,
            periode=periode,
        )

        data = {
            "aksi": "tandai_lunas",
            "pembayaran_id": tagihan.pk,
        }

        self.client.post(self.url_pembayaran, data)
        self.client.post(self.url_pembayaran, data)

        for penerima in [self.user, self.admin]:
            self.assertEqual(
                Notifikasi.objects.filter(
                    penerima=penerima,
                    pembayaran=tagihan,
                    kategori=Notifikasi.Kategori.PEMBAYARAN_LUNAS,
                ).count(),
                1,
            )

    def test_notifikasi_tagihan_belum_lunas_diterima_user_dan_admin(self):
        self.client.get(self.url_pembayaran)

        periode = timezone.localdate().replace(day=1)
        tagihan = PembayaranCicilan.objects.get(
            pegawai=self.pegawai,
            periode=periode,
        )

        for penerima in [self.user, self.admin]:
            self.assertTrue(
                Notifikasi.objects.filter(
                    penerima=penerima,
                    pembayaran=tagihan,
                    kategori=Notifikasi.Kategori.PEMBAYARAN_BELUM_LUNAS,
                ).exists()
            )

    def test_beberapa_tunggakan_dibatasi_sesuai_sisa_pembiayaan(self):
        waktu_lama = timezone.now() - timedelta(days=130)

        PembiayaanRumah.objects.filter(pk=self.pembiayaan.pk).update(
            tanggal_dibuat=waktu_lama,
        )

        self.pembiayaan.refresh_from_db()
        periode_sekarang = timezone.localdate().replace(day=1)

        # Dua periode sudah lunas.
        self.buat_tagihan(
            self.periode_bulan_lalu(4),
            PembayaranCicilan.Status.LUNAS,
        )
        self.buat_tagihan(
            self.periode_bulan_lalu(3),
            PembayaranCicilan.Status.LUNAS,
        )

        # Dua periode tertunggak.
        periode_tunggakan_tertua = self.periode_bulan_lalu(2)
        periode_tunggakan_berikutnya = self.periode_bulan_lalu(1)

        self.buat_tagihan(
            periode_tunggakan_tertua,
            PembayaranCicilan.Status.BELUM_LUNAS,
        )
        self.buat_tagihan(
            periode_tunggakan_berikutnya,
            PembayaranCicilan.Status.BELUM_LUNAS,
        )

        response = self.client.get(self.url_pembayaran)
        self.assertEqual(response.status_code, 200)

        tagihan_aktif = PembayaranCicilan.objects.filter(
            pegawai=self.pegawai,
            periode__lte=periode_sekarang,
            status=PembayaranCicilan.Status.BELUM_LUNAS,
        )

        tagihan_dibatalkan = PembayaranCicilan.objects.filter(
            pegawai=self.pegawai,
            periode__lte=periode_sekarang,
            status="DIBATALKAN",
        )

        total_tunggakan = sum(
            (item.total_cicilan for item in tagihan_aktif),
            Decimal("0.00"),
        )

        total_dibayar = sum(
            (
                item.total_cicilan
                for item in PembayaranCicilan.objects.filter(
                    pegawai=self.pegawai,
                    status=PembayaranCicilan.Status.LUNAS,
                )
            ),
            Decimal("0.00"),
        )

        sisa_pembiayaan = (
            self.pembiayaan.total_pembiayaan - total_dibayar
        )

        # Hanya tunggakan tertua yang tetap menjadi kewajiban.
        self.assertEqual(tagihan_aktif.count(), 1)
        self.assertEqual(
            tagihan_aktif.get().periode,
            periode_tunggakan_tertua,
        )
        self.assertEqual(total_tunggakan, Decimal("40000.00"))
        self.assertEqual(sisa_pembiayaan, Decimal("40000.00"))
        self.assertLessEqual(total_tunggakan, sisa_pembiayaan)

        # Tagihan berlebih tetap tersimpan sebagai riwayat nol rupiah.
        self.assertEqual(tagihan_dibatalkan.count(), 2)
        self.assertEqual(
            tagihan_dibatalkan.filter(
                jumlah_bayar=Decimal("0.00"),
                jumlah_subsidi_perusahaan=Decimal("0.00"),
            ).count(),
            2,
        )

        self.assertTrue(
            tagihan_dibatalkan.filter(
                periode=periode_tunggakan_berikutnya,
            ).exists()
        )
        self.assertTrue(
            tagihan_dibatalkan.filter(
                periode=periode_sekarang,
            ).exists()
        )
