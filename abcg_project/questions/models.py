from django.core.exceptions import ValidationError
from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone




class UserProfile(models.Model):
    ROLE_CHOICES = [
        ("Super Admin", "Super Admin"),
        ("Admin - Scientist", "Admin - Scientist"),
        ("Technical Officer", "Technical Officer"),
        ("Nodal Medical Officer", "Nodal Medical Officer"),
        ("Project Nurse", "Project Nurse"),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=50, choices=ROLE_CHOICES, default="Project Nurse")
    state_id = models.IntegerField(null=True, blank=True, db_index=True)
    state = models.CharField(max_length=100, default="Tamil Nadu")
    district_id = models.IntegerField(null=True, blank=True, db_index=True)
    district = models.CharField(max_length=100, default="Tiruvallur")
    tbu_id = models.IntegerField(null=True, blank=True, db_index=True)
    tb_unit = models.CharField(max_length=100, default="Tiruvallur TU")

    def clean(self):
        super().clean()
        if self.role == "Project Nurse":
            cleaned_tbu = (self.tb_unit or "").strip()
            if not cleaned_tbu or cleaned_tbu.upper() in ("ALL TB UNITS", "GLOBAL"):
                raise ValidationError({"tb_unit": "A Project Nurse must be assigned to a specific TB Unit."})
            conflict = find_assigned_project_nurse(cleaned_tbu, exclude_user_id=self.user_id)
            if conflict:
                raise ValidationError({
                    "tb_unit": f"TB Unit '{cleaned_tbu}' is already assigned to Project Nurse '{conflict.user.username}'. Only one Project Nurse is allowed per TB Unit."
                })

    def save(self, *args, **kwargs):
        populate_jurisdiction_ids(self)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} Profile ({self.role})"


def find_assigned_project_nurse(tb_unit, exclude_user_id=None):
    """Return an existing Project Nurse UserProfile assigned to the given TB Unit, if any."""
    cleaned_tbu = str(tb_unit or "").strip()
    if not cleaned_tbu or cleaned_tbu.upper() in ("ALL TB UNITS", "GLOBAL"):
        return None
    qs = UserProfile.objects.select_related("user").filter(
        role="Project Nurse",
        tb_unit__iexact=cleaned_tbu,
    )
    if exclude_user_id:
        qs = qs.exclude(user_id=exclude_user_id)
    return qs.first()


class AuditLog(models.Model):
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_actions")
    action = models.CharField(max_length=255)
    target_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_targets")
    timestamp = models.DateTimeField(auto_now_add=True)
    ip_address = models.CharField(max_length=45, blank=True, null=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.actor} - {self.action} on {self.target_user} at {self.timestamp}"


class RolePermission(models.Model):
    role = models.CharField(max_length=50, choices=UserProfile.ROLE_CHOICES)
    module = models.CharField(max_length=100)
    action = models.CharField(max_length=100)
    allowed = models.BooleanField(default=False)

    class Meta:
        unique_together = ("role", "module", "action")

    def __str__(self):
        return f"{self.role} - {self.module} - {self.action}: {self.allowed}"


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance, full_name=instance.get_full_name() or instance.username)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if not hasattr(instance, "profile"):
        UserProfile.objects.create(user=instance, full_name=instance.get_full_name() or instance.username)
    instance.profile.save()


@receiver(post_save, sender=UserProfile)
def sync_user_groups(sender, instance, **kwargs):
    """
    Automatically synchronize native Django Group memberships whenever UserProfile.role is updated.
    If role is Super Admin, sets is_superuser and is_staff to True.
    """
    user = instance.user
    role = instance.role
    if role:
        from django.contrib.auth.models import Group
        # Get or create group
        group, _ = Group.objects.get_or_create(name=role)
        # Clear other role groups
        all_roles = [r[0] for r in UserProfile.ROLE_CHOICES] + ["Admin", "Nodal Officer", "Doctor"]
        for r in all_roles:
            if r != role:
                try:
                    g = Group.objects.get(name=r)
                    user.groups.remove(g)
                except Group.DoesNotExist:
                    pass
        user.groups.add(group)
        
        # Super Admin updates
        if role == "Super Admin":
            if not user.is_superuser or not user.is_staff:
                User.objects.filter(pk=user.pk).update(is_superuser=True, is_staff=True)
        else:
            if user.is_superuser or user.is_staff:
                User.objects.filter(pk=user.pk).update(is_superuser=False, is_staff=False)


def populate_jurisdiction_ids(instance):
    """
    Automatically resolves and attaches numeric state_id, district_id, and tbu_id
    based on the entity's tb_unit, district, and state.
    Guarantees high-speed indexed lookups and export codebook alignment.
    """
    try:
        if hasattr(instance, "tb_unit") and instance.tb_unit:
            from questions.locations_data import lookup_jurisdiction_by_tbu
            match = lookup_jurisdiction_by_tbu(
                instance.tb_unit,
                getattr(instance, "district", None),
                getattr(instance, "state", None),
            )
            if match:
                if getattr(instance, "state_id", None) is None:
                    instance.state_id = match["state_id"]
                if getattr(instance, "district_id", None) is None:
                    instance.district_id = match["district_id"]
                if getattr(instance, "tbu_id", None) is None:
                    instance.tbu_id = match["tbu_id"]
    except Exception:
        pass


