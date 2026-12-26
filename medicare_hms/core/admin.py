<<<<<<< HEAD
"""Django admin configuration for the Medicare HMS core app."""

from django.contrib import admin  # pylint: disable=import-error
=======
"""Django admin site customizations and ModelAdmin registrations for MediCare HMS."""

from django.contrib import admin
>>>>>>> origin/develop
from .models import (
    ArchivedRecord,
    AppointmentSession,
    AuditLog,
    Booking,
    Doctor,
    Patient,
    SystemSetting,
)

admin.site.site_header = "MediCare HMS Administration"
admin.site.site_title = "MediCare HMS Admin"
admin.site.index_title = "Hospital System Administration"

# Admin Operations
@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    """Admin configuration for searching and filtering patient records."""
    list_display = ('user', 'nic', 'phone_number', 'gender', 'date_of_birth')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'nic')
    list_filter = ('gender',)


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    """Admin configuration for doctor profiles and inline active-status toggling."""
    list_display = ('user', 'specialty', 'phone_number', 'is_active_doctor')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'specialty')
    list_filter = ('specialty', 'is_active_doctor')
    list_editable = ('is_active_doctor',)


class BookingInline(admin.TabularInline):
    """Lets an admin see/manage bookings directly from a session page."""
    model = Booking
    extra = 0
    readonly_fields = ('patient', 'booked_at')


@admin.register(AppointmentSession)
class AppointmentSessionAdmin(admin.ModelAdmin):
    """Admin configuration for consultation sessions with inline bookings."""
    list_display = ('doctor', 'session_date', 'start_time', 'end_time', 'max_capacity', 'status')
    list_filter = ('status', 'session_date', 'doctor')
    date_hierarchy = 'session_date'
    inlines = [BookingInline]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    """Admin configuration for inspecting individual patient bookings."""
    list_display = ('patient', 'session', 'status', 'booked_at')
    list_filter = ('status',)
    search_fields = ('patient__user__username', 'patient__nic')


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    """Admin configuration for global hospital defaults and retention settings."""
    list_display = ('hospital_name', 'default_max_capacity', 'retention_years', 'last_archival_at')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Admin configuration for reviewing administrative audit trail entries."""
    list_display = ('created_at', 'actor', 'action', 'target_type', 'target_id')
    list_filter = ('action', 'target_type')
    search_fields = ('action', 'details', 'actor__username')


@admin.register(ArchivedRecord)
class ArchivedRecordAdmin(admin.ModelAdmin):
    """Admin configuration for browsing archived session and booking snapshots."""
    list_display = ('record_type', 'original_id', 'record_date', 'archived_by', 'archived_at')
    list_filter = ('record_type',)
    search_fields = ('summary',)
