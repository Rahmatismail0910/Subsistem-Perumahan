
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Count
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect
from django.utils import timezone
from datetime import date

from .forms import RegistrationForm, UserRekeningForm
from .models import Pegawai, CustomUser, PembayaranCicilan
from django.db.models.functions import Lower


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

    context = {
        "pegawai": pegawai,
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
    ).order_by("nama_lengkap")

    jumlah_pegawai = daftar_pegawai.count()

    # Periode bulan berjalan
    periode_sekarang = tanggal_sekarang.replace(day=1)

    # Membuat daftar 12 bulan terakhir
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

    # Mengambil jumlah karyawan unik yang lunas setiap bulan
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

    # Menghitung status pembayaran bulan ini
    pembayaran_lunas = (
        PembayaranCicilan.objects.filter(
            pegawai__in=daftar_pegawai,
            periode=periode_sekarang,
            status=PembayaranCicilan.Status.LUNAS,
        )
        .values("pegawai_id")
        .distinct()
        .count()
    )

    pembayaran_belum_lunas = max(
        jumlah_pegawai - pembayaran_lunas,
        0,
    )

    total_pegawai = jumlah_pegawai
    kata_kunci = request.GET.get("q", "").strip()

    daftar_pegawai_tampil = daftar_pegawai

    if kata_kunci:
        daftar_pegawai_tampil = (
            daftar_pegawai
            .annotate(nama_lower=Lower("nama_lengkap"))
            .filter(nama_lower__startswith=kata_kunci.lower())
        )
    context = {
        "total_pegawai": total_pegawai,
        "kata_kunci": kata_kunci,
        "daftar_pegawai": daftar_pegawai_tampil,
        "jumlah_pegawai": daftar_pegawai_tampil.count(),
        "tahun_sekarang": tanggal_sekarang.year,
        "chart_bulanan_labels": chart_bulanan_labels,
        "chart_bulanan_values": chart_bulanan_values,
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
        daftar_pegawai = (
            daftar_pegawai
            .annotate(nama_lower=Lower("nama_lengkap"))
            .filter(nama_lower__startswith=kata_kunci.lower())
        )

    daftar_pegawai = daftar_pegawai.order_by("nama_lengkap")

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
    tanggal_sekarang = timezone.localdate()
    periode_sekarang = tanggal_sekarang.replace(day=1)

    semua_pembayaran = PembayaranCicilan.objects.filter(
        pegawai=pegawai
    ).order_by("-periode", "-tanggal_dibuat")

    notifikasi = []

    # Notifikasi berdasarkan catatan pembayaran yang tersedia.
    for pembayaran in semua_pembayaran:
        if pembayaran.status == PembayaranCicilan.Status.LUNAS:
            notifikasi.append({
                "jenis": "success",
                "judul": "Pembayaran Telah Lunas",
                "pesan": (
                    f"Pembayaran periode "
                    f"{pembayaran.periode.strftime('%B %Y')} "
                    f"sebesar Rp {pembayaran.jumlah_bayar:,.0f} "
                    f"telah tercatat lunas."
                ),
                "tanggal": (
                    pembayaran.tanggal_pembayaran
                    or pembayaran.periode
                ),
            })
        else:
            notifikasi.append({
                "jenis": "warning",
                "judul": "Pembayaran Belum Lunas",
                "pesan": (
                    f"Pembayaran periode "
                    f"{pembayaran.periode.strftime('%B %Y')} "
                    f"belum tercatat lunas."
                ),
                "tanggal": pembayaran.periode,
            })

    # Pengingat informasi jika belum ada catatan periode berjalan.
    pembayaran_bulan_ini = semua_pembayaran.filter(
        periode=periode_sekarang
    ).first()

    if not pembayaran_bulan_ini:
        notifikasi.insert(0, {
            "jenis": "info",
            "judul": "Informasi Pembayaran Bulanan",
            "pesan": (
                "Belum terdapat catatan pembayaran untuk "
                f"periode {periode_sekarang.strftime('%B %Y')}."
            ),
            "tanggal": tanggal_sekarang,
        })

    context = {
        "pegawai": pegawai,
        "notifikasi": notifikasi,
        "jumlah_notifikasi": len(notifikasi),
    }

    return render(
        request,
        "user/notifikasi.html",
        context,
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
    }

    return render(
        request,
        "user/profil.html",
        context,
    )






