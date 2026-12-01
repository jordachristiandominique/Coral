from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.core.exceptions import ValidationError

from .email_verification import has_verified_registration_email
from .models import User, DataRepository, SurveyImage, Report


class CoralSenseAdminUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User

    def clean(self):
        data = super().clean()
        if not self.instance.is_pending():
            return data
        if data.get('role', 'pending') != 'pending' or data.get('is_staff') or data.get('is_superuser'):
            email_changed = data.get('email', '').casefold() != self.instance.email.casefold()
            if email_changed or not has_verified_registration_email(self.instance):
                raise ValidationError('The account must verify its email before access can be granted.')
        return data


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """Custom admin for User model"""
    form = CoralSenseAdminUserChangeForm
    fieldsets = UserAdmin.fieldsets + (
        ('User Role', {'fields': ('role',)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('User Role', {'fields': ('role',)}),
    )
    list_display = ('username', 'email', 'get_full_name', 'role', 'is_staff')
    list_filter = UserAdmin.list_filter + ('role',)
    search_fields = ('username', 'email', 'first_name', 'last_name')


@admin.register(DataRepository)
class DataRepositoryAdmin(admin.ModelAdmin):
    """Admin for DataRepository model"""
    list_display = ('name', 'user', 'survey_date', 'area_name', 'created_at')
    list_filter = ('survey_date', 'created_at', 'area_name')
    search_fields = ('name', 'area_name', 'user__username')
    readonly_fields = ('created_at',)
    fieldsets = (
        ('Repository Information', {
            'fields': ('user', 'name', 'survey_date', 'area_name', 'surveyor_names')
        }),
        ('Location', {
            'fields': ('latitude', 'longitude')
        }),
        ('Metadata', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )


@admin.register(SurveyImage)
class SurveyImageAdmin(admin.ModelAdmin):
    """Admin for SurveyImage model"""
    list_display = ('batch', 'coverage_percent', 'coverage_category', 'created_at')
    list_filter = ('coverage_category', 'created_at', 'batch')
    search_fields = ('batch__name', 'description')
    readonly_fields = ('created_at',)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """Admin for Report model"""
    list_display = ('title', 'user', 'report_type', 'export_format', 'status', 'created_at')
    list_filter = ('report_type', 'export_format', 'status', 'created_at')
    search_fields = ('title', 'user__username', 'author')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Report Information', {
            'fields': ('user', 'title', 'report_type', 'author', 'export_format')
        }),
        ('File', {
            'fields': ('file', 'file_size_mb')
        }),
        ('Configuration', {
            'fields': ('config',),
            'classes': ('collapse',)
        }),
        ('Status', {
            'fields': ('status', 'error_message')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


