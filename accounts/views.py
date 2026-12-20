
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from calendar import monthrange
from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from .forms import RegistrationForm, UserRekeningForm, PembiayaanRumahForm, RumahForm, AturanPembiayaanRumahForm, PengajuanRumahUserForm
from .models import Pegawai, CustomUser, PembayaranCicilan, PembiayaanRumah, Rumah, FotoGaleriRumah, AturanPembiayaanRumah, PemilihanRumah, RincianPembiayaanRumah, Notifikasi, PengajuanRumahUser
from django.db.models.functions import Lower



def tanggal_jatuh_tempo_valid(tahun, bulan, hari):
    """
    Menghasilkan tanggal jatuh tempo yang valid.
    Jika hari tidak tersedia pada bulan tersebut,
    gunakan hari terakhir bulan itu.
    """
    hari_valid = min(hari, monthrange(tahun, bulan)[1])
    return date(tahun, bulan, hari_valid)


def ringkasan_pembiayaan_pegawai(pegawai):
    """
    Mengambil nominal cicilan dari pembiayaan aktif pegawai.
    Pembagian mengikuti status aktif pegawai.
    """
    rincian = getattr(
        pegawai,
        "rincian_pembiayaan_rumah",
        None,
    )

    pembiayaan = getattr(
        pegawai,
        "pembiayaan_rumah",
        None,
    )

    cicilan = None

    if (
        rincian
        and rincian.status == RincianPembiayaanRumah.Status.AKTIF
    ):
        cicilan = rincian.cicilan_total_bulanan

    elif (
        pembiayaan
        and pembiayaan.status == PembiayaanRumah.Status.AKTIF
    ):
        cicilan = pembiayaan.cicilan_bulanan

    if cicilan is None:
        return {
            "cicilan_bulanan": None,
            "potongan_karyawan": Decimal("0.00"),
            "subsidi_perusahaan": Decimal("0.00"),
        }

    cicilan = Decimal(cicilan).quantize(Decimal("0.01"))

    if pegawai.status_aktif:
        potongan = (
            cicilan * Decimal("0.40")
        ).quantize(Decimal("0.01"))

        subsidi = (
            cicilan * Decimal("0.60")
        ).quantize(Decimal("0.01"))
    else:
        potongan = cicilan
        subsidi = Decimal("0.00")

    return {
        "cicilan_bulanan": cicilan,
        "potongan_karyawan": potongan,
        "subsidi_perusahaan": subsidi,
    }


def buat_notifikasi_pembayaran(pembayaran, kategori):
    pegawai = pembayaran.pegawai
    periode = pembayaran.periode.strftime("%B %Y")

    nominal_karyawan = f"Rp {format(pembayaran.jumlah_bayar, ',.0f').replace(',', '.')}"
    nominal_perusahaan = f"Rp {format(pembayaran.jumlah_subsidi_perusahaan, ',.0f').replace(',', '.')}"
    nominal_total = f"Rp {format(pembayaran.total_cicilan, ',.0f').replace(',', '.')}"

    if kategori == Notifikasi.Kategori.PEMBAYARAN_LUNAS:
        judul = "Pembayaran Telah Lunas"
        pesan_user = (
            f"Pembayaran periode {periode} telah tercatat lunas. "
            f"Bagian Anda: {nominal_karyawan}; subsidi perusahaan: "
            f"{nominal_perusahaan}; total cicilan: {nominal_total}."
        )
        pesan_admin = (
            f"Pembayaran {pegawai.nama_lengkap} untuk periode {periode} "
            f"telah tercatat lunas. Bagian karyawan: {nominal_karyawan}; "
            f"subsidi perusahaan: {nominal_perusahaan}; "
            f"total cicilan: {nominal_total}."
        )
    elif kategori == Notifikasi.Kategori.PEMBAYARAN_DIBATALKAN:
        judul = "Tagihan Dibatalkan"
        pesan_user = (
            f"Tagihan periode {periode} dibatalkan karena kewajiban "
            "pembiayaan telah tercukupi. Anda tidak perlu membayar tagihan ini."
        )
        pesan_admin = (
            f"Tagihan {pegawai.nama_lengkap} untuk periode {periode} "
            "dibatalkan karena sisa kewajiban pembiayaan telah tercukupi."
        )
    else:
        judul = "Pembayaran Belum Lunas"
        pesan_user = (
            f"Pembayaran periode {periode} belum tercatat lunas. "
            f"Bagian Anda: {nominal_karyawan}; subsidi perusahaan: "
            f"{nominal_perusahaan}; total cicilan: {nominal_total}."
        )
        pesan_admin = (
            f"Pembayaran {pegawai.nama_lengkap} untuk periode {periode} "
            f"belum tercatat lunas. Bagian karyawan: {nominal_karyawan}; "
            f"subsidi perusahaan: {nominal_perusahaan}; "
            f"total cicilan: {nominal_total}."
        )

    def simpan_notifikasi(penerima, pesan):
        if kategori == Notifikasi.Kategori.PEMBAYARAN_DIBATALKAN:
            Notifikasi.objects.filter(
                penerima=penerima,
                pembayaran=pembayaran,
                kategori=Notifikasi.Kategori.PEMBAYARAN_BELUM_LUNAS,
            ).delete()

        Notifikasi.objects.get_or_create(
            penerima=penerima,
            pembayaran=pembayaran,
            kategori=kategori,
            defaults={"judul": judul, "pesan": pesan},
        )

    if pegawai.jenis_akun == Pegawai.JenisAkun.USER:
        akun_user = CustomUser.objects.filter(
            employee=pegawai,
            is_active=True,
        ).first()
        if akun_user:
            simpan_notifikasi(akun_user, pesan_user)

    akun_admin = CustomUser.objects.filter(
        employee__jenis_akun=Pegawai.JenisAkun.ADMIN,
        is_active=True,
    )
    for admin in akun_admin:
        simpan_notifikasi(admin, pesan_admin)


def register_view(request):
    if request.method == "POST":
        form = RegistrationForm(request.POST)

        if form.is_valid():
            form.save()
            return redirect("login")
    else:
        form = RegistrationForm()

    return render(
        request,
        "registration/register.html",
        {"form": form},
    )


@login_required
def dashboard_redirect(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun ini belum terhubung dengan data karyawan."
        )

    if request.user.jenis_akun == Pegawai.JenisAkun.ADMIN:
        return redirect("admin_dashboard")

    if request.user.jenis_akun == Pegawai.JenisAkun.USER:
        return redirect("/user-dashboard/")

    return HttpResponseForbidden("Jenis akun tidak dikenali.")


@login_required
def superuser_dashboard(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "Halaman ini khusus Superuser."
        )

    total_pegawai = Pegawai.objects.count()

    total_user = Pegawai.objects.filter(
        jenis_akun=Pegawai.JenisAkun.USER
    ).count()

    total_admin = Pegawai.objects.filter(
        jenis_akun=Pegawai.JenisAkun.ADMIN
    ).count()

    pegawai_aktif = Pegawai.objects.filter(
        status_aktif=True
    ).count()

    pegawai_nonaktif = Pegawai.objects.filter(
        status_aktif=False
    ).count()

    total_akun = CustomUser.objects.count()

    context = {
        "total_pegawai": total_pegawai,
        "total_user": total_user,
        "total_admin": total_admin,
        "pegawai_aktif": pegawai_aktif,
        "pegawai_nonaktif": pegawai_nonaktif,
        "total_akun": total_akun,
        "tahun_sekarang": timezone.now().year,
        "chart_role_labels": ["USER", "ADMIN"],
        "chart_role_values": [total_user, total_admin],
        "chart_status_labels": ["Aktif", "Tidak Aktif"],
        "chart_status_values": [
            pegawai_aktif,
            pegawai_nonaktif,
        ],
    }

    return render(
        request,
        "superuser/dashboard.html",
        context,
    )






@login_required
def user_dashboard(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Halaman ini khusus akun USER."
        )

    pegawai = request.user.employee
    ringkasan_pembiayaan = ringkasan_pembiayaan_pegawai(pegawai)
    tanggal_sekarang = timezone.localdate()
    periode_sekarang = tanggal_sekarang.replace(day=1)

    pembayaran_bulan_ini = PembayaranCicilan.objects.filter(
        pegawai=pegawai,
        periode=periode_sekarang,
    ).first()

    total_pembayaran = PembayaranCicilan.objects.filter(
        pegawai=pegawai,
    ).count()

    total_pembayaran_lunas = PembayaranCicilan.objects.filter(
        pegawai=pegawai,
        status=PembayaranCicilan.Status.LUNAS,
    ).count()

    pembayaran_terakhir = PembayaranCicilan.objects.filter(
        pegawai=pegawai,
        status=PembayaranCicilan.Status.LUNAS,
    ).order_by("-tanggal_pembayaran", "-periode").first()

    # Hitung progres hanya dari pembiayaan yang aktif atau sudah lunas.
    pembiayaan_progres = None
    tanggal_mulai_progres = None
    tenor_progres = 0

    rincian_progres = getattr(
        pegawai,
        "rincian_pembiayaan_rumah",
        None,
    )
    pembiayaan_manual_progres = getattr(
        pegawai,
        "pembiayaan_rumah",
        None,
    )

    if (
        rincian_progres
        and rincian_progres.status in (
            RincianPembiayaanRumah.Status.AKTIF,
            RincianPembiayaanRumah.Status.LUNAS,
        )
    ):
        pembiayaan_progres = rincian_progres
        tanggal_mulai_progres = (
            rincian_progres.tanggal_jatuh_tempo_pertama.replace(day=1)
        )
        tenor_progres = rincian_progres.tenor_bulan

    elif (
        pembiayaan_manual_progres
        and pembiayaan_manual_progres.status in (
            PembiayaanRumah.Status.AKTIF,
            PembiayaanRumah.Status.LUNAS,
        )
    ):
        pembiayaan_progres = pembiayaan_manual_progres
        tanggal_mulai_progres = (
            pembiayaan_manual_progres.tanggal_dibuat.date().replace(day=1)
        )
        tenor_progres = pembiayaan_manual_progres.tenor_bulan

    jumlah_cicilan_lunas = 0
    sisa_cicilan = 0
    persentase_pelunasan = 0
    panjang_diagram_lunas = 0

    if pembiayaan_progres and tenor_progres > 0:
        jumlah_cicilan_lunas = PembayaranCicilan.objects.filter(
            pegawai=pegawai,
            periode__gte=tanggal_mulai_progres,
            periode__lte=periode_sekarang,
            status=PembayaranCicilan.Status.LUNAS,
        ).count()

        jumlah_cicilan_lunas = min(
            jumlah_cicilan_lunas,
            tenor_progres,
        )
        sisa_cicilan = max(
            tenor_progres - jumlah_cicilan_lunas,
            0,
        )
        persentase_pelunasan = round(
            jumlah_cicilan_lunas / tenor_progres * 100,
            1,
        )
        panjang_diagram_lunas = round(
            289.03 * persentase_pelunasan / 100,
            2,
        )

    ada_pembiayaan = (
        pembiayaan_progres is not None
        and tenor_progres > 0
    )

    context = {
        "pegawai": pegawai,
        "ringkasan_pembiayaan": ringkasan_pembiayaan,
        "ada_pembiayaan": ada_pembiayaan,
        "tenor_progres": tenor_progres,
        "jumlah_cicilan_lunas": jumlah_cicilan_lunas,
        "sisa_cicilan": sisa_cicilan,
        "persentase_pelunasan": persentase_pelunasan,
        "panjang_diagram_lunas": panjang_diagram_lunas,
        "tanggal_sekarang": tanggal_sekarang,
        "periode_sekarang": periode_sekarang,
        "pembayaran_bulan_ini": pembayaran_bulan_ini,
        "total_pembayaran": total_pembayaran,
        "total_pembayaran_lunas": total_pembayaran_lunas,
        "pembayaran_terakhir": pembayaran_terakhir,
    }

    return render(
        request,
        "user/dashboard.html",
        context,
    )

