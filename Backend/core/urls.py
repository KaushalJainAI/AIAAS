"""
URL Configuration for Core App

Authentication and user management endpoints.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from core.auth.revocation import RevocableTokenRefreshSerializer

from .views import (
    UserRegistrationView,
    CustomTokenObtainPairView,
    UserProfileView,
    AvatarUploadView,
    ChangePasswordView,
    EmailChangeConfirmView,
    EmailChangeRequestView,
    PasswordChangeOTPRequestView,
    PasswordChangeOTPVerifyView,
    PasswordResetRequestView,
    PasswordResetVerifyView,
    PasswordResetConfirmView,
    APIKeyViewSet,
    APIKeyRotateView,
    GoogleLoginView,
    UsageTrackingView,
    UsageInsightsView,
    UserMemoryView,
)
from .account_views import (
    AccountDeleteView,
    AccountExportView,
    EmailVerifyResendView,
    EmailVerifyView,
    LogoutAllView,
    LogoutView,
)
from .org_views import (
    ActiveOrgView,
    OrgDetailView,
    OrgListView,
    MyInviteRespondView,
    MyInvitesView,
    OrgInviteDetailView,
    OrgInvitesView,
    OrgMemberDetailView,
    OrgMembersView,
)


# Router for viewsets
router = DefaultRouter()
router.register(r'api-keys', APIKeyViewSet, basename='api-keys')


urlpatterns = [
    # What the assistant remembers about you, so it can be audited and
    # corrected — every row here rides in every future system prompt.
    path('memory/', UserMemoryView.as_view(), name='user_memory'),
    path('memory/<int:memory_id>/', UserMemoryView.as_view(), name='user_memory_detail'),
    # Authentication
    # Organisations: who shares solutions with whom (`core/orgs.py`).
    path('orgs/', OrgListView.as_view(), name='org_list'),
    path('orgs/active/', ActiveOrgView.as_view(), name='org_active'),
    path('orgs/<int:org_id>/', OrgDetailView.as_view(), name='org_detail'),
    path('orgs/<int:org_id>/members/', OrgMembersView.as_view(), name='org_members'),
    path('orgs/<int:org_id>/members/<int:user_id>/', OrgMemberDetailView.as_view(),
         name='org_member_detail'),
    # Invitations: nobody joins until they accept one from their own account.
    path('orgs/<int:org_id>/invites/', OrgInvitesView.as_view(), name='org_invites'),
    path('orgs/<int:org_id>/invites/<int:invite_id>/', OrgInviteDetailView.as_view(),
         name='org_invite_detail'),
    path('orgs/invites/', MyInvitesView.as_view(), name='my_invites'),
    path('orgs/invites/<int:invite_id>/', MyInviteRespondView.as_view(),
         name='my_invite_respond'),

    path('auth/register/',UserRegistrationView.as_view(), name='register'),
    path('auth/login/', CustomTokenObtainPairView.as_view(), name='login'),
    path('auth/google/', GoogleLoginView.as_view(), name='google_login'),
    path('auth/token/refresh/', TokenRefreshView.as_view(serializer_class=RevocableTokenRefreshSerializer), name='token_refresh'),
    path('auth/profile/', UserProfileView.as_view(), name='profile'),
    # Account export + deletion (U2, DPDP/GDPR).
    path('auth/account/export/', AccountExportView.as_view(), name='account_export'),
    path('auth/account/', AccountDeleteView.as_view(), name='account_delete'),
    # Sign-out (U3): this session, or every session this account has.
    path('auth/logout/', LogoutView.as_view(), name='logout'),
    path('auth/logout-all/', LogoutAllView.as_view(), name='logout_all'),
    # Email verification (U5): the link's door, and sending it again.
    path('auth/email/verify/', EmailVerifyView.as_view(), name='email_verify'),
    path('auth/email/verify/resend/', EmailVerifyResendView.as_view(), name='email_verify_resend'),
    path('auth/profile/avatar/', AvatarUploadView.as_view(), name='avatar-upload'),
    path('auth/change-password/request-otp/', PasswordChangeOTPRequestView.as_view(), name='change-password-request-otp'),
    path('auth/change-password/verify-otp/', PasswordChangeOTPVerifyView.as_view(), name='change-password-verify-otp'),
    # Changing the sign-in address needs a code sent to the new one.
    path('auth/email/change/request/', EmailChangeRequestView.as_view(), name='email-change-request'),
    path('auth/email/change/confirm/', EmailChangeConfirmView.as_view(), name='email-change-confirm'),
    path('auth/change-password/', ChangePasswordView.as_view(), name='change-password'),
    path('auth/password-reset-request/', PasswordResetRequestView.as_view(), name='password-reset-request'),
    path('auth/password-reset-verify/', PasswordResetVerifyView.as_view(), name='password-reset-verify'),
    path('auth/password-reset-confirm/', PasswordResetConfirmView.as_view(), name='password-reset-confirm'),
    
    # API Keys
    path('auth/', include(router.urls)),
    path('auth/api-keys/<int:pk>/rotate/', APIKeyRotateView.as_view(), name='api-key-rotate'),
    
    # Usage
    path('usage/', UsageTrackingView.as_view(), name='usage'),
    path('usage/insights/', UsageInsightsView.as_view(), name='usage-insights'),
]
