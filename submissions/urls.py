from django.urls import path
from . import views

app_name = "submissions"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("upload/", views.upload, name="upload"),
    path("submission/<int:submission_id>/edit/", views.upload, name="edit"),
    path("report/<int:submission_id>/", views.report, name="report"),
    path("submission/<int:pk>/delete/", views.delete_submission, name="delete"),
]
