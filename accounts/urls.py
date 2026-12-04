from django.urls import path
from . import views

urlpatterns = [
    # Authentication URLs
    path('register/', views.register, name='register'),
    path('verify-email/', views.verify_registration_email, name='verify_registration_email'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('pending-approval/', views.pending_approval, name='pending_approval'),
    path('researcher/dashboard/', views.researcher_dashboard, name='researcher_dashboard'),
    path('researcher/settings/', views.account_settings, name='account_settings'),
    path('researcher/accept-researcher/', views.accept_researcher, name='accept_researcher'),
    path('researcher/activity-logs/', views.activity_logs, name='activity_logs'),
    path('notifications/', views.notification_feed, name='notification_feed'),
    path('notifications/status/', views.notification_status, name='notification_status'),
    path('notifications/mark-read/', views.notifications_mark_read, name='notifications_mark_read'),
    path('researcher/manage-users/', views.manage_users, name='manage_users'),
    path('researcher/manage-users/<int:user_id>/deactivate/', views.deactivate_user, name='deactivate_user'),
    path('researcher/manage-users/<int:user_id>/activate/', views.activate_user, name='activate_user'),
    path('researcher/upload-batch/', views.upload_batch, name='upload_batch'),
    path('researcher/analyze-image/', views.analyze_survey_image, name='analyze_survey_image'),
    path('researcher/batches/', views.batches, name='batches'),
    path('researcher/batches/all/', views.all_batches, name='all_batches'),
    path('researcher/trash/', views.repository_trash, name='repository_trash'),
    path('researcher/trash/<int:batch_id>/', views.repository_trash_action, name='repository_trash_action'),
    path('researcher/batches/<int:batch_id>/', views.batch_detail, name='batch_detail'),
    path('researcher/batches/<int:batch_id>/delete/', views.batch_delete, name='batch_delete'),
    path('researcher/batches/<int:batch_id>/map-visibility/', views.batch_map_visibility, name='batch_map_visibility'),
    path('researcher/batches/<int:batch_id>/export/excel/', views.batch_export_excel, name='batch_export_excel'),
    path('researcher/batch-images/<int:image_id>/annotated/', views.batch_image_annotated,
         name='batch_image_annotated'),
    path('researcher/batch-images/<int:image_id>/edit/', views.edit_image_result, name='edit_image_result'),
    path('researcher/map-view/', views.map_view, name='map_view'),
    path('researcher/analysis-results/', views.analysis_results, name='analysis_results'),
    path('researcher/analysis-results/export/csv/', views.analysis_results_export_csv, name='analysis_results_export_csv'),
    path('researcher/analysis-results/export/pdf/', views.analysis_results_export_pdf, name='analysis_results_export_pdf'),
    path('researcher/reports/', views.reports, name='reports'),
    
    # Password reset URLs
    path('password-reset/', views.CustomPasswordResetView.as_view(), name='password_reset'),
    path('password-reset/done/', views.password_reset_done, name='password_reset_done'),
    path('password-reset/<uidb64>/<token>/', views.CustomPasswordResetConfirmView.as_view(), name='password_reset_confirm'),
]