@login_required
def user_history(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Halaman ini khusus akun USER."
        )

    from django.db.models import Sum

    pegawai = request.user.employee

    # Ambil hanya riwayat pembayaran milik USER yang sedang login.
    semua_pembayaran = PembayaranCicilan.objects.filter(
        pegawai=pegawai
    ).order_by("-periode", "-tanggal_dibuat")

    # Ringkasan dihitung dari seluruh riwayat, bukan hasil filter.
    total_transaksi = semua_pembayaran.count()

    total_lunas = semua_pembayaran.filter(
        status=PembayaranCicilan.Status.LUNAS
    ).count()

    total_nominal_lunas = semua_pembayaran.filter(
        status=PembayaranCicilan.Status.LUNAS
    ).aggregate(total=Sum("jumlah_bayar"))["total"] or 0

    # Filter status pembayaran.
    status_filter = request.GET.get("status", "")

    pembayaran = semua_pembayaran

    status_valid = [
        PembayaranCicilan.Status.LUNAS,
        PembayaranCicilan.Status.BELUM_LUNAS,
    ]

    if status_filter in status_valid:
        pembayaran = pembayaran.filter(status=status_filter)
    else:
        status_filter = ""

    context = {
        "pegawai": pegawai,
        "pembayaran": pembayaran,
        "status_filter": status_filter,
        "total_transaksi": total_transaksi,
        "total_lunas": total_lunas,
        "total_nominal_lunas": total_nominal_lunas,
    }

    return render(
        request,
        "user/history.html",
        context,
    )


@login_required
def download_laporan_pencicilan(request):
    """
    Mengunduh laporan cicilan Excel milik USER yang sedang login.
    Data pembayaran tidak diubah.
    """
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    pegawai = getattr(request.user, "employee", None)

    if not pegawai:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Unduhan laporan ini khusus akun USER."
        )

    # Ambil semua periode milik pengguna, termasuk yang belum lunas.
    # Catatan yang dibatalkan tidak dimasukkan.
    daftar_pembayaran = list(
        PembayaranCicilan.objects.filter(
            pegawai=pegawai,
        ).exclude(
            status=PembayaranCicilan.Status.DIBATALKAN,
        ).order_by(
            "periode", "pk",
        )
    )

    # Ambil tenor dan nominal cicilan dari jenis pembiayaan yang tersedia.
    rincian = getattr(
        pegawai,
        "rincian_pembiayaan_rumah",
        None,
    )
    pembiayaan_lama = getattr(
        pegawai,
        "pembiayaan_rumah",
        None,
    )

    if rincian:
        total_tenor = int(
            rincian.jumlah_cicilan or rincian.tenor_bulan or 0
        )
        nominal_cicilan = rincian.cicilan_total_bulanan

    elif pembiayaan_lama:
        total_tenor = int(pembiayaan_lama.tenor_bulan or 0)
        nominal_cicilan = pembiayaan_lama.cicilan_bulanan

    else:
        # Fallback jika pegawai belum memiliki data pembiayaan.
        total_tenor = len(daftar_pembayaran)
        nominal_cicilan = (
            daftar_pembayaran[0].total_cicilan
            if daftar_pembayaran else Decimal("0.00")
        )

    total_tenor = max(total_tenor, len(daftar_pembayaran))

    # Membuat workbook.
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Laporan Pencicilan"

    sheet.merge_cells("A1:E1")
    sheet["A1"] = "LAPORAN RIWAYAT PENCICILAN"
    sheet["A1"].font = Font(
        bold=True,
        size=15,
        color="FFFFFF",
    )
    sheet["A1"].fill = PatternFill(
        "solid",
        fgColor="12372B",
    )
    sheet["A1"].alignment = Alignment(
        horizontal="center",
        vertical="center",
    )
    sheet.row_dimensions[1].height = 28

    sheet["A2"] = "Nama Karyawan"
    sheet["B2"] = pegawai.nama_lengkap
    sheet["D2"] = "ID Karyawan"
    sheet["E2"] = pegawai.id_karyawan

    headers = [
        "Tanggal Pembayaran",
        "Cicilan Ke-",
        "Sisa Cicilan",
        "Jumlah Cicilan",
        "Total Cicilan",
    ]

    header_row = 4
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F5C46")
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

    akumulasi = Decimal("0.00")

    for nomor, item in enumerate(daftar_pembayaran, start=1):
        if item.status == PembayaranCicilan.Status.LUNAS:
            akumulasi += item.total_cicilan

        sisa = max(total_tenor - nomor, 0)

        row = header_row + nomor

        sheet.cell(
            row=row,
            column=1,
            value=item.tanggal_pembayaran,
        )
        sheet.cell(row=row, column=2, value=nomor)
        sheet.cell(row=row, column=3, value=sisa)
        sheet.cell(row=row, column=4, value=nominal_cicilan)
        sheet.cell(row=row, column=5, value=akumulasi)

        sheet.cell(row=row, column=1).number_format = "DD-MM-YYYY"

        for col in (4, 5):
            sheet.cell(
                row=row,
                column=col,
            ).number_format = '"Rp" #,##0.00'

    # Format tampilan Excel.
    widths = {
        "A": 23,
        "B": 16,
        "C": 17,
        "D": 23,
        "E": 23,
    }

    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    sheet.freeze_panes = "A5"
    sheet.auto_filter.ref = (
        f"A4:E{header_row + len(daftar_pembayaran)}"
    )

    for row in sheet.iter_rows(
        min_row=header_row + 1,
        max_row=header_row + len(daftar_pembayaran),
        min_col=1,
        max_col=5,
    ):
        for cell in row:
            cell.alignment = Alignment(
                vertical="center",
                horizontal="center" if cell.column in (1, 2, 3) else "right",
            )

    # Siapkan respons unduhan.
    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    filename = (
        f"laporan_pencicilan_{pegawai.id_karyawan}_"
        f"{timezone.localdate():%Y%m%d}.xlsx"
    )

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = (
        f'attachment; filename="{filename}"'
    )

    return response

