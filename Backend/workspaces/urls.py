from django.urls import path

from . import views

urlpatterns = [
    path('hooks/<str:secret>/', views.job_finished, name='workspace-job-finished'),
    path('capabilities/', views.capabilities, name='workspace-capabilities'),
    path('projects/', views.projects, name='workspace-projects'),
]
