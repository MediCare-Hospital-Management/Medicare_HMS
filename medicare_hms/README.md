# MediCare Hospital Management System (Django)

A role-based hospital management system for Patients, Doctors, and Admins,
built with Django + SQLite.

## 1. Setup

```bash
# (recommended) create a virtual environment first
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# install dependencies
pip install -r requirements.txt
```

## 2. Database setup

```bash
python manage.py makemigrations
python manage.py migrate
```

## 3. Create an admin account

```bash
python manage.py createsuperuser
```
Follow the prompts (username, email, password).

## 4. Run the development server

```bash
python manage.py runserver
```

Then open:
- `http://127.0.0.1:8000/register/` — patient self-registration
- `http://127.0.0.1:8000/login/` — login (patients/doctors)
- `http://127.0.0.1:8000/admin/` — Django admin (manage doctors, patients, sessions, bookings)

## 5. Adding a Doctor

Doctor accounts are created by an Administrator (per the project's SRS),
not via public registration:

1. Log into `/admin/`
2. Under **Users**, click "Add user" → create the doctor's login (username/password)
3. Under **Doctors**, click "Add doctor" → link that User, set specialty, bio, etc.
4. The doctor can now log in at `/login/` and will land on their dashboard,
   where they can create sessions.

## 6. Key business rules implemented

- **No overlapping sessions**: `AppointmentSession.clean()` rejects any new/edited
  session whose time range overlaps an existing one for the same doctor on the
  same date.
- **No overbooking**: booking a session is wrapped in a DB transaction with
  `select_for_update()`, so concurrent booking attempts can't both succeed once
  a session is full.
- **No duplicate bookings**: a unique constraint prevents a patient from booking
  the same session twice.
- **Soft-delete for doctors**: removing a doctor sets `is_active_doctor = False`
  rather than deleting their row, preserving appointment history.

## 7. Project structure

```
medicare_hms/
├── manage.py
├── requirements.txt
├── medicare_hms/        # project settings, urls, wsgi/asgi
├── core/                 # models, views, forms, admin, urls
├── templates/             # HTML templates (base + patient/doctor/registration)
└── static/css/style.css   # responsive styling
```
