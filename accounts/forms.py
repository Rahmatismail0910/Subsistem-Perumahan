
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Pegawai, PembiayaanRumah, Rumah, AturanPembiayaanRumah, PengajuanRumahUser


CustomUser = get_user_model()


class RegistrationForm(UserCreationForm):

    nama_lengkap = forms.CharField(
        label="Nama Lengkap",
        widget=forms.TextInput(attrs={
            "placeholder": "Masukkan nama lengkap sesuai data pegawai",
            "autocomplete": "name",
        })
    )

    employee_id = forms.CharField(
        label="ID Karyawan",
        widget=forms.TextInput(attrs={
            "placeholder": "Masukkan ID Karyawan",
            "autocomplete": "off",
        })
    )

    email = forms.EmailField(
        label="Alamat Email",
        widget=forms.EmailInput(attrs={
            "placeholder": "Masukkan alamat email aktif",
            "autocomplete": "email",
        })
    )

    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            "placeholder": "Masukkan password",
            "autocomplete": "new-password",
        })
    )

    password2 = forms.CharField(
        label="Konfirmasi Password",
        widget=forms.PasswordInput(attrs={
            "placeholder": "Masukkan kembali password",
            "autocomplete": "new-password",
        })
    )


    class UserRekeningForm(forms.ModelForm):

        class Meta:
            model = Pegawai
            fields = (
                "nama_bank",
                "nomor_rekening",
            )
            labels = {
                "nama_bank": "Nama Bank",
                "nomor_rekening": "Nomor Rekening",
            }
            widgets = {
                "nama_bank": forms.TextInput(attrs={
                    "placeholder": "Contoh: BRI, BNI, Mandiri",
                    "autocomplete": "off",
                }),
                "nomor_rekening": forms.TextInput(attrs={
                    "placeholder": "Masukkan nomor rekening",
                    "autocomplete": "off",
                    "inputmode": "numeric",
                }),
            }

        def clean_nama_bank(self):
            nama_bank = self.cleaned_data["nama_bank"].strip()
            return nama_bank

        def clean_nomor_rekening(self):
            nomor_rekening = self.cleaned_data["nomor_rekening"].strip()
            return nomor_rekening

    class Meta:
        model = CustomUser
        fields = (
            "nama_lengkap",
            "employee_id",
            "email",
            "password1",
            "password2",
        )

    def clean(self):
        cleaned_data = super().clean()

        nama = cleaned_data.get("nama_lengkap")
        employee_id = cleaned_data.get("employee_id")
        email = cleaned_data.get("email")

        if not nama or not employee_id:
            return cleaned_data

        try:
            employee = Pegawai.objects.get(
                id_karyawan=employee_id,
                nama_lengkap__iexact=nama.strip(),
            )
        except Pegawai.DoesNotExist:
            self.add_error(
                "employee_id",
                "Nama lengkap atau ID Karyawan tidak sesuai dengan data pegawai."
            )
            return cleaned_data

        if not employee.status_aktif:
            self.add_error(
                "employee_id",
                "Pegawai tidak aktif dan tidak dapat mendaftar."
            )

        if hasattr(employee, "user_account"):
            self.add_error(
                "employee_id",
                "Pegawai ini sudah memiliki akun."
            )

        if email and CustomUser.objects.filter(email__iexact=email).exists():
            self.add_error(
                "email",
                "Email ini sudah digunakan oleh akun lain."
            )

        self.employee = employee

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)

        user.username = self.cleaned_data["employee_id"]
        user.employee = self.employee

        if commit:
            user.save()

        return user

class UserRekeningForm(forms.ModelForm):

    class Meta:
        model = Pegawai
        fields = (
            "nama_bank",
            "nomor_rekening",
        )
        labels = {
            "nama_bank": "Nama Bank",
            "nomor_rekening": "Nomor Rekening",
        }
        widgets = {
            "nama_bank": forms.TextInput(attrs={
                "placeholder": "Contoh: BRI, BNI, Mandiri",
                "autocomplete": "off",
            }),
            "nomor_rekening": forms.TextInput(attrs={
                "placeholder": "Masukkan nomor rekening",
                "autocomplete": "off",
                "inputmode": "numeric",
            }),
        }

    def clean_nama_bank(self):
        return self.cleaned_data["nama_bank"].strip()

    def clean_nomor_rekening(self):
        return self.cleaned_data["nomor_rekening"].strip()



