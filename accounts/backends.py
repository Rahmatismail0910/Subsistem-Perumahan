from django.contrib.auth.backends import ModelBackend


class EmployeeActiveBackend(ModelBackend):
    """
    Backend autentikasi yang memastikan pegawai masih aktif.
    Superuser tetap dapat login tanpa relasi Pegawai.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        user = super().authenticate(
            request,
            username=username,
            password=password,
            **kwargs,
        )

        if user is None:
            return None

        if user.is_superuser:
            return user

        employee = user.employee

        if employee is None or not employee.status_aktif:
            return None

        return user