class Participant(models.Model):
    CLASSIFICATION_CHOICES = [
        ("Case", "Case"),
        ("Control", "Control"),
        ("Pending", "Pending"),
        ("Not Eligible", "Not Eligible"),
        ("TPT", "TPT"),
        ("TPT+BCG", "TPT+BCG"),
        ("Excluded", "Excluded"),
    ]

    first_name = models.CharField(max_length=100, default="")
    last_name = models.CharField(max_length=100, default="")
    dob = models.DateField(null=True, blank=True)
    secondary_phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    
    full_name = models.CharField(max_length=250)
    study_id = models.CharField(max_length=50, unique=True)
    screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    legacy_study_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    legacy_screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    nikshay_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    reconciliation_status = models.CharField(max_length=50, default="UNRECONCILED", db_index=True)
    contact_number = models.CharField(max_length=15, blank=True, null=True)
    age = models.IntegerField()
    gender = models.CharField(max_length=20)
    date_enroll = models.DateField()
    
    # Geography & Campaign wash-out details
    state_id = models.IntegerField(null=True, blank=True, db_index=True)
    state = models.CharField(max_length=100, default="Tamil Nadu")
    district_id = models.IntegerField(null=True, blank=True, db_index=True)
    district = models.CharField(max_length=100, default="Tiruvallur")
    tbu_id = models.IntegerField(null=True, blank=True, db_index=True)
    tb_unit = models.CharField(max_length=100, default="Tiruvallur TU")
    facility = models.CharField(max_length=100, default="Local Clinic")
    village = models.CharField(max_length=150, default="")
    pincode = models.CharField(max_length=20, default="")
    demographic_area = models.CharField(max_length=100, default="Unknown")
    campaign_completion_date = models.DateField(null=True, blank=True)

    # New Sector & additional details fields
    sector = models.CharField(max_length=50, default="Public Sector")
    case_finding_type = models.CharField(max_length=100, blank=True, null=True)
    private_facility = models.CharField(max_length=150, blank=True, null=True)
    public_phi = models.CharField(max_length=150, blank=True, null=True)
    father_husband_name = models.CharField(max_length=150, blank=True, null=True)
    secondary_phone_1 = models.CharField(max_length=15, blank=True, null=True)
    secondary_phone_2 = models.CharField(max_length=15, blank=True, null=True)
    secondary_phone_3 = models.CharField(max_length=15, blank=True, null=True)
    taluka_block = models.CharField(max_length=150, blank=True, null=True)
    landmark = models.CharField(max_length=250, blank=True, null=True)

    # Additional Verification & Tracking fields
    has_government_id = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    government_id_name = models.CharField(max_length=150, blank=True, null=True)
    recently_changed_phone = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    previous_phone_number = models.CharField(max_length=15, blank=True, null=True)
    recently_changed_address = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    previous_address = models.TextField(blank=True, null=True)
    
    # Contact Person Details
    contact_person_name = models.CharField(max_length=150, blank=True, null=True)
    contact_person_phone = models.CharField(max_length=15, blank=True, null=True)
    contact_person_address = models.TextField(blank=True, null=True)
    
    # Informant Details
    informant_name = models.CharField(max_length=150, blank=True, null=True)
    informant_designation = models.CharField(max_length=150, blank=True, null=True)

    # PTB Screening & Testing fields
    ptb_screened = models.BooleanField(default=False)
    ptb_test_registered = models.BooleanField(default=False)
    ptb_test_type = models.CharField(max_length=100, blank=True, null=True)
    ptb_test_result = models.CharField(max_length=100, blank=True, null=True)
    ptb_test_date = models.DateField(blank=True, null=True)
    ptb_test_facility = models.CharField(max_length=150, blank=True, null=True)
    ptb_test_details = models.TextField(default="{}")
    
    # EPTB Screening fields
    eptb_screened = models.BooleanField(default=False)
    eptb_details = models.TextField(default="{}")
    
    # New Socio-Demographics
    marital_status = models.CharField(max_length=50, default="Unknown")
    occupation = models.CharField(max_length=150, default="Unknown")
    socioeconomic_status = models.CharField(max_length=50, default="Unknown")
    questionnaire_answers = models.TextField(default="{}")
    
    # Symptoms & Clinical Risk Profiles
    symptoms = models.TextField(default="")
    risk_factors = models.TextField(default="")
    hiv_status = models.CharField(max_length=50, default="Unknown")
    
    # Clinical Risk Parameters (HRG Checklist)
    weight_kg = models.FloatField(default=0.0)
    height_cm = models.FloatField(default=0.0)
    bmi = models.FloatField(default=0.0)
    
    past_tb = models.BooleanField(default=False)
    diabetes = models.BooleanField(default=False)
    smoker = models.BooleanField(default=False)
    close_contact = models.BooleanField(default=False)
    
    # TPT questions fields
    tpt_undergone = models.CharField(max_length=20, default="No")
    tpt_status = models.CharField(max_length=50, blank=True, null=True)
    tpt_contact_known = models.CharField(max_length=20, blank=True, null=True)
    tpt_history = models.CharField(max_length=100, blank=True, null=True)
    tpt_start_date = models.DateField(blank=True, null=True)
    tpt_end_date = models.DateField(blank=True, null=True)
    tpt_duration_months = models.IntegerField(blank=True, null=True)
    tpt_regimen = models.CharField(max_length=250, blank=True, null=True)
    tpt_risk_factor = models.CharField(max_length=250, blank=True, null=True)

    # BCG Vaccine Evidence Grade
    bcg_evidence = models.CharField(max_length=100, default="No evidence")
    
    # Eligibility Gates Results
    eligible = models.BooleanField(default=True)
    eligible_bcg_campaign = models.BooleanField(default=False, verbose_name="Eligible for BCG vaccine during campaign period")
    bcg_eligibility_criteria = models.TextField(blank=True, null=True, verbose_name="Eligibility Criteria for Adult BCG Vaccination")
    match_hrg = models.CharField(max_length=500, blank=True, null=True) # Assigned primary HRG group
    
    # BCG Vaccine Verification Step 7 Details
    bcg_status = models.CharField(max_length=50, default="No") # "No", "Yes (Verified via Registry)", "Yes (Manually Verified)"
    bcg_beneficiary_id = models.CharField(max_length=100, blank=True, null=True)
    bcg_ben_mobile_number = models.CharField(max_length=50, blank=True, null=True)
    bcg_ben_gender = models.CharField(max_length=50, blank=True, null=True)
    bcg_date = models.CharField(max_length=50, blank=True, null=True)
    bcg_registration_mode = models.CharField(max_length=100, blank=True, null=True)
    bcg_dob = models.CharField(max_length=50, blank=True, null=True)
    bcg_age = models.IntegerField(blank=True, null=True)
    bcg_vaccination_status = models.CharField(max_length=50, blank=True, null=True)
    bcg_first_name = models.CharField(max_length=150, blank=True, null=True)
    bcg_last_name = models.CharField(max_length=150, blank=True, null=True)
    bcg_site_id = models.CharField(max_length=50, blank=True, null=True)
    bcg_approved_by = models.CharField(max_length=50, blank=True, null=True)
    bcg_beneficiary_type_name = models.CharField(max_length=250, blank=True, null=True)
    bcg_pincode = models.CharField(max_length=20, blank=True, null=True)
    bcg_address = models.TextField(blank=True, null=True)
    bcg_facility_id = models.CharField(max_length=50, blank=True, null=True)
    bcg_scar = models.CharField(max_length=20, blank=True, null=True)
    bcg_scar_file = models.FileField(upload_to="bcg_scar_records/", blank=True, null=True)
    bcg_has_record = models.CharField(max_length=20, blank=True, null=True)
    bcg_record_file = models.FileField(upload_to="bcg_records/", blank=True, null=True)
    cxr_record_file = models.FileField(upload_to="cxr_records/", blank=True, null=True)
    
    # Legacy fields for backward compatibility
    bcg_vaccination_date = models.DateField(blank=True, null=True)
    bcg_vaccine_name = models.CharField(max_length=100, default="BCG")
    bcg_batch_number = models.CharField(max_length=100, blank=True, null=True)
    bcg_facility = models.CharField(max_length=250, blank=True, null=True)

    # Classification
    consent = models.CharField(max_length=10, blank=True, null=True, verbose_name="Informed Consent")
    classification = models.CharField(max_length=25, choices=CLASSIFICATION_CHOICES, default="Pending")
    classification_reason = models.TextField(blank=True, default="")
    
    # Sync metadata
    synced = models.BooleanField(default=False)
    sync_receipt_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    sync_verified_at = models.DateTimeField(null=True, blank=True)
    sync_error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_participants")

    @property
    def current_age(self):
        return self.age

    @property
    def current_address(self):
        return self.address

    @property
    def current_taluka_block(self):
        return self.taluka_block

    @property
    def current_landmark(self):
        return self.landmark

    @property
    def current_village(self):
        return self.village

    @property
    def current_pincode(self):
        return self.pincode

    def save(self, *args, **kwargs):
        populate_jurisdiction_ids(self)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} ({self.study_id})"


class Symptom(models.Model):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=250)
    display_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return self.name


class RiskFactor(models.Model):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=250)
    is_target_hrg = models.BooleanField(default=False)
    display_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return self.name


class Question(models.Model):
    FIELD_TYPE_CHOICES = [
        ("radio", "Radio buttons"),
        ("select", "Dropdown list"),
    ]

    code = models.CharField(max_length=100, unique=True)
    label = models.CharField(max_length=250)
    step = models.IntegerField(default=1)
    field_type = models.CharField(max_length=20, choices=FIELD_TYPE_CHOICES, default="select")
    display_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["step", "display_order", "id"]

    def __str__(self):
        return f"Step {self.step}: {self.label} ({self.code})"


class Option(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=250)
    display_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]
        unique_together = ("question", "code")

    def __str__(self):
        return f"{self.question.label} - {self.name}"


class BcgVaccination(models.Model):
    beneficiary_id = models.CharField(max_length=100, unique=True, db_index=True)
    first_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    beneficiary_gender = models.CharField(max_length=50, blank=True, default="")
    ben_gender = models.CharField(max_length=50, blank=True, default="")
    age = models.IntegerField(null=True, blank=True)
    ben_mobile_number = models.CharField(max_length=50, blank=True, default="")
    dob = models.CharField(max_length=50, blank=True, default="")
    date = models.CharField(max_length=50, blank=True, default="")
    registration_mode = models.CharField(max_length=100, blank=True, default="")
    vaccination_status = models.CharField(max_length=50, blank=True, default="")
    beneficiary_type_name = models.CharField(max_length=250, blank=True, default="")
    pincode = models.CharField(max_length=20, blank=True, default="")
    address = models.TextField(blank=True, default="")
    facility_id = models.CharField(max_length=50, blank=True, default="")
    site_id = models.CharField(max_length=50, blank=True, default="")
    approved_by = models.CharField(max_length=50, blank=True, default="")
    date_created = models.CharField(max_length=100, blank=True, default="")

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.beneficiary_id})"


class TptIndividual(models.Model):
    first_name = models.CharField(max_length=100, default="")
    last_name = models.CharField(max_length=100, default="")
    dob = models.DateField(null=True, blank=True)
    secondary_phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    
    full_name = models.CharField(max_length=250)
    study_id = models.CharField(max_length=50, unique=True)
    screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    legacy_study_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    legacy_screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    nikshay_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    reconciliation_status = models.CharField(max_length=50, default="UNRECONCILED", db_index=True)
    contact_number = models.CharField(max_length=15, blank=True, null=True)
    age = models.IntegerField()
    gender = models.CharField(max_length=20)
    date_enroll = models.DateField()
    
    # Geography & Campaign wash-out details
    state_id = models.IntegerField(null=True, blank=True, db_index=True)
    state = models.CharField(max_length=100, default="Tamil Nadu")
    district_id = models.IntegerField(null=True, blank=True, db_index=True)
    district = models.CharField(max_length=100, default="Tiruvallur")
    tbu_id = models.IntegerField(null=True, blank=True, db_index=True)
    tb_unit = models.CharField(max_length=100, default="Tiruvallur TU")
    facility = models.CharField(max_length=100, default="Local Clinic")
    village = models.CharField(max_length=150, default="")
    pincode = models.CharField(max_length=20, default="")
    demographic_area = models.CharField(max_length=100, default="Unknown")
    campaign_completion_date = models.DateField(null=True, blank=True)

    # New Sector & additional details fields
    sector = models.CharField(max_length=50, default="Public Sector")
    case_finding_type = models.CharField(max_length=100, blank=True, null=True)
    private_facility = models.CharField(max_length=150, blank=True, null=True)
    public_phi = models.CharField(max_length=150, blank=True, null=True)
    father_husband_name = models.CharField(max_length=150, blank=True, null=True)
    secondary_phone_1 = models.CharField(max_length=15, blank=True, null=True)
    secondary_phone_2 = models.CharField(max_length=15, blank=True, null=True)
    secondary_phone_3 = models.CharField(max_length=15, blank=True, null=True)
    taluka_block = models.CharField(max_length=150, blank=True, null=True)
    landmark = models.CharField(max_length=250, blank=True, null=True)

    # Additional Verification & Tracking fields
    has_government_id = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    government_id_name = models.CharField(max_length=150, blank=True, null=True)
    recently_changed_phone = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    previous_phone_number = models.CharField(max_length=15, blank=True, null=True)
    recently_changed_address = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    previous_address = models.TextField(blank=True, null=True)
    
    # Contact Person Details
    contact_person_name = models.CharField(max_length=150, blank=True, null=True)
    contact_person_phone = models.CharField(max_length=15, blank=True, null=True)
    contact_person_address = models.TextField(blank=True, null=True)
    
    # Informant Details
    informant_name = models.CharField(max_length=150, blank=True, null=True)
    informant_designation = models.CharField(max_length=150, blank=True, null=True)

    # PTB Screening & Testing fields
    ptb_screened = models.BooleanField(default=False)
    ptb_test_registered = models.BooleanField(default=False)
    ptb_test_type = models.CharField(max_length=100, blank=True, null=True)
    ptb_test_result = models.CharField(max_length=100, blank=True, null=True)
    ptb_test_date = models.DateField(blank=True, null=True)
    ptb_test_facility = models.CharField(max_length=150, blank=True, null=True)
    ptb_test_details = models.TextField(default="{}")
    
    # EPTB Screening fields
    eptb_screened = models.BooleanField(default=False)
    eptb_details = models.TextField(default="{}")
    
    # New Socio-Demographics
    marital_status = models.CharField(max_length=50, default="Unknown")
    occupation = models.CharField(max_length=150, default="Unknown")
    socioeconomic_status = models.CharField(max_length=50, default="Unknown")
    questionnaire_answers = models.TextField(default="{}")
    
    # Symptoms & Clinical Risk Profiles
    symptoms = models.TextField(default="")
    risk_factors = models.TextField(default="")
    hiv_status = models.CharField(max_length=50, default="Unknown")
    
    # Clinical Risk Parameters (HRG Checklist)
    weight_kg = models.FloatField(default=0.0)
    height_cm = models.FloatField(default=0.0)
    bmi = models.FloatField(default=0.0)
    
    past_tb = models.BooleanField(default=False)
    diabetes = models.BooleanField(default=False)
    smoker = models.BooleanField(default=False)
    close_contact = models.BooleanField(default=False)
    
    # TPT questions fields
    tpt_undergone = models.CharField(max_length=20, default="No")
    tpt_status = models.CharField(max_length=50, blank=True, null=True)
    tpt_contact_known = models.CharField(max_length=20, blank=True, null=True)
    tpt_history = models.CharField(max_length=100, blank=True, null=True)
    tpt_start_date = models.DateField(blank=True, null=True)
    tpt_end_date = models.DateField(blank=True, null=True)
    tpt_duration_months = models.IntegerField(blank=True, null=True)
    tpt_regimen = models.CharField(max_length=250, blank=True, null=True)
    tpt_risk_factor = models.CharField(max_length=250, blank=True, null=True)

    # BCG Vaccine Evidence Grade
    bcg_evidence = models.CharField(max_length=100, default="No evidence")
    
    # Eligibility Gates Results
    eligible = models.BooleanField(default=True)
    eligible_bcg_campaign = models.BooleanField(default=False, verbose_name="Eligible for BCG vaccine during campaign period")
    bcg_eligibility_criteria = models.TextField(blank=True, null=True, verbose_name="Eligibility Criteria for Adult BCG Vaccination")
    match_hrg = models.CharField(max_length=500, blank=True, null=True) # Assigned primary HRG group
    
    # BCG Vaccine Verification Step 7 Details
    bcg_status = models.CharField(max_length=50, default="No") # "No", "Yes (Verified via Registry)", "Yes (Manually Verified)"
    bcg_beneficiary_id = models.CharField(max_length=100, blank=True, null=True)
    bcg_ben_mobile_number = models.CharField(max_length=50, blank=True, null=True)
    bcg_ben_gender = models.CharField(max_length=50, blank=True, null=True)
    bcg_date = models.CharField(max_length=50, blank=True, null=True)
    bcg_registration_mode = models.CharField(max_length=100, blank=True, null=True)
    bcg_dob = models.CharField(max_length=50, blank=True, null=True)
    bcg_age = models.IntegerField(blank=True, null=True)
    bcg_vaccination_status = models.CharField(max_length=50, blank=True, null=True)
    bcg_first_name = models.CharField(max_length=150, blank=True, null=True)
    bcg_last_name = models.CharField(max_length=150, blank=True, null=True)
    bcg_site_id = models.CharField(max_length=50, blank=True, null=True)
    bcg_approved_by = models.CharField(max_length=50, blank=True, null=True)
    bcg_beneficiary_type_name = models.CharField(max_length=250, blank=True, null=True)
    bcg_pincode = models.CharField(max_length=20, blank=True, null=True)
    bcg_address = models.TextField(blank=True, null=True)
    bcg_facility_id = models.CharField(max_length=50, blank=True, null=True)
    bcg_scar = models.CharField(max_length=20, blank=True, null=True)
    bcg_scar_file = models.FileField(upload_to="bcg_scar_records/", blank=True, null=True)
    bcg_has_record = models.CharField(max_length=20, blank=True, null=True)
    bcg_record_file = models.FileField(upload_to="bcg_records/", blank=True, null=True)
    cxr_record_file = models.FileField(upload_to="cxr_records/", blank=True, null=True)
    
    # Legacy fields for backward compatibility
    bcg_vaccination_date = models.DateField(blank=True, null=True)
    bcg_vaccine_name = models.CharField(max_length=100, default="BCG")
    bcg_batch_number = models.CharField(max_length=100, blank=True, null=True)
    bcg_facility = models.CharField(max_length=250, blank=True, null=True)

    # Classification
    consent = models.CharField(max_length=10, blank=True, null=True, verbose_name="Informed Consent")
    classification = models.CharField(max_length=25, default="Pending")
    classification_reason = models.TextField(blank=True, default="")
    
    # Sync metadata
    synced = models.BooleanField(default=False)
    sync_receipt_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    sync_verified_at = models.DateTimeField(null=True, blank=True)
    sync_error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_tpt_individuals")

    @property
    def current_age(self):
        return self.age

    @property
    def current_address(self):
        return self.address

    @property
    def current_taluka_block(self):
        return self.taluka_block

    @property
    def current_landmark(self):
        return self.landmark

    @property
    def current_village(self):
        return self.village

    @property
    def current_pincode(self):
        return self.pincode

    def save(self, *args, **kwargs):
        populate_jurisdiction_ids(self)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[TPT] {self.full_name} ({self.study_id})"


