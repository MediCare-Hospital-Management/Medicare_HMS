"""Django management command to seed realistic sample data for local development and demos."""

from datetime import time, timedelta
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import AppointmentSession, Booking, Doctor, Patient


class Command(BaseCommand):
    help = "Populate sample doctors, patients, consultation sessions, and bookings."

    @transaction.atomic
    def handle(self, *args, **options):
        """Create idempotent sample doctors, patients, sessions, and bookings inside a single transaction."""
        today = timezone.localdate()

        doctors_spec = [
            {
                'username': 'dr_perera',
                'first_name': 'Nimal',
                'last_name': 'Perera',
                'email': 'nimal.perera@medicarehms.local',
                'specialty': 'Cardiology',
                'phone_number': '0771234501',
                'bio': 'Consultant cardiologist focusing on preventive heart care and hypertension.',
            },
            {
                'username': 'dr_silva',
                'first_name': 'Dilani',
                'last_name': 'Silva',
                'email': 'dilani.silva@medicarehms.local',
                'specialty': 'Pediatrics',
                'phone_number': '0771234502',
                'bio': 'Pediatric specialist for child wellness checks, vaccinations, and acute care.',
            },
            {
                'username': 'dr_jayawardena',
                'first_name': 'Kasun',
                'last_name': 'Jayawardena',
                'email': 'kasun.jayawardena@medicarehms.local',
                'specialty': 'Dermatology',
                'phone_number': '0771234503',
                'bio': 'Clinical dermatologist treating skin allergies, eczema, and general dermatology.',
            },
            {
                'username': 'dr_fernando',
                'first_name': 'Ayesha',
                'last_name': 'Fernando',
                'email': 'ayesha.fernando@medicarehms.local',
                'specialty': 'General Medicine',
                'phone_number': '0771234504',
                'bio': 'Family physician providing general consultations, checkups, and follow-up care.',
            },
        ]

        patients_spec = [
            {
                'username': 'sahan_w',
                'first_name': 'Sahan',
                'last_name': 'Wickramasinghe',
                'email': 'sahan.w@example.com',
                'nic': '199512304561',
                'phone_number': '0712345601',
                'gender': 'M',
                'address': '42 Galle Road, Colombo 03',
            },
            {
                'username': 'dinithi_b',
                'first_name': 'Dinithi',
                'last_name': 'Bandara',
                'email': 'dinithi.b@example.com',
                'nic': '199865401234',
                'phone_number': '0712345602',
                'gender': 'F',
                'address': '18 Kandy Road, Kadawatha',
            },
            {
                'username': 'ravi_f',
                'first_name': 'Ravi',
                'last_name': 'Fernando',
                'email': 'ravi.f@example.com',
                'nic': '198934507890',
                'phone_number': '0712345603',
                'gender': 'M',
                'address': '75 Temple Street, Nugegoda',
            },
        ]

        doctors = {}
        for spec in doctors_spec:
            user, created = User.objects.get_or_create(
                username=spec['username'],
                defaults={
                    'first_name': spec['first_name'],
                    'last_name': spec['last_name'],
                    'email': spec['email'],
                },
            )
            if created:
                # Set default demo password only on initial creation so existing passwords remain untouched
                user.set_password('Doctor@123')
                user.save()

            doctor, _ = Doctor.objects.get_or_create(
                user=user,
                defaults={
                    'specialty': spec['specialty'],
                    'phone_number': spec['phone_number'],
                    'bio': spec['bio'],
                    'is_active_doctor': True,
                },
            )
            doctors[spec['username']] = doctor

        patients = {}
        for spec in patients_spec:
            user, created = User.objects.get_or_create(
                username=spec['username'],
                defaults={
                    'first_name': spec['first_name'],
                    'last_name': spec['last_name'],
                    'email': spec['email'],
                },
            )
            if created:
                # Set default demo password only on initial creation
                user.set_password('Patient@123')
                user.save()

            patient, _ = Patient.objects.get_or_create(
                user=user,
                defaults={
                    'nic': spec['nic'],
                    'phone_number': spec['phone_number'],
                    'gender': spec['gender'],
                    'address': spec['address'],
                },
            )
            patients[spec['username']] = patient

        # Include any pre-existing patient (such as Kamala) if present
        existing_kamala = Patient.objects.filter(user__username='Kamala').first()
        if existing_kamala:
            patients['Kamala'] = existing_kamala

        sessions_spec = [
            ('dr_perera', today + timedelta(days=1), time(9, 0), time(11, 0), 5),
            ('dr_perera', today + timedelta(days=3), time(14, 0), time(16, 0), 4),
            ('dr_silva', today + timedelta(days=1), time(10, 0), time(12, 0), 2),
            ('dr_silva', today + timedelta(days=4), time(15, 0), time(17, 0), 6),
            ('dr_jayawardena', today + timedelta(days=2), time(9, 30), time(11, 30), 4),
            ('dr_fernando', today + timedelta(days=2), time(13, 0), time(15, 30), 6),
            ('dr_fernando', today + timedelta(days=5), time(9, 0), time(11, 0), 5),
        ]

        sessions = []
        for doc_key, s_date, s_start, s_end, cap in sessions_spec:
            doctor = doctors[doc_key]
            session, created = AppointmentSession.objects.get_or_create(
                doctor=doctor,
                session_date=s_date,
                start_time=s_start,
                defaults={
                    'end_time': s_end,
                    'max_capacity': cap,
                    'status': 'open',
                },
            )
            if created:
                # Validate session window and overlap rules before persisting
                session.full_clean()
                session.save()
            sessions.append(session)

        # Past session for a completed appointment example
        past_session, created = AppointmentSession.objects.get_or_create(
            doctor=doctors['dr_fernando'],
            session_date=today - timedelta(days=3),
            start_time=time(9, 0),
            defaults={
                'end_time': time(11, 0),
                'max_capacity': 4,
                'status': 'open',
            },
        )
        if created:
            past_session.full_clean()
            past_session.save()

        # Bookings: pair patients with sessions
        bookings_spec = [
            ('sahan_w', sessions[0], 'scheduled', 'Routine blood pressure follow-up.'),
            ('dinithi_b', sessions[0], 'scheduled', 'Chest discomfort evaluation.'),
            ('sahan_w', sessions[2], 'scheduled', ''),
            ('ravi_f', sessions[2], 'scheduled', ''),  # fills sessions[2] (capacity 2)
            ('dinithi_b', sessions[4], 'scheduled', 'Skin rash consultation.'),
            ('ravi_f', sessions[5], 'scheduled', 'Annual health checkup.'),
            ('sahan_w', past_session, 'completed', 'Prescribed vitamin D supplement.'),
        ]
        if 'Kamala' in patients:
            bookings_spec.append(('Kamala', sessions[1], 'scheduled', 'Cardiology checkup.'))
            bookings_spec.append(('Kamala', sessions[5], 'cancelled', ''))

        for pat_key, session, b_status, notes in bookings_spec:
            patient = patients[pat_key]
            Booking.objects.get_or_create(
                patient=patient,
                session=session,
                defaults={
                    'status': b_status,
                    'notes': notes,
                },
            )
            if session.is_full and session.status == 'open':
                # Reflect full capacity on the parent session when seeded bookings fill all slots
                session.status = 'full'
                session.save(update_fields=['status'])

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {Doctor.objects.count()} doctors, "
                f"{Patient.objects.count()} patients, "
                f"{AppointmentSession.objects.count()} sessions, "
                f"{Booking.objects.count()} bookings."
            )
        )
