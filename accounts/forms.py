import logging
from urllib.parse import urljoin, urlsplit

from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm, UserChangeForm, PasswordResetForm, SetPasswordForm
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.crypto import salted_hmac

from .account_email import account_email_logo_url, send_account_message
from .models import ActivityLog, User


logger = logging.getLogger(__name__)
PASSWORD_RESET_REQUEST_COOLDOWN_SECONDS = 180


class ActivityLogFilterForm(forms.Form):
    q = forms.CharField(
        label='Search', required=False, max_length=150,
        widget=forms.TextInput(attrs={'type': 'search', 'placeholder': 'Name, description, or record ID'}),
    )
    role = forms.ChoiceField(required=False, choices=[('', 'All roles'), *User.ROLE_CHOICES])
    module = forms.ChoiceField(required=False, choices=[('', 'All modules'), *ActivityLog.Module.choices])
    action = forms.ChoiceField(required=False, choices=[('', 'All actions'), *ActivityLog.Action.choices])
    status = forms.ChoiceField(required=False, choices=[('', 'All statuses'), *ActivityLog.Status.choices])
    date_from = forms.DateField(
        label='From date', required=False, widget=forms.DateInput(attrs={'type': 'date'}),
        input_formats=['%Y-%m-%d'],
    )
    date_to = forms.DateField(
        label='To date', required=False, widget=forms.DateInput(attrs={'type': 'date'}),
        input_formats=['%Y-%m-%d'],
    )

    def clean(self):
        data = super().clean()
        start, end = data.get('date_from'), data.get('date_to')
        if start and end and start > end:
            self.add_error('date_to', 'Choose an end date on or after the start date.')
        return data


class SurveyorSelectMultiple(forms.SelectMultiple):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if hasattr(value, 'instance'):
            user = value.instance
            option['attrs']['data-name'] = user.get_full_name() or user.username
            option['attrs']['data-email'] = user.email
        return option


class SurveyorTagsForm(forms.Form):
    surveyor_ids = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(), required=False, label='Tag account users',
        widget=SurveyorSelectMultiple(attrs={'id': 'surveyor-account-select'}),
        error_messages={'invalid_choice': 'Choose approved, active surveyor accounts.'},
    )
    surveyor_tags_present = forms.BooleanField(required=False, initial=True, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['surveyor_ids'].queryset = User.objects.filter(
            is_active=True, role__in=('researcher', 'admin'),
        ).order_by('first_name', 'last_name', 'username')
        self.fields['surveyor_ids'].label_from_instance = lambda user: user.get_full_name() or user.username


def surveyor_names_with_tags(names, surveyors):
    recorded = [part.strip() for part in names.replace('\n', ',').split(',') if part.strip()]
    for user in surveyors:
        name = user.get_full_name() or user.username
        if name not in recorded:
            recorded.append(name)
    return ', '.join(recorded)


class CustomUserCreationForm(UserCreationForm):
    """Form for user registration"""
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Email Address'
        })
    )
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'First Name'
        })
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Last Name'
        })
    )
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Password'
        })
    )
    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Confirm Password'
        })
    )

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].widget.attrs.update({'autofocus': True})

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email is already registered.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['email']
        user.role = 'pending'  # New users are pending approval
        if commit:
            user.save()
        return user


class CustomUserChangeForm(UserChangeForm):
    """Form for user profile changes"""
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')


class LoginForm(forms.Form):
    """Form for user login"""
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Email Address',
            'autofocus': True
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Password'
        })
    )


class CustomPasswordResetForm(PasswordResetForm):
    """Form for password reset"""
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'autocomplete': 'email',
        })
    )

    def save(self, *, request, **kwargs):
        address_hash = salted_hmac('coralsense.password-reset', self.cleaned_data['email'].casefold()).hexdigest()
        if not cache.add(f'password-reset:{address_hash}', True, PASSWORD_RESET_REQUEST_COOLDOWN_SECONDS):
            return

        origin = urlsplit(settings.EMAIL_VERIFICATION_ORIGIN or request.build_absolute_uri('/'))
        kwargs.update(domain_override=origin.netloc, use_https=origin.scheme == 'https')
        return super().save(request=request, **kwargs)

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        origin = f"{context['protocol']}://{context['domain']}/"
        action_path = reverse('password_reset_confirm', kwargs={
            'uidb64': context['uid'], 'token': context['token'],
        })
        context = {
            **context,
            'action_url': urljoin(origin, action_path),
            'logo_url': account_email_logo_url(origin),
            'expiry_hours': settings.PASSWORD_RESET_TIMEOUT // 3600,
        }
        subject = ''.join(render_to_string(subject_template_name, context).splitlines())
        message = EmailMultiAlternatives(subject, render_to_string(email_template_name, context), from_email, [to_email])
        if html_email_template_name:
            message.attach_alternative(render_to_string(html_email_template_name, context), 'text/html')
        try:
            send_account_message(message)
        except OSError:
            # Keep the public response identical regardless of account or provider status.
            logger.warning('Password reset email delivery failed.')


class CustomSetPasswordForm(SetPasswordForm):
    """Form for setting new password after reset"""
    new_password1 = forms.CharField(
        label='New Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'New Password'
        })
    )
    new_password2 = forms.CharField(
        label='Confirm New Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Confirm New Password'
        })
    )