class IneligibleIndividual(models.Model):
    first_name = models.CharField(max_length=100, default="")
    last_name = models.CharField(max_length=100, default="")
    dob = models.DateField(null=True, blank=True)
    secondary_phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    
    full_name = models.CharField(max_length=250)
    study_id = models.CharField(max_length=50, unique=True)
    screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    legacy_study_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    legacy_screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    nikshay_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    reconciliation_status = models.CharField(max_length=50, default="UNRECONCILED", db_index=True)
    contact_number = models.CharField(max_length=15, blank=True, null=True)
    age = models.IntegerField()
    gender = models.CharField(max_length=20)
    date_enroll = models.DateField()
    
    # Geography & Campaign wash-out details
    state_id = models.IntegerField(null=True, blank=True, db_index=True)
    state = models.CharField(max_length=100, default="Tamil Nadu")
    district_id = models.IntegerField(null=True, blank=True, db_index=True)
    district = models.CharField(max_length=100, default="Tiruvallur")
    tbu_id = models.IntegerField(null=True, blank=True, db_index=True)
    tb_unit = models.CharField(max_length=100, default="Tiruvallur TU")
    facility = models.CharField(max_length=100, default="Local Clinic")
    village = models.CharField(max_length=150, default="")
    pincode = models.CharField(max_length=20, default="")
    demographic_area = models.CharField(max_length=100, default="Unknown")
    campaign_completion_date = models.DateField(null=True, blank=True)

    # New Sector & additional details fields
    sector = models.CharField(max_length=50, default="Public Sector")
    case_finding_type = models.CharField(max_length=100, blank=True, null=True)
    private_facility = models.CharField(max_length=150, blank=True, null=True)
    public_phi = models.CharField(max_length=150, blank=True, null=True)
    father_husband_name = models.CharField(max_length=150, blank=True, null=True)
    secondary_phone_1 = models.CharField(max_length=15, blank=True, null=True)
    secondary_phone_2 = models.CharField(max_length=15, blank=True, null=True)
    secondary_phone_3 = models.CharField(max_length=15, blank=True, null=True)
    taluka_block = models.CharField(max_length=150, blank=True, null=True)
    landmark = models.CharField(max_length=250, blank=True, null=True)

    # Additional Verification & Tracking fields
    has_government_id = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    government_id_name = models.CharField(max_length=150, blank=True, null=True)
    recently_changed_phone = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    previous_phone_number = models.CharField(max_length=15, blank=True, null=True)
    recently_changed_address = models.CharField(max_length=10, choices=[("Yes", "Yes"), ("No", "No")], default="No", blank=True, null=True)
    previous_address = models.TextField(blank=True, null=True)
    
    # Contact Person Details
    contact_person_name = models.CharField(max_length=150, blank=True, null=True)
    contact_person_phone = models.CharField(max_length=15, blank=True, null=True)
    contact_person_address = models.TextField(blank=True, null=True)
    
    # Informant Details
    informant_name = models.CharField(max_length=150, blank=True, null=True)
    informant_designation = models.CharField(max_length=150, blank=True, null=True)

    # PTB Screening & Testing fields
    ptb_screened = models.BooleanField(default=False)
    ptb_test_registered = models.BooleanField(default=False)
    ptb_test_type = models.CharField(max_length=100, blank=True, null=True)
    ptb_test_result = models.CharField(max_length=100, blank=True, null=True)
    ptb_test_date = models.DateField(blank=True, null=True)
    ptb_test_facility = models.CharField(max_length=150, blank=True, null=True)
    ptb_test_details = models.TextField(default="{}")
    
    # EPTB Screening fields
    eptb_screened = models.BooleanField(default=False)
    eptb_details = models.TextField(default="{}")
    
    # New Socio-Demographics
    marital_status = models.CharField(max_length=50, default="Unknown")
    occupation = models.CharField(max_length=150, default="Unknown")
    socioeconomic_status = models.CharField(max_length=50, default="Unknown")
    questionnaire_answers = models.TextField(default="{}")
    
    # Symptoms & Clinical Risk Profiles
    symptoms = models.TextField(default="")
    risk_factors = models.TextField(default="")
    hiv_status = models.CharField(max_length=50, default="Unknown")
    
    # Clinical Risk Parameters (HRG Checklist)
    weight_kg = models.FloatField(default=0.0)
    height_cm = models.FloatField(default=0.0)
    bmi = models.FloatField(default=0.0)
    
    past_tb = models.BooleanField(default=False)
    diabetes = models.BooleanField(default=False)
    smoker = models.BooleanField(default=False)
    close_contact = models.BooleanField(default=False)
    
    # TPT questions fields
    tpt_undergone = models.CharField(max_length=20, default="No")
    tpt_status = models.CharField(max_length=50, blank=True, null=True)
    tpt_contact_known = models.CharField(max_length=20, blank=True, null=True)
    tpt_history = models.CharField(max_length=100, blank=True, null=True)
    tpt_start_date = models.DateField(blank=True, null=True)
    tpt_end_date = models.DateField(blank=True, null=True)
    tpt_duration_months = models.IntegerField(blank=True, null=True)
    tpt_regimen = models.CharField(max_length=250, blank=True, null=True)
    tpt_risk_factor = models.CharField(max_length=250, blank=True, null=True)

    # BCG Vaccine Evidence Grade
    bcg_evidence = models.CharField(max_length=100, default="No evidence")
    
    # Eligibility Gates Results
    eligible = models.BooleanField(default=False)
    eligible_bcg_campaign = models.BooleanField(default=False, verbose_name="Eligible for BCG vaccine during campaign period")
    bcg_eligibility_criteria = models.TextField(blank=True, null=True, verbose_name="Eligibility Criteria for Adult BCG Vaccination")
    match_hrg = models.CharField(max_length=500, blank=True, null=True) # Assigned primary HRG group
    
    # BCG Vaccine Verification Step 7 Details
    bcg_status = models.CharField(max_length=50, default="No") # "No", "Yes (Verified via Registry)", "Yes (Manually Verified)"
    bcg_beneficiary_id = models.CharField(max_length=100, blank=True, null=True)
    bcg_ben_mobile_number = models.CharField(max_length=50, blank=True, null=True)
    bcg_ben_gender = models.CharField(max_length=50, blank=True, null=True)
    bcg_date = models.CharField(max_length=50, blank=True, null=True)
    bcg_registration_mode = models.CharField(max_length=100, blank=True, null=True)
    bcg_dob = models.CharField(max_length=50, blank=True, null=True)
    bcg_age = models.IntegerField(blank=True, null=True)
    bcg_vaccination_status = models.CharField(max_length=50, blank=True, null=True)
    bcg_first_name = models.CharField(max_length=150, blank=True, null=True)
    bcg_last_name = models.CharField(max_length=150, blank=True, null=True)
    bcg_site_id = models.CharField(max_length=50, blank=True, null=True)
    bcg_approved_by = models.CharField(max_length=50, blank=True, null=True)
    bcg_beneficiary_type_name = models.CharField(max_length=250, blank=True, null=True)
    bcg_pincode = models.CharField(max_length=20, blank=True, null=True)
    bcg_address = models.TextField(blank=True, null=True)
    bcg_facility_id = models.CharField(max_length=50, blank=True, null=True)
    bcg_scar = models.CharField(max_length=20, blank=True, null=True)
    bcg_scar_file = models.FileField(upload_to="bcg_scar_records/", blank=True, null=True)
    bcg_has_record = models.CharField(max_length=20, blank=True, null=True)
    bcg_record_file = models.FileField(upload_to="bcg_records/", blank=True, null=True)
    cxr_record_file = models.FileField(upload_to="cxr_records/", blank=True, null=True)
    
    # Legacy fields for backward compatibility
    bcg_vaccination_date = models.DateField(blank=True, null=True)
    bcg_vaccine_name = models.CharField(max_length=100, default="BCG")
    bcg_batch_number = models.CharField(max_length=100, blank=True, null=True)
    bcg_facility = models.CharField(max_length=250, blank=True, null=True)

    # Classification
    consent = models.CharField(max_length=10, blank=True, null=True, verbose_name="Informed Consent")
    classification = models.CharField(max_length=25, default="Not Eligible")
    classification_reason = models.TextField(blank=True, default="")
    
    # Sync metadata
    synced = models.BooleanField(default=False)
    sync_receipt_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    sync_verified_at = models.DateTimeField(null=True, blank=True)
    sync_error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_ineligible_individuals")

    @property
    def current_age(self):
        return self.age

    @property
    def current_address(self):
        return self.address

    @property
    def current_taluka_block(self):
        return self.taluka_block

    @property
    def current_landmark(self):
        return self.landmark

    @property
    def current_village(self):
        return self.village

    @property
    def current_pincode(self):
        return self.pincode

    def save(self, *args, **kwargs):
        populate_jurisdiction_ids(self)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[INELIGIBLE] {self.full_name} ({self.study_id})"


class DeviceSyncLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sync_logs")
    timestamp = models.DateTimeField(default=timezone.now)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    battery_level = models.IntegerField(null=True, blank=True)
    battery_charging = models.BooleanField(default=False)
    pending_count = models.IntegerField(default=0)
    synced_count = models.IntegerField(default=0)
    device_user_agent = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"Sync by {self.user.username} at {self.timestamp}"


class NikshayRecord(models.Model):
    """
    Dedicated table storing all Nikshay IDs and participant linkage.
    Ensures Nikshay ID is preserved permanently across all user logins,
    cohort reclassifications, and jurisdictional boundaries.
    """
    COHORT_CHOICES = [
        ("Participant", "Participant"),
        ("TPT", "TPT Individual"),
        ("Ineligible", "Ineligible Individual"),
    ]
    OFFICE_SYNC_STATUS_CHOICES = [
        ("PENDING_EXPORT", "Pending Export to Nikshay"),
        ("SUBMITTED", "Submitted to Nikshay"),
        ("PROCESSING", "Processing in Nikshay"),
        ("COMPLETED", "Returned from Nikshay"),
        ("NOT_FOUND", "Not Found in Nikshay"),
        ("FAILED", "Failed in Nikshay"),
    ]
    MATCH_STATUS_CHOICES = [
        ("PENDING_CHECK", "Pending Comparison"),
        ("MATCHED", "Matched"),
        ("MISMATCH_FOUND", "Mismatch Found"),
        ("NOT_FOUND", "Not Found in Nikshay"),
        ("FAILED", "Failed"),
    ]

    nikshay_id = models.CharField(max_length=100, db_index=True)
    study_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    screening_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)

    # Optional references to cohort models (set null on delete to preserve historical Nikshay mapping)
    participant = models.ForeignKey("Participant", on_delete=models.SET_NULL, null=True, blank=True, related_name="nikshay_records")
    tpt_individual = models.ForeignKey("TptIndividual", on_delete=models.SET_NULL, null=True, blank=True, related_name="nikshay_records")
    ineligible_individual = models.ForeignKey("IneligibleIndividual", on_delete=models.SET_NULL, null=True, blank=True, related_name="nikshay_records")
    cohort = models.CharField(max_length=50, choices=COHORT_CHOICES, default="Participant")

    # Demographic snapshot for persistence across logins and cohort movements
    full_name = models.CharField(max_length=250, blank=True, default="")
    contact_number = models.CharField(max_length=20, blank=True, default="")
    gender = models.CharField(max_length=20, blank=True, default="")
    age = models.IntegerField(null=True, blank=True)
    dob = models.DateField(null=True, blank=True)

    # Geographic jurisdiction
    state = models.CharField(max_length=100, blank=True, default="")
    district = models.CharField(max_length=100, blank=True, default="")
    tb_unit = models.CharField(max_length=100, blank=True, default="")

    # Audit & tracking
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_nikshay_records")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    source = models.CharField(max_length=50, default="Personal Details Form")

    # External Nikshay SQL MI sync & returned payload tracking
    office_sync_status = models.CharField(max_length=30, choices=OFFICE_SYNC_STATUS_CHOICES, default="PENDING_EXPORT", db_index=True)
    nikshay_request_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    destination_id = models.BigIntegerField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    nikshay_payload = models.JSONField(default=dict, blank=True)
    nikshay_history = models.JSONField(default=list, blank=True)
    match_status = models.CharField(max_length=30, choices=MATCH_STATUS_CHOICES, default="PENDING_CHECK", db_index=True)
    mismatch_fields = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "Nikshay Record"
        verbose_name_plural = "Nikshay Records"

    @property
    def current_age(self):
        return self.age

    def __str__(self):
        return f"{self.nikshay_id} - {self.full_name} ({self.study_id or self.screening_id or 'No Study ID'})"


