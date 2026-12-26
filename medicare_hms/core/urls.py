"""URL routing for public, authentication, patient, doctor, and admin portal views."""

from django.urls import path
from django.contrib.auth.views import LogoutView
from . import views

urlpatterns = [
    # Home & Help
    path('', views.home_view, name='home'),
    path('help/', views.help_view, name='help'),

    # Authentication
    path('register/', views.register_view, name='register'),
    path('login/', views.HMSLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('redirect/', views.redirect_after_login, name='redirect_after_login'),

    # Patient 
    path('patient/dashboard/', views.patient_dashboard, name='patient_dashboard'),
    path('patient/search/', views.search_doctors, name='search_doctors'),
    path('patient/sessions/', views.patient_sessions, name='patient_sessions'),
    path('patient/book/<int:session_id>/', views.book_session, name='book_session'),
    path('patient/cancel/<int:booking_id>/', views.cancel_booking, name='cancel_booking'),
    path('patient/profile/', views.patient_profile, name='patient_profile'),
    path('patient/profile/delete/', views.patient_delete_account, name='patient_delete_account'),
    path('patient/reports/', views.patient_reports, name='patient_reports'),

    # Doctor
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor/session/create/', views.create_session, name='create_session'),
    path('doctor/session/<int:session_id>/edit/', views.edit_session, name='edit_session'),
    path('doctor/session/cancel/<int:session_id>/', views.cancel_session, name='cancel_session'),
    path('doctor/appointments/', views.doctor_appointments, name='doctor_appointments'),
    path('doctor/appointments/<int:booking_id>/update/', views.doctor_update_booking, name='doctor_update_booking'),
    path('doctor/patients/', views.doctor_patients, name='doctor_patients'),
    path('doctor/profile/', views.doctor_profile, name='doctor_profile'),
    path('doctor/reports/', views.doctor_reports, name='doctor_reports'),

    # Administrator Portal
    path('portal-admin/', views.admin_dashboard, name='admin_dashboard'),
    path('portal-admin/doctors/', views.admin_doctors, name='admin_doctors'),
    path('portal-admin/doctors/add/', views.admin_add_doctor, name='admin_add_doctor'),
    path('portal-admin/doctors/<int:doctor_id>/edit/', views.admin_edit_doctor, name='admin_edit_doctor'),
    path('portal-admin/doctors/<int:doctor_id>/toggle/', views.admin_toggle_doctor, name='admin_toggle_doctor'),
    path('portal-admin/patients/', views.admin_patients, name='admin_patients'),
    path('portal-admin/appointments/', views.admin_appointments, name='admin_appointments'),
    path('portal-admin/appointments/<int:booking_id>/status/', views.admin_update_booking, name='admin_update_booking'),
    path('portal-admin/sessions/', views.admin_sessions, name='admin_sessions'),
    path('portal-admin/sessions/add/', views.admin_add_session, name='admin_add_session'),
    path('portal-admin/sessions/<int:session_id>/cancel/', views.admin_cancel_session, name='admin_cancel_session'),
    path('portal-admin/reports/', views.admin_reports, name='admin_reports'),
    path('portal-admin/settings/', views.admin_settings, name='admin_settings'),
    path('portal-admin/settings/backup/', views.admin_backup_download, name='admin_backup_download'),
    path('portal-admin/settings/archive/', views.admin_archive_records, name='admin_archive_records'),
]
