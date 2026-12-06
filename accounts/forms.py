
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Pegawai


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
