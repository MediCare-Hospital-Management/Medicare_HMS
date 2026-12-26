"""Integration and workflow test suite covering role login, patient/doctor flows, and admin controls."""

from datetime import time, timedelta
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AppointmentSession, AuditLog, Booking, Doctor, Patient, SystemSetting


class HomeAndRoleLoginTests(TestCase):
    """Tests for the role-selection homepage, help page, and role-scoped login view."""

    def test_home_and_help_pages_render(self):
        """Verify public home and FAQ pages render expected portal cards and assets."""
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Patient Portal')
        self.assertContains(response, 'Doctor Portal')
        self.assertContains(response, 'Administrator Portal')
        self.assertContains(response, 'hero-medical.png')

        help_resp = self.client.get(reverse('help'))
        self.assertEqual(help_resp.status_code, 200)
        self.assertContains(help_resp, 'Frequently Asked Questions')

    def test_login_page_displays_selected_role_heading(self):
        """Verify ?role= adjusts the login heading and hides patient signup for doctors."""
        patient_resp = self.client.get(f"{reverse('login')}?role=patient")
        self.assertEqual(patient_resp.status_code, 200)
        self.assertContains(patient_resp, 'Patient Portal Login')
        self.assertContains(patient_resp, reverse('register'))

        doctor_resp = self.client.get(f"{reverse('login')}?role=doctor")
        self.assertEqual(doctor_resp.status_code, 200)
        self.assertContains(doctor_resp, 'Doctor Portal Login')
        self.assertNotContains(doctor_resp, 'Create patient account')

    def test_login_page_ignores_unknown_role(self):
        """Verify unrecognized ?role= values fall back to the generic sign-in heading."""
        response = self.client.get(f"{reverse('login')}?role=invalid")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<h1>Sign in</h1>', html=True)


