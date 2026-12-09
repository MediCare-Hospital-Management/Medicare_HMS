from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.password_validation import validate_password
from .models import (
    AppointmentSession,
    Booking,
    Doctor,
    Patient,
    SystemSetting,
)


class PatientRegistrationForm(UserCreationForm):
    """FR1: Patient self-registration with personal details."""
    email = forms.EmailField(required=True)
    nic = forms.CharField(max_length=20, label="NIC / National ID")
    phone_number = forms.CharField(max_length=20, required=False)

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_nic(self):
        nic = self.cleaned_data['nic']
        if Patient.objects.filter(nic=nic).exists():
            raise forms.ValidationError("This NIC is already registered.")
        return nic

    def save(self, commit=True):
        user = super().save(commit=commit)
        Patient.objects.create(
            user=user,
            nic=self.cleaned_data['nic'],
            phone_number=self.cleaned_data.get('phone_number', ''),
        )
        return user


class AppointmentSessionForm(forms.ModelForm):
    """FR2: Doctor creates/edits a session. clean() on the model
    enforces the no-overlap rule; this form just surfaces the error."""

    class Meta:
        model = AppointmentSession
        fields = ['session_date', 'start_time', 'end_time', 'max_capacity']
        widgets = {
            'session_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = []  # patient & session are set in the view, not the form


class _UserContactMixin(forms.Form):
    """Shared user name/email fields and email uniqueness check for profile forms."""
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)

    def _init_user_fields(self, user):
        self._target_user = user
        self.fields['first_name'].initial = user.first_name
        self.fields['last_name'].initial = user.last_name
        self.fields['email'].initial = user.email

    def clean_email(self):
        email = self.cleaned_data['email']
        qs = User.objects.filter(email=email)
        if getattr(self, '_target_user', None):
            qs = qs.exclude(pk=self._target_user.pk)
        if qs.exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def _save_user_fields(self):
        user = self._target_user
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.email = self.cleaned_data['email']
        user.save(update_fields=['first_name', 'last_name', 'email'])


class PatientProfileForm(_UserContactMixin, forms.ModelForm):
    """FR6: Patient updates personal and contact details."""

    class Meta:
        model = Patient
        fields = ['phone_number', 'date_of_birth', 'gender', 'address']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self._init_user_fields(user)

    def save(self, commit=True):
        patient = super().save(commit=commit)
        if commit and getattr(self, '_target_user', None):
            self._save_user_fields()
        return patient


class DoctorProfileForm(_UserContactMixin, forms.ModelForm):
    """FR4: Doctor updates personal profile, contact info, bio, and photo."""

    class Meta:
        model = Doctor
        fields = ['specialty', 'phone_number', 'bio', 'profile_picture']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self._init_user_fields(user)

    def save(self, commit=True):
        doctor = super().save(commit=commit)
        if commit and getattr(self, '_target_user', None):
            self._save_user_fields()
        return doctor


class BookingUpdateForm(forms.ModelForm):
    """Doctor updates consultation notes and appointment status."""

    class Meta:
        model = Booking
        fields = ['status', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Diagnosis, prescription, or follow-up notes'}),
        }


class AdminCreateDoctorForm(forms.Form):
    """FR4 / FR7: Admin creates a doctor User + Doctor profile in one step."""
    username = forms.CharField(max_length=150)
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)
    specialty = forms.CharField(max_length=100)
    phone_number = forms.CharField(max_length=20, required=False)
    bio = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}), required=False)
    profile_picture = forms.ImageField(required=False)

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_password(self):
        password = self.cleaned_data['password']
        validate_password(password)
        return password

    def save(self):
        user = User.objects.create_user(
            username=self.cleaned_data['username'],
            first_name=self.cleaned_data['first_name'],
            last_name=self.cleaned_data['last_name'],
            email=self.cleaned_data['email'],
            password=self.cleaned_data['password'],
        )
        return Doctor.objects.create(
            user=user,
            specialty=self.cleaned_data['specialty'],
            phone_number=self.cleaned_data.get('phone_number', ''),
            bio=self.cleaned_data.get('bio', ''),
            profile_picture=self.cleaned_data.get('profile_picture'),
            is_active_doctor=True,
        )


class AdminEditDoctorForm(_UserContactMixin, forms.ModelForm):
    """FR4 / FR7: Admin updates an existing doctor profile."""

    class Meta:
        model = Doctor
        fields = ['specialty', 'phone_number', 'bio', 'profile_picture']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self._init_user_fields(self.instance.user)

    def save(self, commit=True):
        doctor = super().save(commit=commit)
        if commit and getattr(self, '_target_user', None):
            self._save_user_fields()
        return doctor


class AdminSessionForm(forms.ModelForm):
    """FR5 / Admin Flowchart: Admin schedules a session for an active doctor."""

    class Meta:
        model = AppointmentSession
        fields = ['doctor', 'session_date', 'start_time', 'end_time', 'max_capacity']
        widgets = {
            'session_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['doctor'].queryset = Doctor.objects.filter(is_active_doctor=True).select_related('user')


class SystemSettingForm(forms.ModelForm):
    """FR5 / FR8: Admin configures global session defaults and retention policy."""

    class Meta:
        model = SystemSetting
        fields = ['hospital_name', 'default_max_capacity', 'retention_years']

    def clean_retention_years(self):
        years = self.cleaned_data['retention_years']
        if years < 5:
            raise forms.ValidationError("Hospital retention policy requires at least 5 years (FR8).")
        return years
