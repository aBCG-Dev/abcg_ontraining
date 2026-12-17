from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps
from questions.models import RolePermission

# Single source of truth for enforceable capability governance across all 5 study roles.
RBAC_CAPABILITY_SPECS = [
    {
        "module": "Participant Registration",
        "label": "Participant Screening & Enrollment",
        "description": "Screen individuals, create enrollment forms, and update follow-up investigations.",
        "actions": ["View", "Create", "Edit"],
    },
    {
        "module": "Clinical Verification",
        "label": "Clinical Review & Adjudication",
        "description": "Review pending diagnostic workups (CXR/NAAT/EPTB) and confirm Case or Control classification.",
        "actions": ["View", "Approve/Reconcile"],
    },
    {
        "module": "Nikshay Reconciliation",
        "label": "Nikshay & TB Registry Linkage",
        "description": "Search Nikshay records and link or reconcile participant surveillance identifiers.",
        "actions": ["View", "Approve/Reconcile"],
    },
    {
        "module": "Data Export",
        "label": "Data Export & Analytical Datasets",
        "description": "Access the data export hub and download Excel or CSV research datasets.",
        "actions": ["View", "Export"],
    },
    {
        "module": "Data Quality & Deduplication",
        "label": "Data Quality & Deduplication",
        "description": "Inspect completeness/outlier flags and merge duplicate participant clusters.",
        "actions": ["View", "Approve/Reconcile"],
    },
    {
        "module": "Bulk Sync Operations",
        "label": "Field Device Sync Operations",
        "description": "Monitor offline sync staging queues and trigger batch synchronization uploads.",
        "actions": ["View", "Create"],
    },
    {
        "module": "Global Settings Admin",
        "label": "Study Sites & Campaign Settings",
        "description": "View or modify launch/concluding campaign periods and study site configurations.",
        "actions": ["View", "Edit"],
    },
    {
        "module": "Telemetry & Audit Logs",
        "label": "Security Audit Trail & Logs",
        "description": "Audit user creation, role/permission updates, clinical overrides, and sign-in history.",
        "actions": ["View"],
    },
]

ROLE_GOVERNANCE_META = {
    "Super Admin": {
        "scope": "National (All Sites)",
        "workspace": "Operations & System Governance",
        "badge_class": "um-role-super",
        "locked": True,
    },
    "Admin - Scientist": {
        "scope": "National (All Sites)",
        "workspace": "Operations, Analytics & User Admin",
        "badge_class": "um-role-admin",
        "locked": False,
    },
    "Technical Officer": {
        "scope": "State / District",
        "workspace": "Study Monitoring, QA & Analytics",
        "badge_class": "um-role-nodal",
        "locked": False,
    },
    "Nodal Medical Officer": {
        "scope": "District (Clinical Oversight)",
        "workspace": "Verification Pending & Adjudication",
        "badge_class": "um-role-doctor",
        "locked": False,
    },
    "Project Nurse": {
        "scope": "TB Unit (Assigned Site)",
        "workspace": "Field Screening & Tablet Sync",
        "badge_class": "um-role-nurse",
        "locked": False,
    },
}

