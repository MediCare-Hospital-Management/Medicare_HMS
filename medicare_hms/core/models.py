<<<<<<< HEAD
"""Django models for the MediCare hospital management system."""

# pylint: disable=import-error
from django.db import models  # pyright: ignore[reportMissingModuleSource]
=======
"""Domain models for the MediCare HMS core application (patients, doctors, sessions, bookings, audit, and archival)."""

from django.db import models
>>>>>>> origin/develop
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


class Patient(models.Model):
    """Extends the built-in User with patient-specific fields (FR1)."""
    GENDER_CHOICES = [('M', 'Male'), ('F', 'Female'), ('O', 'Other')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='patient_profile')
    nic = models.CharField(max_length=20, unique=True, help_text="National ID Card number")
    phone_number = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True)
    address = models.CharField(max_length=255, blank=True)

    def __str__(self):
        """Return a readable patient display label falling back to username."""
        return f"{self.user.get_full_name() or self.user.username} (Patient)"


class Doctor(models.Model):
    """Extends the built-in User with doctor-specific fields (FR4)."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='doctor_profile')
    specialty = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, blank=True)
    bio = models.TextField(blank=True)
    profile_picture = models.ImageField(upload_to='doctor_photos/', blank=True, null=True)
    is_active_doctor = models.BooleanField(default=True)  # soft-delete flag (FR7)

    def __str__(self):
        """Return a prefixed doctor label with specialty for admin and UI display."""
        return f"Dr. {self.user.get_full_name() or self.user.username} - {self.specialty}"


class AppointmentSession(models.Model):
    """
    A bookable time-slot created by a doctor (FR2).
    Overlap prevention happens in clean() — Django calls this
    automatically when using ModelForm.is_valid(), and we also
    call full_clean() manually in the view as a safety net.
    """
    STATUS_CHOICES = [
        ('open', 'Open'),
        ('full', 'Full'),
        ('cancelled', 'Cancelled'),
    ]

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='sessions')
    session_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    max_capacity = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='open')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['session_date', 'start_time']
        constraints = [
            # Prevent duplicate session start slots for the same doctor on the same date
            models.UniqueConstraint(
                fields=['doctor', 'session_date', 'start_time'],
                name='unique_doctor_slot_start'
            )
        ]

    def clean(self):
        """Custom validation: end > start, and no overlapping sessions."""
        super().clean()

        if self.end_time <= self.start_time:
            raise ValidationError("End time must be after start time.")

        # Check active/full sessions on the same date, excluding self when editing
        overlapping = AppointmentSession.objects.filter(
            doctor=self.doctor,
            session_date=self.session_date,
            status__in=['open', 'full'],
        ).exclude(pk=self.pk)

        for existing in overlapping:
            # Standard overlap test: (StartA < EndB) and (EndA > StartB)
            if self.start_time < existing.end_time and self.end_time > existing.start_time:
                raise ValidationError(
                    f"This session overlaps with an existing session "
                    f"({existing.start_time} - {existing.end_time}) on {existing.session_date}."
                )

    @property
    def booked_count(self):
        """Count only active 'scheduled' bookings toward session capacity."""
        return self.bookings.filter(status='scheduled').count()

    @property
    def is_full(self):
        """Return True once scheduled bookings reach or exceed max_capacity."""
        return self.booked_count >= self.max_capacity

    @property
    def slots_left(self):
        """Return remaining bookable slots, clamped at zero."""
        return max(0, self.max_capacity - self.booked_count)

    def __str__(self):
        """Return a concise doctor, date, and time window summary."""
        return f"{self.doctor} | {self.session_date} {self.start_time}-{self.end_time}"


class Booking(models.Model):
    """A patient's reservation against a session (FR3)."""
    STATUS_CHOICES = [
        ('scheduled', 'Scheduled'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='bookings')
    session = models.ForeignKey(AppointmentSession, on_delete=models.CASCADE, related_name='bookings')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='scheduled')
    notes = models.TextField(blank=True, help_text="Doctor's consultation notes")
    booked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-booked_at']
        constraints = [
            # Enforce at most one booking record per patient per session
            models.UniqueConstraint(fields=['patient', 'session'], name='unique_patient_session_booking')
        ]

    def __str__(self):
        """Return a readable mapping of patient to booked session."""
        return f"{self.patient} -> {self.session}"


class SystemSetting(models.Model):
    """Global hospital system settings and data retention policy (FR5, FR8)."""
    hospital_name = models.CharField(max_length=120, default="MediCare Hospital")
    default_max_capacity = models.PositiveSmallIntegerField(default=10)
    retention_years = models.PositiveSmallIntegerField(default=5)
    last_archival_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        """Return the configured hospital settings label."""
        return f"{self.hospital_name} Settings"

    @classmethod
    def get_solo(cls):
        """Fetch or initialize the singleton SystemSetting row (pk=1)."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class AuditLog(models.Model):
    """Audit trail for administrative and critical system actions (FR4, FR5, FR7)."""
    actor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs'
    )
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=50, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        """Return a timestamped summary of the audited action."""
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.action}"


class ArchivedRecord(models.Model):
    """Archived snapshot of historical sessions/bookings for retention compliance (FR8)."""
    RECORD_TYPE_CHOICES = [
        ('session', 'Appointment Session'),
        ('booking', 'Patient Booking'),
    ]

    record_type = models.CharField(max_length=20, choices=RECORD_TYPE_CHOICES)
    original_id = models.PositiveIntegerField()
    record_date = models.DateField()
    summary = models.TextField()
    archived_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='archived_records'
    )
    archived_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-archived_at']

    def __str__(self):
        """Return the archived record type, original primary key, and record date."""
        return f"{self.get_record_type_display()} #{self.original_id} ({self.record_date})"
