"""View controllers for public pages, authentication, and patient/doctor/admin portals."""

import csv
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core import serializers
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    AdminCreateDoctorForm,
    AdminEditDoctorForm,
    AdminSessionForm,
    AppointmentSessionForm,
    BookingUpdateForm,
    DoctorProfileForm,
    PatientProfileForm,
    PatientRegistrationForm,
    SystemSettingForm,
)
from .models import (
    AppointmentSession,
    ArchivedRecord,
    AuditLog,
    Booking,
    Doctor,
    Patient,
    SystemSetting,
)

ROLE_PORTAL_LABELS = {
    'patient': 'Patient Portal',
    'doctor': 'Doctor Portal',
    'admin': 'Administrator Portal',
}


def _staff_required(view_func):
    """Require an authenticated staff/admin user for custom admin portal routes."""
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, "Administrator privileges are required to access that page.")
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return _wrapped


def _log_action(actor, action, target_type='', target_id='', details=''):
    """Record an administrative or system event in the AuditLog table."""
    AuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id else '',
        details=details,
    )


def _csv_response(filename, headers, rows):
    """Build a downloadable CSV HttpResponse with the given column headers and rows."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return response


# ---------------------------------------------------------------------
# PUBLIC & AUTH VIEWS
# ---------------------------------------------------------------------

def home_view(request):
    """Landing page allowing users to choose their portal (Patient, Doctor, Admin)."""
    return render(request, 'home.html')


def help_view(request):
    """SRS 4.1.10: Built-in help & FAQ page."""
    return render(request, 'help.html')


def register_view(request):
    """FR1: Patient registration."""
    if request.method == 'POST':
        form = PatientRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created successfully. Welcome!")
            return redirect('patient_dashboard')
    else:
        form = PatientRegistrationForm()
    return render(request, 'registration/register.html', {'form': form})


class HMSLoginView(LoginView):
    """Standard Django login; redirect target is role-based (see below)."""
    template_name = 'registration/login.html'

    def get_context_data(self, **kwargs):
        """Pass an optional validated role label from ?role= to tailor the login heading."""
        context = super().get_context_data(**kwargs)
        role = self.request.GET.get('role', '').strip().lower()
        if role in ROLE_PORTAL_LABELS:
            context['selected_role'] = role
            context['selected_role_label'] = ROLE_PORTAL_LABELS[role]
        return context


@login_required
def redirect_after_login(request):
    """Sends the user to the correct dashboard based on their role."""
    user = request.user
    if hasattr(user, 'doctor_profile'):
        return redirect('doctor_dashboard')
    elif hasattr(user, 'patient_profile'):
        return redirect('patient_dashboard')
    elif user.is_staff:
        return redirect('admin_dashboard')
    return redirect('login')


# ---------------------------------------------------------------------
# PATIENT VIEWS
# ---------------------------------------------------------------------

@login_required
def patient_dashboard(request):
    """Display the authenticated patient's 10 most recent appointment bookings."""
    patient = get_object_or_404(Patient, user=request.user)
    # Preload related session and doctor user records to avoid N+1 template queries
    bookings = patient.bookings.select_related('session__doctor__user').order_by('-booked_at')[:10]
    return render(request, 'patient/dashboard.html', {'bookings': bookings})