class PembiayaanRumahForm(forms.ModelForm):

    class Meta:
        model = PembiayaanRumah
        fields = (
            "pegawai",
            "harga_rumah",
            "uang_muka",
            "tenor_bulan",
        )
        labels = {
            "pegawai": "Pegawai",
            "harga_rumah": "Harga Rumah (Rp)",
            "uang_muka": "Uang Muka (Rp)",
            "tenor_bulan": "Tenor Pembiayaan (Bulan)",
        }
        widgets = {
            "pegawai": forms.Select(attrs={
                "class": "form-control",
            }),
            "harga_rumah": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "0.01",
                "placeholder": "Masukkan harga rumah",
            }),
            "uang_muka": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
                "placeholder": "Masukkan uang muka",
            }),
            "tenor_bulan": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "1",
                "placeholder": "Contoh: 120",
            }),
        }

    def clean_harga_rumah(self):
        harga = self.cleaned_data.get("harga_rumah")

        if harga is not None and harga <= 0:
            raise forms.ValidationError(
                "Harga rumah harus lebih dari nol."
            )

        return harga

    def clean_uang_muka(self):
        uang_muka = self.cleaned_data.get("uang_muka")
        harga = self.cleaned_data.get("harga_rumah")

        if uang_muka is not None and uang_muka < 0:
            raise forms.ValidationError(
                "Uang muka tidak boleh negatif."
            )

        if (
            uang_muka is not None
            and harga is not None
            and uang_muka >= harga
        ):
            raise forms.ValidationError(
                "Uang muka harus lebih kecil daripada harga rumah."
            )

        return uang_muka

    def clean_tenor_bulan(self):
        tenor = self.cleaned_data.get("tenor_bulan")

        if tenor is not None and tenor <= 0:
            raise forms.ValidationError(
                "Tenor pembiayaan harus lebih dari nol bulan."
            )

        return tenor

    def __init__(self, *args, pegawai_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pegawai"].queryset = (
            pegawai_queryset
            if pegawai_queryset is not None
            else Pegawai.objects.none()
        )


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            "widget",
            MultipleFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
        )
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if not data:
            return []

        if isinstance(data, (list, tuple)):
            return [
                super(MultipleFileField, self).clean(item, initial)
                for item in data
            ]

        return [super(MultipleFileField, self).clean(data, initial)]


