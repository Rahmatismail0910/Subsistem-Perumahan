from django.db import migrations, models
import django.db.models.functions.text


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_pegawai_cicilan_bulanan_pegawai_nama_bank_and_more'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='pegawai',
            options={},
        ),
        migrations.AddIndex(
            model_name='pegawai',
            index=models.Index(
                django.db.models.functions.text.Lower('nama_lengkap'),
                name='pegawai_nama_lower_idx',
            ),
        ),
    ]
