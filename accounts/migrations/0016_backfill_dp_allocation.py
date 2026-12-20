from decimal import Decimal
from django.db import migrations


def isi_pembagian_dp(apps, schema_editor):
    PembiayaanManual = apps.get_model("accounts", "PembiayaanRumah")
    PembiayaanKatalog = apps.get_model("accounts", "RincianPembiayaanRumah")

    for model in (PembiayaanManual, PembiayaanKatalog):
        for item in model.objects.all().iterator():
            bagian_karyawan = (
                item.uang_muka * Decimal("0.40")
            ).quantize(Decimal("0.01"))

            bagian_perusahaan = item.uang_muka - bagian_karyawan

            model.objects.filter(pk=item.pk).update(
                uang_muka_karyawan=bagian_karyawan,
                uang_muka_perusahaan=bagian_perusahaan,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0015_pembayarancicilan_jumlah_subsidi_perusahaan_and_more"),
    ]

    operations = [
        migrations.RunPython(
            isi_pembagian_dp,
            migrations.RunPython.noop,
        ),
    ]