class RumahForm(forms.ModelForm):
    foto = forms.ImageField(
        label="Foto Utama Rumah (Tampak Depan)",
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": "image/*",
        }),
    )

    foto_galeri = MultipleFileField(
        label="Foto Tambahan Rumah (Interior dan Bagian Lainnya)",
        required=False,
    )

    class Meta:
        model = Rumah
        fields = (
            "nama_rumah",
            "tipe_rumah",
            "deskripsi",
            "nama_pemilik",
            "telepon_pemilik",
            "alamat",
            "harga",
            "luas_tanah",
            "luas_bangunan",
            "jumlah_kamar_tidur",
            "jumlah_kamar_mandi",
            "fasilitas",
            "foto",
            "tersedia",
        )
        labels = {
            "nama_rumah": "Nama Rumah",
            "tipe_rumah": "Tipe Rumah",
            "deskripsi": "Deskripsi Rumah",
            "nama_pemilik": "Nama Pemilik Rumah",
            "telepon_pemilik": "Nomor Telepon Pemilik",
            "alamat": "Alamat Lengkap Rumah",
            "harga": "Harga Rumah (Rp)",
            "luas_tanah": "Luas Tanah (m?)",
            "luas_bangunan": "Luas Bangunan (m?)",
            "jumlah_kamar_tidur": "Jumlah Kamar Tidur",
            "jumlah_kamar_mandi": "Jumlah Kamar Mandi",
            "fasilitas": "Fasilitas Rumah",
            "foto": "Foto Utama Rumah (Tampak Depan)",
            "tersedia": "Status Ketersediaan",
        }
        widgets = {
            "nama_rumah": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Contoh: Rumah Melati",
            }),
            "tipe_rumah": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Contoh: Tipe 36",
            }),
            "deskripsi": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
            }),
            "nama_pemilik": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nama pemilik rumah",
            }),
            "telepon_pemilik": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Contoh: 081234567890",
            }),
            "alamat": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Alamat lengkap rumah",
            }),
            "harga": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "0.01",
            }),
            "luas_tanah": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
            }),
            "luas_bangunan": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
            }),
            "jumlah_kamar_tidur": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
            }),
            "jumlah_kamar_mandi": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
            }),
            "fasilitas": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Contoh: Garasi, taman, air PDAM",
            }),
            "foto": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "tersedia": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def clean_harga(self):
        harga = self.cleaned_data["harga"]
        if harga <= 0:
            raise forms.ValidationError(
                "Harga rumah harus lebih besar dari nol."
            )
        return harga


class PengajuanRumahUserForm(forms.ModelForm):
    foto = forms.ImageField(
        label="Foto Utama Rumah",
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": "image/*",
        }),
    )

    class Meta:
        model = PengajuanRumahUser
        fields = (
            "nama_rumah",
            "tipe_rumah",
            "deskripsi",
            "nama_pemilik",
            "telepon_pemilik",
            "alamat",
            "harga",
            "luas_tanah",
            "luas_bangunan",
            "jumlah_kamar_tidur",
            "jumlah_kamar_mandi",
            "fasilitas",
            "foto",
        )
        labels = {
            "nama_rumah": "Nama Rumah",
            "tipe_rumah": "Tipe Rumah",
            "deskripsi": "Deskripsi Rumah",
            "nama_pemilik": "Nama Pemilik Rumah",
            "telepon_pemilik": "Nomor Telepon Pemilik",
            "alamat": "Alamat Lengkap Rumah",
            "harga": "Harga Rumah (Rp)",
            "luas_tanah": "Luas Tanah (m?)",
            "luas_bangunan": "Luas Bangunan (m?)",
            "jumlah_kamar_tidur": "Jumlah Kamar Tidur",
            "jumlah_kamar_mandi": "Jumlah Kamar Mandi",
            "fasilitas": "Fasilitas Rumah",
            "foto": "Foto Utama Rumah",
        }
        widgets = {
            "nama_rumah": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Contoh: Rumah Melati",
            }),
            "tipe_rumah": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Contoh: Tipe 36",
            }),
            "deskripsi": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
            }),
            "nama_pemilik": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nama pemilik rumah",
            }),
            "telepon_pemilik": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Contoh: 081234567890",
            }),
            "alamat": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Alamat lengkap rumah",
            }),
            "harga": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "0.01",
            }),
            "luas_tanah": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
            }),
            "luas_bangunan": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
            }),
            "jumlah_kamar_tidur": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
            }),
            "jumlah_kamar_mandi": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
            }),
            "fasilitas": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Contoh: Garasi, taman, air PDAM",
            }),
            "foto": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
        }

    def clean_harga(self):
        harga = self.cleaned_data["harga"]
        if harga <= 0:
            raise forms.ValidationError(
                "Harga rumah harus lebih besar dari nol."
            )
        return harga


class AturanPembiayaanRumahForm(forms.ModelForm):

    class Meta:
        model = AturanPembiayaanRumah
        fields = (
            "golongan",
            "persentase_dp",
            "tenor_bulan",
            "tanggal_jatuh_tempo",
        )
        labels = {
            "golongan": "Golongan Karyawan",
            "persentase_dp": "Persentase Uang Muka (%)",
            "tenor_bulan": "Tenor Pembiayaan (Bulan)",
            "tanggal_jatuh_tempo": "Tanggal Jatuh Tempo",
        }
        widgets = {
            "golongan": forms.Select(attrs={
                "class": "form-control",
            }),
            "persentase_dp": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0.01",
                "max": "100",
                "step": "0.01",
            }),
            "tenor_bulan": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "1",
            }),
            "tanggal_jatuh_tempo": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "max": "28",
            }),
        }

    def clean_persentase_dp(self):
        nilai = self.cleaned_data["persentase_dp"]

        if nilai <= 0 or nilai > 100:
            raise forms.ValidationError(
                "Persentase DP harus lebih dari 0 dan maksimal 100."
            )

        return nilai

    def clean_tenor_bulan(self):
        nilai = self.cleaned_data["tenor_bulan"]

        if nilai <= 0:
            raise forms.ValidationError(
                "Tenor pembiayaan harus lebih dari nol bulan."
            )

        return nilai

    def clean_tanggal_jatuh_tempo(self):
        nilai = self.cleaned_data["tanggal_jatuh_tempo"]

        if nilai < 1 or nilai > 28:
            raise forms.ValidationError(
                "Tanggal jatuh tempo harus antara 1 sampai 28."
            )

        return nilai




from django.contrib.auth.forms import SetPasswordForm


class EmployeePasswordResetForm(SetPasswordForm):
    email = forms.EmailField(
        label="Alamat Email",
        widget=forms.EmailInput(attrs={
            "placeholder": "Masukkan email akun",
            "autocomplete": "email",
        }),
    )

    id_karyawan = forms.CharField(
        label="ID Karyawan",
        widget=forms.TextInput(attrs={
            "placeholder": "Masukkan ID karyawan",
            "autocomplete": "off",
        }),
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip()

        if email.casefold() != self.user.email.strip().casefold():
            raise forms.ValidationError(
                "Alamat email tidak sesuai dengan akun pemulihan."
            )

        return email

    def clean_id_karyawan(self):
        id_karyawan = self.cleaned_data["id_karyawan"].strip()
        pegawai = getattr(self.user, "employee", None)

        if (
            pegawai is None
            or id_karyawan.casefold() != pegawai.id_karyawan.strip().casefold()
        ):
            raise forms.ValidationError(
                "ID karyawan tidak sesuai dengan akun pemulihan."
            )

        return id_karyawan