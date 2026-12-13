"""
Logs app URL configuration — what an agent did, and what it was configured as.

The audit-trail and narrative routes were removed 2026-08-19: they read DAG-era
tables that no longer had a writer.
"""
from django.urls import path

from . import views

app_name = 'logs'

urlpatterns = [
    # Insights / analytics
    path('insights/stats/', views.execution_statistics, name='execution_statistics'),
    path('insights/costs/', views.cost_breakdown, name='cost_breakdown'),
    path('insights/overview/', views.insights_overview, name='insights_overview'),

    # Month-to-date spend, in the unit the spend cap is enforced in.
    path('spend/summary/', views.spend_summary, name='spend_summary'),
    # Model usage by model and by day, last `days` (default 30).
    path('usage/', views.usage, name='usage'),

    # Execution history
    path('executions/', views.execution_list, name='execution_list'),
    # Before `<str:execution_id>/`: the converter would swallow this segment.
    path('executions/bulk-delete/', views.execution_bulk_delete, name='execution_bulk_delete'),
    path('executions/<str:execution_id>/', views.execution_detail, name='execution_detail'),
    path('executions/<str:execution_id>/mark-failed/', views.execution_mark_failed,
         name='execution_mark_failed'),

    # Undo: what a chat message or run changed, and putting it back (docs/UNDO_PLAN.md §6.8).
    path('changes/sets/<int:set_id>/', views.change_set_detail, name='change_set_detail'),
    path('changes/sets/<int:set_id>/revert/', views.change_set_revert,
         name='change_set_revert'),

    # Judgement — explicit thumbs and implicit signals.
    path('feedback/', views.feedback, name='feedback'),
    path('insights/quality/', views.quality, name='quality'),

    # Configuration history — what the agent was when a run behaved that way.
    path('agents/<int:agent_id>/revisions/', views.revision_list, name='revision_list'),
    path('agents/<int:agent_id>/revisions/<int:number>/', views.revision_detail,
         name='revision_detail'),
]