DEFAULT_PERMISSIONS = {
    "Super Admin": {
        spec["module"]: list(spec["actions"]) for spec in RBAC_CAPABILITY_SPECS
    },
    "Admin - Scientist": {
        "Participant Registration": ["View", "Create", "Edit"],
        "Clinical Verification": ["View"],
        "Nikshay Reconciliation": ["View", "Approve/Reconcile"],
        "Data Export": ["View", "Export"],
        "Data Quality & Deduplication": ["View", "Approve/Reconcile"],
        "Bulk Sync Operations": ["View", "Create"],
        "Global Settings Admin": ["View", "Edit"],
        "Telemetry & Audit Logs": ["View"],
    },
    "Technical Officer": {
        "Participant Registration": ["View"],
        "Clinical Verification": ["View"],
        "Nikshay Reconciliation": ["View", "Approve/Reconcile"],
        "Data Export": ["View", "Export"],
        "Data Quality & Deduplication": ["View", "Approve/Reconcile"],
        "Bulk Sync Operations": ["View"],
        "Global Settings Admin": ["View"],
        "Telemetry & Audit Logs": ["View"],
    },
    "Nodal Medical Officer": {
        "Participant Registration": ["View"],
        "Clinical Verification": ["View", "Approve/Reconcile"],
        "Nikshay Reconciliation": ["View"],
        "Data Export": ["View"],
        "Data Quality & Deduplication": ["View"],
        "Bulk Sync Operations": ["View"],
        "Global Settings Admin": [],
        "Telemetry & Audit Logs": [],
    },
    "Project Nurse": {
        "Participant Registration": ["View", "Create", "Edit"],
        "Clinical Verification": [],
        "Nikshay Reconciliation": ["View", "Approve/Reconcile"],
        "Data Export": [],
        "Data Quality & Deduplication": [],
        "Bulk Sync Operations": ["View", "Create"],
        "Global Settings Admin": [],
        "Telemetry & Audit Logs": [],
    },
}


def has_role_permission(role, module, action):
    """
    Checks if a role is permitted to perform an action on a module.
    Checks explicit RolePermission overrides per (role, module, action) first,
    then falls back cleanly to DEFAULT_PERMISSIONS when no override row exists.
    """
    if role == "Super Admin":
        return True

    override = (
        RolePermission.objects.filter(role=role, module=module, action=action)
        .values_list("allowed", flat=True)
        .first()
    )
    if override is not None:
        return bool(override)

    role_rules = DEFAULT_PERMISSIONS.get(role, {})
    return action in role_rules.get(module, [])


def check_request_permission(request, module, action, *, json_mode=False):
    """
    Enforces capability-level permission on an authenticated request.
    Returns None when permitted, or an error response (redirect / 403 JSON) when denied.
    """
    if request.user.is_superuser:
        return None
    profile = getattr(request.user, "profile", None)
    role = getattr(profile, "role", "Project Nurse") if profile else ""
    if role == "Super Admin" or has_role_permission(role, module, action):
        return None

    msg = f"Permission denied. Role '{role}' is not allowed to {action.lower()} '{module}'."
    if json_mode:
        return JsonResponse({"status": "error", "error": msg, "message": msg}, status=403)
    messages.error(request, msg)
    fallback_url = "questions:home" if role == "Project Nurse" else "questions:dashboard_home"
    return redirect(fallback_url)


def group_required(*group_names):
    """
    Decorator that checks if the logged in user belongs to at least one of the specified Groups.
    Super Admin / superusers bypass this check.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("questions:home")
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
                
            # Check native group membership
            if request.user.groups.filter(name__in=group_names).exists():
                return view_func(request, *args, **kwargs)
                
            # Fallback checks on UserProfile.role
            profile = getattr(request.user, "profile", None)
            if profile and profile.role in group_names:
                return view_func(request, *args, **kwargs)
                
            messages.error(request, f"Permission denied. Required Group: {', '.join(group_names)}")
            return redirect("questions:home")
        return _wrapped_view
    return decorator


def role_required(allowed_roles):
    """
    Decorator that checks if the logged in user has one of the allowed roles/groups.
    Super Admin has access to everything.
    """
    return group_required(*allowed_roles)


def permission_required(module, action):
    """
    Decorator that checks if the user's role/group has permission for a specific module and action.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("questions:home")
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
                
            profile = getattr(request.user, "profile", None)
            if not profile:
                return HttpResponseForbidden("User profile not found.")
                
            role = profile.role
            if not has_role_permission(role, module, action):
                messages.error(request, f"Permission denied. Role '{role}' is not allowed to {action.lower()} '{module}' operations.")
                return redirect("questions:home")
                
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator
