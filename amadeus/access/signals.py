from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Role, RoleAssignment
from .resolver import bump_version


@receiver(post_save, sender=Role, dispatch_uid="access_role_saved")
@receiver(post_delete, sender=Role, dispatch_uid="access_role_deleted")
@receiver(post_save, sender=RoleAssignment, dispatch_uid="access_assignment_saved")
@receiver(post_delete, sender=RoleAssignment, dispatch_uid="access_assignment_deleted")
def _invalidate(sender, **kwargs):
    bump_version()