class SRSWorkflowTests(TestCase):
    """Tests for FR2, FR4, FR5, FR6, FR7, FR8, reporting, and styled admin."""

    def setUp(self):
        """Seed baseline admin, doctor, patient, session, and booking fixtures."""
        self.today = timezone.localdate()
        self.admin_user = User.objects.create_user(
            username='admin_test', email='admin@test.local', password='Password@123', is_staff=True, is_superuser=True
        )
        self.doc_user = User.objects.create_user(
            username='doc_test', first_name='Nimal', last_name='Perera', email='doc@test.local', password='Password@123'
        )
        self.doctor = Doctor.objects.create(user=self.doc_user, specialty='Cardiology', phone_number='0770001111')

        self.pat_user = User.objects.create_user(
            username='pat_test', first_name='Sahan', last_name='Silva', email='pat@test.local', password='Password@123'
        )
        self.patient = Patient.objects.create(user=self.pat_user, nic='199912345678', phone_number='0710002222')

        self.session = AppointmentSession.objects.create(
            doctor=self.doctor,
            session_date=self.today + timedelta(days=2),
            start_time=time(9, 0),
            end_time=time(11, 0),
            max_capacity=3,
        )
        self.booking = Booking.objects.create(patient=self.patient, session=self.session, status='scheduled')

    def test_patient_profile_update_and_delete_guard_fr6(self):
        """Verify patient profile edits persist and deletion is blocked while bookings are scheduled."""
        self.client.force_login(self.pat_user)

        # Update profile
        resp = self.client.post(reverse('patient_profile'), {
            'first_name': 'Sahan',
            'last_name': 'Silva',
            'email': 'pat@test.local',
            'phone_number': '0719998888',
            'gender': 'M',
            'address': 'Colombo 05',
        })
        self.assertRedirects(resp, reverse('patient_profile'))
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.address, 'Colombo 05')

        # Deletion blocked while scheduled booking exists
        del_resp = self.client.post(reverse('patient_delete_account'))
        self.assertRedirects(del_resp, reverse('patient_profile'))
        self.assertTrue(User.objects.filter(pk=self.pat_user.pk).exists())

        # Cancel booking, then deletion succeeds
        self.booking.status = 'cancelled'
        self.booking.save(update_fields=['status'])
        del_resp2 = self.client.post(reverse('patient_delete_account'))
        self.assertRedirects(del_resp2, reverse('home'))
        self.assertFalse(User.objects.filter(pk=self.pat_user.pk).exists())

    def test_patient_sessions_and_csv_report(self):
        """Verify patient session listing and CSV appointment report export."""
        self.client.force_login(self.pat_user)
        sess_resp = self.client.get(reverse('patient_sessions'))
        self.assertEqual(sess_resp.status_code, 200)
        self.assertContains(sess_resp, 'Cardiology')

        csv_resp = self.client.get(f"{reverse('patient_reports')}?export=csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp['Content-Type'], 'text/csv')
        self.assertIn('Nimal Perera', csv_resp.content.decode())

    def test_doctor_session_edit_appointments_patients_profile_and_reports(self):
        """Verify end-to-end doctor workflow: edit session, update booking, view patients, edit profile, export CSV."""
        self.client.force_login(self.doc_user)

        edit_resp = self.client.post(reverse('edit_session', args=[self.session.pk]), {
            'session_date': self.session.session_date.isoformat(),
            'start_time': '09:30',
            'end_time': '11:30',
            'max_capacity': 4,
        })
        self.assertRedirects(edit_resp, reverse('doctor_dashboard'))
        self.session.refresh_from_db()
        self.assertEqual(self.session.max_capacity, 4)

        appt_resp = self.client.get(reverse('doctor_appointments'))
        self.assertEqual(appt_resp.status_code, 200)
        self.assertContains(appt_resp, 'Sahan Silva')

        upd_resp = self.client.post(reverse('doctor_update_booking', args=[self.booking.pk]), {
            'status': 'completed',
            'notes': 'All vitals normal.',
        })
        self.assertRedirects(upd_resp, reverse('doctor_appointments'))
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'completed')

        pts_resp = self.client.get(reverse('doctor_patients'))
        self.assertEqual(pts_resp.status_code, 200)
        self.assertContains(pts_resp, '199912345678')

        prof_resp = self.client.post(reverse('doctor_profile'), {
            'first_name': 'Nimal',
            'last_name': 'Perera',
            'email': 'doc@test.local',
            'specialty': 'Interventional Cardiology',
            'phone_number': '0770001111',
            'bio': 'Updated bio',
        })
        self.assertRedirects(prof_resp, reverse('doctor_profile'))
        self.doctor.refresh_from_db()
        self.assertEqual(self.doctor.specialty, 'Interventional Cardiology')

        rep_resp = self.client.get(f"{reverse('doctor_reports')}?export=csv")
        self.assertEqual(rep_resp.status_code, 200)
        self.assertIn('All vitals normal.', rep_resp.content.decode())

    def test_admin_portal_access_fr7_guard_settings_backup_and_themed_django_admin(self):
        """Verify staff-only gating, doctor deactivation guard, FR8 retention check, backup, and archival."""
        # Non-staff blocked from admin portal
        self.client.force_login(self.pat_user)
        denied = self.client.get(reverse('admin_dashboard'))
        self.assertRedirects(denied, reverse('home'))

        # Staff accesses admin portal and themed Django admin
        self.client.force_login(self.admin_user)
        dash = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'Administrator Dashboard')

        dj_admin = self.client.get(reverse('admin:index'))
        self.assertEqual(dj_admin.status_code, 200)
        self.assertContains(dj_admin, 'admin_theme.css')

        # FR7: Cannot deactivate doctor with upcoming scheduled booking
        toggle_resp = self.client.post(reverse('admin_toggle_doctor', args=[self.doctor.pk]))
        self.assertRedirects(toggle_resp, reverse('admin_doctors'))
        self.doctor.refresh_from_db()
        self.assertTrue(self.doctor.is_active_doctor)

        # Cancel booking, then deactivation succeeds and writes AuditLog
        self.booking.status = 'cancelled'
        self.booking.save(update_fields=['status'])
        toggle_resp2 = self.client.post(reverse('admin_toggle_doctor', args=[self.doctor.pk]))
        self.assertRedirects(toggle_resp2, reverse('admin_doctors'))
        self.doctor.refresh_from_db()
        self.assertFalse(self.doctor.is_active_doctor)
        self.assertTrue(AuditLog.objects.filter(action='Deactivated Doctor').exists())

        # FR8: Retention must be >= 5 years
        bad_set = self.client.post(reverse('admin_settings'), {
            'hospital_name': 'MediCare Hospital',
            'default_max_capacity': 8,
            'retention_years': 2,
        })
        self.assertEqual(bad_set.status_code, 200)
        self.assertContains(bad_set, 'at least 5 years')

        good_set = self.client.post(reverse('admin_settings'), {
            'hospital_name': 'MediCare Central',
            'default_max_capacity': 8,
            'retention_years': 5,
        })
        self.assertRedirects(good_set, reverse('admin_settings'))
        self.assertEqual(SystemSetting.get_solo().hospital_name, 'MediCare Central')

        # Backup download & archival endpoint
        backup = self.client.get(reverse('admin_backup_download'))
        self.assertEqual(backup.status_code, 200)
        self.assertEqual(backup['Content-Type'], 'application/json')

        archive = self.client.post(reverse('admin_archive_records'))
        self.assertRedirects(archive, reverse('admin_settings'))

    def test_password_toggle_script_included_on_password_pages(self):
        """Verify password visibility toggle asset is loaded on login, register, admin add-doctor, and /admin/login/."""
        for url in [reverse('login'), reverse('register'), reverse('admin:login')]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'js/password-toggle.js')

        self.client.force_login(self.admin_user)
        add_doc = self.client.get(reverse('admin_add_doctor'))
        self.assertEqual(add_doc.status_code, 200)
        self.assertContains(add_doc, 'js/password-toggle.js')