@login_required
def search_doctors(request):
    """FR3 step 1: patients search doctors and view their open sessions."""
    query = request.GET.get('q', '').strip()
    doctors = Doctor.objects.filter(is_active_doctor=True).select_related('user').prefetch_related('sessions')
    if query:
        doctors = doctors.filter(
            Q(specialty__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
        )

    return render(request, 'patient/search_doctors.html', {'doctors': doctors, 'query': query})


@login_required
def patient_sessions(request):
    """Patient Flowchart: Browse all upcoming open scheduled sessions."""
    # Ensure only users with a Patient profile can access patient session browsing
    get_object_or_404(Patient, user=request.user)
    query = request.GET.get('q', '').strip()
    sessions = AppointmentSession.objects.filter(
        status='open',
        session_date__gte=timezone.localdate(),
        doctor__is_active_doctor=True,
    ).select_related('doctor__user')
    if query:
        sessions = sessions.filter(
            Q(doctor__specialty__icontains=query)
            | Q(doctor__user__first_name__icontains=query)
            | Q(doctor__user__last_name__icontains=query)
        )
    return render(request, 'patient/sessions.html', {'sessions': sessions, 'query': query})


@login_required
def book_session(request, session_id):
    """
    FR3: Appointment Booking.
    Wrapped in a DB transaction with select_for_update() so two patients
    racing for the last slot can't both succeed (prevents overbooking).
    """
    patient = get_object_or_404(Patient, user=request.user)

    if request.method == 'POST':
        try:
            with transaction.atomic():
                # Lock the session row for the duration of the transaction to serialize concurrent bookings
                session = AppointmentSession.objects.select_for_update().get(pk=session_id)

                if session.status != 'open':
                    messages.error(request, "This session is no longer available.")
                    return redirect('search_doctors')

                if session.is_full:
                    # Reconcile stale 'open' status if capacity is already reached
                    session.status = 'full'
                    session.save(update_fields=['status'])
                    messages.error(request, "Sorry, this session just became full.")
                    return redirect('search_doctors')

                if Booking.objects.filter(patient=patient, session=session).exists():
                    messages.warning(request, "You have already booked this session.")
                    return redirect('patient_dashboard')

                Booking.objects.create(patient=patient, session=session)

                # Mark session full if this booking filled the last slot
                if session.is_full:
                    session.status = 'full'
                    session.save(update_fields=['status'])

                messages.success(request, "Appointment booked successfully!")
                return redirect('patient_dashboard')

        except AppointmentSession.DoesNotExist:
            messages.error(request, "Session not found.")
            return redirect('search_doctors')

    session = get_object_or_404(AppointmentSession, pk=session_id)
    return render(request, 'patient/book_session.html', {'session': session})


@login_required
def cancel_booking(request, booking_id):
    """Cancel a patient's booking and reopen the session if a slot becomes available."""
    patient = get_object_or_404(Patient, user=request.user)
    booking = get_object_or_404(Booking, pk=booking_id, patient=patient)
    booking.status = 'cancelled'
    booking.save(update_fields=['status'])

    # Re-open the session since a slot freed up
    session = booking.session
    if session.status == 'full':
        session.status = 'open'
        session.save(update_fields=['status'])

    messages.success(request, "Appointment cancelled.")
    return redirect('patient_dashboard')


@login_required
def patient_profile(request):
    """FR6: Patient views/updates profile or deletes account (blocked if pending)."""
    patient = get_object_or_404(Patient, user=request.user)
    if request.method == 'POST':
        form = PatientProfileForm(request.POST, instance=patient, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect('patient_profile')
    else:
        form = PatientProfileForm(instance=patient, user=request.user)

    has_pending = patient.bookings.filter(status='scheduled').exists()
    return render(request, 'patient/profile.html', {
        'form': form,
        'patient': patient,
        'has_pending': has_pending,
    })


@login_required
def patient_delete_account(request):
    """FR6: Delete patient account only when no scheduled bookings remain."""
    patient = get_object_or_404(Patient, user=request.user)
    if request.method == 'POST':
        if patient.bookings.filter(status='scheduled').exists():
            messages.error(
                request,
                "Cannot delete account while you have scheduled appointments. Please cancel them first.",
            )
            return redirect('patient_profile')
        user = request.user
        # Log out before deleting User so the session invalidates cleanly; cascade removes Patient
        logout(request)
        user.delete()
        messages.success(request, "Your account has been deleted.")
        return redirect('home')
    return redirect('patient_profile')


@login_required
def patient_reports(request):
    """SRS 3.1.4: Patient booking history report with CSV export."""
    patient = get_object_or_404(Patient, user=request.user)
    status_filter = request.GET.get('status', '').strip()
    bookings = patient.bookings.select_related('session__doctor__user').order_by('-session__session_date')
    if status_filter in ('scheduled', 'completed', 'cancelled'):
        bookings = bookings.filter(status=status_filter)

    if request.GET.get('export') == 'csv':
        rows = [
            [
                f"Dr. {b.session.doctor.user.get_full_name() or b.session.doctor.user.username}",
                b.session.doctor.specialty,
                b.session.session_date,
                b.session.start_time,
                b.get_status_display(),
                b.notes,
            ]
            for b in bookings
        ]
        return _csv_response(
            'patient_appointments_report.csv',
            ['Doctor', 'Specialty', 'Date', 'Start Time', 'Status', 'Notes'],
            rows,
        )

    return render(request, 'patient/reports.html', {
        'bookings': bookings,
        'status_filter': status_filter,
    })


# ---------------------------------------------------------------------
# DOCTOR VIEWS
# ---------------------------------------------------------------------

@login_required
def doctor_dashboard(request):
    """Display the authenticated doctor's upcoming open and full sessions."""
    doctor = get_object_or_404(Doctor, user=request.user)
    upcoming = doctor.sessions.filter(
        session_date__gte=timezone.localdate(),
        status__in=['open', 'full'],
    )
    return render(request, 'doctor/dashboard.html', {'sessions': upcoming})


@login_required
def create_session(request):
    """
    FR2: Doctor creates a session.
    full_clean() on the model instance triggers our overlap-validation
    logic from AppointmentSession.clean() before anything is saved.
    """
    doctor = get_object_or_404(Doctor, user=request.user)

    if request.method == 'POST':
        form = AppointmentSessionForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            session.doctor = doctor
            try:
                session.full_clean()   # runs clean() -> overlap check
                session.save()
                messages.success(request, "Session created successfully.")
                return redirect('doctor_dashboard')
            except ValidationError as e:
                for err in e.messages:
                    form.add_error(None, err)
    else:
        settings_obj = SystemSetting.get_solo()
        form = AppointmentSessionForm(initial={'max_capacity': settings_obj.default_max_capacity})

    return render(request, 'doctor/create_session.html', {'form': form})


@login_required
def edit_session(request, session_id):
    """FR2: Doctor updates an existing session's date, time, or capacity."""
    doctor = get_object_or_404(Doctor, user=request.user)
    session = get_object_or_404(AppointmentSession, pk=session_id, doctor=doctor)

    if request.method == 'POST':
        form = AppointmentSessionForm(request.POST, instance=session)
        if form.is_valid():
            updated = form.save(commit=False)
            # Prevent shrinking capacity below active scheduled reservations
            if updated.max_capacity < updated.booked_count:
                form.add_error(
                    'max_capacity',
                    f"Capacity cannot be less than currently booked patients ({updated.booked_count}).",
                )
            else:
                try:
                    updated.full_clean()
                    # Keep session open/full status aligned with updated capacity unless already cancelled
                    if updated.status != 'cancelled':
                        updated.status = 'full' if updated.is_full else 'open'
                    updated.save()
                    messages.success(request, "Session updated successfully.")
                    return redirect('doctor_dashboard')
                except ValidationError as e:
                    for err in e.messages:
                        form.add_error(None, err)
    else:
        form = AppointmentSessionForm(instance=session)

    return render(request, 'doctor/edit_session.html', {'form': form, 'session': session})


@login_required
def cancel_session(request, session_id):
    """Cancel a doctor's session and cascade-cancel all its scheduled bookings."""
    doctor = get_object_or_404(Doctor, user=request.user)
    session = get_object_or_404(AppointmentSession, pk=session_id, doctor=doctor)
    session.status = 'cancelled'
    session.save(update_fields=['status'])
    # Only scheduled bookings need cancellation; completed/cancelled history stays intact
    session.bookings.filter(status='scheduled').update(status='cancelled')
    messages.success(request, "Session and its bookings have been cancelled.")
    return redirect('doctor_dashboard')


@login_required
def doctor_appointments(request):
    """Doctor Flowchart: View appointments and update consultation status/notes."""
    doctor = get_object_or_404(Doctor, user=request.user)
    status_filter = request.GET.get('status', '').strip()
    bookings = Booking.objects.filter(session__doctor=doctor).select_related(
        'patient__user', 'session'
    ).order_by('-session__session_date', 'session__start_time')
    if status_filter in ('scheduled', 'completed', 'cancelled'):
        bookings = bookings.filter(status=status_filter)

    return render(request, 'doctor/appointments.html', {
        'bookings': bookings,
        'status_filter': status_filter,
    })


@login_required
def doctor_update_booking(request, booking_id):
    """Doctor updates consultation notes or marks a booking completed/cancelled."""
    doctor = get_object_or_404(Doctor, user=request.user)
    booking = get_object_or_404(Booking, pk=booking_id, session__doctor=doctor)

    if request.method == 'POST':
        form = BookingUpdateForm(request.POST, instance=booking)
        if form.is_valid():
            updated = form.save()
            session = updated.session
            # Reopen a full session if updating this booking freed a scheduled slot
            if session.status == 'full' and not session.is_full:
                session.status = 'open'
                session.save(update_fields=['status'])
            messages.success(request, "Consultation record updated.")
            return redirect('doctor_appointments')
    else:
        form = BookingUpdateForm(instance=booking)

    return render(request, 'doctor/update_booking.html', {'form': form, 'booking': booking})


@login_required
def doctor_patients(request):
    """Doctor Flowchart: View patients who have booked sessions with this doctor."""
    doctor = get_object_or_404(Doctor, user=request.user)
    patients = (
        Patient.objects.filter(bookings__session__doctor=doctor)
        .select_related('user')
        .annotate(visit_count=Count('bookings', filter=Q(bookings__session__doctor=doctor)))
        .distinct()
    )
    return render(request, 'doctor/patients.html', {'patients': patients})


@login_required
def doctor_profile(request):
    """FR4 / Doctor Flowchart: Doctor views and updates personal profile & picture."""
    doctor = get_object_or_404(Doctor, user=request.user)
    if request.method == 'POST':
        form = DoctorProfileForm(request.POST, request.FILES, instance=doctor, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your doctor profile has been updated.")
            return redirect('doctor_profile')
    else:
        form = DoctorProfileForm(instance=doctor, user=request.user)

    return render(request, 'doctor/profile.html', {'form': form, 'doctor': doctor})


@login_required
def doctor_reports(request):
    """SRS 3.1.4: Doctor appointment & attendance report with CSV export."""
    doctor = get_object_or_404(Doctor, user=request.user)
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    bookings = Booking.objects.filter(session__doctor=doctor).select_related('patient__user', 'session')
    if date_from:
        bookings = bookings.filter(session__session_date__gte=date_from)
    if date_to:
        bookings = bookings.filter(session__session_date__lte=date_to)

    if request.GET.get('export') == 'csv':
        rows = [
            [
                b.patient.user.get_full_name() or b.patient.user.username,
                b.patient.nic,
                b.session.session_date,
                b.session.start_time,
                b.get_status_display(),
                b.notes,
            ]
            for b in bookings
        ]
        return _csv_response(
            'doctor_appointments_report.csv',
            ['Patient', 'NIC', 'Date', 'Start Time', 'Status', 'Notes'],
            rows,
        )

    summary = {
        'total': bookings.count(),
        'scheduled': bookings.filter(status='scheduled').count(),
        'completed': bookings.filter(status='completed').count(),
        'cancelled': bookings.filter(status='cancelled').count(),
    }
    return render(request, 'doctor/reports.html', {
        'bookings': bookings,
        'summary': summary,
        'date_from': date_from,
        'date_to': date_to,
    })


# ---------------------------------------------------------------------
# ADMINISTRATOR PORTAL VIEWS (FR4, FR5, FR7, FR8, 3.1.4)
# ---------------------------------------------------------------------

@_staff_required
def admin_dashboard(request):
    """System Admin Flowchart & UI Mockup: KPI status cards and recent audit activity."""
    today = timezone.localdate()
    stats = {
        'active_doctors': Doctor.objects.filter(is_active_doctor=True).count(),
        'total_patients': Patient.objects.count(),
        'scheduled_bookings': Booking.objects.filter(status='scheduled').count(),
        'today_sessions': AppointmentSession.objects.filter(session_date=today).count(),
    }
    recent_logs = AuditLog.objects.select_related('actor')[:8]
    recent_bookings = Booking.objects.select_related('patient__user', 'session__doctor__user')[:6]
    return render(request, 'admin_portal/dashboard.html', {
        'stats': stats,
        'recent_logs': recent_logs,
        'recent_bookings': recent_bookings,
    })


@_staff_required
def admin_doctors(request):
    """FR4 / FR7: List and search doctor accounts."""
    query = request.GET.get('q', '').strip()
    doctors = Doctor.objects.select_related('user').order_by('-is_active_doctor', 'user__first_name')
    if query:
        doctors = doctors.filter(
            Q(specialty__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
        )
    return render(request, 'admin_portal/doctors.html', {'doctors': doctors, 'query': query})


@_staff_required
def admin_add_doctor(request):
    """FR4 / FR7: Create a new doctor account and audit log entry."""
    if request.method == 'POST':
        form = AdminCreateDoctorForm(request.POST, request.FILES)
        if form.is_valid():
            doctor = form.save()
            _log_action(
                request.user,
                'Added Doctor',
                'Doctor',
                doctor.pk,
                f"Created Dr. {doctor.user.get_full_name() or doctor.user.username} ({doctor.specialty})",
            )
            messages.success(request, "Doctor account created successfully.")
            return redirect('admin_doctors')
    else:
        form = AdminCreateDoctorForm()
    return render(request, 'admin_portal/doctor_form.html', {'form': form, 'is_edit': False})


@_staff_required
def admin_edit_doctor(request, doctor_id):
    """FR4 / FR7: Update doctor details."""
    doctor = get_object_or_404(Doctor, pk=doctor_id)
    if request.method == 'POST':
        form = AdminEditDoctorForm(request.POST, request.FILES, instance=doctor)
        if form.is_valid():
            updated = form.save()
            _log_action(
                request.user,
                'Updated Doctor',
                'Doctor',
                updated.pk,
                f"Updated Dr. {updated.user.get_full_name() or updated.user.username}",
            )
            messages.success(request, "Doctor profile updated.")
            return redirect('admin_doctors')
    else:
        form = AdminEditDoctorForm(instance=doctor)
    return render(request, 'admin_portal/doctor_form.html', {'form': form, 'doctor': doctor, 'is_edit': True})


@_staff_required
def admin_toggle_doctor(request, doctor_id):
    """FR7: Deactivate or reactivate a doctor; blocks deactivation if upcoming bookings exist."""
    doctor = get_object_or_404(Doctor, pk=doctor_id)
    if request.method == 'POST':
        if doctor.is_active_doctor:
            has_upcoming_bookings = Booking.objects.filter(
                session__doctor=doctor,
                session__session_date__gte=timezone.localdate(),
                status='scheduled',
            ).exists()
            if has_upcoming_bookings:
                messages.error(
                    request,
                    "Cannot deactivate this doctor while they have upcoming scheduled appointments. "
                    "Cancel or reassign their sessions first.",
                )
                return redirect('admin_doctors')
            doctor.is_active_doctor = False
            action = 'Deactivated Doctor'
        else:
            doctor.is_active_doctor = True
            action = 'Reactivated Doctor'

        doctor.save(update_fields=['is_active_doctor'])
        _log_action(
            request.user,
            action,
            'Doctor',
            doctor.pk,
            f"{action}: Dr. {doctor.user.get_full_name() or doctor.user.username}",
        )
        messages.success(request, f"Doctor status updated ({action}).")
    return redirect('admin_doctors')


@_staff_required
def admin_patients(request):
    """System Admin Flowchart: View and search patients."""
    query = request.GET.get('q', '').strip()
    patients = Patient.objects.select_related('user').annotate(booking_count=Count('bookings')).order_by('user__first_name')
    if query:
        patients = patients.filter(
            Q(nic__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
        )
    return render(request, 'admin_portal/patients.html', {'patients': patients, 'query': query})


@_staff_required
def admin_appointments(request):
    """System Admin Flowchart: View and manage all bookings."""
    status_filter = request.GET.get('status', '').strip()
    bookings = Booking.objects.select_related('patient__user', 'session__doctor__user')
    if status_filter in ('scheduled', 'completed', 'cancelled'):
        bookings = bookings.filter(status=status_filter)
    return render(request, 'admin_portal/appointments.html', {
        'bookings': bookings,
        'status_filter': status_filter,
    })


@_staff_required
def admin_update_booking(request, booking_id):
    """Admin marks a booking completed or cancelled."""
    booking = get_object_or_404(Booking, pk=booking_id)
    if request.method == 'POST':
        new_status = request.POST.get('status', '')
        if new_status in ('scheduled', 'completed', 'cancelled'):
            booking.status = new_status
            booking.save(update_fields=['status'])
            session = booking.session
            # Synchronize session availability when a booking changes to/from scheduled
            if session.status == 'full' and not session.is_full:
                session.status = 'open'
                session.save(update_fields=['status'])
            elif session.status == 'open' and session.is_full:
                session.status = 'full'
                session.save(update_fields=['status'])
            _log_action(
                request.user,
                'Updated Booking Status',
                'Booking',
                booking.pk,
                f"Set booking #{booking.pk} to {new_status}",
            )
            messages.success(request, "Appointment status updated.")
    return redirect('admin_appointments')


@_staff_required
def admin_sessions(request):
    """System Admin Flowchart: View all sessions."""
    sessions = AppointmentSession.objects.select_related('doctor__user')
    return render(request, 'admin_portal/sessions.html', {'sessions': sessions})


@_staff_required
def admin_add_session(request):
    """System Admin Flowchart: Add a new session for any active doctor."""
    if request.method == 'POST':
        form = AdminSessionForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            try:
                session.full_clean()
                session.save()
                _log_action(
                    request.user,
                    'Created Session',
                    'AppointmentSession',
                    session.pk,
                    f"Session for {session.doctor} on {session.session_date}",
                )
                messages.success(request, "Session scheduled successfully.")
                return redirect('admin_sessions')
            except ValidationError as e:
                for err in e.messages:
                    form.add_error(None, err)
    else:
        settings_obj = SystemSetting.get_solo()
        form = AdminSessionForm(initial={'max_capacity': settings_obj.default_max_capacity})
    return render(request, 'admin_portal/session_form.html', {'form': form})


@_staff_required
def admin_cancel_session(request, session_id):
    """System Admin Flowchart: Cancel a session and its scheduled bookings."""
    session = get_object_or_404(AppointmentSession, pk=session_id)
    if request.method == 'POST':
        session.status = 'cancelled'
        session.save(update_fields=['status'])
        session.bookings.filter(status='scheduled').update(status='cancelled')
        _log_action(
            request.user,
            'Cancelled Session',
            'AppointmentSession',
            session.pk,
            f"Cancelled session #{session.pk} ({session.doctor})",
        )
        messages.success(request, "Session and its scheduled bookings were cancelled.")
    return redirect('admin_sessions')


@_staff_required
def admin_reports(request):
    """SRS 3.1.4: Administrator reports (doctor activity, audit logs, CSV export)."""
    doctor_stats = (
        Doctor.objects.select_related('user')
        .annotate(
            session_count=Count('sessions', distinct=True),
            booking_count=Count('sessions__bookings', distinct=True),
        )
        .order_by('-booking_count')
    )
    audit_logs = AuditLog.objects.select_related('actor')[:50]

    if request.GET.get('export') == 'csv':
        rows = [
            [
                f"Dr. {d.user.get_full_name() or d.user.username}",
                d.specialty,
                'Active' if d.is_active_doctor else 'Inactive',
                d.session_count,
                d.booking_count,
            ]
            for d in doctor_stats
        ]
        return _csv_response(
            'admin_doctor_activity_report.csv',
            ['Doctor', 'Specialty', 'Status', 'Total Sessions', 'Total Bookings'],
            rows,
        )

    return render(request, 'admin_portal/reports.html', {
        'doctor_stats': doctor_stats,
        'audit_logs': audit_logs,
        'total_patients': Patient.objects.count(),
        'total_bookings': Booking.objects.count(),
    })


@_staff_required
def admin_settings(request):
    """FR5 & FR8: Global settings, manual backup export, and data archival."""
    settings_obj = SystemSetting.get_solo()
    archive_query = request.GET.get('q', '').strip()

    if request.method == 'POST':
        form = SystemSettingForm(request.POST, instance=settings_obj)
        if form.is_valid():
            saved = form.save()
            _log_action(
                request.user,
                'Updated System Settings',
                'SystemSetting',
                saved.pk,
                f"Default capacity={saved.default_max_capacity}, retention={saved.retention_years}y",
            )
            messages.success(request, "System settings updated.")
            return redirect('admin_settings')
    else:
        form = SystemSettingForm(instance=settings_obj)

    archived_records = ArchivedRecord.objects.all()
    if archive_query:
        archived_records = archived_records.filter(summary__icontains=archive_query)

    return render(request, 'admin_portal/settings.html', {
        'form': form,
        'settings_obj': settings_obj,
        'archived_records': archived_records[:30],
        'archive_query': archive_query,
    })


@_staff_required
def admin_backup_download(request):
    """FR5: Download a JSON backup of system records."""
    objects = (
        list(SystemSetting.objects.all())
        + list(Doctor.objects.all())
        + list(Patient.objects.all())
        + list(AppointmentSession.objects.all())
        + list(Booking.objects.all())
        + list(AuditLog.objects.all())
        + list(ArchivedRecord.objects.all())
    )
    payload = serializers.serialize('json', objects, indent=2)
    _log_action(request.user, 'Downloaded Backup', 'Database', '', f"Exported {len(objects)} records")
    filename = f"medicare_hms_backup_{timezone.localdate():%Y%m%d}.json"
    response = HttpResponse(payload, content_type='application/json')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@_staff_required
def admin_archive_records(request):
    """FR8: Archive completed/cancelled records older than the retention threshold."""
    if request.method == 'POST':
        settings_obj = SystemSetting.get_solo()
        cutoff_date = timezone.localdate() - timedelta(days=365 * settings_obj.retention_years)
        old_bookings = Booking.objects.filter(
            session__session_date__lt=cutoff_date,
            status__in=['completed', 'cancelled'],
        ).select_related('patient__user', 'session__doctor__user')

        archived_count = 0
        with transaction.atomic():
            # Archive old completed/cancelled bookings first so empty parent sessions can follow
            for b in old_bookings:
                ArchivedRecord.objects.create(
                    record_type='booking',
                    original_id=b.pk,
                    record_date=b.session.session_date,
                    summary=(
                        f"Patient: {b.patient.user.get_full_name() or b.patient.user.username} | "
                        f"Doctor: {b.session.doctor} | Status: {b.get_status_display()}"
                    ),
                    archived_by=request.user,
                )
                b.delete()
                archived_count += 1

            # Archive only historical sessions that have no remaining bookings (e.g. still scheduled)
            old_sessions = AppointmentSession.objects.filter(
                session_date__lt=cutoff_date,
            ).annotate(active_bookings=Count('bookings')).filter(active_bookings=0)

            for s in old_sessions:
                ArchivedRecord.objects.create(
                    record_type='session',
                    original_id=s.pk,
                    record_date=s.session_date,
                    summary=f"Session: {s.doctor} | {s.session_date} {s.start_time}-{s.end_time}",
                    archived_by=request.user,
                )
                s.delete()
                archived_count += 1

            settings_obj.last_archival_at = timezone.now()
            settings_obj.save(update_fields=['last_archival_at'])
            _log_action(
                request.user,
                'Triggered Data Archival',
                'ArchivedRecord',
                '',
                f"Archived {archived_count} records older than {cutoff_date}",
            )

        messages.success(
            request,
            f"Archival complete: {archived_count} records older than {cutoff_date} moved to archive.",
        )
    return redirect('admin_settings')
