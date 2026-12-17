from django.db import migrations


def cleanup_legacy_role_permissions(apps, schema_editor):
    """
    Removes obsolete module/action rows from RolePermission that were not bound
    to real views or used pre-refactor names (e.g. 'Diagnostic Review (Doctor)').
    Runtime enforcement now reads per-(role, module, action) overrides with clean
    DEFAULT_PERMISSIONS fallback.
    """
    RolePermission = apps.get_model("questions", "RolePermission")
    valid_pairs = {
        ("Participant Registration", "View"),
        ("Participant Registration", "Create"),
        ("Participant Registration", "Edit"),
        ("Clinical Verification", "View"),
        ("Clinical Verification", "Approve/Reconcile"),
        ("Nikshay Reconciliation", "View"),
        ("Nikshay Reconciliation", "Approve/Reconcile"),
        ("Data Export", "View"),
        ("Data Export", "Export"),
        ("Data Quality & Deduplication", "View"),
        ("Data Quality & Deduplication", "Approve/Reconcile"),
        ("Bulk Sync Operations", "View"),
        ("Bulk Sync Operations", "Create"),
        ("Global Settings Admin", "View"),
        ("Global Settings Admin", "Edit"),
        ("Telemetry & Audit Logs", "View"),
    }

    RolePermission.objects.filter(role="Super Admin").delete()
    for rp in RolePermission.objects.all():
        if (rp.module, rp.action) not in valid_pairs:
            rp.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("questions", "0052_update_rbac_roles"),
    ]

    operations = [
        migrations.RunPython(cleanup_legacy_role_permissions, migrations.RunPython.noop),
    ]