@login_required
def admin_dashboard(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.ADMIN:
        return HttpResponseForbidden("Halaman ini khusus ADMIN.")

    tanggal_sekarang = timezone.localdate()
    batas_tahun = tanggal_sekarang.year - 5

    try:
        batas_tanggal = tanggal_sekarang.replace(year=batas_tahun)
    except ValueError:
        batas_tanggal = tanggal_sekarang.replace(
            year=batas_tahun,
            day=28,
        )

    daftar_pegawai = Pegawai.objects.filter(
        Q(tanggal_masuk__lte=batas_tanggal)
        | Q(
            tanggal_masuk__isnull=True,
            tahun_masuk__lte=batas_tahun,
        ),
        status_aktif=True,
        jenis_akun=Pegawai.JenisAkun.USER,
    ).select_related(
        "pemilihan_rumah__rumah",
        "rincian_pembiayaan_rumah",
    ).order_by("id_karyawan")

    total_pegawai = daftar_pegawai.count()

    jumlah_sudah_memilih = PemilihanRumah.objects.filter(
        pegawai__in=daftar_pegawai
    ).count()

    jumlah_belum_memilih = max(
        total_pegawai - jumlah_sudah_memilih,
        0,
    )

    periode_sekarang = tanggal_sekarang.replace(day=1)
    daftar_periode = []

    for offset in range(11, -1, -1):
        indeks_bulan = (
            periode_sekarang.year * 12
            + periode_sekarang.month - 1
            - offset
        )
        tahun, bulan = divmod(indeks_bulan, 12)
        bulan += 1
        daftar_periode.append(date(tahun, bulan, 1))

    pembayaran_bulanan = (
        PembayaranCicilan.objects.filter(
            pegawai__in=daftar_pegawai,
            status=PembayaranCicilan.Status.LUNAS,
            periode__gte=daftar_periode[0],
            periode__lte=periode_sekarang,
        )
        .values("periode")
        .annotate(total=Count("pegawai", distinct=True))
    )

    data_bulanan = {
        item["periode"]: item["total"]
        for item in pembayaran_bulanan
    }

    chart_bulanan_labels = [
        periode.strftime("%m/%Y")
        for periode in daftar_periode
    ]

    chart_bulanan_values = [
        data_bulanan.get(periode, 0)
        for periode in daftar_periode
    ]

    tagihan_bulan_ini = PembayaranCicilan.objects.filter(
        pegawai__in=daftar_pegawai,
        periode=periode_sekarang,
    )

    ringkasan_pembayaran = tagihan_bulan_ini.aggregate(
        total=Count("pk"),
        lunas=Count(
            "pk",
            filter=Q(status=PembayaranCicilan.Status.LUNAS),
        ),
        belum_lunas=Count(
            "pk",
            filter=Q(status=PembayaranCicilan.Status.BELUM_LUNAS),
        ),
    )

    total_tagihan_bulan_ini = ringkasan_pembayaran["total"]
    pembayaran_lunas = ringkasan_pembayaran["lunas"]
    pembayaran_belum_lunas = ringkasan_pembayaran["belum_lunas"]

    kata_kunci = request.GET.get("q", "").strip()
    daftar_pegawai_tampil = daftar_pegawai

    if kata_kunci:
        daftar_pegawai_tampil = daftar_pegawai.filter(
            Q(id_karyawan__icontains=kata_kunci)
            | Q(nama_lengkap__icontains=kata_kunci)
        )

    tagihan_bulan_ini_ids = set(
        tagihan_bulan_ini.values_list("pegawai_id", flat=True)
    )

    pegawai_lunas_ids = set(
        tagihan_bulan_ini.filter(
            status=PembayaranCicilan.Status.LUNAS,
        ).values_list("pegawai_id", flat=True)
    )

    for pegawai in daftar_pegawai_tampil:
        if pegawai.pk not in tagihan_bulan_ini_ids:
            pegawai.status_filter = "TIDAK_ADA_TAGIHAN"
        elif pegawai.pk in pegawai_lunas_ids:
            pegawai.status_filter = "SUDAH_LUNAS"
        else:
            pegawai.status_filter = "BELUM_LUNAS"

        pemilihan = getattr(pegawai, "pemilihan_rumah", None)
        rincian = getattr(
            pegawai,
            "rincian_pembiayaan_rumah",
            None,
        )

        pegawai.rumah_dipilih = (
            pemilihan.rumah if pemilihan else None
        )

        pegawai.nama_rumah_dipilih = (
            pemilihan.rumah.nama_rumah
            if pemilihan else "Belum memilih rumah"
        )

        ringkasan = ringkasan_pembiayaan_pegawai(pegawai)

        pegawai.cicilan_bulanan_dashboard = (
            ringkasan["cicilan_bulanan"]
        )
        pegawai.potongan_karyawan_dashboard = (
            ringkasan["potongan_karyawan"]
        )
        pegawai.subsidi_perusahaan_dashboard = (
            ringkasan["subsidi_perusahaan"]
        )

        # Pertahankan nominal pembiayaan yang sudah berstatus LUNAS.
        if pegawai.cicilan_bulanan_dashboard is None:
            if (
                rincian
                and rincian.status == RincianPembiayaanRumah.Status.LUNAS
            ):
                pegawai.cicilan_bulanan_dashboard = (
                    rincian.cicilan_total_bulanan
                )
                pegawai.potongan_karyawan_dashboard = (
                    rincian.potongan_karyawan
                )
                pegawai.subsidi_perusahaan_dashboard = (
                    rincian.subsidi_perusahaan
                )
            else:
                pembiayaan_manual = getattr(
                    pegawai,
                    "pembiayaan_rumah",
                    None,
                )

                if (
                    pembiayaan_manual
                    and pembiayaan_manual.status == PembiayaanRumah.Status.LUNAS
                ):
                    pegawai.cicilan_bulanan_dashboard = (
                        pembiayaan_manual.cicilan_bulanan
                    )
                    pegawai.potongan_karyawan_dashboard = (
                        pembiayaan_manual.potongan_karyawan
                    )
                    pegawai.subsidi_perusahaan_dashboard = (
                        pembiayaan_manual.subsidi_perusahaan
                    )

        pegawai.nomor_telepon_dashboard = getattr(
            pegawai,
            "nomor_telepon",
            "",
        )

    context = {
        "total_pegawai": total_pegawai,
        "total_pegawai_memenuhi_syarat": total_pegawai,
        "jumlah_sudah_memilih": jumlah_sudah_memilih,
        "jumlah_belum_memilih": jumlah_belum_memilih,
        "kata_kunci": kata_kunci,
        "daftar_pegawai": daftar_pegawai_tampil,
        "jumlah_pegawai": daftar_pegawai_tampil.count(),
        "tahun_sekarang": tanggal_sekarang.year,
        "chart_bulanan_labels": chart_bulanan_labels,
        "chart_bulanan_values": chart_bulanan_values,
        "total_tagihan_bulan_ini": total_tagihan_bulan_ini,
        "pembayaran_lunas_bulan_ini": pembayaran_lunas,
        "pembayaran_belum_lunas_bulan_ini": pembayaran_belum_lunas,
    }

    return render(
        request,
        "admin/dashboard.html",
        context,
    )

@login_required
def data_karyawan(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.ADMIN:
        return HttpResponseForbidden("Halaman ini khusus ADMIN.")

    tanggal_sekarang = timezone.localdate()
    batas_tahun = tanggal_sekarang.year - 5

    try:
        batas_tanggal = tanggal_sekarang.replace(
            year=batas_tahun
        )
    except ValueError:
        batas_tanggal = tanggal_sekarang.replace(
            year=batas_tahun,
            day=28,
        )

    pegawai_memenuhi_syarat = Pegawai.objects.filter(
        Q(tanggal_masuk__lte=batas_tanggal)
        | Q(
            tanggal_masuk__isnull=True,
            tahun_masuk__lte=batas_tahun,
        ),
        status_aktif=True,
        jenis_akun=Pegawai.JenisAkun.USER,
    )

    kata_kunci = request.GET.get("q", "").strip()

    daftar_pegawai = pegawai_memenuhi_syarat

    if kata_kunci:
        daftar_pegawai = daftar_pegawai.filter(
            Q(id_karyawan__icontains=kata_kunci)
            | Q(nama_lengkap__icontains=kata_kunci)
        )

    daftar_pegawai = daftar_pegawai.order_by("id_karyawan")

    periode_sekarang = tanggal_sekarang.replace(day=1)

    pegawai_lunas_ids = set(
        PembayaranCicilan.objects.filter(
            pegawai__in=pegawai_memenuhi_syarat,
            periode=periode_sekarang,
            status=PembayaranCicilan.Status.LUNAS,
        ).values_list("pegawai_id", flat=True)
    )

    for pegawai in daftar_pegawai:
        pegawai.status_filter = (
            "SUDAH_LUNAS"
            if pegawai.pk in pegawai_lunas_ids
            else "BELUM_LUNAS"
        )

    for pegawai in daftar_pegawai:
        pegawai.ringkasan_pembiayaan = ringkasan_pembiayaan_pegawai(pegawai)

    context = {
        "daftar_pegawai": daftar_pegawai,
        "jumlah_pegawai": daftar_pegawai.count(),
        "total_pegawai": pegawai_memenuhi_syarat.count(),
        "tahun_sekarang": tanggal_sekarang.year,
        "kata_kunci": kata_kunci,
    }

    return render(
        request,
        "admin/data_karyawan.html",
        context,
    )


@login_required
def pembiayaan_rumah(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    if request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN:
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    tanggal_sekarang = timezone.localdate()
    batas_tahun = tanggal_sekarang.year - 5

    try:
        batas_tanggal = tanggal_sekarang.replace(year=batas_tahun)
    except ValueError:
        batas_tanggal = tanggal_sekarang.replace(
            year=batas_tahun,
            day=28,
        )

    pegawai_eligible = Pegawai.objects.filter(
        Q(tanggal_masuk__lte=batas_tanggal)
        | Q(
            tanggal_masuk__isnull=True,
            tahun_masuk__lte=batas_tahun,
        ),
        status_aktif=True,
        jenis_akun=Pegawai.JenisAkun.USER,
        pembiayaan_rumah__isnull=True,
    ).exclude(
        pk__in=RincianPembiayaanRumah.objects.values("pegawai_id")
    ).exclude(
        pk__in=PemilihanRumah.objects.values("pegawai_id")
    ).order_by("nama_lengkap")

    if request.method == "POST":
        form = PembiayaanRumahForm(
            request.POST,
            pegawai_queryset=pegawai_eligible,
        )

        if form.is_valid():
            with transaction.atomic():
                pegawai_terkunci = Pegawai.objects.select_for_update().get(
                    pk=form.cleaned_data["pegawai"].pk
                )

                if not pegawai_terkunci.memenuhi_syarat_perumahan:
                    form.add_error(
                        "pegawai",
                        "Pegawai tidak lagi memenuhi syarat pembiayaan.",
                    )
                elif PembiayaanRumah.objects.filter(
                    pegawai=pegawai_terkunci
                ).exists():
                    form.add_error(
                        "pegawai",
                        "Pegawai sudah memiliki pembiayaan manual.",
                    )
                elif (
                    RincianPembiayaanRumah.objects.filter(
                        pegawai=pegawai_terkunci
                    ).exists()
                    or PemilihanRumah.objects.filter(
                        pegawai=pegawai_terkunci
                    ).exists()
                ):
                    form.add_error(
                        "pegawai",
                        "Pegawai sudah memiliki pembiayaan atau pemilihan "
                        "rumah melalui katalog.",
                    )
                else:
                    pembiayaan = form.save(commit=False)
                    pembiayaan.pegawai = pegawai_terkunci
                    pembiayaan.save()
                    return redirect("pembiayaan_rumah")
    else:
        form = PembiayaanRumahForm(
            pegawai_queryset=pegawai_eligible,
        )

    daftar_pembiayaan = PembiayaanRumah.objects.select_related(
        "pegawai"
    ).order_by("pegawai__nama_lengkap")

    return render(
        request,
        "admin/pembiayaan_rumah.html",
        {
            "form": form,
            "pegawai_eligible": pegawai_eligible,
            "daftar_pembiayaan": daftar_pembiayaan,
        },
    )


@login_required
def data_cicilan(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    if request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN:
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    periode_sekarang = timezone.localdate().replace(day=1)
    daftar_cicilan = []

    pembayaran_bulan_ini = {
        pembayaran.pegawai_id: pembayaran.status
        for pembayaran in PembayaranCicilan.objects.filter(
            periode=periode_sekarang
        )
    }

    def tentukan_status_tagihan(
        pegawai_id,
        tanggal_mulai,
        tenor,
        jumlah_lunas,
        tanggal_jatuh_tempo=None,
    ):
        tanggal_mulai = tanggal_mulai.replace(day=1)

        selisih_bulan = (
            (periode_sekarang.year - tanggal_mulai.year) * 12
            + periode_sekarang.month - tanggal_mulai.month
        )

        if selisih_bulan < 0:
            return "BELUM_JATUH_TEMPO"

        if jumlah_lunas >= tenor:
            return "SELESAI"

        status_bayar = pembayaran_bulan_ini.get(pegawai_id)

        if status_bayar == PembayaranCicilan.Status.LUNAS:
            return "SUDAH_BAYAR"

        if tanggal_jatuh_tempo is not None:
            tanggal_tagihan = tanggal_jatuh_tempo_valid(
                periode_sekarang.year,
                periode_sekarang.month,
                tanggal_jatuh_tempo.day,
            )

            if timezone.localdate() < tanggal_tagihan:
                return "BELUM_JATUH_TEMPO"

        return "JATUH_TEMPO"

    pegawai_dengan_katalog = set(
        RincianPembiayaanRumah.objects.filter(
            status__in=[
                RincianPembiayaanRumah.Status.AKTIF,
                RincianPembiayaanRumah.Status.LUNAS,
            ]
        ).values_list('pegawai_id', flat=True)
    )

    pembiayaan_lama = PembiayaanRumah.objects.filter(
        status__in=[
            PembiayaanRumah.Status.AKTIF,
            PembiayaanRumah.Status.LUNAS,
        ]
    ).select_related(
        "pegawai"
    ).order_by("pegawai__nama_lengkap")

    for item in pembiayaan_lama:
        if item.pegawai_id in pegawai_dengan_katalog:
            continue

        tanggal_mulai = item.tanggal_dibuat.date().replace(day=1)
        indeks_bulan_akhir = (
            tanggal_mulai.year * 12
            + tanggal_mulai.month - 1
            + item.tenor_bulan
        )
        tahun_akhir, bulan_akhir = divmod(indeks_bulan_akhir, 12)
        periode_akhir = date(tahun_akhir, bulan_akhir + 1, 1)

        jumlah_lunas = PembayaranCicilan.objects.filter(
            pegawai=item.pegawai,
            periode__gte=tanggal_mulai,
            periode__lt=periode_akhir,
            periode__lte=periode_sekarang,
            status=PembayaranCicilan.Status.LUNAS,
        ).count()

        daftar_cicilan.append({
            "pegawai": item.pegawai,
            "jenis_pembiayaan": "Pembiayaan Lama",
            "nama_rumah": "-",
            "total_pembiayaan": item.total_pembiayaan,
            "tenor_bulan": item.tenor_bulan,
            "cicilan_bulanan": item.cicilan_bulanan,
            "potongan_karyawan": item.potongan_karyawan,
            "subsidi_perusahaan": item.subsidi_perusahaan,
            "status_label": item.get_status_display(),
            "progres_cicilan": min(jumlah_lunas, item.tenor_bulan),
            "status_tagihan": tentukan_status_tagihan(
                item.pegawai_id,
                tanggal_mulai,
                item.tenor_bulan,
                jumlah_lunas,
            ),
        })

    pembiayaan_baru = RincianPembiayaanRumah.objects.filter(
        status__in=[
            RincianPembiayaanRumah.Status.AKTIF,
            RincianPembiayaanRumah.Status.LUNAS,
        ]
    ).select_related(
        "pegawai",
        "pemilihan",
        "pemilihan__rumah",
    ).order_by("pegawai__nama_lengkap")

    for item in pembiayaan_baru:
        tanggal_mulai = item.tanggal_jatuh_tempo_pertama.replace(day=1)
        indeks_bulan_akhir = (
            tanggal_mulai.year * 12
            + tanggal_mulai.month - 1
            + item.tenor_bulan
        )
        tahun_akhir, bulan_akhir = divmod(indeks_bulan_akhir, 12)
        periode_akhir = date(tahun_akhir, bulan_akhir + 1, 1)

        jumlah_lunas = PembayaranCicilan.objects.filter(
            pegawai=item.pegawai,
            periode__gte=tanggal_mulai,
            periode__lt=periode_akhir,
            periode__lte=periode_sekarang,
            status=PembayaranCicilan.Status.LUNAS,
        ).count()

        daftar_cicilan.append({
            "pegawai": item.pegawai,
            "jenis_pembiayaan": "Perumahan Baru",
            "nama_rumah": item.pemilihan.rumah.nama_rumah,
            "total_pembiayaan": item.total_pembiayaan,
            "tenor_bulan": item.tenor_bulan,
            "cicilan_bulanan": item.cicilan_total_bulanan,
            "potongan_karyawan": item.potongan_karyawan,
            "subsidi_perusahaan": item.subsidi_perusahaan,
            "status_label": item.get_status_display(),
            "progres_cicilan": min(jumlah_lunas, item.tenor_bulan),
            "status_tagihan": tentukan_status_tagihan(
                item.pegawai_id,
                tanggal_mulai,
                item.tenor_bulan,
                jumlah_lunas,
                tanggal_jatuh_tempo=item.tanggal_jatuh_tempo_pertama,
            ),
        })

    daftar_cicilan.sort(
        key=lambda item: item["pegawai"].nama_lengkap.lower()
    )

    return render(
        request,
        "admin/data_cicilan.html",
        {
            "daftar_cicilan": daftar_cicilan,
            "total_cicilan": len(daftar_cicilan),
        },
    )


@login_required
def pembayaran_admin(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    if request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN:
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    tanggal_sekarang = timezone.localdate()
    periode = tanggal_sekarang.replace(day=1)

    # Simpan data pembiayaan dan pembagian tanggungan.
    kandidat = {}

    pembiayaan_baru = RincianPembiayaanRumah.objects.filter(
        status=RincianPembiayaanRumah.Status.AKTIF
    ).select_related("pegawai")

    for item in pembiayaan_baru:
        total_cicilan = item.cicilan_total_bulanan

        if item.pegawai.status_aktif:
            jumlah_karyawan = (
                total_cicilan * Decimal("0.40")
            ).quantize(Decimal("0.01"))
        else:
            jumlah_karyawan = total_cicilan

        jumlah_perusahaan = total_cicilan - jumlah_karyawan

        periode_awal = item.tanggal_jatuh_tempo_pertama.replace(day=1)
        selisih = (
            (periode.year - periode_awal.year) * 12
            + periode.month - periode_awal.month
        )

        jumlah_lunas = PembayaranCicilan.objects.filter(
            pegawai=item.pegawai,
            periode__gte=periode_awal,
            periode__lt=periode,
            status=PembayaranCicilan.Status.LUNAS,
        ).count()

        kandidat[item.pegawai_id] = {
            "pegawai": item.pegawai,
            "total": total_cicilan,
            "total_pembiayaan": item.total_pembiayaan,
            "tenor": item.tenor_bulan,
            "tanggal_mulai": periode_awal,
            "karyawan": jumlah_karyawan,
            "perusahaan": jumlah_perusahaan,
            "jatuh_tempo": (
                selisih >= 0
                and jumlah_lunas < item.tenor_bulan
            ),
        }

    pembiayaan_lama = PembiayaanRumah.objects.filter(
        status=PembiayaanRumah.Status.AKTIF
    ).select_related("pegawai")

    for item in pembiayaan_lama:
        total_cicilan = item.cicilan_bulanan
        jumlah_karyawan = item.potongan_karyawan
        jumlah_perusahaan = total_cicilan - jumlah_karyawan

        tanggal_mulai = item.tanggal_dibuat.date().replace(day=1)
        selisih = (
            (periode.year - tanggal_mulai.year) * 12
            + periode.month - tanggal_mulai.month
        )

        kandidat.setdefault(
            item.pegawai_id,
            {
                "pegawai": item.pegawai,
                "total": total_cicilan,
                "total_pembiayaan": item.total_pembiayaan,
                "tenor": item.tenor_bulan,
                "tanggal_mulai": tanggal_mulai,
                "karyawan": jumlah_karyawan,
                "perusahaan": jumlah_perusahaan,
                "jatuh_tempo": (
                    selisih >= 0
                    and PembayaranCicilan.objects.filter(
                        pegawai=item.pegawai,
                        periode__gte=tanggal_mulai,
                        periode__lt=periode,
                        status=PembayaranCicilan.Status.LUNAS,
                    ).count() < item.tenor_bulan
                ),
            },
        )

    with transaction.atomic():
        for data in kandidat.values():
            pegawai = data["pegawai"]
            jumlah_karyawan = data["karyawan"]
            jumlah_perusahaan = data["perusahaan"]

            # Tagihan yang belum lunas mengikuti status pegawai terbaru.
            # Tagihan yang sudah lunas tidak pernah diubah.
            PembayaranCicilan.objects.filter(
                pegawai=pegawai,
                periode__gte=data["tanggal_mulai"],
                periode__lte=periode,
                status=PembayaranCicilan.Status.BELUM_LUNAS,
            ).update(
                jumlah_bayar=jumlah_karyawan,
                jumlah_subsidi_perusahaan=jumlah_perusahaan,
            )

            # Buat tagihan periode berjalan jika sudah masuk masa cicilan.
            if data["jatuh_tempo"]:
                pembayaran, dibuat = PembayaranCicilan.objects.get_or_create(
                    pegawai=pegawai,
                    periode=periode,
                    defaults={
                        "jumlah_bayar": jumlah_karyawan,
                        "jumlah_subsidi_perusahaan": jumlah_perusahaan,
                        "status": PembayaranCicilan.Status.BELUM_LUNAS,
                    },
                )

                # Tagihan yang sudah ada dan belum lunas disinkronkan.
                if not dibuat and pembayaran.status == (
                    PembayaranCicilan.Status.BELUM_LUNAS
                ):
                    pembayaran.jumlah_bayar = jumlah_karyawan
                    pembayaran.jumlah_subsidi_perusahaan = jumlah_perusahaan
                    pembayaran.save(
                        update_fields=[
                            "jumlah_bayar",
                            "jumlah_subsidi_perusahaan",
                        ]
                    )

                if dibuat:
                    buat_notifikasi_pembayaran(
                        pembayaran,
                        Notifikasi.Kategori.PEMBAYARAN_BELUM_LUNAS,
                    )

            # Alokasikan sisa kewajiban mulai dari tagihan tertua.
            pembayaran_lunas = PembayaranCicilan.objects.filter(
                pegawai=pegawai,
                periode__gte=data["tanggal_mulai"],
                periode__lte=periode,
                status=PembayaranCicilan.Status.LUNAS,
            )

            total_sudah_dibayar = sum(
                (item.total_cicilan for item in pembayaran_lunas),
                Decimal("0.00"),
            )
            sisa_pembiayaan = max(
                data["total_pembiayaan"] - total_sudah_dibayar,
                Decimal("0.00"),
            )

            tagihan_tersisa = list(
                PembayaranCicilan.objects.filter(
                    pegawai=pegawai,
                    periode__gte=data["tanggal_mulai"],
                    periode__lte=periode,
                    status=PembayaranCicilan.Status.BELUM_LUNAS,
                ).order_by("periode", "pk")
            )

            for tagihan in tagihan_tersisa:
                if sisa_pembiayaan <= Decimal("0.00"):
                    tagihan.jumlah_bayar = Decimal("0.00")
                    tagihan.jumlah_subsidi_perusahaan = Decimal("0.00")
                    tagihan.status = PembayaranCicilan.Status.DIBATALKAN
                    tagihan.tanggal_pembayaran = None
                    tagihan.save(update_fields=[
                        "jumlah_bayar",
                        "jumlah_subsidi_perusahaan",
                        "status",
                        "tanggal_pembayaran",
                    ])
                    buat_notifikasi_pembayaran(
                        tagihan,
                        Notifikasi.Kategori.PEMBAYARAN_DIBATALKAN,
                    )
                    continue

                nominal_tagihan = min(data["total"], sisa_pembiayaan)

                if pegawai.status_aktif:
                    bagian_karyawan = (
                        nominal_tagihan * Decimal("0.40")
                    ).quantize(Decimal("0.01"))
                else:
                    bagian_karyawan = nominal_tagihan

                tagihan.jumlah_bayar = bagian_karyawan
                tagihan.jumlah_subsidi_perusahaan = (
                    nominal_tagihan - bagian_karyawan
                )
                tagihan.save(update_fields=[
                    "jumlah_bayar",
                    "jumlah_subsidi_perusahaan",
                ])
                sisa_pembiayaan -= nominal_tagihan

            if (
                sisa_pembiayaan <= Decimal("0.00")
                and not PembayaranCicilan.objects.filter(
                    pegawai=pegawai,
                    periode__gte=data["tanggal_mulai"],
                    periode__lte=periode,
                    status=PembayaranCicilan.Status.BELUM_LUNAS,
                ).exists()
            ):
                pembiayaan = RincianPembiayaanRumah.objects.filter(
                    pegawai=pegawai,
                    status=RincianPembiayaanRumah.Status.AKTIF,
                ).first()

                if pembiayaan:
                    pembiayaan.status = RincianPembiayaanRumah.Status.LUNAS
                    pembiayaan.save(update_fields=["status"])
                else:
                    pembiayaan = PembiayaanRumah.objects.filter(
                        pegawai=pegawai,
                        status=PembiayaanRumah.Status.AKTIF,
                    ).first()

                    if pembiayaan:
                        pembiayaan.status = PembiayaanRumah.Status.LUNAS
                        pembiayaan.save(update_fields=["status"])

    # ADMIN dapat mengonfirmasi pembayaran kapan saja.
    if request.method == "POST":
        aksi = request.POST.get("aksi")

        if aksi == "tandai_lunas":
            pembayaran_id = request.POST.get("pembayaran_id")

            with transaction.atomic():
                pembayaran = PembayaranCicilan.objects.select_for_update().filter(
                    pk=pembayaran_id,
                    periode__lte=periode,
                    status=PembayaranCicilan.Status.BELUM_LUNAS,
                ).first()

                if pembayaran:
                    pembayaran.status = PembayaranCicilan.Status.LUNAS
                    pembayaran.tanggal_pembayaran = tanggal_sekarang
                    pembayaran.save(
                        update_fields=["status", "tanggal_pembayaran"]
                    )

                    buat_notifikasi_pembayaran(
                        pembayaran,
                        Notifikasi.Kategori.PEMBAYARAN_LUNAS,
                    )

                    # Periksa apakah seluruh kewajiban pembiayaan sudah lunas.
                    pembiayaan_baru = (
                        RincianPembiayaanRumah.objects.select_for_update()
                        .filter(
                            pegawai=pembayaran.pegawai,
                            status=RincianPembiayaanRumah.Status.AKTIF,
                        )
                        .first()
                    )

                    pembiayaan_lama = None

                    if pembiayaan_baru:
                        tanggal_mulai = (
                            pembiayaan_baru.tanggal_jatuh_tempo_pertama
                            .replace(day=1)
                        )
                        tenor = pembiayaan_baru.tenor_bulan
                        objek_pembiayaan = pembiayaan_baru
                    else:
                        pembiayaan_lama = (
                            PembiayaanRumah.objects.select_for_update()
                            .filter(
                                pegawai=pembayaran.pegawai,
                                status=PembiayaanRumah.Status.AKTIF,
                            )
                            .first()
                        )

                        if pembiayaan_lama:
                            tanggal_mulai = (
                                pembiayaan_lama.tanggal_dibuat
                                .date()
                                .replace(day=1)
                            )
                            tenor = pembiayaan_lama.tenor_bulan
                            objek_pembiayaan = pembiayaan_lama
                        else:
                            objek_pembiayaan = None

                    if objek_pembiayaan:
                        jumlah_lunas_pembiayaan = (
                            PembayaranCicilan.objects.filter(
                                pegawai=pembayaran.pegawai,
                                periode__gte=tanggal_mulai,
                                periode__lte=periode,
                                status=PembayaranCicilan.Status.LUNAS,
                            ).count()
                        )

                        jumlah_belum_lunas_pembiayaan = (
                            PembayaranCicilan.objects.filter(
                                pegawai=pembayaran.pegawai,
                                periode__gte=tanggal_mulai,
                                periode__lte=periode,
                                status=PembayaranCicilan.Status.BELUM_LUNAS,
                            ).count()
                        )

                        if (
                            jumlah_lunas_pembiayaan >= tenor
                            and jumlah_belum_lunas_pembiayaan == 0
                        ):
                            objek_pembiayaan.status = (
                                objek_pembiayaan.Status.LUNAS
                            )
                            objek_pembiayaan.save(update_fields=["status"])

            return redirect("pembayaran_admin")

    daftar_pembayaran = PembayaranCicilan.objects.filter(
        Q(periode=periode)
        | Q(
            status__in=[
                PembayaranCicilan.Status.BELUM_LUNAS,
                PembayaranCicilan.Status.DIBATALKAN,
            ],
            periode__lt=periode,
        )
    ).select_related("pegawai").order_by(
        "periode",
        "pegawai__nama_lengkap",
    )

    # Siapkan tanggal jatuh tempo berdasarkan pembiayaan katalog.
    tanggal_jatuh_tempo_per_pegawai = dict(
        RincianPembiayaanRumah.objects.filter(
            pegawai_id__in=daftar_pembayaran.values_list(
                "pegawai_id", flat=True
            ),
            status__in=[
                RincianPembiayaanRumah.Status.AKTIF,
                RincianPembiayaanRumah.Status.LUNAS,
            ],
        ).values_list(
            "pegawai_id",
            "tanggal_jatuh_tempo_pertama",
        )
    )

    for item in daftar_pembayaran:
        tanggal_awal = tanggal_jatuh_tempo_per_pegawai.get(
            item.pegawai_id
        )

        item.tanggal_jatuh_tempo = (
            tanggal_jatuh_tempo_valid(
                item.periode.year,
                item.periode.month,
                tanggal_awal.day,
            )
            if tanggal_awal
            else None
        )

    total_karyawan = daftar_pembayaran.count()

    jumlah_lunas = daftar_pembayaran.filter(
        status=PembayaranCicilan.Status.LUNAS
    ).count()

    jumlah_belum_lunas = daftar_pembayaran.filter(
        status=PembayaranCicilan.Status.BELUM_LUNAS
    ).count()

    persentase_lunas = (
        round(jumlah_lunas / total_karyawan * 100, 1)
        if total_karyawan else 0
    )

    persentase_belum_lunas = (
        round(jumlah_belum_lunas / total_karyawan * 100, 1)
        if total_karyawan else 0
    )

    # Pencarian berdasarkan ID karyawan atau nama pegawai.
    kata_kunci = request.GET.get("q", "").strip()

    if kata_kunci:
        daftar_pembayaran = daftar_pembayaran.filter(
            Q(pegawai__id_karyawan__icontains=kata_kunci)
            | Q(pegawai__nama_lengkap__icontains=kata_kunci)
        )

    return render(
        request,
        "admin/pembayaran.html",
        {
            "daftar_pembayaran": daftar_pembayaran,
            "kata_kunci": kata_kunci,
            "periode": periode,
            "total_karyawan": total_karyawan,
            "jumlah_lunas": jumlah_lunas,
            "jumlah_belum_lunas": jumlah_belum_lunas,
            "persentase_lunas": persentase_lunas,
            "persentase_belum_lunas": persentase_belum_lunas,
            "boleh_konfirmasi": True,
        },
    )

def sinkronkan_notifikasi_pembayaran(daftar_pembayaran):
    for pembayaran in daftar_pembayaran:
        if pembayaran.status == PembayaranCicilan.Status.LUNAS:
            kategori = Notifikasi.Kategori.PEMBAYARAN_LUNAS
        elif pembayaran.status == PembayaranCicilan.Status.DIBATALKAN:
            kategori = Notifikasi.Kategori.PEMBAYARAN_DIBATALKAN
        else:
            kategori = Notifikasi.Kategori.PEMBAYARAN_BELUM_LUNAS

        buat_notifikasi_pembayaran(pembayaran, kategori)


def buat_notifikasi_pengajuan(pengajuan, kategori):
    pegawai = pengajuan.pegawai

    if kategori == Notifikasi.Kategori.PENGAJUAN_DIAJUKAN:
        judul = "Pengajuan Rumah Baru"
        pesan = (
            f"{pegawai.nama_lengkap} ({pegawai.id_karyawan}) "
            f"mengajukan rumah {pengajuan.nama_rumah} "
            "untuk diperiksa oleh ADMIN."
        )
        penerima = CustomUser.objects.filter(
            employee__jenis_akun=Pegawai.JenisAkun.ADMIN,
            is_active=True,
        )
    else:
        akun_user = CustomUser.objects.filter(
            employee=pegawai,
            is_active=True,
        ).first()

        if not akun_user:
            return

        penerima = [akun_user]

        if kategori == Notifikasi.Kategori.PENGAJUAN_DITINJAU:
            judul = "Pengajuan Rumah Sedang Ditinjau"
            pesan = (
                f"Pengajuan rumah {pengajuan.nama_rumah} "
                "sedang diperiksa oleh ADMIN."
            )
        elif kategori == Notifikasi.Kategori.PENGAJUAN_DISETUJUI:
            judul = "Pengajuan Rumah Disetujui"
            pesan = (
                f"Pengajuan rumah {pengajuan.nama_rumah} "
                "telah disetujui ADMIN dan masuk ke katalog perumahan. "
                "Anda dapat melanjutkan proses pemilihan rumah."
            )
        elif kategori == Notifikasi.Kategori.PENGAJUAN_DITOLAK:
            judul = "Pengajuan Rumah Ditolak"
            pesan = (
                f"Pengajuan rumah {pengajuan.nama_rumah} ditolak ADMIN. "
                f"Catatan: {pengajuan.catatan_admin}"
            )
        else:
            return

    for akun in penerima:
        Notifikasi.objects.get_or_create(
            penerima=akun,
            pengajuan=pengajuan,
            kategori=kategori,
            defaults={
                "judul": judul,
                "pesan": pesan,
            },
        )


def siapkan_halaman_notifikasi(request, pegawai, template):
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        notifikasi_id = request.POST.get("notifikasi_id")

        if aksi == "tandai_dibaca":
            Notifikasi.objects.filter(
                pk=notifikasi_id,
                penerima=request.user,
            ).update(sudah_dibaca=True)

        elif aksi == "tandai_semua_dibaca":
            Notifikasi.objects.filter(
                penerima=request.user,
                sudah_dibaca=False,
            ).update(sudah_dibaca=True)

        return redirect(request.resolver_match.url_name)

    semua_notifikasi = Notifikasi.objects.filter(
        penerima=request.user
    ).select_related(
        "pembayaran",
        "pembayaran__pegawai",
    ).order_by("-tanggal_dibuat")

    jumlah_notifikasi = semua_notifikasi.count()
    jumlah_belum_dibaca = semua_notifikasi.filter(
        sudah_dibaca=False
    ).count()

    filter_aktif = request.GET.get("filter", "semua")

    if filter_aktif == "belum_dibaca":
        daftar = semua_notifikasi.filter(sudah_dibaca=False)
    elif filter_aktif == "lunas":
        daftar = semua_notifikasi.filter(
            kategori=Notifikasi.Kategori.PEMBAYARAN_LUNAS
        )
    elif filter_aktif == "belum_lunas":
        daftar = semua_notifikasi.filter(
            kategori=Notifikasi.Kategori.PEMBAYARAN_BELUM_LUNAS
        )
    elif filter_aktif == "pengingat":
        daftar = semua_notifikasi.filter(
            kategori=Notifikasi.Kategori.PENGINGAT
        )
    elif filter_aktif == "pengajuan":
        daftar = semua_notifikasi.filter(
            kategori__in=[
                Notifikasi.Kategori.PENGAJUAN_DIAJUKAN,
                Notifikasi.Kategori.PENGAJUAN_DITINJAU,
                Notifikasi.Kategori.PENGAJUAN_DISETUJUI,
                Notifikasi.Kategori.PENGAJUAN_DITOLAK,
            ]
        )
    else:
        filter_aktif = "semua"
        daftar = semua_notifikasi

    hari_ini = timezone.localdate()
    kemarin = hari_ini - date.resolution
    tujuh_hari_lalu = hari_ini - __import__('datetime').timedelta(days=7)

    kelompok = {
        "Hari Ini": [],
        "Kemarin": [],
        "7 Hari Terakhir": [],
        "Lebih Lama": [],
    }

    for item in daftar:
        tanggal_item = timezone.localtime(
            item.tanggal_dibuat
        ).date()

        if tanggal_item == hari_ini:
            kelompok["Hari Ini"].append(item)
        elif tanggal_item == kemarin:
            kelompok["Kemarin"].append(item)
        elif tanggal_item >= tujuh_hari_lalu:
            kelompok["7 Hari Terakhir"].append(item)
        else:
            kelompok["Lebih Lama"].append(item)

    kelompok = [
        {"judul": judul, "items": items}
        for judul, items in kelompok.items()
        if items
    ]

    return render(
        request,
        template,
        {
            "pegawai": pegawai,
            "notifikasi": daftar,
            "kelompok_notifikasi": kelompok,
            "jumlah_notifikasi": jumlah_notifikasi,
            "jumlah_belum_dibaca": jumlah_belum_dibaca,
            "jumlah_dibaca": jumlah_notifikasi - jumlah_belum_dibaca,
            "filter_aktif": filter_aktif,
        },
    )


@login_required
def user_notifications(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Halaman ini khusus akun USER."
        )

    pegawai = request.user.employee

    pembayaran_user = PembayaranCicilan.objects.filter(
        pegawai=pegawai
    ).select_related("pegawai")

    sinkronkan_notifikasi_pembayaran(pembayaran_user)

    return siapkan_halaman_notifikasi(
        request,
        pegawai,
        "user/notifikasi.html",
    )


@login_required
def admin_notifications(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.ADMIN:
        return HttpResponseForbidden(
            "Halaman ini khusus akun ADMIN."
        )

    pegawai = request.user.employee

    pembayaran_semua = PembayaranCicilan.objects.select_related(
        "pegawai"
    ).filter(
        pegawai__jenis_akun=Pegawai.JenisAkun.USER
    )

    sinkronkan_notifikasi_pembayaran(pembayaran_semua)

    return siapkan_halaman_notifikasi(
        request,
        pegawai,
        "admin/notifikasi.html",
    )
@login_required
def user_profile(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    if request.user.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Halaman ini khusus akun USER."
        )

    pegawai = request.user.employee

    if request.method == "POST":
        form = UserRekeningForm(
            request.POST,
            instance=pegawai,
        )

        if form.is_valid():
            form.save()
            from django.contrib import messages
            messages.success(
                request,
                "Data rekening berhasil diperbarui."
            )
            return redirect("user_profile")
    else:
        form = UserRekeningForm(instance=pegawai)

    context = {
        "pegawai": pegawai,
        "akun": request.user,
        "form": form,
        "ringkasan_pembiayaan": ringkasan_pembiayaan_pegawai(pegawai),
    }

    return render(
        request,
        "user/profil.html",
        context,
    )












@login_required
def daftar_rumah_user(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    pegawai = request.user.employee

    if pegawai.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Halaman ini khusus akun USER."
        )

    status_pengajuan_mengunci = [
        PengajuanRumahUser.Status.MENUNGGU,
        PengajuanRumahUser.Status.DITINJAU,
        PengajuanRumahUser.Status.DISETUJUI,
    ]

    def pengajuan_terkunci():
        return (
            PengajuanRumahUser.objects.filter(
                pegawai=pegawai,
                status__in=status_pengajuan_mengunci,
            ).exists()
            or PemilihanRumah.objects.filter(
                pegawai=pegawai
            ).exists()
        )

    form_pengajuan = PengajuanRumahUserForm()
    terkunci = pengajuan_terkunci()

    # Pengajuan baru hanya boleh dibuat jika belum ada
    # pengajuan aktif/disetujui dan belum memilih rumah.
    if request.method == "POST" and request.POST.get("aksi") == "ajukan_rumah":
        form_pengajuan = PengajuanRumahUserForm(
            request.POST,
            request.FILES,
        )

        if terkunci:
            form_pengajuan.add_error(
                None,
                "Anda masih memiliki pengajuan yang diproses atau telah disetujui, "
                "atau sudah memilih rumah. Pengajuan baru tidak dapat dikirim.",
            )

        elif form_pengajuan.is_valid():
            with transaction.atomic():
                Pegawai.objects.select_for_update().get(
                    pk=pegawai.pk
                )

                # Periksa ulang setelah memperoleh kunci pegawai
                # untuk mencegah pengajuan ganda secara bersamaan.
                terkunci = pengajuan_terkunci()

                if terkunci:
                    form_pengajuan.add_error(
                        None,
                        "Pengajuan rumah tidak dapat dikirim karena sudah ada "
                        "pengajuan lain yang diproses/disetujui atau rumah telah dipilih.",
                    )
                else:
                    pengajuan = form_pengajuan.save(commit=False)
                    pengajuan.pegawai = pegawai
                    pengajuan.save()

                    buat_notifikasi_pengajuan(
                        pengajuan,
                        Notifikasi.Kategori.PENGAJUAN_DIAJUKAN,
                    )

            if not form_pengajuan.errors:
                return redirect("daftar_rumah_user")

    terkunci = pengajuan_terkunci()

    # Katalog ADMIN dan rumah yang telah disetujui untuk USER ini.
    daftar_rumah = Rumah.objects.filter(
        Q(pengaju__isnull=True) | Q(pengaju=pegawai)
    ).select_related(
        "pemilihan__pegawai",
        "pengaju",
    ).prefetch_related(
        "foto_galeri"
    ).order_by("-tanggal_dibuat")

    pengajuan_saya = PengajuanRumahUser.objects.filter(
        pegawai=pegawai
    ).select_related(
        "rumah_disetujui"
    ).order_by("-tanggal_diajukan")

    pemilihan_saya = PemilihanRumah.objects.filter(
        pegawai=pegawai
    ).select_related("rumah").first()

    aturan_pembiayaan = AturanPembiayaanRumah.objects.filter(
        golongan=pegawai.golongan
    ).first()

    context = {
        "pegawai": pegawai,
        "daftar_rumah": daftar_rumah,
        "pemilihan_saya": pemilihan_saya,
        "memenuhi_syarat": pegawai.memenuhi_syarat_perumahan,
        "aturan_pembiayaan": aturan_pembiayaan,
        "form_pengajuan": form_pengajuan,
        "pengajuan_saya": pengajuan_saya,
        "pengajuan_terkunci": terkunci,
    }

    return render(
        request,
        "user/daftar_rumah.html",
        context,
    )


@login_required
def detail_rumah_user(request, rumah_id):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if not request.user.employee:
        return HttpResponseForbidden(
            "Akun belum terhubung dengan data pegawai."
        )

    pegawai = request.user.employee

    if pegawai.jenis_akun != Pegawai.JenisAkun.USER:
        return HttpResponseForbidden(
            "Halaman ini khusus akun USER."
        )

    rumah = get_object_or_404(
        Rumah.objects.filter(
            Q(pengaju__isnull=True) | Q(pengaju=pegawai)
        ).select_related(
            "pemilihan__pegawai",
            "pengaju",
        ).prefetch_related("foto_galeri"),
        pk=rumah_id,
    )

    pemilihan_saya = PemilihanRumah.objects.filter(
        pegawai=pegawai
    ).select_related("rumah").first()

    aturan_pembiayaan = AturanPembiayaanRumah.objects.filter(
        golongan=pegawai.golongan
    ).first()

    simulasi = None

    if aturan_pembiayaan and aturan_pembiayaan.tenor_bulan > 0:
        uang_muka = (
            rumah.harga
            * aturan_pembiayaan.persentase_dp
            / Decimal("100")
        ).quantize(Decimal("0.01"))

        total_pembiayaan = rumah.harga - uang_muka

        cicilan_total = (
            total_pembiayaan
            / Decimal(aturan_pembiayaan.tenor_bulan)
        ).quantize(Decimal("0.01"))

        if pegawai.status_aktif:
            persentase_karyawan = 40
            persentase_perusahaan = 60
            potongan_karyawan = (
                cicilan_total * Decimal("0.40")
            ).quantize(Decimal("0.01"))
        else:
            persentase_karyawan = 100
            persentase_perusahaan = 0
            potongan_karyawan = cicilan_total

        subsidi_perusahaan = cicilan_total - potongan_karyawan

        simulasi = {
            "uang_muka": uang_muka,
            "total_pembiayaan": total_pembiayaan,
            "cicilan_total": cicilan_total,
            "potongan_karyawan": potongan_karyawan,
            "subsidi_perusahaan": subsidi_perusahaan,
            "persentase_karyawan": persentase_karyawan,
            "persentase_perusahaan": persentase_perusahaan,
        }


    # Konfirmasi pemilihan rumah oleh USER.
    if request.method == "POST" and request.POST.get("aksi") == "konfirmasi_pemilihan":
        if not pegawai.memenuhi_syarat_perumahan:
            return HttpResponseForbidden(
                "Anda belum memenuhi persyaratan pemilihan rumah."
            )

        if not aturan_pembiayaan or not simulasi:
            return HttpResponseForbidden(
                "Aturan pembiayaan untuk golongan Anda belum tersedia."
            )

        with transaction.atomic():
            pegawai_terkunci = Pegawai.objects.select_for_update().get(
                pk=pegawai.pk
            )
            rumah_terkunci = Rumah.objects.select_for_update().get(
                pk=rumah.pk
            )

            if not pegawai_terkunci.memenuhi_syarat_perumahan:
                return HttpResponseForbidden(
                    "Status atau masa kerja pegawai tidak memenuhi syarat."
                )

            # Pengajuan yang masih diproses tidak boleh melewati
            # alur persetujuan ADMIN melalui URL detail rumah.
            pengajuan_diproses = PengajuanRumahUser.objects.filter(
                pegawai=pegawai_terkunci,
                status__in=[
                    PengajuanRumahUser.Status.MENUNGGU,
                    PengajuanRumahUser.Status.DITINJAU,
                ],
            ).exists()

            if pengajuan_diproses:
                return HttpResponseForbidden(
                    "Pemilihan rumah belum dapat dilakukan karena "
                    "pengajuan Anda masih diproses ADMIN."
                )

            # Jika pengajuan sudah disetujui, USER hanya boleh
            # memilih rumah yang disetujui untuk dirinya sendiri.
            rumah_disetujui_ids = list(
                PengajuanRumahUser.objects.filter(
                    pegawai=pegawai_terkunci,
                    status=PengajuanRumahUser.Status.DISETUJUI,
                ).values_list("rumah_disetujui_id", flat=True)
            )

            if (
                rumah_disetujui_ids
                and rumah_terkunci.pk not in rumah_disetujui_ids
            ):
                return HttpResponseForbidden(
                    "Pengajuan Anda telah disetujui. "
                    "Silakan memilih rumah yang disetujui ADMIN."
                )

            if PembiayaanRumah.objects.filter(
                pegawai=pegawai_terkunci
            ).exists():
                return HttpResponseForbidden(
                    "Anda sudah memiliki pembiayaan rumah melalui jalur manual."
                )

            if RincianPembiayaanRumah.objects.filter(
                pegawai=pegawai_terkunci
            ).exists():
                return HttpResponseForbidden(
                    "Anda sudah memiliki pembiayaan rumah melalui katalog."
                )

            if PemilihanRumah.objects.filter(pegawai=pegawai_terkunci).exists():
                return HttpResponseForbidden(
                    "Anda sudah pernah memilih rumah."
                )

            if PemilihanRumah.objects.filter(rumah=rumah_terkunci).exists():
                return HttpResponseForbidden(
                    "Rumah ini sudah dipilih oleh pegawai lain."
                )

            if not rumah_terkunci.tersedia:
                return HttpResponseForbidden(
                    "Rumah ini sudah tidak tersedia."
                )

            aturan_terkunci = AturanPembiayaanRumah.objects.filter(
                golongan=pegawai_terkunci.golongan
            ).first()

            if not aturan_terkunci or aturan_terkunci.tenor_bulan <= 0:
                return HttpResponseForbidden(
                    "Aturan pembiayaan tidak valid."
                )

            harga = rumah_terkunci.harga
            persentase_dp = aturan_terkunci.persentase_dp
            tenor = aturan_terkunci.tenor_bulan

            uang_muka = (
                harga * persentase_dp / Decimal("100")
            ).quantize(Decimal("0.01"))

            # Pembagian DP berdasarkan status aktif pegawai.
            if pegawai_terkunci.status_aktif:
                uang_muka_karyawan = (
                    uang_muka * Decimal("0.40")
                ).quantize(Decimal("0.01"))
            else:
                uang_muka_karyawan = uang_muka

            uang_muka_perusahaan = (
                uang_muka - uang_muka_karyawan
            )

            total_pembiayaan = harga - uang_muka

            cicilan_total = (
                total_pembiayaan / Decimal(tenor)
            ).quantize(Decimal("0.01"))

            # Pembagian cicilan berdasarkan status aktif pegawai.
            if pegawai_terkunci.status_aktif:
                potongan_karyawan = (
                    cicilan_total * Decimal("0.40")
                ).quantize(Decimal("0.01"))
            else:
                potongan_karyawan = cicilan_total

            subsidi_perusahaan = cicilan_total - potongan_karyawan

            tanggal_mulai = timezone.localdate()

            bulan_berikutnya = tanggal_mulai.month + 1
            tahun_berikutnya = tanggal_mulai.year

            if bulan_berikutnya > 12:
                bulan_berikutnya = 1
                tahun_berikutnya += 1

            tanggal_jatuh_tempo_pertama = tanggal_jatuh_tempo_valid(
                tahun_berikutnya,
                bulan_berikutnya,
                aturan_terkunci.tanggal_jatuh_tempo,
            )

            pemilihan = PemilihanRumah.objects.create(
                pegawai=pegawai_terkunci,
                rumah=rumah_terkunci,
            )

            RincianPembiayaanRumah.objects.create(
                pemilihan=pemilihan,
                pegawai=pegawai_terkunci,
                harga_rumah=harga,
                persentase_dp=persentase_dp,
                uang_muka=uang_muka,
                uang_muka_karyawan=uang_muka_karyawan,
                uang_muka_perusahaan=uang_muka_perusahaan,
                total_pembiayaan=total_pembiayaan,
                tenor_bulan=tenor,
                cicilan_total_bulanan=cicilan_total,
                potongan_karyawan=potongan_karyawan,
                subsidi_perusahaan=subsidi_perusahaan,
                jumlah_cicilan=tenor,
                tanggal_mulai=tanggal_mulai,
                tanggal_jatuh_tempo_pertama=tanggal_jatuh_tempo_pertama,
            )

            rumah_terkunci.tersedia = False
            rumah_terkunci.save(update_fields=["tersedia"])

        return redirect("detail_rumah_user", rumah_id=rumah_id)

    pengajuan_diproses = PengajuanRumahUser.objects.filter(
        pegawai=pegawai,
        status__in=[
            PengajuanRumahUser.Status.MENUNGGU,
            PengajuanRumahUser.Status.DITINJAU,
        ],
    ).exists()

    rumah_disetujui_ids = list(
        PengajuanRumahUser.objects.filter(
            pegawai=pegawai,
            status=PengajuanRumahUser.Status.DISETUJUI,
        ).values_list("rumah_disetujui_id", flat=True)
    )

    boleh_memilih_rumah = (
        not pemilihan_saya
        and not pengajuan_diproses
        and (
            not rumah_disetujui_ids
            or rumah.pk in rumah_disetujui_ids
        )
    )

    context = {
        "pegawai": pegawai,
        "rumah": rumah,
        "pemilihan_saya": pemilihan_saya,
        "memenuhi_syarat": pegawai.memenuhi_syarat_perumahan,
        "aturan_pembiayaan": aturan_pembiayaan,
        "simulasi": simulasi,
        "pengajuan_diproses": pengajuan_diproses,
        "rumah_disetujui_ids": rumah_disetujui_ids,
        "boleh_memilih_rumah": boleh_memilih_rumah,
    }

    return render(
        request,
        "user/detail_rumah.html",
        context,
    )

@login_required
def kelola_rumah(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    # Pemeriksaan pengajuan rumah dari USER.
    if request.method == "POST":
        aksi = request.POST.get("aksi")
        pengajuan_id = request.POST.get("pengajuan_id")

        if aksi in (
            "tinjau_pengajuan",
            "setujui_pengajuan",
            "tolak_pengajuan",
        ):
            with transaction.atomic():
                pengajuan = PengajuanRumahUser.objects.select_for_update().filter(
                    pk=pengajuan_id
                ).first()

                if not pengajuan:
                    return HttpResponseForbidden(
                        "Pengajuan rumah tidak ditemukan."
                    )

                if pengajuan.status in (
                    PengajuanRumahUser.Status.DISETUJUI,
                    PengajuanRumahUser.Status.DITOLAK,
                ):
                    return HttpResponseForbidden(
                        "Pengajuan ini sudah memiliki keputusan akhir."
                    )

                if aksi == "tinjau_pengajuan":
                    pengajuan.status = PengajuanRumahUser.Status.DITINJAU
                    pengajuan.tanggal_diperiksa = timezone.now()
                    pengajuan.save(update_fields=[
                        "status",
                        "tanggal_diperiksa",
                        "tanggal_diperbarui",
                    ])
                    buat_notifikasi_pengajuan(
                        pengajuan,
                        Notifikasi.Kategori.PENGAJUAN_DITINJAU,
                    )

                elif aksi == "setujui_pengajuan":
                    if not pengajuan.foto:
                        return HttpResponseForbidden(
                            "Foto rumah tidak tersedia."
                        )

                    # Kunci data pegawai agar persetujuan tidak
                    # berbenturan dengan pengajuan atau pemilihan lain.
                    pegawai_terkunci = Pegawai.objects.select_for_update().filter(
                        pk=pengajuan.pegawai_id
                    ).first()

                    if not pegawai_terkunci:
                        return HttpResponseForbidden(
                            "Data pegawai pengaju tidak ditemukan."
                        )

                    pengajuan_lain_disetujui = (
                        PengajuanRumahUser.objects.filter(
                            pegawai_id=pengajuan.pegawai_id,
                            status=PengajuanRumahUser.Status.DISETUJUI,
                        )
                        .exclude(pk=pengajuan.pk)
                        .exists()
                    )

                    sudah_memilih_rumah = PemilihanRumah.objects.filter(
                        pegawai_id=pengajuan.pegawai_id
                    ).exists()

                    sudah_memiliki_pembiayaan = (
                        PembiayaanRumah.objects.filter(
                            pegawai_id=pengajuan.pegawai_id
                        ).exists()
                        or RincianPembiayaanRumah.objects.filter(
                            pegawai_id=pengajuan.pegawai_id
                        ).exists()
                    )

                    if (
                        pengajuan_lain_disetujui
                        or sudah_memilih_rumah
                        or sudah_memiliki_pembiayaan
                    ):
                        return HttpResponseForbidden(
                            "Pengajuan tidak dapat disetujui karena pegawai "
                            "sudah memiliki pengajuan lain yang disetujui, "
                            "sudah memilih rumah, atau sudah memiliki pembiayaan."
                        )

                    rumah = Rumah.objects.create(
                        nama_rumah=pengajuan.nama_rumah,
                        tipe_rumah=pengajuan.tipe_rumah,
                        deskripsi=pengajuan.deskripsi,
                        nama_pemilik=pengajuan.nama_pemilik,
                        telepon_pemilik=pengajuan.telepon_pemilik,
                        alamat=pengajuan.alamat,
                        luas_tanah=pengajuan.luas_tanah,
                        luas_bangunan=pengajuan.luas_bangunan,
                        jumlah_kamar_tidur=pengajuan.jumlah_kamar_tidur,
                        jumlah_kamar_mandi=pengajuan.jumlah_kamar_mandi,
                        fasilitas=pengajuan.fasilitas,
                        harga=pengajuan.harga,
                        foto=pengajuan.foto.name,
                        tersedia=True,
                        pengaju=pengajuan.pegawai,
                    )

                    pengajuan.rumah_disetujui = rumah
                    pengajuan.status = PengajuanRumahUser.Status.DISETUJUI
                    pengajuan.tanggal_diperiksa = timezone.now()
                    pengajuan.save(update_fields=[
                        "rumah_disetujui",
                        "status",
                        "tanggal_diperiksa",
                        "tanggal_diperbarui",
                    ])
                    buat_notifikasi_pengajuan(
                        pengajuan,
                        Notifikasi.Kategori.PENGAJUAN_DISETUJUI,
                    )

                elif aksi == "tolak_pengajuan":
                    catatan = request.POST.get("catatan_admin", "").strip()

                    if not catatan:
                        return HttpResponseForbidden(
                            "Catatan alasan penolakan wajib diisi."
                        )

                    pengajuan.status = PengajuanRumahUser.Status.DITOLAK
                    pengajuan.catatan_admin = catatan
                    pengajuan.tanggal_diperiksa = timezone.now()
                    pengajuan.save(update_fields=[
                        "status",
                        "catatan_admin",
                        "tanggal_diperiksa",
                        "tanggal_diperbarui",
                    ])
                    buat_notifikasi_pengajuan(
                        pengajuan,
                        Notifikasi.Kategori.PENGAJUAN_DITOLAK,
                    )

            return redirect("kelola_rumah")

    rumah_id = (
        request.POST.get("rumah_id")
        if request.method == "POST"
        else request.GET.get("rumah_id")
    )

    if request.method == "POST" and request.POST.get("aksi") == "ubah_status":
        rumah = Rumah.objects.filter(pk=rumah_id).first()

        if not rumah:
            return HttpResponseForbidden("Data rumah tidak ditemukan.")

        if PemilihanRumah.objects.filter(rumah=rumah).exists():
            return HttpResponseForbidden(
                "Rumah sudah dipilih dan disetujui karyawan sehingga tidak dapat diubah."
            )

        rumah.tersedia = not rumah.tersedia
        rumah.save(update_fields=["tersedia"])
        return redirect("kelola_rumah")

    instance = None

    if rumah_id:
        instance = Rumah.objects.filter(pk=rumah_id).first()

        if not instance:
            return HttpResponseForbidden("Data rumah tidak ditemukan.")

        if PemilihanRumah.objects.filter(rumah=instance).exists():
            return HttpResponseForbidden(
                "Rumah sudah dipilih dan disetujui karyawan sehingga tidak dapat diedit."
            )

    aturan_form_gagal = None

    if request.method == "POST" and request.POST.get("aksi") == "simpan_aturan":
        golongan = request.POST.get("golongan", "")
        aturan_instance = AturanPembiayaanRumah.objects.filter(
            golongan=golongan
        ).first()

        aturan_form_gagal = AturanPembiayaanRumahForm(
            request.POST,
            instance=aturan_instance,
        )

        if aturan_form_gagal.is_valid():
            aturan_form_gagal.save()
            return redirect("kelola_rumah")

    if request.method == "POST" and request.POST.get("aksi") not in (
        "simpan_aturan",
    ):
        form = RumahForm(
            request.POST,
            request.FILES,
            instance=instance,
        )

        if form.is_valid():
            with transaction.atomic():
                rumah = form.save()

                for foto_tambahan in form.cleaned_data.get(
                    "foto_galeri", []
                ):
                    FotoGaleriRumah.objects.create(
                        rumah=rumah,
                        foto=foto_tambahan,
                    )

            return redirect("kelola_rumah")
    else:
        form = RumahForm(instance=instance)

    semua_rumah = Rumah.objects.select_related(
        "pemilihan__pegawai",
        "pengaju",
    ).all()

    semua_pengajuan = PengajuanRumahUser.objects.select_related(
        "pegawai",
        "rumah_disetujui",
    ).order_by("-tanggal_diajukan")

    filter_pengajuan = request.GET.get("filter_pengajuan", "SEMUA").upper()
    filter_rumah = request.GET.get("filter_rumah", "SEMUA").upper()

    if filter_pengajuan not in {"SEMUA", "DISETUJUI", "DITOLAK", "DITINJAU"}:
        filter_pengajuan = "SEMUA"

    if filter_rumah not in {"SEMUA", "ADMIN"}:
        filter_rumah = "SEMUA"

    daftar_pengajuan = semua_pengajuan
    if filter_pengajuan != "SEMUA":
        daftar_pengajuan = daftar_pengajuan.filter(status=filter_pengajuan)

    daftar_rumah = semua_rumah
    if filter_rumah == "ADMIN":
        daftar_rumah = daftar_rumah.filter(pengaju__isnull=True)

    aturan_forms = []

    for golongan_value, golongan_label in AturanPembiayaanRumah.Golongan.choices:
        aturan = AturanPembiayaanRumah.objects.filter(
            golongan=golongan_value
        ).first()

        if (
            aturan_form_gagal
            and request.POST.get("golongan") == golongan_value
        ):
            aturan_form = aturan_form_gagal
        else:
            aturan_form = AturanPembiayaanRumahForm(
                instance=aturan,
                initial={"golongan": golongan_value} if not aturan else None,
            )

        aturan_forms.append({
            "label": golongan_label,
            "form": aturan_form,
        })

    return render(
        request,
        "admin/kelola_rumah.html",
        {
            "form": form,
            "daftar_rumah": daftar_rumah,
            "rumah_diedit": instance,
            "total_rumah": daftar_rumah.count(),
            "total_tersedia": daftar_rumah.filter(tersedia=True).count(),
            "aturan_forms": aturan_forms,
            "daftar_pengajuan": daftar_pengajuan,
            "filter_pengajuan": filter_pengajuan,
            "filter_rumah": filter_rumah,
        },
    )

@login_required
def detail_rumah_admin(request, rumah_id):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    rumah = get_object_or_404(
        Rumah.objects.select_related("pemilihan__pegawai").prefetch_related("foto_galeri"),
        pk=rumah_id,
    )

    return render(
        request,
        "admin/detail_rumah.html",
        {"rumah": rumah},
    )

@login_required
def aturan_pembiayaan_admin(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    aturan_id = request.POST.get("aturan_id") if request.method == "POST" else None
    instance = None

    if aturan_id:
        instance = AturanPembiayaanRumah.objects.filter(
            pk=aturan_id
        ).first()

        if not instance:
            return HttpResponseForbidden("Aturan pembiayaan tidak ditemukan.")

    if request.method == "POST":
        form = AturanPembiayaanRumahForm(
            request.POST,
            instance=instance,
        )

        if form.is_valid():
            form.save()
            return redirect("aturan_pembiayaan_admin")
    else:
        form = AturanPembiayaanRumahForm(instance=instance)

    daftar_aturan = AturanPembiayaanRumah.objects.all()

    return render(
        request,
        "admin/aturan_pembiayaan.html",
        {
            "form": form,
            "daftar_aturan": daftar_aturan,
            "aturan_diedit": instance,
        },
    )


@login_required
def rekap_karyawan(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    kata_kunci = request.GET.get("q", "").strip()
    filter_pembiayaan = request.GET.get("pembiayaan", "").strip()

    pegawai_list = Pegawai.objects.filter(
        jenis_akun=Pegawai.JenisAkun.USER
    ).select_related(
        "rincian_pembiayaan_rumah",
        "pembiayaan_rumah",
    ).order_by("id_karyawan")

    if kata_kunci:
        pegawai_list = pegawai_list.filter(
            Q(id_karyawan__icontains=kata_kunci)
            | Q(nama_lengkap__icontains=kata_kunci)
        )

    hasil = []

    for pegawai in pegawai_list:
        pembiayaan_baru = getattr(
            pegawai, "rincian_pembiayaan_rumah", None
        )
        pembiayaan_lama = getattr(
            pegawai, "pembiayaan_rumah", None
        )

        pembiayaan = None

        if (
            pembiayaan_baru
            and pembiayaan_baru.status in (
                RincianPembiayaanRumah.Status.AKTIF,
                RincianPembiayaanRumah.Status.LUNAS,
            )
        ):
            pembiayaan = pembiayaan_baru
        elif (
            pembiayaan_lama
            and pembiayaan_lama.status in (
                PembiayaanRumah.Status.AKTIF,
                PembiayaanRumah.Status.LUNAS,
            )
        ):
            pembiayaan = pembiayaan_lama

        if filter_pembiayaan == "ADA" and not pembiayaan:
            continue
        if filter_pembiayaan == "BELUM" and pembiayaan:
            continue

        if pembiayaan is not None and pembiayaan is pembiayaan_baru:
            periode_awal_pembiayaan = pembiayaan_baru.tanggal_jatuh_tempo_pertama.replace(day=1)
        elif pembiayaan is not None and pembiayaan is pembiayaan_lama:
            periode_awal_pembiayaan = pembiayaan_lama.tanggal_dibuat.date().replace(day=1)
        else:
            periode_awal_pembiayaan = None

        pembayaran_lunas = PembayaranCicilan.objects.filter(
            pegawai=pegawai,
            status=PembayaranCicilan.Status.LUNAS,
        )
        if periode_awal_pembiayaan:
            pembayaran_lunas = pembayaran_lunas.filter(
                periode__gte=periode_awal_pembiayaan
            )
        else:
            pembayaran_lunas = pembayaran_lunas.none()

        jumlah_lunas = pembayaran_lunas.count()
        total_dibayar_karyawan = sum(
            (item.jumlah_bayar for item in pembayaran_lunas),
            Decimal("0.00"),
        )
        total_dibayar_perusahaan = sum(
            (item.jumlah_subsidi_perusahaan for item in pembayaran_lunas),
            Decimal("0.00"),
        )
        total_dibayar = (
            total_dibayar_karyawan + total_dibayar_perusahaan
        )

        tenor = pembiayaan.tenor_bulan if pembiayaan else 0

        hasil.append({
            "pegawai": pegawai,
            "pembiayaan": pembiayaan,
            "jumlah_lunas": jumlah_lunas,
            "sisa_cicilan": max(0, tenor - jumlah_lunas),
            "total_dibayar_karyawan": total_dibayar_karyawan,
            "total_dibayar_perusahaan": total_dibayar_perusahaan,
            "total_dibayar": total_dibayar,
        })

    return render(
        request,
        "admin/rekap_karyawan.html",
        {
            "daftar_rekap": hasil,
            "kata_kunci": kata_kunci,
            "filter_pembiayaan": filter_pembiayaan,
            "total_karyawan": len(hasil),
            "total_memiliki_pembiayaan": sum(
                1 for item in hasil if item["pembiayaan"]
            ),
            "total_belum_memiliki_pembiayaan": sum(
                1 for item in hasil if not item["pembiayaan"]
            ),
        },
    )


@login_required
def detail_rekap_karyawan(request, pegawai_id):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    pegawai = get_object_or_404(
        Pegawai,
        pk=pegawai_id,
        jenis_akun=Pegawai.JenisAkun.USER,
    )

    pembiayaan_baru = getattr(
        pegawai, "rincian_pembiayaan_rumah", None
    )
    pembiayaan_lama = getattr(
        pegawai, "pembiayaan_rumah", None
    )

    pembiayaan = None

    if (
        pembiayaan_baru
        and pembiayaan_baru.status in (
            RincianPembiayaanRumah.Status.AKTIF,
            RincianPembiayaanRumah.Status.LUNAS,
        )
    ):
        pembiayaan = pembiayaan_baru
    elif (
        pembiayaan_lama
        and pembiayaan_lama.status in (
            PembiayaanRumah.Status.AKTIF,
            PembiayaanRumah.Status.LUNAS,
        )
    ):
        pembiayaan = pembiayaan_lama

    pemilihan_rumah = getattr(
        pegawai, "pemilihan_rumah", None
    )
    rumah_dipilih = (
        pemilihan_rumah.rumah
        if pemilihan_rumah else None
    )

    if pembiayaan is not None and pembiayaan is pembiayaan_baru:
        periode_awal_pembiayaan = pembiayaan_baru.tanggal_jatuh_tempo_pertama.replace(day=1)
    elif pembiayaan is not None and pembiayaan is pembiayaan_lama:
        periode_awal_pembiayaan = pembiayaan_lama.tanggal_dibuat.date().replace(day=1)
    else:
        periode_awal_pembiayaan = None

    riwayat_pembayaran = PembayaranCicilan.objects.filter(
        pegawai=pegawai
    )
    if periode_awal_pembiayaan:
        riwayat_pembayaran = riwayat_pembayaran.filter(
            periode__gte=periode_awal_pembiayaan
        )
    else:
        riwayat_pembayaran = riwayat_pembayaran.none()

    riwayat_pembayaran = riwayat_pembayaran.order_by("-periode")

    pembayaran_lunas = riwayat_pembayaran.filter(
        status=PembayaranCicilan.Status.LUNAS
    )

    jumlah_lunas = pembayaran_lunas.count()

    total_dibayar_karyawan = sum(
        (item.jumlah_bayar for item in pembayaran_lunas),
        Decimal("0.00"),
    )
    total_dibayar_perusahaan = sum(
        (item.jumlah_subsidi_perusahaan for item in pembayaran_lunas),
        Decimal("0.00"),
    )
    total_dibayar = (
        total_dibayar_karyawan + total_dibayar_perusahaan
    )

    if pembiayaan_baru:
        cicilan_bulanan = pembiayaan_baru.cicilan_total_bulanan
        potongan_karyawan = pembiayaan_baru.potongan_karyawan
        subsidi_perusahaan = pembiayaan_baru.subsidi_perusahaan
        jumlah_cicilan = pembiayaan_baru.jumlah_cicilan

    elif pembiayaan_lama:
        cicilan_bulanan = pembiayaan_lama.cicilan_bulanan
        potongan_karyawan = pembiayaan_lama.potongan_karyawan
        subsidi_perusahaan = pembiayaan_lama.subsidi_perusahaan
        jumlah_cicilan = pembiayaan_lama.tenor_bulan

    else:
        cicilan_bulanan = Decimal("0.00")
        potongan_karyawan = Decimal("0.00")
        subsidi_perusahaan = Decimal("0.00")
        jumlah_cicilan = 0

    if cicilan_bulanan > 0:
        persentase_karyawan = (
            potongan_karyawan / cicilan_bulanan * Decimal("100")
        )
        persentase_perusahaan = (
            subsidi_perusahaan / cicilan_bulanan * Decimal("100")
        )
    else:
        persentase_karyawan = Decimal("0.00")
        persentase_perusahaan = Decimal("0.00")

    return render(
        request,
        "admin/detail_rekap_karyawan.html",
        {
            "pegawai": pegawai,
            "pemilihan_rumah": pemilihan_rumah,
            "rumah_dipilih": rumah_dipilih,
            "pembiayaan": pembiayaan,
            "pembiayaan_baru": pembiayaan_baru,
            "cicilan_bulanan": cicilan_bulanan,
            "potongan_karyawan": potongan_karyawan,
            "subsidi_perusahaan": subsidi_perusahaan,
            "persentase_karyawan": persentase_karyawan,
            "persentase_perusahaan": persentase_perusahaan,
            "jumlah_cicilan": jumlah_cicilan,
            "jumlah_lunas": jumlah_lunas,
            "sisa_cicilan": max(0, jumlah_cicilan - jumlah_lunas),
            "total_dibayar_karyawan": total_dibayar_karyawan,
            "total_dibayar_perusahaan": total_dibayar_perusahaan,
            "total_dibayar": total_dibayar,
            "riwayat_pembayaran": riwayat_pembayaran,
        },
    )


@login_required
def laporan_tahunan(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    tahun_sekarang = timezone.localdate().year
    tahun_input = request.GET.get("tahun", str(tahun_sekarang))

    try:
        tahun = int(tahun_input)
        if tahun < 2000 or tahun > tahun_sekarang + 1:
            raise ValueError
    except (TypeError, ValueError):
        tahun = tahun_sekarang

    kata_kunci = request.GET.get("q", "").strip()

    pembayaran = PembayaranCicilan.objects.filter(
        periode__year=tahun
    ).select_related("pegawai").order_by(
        "periode", "pegawai__id_karyawan"
    )

    if kata_kunci:
        pembayaran = pembayaran.filter(
            Q(pegawai__id_karyawan__icontains=kata_kunci)
            | Q(pegawai__nama_lengkap__icontains=kata_kunci)
        )

    nama_bulan = [
        "Januari", "Februari", "Maret", "April",
        "Mei", "Juni", "Juli", "Agustus",
        "September", "Oktober", "November", "Desember",
    ]

    daftar_bulan = []
    for nomor in range(1, 13):
        data_bulan = list(
            pembayaran.filter(periode__month=nomor)
        )

        data_lunas = [
            item for item in data_bulan
            if item.status == PembayaranCicilan.Status.LUNAS
        ]

        jumlah_lunas = len(data_lunas)
        jumlah_belum_lunas = len(data_bulan) - jumlah_lunas

        total_karyawan = sum(
            (item.jumlah_bayar for item in data_bulan),
            Decimal("0.00"),
        )
        total_perusahaan = sum(
            (item.jumlah_subsidi_perusahaan for item in data_bulan),
            Decimal("0.00"),
        )
        total_pembayaran = total_karyawan + total_perusahaan

        total_lunas_karyawan = sum(
            (item.jumlah_bayar for item in data_lunas),
            Decimal("0.00"),
        )
        total_lunas_perusahaan = sum(
            (item.jumlah_subsidi_perusahaan for item in data_lunas),
            Decimal("0.00"),
        )
        total_lunas = total_lunas_karyawan + total_lunas_perusahaan

        daftar_bulan.append({
            "nomor": nomor,
            "nama": nama_bulan[nomor - 1],
            "data": data_bulan,
            "jumlah_data": len(data_bulan),
            "jumlah_lunas": jumlah_lunas,
            "jumlah_belum_lunas": jumlah_belum_lunas,
            "total_karyawan": total_karyawan,
            "total_perusahaan": total_perusahaan,
            "total_pembayaran": total_pembayaran,
            "total_lunas_karyawan": total_lunas_karyawan,
            "total_lunas_perusahaan": total_lunas_perusahaan,
            "total_lunas": total_lunas,
        })

    tahun_tersedia = list(
        PembayaranCicilan.objects.dates("periode", "year")
    )
    daftar_tahun = sorted(
        {item.year for item in tahun_tersedia} | {tahun_sekarang},
        reverse=True,
    )

    return render(
        request,
        "admin/laporan_tahunan.html",
        {
            "tahun": tahun,
            "daftar_tahun": daftar_tahun,
            "kata_kunci": kata_kunci,
            "daftar_bulan": daftar_bulan,
            "total_transaksi": sum(b["jumlah_data"] for b in daftar_bulan),
            "total_lunas": sum(b["jumlah_lunas"] for b in daftar_bulan),
            "total_belum_lunas": sum(
                b["jumlah_belum_lunas"] for b in daftar_bulan
            ),
            "total_nominal_lunas": sum(
                (b["total_lunas"] for b in daftar_bulan),
                Decimal("0.00"),
            ),
            "total_nominal_lunas_karyawan": sum(
                (b["total_lunas_karyawan"] for b in daftar_bulan),
                Decimal("0.00"),
            ),
            "total_nominal_lunas_perusahaan": sum(
                (b["total_lunas_perusahaan"] for b in daftar_bulan),
                Decimal("0.00"),
            ),
        },
    )


@login_required
def laporan_pelunasan(request):
    if request.user.is_superuser:
        return redirect("superuser_dashboard")

    if (
        not request.user.employee
        or request.user.employee.jenis_akun != Pegawai.JenisAkun.ADMIN
    ):
        return HttpResponseForbidden("Akses hanya untuk ADMIN.")

    tanggal_sekarang = timezone.localdate()
    periode_sekarang = tanggal_sekarang.replace(day=1)
    kata_kunci = request.GET.get("q", "").strip()

    pembiayaan_aktif = {}

    # Prioritas pertama: pembiayaan katalog.
    for item in RincianPembiayaanRumah.objects.filter(
        status__in=[
            RincianPembiayaanRumah.Status.AKTIF,
            RincianPembiayaanRumah.Status.LUNAS,
        ]
    ):
        periode_awal = item.tanggal_jatuh_tempo_pertama.replace(day=1)

        pembiayaan_aktif[item.pegawai_id] = {
            "mulai": periode_awal,
            "tenor": item.tenor_bulan,
        }

    # Pembiayaan manual hanya digunakan jika tidak ada pembiayaan katalog.
    for item in PembiayaanRumah.objects.filter(
        status__in=[
            PembiayaanRumah.Status.AKTIF,
            PembiayaanRumah.Status.LUNAS,
        ]
    ):
        periode_awal = item.tanggal_dibuat.date().replace(day=1)

        pembiayaan_aktif.setdefault(
            item.pegawai_id,
            {
                "mulai": periode_awal,
                "tenor": item.tenor_bulan,
            },
        )

    pembayaran = PembayaranCicilan.objects.select_related(
        "pegawai"
    ).order_by("-periode", "pegawai__nama_lengkap")

    if kata_kunci:
        pembayaran = pembayaran.filter(
            Q(pegawai__id_karyawan__icontains=kata_kunci)
            | Q(pegawai__nama_lengkap__icontains=kata_kunci)
        )

    daftar_lunas = []
    daftar_tunggakan = []

    for item in pembayaran:
        pembiayaan = pembiayaan_aktif.get(item.pegawai_id)

        if not pembiayaan:
            continue

        periode_awal = pembiayaan["mulai"]
        tenor = pembiayaan["tenor"]

        # Menghitung batas akhir periode berdasarkan tenor.
        indeks_bulan_akhir = (
            periode_awal.year * 12
            + periode_awal.month - 1
            + tenor
        )
        tahun_akhir, bulan_akhir_nol = divmod(
            indeks_bulan_akhir, 12
        )
        periode_akhir = date(
            tahun_akhir,
            bulan_akhir_nol + 1,
            1,
        )

        # Hanya transaksi dalam rentang pembiayaan yang dihitung.
        if not (periode_awal <= item.periode < periode_akhir):
            continue

        if item.status == PembayaranCicilan.Status.LUNAS:
            daftar_lunas.append(item)
            continue

        if item.status != PembayaranCicilan.Status.BELUM_LUNAS:
            continue

        # Periode berjalan dan periode mendatang bukan tunggakan.
        if item.periode >= periode_sekarang:
            continue

        daftar_tunggakan.append(item)

    total_lunas_karyawan = sum(
        (item.jumlah_bayar for item in daftar_lunas),
        Decimal("0.00"),
    )
    total_lunas_perusahaan = sum(
        (item.jumlah_subsidi_perusahaan for item in daftar_lunas),
        Decimal("0.00"),
    )
    total_lunas = total_lunas_karyawan + total_lunas_perusahaan

    total_tunggakan_karyawan = sum(
        (item.jumlah_bayar for item in daftar_tunggakan),
        Decimal("0.00"),
    )
    total_tunggakan_perusahaan = sum(
        (item.jumlah_subsidi_perusahaan for item in daftar_tunggakan),
        Decimal("0.00"),
    )
    total_tunggakan = (
        total_tunggakan_karyawan + total_tunggakan_perusahaan
    )

    return render(
        request,
        "admin/laporan_pelunasan.html",
        {
            "daftar_lunas": daftar_lunas,
            "daftar_tunggakan": daftar_tunggakan,
            "kata_kunci": kata_kunci,
            "jumlah_lunas": len(daftar_lunas),
            "jumlah_tunggakan": len(daftar_tunggakan),
            "total_lunas_karyawan": total_lunas_karyawan,
            "total_lunas_perusahaan": total_lunas_perusahaan,
            "total_lunas": total_lunas,
            "total_tunggakan_karyawan": total_tunggakan_karyawan,
            "total_tunggakan_perusahaan": total_tunggakan_perusahaan,
            "total_tunggakan": total_tunggakan,
        },
    )





def password_reset_direct(request):
    email = ""
    id_karyawan = ""
    error = ""

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        id_karyawan = request.POST.get("id_karyawan", "").strip()
        password = request.POST.get("new_password", "")
        confirm_password = request.POST.get("confirm_password", "")

        user = CustomUser.objects.select_related("employee").filter(
            email__iexact=email,
            employee__id_karyawan__iexact=id_karyawan,
        ).first()

        if not user:
            error = "Email atau ID karyawan tidak sesuai."
        elif not password:
            error = "Password baru wajib diisi."
        elif password != confirm_password:
            error = "Konfirmasi password tidak sama."
        else:
            try:
                validate_password(password, user)
            except ValidationError as exc:
                error = " ".join(exc.messages)
            else:
                user.set_password(password)
                user.save(update_fields=["password"])
                return redirect("login")

    return render(
        request,
        "registration/password_reset.html",
        {
            "email": email,
            "id_karyawan": id_karyawan,
            "error": error,
        },
    )