class NikshaySyncBatch(models.Model):
    """Audit log of automated evening exports and morning/post-job Nikshay result imports."""
    DIRECTION_CHOICES = [
        ("EXPORT_TO_NIKSHAY", "Export to Nikshay Queue"),
        ("IMPORT_FROM_NIKSHAY", "Import from Nikshay NIRD"),
    ]
    direction = models.CharField(max_length=30, choices=DIRECTION_CHOICES, db_index=True)
    records_processed = models.PositiveIntegerField(default=0)
    completed_count = models.PositiveIntegerField(default=0)
    not_found_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    pending_count = models.PositiveIntegerField(default=0)
    source_host = models.CharField(max_length=150, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Nikshay Sync Batch"
        verbose_name_plural = "Nikshay Sync Batches"

    def __str__(self):
        return f"{self.direction} ({self.records_processed} records) at {self.created_at:%Y-%m-%d %H:%M}"


_NIKSHAY_PLACEHOLDERS = {"", "-", "--", "na", "n/a", "none", "null", "nil", "0"}


def clean_nikshay_id(raw):
    text = str(raw or "").strip()
    if text.lower() in _NIKSHAY_PLACEHOLDERS:
        return ""
    return text


def sync_nikshay_record(obj, nikshay_id, user=None):
    """
    Saves or updates Nikshay ID and participant metadata in the dedicated NikshayRecord table,
    ensuring that the Nikshay ID is preserved across all logins, cohort movements, and updates.
    Resets queue status to PENDING_EXPORT whenever the Nikshay ID itself changes.
    Gracefully skips without blocking cohort saves if Nikshay sync schema is not yet migrated.
    """
    from django.db.utils import OperationalError, ProgrammingError

    cleaned_id = clean_nikshay_id(nikshay_id)[:100]
    if not cleaned_id:
        return None

    study_id = str(getattr(obj, "study_id", "") or "").strip()[:50]
    screening_id = str(getattr(obj, "screening_id", "") or "").strip()[:50]

    try:
        rec = None
        if study_id:
            rec = NikshayRecord.objects.filter(study_id=study_id).first()
        if not rec and screening_id:
            rec = NikshayRecord.objects.filter(screening_id=screening_id).first()
        if not rec and cleaned_id:
            rec = NikshayRecord.objects.filter(nikshay_id__iexact=cleaned_id, study_id__in=["", None]).first()
        if not rec and cleaned_id and study_id:
            rec = NikshayRecord.objects.filter(nikshay_id__iexact=cleaned_id, study_id=study_id).first()
        if not rec:
            rec = NikshayRecord(study_id=study_id, screening_id=screening_id)

        old_id = clean_nikshay_id(getattr(rec, "nikshay_id", ""))
        id_changed = bool(rec.pk and old_id and old_id.lower() != cleaned_id.lower())

        rec.nikshay_id = cleaned_id
        rec.study_id = study_id
        rec.screening_id = screening_id
        full_name_val = (getattr(obj, "full_name", "") or f"{getattr(obj, 'first_name', '')} {getattr(obj, 'last_name', '')}".strip()) or ""
        rec.full_name = str(full_name_val)[:250]
        rec.contact_number = str(getattr(obj, "contact_number", "") or "")[:20]
        rec.gender = str(getattr(obj, "gender", "") or "")[:20]
        rec.age = getattr(obj, "age", None)
        rec.dob = getattr(obj, "dob", None)
        rec.state = str(getattr(obj, "state", "") or "")[:100]
        rec.district = str(getattr(obj, "district", "") or "")[:100]
        rec.tb_unit = str(getattr(obj, "tb_unit", "") or "")[:100]

        if id_changed:
            rec.office_sync_status = "PENDING_EXPORT"
            rec.nikshay_request_id = None
            rec.destination_id = None
            rec.submitted_at = None
            rec.returned_at = None
            rec.last_error = ""
            rec.nikshay_payload = {}
            rec.nikshay_history = []
            rec.match_status = "PENDING_CHECK"
            rec.mismatch_fields = []

        if user and not rec.created_by:
            rec.created_by = user
        elif getattr(obj, "created_by", None) and not rec.created_by:
            rec.created_by = obj.created_by

        if isinstance(obj, Participant):
            rec.participant = obj
            rec.tpt_individual = None
            rec.ineligible_individual = None
            rec.cohort = "Participant"
        elif isinstance(obj, TptIndividual):
            rec.tpt_individual = obj
            rec.participant = None
            rec.ineligible_individual = None
            rec.cohort = "TPT"
        elif isinstance(obj, IneligibleIndividual):
            rec.ineligible_individual = obj
            rec.participant = None
            rec.tpt_individual = None
            rec.cohort = "Ineligible"

        rec.save()
        return rec
    except (OperationalError, ProgrammingError):
        return None


@receiver(post_save, sender=Participant)
def auto_sync_participant_nikshay(sender, instance, **kwargs):
    if instance.nikshay_id:
        sync_nikshay_record(instance, instance.nikshay_id, getattr(instance, "created_by", None))


@receiver(post_save, sender=TptIndividual)
def auto_sync_tpt_nikshay(sender, instance, **kwargs):
    if instance.nikshay_id:
        sync_nikshay_record(instance, instance.nikshay_id, getattr(instance, "created_by", None))


@receiver(post_save, sender=IneligibleIndividual)
def auto_sync_ineligible_nikshay(sender, instance, **kwargs):
    if instance.nikshay_id:
        sync_nikshay_record(instance, instance.nikshay_id, getattr(instance, "created_by", None))


class StudySite(models.Model):
    state_id = models.IntegerField(null=True, blank=True, db_index=True)
    state = models.CharField(max_length=100)
    district_id = models.IntegerField(null=True, blank=True, db_index=True)
    district = models.CharField(max_length=100)
    tbu_id = models.IntegerField(null=True, blank=True, unique=True, db_index=True)
    tb_unit = models.CharField(max_length=100, unique=True, db_index=True)
    launch_date = models.DateField(default=timezone.localdate)
    concluding_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_study_sites")

    class Meta:
        ordering = ["state_id", "district_id", "tbu_id"]
        verbose_name = "Study Site"
        verbose_name_plural = "Study Sites"

    @property
    def campaign_period_display(self):
        """Formats e.g. 'Jan 2025 - Mar 2025' or 'Jun 2024 - Aug 2024'."""
        import datetime
        def to_date(val):
            if isinstance(val, (datetime.date, datetime.datetime)):
                return val
            if isinstance(val, str) and val.strip():
                try:
                    return datetime.date.fromisoformat(val.strip()[:10])
                except Exception:
                    pass
            return None

        l_dt = to_date(self.launch_date)
        c_dt = to_date(self.concluding_date)

        if l_dt and c_dt:
            return f"{l_dt.strftime('%b %Y')} - {c_dt.strftime('%b %Y')}"
        elif l_dt:
            return f"From {l_dt.strftime('%b %Y')}"
        return "Jun 2024 - Aug 2024"

    def save(self, *args, **kwargs):
        populate_jurisdiction_ids(self)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.tb_unit} ({self.district}, {self.state})"


class StudyDevice(models.Model):
    device_id = models.CharField(max_length=100, unique=True, db_index=True)
    tb_unit = models.CharField(max_length=100)
    state = models.CharField(max_length=100, default="Tamil Nadu")
    district = models.CharField(max_length=100, blank=True, default="")
    app_version = models.CharField(max_length=50, default="3.4.1")
    battery = models.IntegerField(default=100)
    status = models.CharField(max_length=50, default="online")
    last_seen = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Study Device"
        verbose_name_plural = "Study Devices"

    def __str__(self):
        return f"{self.device_id} ({self.tb_unit})"


