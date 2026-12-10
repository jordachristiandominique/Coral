from django.urls import reverse

from .models import ActivityLog, Notification


def can_view_activity_logs(user):
    return user.is_authenticated and user.is_active and (user.is_admin() or user.is_superadmin())


def record_activity(actor, *, module, action, target_type, target_id, description):
    return ActivityLog.objects.create(
        actor_id=actor.pk,
        actor_name=actor.get_full_name() or actor.username,
        actor_role=actor.role,
        module=module,
        action=action,
        target_type=target_type,
        target_id=target_id,
        description=description,
    )


def record_upload(actor, repository, transect, image_count, *, is_new):
    """Save the audit entry for one upload inside the caller's upload transaction."""
    images = f'{image_count} image{"" if image_count == 1 else "s"}'
    if is_new:
        action = ActivityLog.Action.REPOSITORY_UPLOADED
        description = f'{repository.name} was uploaded with {transect.label} ({images}).'
    else:
        action = ActivityLog.Action.TRANSECT_UPLOADED
        description = f'{transect.label} ({images}) was uploaded to {repository.name}.'
    return record_activity(
        actor,
        module=ActivityLog.Module.REPOSITORIES,
        action=action,
        target_type=ActivityLog.Target.REPOSITORY,
        target_id=repository.pk,
        description=description,
    )


def record_trash_action(actor, repository, action):
    """Save the audit entry for a Trash action; record a permanent deletion before deleting the rows."""
    owner = repository.user.get_full_name() or repository.user.username
    name = f'{repository.name} (uploaded by {owner})'
    if action == ActivityLog.Action.REPOSITORY_TRASHED:
        description = f'{name} was moved to trash.'
    elif action == ActivityLog.Action.REPOSITORY_RESTORED:
        description = f'{name} was restored from trash.'
    else:
        transects, images = repository.transects.count(), repository.images.count()
        description = (
            f'{name} was permanently deleted with {transects} transect{"" if transects == 1 else "s"} '
            f'and {images} image{"" if images == 1 else "s"}.'
        )
    return record_activity(
        actor,
        module=ActivityLog.Module.REPOSITORIES,
        action=action,
        target_type=ActivityLog.Target.REPOSITORY,
        target_id=repository.pk,
        description=description,
    )


def record_account_approval(actor, researcher):
    """Save the audit entry and recipient alert inside the caller's approval transaction."""
    name = researcher.get_full_name() or f'User #{researcher.pk}'
    activity = record_activity(
        actor,
        module=ActivityLog.Module.ACCOUNTS,
        action=ActivityLog.Action.ACCOUNT_APPROVED,
        target_type=ActivityLog.Target.USER,
        target_id=researcher.pk,
        description=f'{name} was approved as a researcher.',
    )
    Notification.objects.create(
        recipient=researcher,
        activity=activity,
        verb='account_approved',
        message='Your account has been approved — welcome to CoralSense!',
        url=reverse('researcher_dashboard'),
    )
