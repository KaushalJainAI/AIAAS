from django.urls import path

from . import feature_views, views

urlpatterns = [
    path('hooks/<str:secret>/', views.job_finished, name='workspace-job-finished'),
    path('capabilities/', views.capabilities, name='workspace-capabilities'),
    path('projects/', views.projects, name='workspace-projects'),
    path('features/', feature_views.feature_collection, name='code-features'),
    path('features/<int:pk>/', feature_views.feature_detail, name='code-feature'),
    path('features/<int:pk>/diff/', feature_views.feature_diff, name='code-feature-diff'),
    path('features/<int:pk>/approve-plan/', feature_views.approve_plan,
         name='code-feature-approve-plan'),
    path('features/<int:pk>/replan/', feature_views.replan, name='code-feature-replan'),
    path('features/<int:pk>/open-pr/', feature_views.open_pr, name='code-feature-open-pr'),
    path('features/<int:pk>/cancel/', feature_views.cancel, name='code-feature-cancel'),
    path('features/<int:pk>/retry/', feature_views.retry, name='code-feature-retry'),
]