def find_existing_study_site(tb_unit=None, district=None, state=None, active_only=False):
    """
    Resolves an existing StudySite safely across casing/punctuation variants and
    master tbu_id mappings to avoid unique tbu_id collisions on lookup or save.
    """
    if not tb_unit:
        return None
    qs = StudySite.objects.filter(is_active=True) if active_only else StudySite.objects.all()
    code = str(tb_unit).strip()
    site = qs.filter(tb_unit=code).first() or qs.filter(tb_unit__iexact=code).first()
    if site:
        return site

    from questions.locations_data import lookup_jurisdiction_by_tbu
    match = lookup_jurisdiction_by_tbu(code, district, state)
    if match and match.get("tbu_id") is not None:
        return qs.filter(tbu_id=match["tbu_id"]).first()
    return None


def get_campaign_period_for_site(tb_unit=None, district=None, state=None):
    """
    Returns the dynamic campaign period string (e.g. 'Jan 2025 - Mar 2025')
    configured in StudySite settings.
    Falls back gracefully if not configured yet.
    """
    if tb_unit:
        site = find_existing_study_site(tb_unit=tb_unit, district=district, state=state, active_only=True)
        if site:
            return site.campaign_period_display

    if district:
        site = StudySite.objects.filter(district__iexact=str(district).strip(), is_active=True).first()
        if site:
            return site.campaign_period_display

    if state:
        site = StudySite.objects.filter(state__iexact=str(state).strip(), is_active=True).first()
        if site:
            return site.campaign_period_display

    # Default fallback matching historical clinical pilot
    if tb_unit and str(tb_unit).strip().lower() == "tiruvallur tu":
        return "Jan 2025 - Mar 2025"
    return "Jun 2024 - Aug 2024"


class DailyOpdCount(models.Model):
    """
    Daily Outpatient Department (OPD) count collected from study sites by Project Nurses.
    Records daily OPD attendance categorized by standard age groups (0-14, 15-29, 30-44, 45-59, 60+)
    and gender (Male, Female, Transgender/Other).
    """
    STANDARD_AGE_GROUPS = [
        ("18-24", "18–24"),
        ("25-34", "25–34"),
        ("35-44", "35–44"),
        ("45-54", "45–54"),
        ("55-64", "55–64"),
        ("65+", "65+"),
    ]

    date = models.DateField(default=timezone.localdate, db_index=True)
    state = models.CharField(max_length=100, default="Tamil Nadu")
    district = models.CharField(max_length=100, default="Tiruvallur")
    tb_unit = models.CharField(max_length=100, db_index=True)
    facility = models.CharField(max_length=150, blank=True, default="")

    # Aggregated totals for rapid reporting and filtering
    total_male = models.PositiveIntegerField(default=0)
    total_female = models.PositiveIntegerField(default=0)
    total_other = models.PositiveIntegerField(default=0)
    grand_total = models.PositiveIntegerField(default=0)

    # Detailed matrix breakdown: { "0-14": {"male": 10, "female": 12, "other": 0, "total": 22}, ... }
    breakdown = models.JSONField(default=dict)

    remarks = models.TextField(blank=True, default="")
    entered_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="daily_opd_entries")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "Daily OPD Count"
        verbose_name_plural = "Daily OPD Counts"
        unique_together = ("tb_unit", "facility", "date")

    def __str__(self):
        facility_str = f" - {self.facility}" if self.facility else ""
        return f"OPD {self.date} | {self.tb_unit}{facility_str}: {self.grand_total} attendees"

    def calculate_totals(self):
        """Helper to compute column and row totals from the breakdown dictionary."""
        t_male = 0
        t_female = 0
        t_other = 0
        if isinstance(self.breakdown, dict):
            for group_code, _ in self.STANDARD_AGE_GROUPS:
                counts = self.breakdown.get(group_code, {})
                if isinstance(counts, dict):
                    m = int(counts.get("male", 0) or 0)
                    f = int(counts.get("female", 0) or 0)
                    o = int(counts.get("other", 0) or 0)
                    counts["male"] = m
                    counts["female"] = f
                    counts["other"] = o
                    counts["total"] = m + f + o
                    self.breakdown[group_code] = counts
                    t_male += m
                    t_female += f
                    t_other += o
        self.total_male = t_male
        self.total_female = t_female
        self.total_other = t_other
        self.grand_total = t_male + t_female + t_other

    def save(self, *args, **kwargs):
        self.calculate_totals()
        super().save(*args, **kwargs)


class TbUnitDailyClosure(models.Model):
    """
    Tracks end-of-day data entry locks for a TB Unit.
    When locked for `closure_date`, Project Nurses for that TB Unit cannot create
    new registrations for the rest of that calendar day unless a Super Admin unlocks it.
    Updates to existing records and data synchronization remain permitted.
    """
    tb_unit = models.CharField(max_length=100, db_index=True)
    tb_unit_key = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100, blank=True, default="")
    district = models.CharField(max_length=100, blank=True, default="")
    closure_date = models.DateField(default=timezone.localdate, db_index=True)
    is_locked = models.BooleanField(default=True, db_index=True)

    closed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="tb_unit_closures"
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    synced_before_close_count = models.PositiveIntegerField(default=0)

    unlocked_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="tb_unit_unlocks"
    )
    unlocked_at = models.DateTimeField(null=True, blank=True)
    unlock_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-closure_date", "tb_unit"]
        verbose_name = "TB Unit Daily Closure"
        verbose_name_plural = "TB Unit Daily Closures"
        unique_together = ("tb_unit_key", "closure_date")

    def save(self, *args, **kwargs):
        self.tb_unit = (self.tb_unit or "").strip()
        self.tb_unit_key = self.tb_unit.lower()
        super().save(*args, **kwargs)

    def __str__(self):
        state_label = "Closed" if self.is_locked else "Unlocked"
        return f"{self.tb_unit} ({self.closure_date}): {state_label}"


def get_today_tb_unit_closure(tb_unit, target_date=None):
    """Return active TbUnitDailyClosure lock for the given TB Unit and date, or None."""
    key = str(tb_unit or "").strip().lower()
    if not key or key in ("all tb units", "global"):
        return None
    day = target_date or timezone.localdate()
    return (
        TbUnitDailyClosure.objects
        .select_related("closed_by", "unlocked_by")
        .filter(tb_unit_key=key, closure_date=day, is_locked=True)
        .first()
    )





