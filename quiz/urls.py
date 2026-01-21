from django.urls import path
from . import views

urlpatterns = [
    path("start/", views.start, name="quiz_start"),
    path("step/<int:n>/", views.step, name="quiz_step"),
    path("api/patch/", views.api_patch, name="quiz_patch"),
    path("privacy/", views.privacy, name="privacy"),
    path("report/pdf/", views.download_report, name="download_report"),
    path("dashboard/", views.admin_dashboard, name="quiz_admin_dashboard"),


]
