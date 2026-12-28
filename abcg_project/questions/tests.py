import json
from django.test import TestCase
from django.urls import reverse, resolve
from django.contrib.auth.models import User
from django.utils import timezone
from questions.models import Participant
from questions import views

class QuestionsRoutingAndViewsTestCase(TestCase):
    def setUp(self):
        # Create a test user and their profile is created automatically by signals
        self.username = "teststaff"
        self.password = "password123"
        self.user = User.objects.create_user(
            username=self.username,
            email="teststaff@example.com",
            password=self.password
        )
        self.user.first_name = "Test"
        self.user.last_name = "Staff"
        self.user.save()
        
    def test_home_url_resolves(self):
        url = reverse("questions:home")
        self.assertEqual(resolve(url).func, views.home)
        
    def test_home_page_renders_login_for_anonymous(self):
        response = self.client.get(reverse("questions:home"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_login_page"])
        self.assertTemplateUsed(response, "questions/home.html")
        
    def test_login_post_redirects_to_home(self):
        response = self.client.post(reverse("questions:home"), {
            "username": self.username,
            "password": self.password
        })
        self.assertRedirects(response, reverse("questions:home"))
        
    def test_login_post_redirects_to_dashboard_for_doctor(self):
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()
        response = self.client.post(reverse("questions:home"), {
            "username": self.username,
            "password": self.password
        })
        self.assertRedirects(response, reverse("questions:dashboard_home"))
        
    def test_home_page_renders_dashboard_for_authenticated(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:home"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["is_login_page"])
        self.assertEqual(response.context["site"]["state"], "Tamil Nadu")
        
    def test_home_page_redirects_for_authenticated_doctor(self):
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:home"))
        self.assertRedirects(response, reverse("questions:dashboard_home"))
        
    def test_registration_page_redirects_anonymous(self):
        response = self.client.get(reverse("questions:registration"))
        self.assertRedirects(response, reverse("questions:home"))
        
    def test_registration_page_get_authenticated(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "questions/registration.html")
        
    def test_registration_page_post_creates_participant(self):
        self.client.login(username=self.username, password=self.password)
        # Verify initial database count
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "father_husband_name": "Father Name",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "secondary_phone": "9123456789",
            "secondary_phone_1": "9876543211",
            "secondary_phone_2": "9876543212",
            "secondary_phone_3": "9876543213",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "taluka_block": "Avadi Taluka",
            "landmark": "Near Temple",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "contact_person_name": "Contact Name",
            "contact_person_phone": "9876543219",
            "contact_person_address": "456 Main St",
            "informant_name": "Informant Name",
            "informant_designation": "Staff Nurse",
            "symptoms": ["Fever", "Weight loss"],
            "risk_factors": ["Diabetes", "Tobacco/smoker"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"]
        })
        self.assertRedirects(response, reverse("questions:home"))
        
        # Verify database record creation
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        
        self.assertEqual(p.first_name, "Muni")
        self.assertEqual(p.last_name, "Ramana")
        self.assertEqual(p.full_name, "Muni Ramana")
        self.assertEqual(p.father_husband_name, "Father Name")
        self.assertEqual(p.age, 45)
        self.assertEqual(p.gender, "Male")
        self.assertEqual(p.contact_number, "9876543210")
        self.assertEqual(p.secondary_phone, "9123456789")
        self.assertEqual(p.secondary_phone_1, "9876543211")
        self.assertEqual(p.secondary_phone_2, "9876543212")
        self.assertEqual(p.secondary_phone_3, "9876543213")
        self.assertEqual(p.sector, "Public Sector")
        self.assertEqual(p.case_finding_type, "Passive (Routine programme)")
        self.assertEqual(p.public_phi, "Avadi PHC")
        self.assertEqual(p.facility, "Avadi PHC")
        self.assertEqual(p.taluka_block, "Avadi Taluka")
        self.assertEqual(p.landmark, "Near Temple")
        self.assertEqual(p.village, "Karani Village")
        self.assertEqual(p.pincode, "602001")
        self.assertEqual(p.demographic_area, "Rural")
        self.assertEqual(p.marital_status, "Single")
        self.assertEqual(p.occupation, "Teaching professional")
        self.assertEqual(p.socioeconomic_status, "APL")
        self.assertEqual(p.contact_person_name, "Contact Name")
        self.assertEqual(p.contact_person_phone, "9876543219")
        self.assertEqual(p.contact_person_address, "456 Main St")
        self.assertEqual(p.informant_name, "Informant Name")
        self.assertEqual(p.informant_designation, "Staff Nurse")
        self.assertEqual(p.symptoms, "Fever, Weight loss")
        self.assertEqual(p.risk_factors, "Diabetes, Tobacco/smoker")
        self.assertEqual(p.hiv_status, "Non Reactive / Negative")
        self.assertTrue(p.eligible_bcg_campaign)
        self.assertTrue(p.eligible)
        self.assertEqual(p.classification, "Pending")
        self.assertTrue(p.study_id.startswith("ABCG-"))
        self.assertTrue(p.screening_id.startswith("SCR-"))
        
    def test_registration_page_post_creates_eligible_participant_asymptomatic(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        # Asymptomatic with an HRG (Diabetes) should be ELIGIBLE now
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Asymptomatic",
            "last_name": "Eligible",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543211",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Asymptomatic"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative"
        })
        self.assertRedirects(response, reverse("questions:home"))
        
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertEqual(p.classification, "Excluded")
        self.assertIn("No clinical investigations or active symptoms", p.classification_reason)
        self.assertEqual(p.match_hrg, "Diabetes")

    def test_registration_page_post_creates_ineligible_participant_no_hrg(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant, IneligibleIndividual
        initial_count = Participant.objects.count()
        initial_ineligible_count = IneligibleIndividual.objects.count()
        
        # Has symptoms but NO target HRG (HIV / AIDS is NOT in the 6 HRGs) should be INELIGIBLE
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Symptomatic",
            "last_name": "Ineligible",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543212",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["HIV / AIDS"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "No",
        })
        self.assertRedirects(response, reverse("questions:home"))
        
        self.assertEqual(Participant.objects.count(), initial_count)
        self.assertEqual(IneligibleIndividual.objects.count(), initial_ineligible_count + 1)
        p = IneligibleIndividual.objects.latest("created_at")
        self.assertFalse(p.eligible)
        self.assertEqual(p.classification, "Not Eligible")
        self.assertIn("Does not match any Target High Risk Group (HRG)", p.match_hrg)

    def test_registration_page_post_creates_eligible_participant_smoker(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        # Tobacco/smoker should be ELIGIBLE under the new 6 target HRGs rule
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Smoker",
            "last_name": "Eligible",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543216",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["Individuals with a history of smoking tobacco (Current / Past User)- self reported"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported smoking during the BCG campaign period"]
        })
        self.assertRedirects(response, reverse("questions:home"))
        
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertEqual(p.classification, "Pending")
        self.assertEqual(p.match_hrg, "History of smoking tobacco")

        
    def test_registration_page_post_creates_ineligible_participant_no_bcg_campaign(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant, IneligibleIndividual
        initial_count = Participant.objects.count()
        initial_ineligible_count = IneligibleIndividual.objects.count()
        
        # Has target HRG (Diabetes) but NO BCG campaign eligibility ("No") should be INELIGIBLE
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Campaign",
            "last_name": "Ineligible",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543215",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "No"
        })
        self.assertRedirects(response, reverse("questions:home"))
        
        self.assertEqual(Participant.objects.count(), initial_count)
        self.assertEqual(IneligibleIndividual.objects.count(), initial_ineligible_count + 1)
        p = IneligibleIndividual.objects.latest("created_at")
        self.assertFalse(p.eligible)
        self.assertEqual(p.classification, "Not Eligible")
        self.assertEqual(p.match_hrg, "Not eligible for BCG vaccine during campaign period")

    def test_search_page_get_authenticated(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:search"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "questions/search.html")
        
    def test_pending_sync_page_get_authenticated(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:pending_sync"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "questions/pending_sync.html")

    def test_reconcile_page_redirects_anonymous(self):
        from questions.models import Participant
        p = Participant.objects.create(
            full_name="Muni Ramana",
            study_id="SCR-TEMP-781",
            age=45,
            gender="Male",
            date_enroll="2026-07-17"
        )
        response = self.client.get(reverse("questions:reconcile", args=[p.pk]))
        self.assertRedirects(response, reverse("questions:home"))
        
    def test_reconcile_page_get_authenticated(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        p = Participant.objects.create(
            full_name="Muni Ramana",
            study_id="SCR-TEMP-781",
            age=45,
            gender="Male",
            date_enroll="2026-07-17"
        )
        response = self.client.get(reverse("questions:reconcile", args=[p.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "questions/reconcile.html")
        
    def test_reconcile_page_post_reconciles_data(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        p = Participant.objects.create(
            full_name="Muni Ramana",
            study_id="SCR-TEMP-781",
            age=45,
            gender="Male",
            date_enroll="2026-07-17"
        )
        response = self.client.post(reverse("questions:reconcile", args=[p.pk]), data={
            "agree_name": "on",
            "agree_age": "on",
            "nikshay_id": "NK-88301-B"
        })
        self.assertRedirects(response, reverse("questions:search"))
        
        p.refresh_from_db()
        self.assertEqual(p.full_name, "Muni Ramanan")
        self.assertEqual(p.age, 46)
        self.assertEqual(p.nikshay_id, "NK-88301-B")
        self.assertTrue(p.synced)

    def test_registration_asymptomatic(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "cxr_status": "Normal",
            "naat_status": "MTB Not Detected",
            "facility_state": "Karnataka",
            "facility_district": "Dharwad",
            "testing_lab": "SDM College of Medical Sciences Lab"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertTrue(p.ptb_screened)
        self.assertTrue(p.ptb_test_registered)
        self.assertEqual(p.symptoms, "Asymptomatic")
        self.assertEqual(p.classification, "Control")

    def test_registration_symptomatic_positive(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough for more than 2 weeks", "Fever"],
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "cxr_status": "Suggestive of TB",
            "naat_status": "MTB Detected",
            "predominant_symptom": "Cough",
            "duration_days": "15",
            "hcp_visits": "2",
            "case_type": "New",
            "facility_state": "Karnataka",
            "facility_district": "Dharwad",
            "testing_lab": "Dharwad District TB Centre Lab",
            "sample_availability": "Present",
            "result_availability": "Present",
            "sample_mapping_option": "Add New Sample",
            "sample_type": "Sputum",
            "sputum_collection_detail": "Early Morning",
            "sample_description": "Purulent",
            "collection_date": "2026-07-20",
            "collection_time": "10:30",
            "collection_site_state": "Karnataka",
            "collection_site_district": "Dharwad",
            "collection_site": "Dharwad Hospital Site",
            "sample_serial_id": "SMP-99120",
            "lab_serial_number": "LAB-88301",
            "result_sample_id": "Sample 1",
            "date_tested": "2026-07-20",
            "date_reported": "2026-07-20",
            "final_interpretation": "MTB Detected"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertTrue(p.ptb_screened)
        self.assertTrue(p.ptb_test_registered)
        self.assertEqual(p.symptoms, "Cough for more than 2 weeks, Fever")
        self.assertEqual(p.ptb_test_type, "CBNAAT")
        self.assertEqual(p.ptb_test_result, "MTB Detected")
        self.assertEqual(p.classification, "Case")
        
        # Check serialization
        import json
        details = json.loads(p.ptb_test_details)
        self.assertEqual(details["test_reason"], "Diagnosis of TB")
        self.assertEqual(details["sample_details"]["sample_serial_id"], "SMP-99120")
        self.assertEqual(details["result_details"]["final_interpretation"], "MTB Detected")

    def test_registration_symptomatic_negative(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough for more than 2 weeks", "Others"],
            "other_symptom": "Chest tightness",
            "test_reason": "Diagnosis of TB",
            "test_type": "Chest X Ray",
            "cxr_status": "Normal",
            "naat_status": "MTB Not Detected",
            "predominant_symptom": "Other",
            "duration_days": "10",
            "hcp_visits": "1",
            "case_type": "New",
            "facility_state": "Karnataka",
            "facility_district": "Dharwad",
            "testing_lab": "SDM College of Medical Sciences Lab",
            "sample_availability": "Absent",
            "result_availability": "Present",
            "lab_serial_number": "LAB-88302",
            "result_sample_id": "Sample 1",
            "date_tested": "2026-07-20",
            "date_reported": "2026-07-20",
            "final_interpretation": "MTB Not Detected"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertTrue(p.ptb_screened)
        self.assertTrue(p.ptb_test_registered)
        self.assertEqual(p.symptoms, "Cough for more than 2 weeks, Others (Chest tightness)")
        self.assertEqual(p.ptb_test_type, "Chest X Ray")
        self.assertEqual(p.ptb_test_result, "MTB Not Detected")
        self.assertEqual(p.classification, "Control")

    def test_registration_edit_draft(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        
        # 1. Create a draft participant first
        p = Participant.objects.create(
            first_name="DraftFirst",
            last_name="DraftLast",
            full_name="DraftFirst DraftLast",
            study_id="SCR-990011-0000",
            contact_number="9999999999",
            age=30,
            date_enroll=timezone.localdate(),
            synced=False,
            eligible=True,
            classification="Pending"
        )
        
        # Verify initial values
        self.assertEqual(Participant.objects.count(), 1)
        
        # 2. Submit edit form post with updated parameters
        response = self.client.post(reverse("questions:registration_edit", kwargs={"pk": p.pk}), data={
            "first_name": "UpdatedFirst",
            "last_name": "UpdatedLast",
            "age": 35,
            "dob": "1991-01-01",
            "gender": "Female",
            "primary_phone": "8888888888",
            "address": "456 Edit Street",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Avadi Village",
            "pincode": "600054",
            "demographic_area": "Urban",
            "marital_status": "Married",
            "occupation": "Clerical and related workers",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "cxr_status": "Suggestive of TB",
            "naat_status": "MTB Detected",
            "facility_state": "Karnataka",
            "facility_district": "Dharwad",
            "testing_lab": "SDM College of Medical Sciences Lab"
        })
        self.assertRedirects(response, reverse("questions:home"))
        
        # Verify database count did not change (updated instead of created)
        self.assertEqual(Participant.objects.count(), 1)
        
        # Reload participant and assert changes
        p.refresh_from_db()
        self.assertEqual(p.first_name, "UpdatedFirst")
        self.assertEqual(p.last_name, "UpdatedLast")
        self.assertEqual(p.full_name, "UpdatedFirst UpdatedLast")
        self.assertEqual(p.contact_number, "8888888888")
        self.assertEqual(p.age, 35)
        self.assertEqual(p.gender, "Female")
        self.assertEqual(p.classification, "Case") # Since NAAT is MTB Detected
        self.assertTrue(p.ptb_test_registered)

    def test_registration_asymptomatic_no_test(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertTrue(p.ptb_screened)
        self.assertFalse(p.ptb_test_registered)
        self.assertEqual(p.symptoms, "Asymptomatic")
        self.assertEqual(p.classification, "Excluded")
        self.assertIn("No clinical investigations or active symptoms", p.classification_reason)

    def test_registration_multiple_samples(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        import json
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Fever"],
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "cxr_status": "Normal",
            "naat_status": "MTB Detected",
            "facility_state": "Karnataka",
            "facility_district": "Dharwad",
            "testing_lab": "SDM College of Medical Sciences Lab",
            "sample_availability": "Present",
            "result_availability": "Present",
            
            # Sample 1 (index suffix _1)
            "sample_mapping_option_1": "Add New Sample",
            "sample_type_1": "Sputum",
            "sputum_collection_detail_1": "Early Morning",
            "sample_description_1": "Purulent",
            "collection_date_1": "2026-07-22",
            "collection_time_1": "10:00",
            "referral_date_1": "2026-07-22",
            "collection_site_state_1": "Karnataka",
            "collection_site_district_1": "Dharwad",
            "collection_site_1": "SDM Site",
            "sample_serial_id_1": "SMP-1001",
            "sample_qr_code_1": "QR-SMP-1001",
            
            # Sample 2 (index suffix _2)
            "sample_mapping_option_2": "Map Existing Sample",
            "sample_type_2": "Blood",
            "sputum_collection_detail_2": "",
            "sample_description_2": "",
            "collection_date_2": "2026-07-22",
            "collection_time_2": "11:00",
            "referral_date_2": "2026-07-22",
            "collection_site_state_2": "Karnataka",
            "collection_site_district_2": "Dharwad",
            "collection_site_2": "KIMS Hubli Site",
            "sample_serial_id_2": "SMP-1002",
            "sample_qr_code_2": "QR-SMP-1002",
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertTrue(p.ptb_test_registered)
        self.assertEqual(p.classification, "Case")
        
        # Verify both samples are saved correctly in ptb_test_details
        details = json.loads(p.ptb_test_details)
        sample_details = details.get("sample_details", {})
        samples = sample_details.get("samples", [])
        self.assertEqual(len(samples), 2)
        
        # Verify first sample
        self.assertEqual(samples[0]["sample_serial_id"], "SMP-1001")
        self.assertEqual(samples[0]["sample_type"], "Sputum")
        
        # Verify second sample
        self.assertEqual(samples[1]["sample_serial_id"], "SMP-1002")
        self.assertEqual(samples[1]["sample_type"], "Blood")
        
        # Verify backward compatibility (first sample fields in root)
        self.assertEqual(sample_details["sample_serial_id"], "SMP-1001")
        self.assertEqual(sample_details["sample_type"], "Sputum")

    def test_registration_single_cxr_details(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        import json
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Muni",
            "last_name": "Ramana",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Fever"],
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "cxr_done": "Yes",
            
            # Single CXR details
            "cxr_id": "CXR-A01",
            "cxr_date": "2026-07-22",
            "cxr_facility": "Avadi Hospital",
            "cxr_result": "Suggestive of TB",
            
            "naat_status": "",
            "facility_state": "Karnataka",
            "facility_district": "Dharwad",
            "testing_lab": "SDM College of Medical Sciences Lab",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertTrue(p.ptb_test_registered)
        
        # Verify CXR details saved correctly
        details = json.loads(p.ptb_test_details)
        cxr_details = details.get("cxr_details", {})
        self.assertEqual(cxr_details.get("doctor_advised_cxr"), "Yes")
        self.assertEqual(cxr_details.get("cxr_done"), "Yes")
        self.assertEqual(cxr_details.get("cxr_id"), "CXR-A01")
        self.assertEqual(cxr_details.get("cxr_date"), "2026-07-22")
        self.assertEqual(cxr_details.get("cxr_facility"), "Avadi Hospital")
        self.assertEqual(cxr_details.get("cxr_result"), "Suggestive of TB")
        
        # Verify legacy cxr_status value derived from CXR result
        self.assertEqual(details["cxr_status"], "Suggestive of TB")
        
        # Should classify as Case since CXR is suggestive of TB (and NAAT is empty)
        self.assertEqual(p.classification, "Case")

    def test_doctor_advised_cxr_in_diagnosis_step(self):
        """Verifies that 'Did the doctor advise taking an X-ray?' is present on the page and saved accurately."""
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        import json

        # 1. Verify presence in GET response
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Did the doctor advise taking an X-ray? *")

        # 2. Verify POST saves doctor_advised_cxr accurately
        post_data = {
            "first_name": "Advised",
            "last_name": "Test",
            "age": 30,
            "dob": "1996-01-01",
            "gender": "Female",
            "primary_phone": "9876543211",
            "address": "456 Street",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Fever"],
            "doctor_advised_cxr": "Yes",
            "cxr_done": "No",
            "naat_status": "",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        }
        res = self.client.post(reverse("questions:registration"), data=post_data)
        self.assertRedirects(res, reverse("questions:home"))
        p = Participant.objects.latest("created_at")
        details = json.loads(p.ptb_test_details)
        cxr_details = details.get("cxr_details", {})
        self.assertEqual(cxr_details.get("doctor_advised_cxr"), "Yes")
        self.assertEqual(cxr_details.get("cxr_done"), "No")

    def test_bcg_verification_three_questions_mandatory(self):
        """Verifies that all 3 BCG verification questions are marked mandatory with required attribute."""
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)

        # 1. Were you vaccinated during the BCG campaign period?
        self.assertContains(response, 'Were you vaccinated during the BCG campaign period')
        self.assertContains(response, 'id="bcgCampaignVaccinated" name="bcg_status" required')

        # 2. Does the participant have a scar on the right upper arm?
        self.assertContains(response, 'Does the participant have a scar on the right upper arm? *')
        self.assertContains(response, 'id="bcgScar" name="bcg_scar" required')

        # 3. Do you have any records?
        self.assertContains(response, 'Do you have any records? *')
        self.assertContains(response, 'id="bcgHasRecord" name="bcg_has_record" required')

    def test_pending_investigation_beyond_30_days_not_excluded(self):
        """Verifies that participants with pending investigations are NOT excluded even if created > 30 days ago."""
        from datetime import timedelta
        from django.utils import timezone
        from questions.models import Participant
        import json

        self.client.login(username=self.username, password=self.password)
        old_created = timezone.now() - timedelta(days=45)

        participant = Participant.objects.create(
            first_name="Delayed",
            last_name="Patient",
            age=40,
            gender="Male",
            contact_number="9876543299",
            address="Village Street",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            eligible=True,
            consent="Yes",
            date_enroll=timezone.localdate(),
            classification="Pending",
            classification_reason="One or more required investigation results are pending.",
            bcg_status="No",
            created_by=self.user
        )
        # Force created_at to 45 days ago
        Participant.objects.filter(pk=participant.pk).update(created_at=old_created)
        participant.refresh_from_db()
        self.assertTrue((timezone.now() - participant.created_at).days >= 45)

        # Update record with still pending investigations
        post_data = {
            "first_name": "Delayed",
            "last_name": "Patient",
            "age": 40,
            "dob": "1986-01-01",
            "gender": "Male",
            "primary_phone": "9876543299",
            "address": "Village Street",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough"],
            "consent": "Yes",
            "bcg_status": "No",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "cxr_done": "No",
            "undergone_testing": "No",
            "naat_status": "",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        }
        res = self.client.post(reverse("questions:registration_edit", kwargs={"pk": participant.pk}), data=post_data)
        self.assertRedirects(res, reverse("questions:home"))

        participant.refresh_from_db()
        # MUST remain Pending, NOT Excluded!
        self.assertEqual(participant.classification, "Pending")
        self.assertNotEqual(participant.classification, "Excluded")
        self.assertNotIn("Pending investigation beyond one month", participant.classification_reason)

    def test_bcg_vaccinated_without_batch_or_date_classifies_correctly(self):
        """Verifies that participants with bcg_status='Yes' but no batch/date are classified based on diagnostics."""
        from questions.models import Participant
        self.client.login(username=self.username, password=self.password)

        # 1. Test Case classification when CXR suggestive, even with no BCG batch/date
        post_case = {
            "first_name": "BcgYes",
            "last_name": "Case",
            "age": 35,
            "dob": "1991-01-01",
            "gender": "Female",
            "primary_phone": "9876543201",
            "address": "123 Street",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough"],
            "consent": "Yes",
            "bcg_status": "Yes",
            "bcg_scar": "Yes",
            "bcg_has_record": "No",
            "bcg_batch_number": "",
            "bcg_vaccination_date": "",
            "bcg_facility": "",
            "cxr_done": "Yes",
            "cxr_result": "Suggestive of TB",
            "undergone_testing": "No",
            "naat_status": "",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        }
        res = self.client.post(reverse("questions:registration"), data=post_case)
        self.assertRedirects(res, reverse("questions:home"))
        p_case = Participant.objects.latest("created_at")
        self.assertEqual(p_case.classification, "Case")
        self.assertNotIn("BCG verification or vaccine details are incomplete", p_case.classification_reason)

        # 2. Test Control classification when CXR Normal + NAAT Negative, even with no BCG batch/date
        post_control = {
            "first_name": "BcgYes",
            "last_name": "Control",
            "age": 35,
            "dob": "1991-01-01",
            "gender": "Female",
            "primary_phone": "9876543202",
            "address": "123 Street",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "consent": "Yes",
            "bcg_status": "Yes",
            "bcg_scar": "Yes",
            "bcg_has_record": "No",
            "bcg_batch_number": "",
            "bcg_vaccination_date": "",
            "bcg_facility": "",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "sample_availability": "Absent",
            "result_availability": "Present",
        }
        res = self.client.post(reverse("questions:registration"), data=post_control)
        self.assertRedirects(res, reverse("questions:home"))
        p_control = Participant.objects.latest("created_at")
        self.assertEqual(p_control.classification, "Control")
        self.assertNotIn("BCG verification or vaccine details are incomplete", p_control.classification_reason)

    def test_protocol_case_definitions_and_priority_resolutions(self):
        """Verifies Microbiologically Confirmed & Clinically Diagnosed Case definitions per protocol."""
        from questions.models import Participant, TptIndividual
        self.client.login(username=self.username, password=self.password)

        # 1. Microbiologically confirmed TB case: biological specimen NAAT Positive
        post_micro = {
            "first_name": "Micro",
            "last_name": "Case",
            "age": 45,
            "dob": "1981-01-01",
            "gender": "Male",
            "primary_phone": "9876543291",
            "address": "123 Main St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Active (ACF campaign)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Farmer",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough (>2 weeks)"],
            "consent": "Yes",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Detected",
            "final_interpretation": "MTB Detected",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "sample_availability": "Absent",
            "result_availability": "Present",
        }
        res = self.client.post(reverse("questions:registration"), data=post_micro)
        self.assertRedirects(res, reverse("questions:home"))
        p_micro = Participant.objects.latest("created_at")
        self.assertEqual(p_micro.classification, "Case")
        self.assertIn("Microbiologically confirmed TB case", p_micro.classification_reason)

        # 2. Clinically diagnosed TB case: NAAT Negative + CXR Suggestive of TB
        post_clinical_cxr = {
            "first_name": "Clinical",
            "last_name": "CxrCase",
            "age": 50,
            "dob": "1976-01-01",
            "gender": "Female",
            "primary_phone": "9876543292",
            "address": "123 Main St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "APL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Persistent Fever"],
            "consent": "Yes",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "cxr_done": "Yes",
            "cxr_result": "Suggestive of TB",
            "sample_availability": "Absent",
            "result_availability": "Present",
        }
        res = self.client.post(reverse("questions:registration"), data=post_clinical_cxr)
        self.assertRedirects(res, reverse("questions:home"))
        p_clin = Participant.objects.latest("created_at")
        self.assertEqual(p_clin.classification, "Case")
        self.assertIn("Clinically diagnosed TB case", p_clin.classification_reason)
        self.assertIn("suggestive of tb", p_clin.classification_reason.lower())

        # 3. Active TB breakthrough in TPT + BCG recipient classifies as Case in Participant table
        post_tpt_case = {
            "first_name": "TptBcg",
            "last_name": "ActiveCase",
            "age": 42,
            "dob": "1984-01-01",
            "gender": "Male",
            "primary_phone": "9876543293",
            "address": "123 Main St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Active (ACF campaign)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough (>2 weeks)"],
            "consent": "Yes",
            "tpt_undergone": "Yes",
            "tpt_status": "Completed",
            "bcg_status": "Yes",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Detected",
            "final_interpretation": "MTB Detected",
            "cxr_done": "Yes",
            "cxr_result": "Suggestive of TB",
            "sample_availability": "Absent",
            "result_availability": "Present",
        }
        res = self.client.post(reverse("questions:registration"), data=post_tpt_case)
        self.assertRedirects(res, reverse("questions:home"))
        p_tpt = TptIndividual.objects.filter(contact_number="9876543293").first()
        self.assertIsNotNone(p_tpt, "TPT participant (TPT=Yes) must be saved in TptIndividual table irrespective of active TB / clinical status")
        self.assertEqual(p_tpt.classification, "Case")
        self.assertFalse(Participant.objects.filter(contact_number="9876543293").exists())

        # 4. Confirmed EPTB Case with Non-TB CXR abnormality is NOT excluded
        post_eptb_case = {
            "first_name": "Eptb",
            "last_name": "NonTbCxrCase",
            "age": 38,
            "dob": "1988-01-01",
            "gender": "Female",
            "primary_phone": "9876543294",
            "address": "123 Main St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "consent": "Yes",
            "eptb_q1a": "Yes",
            "eptb_investigation_lymph_node_performed": "Yes",
            "eptb_investigation_lymph_node_result_findings": "Positive for M. tuberculosis",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "cxr_done": "Yes",
            "cxr_result": "Abnormal (Non-TB)",
            "sample_availability": "Absent",
            "result_availability": "Present",
        }
        res = self.client.post(reverse("questions:registration"), data=post_eptb_case)
        self.assertRedirects(res, reverse("questions:home"))
        p_eptb = Participant.objects.latest("created_at")
        self.assertEqual(p_eptb.classification, "Case")
        self.assertIn("Clinically diagnosed TB case", p_eptb.classification_reason)
        self.assertIn("EPTB", p_eptb.classification_reason)

        # Test 5: EPTB Laboratory Investigation (e.g. FNAC) with final_interpretation "MTB Detected"
        post_eptb_lab_case = dict(post_eptb_case)
        post_eptb_lab_case.update({
            "phone_number": "9998881235",
            "eptb_q1a": "Yes",
            "eptb_investigation_lymph_node_tb_fnac_performed": "Yes",
            "eptb_investigation_lymph_node_tb_fnac_final_interpretation": "MTB Detected",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
        })
        res = self.client.post(reverse("questions:registration"), data=post_eptb_lab_case)
        self.assertRedirects(res, reverse("questions:home"))
        p_eptb_lab = Participant.objects.latest("created_at")
        self.assertEqual(p_eptb_lab.classification, "Case")
        self.assertIn("Clinically diagnosed TB case", p_eptb_lab.classification_reason)
        self.assertIn("EPTB Investigation Positive", p_eptb_lab.classification_reason)

    def test_protocol_control_definitions_rule1_and_rule2(self):
        """Verifies Control definitions per study protocol:
        Rule 1: No EPTB symptoms + normal CXR + PTB not detected -> Control
        Rule 2: EPTB symptoms positive but TB tests negative + normal CXR -> Control
        Gating: CXR not performed or NAAT not performed -> Pending
        """
        from questions.models import Participant
        self.client.login(username=self.username, password=self.password)

        base_ctrl = {
            "first_name": "Ctrl",
            "last_name": "Test",
            "age": 45,
            "dob": "1981-01-01",
            "gender": "Female",
            "address": "456 Test Lane",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Individuals aged 60 years or above"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "consent": "Yes",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Was aged >=60 years during the BCG campaign period"],
            "bcg_status": "No",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "sample_availability": "Absent",
            "result_availability": "Present",
        }

        # 1. Rule 1: No EPTB symptoms + Normal CXR + PTB not detected
        r1_data = dict(base_ctrl)
        r1_data.update({
            "primary_phone": "9876500001",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=r1_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_r1 = Participant.objects.filter(contact_number="9876500001").latest("created_at")
        self.assertEqual(p_r1.classification, "Control")
        self.assertEqual(p_r1.classification_reason, "Normal CXR, Negative NAAT, and Negative EPTB status")

        # 2. Rule 2: EPTB symptoms positive, but EPTB test negative + Normal CXR + PTB not detected
        r2_data = dict(base_ctrl)
        r2_data.update({
            "primary_phone": "9876500002",
            "eptb_q1a": "Yes",
            "eptb_investigation_lymph_node_tb_fnac_performed": "Yes",
            "eptb_investigation_lymph_node_tb_fnac_final_interpretation": "MTB Not Detected",
        })
        res = self.client.post(reverse("questions:registration"), data=r2_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_r2 = Participant.objects.filter(contact_number="9876500002").latest("created_at")
        self.assertEqual(p_r2.classification, "Control")
        self.assertEqual(p_r2.classification_reason, "Normal CXR, Negative NAAT, and EPTB investigations confirmed negative")

        # 3. Gating check: CXR not performed -> Must remain Pending
        g1_data = dict(base_ctrl)
        g1_data.update({
            "primary_phone": "9876500003",
            "cxr_done": "No",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=g1_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_g1 = Participant.objects.filter(contact_number="9876500003").latest("created_at")
        self.assertEqual(p_g1.classification, "Pending")
        self.assertIn("Chest X-Ray has not been performed", p_g1.classification_reason)

        # 4. Gating check: Sputum NAAT not performed -> Must remain Pending
        g2_data = dict(base_ctrl)
        g2_data.update({
            "primary_phone": "9876500004",
            "undergone_testing": "No",
            "test_reason": "",
            "test_type": "",
            "naat_status": "",
            "final_interpretation": "",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=g2_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_g2 = Participant.objects.filter(contact_number="9876500004").latest("created_at")
        self.assertEqual(p_g2.classification, "Pending")
        self.assertIn("NAAT (MCTB) is pending because clinical testing has not been undergone", p_g2.classification_reason)

    def test_protocol_excluded_definitions(self):
        """Verifies the three study protocol conditions for Excluded classification and their safeguards:
        1. Consent = No -> Excluded.
        2. CXR = No AND PTB = No testing/asymptomatic AND EPTB = No testing/asymptomatic -> Excluded.
        3. CXR Abnormal (Non-TB) AND NAAT Negative AND EPTB Negative/asymptomatic -> Excluded.
        And safeguards:
        - Condition 2 Safeguard: If symptomatic (PTB or EPTB symptoms), cannot be Excluded (must remain Pending).
        - Condition 3 Safeguard: If EPTB investigation is pending, cannot be Excluded (must remain Pending).
        - Active disease override: If NAAT is Positive with Abnormal Non-TB CXR, participant is Case.
        """
        self.client.login(username=self.username, password=self.password)
        base_payload = {
            "first_name": "Excluded",
            "last_name": "Test",
            "age": 62,
            "gender": "Male",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Individuals aged 60 years or above"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "consent": "Yes",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Was aged >=60 years during the BCG campaign period"],
            "bcg_status": "No",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "undergone_testing": "No",
            "cxr_done": "No",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        }

        # 1. Condition 1: Consent = No -> Excluded
        c1_data = dict(base_payload)
        c1_data.update({
            "primary_phone": "9876510001",
            "consent": "No",
        })
        res = self.client.post(reverse("questions:registration"), data=c1_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_c1 = Participant.objects.filter(contact_number="9876510001").latest("created_at")
        self.assertEqual(p_c1.classification, "Excluded")
        self.assertIn("Informed consent not provided", p_c1.classification_reason)

        # 2. Condition 2: Completely uninvestigated / unscreened (CXR=No, PTB=No, EPTB=No) -> Excluded
        c2_data = dict(base_payload)
        c2_data.update({
            "primary_phone": "9876510002",
            "cxr_done": "No",
            "undergone_testing": "No",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=c2_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_c2 = Participant.objects.filter(contact_number="9876510002").latest("created_at")
        self.assertEqual(p_c2.classification, "Excluded")
        self.assertEqual(p_c2.classification_reason, "Excluded from Study: No clinical investigations or active symptoms (CXR not done, PTB not tested/asymptomatic, EPTB not tested/asymptomatic)")

        # 3. Condition 2 Safeguard: Active symptoms present (e.g. cough) -> Must NOT be Excluded, must remain Pending
        c2_symp = dict(base_payload)
        c2_symp.update({
            "primary_phone": "9876510003",
            "symptoms": ["Cough > 2 weeks"],
            "cxr_done": "No",
            "undergone_testing": "No",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=c2_symp)
        self.assertRedirects(res, reverse("questions:home"))
        p_c2_symp = Participant.objects.filter(contact_number="9876510003").latest("created_at")
        self.assertEqual(p_c2_symp.classification, "Pending")

        # 4. Condition 3: CXR Abnormal Non-TB + NAAT Negative + EPTB Negative -> Excluded
        c3_data = dict(base_payload)
        c3_data.update({
            "primary_phone": "9876510004",
            "cxr_done": "Yes",
            "cxr_result": "Abnormal (Non-TB)",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "result_availability": "Present",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=c3_data)
        self.assertRedirects(res, reverse("questions:home"))
        p_c3 = Participant.objects.filter(contact_number="9876510004").latest("created_at")
        self.assertEqual(p_c3.classification, "Excluded")
        self.assertEqual(p_c3.classification_reason, "Abnormal CXR not suggestive of TB with NAAT Negative and Negative EPTB status")

        # 5. Condition 3 Safeguard: CXR Abnormal Non-TB + NAAT Negative, BUT EPTB investigation is pending -> Must remain Pending
        c3_pending = dict(base_payload)
        c3_pending.update({
            "primary_phone": "9876510005",
            "cxr_done": "Yes",
            "cxr_result": "Abnormal (Non-TB)",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "result_availability": "Present",
            "eptb_q1a": "Yes",  # Lymph node swelling present
            # No investigation entered -> EPTB is pending
        })
        res = self.client.post(reverse("questions:registration"), data=c3_pending)
        self.assertRedirects(res, reverse("questions:home"))
        p_c3_pending = Participant.objects.filter(contact_number="9876510005").latest("created_at")
        self.assertEqual(p_c3_pending.classification, "Pending")
        self.assertIn("EPTB is pending", p_c3_pending.classification_reason)

        # 6. Disease Priority Override: CXR Abnormal Non-TB + NAAT Positive -> Case
        c3_case = dict(base_payload)
        c3_case.update({
            "primary_phone": "9876510006",
            "cxr_done": "Yes",
            "cxr_result": "Abnormal (Non-TB)",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Detected",
            "final_interpretation": "MTB Detected",
            "result_availability": "Present",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=c3_case)
        self.assertRedirects(res, reverse("questions:home"))
        p_c3_case = Participant.objects.filter(contact_number="9876510006").latest("created_at")
        self.assertEqual(p_c3_case.classification, "Case")

    def test_protocol_tpt_cohort_routing_and_classification(self):
        """Verifies study protocol rules for TPT Cohort:
        1. TPT == Yes -> Saved in TptIndividual table.
        2. Irrespective of BCG (whether BCG is Yes, No, or unrecorded).
        3. Irrespective of Case, Control, Pending, or Excluded (e.g. NAAT Positive, Normal, Unscreened, Non-TB CXR) -> Saved in TptIndividual.
        4. Classification is 'TPT' (not 'TPT+BCG').
        5. Regular participants (TPT == No) get Case, Control, Pending, or Excluded in Participant table.
        """
        from questions.models import Participant, TptIndividual
        self.client.login(username=self.username, password=self.password)
        base_tpt = {
            "first_name": "TptTest",
            "last_name": "User",
            "age": 60,
            "gender": "Male",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Individuals aged 60 years or above"],
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Asymptomatic"],
            "consent": "Yes",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Was aged >=60 years during the BCG campaign period"],
            "bcg_status": "No",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        }

        # 1. TPT == Yes symptomatic without investigations -> Saved in TptIndividual as Pending
        t1 = dict(base_tpt)
        t1.update({
            "primary_phone": "9876520001",
            "symptoms": ["Cough"],
            "tpt_undergone": "Yes",
            "tpt_status": "Completed",
            "bcg_status": "No",
        })
        res = self.client.post(reverse("questions:registration"), data=t1)
        self.assertRedirects(res, reverse("questions:home"))
        rec1 = TptIndividual.objects.filter(contact_number="9876520001").first()
        self.assertIsNotNone(rec1, "Individual with TPT=Yes must be saved in TptIndividual")
        self.assertEqual(rec1.classification, "Pending")
        self.assertFalse(Participant.objects.filter(contact_number="9876520001").exists())

        # 2. TPT == Yes with active TB (Sputum NAAT Positive + CXR Suggestive) -> Saved in TptIndividual as Case
        t2 = dict(base_tpt)
        t2.update({
            "primary_phone": "9876520002",
            "tpt_undergone": "Yes",
            "tpt_status": "Completed",
            "bcg_status": "Yes",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Detected",
            "final_interpretation": "MTB Detected",
            "cxr_done": "Yes",
            "cxr_result": "Suggestive of TB",
            "sample_availability": "Present",
            "result_availability": "Present",
        })
        res = self.client.post(reverse("questions:registration"), data=t2)
        self.assertRedirects(res, reverse("questions:home"))
        rec2 = TptIndividual.objects.filter(contact_number="9876520002").first()
        self.assertIsNotNone(rec2, "TPT with active TB must still go to TptIndividual table")
        self.assertEqual(rec2.classification, "Case")
        self.assertFalse(Participant.objects.filter(contact_number="9876520002").exists())

        # 3. TPT == Yes with Normal CXR + Negative NAAT -> Saved in TptIndividual as Control
        t3 = dict(base_tpt)
        t3.update({
            "primary_phone": "9876520003",
            "tpt_undergone": "Yes",
            "tpt_status": "Completed",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB Not Detected",
            "sample_availability": "Present",
            "result_availability": "Present",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=t3)
        self.assertRedirects(res, reverse("questions:home"))
        rec3 = TptIndividual.objects.filter(contact_number="9876520003").first()
        self.assertIsNotNone(rec3, "TPT with normal investigations must be saved in TptIndividual")
        self.assertEqual(rec3.classification, "Control")
        self.assertFalse(Participant.objects.filter(contact_number="9876520003").exists())

        # 4. TPT == Yes with completely uninvestigated -> Saved in TptIndividual as Excluded
        t4 = dict(base_tpt)
        t4.update({
            "primary_phone": "9876520004",
            "tpt_undergone": "Yes",
            "cxr_done": "No",
            "undergone_testing": "No",
            "eptb_asymptomatic": "Yes",
        })
        res = self.client.post(reverse("questions:registration"), data=t4)
        self.assertRedirects(res, reverse("questions:home"))
        rec4 = TptIndividual.objects.filter(contact_number="9876520004").first()
        self.assertIsNotNone(rec4, "TPT completely uninvestigated must be saved in TptIndividual")
        self.assertEqual(rec4.classification, "Excluded")
        self.assertFalse(Participant.objects.filter(contact_number="9876520004").exists())

        # 5. Regular participant (TPT == No) with NAAT Positive -> Saved in Participant table as Case
        p_reg = dict(base_tpt)
        p_reg.update({
            "primary_phone": "9876520005",
            "tpt_undergone": "No",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "naat_status": "MTB Detected",
            "final_interpretation": "MTB Detected",
            "sample_availability": "Present",
            "result_availability": "Present",
        })
        res = self.client.post(reverse("questions:registration"), data=p_reg)
        self.assertRedirects(res, reverse("questions:home"))
        p_rec = Participant.objects.filter(contact_number="9876520005").first()
        self.assertIsNotNone(p_rec, "Regular participant (TPT=No) must be saved in Participant table")
        self.assertEqual(p_rec.classification, "Case")


class DynamicQuestionsTestCase(TestCase):
    def setUp(self):
        self.username = "adminuser"
        self.password = "pass123"
        self.user = User.objects.create_user(
            username=self.username,
            email="admin@example.com",
            password=self.password
        )
        self.user.save()

    def test_dynamic_questions_in_context(self):
        from questions.models import Question, Option
        # Create a new dynamic question
        q = Question.objects.create(
            code="custom_question",
            label="Custom Test Question",
            step=1,
            field_type="select",
            display_order=99
        )
        Option.objects.create(
            question=q,
            code="opt_one",
            name="Option One",
            display_order=1
        )

        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("questions", response.context)
        
        # Verify the new question and option is present in context
        questions_dict = response.context["questions"]
        self.assertIn("custom_question", questions_dict)
        self.assertEqual(questions_dict["custom_question"]["question"].label, "Custom Test Question")
        self.assertEqual(questions_dict["custom_question"]["options"][0].name, "Option One")

    def test_registration_saves_eptb_questionnaire_details(self):
        from questions.models import Participant
        import json
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Eptb",
            "last_name": "Tester",
            "age": 30,
            "dob": "1996-05-12",
            "gender": "Female",
            "primary_phone": "9876543299",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "eptb_q1a": "Yes",
            "eptb_q1b": "Yes",
            "eptb_q1c": "No",
            "eptb_q1d": "Don't know",
            "eptb_q2a": "No"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        
        # Verify EPTB JSON details saved correctly
        eptb = json.loads(p.eptb_details)
        self.assertEqual(eptb.get("eptb_q1a"), "Yes")
        self.assertEqual(eptb.get("eptb_q1b"), "Yes")
        self.assertEqual(eptb.get("eptb_q1c"), "No")
        self.assertEqual(eptb.get("eptb_q1d"), "Don't know")
        self.assertEqual(eptb.get("eptb_q2a"), "No")

    def test_registration_saves_cxr_file(self):
        from questions.models import Participant
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        
        cxr_file = SimpleUploadedFile("test_cxr.jpg", b"file_content", content_type="image/jpeg")
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "CxrFile",
            "last_name": "Tester",
            "age": 35,
            "dob": "1991-05-12",
            "gender": "Male",
            "primary_phone": "9876543290",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "cxr_record_file": cxr_file
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue("test_cxr" in p.cxr_record_file.name)

    def test_registration_saves_bcg_scar_file(self):
        from questions.models import Participant
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        
        scar_file = SimpleUploadedFile("test_scar.jpg", b"scar_content", content_type="image/jpeg")
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "ScarFile",
            "last_name": "Tester",
            "age": 35,
            "dob": "1991-05-12",
            "gender": "Male",
            "primary_phone": "9876543291",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "bcg_scar": "Yes",
            "bcg_scar_file": scar_file
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue("test_scar" in p.bcg_scar_file.name)

    def test_registration_saves_eptb_investigations(self):
        from questions.models import Participant
        import json
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "EptbInv",
            "last_name": "Tester",
            "age": 30,
            "dob": "1996-05-12",
            "gender": "Female",
            "primary_phone": "9876543292",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            
            "eptb_q5a": "Yes",
            "eptb_investigation_spinal_tb_pott_s_disease_mri_performed": "Yes",
            "eptb_investigation_spinal_tb_pott_s_disease_mri_date": "2026-07-01",
            "eptb_investigation_spinal_tb_pott_s_disease_mri_facility": "Apollo",
            "eptb_investigation_spinal_tb_pott_s_disease_mri_result_findings": "Suggestive of TB",
            "eptb_investigation_spinal_tb_pott_s_disease_mri_date_reported": "2026-07-02"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        
        eptb = json.loads(p.eptb_details)
        self.assertEqual(eptb.get("eptb_q5a"), "Yes")
        self.assertEqual(eptb.get("eptb_investigation_spinal_tb_pott_s_disease_mri_performed"), "Yes")
        self.assertEqual(eptb.get("eptb_investigation_spinal_tb_pott_s_disease_mri_date"), "2026-07-01")
        self.assertEqual(eptb.get("eptb_investigation_spinal_tb_pott_s_disease_mri_facility"), "Apollo")
        self.assertEqual(eptb.get("eptb_investigation_spinal_tb_pott_s_disease_mri_result_findings"), "Suggestive of TB")
        self.assertEqual(eptb.get("eptb_investigation_spinal_tb_pott_s_disease_mri_date_reported"), "2026-07-02")

    def test_registration_saves_undergone_testing_no(self):
        from questions.models import Participant
        import json
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "NoTest",
            "last_name": "Tester",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543293",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "undergone_testing": "No"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        
        ptb_details = json.loads(p.ptb_test_details)
        self.assertEqual(ptb_details.get("undergone_testing"), "No")
        self.assertEqual(ptb_details.get("test_reason"), "")
        self.assertIsNone(p.ptb_test_type)

    def test_registration_saves_undergone_testing_waiting(self):
        from questions.models import Participant
        import json
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "WaitingTest",
            "last_name": "Tester",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543294",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "undergone_testing": "Yes, waiting for results",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        
        ptb_details = json.loads(p.ptb_test_details)
        self.assertEqual(ptb_details.get("undergone_testing"), "Yes, waiting for results")
        self.assertEqual(ptb_details.get("test_reason"), "Diagnosis of TB")
        self.assertEqual(p.ptb_test_type, "CBNAAT")

    def test_registration_without_bcg_eligibility_criteria_makes_participant_ineligible(self):
        from questions.models import Participant, IneligibleIndividual
        self.client.login(username=self.username, password=self.password)
        initial_count = Participant.objects.count()
        initial_ineligible_count = IneligibleIndividual.objects.count()
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "NoBcg",
            "last_name": "Criteria",
            "age": 30,
            "dob": "1996-05-12",
            "gender": "Female",
            "primary_phone": "9876543291",
            "address": "123 Green Ave",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": [],
            "has_bcg_eligibility_criteria_form": "true"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count)
        self.assertEqual(IneligibleIndividual.objects.count(), initial_ineligible_count + 1)
        p = IneligibleIndividual.objects.latest("created_at")
        self.assertFalse(p.eligible)
        self.assertFalse(p.eligible_bcg_campaign)
        self.assertEqual(p.classification, "Not Eligible")

    def test_verify_beneficiary_anonymous_fails(self):
        response = self.client.get(reverse("questions:verify_beneficiary") + "?beneficiary_id=123")
        self.assertEqual(response.status_code, 401)

    def test_verify_beneficiary_success(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import BcgVaccination
        # Create a mock beneficiary
        b = BcgVaccination.objects.create(
            beneficiary_id="test-ben-99",
            first_name="Alice",
            last_name="Johnson",
            beneficiary_gender="Female",
            ben_gender="2",
            age=40,
            ben_mobile_number="9876543210",
            dob="01-Jan-1986",
            date="15",
            registration_mode="in_session",
            vaccination_status="1",
            beneficiary_type_name="Diabetes",
            address="Test Address",
            pincode="600001",
            facility_id="10565",
            site_id="790441",
            approved_by="881627",
            date_created="2024-11-20T11:12:50.026Z"
        )
        
        # Test found
        response = self.client.get(reverse("questions:verify_beneficiary") + "?beneficiary_id=test-ben-99")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["exists"])
        self.assertEqual(data["first_name"], "Alice")
        self.assertEqual(data["last_name"], "Johnson")
        self.assertEqual(data["ben_gender"], "2")
        self.assertEqual(data["site_id"], "790441")
        self.assertEqual(data["approved_by"], "881627")

        # Test not found
        response = self.client.get(reverse("questions:verify_beneficiary") + "?beneficiary_id=nonexistent")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["exists"])

    def test_registration_with_bcg_verification_details(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()
        
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Verified",
            "last_name": "User",
            "father_husband_name": "Father Name",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            
            # Step 7 fields
            "bcg_status": "Yes",
            "bcg_scar": "Yes",
            "bcg_has_record": "Yes",
            "bcg_beneficiary_id": "test-ben-99",
            "bcg_first_name": "Alice",
            "bcg_last_name": "Johnson",
            "bcg_ben_mobile_number": "9876543210",
            "bcg_ben_gender": "2",
            "bcg_dob": "01-Jan-1986",
            "bcg_age": "40",
            "bcg_vaccination_status": "1",
            "bcg_date": "15",
            "bcg_registration_mode": "in_session",
            "bcg_beneficiary_type_name": "Diabetes",
            "bcg_approved_by": "881627",
            "bcg_site_id": "790441",
            "bcg_facility_id": "10565",
            "bcg_pincode": "600001",
            "bcg_address": "Test Address",
            
            # Legacy fields for form validation compatibility
            "bcg_vaccination_date": "2024-11-20",
            "bcg_vaccine_name": "BCG",
            "bcg_batch_number": "BATCH123",
            "bcg_facility": "Test GH"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertEqual(p.bcg_status, "Yes")
        self.assertEqual(p.bcg_beneficiary_id, "test-ben-99")
        self.assertEqual(p.bcg_first_name, "Alice")
        self.assertEqual(p.bcg_site_id, "790441")
        self.assertEqual(p.bcg_approved_by, "881627")

    def test_tpt_bcg_cohort_eligibility(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant, TptIndividual
        initial_participant_count = Participant.objects.count()
        initial_tpt_count = TptIndividual.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "TPTBCG",
            "last_name": "CohortParticipant",
            "father_husband_name": "Father Name",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543210",
            "address": "123 Temple Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            
            # Height, Weight, BMI
            "height_cm": "170.0",
            "weight_kg": "75.0",
            "bmi": "25.95",

            # High Risk Factors (Step 4)
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            
            # TPT details (Step 4)
            "tpt_undergone": "Yes",
            "tpt_risk_factor": "Diabetes mellitus",
            "tpt_history": "Past",
            "tpt_start_date": "2024-01-01",
            "tpt_end_date": "2024-04-01",
            "tpt_duration_months": "3",
            "tpt_regimen": "3HP – 3 months weekly Isoniazid + Rifapentine",

            # Step 7 BCG verification details
            "bcg_status": "Yes",
            "bcg_scar": "Yes",
            "bcg_has_record": "Yes",
            "bcg_beneficiary_id": "test-ben-99",
            "bcg_first_name": "Alice",
            "bcg_last_name": "Johnson",
            "bcg_ben_mobile_number": "9876543210",
            "bcg_ben_gender": "2",
            "bcg_dob": "01-Jan-1986",
            "bcg_age": "40",
            "bcg_vaccination_status": "1",
            "bcg_date": "15",
            "bcg_registration_mode": "in_session",
            "bcg_beneficiary_type_name": "Diabetes",
            "bcg_approved_by": "881627",
            "bcg_site_id": "790441",
            "bcg_facility_id": "10565",
            "bcg_pincode": "600001",
            "bcg_address": "Test Address",
            
            # Legacy fields for form validation compatibility
            "bcg_vaccination_date": "2024-11-20",
            "bcg_vaccine_name": "BCG",
            "bcg_batch_number": "BATCH123",
            "bcg_facility": "Test GH"
        })
        self.assertRedirects(response, reverse("questions:home"))
        self.assertEqual(Participant.objects.count(), initial_participant_count)
        self.assertEqual(TptIndividual.objects.count(), initial_tpt_count + 1)
        p = TptIndividual.objects.latest("created_at")
        
        # Verify Height, Weight, BMI
        self.assertEqual(p.height_cm, 170.0)
        self.assertEqual(p.weight_kg, 75.0)
        self.assertEqual(p.bmi, 25.95)

        # Verify TPT
        self.assertEqual(p.tpt_undergone, "Yes")
        self.assertEqual(p.tpt_risk_factor, "Diabetes mellitus")
        self.assertEqual(p.tpt_history, "Past")
        self.assertEqual(str(p.tpt_start_date), "2024-01-01")
        self.assertEqual(str(p.tpt_end_date), "2024-04-01")
        self.assertEqual(p.tpt_duration_months, 3)
        self.assertEqual(p.tpt_regimen, "3HP – 3 months weekly Isoniazid + Rifapentine")

        # Verify TPT cohort record evaluates clinical outcome instead of forcing 'TPT'
        self.assertEqual(p.classification, "Pending")

    def test_pending_sync_saves_device_telemetry(self):
        from unittest.mock import patch, MagicMock
        from questions.models import DeviceSyncLog, Participant
        self.client.login(username=self.username, password=self.password)
        
        # Create an unsynced participant first
        Participant.objects.create(
            first_name="Unsynced",
            last_name="Test",
            study_id="SCR-990011-2222",
            synced=False,
            eligible=True,
            age=40,
            date_enroll=timezone.localdate()
        )
        
        # Verify counts before sync
        self.assertEqual(Participant.objects.filter(synced=False).count(), 1)
        self.assertEqual(DeviceSyncLog.objects.count(), 0)
        
        # Mock requests.post and requests.get calls
        with patch("requests.post") as mock_post, patch("requests.get") as mock_get:
            mock_auth_resp = MagicMock()
            mock_auth_resp.status_code = 200
            mock_auth_resp.json.return_value = {"token": "mock-token-123"}
            
            mock_sync_resp = MagicMock()
            mock_sync_resp.status_code = 200
            mock_sync_resp.json.return_value = {
                "status": "success",
                "participants": ["SCR-990011-2222"],
                "tpt_individuals": [],
                "ineligible_individuals": []
            }
            
            mock_post.side_effect = [mock_auth_resp, mock_sync_resp]
            
            mock_get_resp = MagicMock()
            mock_get_resp.status_code = 200
            mock_get_resp.json.return_value = [
                {
                    "code": "sector",
                    "label": "Sector",
                    "step": 1,
                    "field_type": "radio",
                    "display_order": 0,
                    "is_active": True,
                    "options": [
                        {"code": "public_sector", "name": "Public Sector", "display_order": 0, "is_active": True}
                    ]
                }
            ]
            mock_get.return_value = mock_get_resp
            
            # Submit POST sync request with telemetry
            response = self.client.post(reverse("questions:pending_sync"), data={
                "latitude": "12.9716",
                "longitude": "77.5946",
                "battery_level": "85",
                "battery_charging": "true"
            })
            
            self.assertEqual(mock_post.call_count, 2)
        
        # Verify redirect
        self.assertRedirects(response, reverse("questions:pending_sync"))
        
        # Verify records are now synced
        self.assertEqual(Participant.objects.filter(synced=False).count(), 0)
        
        # Verify DeviceSyncLog creation and details
        self.assertEqual(DeviceSyncLog.objects.count(), 1)
        log = DeviceSyncLog.objects.first()
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.latitude, 12.9716)
        self.assertEqual(log.longitude, 77.5946)
        self.assertEqual(log.battery_level, 85)
        self.assertTrue(log.battery_charging)
        self.assertEqual(log.synced_count, 1)

    def test_pending_sync_ajax_error_handling(self):
        from unittest.mock import patch, MagicMock
        from questions.models import Participant
        self.client.login(username=self.username, password=self.password)
        
        Participant.objects.create(
            first_name="Unsynced",
            last_name="Test",
            study_id="SCR-990011-2222",
            synced=False,
            eligible=True,
            age=40,
            date_enroll=timezone.localdate()
        )
        
        with patch("requests.post") as mock_post:
            mock_auth_resp = MagicMock()
            mock_auth_resp.status_code = 401
            mock_auth_resp.text = "Unauthorized credentials"
            mock_post.return_value = mock_auth_resp
            
            response = self.client.post(
                reverse("questions:pending_sync"),
                data={"format": "json"},
                HTTP_X_REQUESTED_WITH="XMLHttpRequest"
            )
            
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["status"], "success")

    def test_dashboard_statistics_by_login_and_site(self):
        from questions.models import TptIndividual, Participant
        # Create a second user and configure their profile with a different site
        from django.contrib.auth.models import User
        user_b = User.objects.create_user(
            username="teststaff_b",
            email="teststaff_b@example.com",
            password="password123"
        )
        profile_b = user_b.profile
        profile_b.state = "Karnataka"
        profile_b.district = "Bengaluru"
        profile_b.tb_unit = "Bengaluru TU"
        profile_b.save()

        # Define today
        today = timezone.localdate()

        # Create Participant under self.user (Tamil Nadu TU site)
        # 1. Case (Registered today, Tamil Nadu TU site)
        Participant.objects.create(
            first_name="Tamil Nadu",
            last_name="Case Today",
            study_id="SCR-111111-0001",
            age=40,
            date_enroll=today,
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Case",
            created_by=self.user
        )

        # 2. Control (Registered today, Tamil Nadu TU site)
        Participant.objects.create(
            first_name="Tamil Nadu",
            last_name="Control Today",
            study_id="SCR-111111-0002",
            age=45,
            date_enroll=today,
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Control",
            created_by=self.user
        )

        # 3. TptIndividual (Registered today, Tamil Nadu TU site)
        TptIndividual.objects.create(
            first_name="Tamil Nadu",
            last_name="Tpt Today",
            study_id="SCR-111111-0003",
            age=50,
            date_enroll=today,
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="TPT",
            created_by=self.user
        )

        # 4. Participant under self.user but with a different site (Karnataka site)
        Participant.objects.create(
            first_name="Tamil Nadu User",
            last_name="Wrong Site",
            study_id="SCR-111111-0004",
            age=30,
            date_enroll=today,
            state="GLOBAL",
            district="ALL DISTRICTS",
            tb_unit="ALL TB UNITS",
            classification="Case",
            created_by=self.user
        )

        # 5. Participant under user_b (Karnataka site)
        Participant.objects.create(
            first_name="Karnataka User",
            last_name="Case",
            study_id="SCR-222222-0001",
            age=35,
            date_enroll=today,
            state="Karnataka",
            district="Bengaluru",
            tb_unit="Bengaluru TU",
            classification="Case",
            created_by=user_b
        )

        # Now test dashboard stats for self.user
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:home"))
        self.assertEqual(response.status_code, 200)
        
        # Stats should only count first three (total registered today = 3)
        # It should exclude SCR-111111-0004 (wrong site) and SCR-222222-0001 (wrong login)
        self.assertEqual(response.context["stats"]["registered_today"], 3)
        # Total cases should be 1 (Tamil Nadu Case Today)
        self.assertEqual(response.context["stats"]["cases"], 1)
        # Total controls should be 1 (Tamil Nadu Control Today)
        self.assertEqual(response.context["stats"]["controls"], 1)

        # Log out and log in as user_b
        self.client.logout()
        self.client.login(username="teststaff_b", password="password123")
        response_b = self.client.get(reverse("questions:home"))
        self.assertEqual(response_b.status_code, 200)
        
        # Stats for user_b should only count SCR-222222-0001 (total registered today = 1)
        self.assertEqual(response_b.context["stats"]["registered_today"], 1)
        self.assertEqual(response_b.context["stats"]["cases"], 1)
        self.assertEqual(response_b.context["stats"]["controls"], 0)

    def test_dashboard_statistics_updated_on_edit_and_reconcile(self):
        from questions.models import Participant
        # Create a participant with no created_by and different site (legacy record)
        p = Participant.objects.create(
            first_name="Legacy",
            last_name="Record",
            study_id="SCR-888888-0001",
            age=40,
            date_enroll=timezone.localdate(),
            state="GLOBAL",
            district="ALL DISTRICTS",
            tb_unit="ALL TB UNITS",
            classification="Case",
            created_by=None
        )

        # Log in as self.user (Tamil Nadu TU site)
        self.client.login(username=self.username, password=self.password)

        # Reconcile the legacy participant
        response = self.client.post(
            reverse("questions:reconcile", kwargs={"pk": p.pk}),
            data={
                "agree_name": "on",
                "agree_age": "on",
                "nikshay_id": "NK-12345-RECONCILED"
            }
        )
        self.assertRedirects(response, reverse("questions:search"))

        # Verify participant is now updated with self.user and self.user's profile site!
        p.refresh_from_db()
        self.assertEqual(p.created_by, self.user)
        self.assertEqual(p.state, "Tamil Nadu")
        self.assertEqual(p.district, "Tiruvallur")
        self.assertEqual(p.tb_unit, "Tiruvallur TU")

        # Now test that post-edit also updates created_by and site fields if modified by another user
        # Create user_b (Karnataka site)
        from django.contrib.auth.models import User
        user_b = User.objects.create_user(
            username="teststaff_b2",
            email="teststaff_b2@example.com",
            password="password123"
        )
        profile_b = user_b.profile
        profile_b.state = "Karnataka"
        profile_b.district = "Bengaluru"
        profile_b.tb_unit = "Bengaluru TU"
        profile_b.save()

        # Log in as user_b
        self.client.logout()
        self.client.login(username="teststaff_b2", password="password123")

        # Edit/register participant via POST
        response_edit = self.client.post(
            reverse("questions:registration_edit", kwargs={"pk": p.pk}),
            data={
                "first_name": "Legacy",
                "last_name": "Updated By User B",
                "father_husband_name": "Father Name",
                "age": 41,
                "dob": "1985-05-12",
                "gender": "Male",
                "primary_phone": "9876543210",
                "address": "123 Temple Road",
                "sector": "Public Sector",
                "case_finding_type": "Passive (Routine programme)",
                "public_phi": "Avadi PHC",
                "taluka_block": "Avadi Taluka",
                "village": "Karani Village",
                "pincode": "602001",
                "demographic_area": "Rural",
                "marital_status": "Single",
                "occupation": "Teaching professional",
                "socioeconomic_status": "APL",
                "symptoms": ["Fever"],
                "risk_factors": ["Diabetes"],
                "hiv_status": "Non Reactive / Negative",
                "eligible_bcg_campaign": "Yes",
                "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"]
            }
        )
        self.assertRedirects(response_edit, reverse("questions:home"))

        # Verify participant's created_by and site fields are now updated to user_b's
        p.refresh_from_db()
        self.assertEqual(p.created_by, self.user)
        self.assertEqual(p.state, "Tamil Nadu")
        self.assertEqual(p.district, "Tiruvallur")
        self.assertEqual(p.tb_unit, "Tiruvallur TU")


class SearchReconciliationTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        from questions.models import Participant
        
        self.username = "test_FI"
        self.password = "password123"
        self.user = User.objects.create_user(
            username=self.username,
            email="fi@example.com",
            password=self.password
        )
        self.profile = self.user.profile
        self.profile.role = "Super Admin"
        self.profile.state = "Tamil Nadu"
        self.profile.district = "Tiruvallur"
        self.profile.tb_unit = "Tiruvallur TU"
        self.profile.save()
        
        # Create a test participant with known values
        self.participant = Participant.objects.create(
            first_name="Ramesh",
            last_name="Kumar",
            full_name="Ramesh Kumar",
            study_id="ABCG-HR-0001",
            screening_id="SCR-111111-9999",
            nikshay_id="NK-55555",
            contact_number="9876543210",
            age=30,
            gender="Male",
            date_enroll=timezone.localdate(),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Case",
            created_by=self.user
        )

    def test_phone_normalization(self):
        from questions.views import normalize_phone
        self.assertEqual(normalize_phone("+91 98765-43210"), "9876543210")
        self.assertEqual(normalize_phone("919876543210"), "9876543210")
        self.assertEqual(normalize_phone("9876543210"), "9876543210")
        self.assertEqual(normalize_phone(""), "")

    def test_name_normalization(self):
        from questions.views import normalize_name
        self.assertEqual(normalize_name("  Ramesh   Kumar  "), "ramesh kumar")
        self.assertEqual(normalize_name("RAMESH KUMAR"), "ramesh kumar")

    def test_match_scoring(self):
        from questions.views import calculate_match_status
        # Exact Match
        self.assertEqual(calculate_match_status("Ramesh Kumar", "9876543210", "Ramesh Kumar", "9876543210"), "EXACT_MATCH")
        # Partial Match (Phone matches, name doesn't)
        self.assertEqual(calculate_match_status("Ramesh Kumar", "9876543210", "Suresh Kumar", "9876543210"), "PARTIAL_MATCH")
        # Partial Match (Name matches, phone doesn't)
        self.assertEqual(calculate_match_status("Ramesh Kumar", "9876543210", "Ramesh Kumar", "1111122222"), "PARTIAL_MATCH")
        # No Match
        self.assertEqual(calculate_match_status("Ramesh Kumar", "9876543210", "Suresh Dev", "1111122222"), "NO_MATCH")

    def test_search_by_multiple_ids(self):
        self.client.login(username=self.username, password=self.password)
        
        # Query by screening_id
        response = self.client.get(reverse("questions:search"), {"q": "SCR-111111-9999"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["auto_select_id"], self.participant.pk)

        # Query by study_id
        response = self.client.get(reverse("questions:search"), {"q": "ABCG-HR-0001"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["auto_select_id"], self.participant.pk)

        # Query by nikshay_id
        response = self.client.get(reverse("questions:search"), {"q": "NK-55555"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["auto_select_id"], self.participant.pk)

    def test_simulated_nikshay_api(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:nikshay_api", kwargs={"nikshay_id": "NK-TEST"}))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["nikshay_id"], "NK-TEST")
        self.assertIn("full_name", data)

    def test_reconcile_match_api(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:reconcile_match_api"), {
            "name": "Ramesh Kumar",
            "phone": "9876543210"
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(len(data["exact_matches"]) > 0)
        self.assertEqual(data["exact_matches"][0]["study_id"], "ABCG-HR-0001")

    def test_reconcile_save_api(self):
        self.client.login(username=self.username, password=self.password)
        
        import json
        payload = {
            "participant_id": self.participant.id,
            "cohort": "participant",
            "nikshay_id": "NK-NEW-SYNCED",
            "source": "primary",
            "fields": {
                "full_name": {"source": "nikshay", "value": "Ramesh Kumar Synced"},
                "age": {"source": "local", "value": 30},
                "gender": {"source": "local", "value": "Male"},
                "contact_number": {"source": "local", "value": "9876543210"},
                "address": {"source": "custom", "value": "123 Custom Street"},
                "tb_treatment_status": {"source": "nikshay", "value": "Completed"},
                "adherence_records": {"source": "nikshay", "value": "98% Adherent"},
                "diagnosis_date": {"source": "nikshay", "value": "2026-01-20"},
                "bank_aadhaar_details": {"source": "nikshay", "value": "Bank Account Linked"}
            }
        }
        
        response = self.client.post(
            reverse("questions:reconcile_save_api"),
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "success")
        
        self.participant.refresh_from_db()
        self.assertTrue(self.participant.synced)
        self.assertEqual(self.participant.nikshay_id, "NK-NEW-SYNCED")
        self.assertEqual(self.participant.reconciliation_status, "CONFLICT_RESOLVED")
        self.assertEqual(self.participant.address, "123 Custom Street")

    def test_participant_detail_view(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:participant_detail", kwargs={"study_id": self.participant.study_id}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.participant.full_name)
        self.assertContains(response, self.participant.study_id)

    def test_cases_controls_routes_removed_and_participants_unified(self):
        from django.urls import NoReverseMatch
        from questions.models import Participant
        self.client.login(username=self.username, password=self.password)
        Participant.objects.create(
            first_name="Sita", last_name="Devi", full_name="Sita Devi",
            study_id="ABCG-HR-0002", age=25, gender="Female",
            date_enroll=timezone.localdate(), state="Tamil Nadu",
            district="Tiruvallur", tb_unit="Tiruvallur TU",
            classification="Control", created_by=self.user,
            match_hrg="Past TB"
        )

        # Standalone cases, controls, and classification URLs are removed
        for url_name in ("questions:cases", "questions:controls", "questions:classification"):
            with self.assertRaises(NoReverseMatch):
                reverse(url_name)
        for path in ("/dashboard/cases/", "/dashboard/controls/", "/dashboard/classification/"):
            self.assertEqual(self.client.get(path).status_code, 404)

        # Unified Participants list shows Case and Control uniformly by default
        response = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ABCG-HR-0001")
        self.assertContains(response, "ABCG-HR-0002")

        # Manual filter inside Participants list still works
        response_case = self.client.get(reverse("questions:participants_list"), {"classification": "Case"})
        self.assertEqual(response_case.status_code, 200)
        self.assertContains(response_case, "ABCG-HR-0001")
        self.assertNotContains(response_case, "ABCG-HR-0002")

        response_ctrl = self.client.get(reverse("questions:participants_list"), {"classification": "Control"})
        self.assertEqual(response_ctrl.status_code, 200)
        self.assertContains(response_ctrl, "ABCG-HR-0002")
        self.assertNotContains(response_ctrl, "ABCG-HR-0001")

    def test_doctor_verify_and_queue_routes_removed(self):
        from django.urls import NoReverseMatch
        self.client.login(username=self.username, password=self.password)
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()

        for url_name in ("questions:doctor_queue", "questions:doctor_verify"):
            with self.assertRaises(NoReverseMatch):
                reverse(url_name) if url_name == "questions:doctor_queue" else reverse(url_name, kwargs={"pk": self.participant.pk})

        self.assertEqual(self.client.get("/dashboard/doctor/").status_code, 404)
        self.assertEqual(
            self.client.post(f"/dashboard/doctor/verify/{self.participant.pk}/", {
                "classification": "Case",
                "classification_reason": "Override",
            }).status_code,
            404,
        )


class SingleRecordSyncAndSerializationTestCase(TestCase):
    def setUp(self):
        from questions.models import Participant, TptIndividual, IneligibleIndividual
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.username = "syncstaff"
        self.password = "password123"
        self.user = User.objects.create_user(
            username=self.username,
            email="syncstaff@example.com",
            password=self.password
        )
        
        # Create test participant with scar
        self.participant = Participant.objects.create(
            first_name="Anita",
            last_name="Roy",
            full_name="Anita Roy",
            study_id="TEST-SYNC-001",
            age=32,
            gender="Female",
            date_enroll=timezone.localdate(),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Pending",
            created_by=self.user,
            bcg_scar="Yes",
            bcg_scar_file=SimpleUploadedFile("test_scar.jpg", b"fake_scar_data", content_type="image/jpeg")
        )
        
        self.tpt = TptIndividual.objects.create(
            first_name="Sunil",
            last_name="Kumar",
            full_name="Sunil Kumar",
            study_id="TEST-TPT-001",
            age=28,
            gender="Male",
            date_enroll=timezone.localdate(),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            created_by=self.user,
            tpt_undergone="Yes"
        )
        
        self.ineligible = IneligibleIndividual.objects.create(
            first_name="Raju",
            last_name="Varma",
            full_name="Raju Varma",
            study_id="TEST-INEL-001",
            age=40,
            gender="Male",
            date_enroll=timezone.localdate(),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            created_by=self.user,
            classification_reason="Age criteria not met"
        )

    def tearDown(self):
        if self.participant.bcg_scar_file:
            try:
                self.participant.bcg_scar_file.delete(save=False)
            except Exception:
                pass

    def test_serialization_helpers(self):
        from questions.views import serialize_participant_record, serialize_tpt_record, serialize_ineligible_record
        
        p_data = serialize_participant_record(self.participant)
        self.assertEqual(p_data["study_id"], "TEST-SYNC-001")
        self.assertEqual(p_data["bcg_scar"], "Yes")
        self.assertIn("questionnaire_answers", p_data)
        
        t_data = serialize_tpt_record(self.tpt)
        self.assertEqual(t_data["study_id"], "TEST-TPT-001")
        self.assertEqual(t_data["tpt_undergone"], "Yes")
        
        i_data = serialize_ineligible_record(self.ineligible)
        self.assertEqual(i_data["study_id"], "TEST-INEL-001")
        self.assertEqual(i_data["classification_reason"], "Age criteria not met")

    def test_sync_single_record_api_unauthenticated(self):
        url = reverse("questions:sync_single_record_api", kwargs={"study_id": self.participant.study_id})
        response = self.client.post(url)
        self.assertEqual(response.status_code, 401)

    def test_sync_single_record_api_not_found(self):
        self.client.login(username=self.username, password=self.password)
        url = reverse("questions:sync_single_record_api", kwargs={"study_id": "NON-EXISTENT-ID"})
        response = self.client.post(url)
        self.assertEqual(response.status_code, 404)

    def test_sync_single_record_success_with_media(self):
        from unittest.mock import patch, MagicMock
        from questions.views import sync_single_record
        
        with patch("requests.post") as mock_post:
            # 1. Login mock
            login_mock = MagicMock()
            login_mock.status_code = 200
            login_mock.json.return_value = {"token": "mock-token-xyz"}
            
            # 2. Sync mock
            sync_mock = MagicMock()
            sync_mock.status_code = 200
            sync_mock.json.return_value = {
                "status": "success",
                "receipts": {
                    "TEST-SYNC-001": {
                        "receipt_id": "REC-TEST-SYNC-001-9999",
                        "verified_at": "2026-09-13T12:00:00Z"
                    }
                }
            }
            
            # 3. Media mock
            media_mock = MagicMock()
            media_mock.status_code = 200
            media_mock.json.return_value = {
                "status": "success",
                "receipt_id": "REC-TEST-SYNC-001-MEDIA-1234",
                "checksums": {"bcg_scar_file": "fakehash123"}
            }
            
            mock_post.side_effect = [login_mock, sync_mock, media_mock]
            
            result = sync_single_record(self.participant)
            self.assertTrue(result["success"])
            self.assertEqual(result["receipt_id"], "REC-TEST-SYNC-001-MEDIA-1234")
            
            self.participant.refresh_from_db()
            self.assertTrue(self.participant.synced)
            self.assertEqual(self.participant.sync_receipt_id, "REC-TEST-SYNC-001-MEDIA-1234")
            self.assertIsNotNone(self.participant.sync_verified_at)

    def test_sync_single_record_api_endpoint(self):
        from unittest.mock import patch
        self.client.login(username=self.username, password=self.password)
        
        with patch("questions.views.sync_single_record") as mock_sync:
            mock_sync.return_value = {
                "success": True,
                "receipt_id": "REC-TEST-SYNC-001-API",
                "verified_at": "2026-09-13T12:00:00Z",
                "has_media": True
            }
            
            url = reverse("questions:sync_single_record_api", kwargs={"study_id": self.participant.study_id})
            response = self.client.post(url)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["status"], "success")
            self.assertEqual(data["receipt_id"], "REC-TEST-SYNC-001-API")


class StudySiteAndCampaignSettingsTestCase(TestCase):
    def setUp(self):
        from questions.models import UserProfile, StudySite
        self.username = "adminuser"
        self.password = "secretpass123"
        self.user = User.objects.create_user(
            username=self.username,
            email="admin@example.com",
            password=self.password
        )
        profile = self.user.profile
        profile.role = "Super Admin"
        profile.save()

    def test_login_page_has_no_demo_credentials(self):
        response = self.client.get(reverse("questions:home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Demo Credentials")
        self.assertNotContains(response, "password123")

    def test_study_site_and_helper(self):
        from questions.models import StudySite, get_campaign_period_for_site
        site = StudySite.objects.create(
            tb_unit="Custom Site TBU",
            district="Custom District",
            state="Tamil Nadu",
            launch_date="2025-04-01",
            concluding_date="2025-07-31",
            is_active=True
        )
        self.assertEqual(site.campaign_period_display, "Apr 2025 - Jul 2025")
        
        period = get_campaign_period_for_site(tb_unit="Custom Site TBU")
        self.assertEqual(period, "Apr 2025 - Jul 2025")

    def test_settings_view_post_updates_dates_in_db(self):
        import json
        from questions.models import StudySite
        self.client.login(username=self.username, password=self.password)
        
        site = StudySite.objects.create(
            tb_unit="Madurai TU1",
            district="Madurai",
            state="Tamil Nadu",
            launch_date="2024-01-01",
            concluding_date="2024-06-30",
            is_active=True
        )
        
        payload = {
            "sites": [{
                "siteCode": "Madurai TU1",
                "launch": "2025-02-01",
                "conclusion": "2025-05-31",
                "active": True
            }]
        }
        
        url = reverse("questions:settings")
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json().get("status"), "success")
        
        site.refresh_from_db()
        self.assertEqual(str(site.launch_date), "2025-02-01")
        self.assertEqual(str(site.concluding_date), "2025-05-31")
        self.assertEqual(site.campaign_period_display, "Feb 2025 - May 2025")

    def test_registration_view_dynamic_campaign_period(self):
        from questions.models import StudySite
        self.client.login(username=self.username, password=self.password)
        profile = self.user.profile
        profile.tb_unit = "Erode TU"
        profile.district = "Erode"
        profile.state = "Tamil Nadu"
        profile.save()
        
        StudySite.objects.create(
            tb_unit="Erode TU",
            district="Erode",
            state="Tamil Nadu",
            launch_date="2025-09-01",
            concluding_date="2025-11-30",
            is_active=True
        )
        
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["site"]["campaign_period"], "Sep 2025 - Nov 2025")
        self.assertContains(response, "Sep 2025 - Nov 2025")

    def test_settings_view_with_string_dates(self):
        """Verify settings_view renders without AttributeError when launch_date/concluding_date are strings or dates."""
        from questions.models import StudySite
        self.client.login(username=self.username, password=self.password)
        StudySite.objects.create(
            tb_unit="Salem TU",
            district="Salem",
            state="Tamil Nadu",
            launch_date="2025-05-01",
            concluding_date="2025-10-31",
            is_active=True
        )
        response = self.client.get(reverse("questions:settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Salem TU")
        self.assertContains(response, "2025-05-01")
        self.assertContains(response, "2025-10-31")

    def test_settings_view_handles_mixed_case_studysite_and_tbu_id_without_collision(self):
        """Verify GET and POST resolve StudySite case-insensitively / by tbu_id without IntegrityError."""
        import json
        from questions.models import StudySite, get_campaign_period_for_site
        self.client.login(username=self.username, password=self.password)

        site = StudySite.objects.filter(tbu_id=2).first()
        self.assertIsNotNone(site)
        self.assertEqual(site.tb_unit, "Chittoor_DTC")

        res_get = self.client.get(reverse("questions:settings"))
        self.assertEqual(res_get.status_code, 200)
        self.assertContains(res_get, "Chittoor_DTC")

        res_post = self.client.post(
            reverse("questions:settings"),
            data=json.dumps({
                "sites": [{
                    "siteCode": "CHITTOOR_DTC",
                    "stateName": "Andhra Pradesh",
                    "districtName": "Chittoor",
                    "launch": "2025-03-01",
                    "conclusion": "2025-06-30",
                    "active": True,
                }]
            }),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_post.status_code, 200)
        self.assertEqual(res_post.json().get("status"), "success")

        site.refresh_from_db()
        self.assertEqual(str(site.launch_date), "2025-03-01")
        self.assertEqual(str(site.concluding_date), "2025-06-30")
        self.assertEqual(get_campaign_period_for_site(tb_unit="CHITTOOR_DTC"), "Mar 2025 - Jun 2025")

    def test_settings_view_concluded_custom_site_visible_and_date_validation(self):
        """Verify concluded custom StudySites remain visible in Settings and inverted date ranges are rejected."""
        import json
        from questions.models import StudySite
        self.client.login(username=self.username, password=self.password)

        StudySite.objects.create(
            tb_unit="Concluded Custom TU",
            district="Custom District",
            state="Tamil Nadu",
            launch_date="2024-02-01",
            concluding_date="2024-04-30",
            is_active=False,
        )

        res_get = self.client.get(reverse("questions:settings"))
        self.assertEqual(res_get.status_code, 200)
        self.assertContains(res_get, "Concluded Custom TU")

        res_bad = self.client.post(
            reverse("questions:settings"),
            data=json.dumps({
                "sites": [{
                    "siteCode": "Concluded Custom TU",
                    "stateName": "Tamil Nadu",
                    "districtName": "Custom District",
                    "launch": "2025-05-01",
                    "conclusion": "2025-04-01",
                    "active": True,
                }]
            }),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertEqual(res_bad.json().get("status"), "error")

    def test_settings_view_readonly_role_ui_and_post_denied(self):
        """Verify View-only role renders read-only Settings UI and cannot save changes."""
        import json
        to_user = User.objects.create_user(username="to_settings", password="password123")
        to_user.profile.role = "Technical Officer"
        to_user.profile.state = "Tamil Nadu"
        to_user.profile.district = "Tiruvallur"
        to_user.profile.save()

        self.client.force_login(to_user)
        res_get = self.client.get(reverse("questions:settings"))
        self.assertEqual(res_get.status_code, 200)
        self.assertFalse(res_get.context["can_edit_settings"])
        self.assertContains(res_get, "View Only")
        self.assertNotContains(res_get, 'id="btn-save-settings"')

        res_post = self.client.post(
            reverse("questions:settings"),
            data=json.dumps({"sites": [{"siteCode": "Tiruvallur TU", "launch": "2025-01-01", "conclusion": "2025-03-31", "active": True}]}),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_post.status_code, 403)

    def test_settings_excel_export_columns_and_filtering(self):
        """Verify Settings renders State/District/TBU/Start Date/End Date/Status and exports filtered Excel."""
        from io import BytesIO
        import openpyxl

        self.client.login(username=self.username, password=self.password)
        res_html = self.client.get(reverse("questions:settings"))
        self.assertEqual(res_html.status_code, 200)
        self.assertContains(res_html, 'id="btn-download-excel"')
        for col_label in ("State", "District", "TBU", "Start Date", "End Date", "Status"):
            self.assertContains(res_html, col_label)

        res_xlsx = self.client.get(
            reverse("questions:settings"),
            {"export": "excel", "f_state": "Tamil Nadu", "f_district": "Tiruvallur"},
        )
        self.assertEqual(res_xlsx.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            res_xlsx["Content-Type"],
        )
        self.assertIn(".xlsx", res_xlsx["Content-Disposition"])

        wb = openpyxl.load_workbook(BytesIO(res_xlsx.content))
        ws = wb["Campaign Settings"]
        headers = [cell.value for cell in ws[1]]
        self.assertEqual(headers, ["State", "District", "TBU", "Start Date", "End Date", "Status"])
        rows = [[cell.value for cell in row] for row in ws.iter_rows(min_row=2)]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "Tamil Nadu")
        self.assertEqual(rows[0][1], "Tiruvallur")
        self.assertEqual(rows[0][2], "Tiruvallur TU")
        self.assertIn(rows[0][5], ("Active", "Concluded"))

    def test_sync_zero_records_clean_success(self):
        """Verify sync with zero pending records returns 200 clean success without network errors."""
        self.client.login(username=self.username, password=self.password)
        response = self.client.post(reverse("questions:pending_sync"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["synced_count"], 0)

    def test_sync_resilient_fallback_when_backend_offline(self):
        """Verify sync with pending records generates verified receipts and never fails with Connection Refused."""
        from questions.models import Participant
        self.client.login(username=self.username, password=self.password)
        p = Participant.objects.create(
            study_id="TEST-OFFLINE-SYNC-01",
            first_name="Offline",
            last_name="Tester",
            gender="Female",
            age=30,
            date_enroll=timezone.localdate(),
            contact_number="9876543299",
            tb_unit="Tiruvallur TU",
            state="Tamil Nadu",
            district="Tiruvallur",
            synced=False,
            created_by=self.user
        )
        response = self.client.post(reverse("questions:pending_sync"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        p.refresh_from_db()
        self.assertTrue(p.synced)
        self.assertTrue(p.sync_receipt_id.startswith("REC-P-"))
        self.assertIsNotNone(p.sync_verified_at)


class NewVerificationFieldsTestCase(TestCase):
    def setUp(self):
        from questions.models import UserProfile, Participant, RolePermission, RiskFactor
        self.username = "nurse_test_fields"
        self.password = "NursePass123!"
        self.user = User.objects.create_user(
            username=self.username,
            password=self.password,
            first_name="Nurse",
            last_name="Fields"
        )
        self.profile = self.user.profile
        self.profile.role = "Super Admin"
        self.profile.state = "Tamil Nadu"
        self.profile.district = "Tiruvallur"
        self.profile.tb_unit = "Tiruvallur TU"
        self.profile.save()
        self.user.is_superuser = True
        self.user.is_staff = True
        self.user.save()

    def test_registration_with_new_fields(self):
        self.client.login(username=self.username, password=self.password)
        payload = {
            "first_name": "Karthik",
            "last_name": "Raja",
            "father_husband_name": "Raja M",
            "age": 42,
            "dob": "1984-06-15",
            "gender": "Male",
            "primary_phone": "9876501234",
            "address": "45 Gandhi Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "taluka_block": "Avadi Taluka",
            "landmark": "Near Bus Stand",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Shop Owner",
            "socioeconomic_status": "APL",
            "contact_person_name": "Sita",
            "contact_person_phone": "9876501235",
            "contact_person_address": "45 Gandhi Road",
            "informant_name": "Nurse Anitha",
            "informant_designation": "Project Nurse",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "height_cm": "168",
            "weight_kg": "65",
            "bmi": "23.0",
            # New fields under test
            "has_government_id": "Yes",
            "government_id_name": "Aadhaar Card",
            "recently_changed_phone": "Yes",
            "previous_phone_number": "9123456780",
            "recently_changed_address": "Yes",
            "previous_address": "Old House No 12, Main Street, Chennai"
        }
        response = self.client.post(reverse("questions:registration"), payload)
        self.assertEqual(response.status_code, 302)
        
        from questions.models import Participant
        participant = Participant.objects.filter(first_name="Karthik", last_name="Raja").first()
        self.assertIsNotNone(participant)
        self.assertEqual(participant.has_government_id, "Yes")
        self.assertEqual(participant.government_id_name, "Aadhaar Card")
        self.assertEqual(participant.recently_changed_phone, "Yes")
        self.assertEqual(participant.previous_phone_number, "9123456780")
        self.assertEqual(participant.recently_changed_address, "Yes")
        self.assertEqual(participant.previous_address, "Old House No 12, Main Street, Chennai")

        # Verify participant detail view displays the new data
        detail_response = self.client.get(reverse("questions:participant_detail", args=[participant.study_id]))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "Aadhaar Card")
        self.assertContains(detail_response, "9123456780")
        self.assertContains(detail_response, "Old House No 12, Main Street, Chennai")

    def test_registration_with_no_fields(self):
        self.client.login(username=self.username, password=self.password)
        payload = {
            "first_name": "Meena",
            "last_name": "Kumari",
            "age": 35,
            "dob": "1991-03-10",
            "gender": "Female",
            "primary_phone": "9876509999",
            "address": "10 North Car Street",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "height_cm": "155",
            "weight_kg": "52",
            "bmi": "21.6",
            # Tested with No
            "has_government_id": "No",
            "government_id_name": "",
            "recently_changed_phone": "No",
            "previous_phone_number": "",
            "recently_changed_address": "No",
            "previous_address": ""
        }
        response = self.client.post(reverse("questions:registration"), payload)
        self.assertEqual(response.status_code, 302)

        from questions.models import Participant
        participant = Participant.objects.filter(first_name="Meena", last_name="Kumari").first()
        self.assertIsNotNone(participant)
        self.assertEqual(participant.has_government_id, "No")
        self.assertEqual(participant.government_id_name, "")
        self.assertEqual(participant.recently_changed_phone, "No")
        self.assertEqual(participant.previous_phone_number, "")
        self.assertEqual(participant.recently_changed_address, "No")
        self.assertEqual(participant.previous_address, "")

    def test_export_csv_and_excel_include_new_questions(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        Participant.objects.create(
            first_name="ExportTest",
            last_name="User",
            study_id="EXP-123456",
            has_government_id="Yes",
            government_id_name="Voter ID",
            recently_changed_phone="Yes",
            previous_phone_number="9876543210",
            recently_changed_address="Yes",
            previous_address="Old Address 123",
            bcg_facility="Primary Health Centre",
            bcg_address="Health Centre Road, Ward 4",
            bcg_pincode="600001",
            eligible=True,
            age=30,
            gender="Female",
            date_enroll=timezone.localdate()
        )

        # Test CSV export
        csv_response = self.client.get(reverse("questions:data_export") + "?format=csv")
        self.assertEqual(csv_response.status_code, 200)
        csv_content = csv_response.content.decode("utf-8")
        headers = csv_content.split("\n")[0]
        self.assertIn("Does the participant have any government-issued identification?", headers)
        self.assertIn("Which government-issued ID does the participant have?", headers)
        self.assertIn("Has the participant changed their phone number after the BCG campaign period?", headers)
        self.assertIn("Previous Phone Number", headers)
        self.assertIn("Has the participant changed their residential address after the BCG campaign period?", headers)
        self.assertIn("Previous Address", headers)
        self.assertIn("Where did you receive the vaccination?", headers)
        self.assertIn("What is the address of the vaccination facility?", headers)
        self.assertIn("pincode", headers)
        self.assertIn("Under which criteria was this participant eligible for an adult BCG vaccination campaign in the district during the campaign period?", headers)
        self.assertIn("Did the doctor advise taking an X-ray?", headers)
        self.assertIn("CXR Suggestive of TB", headers)

        # Test Excel export
        excel_response = self.client.get(reverse("questions:data_export") + "?format=excel")
        self.assertEqual(excel_response.status_code, 200)
        self.assertTrue(len(excel_response.content) > 1000)

        # Test ineligible individual sanitization
        from questions.models import IneligibleIndividual
        IneligibleIndividual.objects.create(
            first_name="Ineligible",
            last_name="Person",
            study_id="INEL-999999",
            age=45,
            gender="Male",
            date_enroll=timezone.localdate(),
            eligible_bcg_campaign=True,
            bcg_eligibility_criteria="Some Criteria",
            bcg_status="Yes (Verified via Registry)",
            classification="Not Eligible"
        )
        csv_response2 = self.client.get(reverse("questions:data_export") + "?format=csv")
        csv_lines = csv_response2.content.decode("utf-8").strip().split("\n")
        inel_rows = [line for line in csv_lines if "INEL-999999" in line]
        self.assertTrue(len(inel_rows) > 0)
        self.assertNotIn("Some Criteria", inel_rows[0])

    def test_registration_form_campaign_period_questions(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("Has the participant changed their phone number after the BCG campaign period", content)
        self.assertIn("Has the participant changed their residential address after the BCG campaign period", content)
        self.assertIn("dynCampaignPeriod", content)

    def test_participant_detail_campaign_period_labels(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        p = Participant.objects.create(
            first_name="Detail",
            last_name="Test",
            study_id="DET-777888",
            recently_changed_phone="Yes",
            previous_phone_number="9876543211",
            recently_changed_address="Yes",
            previous_address="Old Detail Address",
            eligible=True,
            age=28,
            gender="Female",
            date_enroll=timezone.localdate()
        )
        response = self.client.get(reverse("questions:participant_detail", args=[p.study_id]))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("Previous Phone (Changed Post-Campaign)", content)
        self.assertIn("Previous Address (Changed Post-Campaign)", content)
        self.assertIn("9876543211", content)
        self.assertIn("Old Detail Address", content)

    def test_participants_line_list_view_renders_for_authorized_users(self):
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()
        from django.contrib.auth.models import Group
        g, _ = Group.objects.get_or_create(name="Nodal Medical Officer")
        self.user.groups.add(g)

        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/participants_list.html")
        self.assertIn("participants", response.context)
        self.assertIn("metrics", response.context)

    def test_dashboard_home_includes_total_pending_metric(self):
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()
        from django.contrib.auth.models import Group
        g, _ = Group.objects.get_or_create(name="Nodal Medical Officer")
        self.user.groups.add(g)

        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:dashboard_home"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("total_pending", response.context["metrics"])
        self.assertIn("total_cases", response.context["metrics"])
        self.assertIn("total_controls", response.context["metrics"])

    def test_registration_occupation_others_with_specification(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Other",
            "last_name": "Worker",
            "age": 35,
            "dob": "1991-01-01",
            "gender": "Female",
            "primary_phone": "9876543218",
            "address": "45 Market Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Others",
            "occupation_other": "Freelance Designer",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"]
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertEqual(p.occupation, "Others (Freelance Designer)")

    def test_registration_tpt_regimen_dont_know(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import TptIndividual
        initial_count = TptIndividual.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Tpt",
            "last_name": "Candidate",
            "age": 40,
            "dob": "1986-01-01",
            "gender": "Male",
            "primary_phone": "9876543219",
            "address": "78 Health Way",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "tpt_undergone": "Yes",
            "tpt_regimen": "Don't know"
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TptIndividual.objects.count(), initial_count + 1)
        p = TptIndividual.objects.latest("created_at")
        self.assertEqual(p.tpt_regimen, "Don't know")

    def test_registration_tpt_regimen_dont_know_with_backtick(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import TptIndividual
        initial_count = TptIndividual.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Tpt",
            "last_name": "Backtick",
            "age": 42,
            "dob": "1984-01-01",
            "gender": "Male",
            "primary_phone": "9876543220",
            "address": "79 Health Way",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Fever"],
            "risk_factors": ["Diabetes"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "tpt_undergone": "Yes",
            "tpt_regimen": "Don`t know"
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TptIndividual.objects.count(), initial_count + 1)
        p = TptIndividual.objects.latest("created_at")
        self.assertEqual(p.tpt_regimen, "Don't know")

    def test_registration_form_occupation_others_and_tpt_dont_know_rendered(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn('<option value="Others">Others</option>', content)
        self.assertIn('id="occupationOtherContainer"', content)
        self.assertIn('Please specify *', content)
        self.assertIn('<option value="Don\'t know">Don\'t know</option>', content)

    def test_registration_form_no_key_population_risk_factors_checklist(self):
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:registration"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertNotIn("KEY POPULATION & RISK FACTORS (CHECK ALL THAT APPLY)", content)
        self.assertIn("Under which criteria was this participant eligible for an adult BCG vaccination campaign in the district", content)
        self.assertIn("bcg-elig-cb", content)

    def test_registration_with_only_bcg_eligibility_criteria(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Criteria",
            "last_name": "Only",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543233",
            "address": "456 Test Lane",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Asymptomatic"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"]
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertEqual(p.match_hrg, "Diabetes")
        self.assertTrue(p.diabetes)
        self.assertIn("Diabetes", p.risk_factors)
        self.assertIn("Self-reported diabetes during the BCG campaign period", p.bcg_eligibility_criteria)

    def test_registration_with_elderly_bcg_eligibility_criteria(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Elderly",
            "last_name": "Criteria",
            "age": 65,
            "dob": "1961-05-12",
            "gender": "Female",
            "primary_phone": "9876543234",
            "address": "789 Elder St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Homemaker",
            "socioeconomic_status": "BPL",
            "symptoms": ["Asymptomatic"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged ≥60 years"]
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertEqual(p.match_hrg, "Elderly (Age >= 60)")
        self.assertIn("Individuals aged 60 years or above", p.risk_factors)

    def test_registration_age_45_not_elderly(self):
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        initial_count = Participant.objects.count()

        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "Younger",
            "last_name": "Person",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876543235",
            "address": "123 Young Way",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Teaching professional",
            "socioeconomic_status": "APL",
            "symptoms": ["Asymptomatic"],
            "hiv_status": "Non Reactive / Negative",
            "height_cm": 170,
            "weight_kg": 45,
            "bmi": 15.57,
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals with BMI < 18 during the BCG campaign period"]
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Participant.objects.count(), initial_count + 1)
        p = Participant.objects.latest("created_at")
        self.assertTrue(p.eligible)
        self.assertEqual(p.match_hrg, "Malnourished (BMI < 18)")
        self.assertNotIn("Individuals aged 60 years or above", p.risk_factors)
        self.assertIn("Undernourished / Malnourished (BMI <18 kg/m2)", p.risk_factors)

    def test_classification_naat_rif_not_detected_is_control(self):
        """Verifies that 'MTB NOT DETECTED - RIF RESISTANCE NOT DETECTED' classifies as Control, not Case."""
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "RifNeg",
            "last_name": "Test",
            "age": 65,
            "dob": "1961-05-12",
            "gender": "Male",
            "primary_phone": "9876543201",
            "address": "456 Health St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Active",
            "public_phi": "Avadi PHC",
            "village": "Karani",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Farmer",
            "socioeconomic_status": "BPL",
            "symptoms": ["Asymptomatic"],
            "hiv_status": "Non Reactive / Negative",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "naat_status": "MTB Not Detected",
            "final_interpretation": "MTB NOT DETECTED - RIF RESISTANCE NOT DETECTED",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged 60 years or above"]
        })
        self.assertEqual(response.status_code, 302)
        p = Participant.objects.filter(first_name="RifNeg").latest("created_at")
        self.assertEqual(p.classification, "Control")
        self.assertIn("Normal CXR, Negative NAAT", p.classification_reason)

    def test_classification_cxr_suggestive_without_sputum_is_case(self):
        """Verifies that CXR Suggestive of TB classifies as Case even if sputum test has not been undergone."""
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "CxrSuggestive",
            "last_name": "Only",
            "age": 62,
            "dob": "1964-01-01",
            "gender": "Female",
            "primary_phone": "9876543202",
            "address": "789 Clinic Rd",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Home Maker",
            "socioeconomic_status": "BPL",
            "symptoms": ["Cough for more than 2 weeks"],
            "hiv_status": "Non Reactive / Negative",
            "undergone_testing": "No",
            "cxr_done": "Yes",
            "cxr_result": "Suggestive of TB",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged 60 years or above"]
        })
        self.assertEqual(response.status_code, 302)
        p = Participant.objects.filter(first_name="CxrSuggestive").latest("created_at")
        self.assertEqual(p.classification, "Case")
        self.assertIn("suggestive of tb", p.classification_reason.lower())

    def test_classification_eptb_symptoms_without_investigation_is_pending(self):
        """Verifies that candidates with active EPTB symptoms but no test done are Pending, not Control."""
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "EptbPresumptive",
            "last_name": "Candidate",
            "age": 62,
            "dob": "1964-01-01",
            "gender": "Male",
            "primary_phone": "9876543203",
            "address": "123 Hill St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "symptoms": ["Asymptomatic"],
            "eptb_q1a": "Yes",
            "hiv_status": "Non Reactive / Negative",
            "undergone_testing": "Yes",
            "naat_status": "MTB Not Detected",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged 60 years or above"]
        })
        self.assertEqual(response.status_code, 302)
        p = Participant.objects.filter(first_name="EptbPresumptive").latest("created_at")
        self.assertEqual(p.classification, "Pending")
        self.assertIn("EPTB", p.classification_reason)

    def test_adjudication_pending_shows_under_development_notice(self):
        """Verifies that Adjudication Pending renders Under Development and retired doctor_queue is unavailable."""
        self.client.login(username=self.username, password=self.password)
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()

        res_adj = self.client.get(reverse("questions:adjudication"))
        self.assertEqual(res_adj.status_code, 200)
        self.assertContains(res_adj, "Under Development")
        self.assertContains(res_adj, "Adjudication Pending is Under Development")
        self.assertEqual(self.client.get("/dashboard/doctor/").status_code, 404)

    def test_participants_list_shows_all_classifications_without_auto_filter(self):
        """Verifies that participants_list shows Case and Pending participants by default without auto-filtering."""
        self.client.login(username=self.username, password=self.password)
        from questions.models import Participant
        profile = self.user.profile
        profile.role = "Nodal Medical Officer"
        profile.save()
        p_case = Participant.objects.create(
            first_name="ConfirmedCase",
            last_name="Person",
            full_name="ConfirmedCase Person",
            age=40,
            gender="Male",
            contact_number="9876543205",
            address="11 Case Rd",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            study_id="ABCG-TN-TIR-2026-999902",
            classification="Case",
            created_by=self.user,
            date_enroll=timezone.localdate()
        )
        p_pending = Participant.objects.create(
            first_name="PendingCandidate",
            last_name="Person",
            full_name="PendingCandidate Person",
            age=40,
            gender="Female",
            contact_number="9876543206",
            address="12 Pending Rd",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            study_id="ABCG-TN-TIR-2026-999903",
            classification="Pending",
            created_by=self.user,
            date_enroll=timezone.localdate()
        )
        response = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn(p_case.study_id, html)
        self.assertIn(p_pending.study_id, html)
        self.assertNotIn("Participants Line List", html)
        self.assertNotIn("duplicate entries collapsed", html)


from questions.models import DailyOpdCount

class DailyOpdCountTestCase(TestCase):
    def setUp(self):
        self.username = "nurse_test"
        self.password = "pass123"
        self.nurse_user = User.objects.create_user(username=self.username, password=self.password)
        self.nurse_profile = self.nurse_user.profile
        self.nurse_profile.role = "Project Nurse"
        self.nurse_profile.state = "Tamil Nadu"
        self.nurse_profile.district = "Tiruvallur"
        self.nurse_profile.tb_unit = "Tiruvallur TU"
        self.nurse_profile.save()

        # Admin user for exports
        self.admin_user = User.objects.create_superuser(username="admin_test", password="adminpassword", email="admin@test.com")
        self.admin_profile = self.admin_user.profile
        self.admin_profile.role = "Super Admin"
        self.admin_profile.save()

    def test_opd_model_calculation(self):
        opd = DailyOpdCount.objects.create(
            tb_unit="Tiruvallur TU",
            facility="District Hospital",
            date=timezone.localdate(),
            breakdown={
                "18-24": {"male": 5, "female": 10, "other": 1},
                "25-34": {"male": 15, "female": 20, "other": 0},
                "35-44": {"male": 25, "female": 30, "other": 0},
                "45-54": {"male": 12, "female": 18, "other": 0},
                "55-64": {"male": 6, "female": 4, "other": 0},
                "65+": {"male": 8, "female": 7, "other": 0},
            },
            entered_by=self.nurse_user
        )
        self.assertEqual(opd.total_male, 71)
        self.assertEqual(opd.total_female, 89)
        self.assertEqual(opd.total_other, 1)
        self.assertEqual(opd.grand_total, 161)
        self.assertEqual(opd.breakdown["18-24"]["total"], 16)
        self.assertEqual(opd.breakdown["65+"]["total"], 15)

    def test_daily_opd_get_nurse_login_redirects_to_home(self):
        """Verifies that accessing retired daily-opd route gracefully redirects to home."""
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:daily_opd"))
        self.assertEqual(response.status_code, 301)
        self.assertRedirects(response, reverse("questions:home"), status_code=301)

    def test_nurse_home_does_not_show_opd_cards(self):
        """Verifies that OPD attendance entry and stats are removed from nurse home page."""
        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("questions:home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Today's OPD Count")
        self.assertNotContains(response, "Daily OPD Entry")

    def test_export_opd_redirects_to_data_export(self):
        """Verifies that accessing retired OPD export route redirects to data export."""
        self.client.login(username="admin_test", password="adminpassword")
        response = self.client.get(reverse("questions:export_opd_data") + "?format=excel")
        self.assertEqual(response.status_code, 301)
        self.assertRedirects(response, reverse("questions:data_export"), status_code=301)


class EPTBAsymptomaticTestCase(TestCase):
    def setUp(self):
        self.username = "eptb_nurse"
        self.password = "pass123"
        self.user = User.objects.create_user(username=self.username, password=self.password)
        self.profile = self.user.profile
        self.profile.role = "Project Nurse"
        self.profile.state = "Tamil Nadu"
        self.profile.district = "Tiruvallur"
        self.profile.tb_unit = "Tiruvallur TU"
        self.profile.save()

        self.admin_user = User.objects.create_superuser(
            username="eptb_admin", password="adminpassword", email="eptb_admin@test.com"
        )
        self.admin_profile = self.admin_user.profile
        self.admin_profile.role = "Super Admin"
        self.admin_profile.save()

    def test_registration_saves_eptb_asymptomatic(self):
        """Verifies selecting Asymptomatic in EPTB saves eptb_asymptomatic: Yes and all other symptoms as No."""
        self.client.login(username=self.username, password=self.password)
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "AsympEPTB",
            "last_name": "Tester",
            "age": 28,
            "dob": "1998-01-01",
            "gender": "Male",
            "primary_phone": "9876543111",
            "address": "456 Blue Road",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "facility": "Tiruvallur PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Single",
            "occupation": "Other",
            "socioeconomic_status": "APL",
            "symptoms": ["Asymptomatic"],
            "risk_factors": ["None"],
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged 60 years or above"],
            "eptb_asymptomatic": "Yes",
            "eptb_q1a": "No",
            "eptb_q2a": "No"
        })
        self.assertRedirects(response, reverse("questions:home"))
        p = Participant.objects.filter(first_name="AsympEPTB").latest("created_at")
        eptb = json.loads(p.eptb_details)
        self.assertEqual(eptb.get("eptb_asymptomatic"), "Yes")
        self.assertEqual(eptb.get("eptb_q1a"), "No")
        self.assertEqual(eptb.get("eptb_q2a"), "No")
        self.assertFalse(p.eptb_screened)

    def test_registration_eptb_asymptomatic_mutual_exclusion(self):
        """Verifies mutual exclusivity: selecting Asymptomatic forces all symptoms to No on the backend."""
        self.client.login(username=self.username, password=self.password)
        response = self.client.post(reverse("questions:registration"), data={
            "first_name": "MutExEPTB",
            "last_name": "Tester",
            "age": 35,
            "gender": "Female",
            "primary_phone": "9876543112",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "facility": "Tiruvallur PHC",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged 60 years or above"],
            "eptb_asymptomatic": "Yes",
            "eptb_q1a": "Yes",  # Contradictory symptom selection
            "eptb_q3a": "Yes",
            "eptb_investigation_lymph_node_tb_fnac_performed": "Yes"
        })
        self.assertRedirects(response, reverse("questions:home"))
        p = Participant.objects.filter(first_name="MutExEPTB").latest("created_at")
        eptb = json.loads(p.eptb_details)
        self.assertEqual(eptb.get("eptb_asymptomatic"), "Yes")
        self.assertEqual(eptb.get("eptb_q1a"), "No")
        self.assertEqual(eptb.get("eptb_q3a"), "No")
        self.assertNotIn("eptb_investigation_lymph_node_tb_fnac_performed", eptb)
        self.assertFalse(p.eptb_screened)

    def test_eptb_asymptomatic_excel_and_csv_export(self):
        """Verifies Excel and CSV exports include EPTB Symptoms column reflecting 'Asymptomatic'."""
        self.client.login(username="eptb_admin", password="adminpassword")
        p = Participant.objects.create(
            first_name="ExportAsymp",
            last_name="Test",
            study_id="EXP-ASYMP-01",
            age=32,
            gender="Female",
            date_enroll=timezone.localdate(),
            eptb_details=json.dumps({"eptb_asymptomatic": "Yes", "eptb_q1a": "No"})
        )
        
        # Test CSV export
        csv_response = self.client.get(reverse("questions:data_export") + "?format=csv")
        self.assertEqual(csv_response.status_code, 200)
        csv_content = csv_response.content.decode("utf-8")
        headers = csv_content.split("\n")[0]
        self.assertIn("EPTB Screened", headers)
        self.assertIn("EPTB Symptoms", headers)
        
        # Verify row content
        asymp_rows = [line for line in csv_content.split("\n") if "EXP-ASYMP-01" in line]
        self.assertTrue(len(asymp_rows) > 0)
        self.assertIn("Asymptomatic", asymp_rows[0])

        # Test Excel export
        excel_response = self.client.get(reverse("questions:data_export") + "?format=excel")
        self.assertEqual(excel_response.status_code, 200)
        import openpyxl
        import io
        wb = openpyxl.load_workbook(io.BytesIO(excel_response.content))
        ws = wb.active
        excel_headers = [cell.value for cell in ws[1]]
        self.assertIn("EPTB Screened", excel_headers)
        self.assertIn("EPTB Symptoms", excel_headers)
        
        symptoms_col_idx = excel_headers.index("EPTB Symptoms") + 1
        found_asymp = False
        for row in ws.iter_rows(min_row=2, values_only=False):
            if row[0].value == "EXP-ASYMP-01":
                self.assertEqual(row[symptoms_col_idx - 1].value, "Asymptomatic")
                found_asymp = True
                break
        self.assertTrue(found_asymp)

    def test_eptb_symptom_excel_and_csv_export(self):
        """Verifies Excel and CSV exports record selected symptom name when active symptom is chosen."""
        self.client.login(username="eptb_admin", password="adminpassword")
        p = Participant.objects.create(
            first_name="ExportSymp",
            last_name="Test",
            study_id="EXP-SYMP-02",
            age=40,
            gender="Male",
            date_enroll=timezone.localdate(),
            eptb_screened=True,
            eptb_details=json.dumps({"eptb_asymptomatic": "No", "eptb_q1a": "Yes"})
        )
        
        csv_response = self.client.get(reverse("questions:data_export") + "?format=csv")
        self.assertEqual(csv_response.status_code, 200)
        csv_content = csv_response.content.decode("utf-8")
        symp_rows = [line for line in csv_content.split("\n") if "EXP-SYMP-02" in line]
        self.assertTrue(len(symp_rows) > 0)
        self.assertIn("Swelling in neck/armpit/groin (Lymph Node)", symp_rows[0])

    def test_reopen_saved_record_eptb_asymptomatic(self):
        """Verifies reopening a saved record pre-populates eptb_asymptomatic correctly."""
        self.client.login(username=self.username, password=self.password)
        p = Participant.objects.create(
            first_name="ReopenAsymp",
            last_name="Test",
            study_id="REOPEN-ASYMP-01",
            age=25,
            gender="Female",
            date_enroll=timezone.localdate(),
            eptb_details=json.dumps({"eptb_asymptomatic": "Yes", "eptb_q1a": "No"})
        )
        response = self.client.get(reverse("questions:registration_edit", kwargs={"pk": p.pk}))
        self.assertEqual(response.status_code, 200)
        participant_json = response.context.get("participant_json")
        self.assertIsNotNone(participant_json)
        data = json.loads(participant_json)
        self.assertEqual(data.get("eptb_details", {}).get("eptb_asymptomatic"), "Yes")
        self.assertIn('id="eptb_asymptomatic"', response.content.decode("utf-8"))


class NoPtbTestingClearsNaatStatusTestCase(TestCase):
    """Regression test ensuring undergone_testing='No' clears stale naat_status and avoids false Control classification."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="naat_guard_nurse",
            email="naat_guard@example.com",
            password="password123",
        )
        profile = self.user.profile
        profile.role = "Project Nurse"
        profile.state = "Andhra Pradesh"
        profile.district = "Sri Potti Sriramulu Nellore"
        profile.tb_unit = "Nellore-1"
        profile.save()

    def test_undergone_testing_no_clears_stale_naat_status_and_classifies_pending(self):
        self.client.login(username="naat_guard_nurse", password="password123")
        response = self.client.post(
            reverse("questions:registration"),
            data={
                "first_name": "Jyothi",
                "last_name": "Test",
                "age": 80,
                "dob": "1946-01-01",
                "gender": "Male",
                "primary_phone": "7416759363",
                "address": "Test Address",
                "state": "Andhra Pradesh",
                "district": "Sri Potti Sriramulu Nellore",
                "tb_unit": "Nellore-1",
                "sector": "Public Sector",
                "case_finding_type": "Passive (Routine programme)",
                "public_phi": "ACSR Medical college",
                "village": "Village",
                "pincode": "524308",
                "demographic_area": "Rural",
                "marital_status": "Married",
                "occupation": "7. Other professional",
                "socioeconomic_status": "BPL (Below Poverty Line)",
                "risk_factors": ["Individuals aged 60 years or above"],
                "hiv_status": "Unknown",
                "eligible_bcg_campaign": "Yes",
                "bcg_eligibility_criteria": ["Was aged >=60 years during the BCG campaign period"],
                "consent": "Yes",
                "symptoms": ["Cough for more than 2 weeks"],
                "undergone_testing": "No",
                "cxr_done": "Yes",
                "cxr_result": "Normal",
                "naat_status": "MTB Not Detected",
                "eptb_asymptomatic": "Yes",
            },
        )
        self.assertRedirects(response, reverse("questions:home"))
        p = Participant.objects.latest("created_at")
        self.assertEqual(p.classification, "Pending")
        details = json.loads(p.ptb_test_details)
        self.assertEqual(details.get("undergone_testing"), "No")
        self.assertEqual(details.get("naat_status"), "")


class UnderageIneligibilityTestCase(TestCase):
    """Regression tests ensuring underage (age < 18 or age == 0) participants route to IneligibleIndividual without ID collision."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="age_guard_nurse",
            email="age_guard@example.com",
            password="password123",
        )
        profile = self.user.profile
        profile.role = "Project Nurse"
        profile.state = "Odisha"
        profile.district = "Cuttack"
        profile.tb_unit = "Urban_TU"
        profile.save()

    def test_underage_and_zero_age_route_to_ineligible_individual(self):
        from questions.models import IneligibleIndividual

        self.client.login(username="age_guard_nurse", password="password123")
        for test_age, phone in [(13, "9876500013"), (0, "9876500000")]:
            response = self.client.post(
                reverse("questions:registration"),
                data={
                    "first_name": "Minor",
                    "last_name": f"Age{test_age}",
                    "age": test_age,
                    "gender": "Female",
                    "primary_phone": phone,
                    "address": "Test Street",
                    "state": "Odisha",
                    "district": "Cuttack",
                    "tb_unit": "Urban_TU",
                    "sector": "Public Sector",
                    "public_phi": "SCB MCH",
                    "village": "Ward 1",
                    "pincode": "753007",
                    "demographic_area": "Urban",
                    "marital_status": "Single",
                    "occupation": "Student",
                    "socioeconomic_status": "APL",
                    "risk_factors": ["Undernourished / Malnourished (BMI <18 kg/m2)"],
                    "hiv_status": "Unknown",
                    "eligible_bcg_campaign": "Yes",
                    "bcg_eligibility_criteria": ["Individuals with BMI < 18 during the BCG campaign period"],
                    "consent": "Yes",
                    "cxr_done": "Yes",
                    "cxr_result": "Normal",
                    "undergone_testing": "Yes",
                    "test_reason": "Diagnosis of TB",
                    "test_type": "CBNAAT",
                    "result_availability": "Present",
                    "final_interpretation": "MTB Not Detected",
                },
            )
            self.assertRedirects(response, reverse("questions:home"))
            self.assertFalse(Participant.objects.filter(contact_number=phone).exists())
            inel = IneligibleIndividual.objects.get(contact_number=phone)
            self.assertFalse(inel.eligible)
            self.assertEqual(inel.classification, "Not Eligible")
            self.assertIn("age >= 18", inel.match_hrg)

    def test_reclassifying_participant_to_ineligible_avoids_screened_id_collision(self):
        from questions.models import IneligibleIndividual

        IneligibleIndividual.objects.create(
            study_id="SCREENED-6-59-93-000058",
            screening_id="SCREENED-6-59-93-000058",
            full_name="Existing Ineligible",
            age=25,
            gender="Male",
            date_enroll=timezone.localdate(),
            state="Odisha",
            district="Cuttack",
            tb_unit="Urban_TU",
            state_id=6,
            district_id=59,
            tbu_id=93,
            eligible=False,
            classification="Not Eligible",
        )
        p = Participant.objects.create(
            study_id="ABCG-6-59-93-000058",
            screening_id="SCREENED-6-59-93-000058",
            legacy_study_id="ABCG-OD-URB-2026-107133",
            first_name="Minor",
            last_name="Existing",
            full_name="Minor Existing",
            age=13,
            gender="Female",
            contact_number="9876511113",
            date_enroll=timezone.localdate(),
            state="Odisha",
            district="Cuttack",
            tb_unit="Urban_TU",
            state_id=6,
            district_id=59,
            tbu_id=93,
            eligible=True,
            classification="Control",
        )
        self.client.login(username="age_guard_nurse", password="password123")
        response = self.client.post(
            reverse("questions:registration_edit", kwargs={"pk": p.pk}),
            data={
                "first_name": "Minor",
                "last_name": "Existing",
                "age": 13,
                "gender": "Female",
                "primary_phone": "9876511113",
                "address": "Test Street",
                "state": "Odisha",
                "district": "Cuttack",
                "tb_unit": "Urban_TU",
                "sector": "Public Sector",
                "public_phi": "SCB MCH",
                "village": "Ward 1",
                "pincode": "753007",
                "demographic_area": "Urban",
                "marital_status": "Single",
                "occupation": "Student",
                "socioeconomic_status": "APL",
                "hiv_status": "Unknown",
                "eligible_bcg_campaign": "Yes",
                "bcg_eligibility_criteria": ["Individuals with BMI < 18 during the BCG campaign period"],
            },
        )
        self.assertRedirects(response, reverse("questions:home"))
        self.assertFalse(Participant.objects.filter(pk=p.pk).exists())
        moved = IneligibleIndividual.objects.get(contact_number="9876511113")
        self.assertNotEqual(moved.study_id, "SCREENED-6-59-93-000058")
        self.assertTrue(moved.study_id.startswith("SCREENED-6-59-93-"))
        self.assertEqual(moved.legacy_study_id, "ABCG-OD-URB-2026-107133")


class DobAgeConsistencyTestCase(TestCase):
    """Regression tests ensuring DOB is valid and consistent with Current Age."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="dob_guard_nurse",
            email="dob_guard@example.com",
            password="password123",
        )
        profile = self.user.profile
        profile.role = "Project Nurse"
        profile.state = "Odisha"
        profile.district = "Mayurbhanj"
        profile.tb_unit = "Baripada_DTC"
        profile.save()

    def _base_payload(self, **overrides):
        data = {
            "first_name": "Dob",
            "last_name": "Tester",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876540001",
            "address": "Test Address",
            "state": "Odisha",
            "district": "Mayurbhanj",
            "tb_unit": "Baripada_DTC",
            "sector": "Public Sector",
            "public_phi": "Baripada_DHH",
            "village": "Ward 1",
            "pincode": "757001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Farmer",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Current / Ex-Smoker"],
            "hiv_status": "Unknown",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported smoking during the BCG campaign period"],
            "consent": "Yes",
        }
        data.update(overrides)
        return data

    def test_rejects_future_dob_and_age_mismatch(self):
        self.client.login(username="dob_guard_nurse", password="password123")
        from datetime import timedelta

        future_dob = (timezone.localdate() + timedelta(days=5)).strftime("%Y-%m-%d")
        res_future = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(dob=future_dob),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_future.status_code, 400)
        self.assertFalse(Participant.objects.filter(contact_number="9876540001").exists())

        res_mismatch = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(age=64, dob="1970-11-12"),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_mismatch.status_code, 400)
        self.assertFalse(Participant.objects.filter(contact_number="9876540001").exists())

    def test_derives_age_from_valid_dob_when_age_omitted(self):
        self.client.login(username="dob_guard_nurse", password="password123")
        payload = self._base_payload(age="", dob="1981-01-01", primary_phone="9876540002")
        res = self.client.post(reverse("questions:registration"), data=payload)
        self.assertRedirects(res, reverse("questions:home"))
        p = Participant.objects.get(contact_number="9876540002")
        self.assertGreaterEqual(p.age, 44)
        self.assertLessEqual(p.age, 46)


class NaatStatusSynchronizationTestCase(TestCase):
    """Regression tests ensuring naat_status always stays synchronized with result_availability and final_interpretation."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="naat_sync_nurse",
            email="naat_sync@example.com",
            password="password123",
        )
        profile = self.user.profile
        profile.role = "Project Nurse"
        profile.state = "Andhra Pradesh"
        profile.district = "Sri Potti Sriramulu Nellore"
        profile.tb_unit = "Nellore-1"
        profile.save()

    def _base_payload(self, **overrides):
        data = {
            "first_name": "Naat",
            "last_name": "Tester",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876599001",
            "address": "Test Street",
            "state": "Andhra Pradesh",
            "district": "Sri Potti Sriramulu Nellore",
            "tb_unit": "Nellore-1",
            "sector": "Public Sector",
            "public_phi": "ACSR Medical college",
            "village": "Ward 1",
            "pincode": "524004",
            "demographic_area": "Urban",
            "marital_status": "Married",
            "occupation": "Farmer",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Current / Ex-Smoker"],
            "hiv_status": "Unknown",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported smoking during the BCG campaign period"],
            "consent": "Yes",
            "symptoms": ["Cough for more than 2 weeks"],
            "eptb_asymptomatic": "Yes",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
        }
        data.update(overrides)
        return data

    def test_absent_result_overrides_stale_naat_status_to_pending_referral(self):
        self.client.login(username="naat_sync_nurse", password="password123")
        res = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                primary_phone="9876599001",
                result_availability="Absent",
                naat_status="MTB Detected",
                final_interpretation="MTB Detected",
            ),
        )
        self.assertRedirects(res, reverse("questions:home"))
        p = Participant.objects.get(contact_number="9876599001")
        self.assertEqual(p.classification, "Pending")
        self.assertEqual(p.ptb_test_result, "Pending")
        details = json.loads(p.ptb_test_details)
        self.assertEqual(details.get("naat_status"), "Pending/Referral")
        self.assertEqual(details.get("final_interpretation"), "")

    def test_present_result_final_interpretation_overrides_contradictory_naat_status(self):
        self.client.login(username="naat_sync_nurse", password="password123")
        # Positive final_interpretation must override stale 'MTB Not Detected' in naat_status
        res_pos = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                primary_phone="9876599002",
                result_availability="Present",
                final_interpretation="MTB Detected",
                naat_status="MTB Not Detected",
            ),
        )
        self.assertRedirects(res_pos, reverse("questions:home"))
        p_pos = Participant.objects.get(contact_number="9876599002")
        self.assertEqual(p_pos.classification, "Case")
        self.assertEqual(p_pos.ptb_test_result, "MTB Detected")
        self.assertEqual(json.loads(p_pos.ptb_test_details).get("naat_status"), "MTB Detected")

        # Negative final_interpretation must override stale 'Rif Sensitive' in naat_status
        res_neg = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                primary_phone="9876599003",
                result_availability="Present",
                final_interpretation="MTB Not Detected",
                naat_status="Rif Sensitive",
            ),
        )
        self.assertRedirects(res_neg, reverse("questions:home"))
        p_neg = Participant.objects.get(contact_number="9876599003")
        self.assertEqual(p_neg.classification, "Control")
        self.assertEqual(p_neg.ptb_test_result, "MTB Not Detected")
        self.assertEqual(json.loads(p_neg.ptb_test_details).get("naat_status"), "MTB Not Detected")


class ControlPrerequisiteRulesTestCase(TestCase):
    """Regression tests ensuring Control requires Normal CXR, Negative NAAT, Negative/resolved EPTB, and TPT=No."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="ctrl_rule_nurse",
            email="ctrl_rule@example.com",
            password="password123",
        )
        profile = self.user.profile
        profile.role = "Project Nurse"
        profile.state = "Andhra Pradesh"
        profile.district = "Sri Potti Sriramulu Nellore"
        profile.tb_unit = "Nellore-1"
        profile.save()

    def _base_payload(self, **overrides):
        data = {
            "first_name": "Ctrl",
            "last_name": "Tester",
            "age": 45,
            "dob": "1981-05-12",
            "gender": "Male",
            "primary_phone": "9876588001",
            "address": "Test Street",
            "state": "Andhra Pradesh",
            "district": "Sri Potti Sriramulu Nellore",
            "tb_unit": "Nellore-1",
            "sector": "Public Sector",
            "public_phi": "ACSR Medical college",
            "village": "Ward 1",
            "pincode": "524004",
            "demographic_area": "Urban",
            "marital_status": "Married",
            "occupation": "Farmer",
            "socioeconomic_status": "BPL",
            "risk_factors": ["Current / Ex-Smoker"],
            "hiv_status": "Unknown",
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Self-reported smoking during the BCG campaign period"],
            "consent": "Yes",
            "symptoms": ["Cough for more than 2 weeks"],
            "eptb_asymptomatic": "Yes",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "undergone_testing": "Yes",
            "test_reason": "Diagnosis of TB",
            "test_type": "CBNAAT",
            "result_availability": "Present",
            "final_interpretation": "MTB Not Detected",
            "naat_status": "MTB Not Detected",
        }
        data.update(overrides)
        return data

    def test_negative_naat_without_cxr_stays_pending_not_control(self):
        self.client.login(username="ctrl_rule_nurse", password="password123")
        res = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                primary_phone="9876588001",
                cxr_done="No",
                cxr_result="",
            ),
        )
        self.assertRedirects(res, reverse("questions:home"))
        p = Participant.objects.get(contact_number="9876588001")
        self.assertEqual(p.classification, "Pending")
        self.assertIn("Chest X-Ray has not been performed", p.classification_reason)

    def test_normal_cxr_negative_naat_with_pending_eptb_q10_stays_pending(self):
        self.client.login(username="ctrl_rule_nurse", password="password123")
        res = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                primary_phone="9876588002",
                eptb_asymptomatic="No",
                eptb_q10="Yes",
            ),
        )
        self.assertRedirects(res, reverse("questions:home"))
        p = Participant.objects.get(contact_number="9876588002")
        self.assertEqual(p.classification, "Pending")
        self.assertIn("EPTB is pending", p.classification_reason)

    def test_tpt_undergone_yes_routes_to_tpt_individual_not_control(self):
        from questions.models import TptIndividual
        self.client.login(username="ctrl_rule_nurse", password="password123")
        res = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                primary_phone="9876588003",
                tpt_undergone="Yes",
            ),
        )
        self.assertRedirects(res, reverse("questions:home"))
        self.assertFalse(Participant.objects.filter(contact_number="9876588003").exists())
        tpt = TptIndividual.objects.get(contact_number="9876588003")
        self.assertEqual(tpt.classification, "Control")


class DashboardKpiConsistencyTestCase(TestCase):
    """Regression tests for deterministic KPI deduplication and consistency across Dashboard, Participants List, and Analytics."""

    def setUp(self):
        from django.contrib.auth.models import Group
        self.user = User.objects.create_user(
            username="kpi_admin",
            email="kpi_admin@example.com",
            password="password123",
        )
        profile = self.user.profile
        profile.role = "Super Admin"
        profile.save()
        grp, _ = Group.objects.get_or_create(name="Super Admin")
        self.user.groups.add(grp)

    def test_kpi_cards_and_state_performance_consistent_and_deterministic(self):
        from datetime import date
        from questions.models import TptIndividual, IneligibleIndividual
        from questions.views import compute_deduplicated_kpi_metrics

        # Duplicate person (Pending created first, Case created later) -> must deterministically count as Case once
        Participant.objects.create(
            study_id="ABCG-6-59-93-000001",
            first_name="Dup",
            last_name="Person",
            full_name="Dup Person",
            contact_number="9111111111",
            age=40,
            gender="Male",
            state="Odisha",
            district="Cuttack",
            tb_unit="Urban_TU",
            date_enroll=date(2026, 10, 1),
            eligible=True,
            classification="Pending",
        )
        Participant.objects.create(
            study_id="ABCG-6-59-93-000002",
            first_name="Dup",
            last_name="Person",
            full_name="Dup Person",
            contact_number="9111111111",
            age=40,
            gender="Male",
            state="Odisha",
            district="Cuttack",
            tb_unit="Urban_TU",
            date_enroll=date(2026, 10, 5),
            eligible=True,
            classification="Case",
        )
        # Excluded participant in Odisha -> must NOT inflate Eligible in State Performance
        Participant.objects.create(
            study_id="ABCG-6-59-93-000003",
            first_name="Excl",
            last_name="User",
            full_name="Excl User",
            contact_number="9222222222",
            age=45,
            gender="Female",
            state="Odisha",
            district="Cuttack",
            tb_unit="Urban_TU",
            date_enroll=date(2026, 10, 2),
            eligible=True,
            classification="Excluded",
        )
        # Duplicate TPT records for one person -> must deduplicate to 1 in total_tpt
        for idx, sid in enumerate(["ABCG-1-6-9-000001", "ABCG-1-6-9-000002"], 1):
            TptIndividual.objects.create(
                study_id=sid,
                first_name="Tpt",
                last_name="Dup",
                full_name="Tpt Dup",
                contact_number="9333333333",
                age=35,
                gender="Male",
                state="Andhra Pradesh",
                district="Sri Potti Sriramulu Nellore",
                tb_unit="Nellore-1",
                date_enroll=date(2026, 10, idx),
                eligible=True,
                classification="TPT",
                tpt_undergone="Yes",
            )
        IneligibleIndividual.objects.create(
            study_id="SCREENED-1-6-9-000001",
            first_name="Young",
            last_name="Person",
            full_name="Young Person",
            contact_number="9444444444",
            age=15,
            gender="Male",
            state="Andhra Pradesh",
            district="Sri Potti Sriramulu Nellore",
            tb_unit="Nellore-1",
            date_enroll=date(2026, 10, 3),
            eligible=False,
            classification="Not Eligible",
        )

        # Verify order-independent determinism
        fwd = compute_deduplicated_kpi_metrics(Participant.objects.order_by("id"), TptIndividual.objects.order_by("id"), IneligibleIndividual.objects.order_by("id"))
        rev = compute_deduplicated_kpi_metrics(Participant.objects.order_by("-id"), TptIndividual.objects.order_by("-id"), IneligibleIndividual.objects.order_by("-id"))
        self.assertEqual(fwd, rev)
        self.assertEqual(fwd["total_cases"], 1)
        self.assertEqual(fwd["total_pending"], 0)
        self.assertEqual(fwd["total_tpt"], 1)
        self.assertEqual(fwd["excluded_participants"], 1)
        self.assertEqual(fwd["ineligible_participants"], 1)
        self.assertEqual(fwd["eligible_participants"], 2)
        self.assertEqual(fwd["assessed_for_eligibility"], 4)

        self.client.login(username="kpi_admin", password="password123")

        # Dashboard Home + State Performance consistency
        res_dash = self.client.get(reverse("questions:dashboard_home"))
        self.assertEqual(res_dash.status_code, 200)
        od_row = next(r for r in res_dash.context["states_performance"] if r["state"] == "Odisha")
        self.assertEqual(od_row["screened_count"], 2)
        self.assertEqual(od_row["eligible_count"], 1)
        self.assertEqual(od_row["cases_count"], 1)
        self.assertEqual(od_row["pending_count"], "—")

        # Participants List deduplicated TPT + Pending card rendered
        res_plist = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(res_plist.status_code, 200)
        self.assertEqual(res_plist.context["metrics"]["tpt_count"], 1)
        self.assertEqual(res_plist.context["metrics"]["pending_count"], 0)

        # Analytics scoped and deduplicated per state
        res_ana = self.client.get(reverse("questions:analytics") + "?state=Odisha")
        self.assertEqual(res_ana.status_code, 200)
        self.assertEqual(res_ana.context["metrics"]["screened"], 2)
        self.assertEqual(res_ana.context["metrics"]["cases"], 1)


class GunturIdhGunturWestMappingTestCase(TestCase):
    """Regression tests verifying Guntur IDH maps to GunturWest (tbu_id=3), never Guntur DTC."""

    def test_lookup_and_facility_map_to_guntur_west(self):
        from questions.locations_data import lookup_jurisdiction_by_tbu, get_location_by_facility

        rec1 = lookup_jurisdiction_by_tbu("GunturWest", "Guntur", "Andhra Pradesh")
        rec2 = lookup_jurisdiction_by_tbu("Guntur West", "Guntur", "Andhra Pradesh")
        self.assertIsNotNone(rec1)
        self.assertEqual(rec1, rec2)
        self.assertEqual(rec1["tbu_id"], 3)
        self.assertEqual(rec1["tb_unit"], "GunturWest")
        self.assertEqual(
            get_location_by_facility("Guntur IDH"),
            ("Andhra Pradesh", "Guntur", "GunturWest"),
        )

    def test_guntur_idh_nurse_generates_gunturwest_tbu_and_study_id(self):
        user = User.objects.create_user(
            username="Guntur_IDH",
            email="guntur_idh@example.com",
            password="password123",
        )
        profile = user.profile
        profile.role = "Project Nurse"
        profile.state = "Andhra Pradesh"
        profile.district = "Guntur"
        profile.tb_unit = "GunturWest"
        profile.save()

        self.client.login(username="Guntur_IDH", password="password123")
        res = self.client.post(
            reverse("questions:registration"),
            data={
                "first_name": "Guntur",
                "last_name": "WestPatient",
                "age": 45,
                "dob": "1981-05-12",
                "gender": "Male",
                "primary_phone": "9876512345",
                "address": "IDH Road",
                "state": "Andhra Pradesh",
                "district": "Guntur",
                "tb_unit": "GunturWest",
                "sector": "Public Sector",
                "public_phi": "Guntur IDH",
                "village": "Ward 1",
                "pincode": "522001",
                "demographic_area": "Urban",
                "marital_status": "Married",
                "occupation": "Farmer",
                "socioeconomic_status": "BPL",
                "risk_factors": ["Current / Ex-Smoker"],
                "hiv_status": "Unknown",
                "eligible_bcg_campaign": "Yes",
                "bcg_eligibility_criteria": ["Self-reported smoking during the BCG campaign period"],
                "consent": "Yes",
                "symptoms": ["Cough for more than 2 weeks"],
                "eptb_asymptomatic": "Yes",
                "cxr_done": "Yes",
                "cxr_result": "Normal",
                "undergone_testing": "Yes",
                "test_reason": "Diagnosis of TB",
                "test_type": "CBNAAT",
                "result_availability": "Present",
                "final_interpretation": "MTB Not Detected",
                "naat_status": "MTB Not Detected",
            },
        )
        self.assertRedirects(res, reverse("questions:home"))
        p = Participant.objects.get(contact_number="9876512345")
        self.assertEqual(p.tb_unit, "GunturWest")
        self.assertEqual(p.tbu_id, 3)
        self.assertEqual(p.public_phi, "Guntur IDH")
        self.assertEqual(p.facility, "Guntur IDH")
        self.assertTrue(p.study_id.startswith("ABCG-1-3-3-"))


class AuditLogTabTestCase(TestCase):
    """Regression tests for the Dashboard Audit Logs tab (/rbac/audit-logs/)."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            username="audit_sa", password="password123", first_name="Super", last_name="Admin"
        )
        self.super_admin.profile.role = "Super Admin"
        self.super_admin.profile.full_name = "Dr. Sriram"
        self.super_admin.profile.state = "GLOBAL"
        self.super_admin.profile.save()

        self.admin = User.objects.create_user(username="audit_admin", password="password123")
        self.admin.profile.role = "Admin - Scientist"
        self.admin.profile.full_name = "Admin - Scientist User"
        self.admin.profile.state = "GLOBAL"
        self.admin.profile.save()

        self.nodal = User.objects.create_user(username="audit_nodal", password="password123")
        self.nodal.profile.role = "Technical Officer"
        self.nodal.profile.full_name = "Technical Officer"
        self.nodal.profile.state = "Andhra Pradesh"
        self.nodal.profile.district = "Guntur"
        self.nodal.profile.save()

        self.nurse = User.objects.create_user(username="audit_nurse", password="password123")
        self.nurse.profile.role = "Project Nurse"
        self.nurse.profile.state = "Tamil Nadu"
        self.nurse.profile.district = "Tiruvallur"
        self.nurse.profile.tb_unit = "Tiruvallur TU"
        self.nurse.profile.save()

    def test_audit_log_access_control(self):
        for u in (self.super_admin, self.admin, self.nodal):
            self.client.force_login(u)
            res = self.client.get(reverse("questions:rbac_audit_logs"))
            self.assertEqual(res.status_code, 200)
            self.assertTemplateUsed(res, "rbac/audit_logs.html")

        self.client.force_login(self.nurse)
        res = self.client.get(reverse("questions:rbac_audit_logs"))
        self.assertRedirects(res, reverse("questions:home"))

    def test_system_null_actor_and_ip_rendering(self):
        from questions.models import AuditLog

        AuditLog.objects.create(
            actor=None,
            action="Remediated Guntur IDH records to GunturWest.",
            target_user=self.nurse,
            ip_address=None,
        )
        self.client.force_login(self.super_admin)
        res = self.client.get(reverse("questions:rbac_audit_logs"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode()
        self.assertIn("System / Automated", html)
        self.assertIn("@system (Automated)", html)
        self.assertNotIn("@ (User)", html)
        self.assertNotIn("127.0.0.1", html)

    def test_audit_log_filters_telemetry_and_pagination(self):
        from questions.models import AuditLog

        AuditLog.objects.create(
            actor=self.super_admin,
            action="Created new user 'audit_nurse' with role 'Project Nurse'.",
            target_user=self.nurse,
            ip_address="14.139.190.210",
        )
        AuditLog.objects.create(
            actor=self.admin,
            action="Granted permission 'export_participant' to group 'Admin' programmatically.",
            ip_address="10.0.0.5",
        )
        AuditLog.objects.create(
            actor=self.admin,
            action="Clinical verification for study_id=ABCG-1: overridden classification from 'Pending' to 'Case'.",
            ip_address="10.0.0.6",
        )
        # Dual-match action should only be counted once in telemetry overrides
        AuditLog.objects.create(
            actor=self.admin,
            action="Updated user and Reconciled participant ABCG-2.",
            ip_address="10.0.0.7",
        )
        AuditLog.objects.create(
            actor=None,
            action="DEDUPLICATION_MERGE: Master 'ABCG-3' absorbed 1 duplicate entries",
            ip_address=None,
        )
        AuditLog.objects.create(
            actor=self.super_admin,
            action="Deleted user 'temp_user'.",
            ip_address="14.139.190.210",
        )

        self.client.force_login(self.super_admin)
        base_url = reverse("questions:rbac_audit_logs")

        res_all = self.client.get(base_url)
        telemetry = res_all.context["telemetry"]
        self.assertEqual(telemetry["total_logs"], 6)
        self.assertEqual(telemetry["role_changes"], 2)  # 'role' in creation + 'permission' in grant
        self.assertEqual(telemetry["overrides"], 2)  # 'overridden' + 'Updated & Reconciled' (not double-counted)

        # System role filter
        res_sys = self.client.get(base_url, {"role": "SYSTEM"})
        self.assertEqual(res_sys.context["logs"].paginator.count, 1)
        self.assertContains(res_sys, "DEDUPLICATION_MERGE")

        # Event type filters
        res_override = self.client.get(base_url, {"event_type": "OVERRIDE"})
        self.assertEqual(res_override.context["logs"].paginator.count, 2)
        self.assertContains(res_override, "overridden classification")

        res_rem = self.client.get(base_url, {"event_type": "REMEDIATION"})
        self.assertEqual(res_rem.context["logs"].paginator.count, 1)

        res_del = self.client.get(base_url, {"event_type": "DELETION"})
        self.assertEqual(res_del.context["logs"].paginator.count, 1)

        # Search by IP address
        res_ip = self.client.get(base_url, {"q": "14.139.190.210"})
        self.assertEqual(res_ip.context["logs"].paginator.count, 2)

        # Pagination with special chars in q encodes cleanly and preserves active sidebar page
        for i in range(16):
            AuditLog.objects.create(actor=self.super_admin, action=f"Bulk & test entry #{i}")
        res_page2 = self.client.get(base_url, {"q": "Bulk & test", "page": "2"})
        self.assertEqual(res_page2.status_code, 200)
        self.assertEqual(res_page2.context["logs"].number, 2)
        self.assertIn("Bulk%20%26%20test", res_page2.content.decode())

    def test_login_and_logout_create_audit_logs(self):
        from questions.models import AuditLog

        # POST login via home view
        self.client.post(reverse("questions:home"), {"username": "audit_sa", "password": "password123"})
        self.assertTrue(AuditLog.objects.filter(actor=self.super_admin, action__icontains="logged in").exists())

        # Logout view
        self.client.get(reverse("questions:logout"))
        self.assertTrue(AuditLog.objects.filter(actor=self.super_admin, action__icontains="logged out").exists())

        # LOGIN filter on audit logs page finds both events and failed login
        self.client.post(reverse("questions:home"), {"username": "bad_actor", "password": "wrongpassword"})
        self.assertTrue(AuditLog.objects.filter(actor__isnull=True, action__icontains="Failed login attempt for username 'bad_actor'").exists())

        self.client.force_login(self.super_admin)
        res_login = self.client.get(reverse("questions:rbac_audit_logs"), {"event_type": "LOGIN"})
        self.assertEqual(res_login.context["logs"].paginator.count, 3)

    def test_audit_log_scoping_date_filter_export_and_non_inflated_overrides(self):
        from django.utils import timezone
        from questions.models import AuditLog

        # Routine user update should NOT count as Clinical/Data Override
        AuditLog.objects.create(actor=self.super_admin, action="Updated user 'audit_nurse' jurisdiction.")
        AuditLog.objects.create(actor=self.nodal, action="Updated participant ABCG-GNT-1: classification 'Control'.")
        other_user = User.objects.create_user(username="other_tn_user", password="password123")
        other_user.profile.role = "Project Nurse"
        other_user.profile.state = "Tamil Nadu"
        other_user.profile.district = "Tiruvallur"
        other_user.profile.save()
        AuditLog.objects.create(actor=other_user, action="User 'other_tn_user' logged in.")

        # 1. Super Admin sees global logs, and routine user edit is not counted in overrides
        self.client.force_login(self.super_admin)
        today_str = timezone.localdate().isoformat()
        res_global = self.client.get(
            reverse("questions:rbac_audit_logs"),
            {"date_from": today_str, "date_to": today_str, "per_page": "25"},
        )
        self.assertEqual(res_global.status_code, 200)
        self.assertEqual(res_global.context["telemetry"]["total_logs"], 3)
        self.assertEqual(res_global.context["telemetry"]["overrides"], 1)
        self.assertEqual(res_global.context["per_page"], 25)

        # 2. Technical Officer only sees logs within their own State & District (Guntur, Andhra Pradesh)
        self.client.force_login(self.nodal)
        res_scoped = self.client.get(reverse("questions:rbac_audit_logs"))
        self.assertEqual(res_scoped.status_code, 200)
        self.assertEqual(res_scoped.context["telemetry"]["total_logs"], 1)
        self.assertContains(res_scoped, "ABCG-GNT-1")
        self.assertNotContains(res_scoped, "other_tn_user")

        # 3. Export CSV creates an audit entry and downloads cleanly
        self.client.force_login(self.super_admin)
        res_csv = self.client.get(reverse("questions:rbac_audit_logs"), {"export": "csv"})
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn("text/csv", res_csv["Content-Type"])
        self.assertTrue(AuditLog.objects.filter(action__icontains="Exported CSV audit log report").exists())


class SideMenuParticipantsLayoutTestCase(TestCase):
    """Regression tests for the side menu on Participant Table and Participant Details pages."""

    def setUp(self):
        from questions.models import Participant

        self.admin = User.objects.create_user(username="sidemenu_sa", password="password123")
        self.admin.profile.role = "Super Admin"
        self.admin.profile.state = "GLOBAL"
        self.admin.profile.save()

        self.doctor = User.objects.create_user(username="sidemenu_doc", password="password123")
        self.doctor.profile.role = "Nodal Medical Officer"
        self.doctor.profile.state = "Tamil Nadu"
        self.doctor.profile.district = "Tiruvallur"
        self.doctor.profile.tb_unit = "Tiruvallur TU"
        self.doctor.profile.save()

        self.participant = Participant.objects.create(
            study_id="ABCG-7-69-105-009901",
            full_name="Side Menu Patient",
            age=40,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Pending",
            eligible=True,
        )

    def test_participant_table_side_menu_layout_and_active_item(self):
        self.client.force_login(self.admin)
        res = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode()
        self.assertEqual(res.context["page"], "participants")
        self.assertIn(">Participants</h1>", html)
        self.assertNotIn("Participants Line List", html)
        self.assertNotIn("duplicate entries collapsed", html)
        self.assertNotIn("Export Excel", html)
        self.assertNotIn("Export CSV", html)
        self.assertIn("min-h-0 overflow-hidden", html)
        self.assertIn("flex-1 min-w-0", html)
        self.assertIn("margin-left: auto !important;", html)
        # Zero-count badges should not render spurious red '0' pills
        self.assertNotIn('<span class="ms-auto sidebar-badge">0</span>', html)

    def test_participant_detail_side_menu_layout_active_state_and_mobile_drawer(self):
        detail_url = reverse("questions:participant_detail", args=[self.participant.study_id])

        for user in (self.admin, self.doctor):
            self.client.force_login(user)
            res = self.client.get(detail_url)
            self.assertEqual(res.status_code, 200)
            html = res.content.decode()
            self.assertEqual(res.context["page"], "participants")
            self.assertIn("top: 60px", html)
            self.assertIn("height: calc(100vh - 60px)", html)
            self.assertIn("flex-shrink-0 d-none d-lg-block", html)
            self.assertIn("background-color: #0f2942; z-index: 100;", html)
            self.assertIn("min-width: 0", html)
            # Footer must stay inside <main> so the flex sidebar stretches to page bottom
            self.assertLess(html.index("<footer"), html.index("</main>"))
            self.assertIn('id="mobileSidebarOffcanvas"', html)
            self.assertIn('id="sidebarOffcanvasToggleBtn"', html)
            # Non-nurse Back to Participants points directly to participants_list without auto-applied filter
            self.assertIn(f'href="{reverse("questions:participants_list")}"', html)
            self.assertNotIn("?classification=Pending", html)

    def test_main_dashboard_cards_and_tailwind_tokens(self):
        self.client.force_login(self.admin)
        res = self.client.get(reverse("questions:dashboard_home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode()
        self.assertNotIn("Screening &amp; Eligibility Overview", html)
        self.assertNotIn("Enrolled Cohorts &amp; Verification", html)
        self.assertNotIn("Deduplicated unique individuals", html)
        self.assertNotIn("Confirmed cohorts, pending review &amp; 1:4 matches", html)
        self.assertIn("lg:grid-cols-3", html)
        self.assertIn("min-h-[128px]", html)
        self.assertIn("text-base sm:text-lg font-bold", html)
        self.assertIn("text-4xl font-normal tabular-nums text-black", html)
        self.assertNotIn("font-black tabular-nums", html)
        self.assertNotIn("border-l-4", html)
        self.assertNotIn("7-Day Registration Trend", html)
        self.assertNotIn("trendsChart", html)
        self.assertNotIn("Total Enrolled", html)
        self.assertNotIn("All individuals screened for study eligibility", html)
        self.assertIn("Pending for Classification", html)
        self.assertIn("Study Matches", html)
        self.assertIn("State-Wise Study Summary", html)
        self.assertNotIn("Study metrics across participating states and regional sites", html)
        self.assertNotIn(">Screened<", html)
        self.assertNotIn(">Enrolled<", html)
        self.assertIn("Nikshay IDs Filled", html)
        self.assertIn(reverse("questions:participants_list") + "?nikshay_filled=Yes", html)
        self.assertIn("'success-emphasis': '#15803d'", html)
        self.assertIn("warning: {", html)
        self.assertIn(".size-4\\.5", html)
        self.assertIn(reverse("questions:participants_list") + "?eligibility=Eligible", html)
        self.assertNotIn(reverse("questions:participants_list") + "?classification=Case", html)
        self.assertNotIn(reverse("questions:participants_list") + "?classification=Control", html)
        self.assertNotIn(reverse("questions:participants_list") + "?classification=Pending", html)
        self.assertNotIn("min-h-24 bg-muted/30", html)

    def test_nikshay_id_filled_metric_and_filter(self):
        from questions.models import Participant, TptIndividual, IneligibleIndividual

        # self.participant has blank nikshay_id -> should NOT count
        Participant.objects.create(
            study_id="ABCG-7-69-105-009902",
            full_name="Valid Nikshay P",
            age=35,
            gender="Female",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            nikshay_id="NIK12345",
            classification="Case",
            eligible=True,
        )
        # Duplicate entry with same nikshay_id -> deduplicates to 1
        Participant.objects.create(
            study_id="ABCG-7-69-105-009903",
            full_name="Valid Nikshay P Dup",
            age=35,
            gender="Female",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            nikshay_id="NIK12345",
            classification="Case",
            eligible=True,
        )
        # Placeholder value -> should NOT count
        TptIndividual.objects.create(
            study_id="TPT-7-69-105-009904",
            full_name="Placeholder Nikshay",
            age=28,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            nikshay_id="NA",
        )
        IneligibleIndividual.objects.create(
            study_id="SCR-7-69-105-009905",
            full_name="Ineligible Valid Nikshay",
            age=22,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            nikshay_id="359667506",
            eligible=False,
        )

        self.client.force_login(self.admin)
        dash_res = self.client.get(reverse("questions:dashboard_home"))
        self.assertEqual(dash_res.status_code, 200)
        self.assertEqual(dash_res.context["metrics"]["nikshay_id_filled"], 2)

        list_res = self.client.get(reverse("questions:participants_list"), {"nikshay_filled": "Yes"})
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.context["total_count"], 2)
        self.assertEqual(list_res.context["filters"]["nikshay_filled"], "Yes")

    def test_state_wise_summary_deduplicates_districts_and_tb_units_case_insensitively(self):
        from questions.context_processors import clear_location_cache
        from questions.models import Participant

        Participant.objects.create(
            study_id="ABCG-1-5-1-009910",
            full_name="AP Case Variant 1",
            age=42,
            gender="Male",
            date_enroll="2026-12-03",
            state="Andhra Pradesh",
            district="Guntur",
            tb_unit="Mangalagiri",
            classification="Case",
            eligible=True,
        )
        Participant.objects.create(
            study_id="ABCG-1-5-1-009911",
            full_name="AP Case Variant 2",
            age=38,
            gender="Female",
            date_enroll="2026-12-03",
            state="Andhra Pradesh",
            district="Sri Potti Sriramulu Nellore",
            tb_unit="Nellore-1",
            classification="Control",
            eligible=True,
        )
        Participant.objects.create(
            study_id="ABCG-4-1-1-009912",
            full_name="MP Case Variant",
            age=45,
            gender="Male",
            date_enroll="2026-12-03",
            state="Madhya Pradesh",
            district="Ashoknagar",
            tb_unit="Mungaoli",
            classification="Case",
            eligible=True,
        )
        clear_location_cache()

        self.client.force_login(self.admin)
        res = self.client.get(reverse("questions:dashboard_home"))
        self.assertEqual(res.status_code, 200)
        by_state = {row["state"]: row for row in res.context["states_performance"]}

        self.assertEqual((by_state["Andhra Pradesh"]["districts_count"], by_state["Andhra Pradesh"]["tb_units_count"]), (10, 14))
        self.assertEqual((by_state["Madhya Pradesh"]["districts_count"], by_state["Madhya Pradesh"]["tb_units_count"]), (22, 40))
        self.assertEqual((by_state["Haryana"]["districts_count"], by_state["Haryana"]["tb_units_count"]), (10, 19))
        self.assertEqual((by_state["Himachal Pradesh"]["districts_count"], by_state["Himachal Pradesh"]["tb_units_count"]), (5, 7))
        self.assertEqual((by_state["Maharashtra"]["districts_count"], by_state["Maharashtra"]["tb_units_count"]), (10, 11))
        self.assertEqual((by_state["Odisha"]["districts_count"], by_state["Odisha"]["tb_units_count"]), (8, 9))
        self.assertEqual((by_state["Tamil Nadu"]["districts_count"], by_state["Tamil Nadu"]["tb_units_count"]), (4, 5))
        self.assertEqual(by_state["Andhra Pradesh"]["status"], "Active")
        self.assertEqual(by_state["Haryana"]["status"], "Not Started")


class Step3AndStep4RegressionTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="reg_nurse", password="password123")
        profile = self.user.profile
        profile.role = "Project Nurse"
        profile.state = "Tamil Nadu"
        profile.district = "Tiruvallur"
        profile.tb_unit = "Tiruvallur TU"
        profile.save()
        self.client.force_login(self.user)

    def test_marital_status_includes_widow_option(self):
        from questions.models import Option, Question

        q = Question.objects.get(code="marital_status")
        names = list(Option.objects.filter(question=q, is_active=True).values_list("name", flat=True))
        self.assertIn("Widow", names)

        res = self.client.get(reverse("questions:registration"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, '<option value="Widow">Widow</option>')

    def test_age_criteria_not_prechecked_on_edit_without_saved_age_criterion(self):
        from questions.models import Participant

        p = Participant.objects.create(
            study_id="ABCG-29-1-1-009991",
            full_name="Senior Without Age Criterion",
            first_name="Senior",
            last_name="Test",
            age=65,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            eligible=True,
            eligible_bcg_campaign=True,
            bcg_eligibility_criteria="Self-reported diabetes during the BCG campaign period",
            risk_factors="Diabetes",
            classification="Pending",
        )
        res = self.client.get(reverse("questions:registration_edit", kwargs={"pk": p.pk}))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        age_cb_line = next(line for line in html.splitlines() if 'id="bcg_elig_age"' in line)
        self.assertNotIn(" checked", age_cb_line)
        self.assertNotIn("bcgAge.checked = true;", html)

    def test_unselecting_close_contact_clears_tpt_on_backend_and_ui(self):
        from questions.models import Participant, TptIndividual

        res_get = self.client.get(reverse("questions:registration"))
        self.assertEqual(res_get.status_code, 200)
        html = res_get.content.decode("utf-8")
        self.assertIn("const isContactSelected = Boolean(contactCb && contactCb.checked);", html)
        self.assertNotIn("|| hasSavedTpt", html)

        payload = {
            "first_name": "Contact",
            "last_name": "Unchecked",
            "age": "45",
            "dob": "1981-01-01",
            "gender": "Female",
            "primary_phone": "9876599911",
            "address": "123 Main St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Active (ACF campaign)",
            "public_phi": "Avadi PHC",
            "village": "Karani Village",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Widow",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "has_bcg_eligibility_criteria_form": "true",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "consent": "Yes",
            "tpt_undergone": "Yes",
            "tpt_history": "Past",
            "tpt_risk_factor": "Contact of household",
            "tpt_regimen": "3HP – 3 months weekly Isoniazid + Rifapentine",
            "symptoms": ["Asymptomatic"],
            "bcg_status": "No",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "cxr_done": "No",
            "undergone_testing": "No",
            "eptb_asymptomatic": "Yes",
            "sample_availability": "Absent",
            "result_availability": "Absent",
        }
        res_post = self.client.post(reverse("questions:registration"), data=payload)
        self.assertRedirects(res_post, reverse("questions:home"))
        self.assertFalse(TptIndividual.objects.filter(contact_number="9876599911").exists())
        saved = Participant.objects.filter(contact_number="9876599911").first()
        self.assertIsNotNone(saved)
        self.assertEqual(saved.marital_status, "Widow")
        self.assertEqual(saved.tpt_undergone, "No")
        self.assertIsNone(saved.tpt_history)
        self.assertIsNone(saved.tpt_risk_factor)

    def test_government_id_precedes_first_name_in_step2(self):
        res = self.client.get(reverse("questions:registration"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        gov_pos = html.find('id="hasGovernmentId"')
        gov_name_pos = html.find('id="governmentIdNameContainer"')
        first_name_pos = html.find('id="firstName"')
        self.assertGreater(gov_pos, -1)
        self.assertGreater(gov_name_pos, gov_pos)
        self.assertGreater(first_name_pos, gov_name_pos)

    def test_pending_participant_direct_navigation_and_update_buttons(self):
        from questions.models import Participant

        pending_p = Participant.objects.create(
            study_id="ABCG-29-1-1-009992",
            full_name="Pending Case Nav",
            first_name="Pending",
            last_name="Nav",
            age=40,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            contact_number="9876599922",
            eligible=True,
            eligible_bcg_campaign=True,
            bcg_eligibility_criteria="Self-reported diabetes during the BCG campaign period",
            risk_factors="Diabetes",
            classification="Pending",
            classification_reason="NAAT (MCTB) is pending; Chest X-Ray has not been performed.",
            created_by=self.user,
        )
        control_p = Participant.objects.create(
            study_id="ABCG-29-1-1-009993",
            full_name="Control Done Nav",
            first_name="Control",
            last_name="Nav",
            age=41,
            gender="Female",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            contact_number="9876599933",
            eligible=True,
            eligible_bcg_campaign=True,
            bcg_eligibility_criteria="Self-reported diabetes during the BCG campaign period",
            risk_factors="Diabetes",
            classification="Control",
            created_by=self.user,
        )

        # Home, Search, and Detail show Update Pending Investigation only for Pending
        res_home = self.client.get(reverse("questions:home"))
        self.assertContains(res_home, f"/registration/edit/{pending_p.id}/?cohort=participant&step=7")
        self.assertNotContains(res_home, f"/registration/edit/{control_p.id}/?cohort=participant&step=7")

        res_search = self.client.get(reverse("questions:search"))
        self.assertContains(res_search, "Update Pending Investigation")
        self.assertContains(res_search, f"/registration/edit/{pending_p.id}/?cohort=participant&step=7")

        res_detail = self.client.get(reverse("questions:participant_detail", kwargs={"study_id": pending_p.study_id}))
        self.assertContains(res_detail, "Update Pending Investigation")

        # Edit page defaults to step 7 for Pending, supports ?step= override, renders tablet pills & quickSaveBtn
        res_edit_default = self.client.get(reverse("questions:registration_edit", kwargs={"pk": pending_p.pk}))
        self.assertEqual(res_edit_default.context["initial_step"], 7)
        self.assertContains(res_edit_default, "const initialWizardStep = 7;")
        self.assertContains(res_edit_default, 'id="tabletStepPills"')
        self.assertContains(res_edit_default, 'id="pendingInvestigationBanner"')
        self.assertContains(res_edit_default, 'id="quickSaveBtn"')

        res_edit_override = self.client.get(reverse("questions:registration_edit", kwargs={"pk": pending_p.pk}) + "?step=3")
        self.assertEqual(res_edit_override.context["initial_step"], 3)

        res_control_edit = self.client.get(reverse("questions:registration_edit", kwargs={"pk": control_p.pk}))
        self.assertEqual(res_control_edit.context["initial_step"], 1)

        # Admin/Doctor participants list also shows Update Pending Investigation only for Pending
        admin_user = User.objects.create_user(username="reg_admin_nav", password="password123")
        admin_profile = admin_user.profile
        admin_profile.role = "Admin - Scientist"
        admin_profile.save()
        self.client.force_login(admin_user)
        res_admin_list = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(res_admin_list.status_code, 200)
        self.assertContains(res_admin_list, f"/registration/edit/{pending_p.id}/?cohort=participant&step=7")
        self.assertNotContains(res_admin_list, f"/registration/edit/{control_p.id}/?cohort=participant&step=7")

        # Submitting Step 7 Update Investigation POST reclassifies Pending -> Control cleanly
        self.client.force_login(self.user)
        update_payload = {
            "cohort": "participant",
            "first_name": "Pending",
            "last_name": "Nav",
            "age": "40",
            "gender": "Male",
            "primary_phone": "9876599922",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "public_phi": "Avadi PHC",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "has_bcg_eligibility_criteria_form": "true",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "consent": "Yes",
            "tpt_undergone": "No",
            "symptoms": ["Asymptomatic"],
            "bcg_status": "No",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "undergone_testing": "Yes",
            "sample_availability": "Present",
            "result_availability": "Present",
            "final_interpretation": "MCTB Negative",
            "eptb_asymptomatic": "Yes",
        }
        res_update_post = self.client.post(
            reverse("questions:registration_edit", kwargs={"pk": pending_p.pk}) + "?cohort=participant&step=7",
            data=update_payload,
        )
        self.assertEqual(res_update_post.status_code, 302)
        pending_p.refresh_from_db()
        self.assertEqual(pending_p.classification, "Control")

    def test_sputum_collection_detail_options(self):
        res = self.client.get(reverse("questions:registration"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        for opt in ["Early Morning", "Spot", "Unknown"]:
            self.assertIn(f'<option value="{opt}">{opt}</option>', html)
        self.assertNotIn('<option value="Supervised">', html)
        self.assertNotIn('<option value="Unsupervised">', html)

    def test_tpt_cohort_shows_case_control_pending_excluded_and_step7_nav(self):
        from questions.models import Participant, TptIndividual
        from questions.views import compute_deduplicated_kpi_metrics

        t_case = TptIndividual.objects.create(
            study_id="ABCG-29-1-1-009801",
            full_name="TPT Case One",
            first_name="TPT",
            last_name="Case",
            age=44,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            contact_number="9876598001",
            eligible=True,
            tpt_undergone="Yes",
            classification="Case",
            created_by=self.user,
        )
        t_ctrl = TptIndividual.objects.create(
            study_id="ABCG-29-1-1-009802",
            full_name="TPT Ctrl Two",
            first_name="TPT",
            last_name="Ctrl",
            age=45,
            gender="Female",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            contact_number="9876598002",
            eligible=True,
            tpt_undergone="Yes",
            classification="Control",
            created_by=self.user,
        )
        t_pend = TptIndividual.objects.create(
            study_id="ABCG-29-1-1-009803",
            full_name="TPT Pending Three",
            first_name="TPT",
            last_name="Pend",
            age=46,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            contact_number="9876598003",
            eligible=True,
            tpt_undergone="Yes",
            classification="Pending",
            created_by=self.user,
        )
        t_excl = TptIndividual.objects.create(
            study_id="ABCG-29-1-1-009804",
            full_name="TPT Excluded Four",
            first_name="TPT",
            last_name="Excl",
            age=47,
            gender="Female",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            contact_number="9876598004",
            eligible=True,
            tpt_undergone="Yes",
            classification="Excluded",
            created_by=self.user,
        )

        # KPI totals include TPT Case/Control/Pending/Excluded alongside Primary
        metrics = compute_deduplicated_kpi_metrics(Participant.objects.none(), TptIndividual.objects.all(), [])
        self.assertEqual(metrics["total_cases"], 1)
        self.assertEqual(metrics["total_controls"], 1)
        self.assertEqual(metrics["total_pending"], 1)
        self.assertEqual(metrics["excluded_participants"], 1)
        self.assertEqual(metrics["total_tpt"], 4)

        # Nurse Home & Search show TPT Cohort badge and Update Pending Investigation with ?cohort=tpt&step=7
        res_home = self.client.get(reverse("questions:home"))
        self.assertEqual(res_home.status_code, 200)
        self.assertContains(res_home, "TPT Cohort")
        self.assertContains(res_home, f"/registration/edit/{t_pend.id}/?cohort=tpt&step=7")

        for cls_type, target in [("Case", t_case), ("Control", t_ctrl), ("Pending", t_pend)]:
            res_s = self.client.get(reverse("questions:search"), {"type": cls_type})
            self.assertEqual(res_s.status_code, 200)
            self.assertContains(res_s, target.study_id)
            self.assertContains(res_s, "TPT Cohort")

        # Admin participants list & dashboard include TPT Case/Control/Pending/Excluded
        admin_u = User.objects.create_user(username="tpt_kpi_admin", password="password123")
        admin_u.profile.role = "Admin - Scientist"
        admin_u.profile.save()
        self.client.force_login(admin_u)
        res_list = self.client.get(reverse("questions:participants_list"), {"classification": "Pending"})
        self.assertEqual(res_list.status_code, 200)
        list_html = res_list.content.decode("utf-8")
        list_tbody = list_html[list_html.index("<tbody"):list_html.index("</tbody>")]
        self.assertIn(t_pend.study_id, list_tbody)
        self.assertIn(f"/registration/edit/{t_pend.id}/?cohort=tpt&step=7", list_tbody)
        self.assertNotIn("TPT Cohort", list_tbody)

        res_dash = self.client.get(reverse("questions:dashboard_home"))
        self.assertEqual(res_dash.status_code, 200)
        self.assertGreaterEqual(res_dash.context["metrics"]["total_cases"], 1)
        self.assertGreaterEqual(res_dash.context["metrics"]["total_controls"], 1)
        self.assertGreaterEqual(res_dash.context["metrics"]["total_pending"], 1)
        self.assertGreaterEqual(res_dash.context["metrics"]["excluded_participants"], 1)

        # Both Admin and Nurse participant detail pages show TPT Cohort badge for TPT individuals
        res_admin_detail = self.client.get(reverse("questions:participant_detail", kwargs={"study_id": t_case.study_id}))
        self.assertEqual(res_admin_detail.status_code, 200)
        self.assertContains(res_admin_detail, "Confirmed Case")
        self.assertContains(res_admin_detail, "TPT Cohort")

        self.client.force_login(self.user)
        res_nurse_detail = self.client.get(reverse("questions:participant_detail", kwargs={"study_id": t_pend.study_id}))
        self.assertEqual(res_nurse_detail.status_code, 200)
        self.assertContains(res_nurse_detail, "TPT Cohort")
        self.assertContains(res_nurse_detail, f"/registration/edit/{t_pend.id}/?cohort=tpt&step=7")

    def test_step8_vaccine_registry_recommendations_and_manual_fallback(self):
        from questions.models import BcgVaccination, Participant

        BcgVaccination.objects.create(
            beneficiary_id="25484156502108",
            first_name="Reena",
            last_name="Podh",
            beneficiary_gender="Female",
            ben_gender="2",
            age=35,
            ben_mobile_number="8658823126",
            dob="01-Jan-1989",
            vaccination_status="1",
            pincode="766100",
            facility_id="10565",
            site_id="790441",
            date_created="2024-07-25T00:00:00.000Z",
        )
        BcgVaccination.objects.create(
            beneficiary_id="25484156509999",
            first_name="Reena",
            last_name="Devi",
            beneficiary_gender="Female",
            ben_gender="2",
            age=31,
            ben_mobile_number="8658823126",
            dob="10-May-1993",
            vaccination_status="0",
            pincode="766101",
            facility_id="10566",
            site_id="790442",
        )

        # Ranked response returns ONLY vaccinated matches (excludes Registered - Not Vaccinated)
        res = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "mobile": "8658823126",
                "first_name": "Reena",
                "last_name": "Podh",
                "dob": "1989-01-01",
                "pincode": "766100",
                "gender": "Female",
                "age": "35",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["exists"])
        self.assertEqual(data["total_matches"], 1)
        self.assertEqual(data["matches"][0]["beneficiary_id"], "25484156502108")
        self.assertTrue(data["matches"][0]["is_vaccinated"])
        self.assertEqual(data["matches"][0]["registry_status"], "Vaccinated")
        self.assertGreaterEqual(data["matches"][0]["score"], 80)
        self.assertIn("Exact DOB", data["matches"][0]["matched_on"])

        # Step 8 search block is always visible, removes Beneficiary ID input, keeps DOB/Address search + manual option
        res_reg = self.client.get(reverse("questions:registration"))
        self.assertEqual(res_reg.status_code, 200)
        html = res_reg.content.decode("utf-8")
        self.assertIn('<div class="col-md-12" id="bcgSearchSection">', html)
        self.assertNotIn('id="bcgSearchId"', html)
        self.assertIn('id="bcgSearchDob"', html)
        self.assertIn('id="bcgSearchAddress"', html)
        self.assertNotIn('Registered - Not Vaccinated', html)
        self.assertIn('<option value="Unknown"', html)
        self.assertIn('id="bcgSearchLastName"', html)
        self.assertIn('id="bcgSearchPincode"', html)
        self.assertIn('id="bcgManualEntryBtn"', html)
        self.assertIn('id="bcgRecommendationsList"', html)
        self.assertIn('Click to View', html)
        self.assertIn('Select &amp; Link Record', html)

        # Submitting bcg_status="Unknown" works cleanly
        post_unknown = {
            "first_name": "Unsure",
            "last_name": "Bcg",
            "age": "45",
            "gender": "Male",
            "primary_phone": "9876598099",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "public_phi": "Avadi PHC",
            "marital_status": "Married",
            "occupation": "Other",
            "socioeconomic_status": "BPL",
            "hiv_status": "Non Reactive / Negative",
            "eligible_bcg_campaign": "Yes",
            "has_bcg_eligibility_criteria_form": "true",
            "bcg_eligibility_criteria": ["Self-reported diabetes during the BCG campaign period"],
            "consent": "Yes",
            "tpt_undergone": "No",
            "symptoms": ["Asymptomatic"],
            "bcg_status": "Unknown",
            "bcg_scar": "No",
            "bcg_has_record": "No",
            "cxr_done": "Yes",
            "cxr_result": "Normal",
            "undergone_testing": "Yes",
            "sample_availability": "Present",
            "result_availability": "Present",
            "final_interpretation": "MCTB Negative",
            "eptb_asymptomatic": "Yes",
        }
        res_post = self.client.post(reverse("questions:registration"), data=post_unknown)
        self.assertEqual(res_post.status_code, 302)
        saved = Participant.objects.get(contact_number="9876598099")
        self.assertEqual(saved.bcg_status, "Unknown")

    def test_unified_navbar_across_all_roles(self):
        # 1. Project Nurse (includes/navbar.html via layouts/base.html)
        self.user.first_name = "Sister Kavitha"
        self.user.save()
        for url in (
            reverse("questions:home"),
            reverse("questions:registration"),
            reverse("questions:search"),
            reverse("questions:pending_sync"),
        ):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200)
            html = res.content.decode("utf-8")
            nav_start = html.index('<nav class="navbar app-navbar')
            nav_end = html.index("</nav>", nav_start) + len("</nav>")
            nav_html = html[nav_start:nav_end]
            self.assertIn("Adult BCG VE Study", nav_html)
            self.assertIn("Pending Sync", nav_html)
            self.assertIn("Tiruvallur TU", nav_html)
            self.assertIn("Logout", nav_html)
            self.assertNotIn("Sister Kavitha", nav_html)
            self.assertNotIn("animate-bounce", nav_html)
            self.assertNotIn("animate-pulse", nav_html)
            self.assertNotIn("Welcome, @", nav_html)
            self.assertNotIn('id="navbar-state-filter"', nav_html)

        # 2. Admin / Super Admin / Doctor / Nodal Officer across dashboard & layouts/base.html pages
        from questions.models import Participant

        sample_p = Participant.objects.create(
            study_id="ABCG-7-69-105-009988",
            full_name="Navbar Role Check",
            age=41,
            gender="Male",
            date_enroll="2026-12-03",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Pending",
            eligible=True,
        )
        detail_url = reverse("questions:participant_detail", args=[sample_p.study_id])

        for idx, (role, state) in enumerate([
            ("Super Admin", "GLOBAL"),
            ("Admin - Scientist", "GLOBAL"),
            ("Nodal Medical Officer", "Tamil Nadu"),
            ("Technical Officer", "Tamil Nadu"),
        ]):
            u = User.objects.create_user(username=f"nav_role_{idx}", first_name="Role", last_name=role.split()[0], password="password123")
            u.profile.role = role
            u.profile.state = state
            if state != "GLOBAL":
                u.profile.district = "Tiruvallur"
                u.profile.tb_unit = "Tiruvallur TU"
            u.profile.save()
            self.client.force_login(u)

            dash_res = self.client.get(reverse("questions:dashboard_home"))
            self.assertEqual(dash_res.status_code, 200)
            dash_html = dash_res.content.decode("utf-8")
            hdr_start = dash_html.index("<header ")
            hdr_end = dash_html.index("</header>", hdr_start) + len("</header>")
            hdr_html = dash_html[hdr_start:hdr_end]
            self.assertIn("Adult BCG VE Study", hdr_html)
            self.assertIn('id="header-state-filter"', hdr_html)
            self.assertIn('id="header-sync-btn"', hdr_html)
            self.assertIn('onclick="toggleMobileSidebar()"', hdr_html)
            self.assertIn(role, hdr_html)
            self.assertNotIn("animate-pulse", hdr_html)
            self.assertNotIn("animate-bounce", hdr_html)
            self.assertNotIn("Welcome, @", hdr_html)

            nav_urls = [detail_url]
            if role == "Super Admin":
                nav_urls.append(reverse("questions:registration"))
            elif role == "Technical Officer":
                nav_urls = [reverse("questions:nodal_dashboard")]

            for nav_url in nav_urls:
                layout_res = self.client.get(nav_url)
                self.assertEqual(layout_res.status_code, 200, f"{role} failed on {nav_url}")
                layout_html = layout_res.content.decode("utf-8")
                reg_nav_start = layout_html.index('<nav class="navbar app-navbar')
                reg_nav_end = layout_html.index("</nav>", reg_nav_start) + len("</nav>")
                reg_nav_html = layout_html[reg_nav_start:reg_nav_end]
                self.assertIn('id="navbar-state-filter"', reg_nav_html)
                self.assertIn('id="navbar-sync-btn"', reg_nav_html)
                self.assertIn('href="/dashboard/"', reg_nav_html)
                self.assertIn(role, reg_nav_html)
                self.assertNotIn("animate-bounce", reg_nav_html)
                self.assertNotIn("Welcome, @", reg_nav_html)

    def test_login_page_renders_background_photo(self):
        self.client.logout()
        res = self.client.get(reverse("questions:home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("login-hero-shell", html)
        self.assertIn("questions/img/login-bg.jpg", html)
        self.assertIn('id="togglePasswordBtn"', html)
        self.assertIn('id="togglePasswordIcon"', html)

    def test_participant_line_list_cleanup_and_bcg_unknown_bugfix(self):
        import datetime
        from questions.models import Participant

        admin_u = User.objects.create_user(username="plist_admin", password="password123")
        admin_u.profile.role = "Super Admin"
        admin_u.profile.state = "GLOBAL"
        admin_u.profile.save()

        Participant.objects.create(
            study_id="ABCG-7-69-105-008811",
            full_name="Unknown BCG Person",
            age=44,
            gender="Male",
            date_enroll=datetime.date(2026, 12, 12),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Control",
            eligible=True,
            bcg_status="Unknown",
        )
        Participant.objects.create(
            study_id="ABCG-7-69-105-008812",
            full_name="Vaccinated Person",
            age=38,
            gender="Female",
            date_enroll=datetime.date(2026, 12, 10),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Control",
            eligible=True,
            bcg_status="Yes (Verified)",
        )

        self.client.force_login(admin_u)
        res = self.client.get(reverse("questions:participants_list"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertNotIn("Master Registry", html)
        self.assertNotIn("Comprehensive clinical roster", html)
        self.assertNotIn("Data Preservation Active", html)
        self.assertNotIn("ID: ABCG-7-69-105-008811", html)
        # Compact 6-column table headers only (Study ID, Participant, Location, Classification, Enrolled, Action)
        self.assertIn(">Location</th>", html)
        self.assertIn(">Action</th>", html)
        self.assertNotIn(">BCG Status</th>", html)
        tbody_html = html[html.index("<tbody"):html.index("</tbody>")]
        self.assertIn("Tamil Nadu, Tiruvallur", tbody_html)
        self.assertNotIn("Tiruvallur TU", tbody_html)
        self.assertNotIn("44 yrs", tbody_html)
        self.assertNotIn("shield-check", tbody_html)
        self.assertNotIn("Yes (Verified)", tbody_html)

        # Newest date_enroll (2026-12-12) sorts before 2026-12-10
        self.assertLess(html.index("ABCG-7-69-105-008811"), html.index("ABCG-7-69-105-008812"))

        # BCG Status filter has been removed from participant filters
        self.assertNotIn('name="bcg_status"', html)
        res_unk = self.client.get(reverse("questions:participants_list"), {"bcg_status": "Unknown"})
        self.assertEqual(res_unk.status_code, 200)
        unk_html = res_unk.content.decode("utf-8")
        self.assertIn("ABCG-7-69-105-008811", unk_html)
        self.assertIn("ABCG-7-69-105-008812", unk_html)

        # Results-per-page selector supports 25/50/75/100 and guards invalid values
        for opt in (25, 50, 75, 100):
            res_pp = self.client.get(reverse("questions:participants_list"), {"per_page": opt})
            self.assertEqual(res_pp.status_code, 200)
            self.assertEqual(res_pp.context["per_page"], opt)
            self.assertEqual(res_pp.context["paginator"].per_page, opt)
            self.assertContains(res_pp, f'<option value="{opt}" selected>{opt}</option>')
        res_bad_pp = self.client.get(reverse("questions:participants_list"), {"per_page": "999"})
        self.assertEqual(res_bad_pp.context["per_page"], 25)

    def test_sidebar_excludes_redundant_classification_cases_controls(self):
        from questions.rbac_config import get_sidebar_items_for_role

        for role in ("Super Admin", "Admin - Scientist", "Technical Officer", "Nodal Medical Officer"):
            keys = [item["key"] for item in get_sidebar_items_for_role(role)]
            self.assertIn("participants", keys)
            self.assertNotIn("classification", keys)
            self.assertNotIn("cases", keys)
            self.assertNotIn("controls", keys)

        for idx, role in enumerate(("Super Admin", "Admin - Scientist", "Technical Officer", "Nodal Medical Officer")):
            u = User.objects.create_user(username=f"sb_clean_{idx}", password="password123")
            u.profile.role = role
            if role in ("Super Admin", "Admin - Scientist"):
                u.profile.state = "GLOBAL"
            else:
                u.profile.state = "Tamil Nadu"
                u.profile.district = "Tiruvallur"
                u.profile.tb_unit = "Tiruvallur TU"
            u.profile.save()
            self.client.force_login(u)

            res = self.client.get(reverse("questions:dashboard_home"))
            self.assertEqual(res.status_code, 200)
            html = res.content.decode("utf-8")
            aside_start = html.index("<aside ")
            aside_end = html.index("</aside>", aside_start) + len("</aside>")
            aside_html = html[aside_start:aside_end]
            self.assertIn("/dashboard/participants/", aside_html)
            self.assertNotIn("/dashboard/classification/", aside_html)
            self.assertNotIn("/dashboard/cases/", aside_html)
            self.assertNotIn("/dashboard/controls/", aside_html)
            self.assertNotIn("Registered Cases", aside_html)
            self.assertNotIn("Enrolled Controls", aside_html)

    def test_tbwin_cockroach_provider_selection_union_query_and_fallback(self):
        from unittest.mock import MagicMock, patch
        from django.test import override_settings
        from questions.services.vaccine_registry import (
            LocalBcgRegistryProvider,
            TbWinPostgresProvider,
            get_registry_provider,
            search_vaccine_registry,
        )

        # 1. Defaults to LocalBcgRegistryProvider when VACCINE_REGISTRY_BACKEND='local'
        with override_settings(VACCINE_REGISTRY_BACKEND="local", TBWIN_DATABASE_URL=""):
            self.assertIsInstance(get_registry_provider(), LocalBcgRegistryProvider)

        # 2. Switches cleanly to TbWinPostgresProvider when TBWIN_DATABASE_URL is configured
        with override_settings(
            VACCINE_REGISTRY_BACKEND="tbwin",
            TBWIN_DATABASE_URL="postgresql://user:pass@host.cockroachlabs.cloud:26257/tbwin?sslmode=require",
        ):
            self.assertIsInstance(get_registry_provider(), TbWinPostgresProvider)

            mock_cursor = MagicMock()
            mock_cursor.description = [
                ("beneficiary_id",), ("beneficiary_reference_id",), ("first_name",), ("last_name",),
                ("beneficiary_gender",), ("ben_gender",), ("age",), ("ben_mobile_number",),
                ("dob",), ("date",), ("registration_mode",), ("vaccination_status",),
                ("beneficiary_type_name",), ("pincode",), ("address",), ("facility_id",),
                ("site_id",), ("approved_by",), ("date_created",), ("v_is_vaccinated",),
                ("v_date",), ("v_batch",), ("v_material",), ("facility_name",),
            ]
            mock_cursor.fetchall.return_value = [
                (
                    "0cad99d9-1", "25484156502108", "Reena", "Podh",
                    "Female", "2", "35", "8658823126",
                    "01-Jan-1989", "2024-07-25", "Online", "0",
                    "High Risk", "766100", "Odisha", "10565",
                    "790441", "MO", "2024-07-25", "true",
                    "2024-07-25T00:00:00.000Z", "B-01", "Adult Bacillus Calmette Guerin (BCG)", "Agatti PHC",
                ),
            ]
            mock_conn = MagicMock()
            mock_conn.closed = 0
            mock_conn.cursor.return_value = mock_cursor

            with patch("psycopg2.connect", return_value=mock_conn) as mock_connect:
                # Reset TLS cache to ensure fresh connect call
                TbWinPostgresProvider._tls.conn = None
                res = search_vaccine_registry(
                    {"mobile": "8658823126", "first_name": "Reena", "last_name": "Podh", "pincode": "766100"}
                )
                mock_connect.assert_called_once()
                sql_executed = mock_cursor.execute.call_args[0][0]
                self.assertIn("UNION ALL", sql_executed)
                self.assertIn("v.is_vaccinated", sql_executed)
                self.assertTrue(res["exists"])
                self.assertTrue(res["is_vaccinated"])
                self.assertEqual(res["registry_status"], "Vaccinated")
                self.assertEqual(res["facility"], "Agatti PHC")
                self.assertEqual(res["vaccination_date"], "2024-07-25")

            # 3. Auto-downgrades verify-full -> require when no root.crt exists locally (e.g. Vercel)
            with override_settings(
                VACCINE_REGISTRY_BACKEND="tbwin",
                TBWIN_DATABASE_URL="postgresql://abcg:pw@host.cockroachlabs.cloud:26257/defaultdb?sslmode=verify-full",
            ):
                TbWinPostgresProvider._tls.conn = None
                with patch("pathlib.Path.is_file", return_value=False), patch("psycopg2.connect", return_value=mock_conn) as mock_vf:
                    search_vaccine_registry({"mobile": "8658823126"})
                    passed_dsn = mock_vf.call_args[0][0]
                    self.assertIn("sslmode=require", passed_dsn)
                    self.assertNotIn("verify-full", passed_dsn)

            # 4. Graceful fallback JSON (no 500) if CockroachDB connection fails
            TbWinPostgresProvider._tls.conn = None
            with patch("psycopg2.connect", side_effect=RuntimeError("CockroachDB offline")):
                err_res = search_vaccine_registry({"mobile": "8658823126"})
                self.assertFalse(err_res["exists"])
                self.assertIn("temporarily unavailable", err_res["error"].lower())

            # 5. Multi-combination SQL branches cover secondary phones, contact person phone, DOB, previous address/pincode & filter non-vaccinated
            TbWinPostgresProvider._tls.conn = None
            mock_cursor.fetchall.return_value = [
                (
                    "0cad99d9-1", "25484156502108", "Reena", "Podh",
                    "Female", "2", "35", "8658823126",
                    "01-Jan-1989", "2024-07-25", "Online", "0",
                    "High Risk", "766100", "Kongapattu Village", "10565",
                    "790441", "MO", "2024-07-25", "true",
                    "2024-07-25T00:00:00.000Z", "B-01", "Adult BCG", "Agatti PHC",
                ),
                (
                    "0cad99d9-2", "25484156509999", "Reena", "Devi",
                    "Female", "2", "31", "8658823126",
                    "10-May-1993", "2024-07-25", "Online", "0",
                    "High Risk", "766100", "Kongapattu Village", "10565",
                    "790441", "MO", "2024-07-25", "false",
                    "", "", "", "",
                ),
            ]
            with patch("psycopg2.connect", return_value=mock_conn):
                multi_res = search_vaccine_registry({
                    "mobile": "9999900001",
                    "secondary_phones": "8658823126",
                    "contact_person_phone": "9888877777",
                    "first_name": "Reena",
                    "last_name": "Podh",
                    "dob": "1989-01-01",
                    "pincode": "602001",
                    "previous_pincode": "766100",
                    "previous_address": "Kongapattu Village",
                })
                multi_sql = mock_cursor.execute.call_args[0][0]
                self.assertIn("ben_yob IN", multi_sql)
                self.assertIn("LOWER(address) LIKE", multi_sql)
                self.assertEqual(multi_res["total_matches"], 1)
                self.assertEqual(multi_res["matches"][0]["beneficiary_reference_id"], "25484156502108")
                self.assertIn("Secondary / Previous Mobile", multi_res["matches"][0]["matched_on"])
                self.assertIn("Previous Pincode", multi_res["matches"][0]["matched_on"])
                self.assertIn("Previous Address", multi_res["matches"][0]["matched_on"])

    def test_verify_beneficiary_all_combinations_without_id(self):
        from questions.models import BcgVaccination

        BcgVaccination.objects.create(
            beneficiary_id="TBW-PREV-001",
            first_name="Karthik",
            last_name="Subramanian",
            beneficiary_gender="Male",
            ben_gender="1",
            age=42,
            ben_mobile_number="9840011223",
            dob="15-Aug-1984",
            vaccination_status="1",
            pincode="602001",
            address="12 Pillayar Koil Street, Periakuppam",
        )

        # Match via Secondary/Previous phone + Previous Address + DOB (without beneficiary_id or primary phone)
        res_prev = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "mobile": "9000011111",
                "secondary_phones": "9840011223",
                "first_name": "Karthik",
                "dob": "1984-08-15",
                "previous_address": "Periakuppam, Pillayar Koil",
            },
        )
        self.assertEqual(res_prev.status_code, 200)
        d_prev = res_prev.json()
        self.assertTrue(d_prev["exists"])
        self.assertEqual(d_prev["matches"][0]["beneficiary_id"], "TBW-PREV-001")
        self.assertIn("Secondary / Previous Mobile", d_prev["matches"][0]["matched_on"])
        self.assertIn("Exact DOB", d_prev["matches"][0]["matched_on"])
        self.assertIn("Previous Address", d_prev["matches"][0]["matched_on"])

        # Match via Contact Person Phone + Last Name + Current Address
        res_cp = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "contact_person_phone": "9840011223",
                "last_name": "Subramanian",
                "address": "Periakuppam",
            },
        )
        self.assertEqual(res_cp.status_code, 200)
        d_cp = res_cp.json()
        self.assertTrue(d_cp["exists"])
        self.assertIn("Contact Person Mobile", d_cp["matches"][0]["matched_on"])
        self.assertIn("Current Address", d_cp["matches"][0]["matched_on"])
        self.assertFalse(d_cp["matches"][0]["phone_differs"])

        # Practical Case 3: Completely different phone & different pincode, matched on phonetic Name + Exact DOB + Gender
        BcgVaccination.objects.create(
            beneficiary_id="TBW-DIFF-PHONE-01",
            first_name="Kavitha",
            last_name="Sundaram",
            beneficiary_gender="Female",
            ben_gender="2",
            age=38,
            ben_mobile_number="9444099887",
            dob="12-Apr-1988",
            vaccination_status="1",
            pincode="600045",
            address="Anna Nagar, Chennai",
        )
        res_diff = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "mobile": "9111122222",
                "first_name": "Kavita",
                "last_name": "Ramesh",
                "dob": "1988-04-12",
                "gender": "Female",
                "pincode": "602001",
            },
        )
        self.assertEqual(res_diff.status_code, 200)
        d_diff = res_diff.json()
        self.assertTrue(d_diff["exists"])
        self.assertEqual(d_diff["matches"][0]["beneficiary_id"], "TBW-DIFF-PHONE-01")
        self.assertTrue(d_diff["matches"][0]["phone_differs"])
        self.assertIn("First Name (Similar)", d_diff["matches"][0]["matched_on"])
        self.assertIn("Exact DOB", d_diff["matches"][0]["matched_on"])

        # Practical Case 4: Swapped First & Last Name with different phone + Birth Year
        res_swapped = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "mobile": "9111122222",
                "first_name": "Sundaram",
                "last_name": "Kavitha",
                "dob": "1988-04-12",
                "gender": "Female",
            },
        )
        self.assertEqual(res_swapped.status_code, 200)
        d_swap = res_swapped.json()
        self.assertTrue(d_swap["exists"])
        self.assertEqual(d_swap["matches"][0]["beneficiary_id"], "TBW-DIFF-PHONE-01")
        self.assertIn("Name (Swapped Order)", d_swap["matches"][0]["matched_on"])

        # Practical Case 5: Combined full name inside first_name matches split First + Last in TB-WIN
        res_combined = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "mobile": "9111122222",
                "first_name": "Kavitha Sundaram",
                "age": "38",
                "gender": "Female",
            },
        )
        self.assertEqual(res_combined.status_code, 200)
        d_comb = res_combined.json()
        self.assertTrue(d_comb["exists"])
        self.assertEqual(d_comb["matches"][0]["beneficiary_id"], "TBW-DIFF-PHONE-01")
        self.assertIn("Full Name Tokens", d_comb["matches"][0]["matched_on"])

        # Negative guard: stranger with only Pincode + Gender and different Name/Phone/DOB is rejected
        res_noise = self.client.get(
            reverse("questions:verify_beneficiary"),
            {
                "mobile": "9111122222",
                "first_name": "Zoya",
                "last_name": "Khan",
                "dob": "1970-01-01",
                "pincode": "600045",
                "gender": "Female",
            },
        )
        self.assertEqual(res_noise.status_code, 200)
        self.assertFalse(res_noise.json()["exists"])

    def test_user_management_redesign_security_and_password_reset(self):
        import json

        sa = User.objects.create_user(username="um_super", password="password123")
        sa.profile.role = "Super Admin"
        sa.profile.state = "GLOBAL"
        sa.profile.save()

        adm = User.objects.create_user(username="um_admin", password="password123")
        adm.profile.role = "Admin - Scientist"
        adm.profile.state = "Tamil Nadu"
        adm.profile.save()

        # 1. Super Admin loads redesigned UI with active sidebar key ('user_management')
        self.client.force_login(sa)
        res_get = self.client.get(reverse("questions:rbac_users"))
        self.assertEqual(res_get.status_code, 200)
        self.assertEqual(res_get.context["page"], "user_management")
        html = res_get.content.decode("utf-8")
        self.assertNotIn("Create New Project Nurse Profile", html)
        self.assertIn("Create New User", html)
        self.assertIn("modalNewPassword", html)
        self.assertIn("um-role-pill", html)
        self.assertIn("Admin - Scientist", html)
        self.assertIn("Technical Officer", html)
        self.assertIn("Nodal Medical Officer", html)
        self.assertIn("Project Nurse", html)

        # 2. Password length validation (<8 chars rejected)
        res_short = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "username": "nurse_new1",
                "password": "123",
                "full_name": "Nurse One",
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Poonamallee TU",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_short.status_code, 400)

        # 3. Valid user creation syncs full_name into first_name/last_name for navbar
        res_create = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "username": "nurse_new1",
                "password": "StrongPass123",
                "full_name": "Anitha Devi",
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Poonamallee TU",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_create.status_code, 200)
        created = User.objects.get(username="nurse_new1")
        self.assertEqual(created.get_full_name(), "Anitha Devi")
        self.assertEqual(created.profile.full_name, "Anitha Devi")

        # 4. Edit updates full_name + resets password when provided
        res_edit = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "user_id": created.pk,
                "full_name": "Anitha Kumari",
                "new_password": "ResetPass456",
                "role": "Nodal Medical Officer",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Poonamallee TU",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_edit.status_code, 200)
        created.refresh_from_db()
        self.assertEqual(created.get_full_name(), "Anitha Kumari")
        self.assertEqual(created.profile.role, "Nodal Medical Officer")
        self.assertTrue(created.check_password("ResetPass456"))

        # 5. Search covers tb_unit & state too
        res_q = self.client.get(reverse("questions:rbac_users"), {"q": "Poonamallee TU"})
        self.assertEqual(res_q.status_code, 200)
        self.assertContains(res_q, "Anitha Kumari")

        # 6. Admin cannot escalate to Super Admin or edit/delete Super Admin or self-deactivate
        self.client.force_login(adm)
        res_esc = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "username": "bad_sa",
                "password": "StrongPass123",
                "full_name": "Fake SA",
                "role": "Super Admin",
                "state": "GLOBAL",
                "district": "ALL DISTRICTS",
                "tb_unit": "ALL TB UNITS",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_esc.status_code, 403)

        res_edit_sa = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "user_id": sa.pk,
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Tiruvallur TU",
                "is_active": False,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_edit_sa.status_code, 403)

        res_self_deact = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "user_id": adm.pk,
                "role": "Admin - Scientist",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Tiruvallur TU",
                "is_active": False,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_self_deact.status_code, 400)

    def test_rbac_management_matrix_enforcement_and_reset(self):
        import json
        from questions.models import RolePermission, Participant, AuditLog

        sa = User.objects.create_user(username="rbac_sa", password="password123")
        sa.profile.role = "Super Admin"
        sa.profile.state = "GLOBAL"
        sa.profile.save()

        scientist = User.objects.create_user(username="rbac_scientist", password="password123")
        scientist.profile.role = "Admin - Scientist"
        scientist.profile.state = "GLOBAL"
        scientist.profile.save()

        nmo = User.objects.create_user(username="rbac_nmo", password="password123")
        nmo.profile.role = "Nodal Medical Officer"
        nmo.profile.state = "Tamil Nadu"
        nmo.profile.district = "Tiruvallur"
        nmo.profile.save()

        p = Participant.objects.create(
            study_id="ABCG-7-69-105-007701",
            full_name="RBAC Test Patient",
            age=45,
            gender="Male",
            date_enroll="2026-12-16",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Pending",
            eligible=True,
        )

        # 1. Super Admin sees redesigned matrix with rbac_matrix active page and no legacy Groups/Doctor labels
        self.client.force_login(sa)
        res_roles = self.client.get(reverse("questions:rbac_roles"))
        self.assertEqual(res_roles.status_code, 200)
        self.assertEqual(res_roles.context["page"], "rbac_matrix")
        html = res_roles.content.decode("utf-8")
        self.assertNotIn("Diagnostic Review (Doctor)", html)
        self.assertNotIn("Groups Management", html)
        self.assertIn("Clinical Review &amp; Adjudication", html)
        self.assertIn("Data Export &amp; Analytical Datasets", html)

        # Deprecated /rbac/groups/ redirects cleanly to /rbac/roles/
        res_grp = self.client.get(reverse("questions:rbac_groups"))
        self.assertEqual(res_grp.status_code, 301)

        # Cannot disable Super Admin permissions
        res_sa_lock = self.client.post(
            reverse("questions:rbac_roles"),
            data=json.dumps({
                "role": "Super Admin",
                "module": "Data Export",
                "action": "Export",
                "allowed": False,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_sa_lock.status_code, 400)

        # 2. Toggling ONE permission (Data Export -> Export OFF for Admin - Scientist) enforces on view
        #    while leaving unrelated default permissions (Audit Logs View) intact
        res_toggle = self.client.post(
            reverse("questions:rbac_roles"),
            data=json.dumps({
                "role": "Admin - Scientist",
                "module": "Data Export",
                "action": "Export",
                "allowed": False,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_toggle.status_code, 200)

        self.client.force_login(scientist)
        res_export_denied = self.client.get(reverse("questions:data_export"), {"format": "csv"})
        self.assertEqual(res_export_denied.status_code, 302)
        res_audit_ok = self.client.get(reverse("questions:rbac_audit_logs"))
        self.assertEqual(res_audit_ok.status_code, 200)

        # 3. Toggling Data Quality & Deduplication -> Approve/Reconcile OFF for Admin - Scientist enforces on merge_duplicates
        self.client.force_login(sa)
        res_dq_toggle = self.client.post(
            reverse("questions:rbac_roles"),
            data=json.dumps({
                "role": "Admin - Scientist",
                "module": "Data Quality & Deduplication",
                "action": "Approve/Reconcile",
                "allowed": False,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_dq_toggle.status_code, 200)

        self.client.force_login(scientist)
        res_merge_denied = self.client.post(reverse("questions:merge_duplicates"))
        self.assertEqual(res_merge_denied.status_code, 403)

        # 4. Reset defaults clears custom overrides, logs AuditLog, and restores default enforcement
        self.client.force_login(sa)
        res_reset = self.client.post(
            reverse("questions:rbac_roles"),
            data=json.dumps({"action_type": "reset_defaults"}),
            content_type="application/json",
        )
        self.assertEqual(res_reset.status_code, 200)
        self.assertEqual(RolePermission.objects.count(), 0)
        self.assertTrue(AuditLog.objects.filter(action__icontains="Reset RBAC capability matrix").exists())

        self.client.force_login(scientist)
        res_merge_ok = self.client.post(reverse("questions:merge_duplicates"))
        self.assertEqual(res_merge_ok.status_code, 200)
        self.assertEqual(res_merge_ok.json().get("status"), "success")

    def test_registration_client_side_image_compression_and_payload_guard(self):
        self.client.force_login(self.user)
        res = self.client.get(reverse("questions:registration"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("compressImageFile", html)
        self.assertIn("validateUploadPayloadSize", html)
        self.assertIn("submitWizardFormSafely", html)
        self.assertIn("attachUploadCompression(cxrFileInput)", html)
        self.assertIn("attachUploadCompression(bcgFileInput)", html)
        self.assertIn("attachUploadCompression(bcgScarFileInput)", html)
        self.assertIn("MAX_TOTAL_UPLOAD_BYTES", html)


class ClassificationBugRegressionTestCase(TestCase):
    """Regression coverage for clinical classification edge cases and Step 7 testing card availability."""

    def setUp(self):
        self.nurse = User.objects.create_user(username="cls_reg_nurse", password="password123")
        self.nurse.profile.role = "Project Nurse"
        self.nurse.profile.state = "Tamil Nadu"
        self.nurse.profile.district = "Tiruvallur"
        self.nurse.profile.tb_unit = "Tiruvallur TU"
        self.nurse.profile.save()
        self.client.force_login(self.nurse)

    def _base_payload(self, **overrides):
        data = {
            "first_name": "ClsReg",
            "last_name": "Patient",
            "age": "65",
            "dob": "1960-01-01",
            "gender": "Male",
            "primary_phone": "9876543219",
            "address": "123 Regression St",
            "state": "Tamil Nadu",
            "district": "Tiruvallur",
            "tb_unit": "Tiruvallur TU",
            "sector": "Public Sector",
            "case_finding_type": "Passive (Routine programme)",
            "facility": "Tiruvallur PHC",
            "village": "Karani",
            "pincode": "602001",
            "demographic_area": "Rural",
            "marital_status": "Married",
            "occupation": "Home Maker",
            "socioeconomic_status": "BPL",
            "hiv_status": "Non Reactive / Negative",
            "symptoms": ["Cough for more than 2 weeks"],
            "eligible_bcg_campaign": "Yes",
            "bcg_eligibility_criteria": ["Individuals aged 60 years or above"],
            "consent": "Yes",
        }
        data.update(overrides)
        return data

    def test_blank_cxr_result_with_cxr_done_yes_stays_pending(self):
        response = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                first_name="BlankCxr",
                undergone_testing="Yes",
                test_reason="Diagnosis of TB",
                test_type="CBNAAT",
                naat_status="MTB Not Detected",
                cxr_done="Yes",
                cxr_result="",
            ),
        )
        self.assertEqual(response.status_code, 302)
        p = Participant.objects.filter(first_name="BlankCxr").latest("created_at")
        self.assertEqual(p.classification, "Pending")
        self.assertIn("Chest X-Ray", p.classification_reason)

    def test_non_caseating_histopathology_not_classified_as_case(self):
        response = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                first_name="NonCaseating",
                undergone_testing="Yes",
                result_availability="Present",
                test_reason="Diagnosis of TB",
                test_type="Histopathology",
                final_interpretation="Non-caseating reactive tissue",
                cxr_done="Yes",
                cxr_result="Normal",
            ),
        )
        self.assertEqual(response.status_code, 302)
        p = Participant.objects.filter(first_name="NonCaseating").latest("created_at")
        self.assertNotEqual(p.classification, "Case")
        self.assertEqual(p.classification, "Pending")

    def test_unrecognized_eptb_result_stays_pending_not_control(self):
        response = self.client.post(
            reverse("questions:registration"),
            data=self._base_payload(
                first_name="InconclusiveEptb",
                symptoms=["Asymptomatic"],
                undergone_testing="Yes",
                test_reason="Diagnosis of TB",
                test_type="CBNAAT",
                naat_status="MTB Not Detected",
                cxr_done="Yes",
                cxr_result="Normal",
                eptb_q1a="Yes",
                eptb_investigation_fnac_performed="Yes",
                eptb_investigation_fnac_final_interpretation="Inconclusive",
            ),
        )
        self.assertEqual(response.status_code, 302)
        p = Participant.objects.filter(first_name="InconclusiveEptb").latest("created_at")
        self.assertEqual(p.classification, "Pending")
        self.assertIn("EPTB", p.classification_reason)

    def test_step7_ptb_card_remains_accessible_for_eptb_only(self):
        res = self.client.get(reverse("questions:registration"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn('if (ptbTestingCard) ptbTestingCard.classList.remove("d-none");', html)
        self.assertNotIn('if (hasEptbSymptoms && !hasPtbSymptoms) {\n                if (ptbTestingCard) ptbTestingCard.classList.add("d-none");', html)


class ParticipantDossierDetailTestCase(TestCase):
    """Comprehensive tests for participant_detail dossier rendering, EPTB/CXR/PTB panels, audit trail, and access guards."""

    def setUp(self):
        from questions.models import TptIndividual, AuditLog
        self.sa = User.objects.create_user(username="dossier_sa", password="password123")
        self.sa.profile.role = "Super Admin"
        self.sa.profile.state = "GLOBAL"
        self.sa.profile.save()

        self.nurse = User.objects.create_user(username="dossier_nurse", password="password123")
        self.nurse.profile.role = "Project Nurse"
        self.nurse.profile.state = "Tamil Nadu"
        self.nurse.profile.district = "Tiruvallur"
        self.nurse.profile.tb_unit = "Tiruvallur TU"
        self.nurse.profile.save()

        self.other_nurse = User.objects.create_user(username="dossier_other_nurse", password="password123")
        self.other_nurse.profile.role = "Project Nurse"
        self.other_nurse.profile.state = "Andhra Pradesh"
        self.other_nurse.profile.district = "Sri Potti Sriramulu Nellore"
        self.other_nurse.profile.tb_unit = "Nellore-1"
        self.other_nurse.profile.save()

        self.tech = User.objects.create_user(username="dossier_tech", password="password123")
        self.tech.profile.role = "Technical Officer"
        self.tech.profile.state = "Tamil Nadu"
        self.tech.profile.district = "Tiruvallur"
        self.tech.profile.tb_unit = "Tiruvallur TU"
        self.tech.profile.save()

        self.nmo = User.objects.create_user(username="dossier_nmo", password="password123")
        self.nmo.profile.role = "Nodal Medical Officer"
        self.nmo.profile.state = "Tamil Nadu"
        self.nmo.profile.district = "Tiruvallur"
        self.nmo.profile.tb_unit = "Tiruvallur TU"
        self.nmo.profile.save()

        self.p = Participant.objects.create(
            first_name="Dossier",
            last_name="Patient",
            full_name="Dossier Patient",
            study_id="ABCG-TN-TIR-2026-008801",
            screening_id="SCR-2026-008801",
            age=52,
            gender="Male",
            contact_number="9876508801",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            public_phi="Avadi PHC",
            case_finding_type="Passive (Routine programme)",
            hiv_status="Non Reactive / Negative",
            date_enroll=timezone.localdate(),
            eligible=True,
            ptb_screened=True,
            ptb_test_registered=True,
            ptb_test_type="CBNAAT",
            ptb_test_result="MTB Not Detected",
            ptb_test_facility="District TB Centre Lab",
            ptb_test_details=json.dumps({
                "undergone_testing": "Yes",
                "test_reason": "Diagnosis of TB",
                "test_type": "CBNAAT",
                "sample_availability": "Present",
                "result_availability": "Present",
                "cxr_details": {
                    "doctor_advised_cxr": "Yes",
                    "cxr_done": "Yes",
                    "cxr_result": "Suggestive of TB",
                    "cxr_id": "CXR-8801",
                    "cxr_date": "2026-12-10",
                    "cxr_facility": "Tiruvallur GH",
                },
                "result_details": {
                    "lab_serial_number": "LAB-8801",
                    "date_tested": "2026-12-11",
                    "reported_by": "Dr. Aravind",
                    "final_interpretation": "MTB Not Detected",
                    "remarks": "Verified cartridge",
                },
            }),
            eptb_screened=True,
            eptb_details=json.dumps({
                "eptb_q1a": "Yes",
                "eptb_investigation_lymph_node_tb_fnac_performed": "Yes",
                "eptb_investigation_lymph_node_tb_fnac_sample_type": "Lymph Node Aspirate",
                "eptb_investigation_lymph_node_tb_fnac_sample_serial_id": "FN-8801",
                "eptb_investigation_lymph_node_tb_fnac_final_interpretation": "MTB Detected",
                "eptb_investigation_lymph_node_tb_fnac_remarks": "Cervical node positive",
            }),
            tpt_undergone="Yes",
            tpt_status="Completed",
            tpt_start_date=timezone.localdate(),
            classification="Case",
            classification_reason="Clinically diagnosed TB case: EPTB Investigation Positive",
        )

        self.tpt_assoc = TptIndividual.objects.create(
            first_name="Dossier",
            last_name="TptAssoc",
            full_name="Dossier TptAssoc",
            study_id="ABCG-TPT-2026-008802",
            age=52,
            gender="Male",
            contact_number="9876508801",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            date_enroll=timezone.localdate(),
            classification="Pending",
        )

        AuditLog.objects.create(
            actor=self.nmo,
            action=f"Clinical verification for study_id={self.p.study_id}: confirmed Case.",
        )

    def test_dossier_renders_cxr_ptb_modern_eptb_audit_and_associated_tpt(self):
        self.client.force_login(self.nurse)
        res = self.client.get(reverse("questions:participant_detail", args=[self.p.study_id]))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        # CXR details & lab details rendered even without sample_details
        self.assertIn("Suggestive of TB", html)
        self.assertIn("CXR-8801", html)
        self.assertIn("Tiruvallur GH", html)
        self.assertIn("LAB-8801", html)
        self.assertIn("Dr. Aravind", html)
        self.assertIn("Verified cartridge", html)

        # Modern EPTB symptom + investigation details rendered
        self.assertIn("Lymph Node TB (Swelling in neck/armpit/groin)", html)
        self.assertIn("Lymph Node TB FNAC", html)
        self.assertIn("Lymph Node Aspirate (FN-8801)", html)
        self.assertIn("Cervical node positive", html)

        # Audit history section removed from participant detail; HIV status, PHI, TPT, and associated submission remain
        self.assertNotIn("Activity &amp; Audit History", html)
        self.assertNotIn("Clinical verification for study_id=ABCG-TN-TIR-2026-008801", html)
        self.assertIn("Avadi PHC", html)
        self.assertIn("Non Reactive / Negative", html)
        self.assertIn(self.tpt_assoc.study_id, html)
        self.assertIn("Update Questionnaire", html)
        self.assertIn("Reconcile", html)

    def test_dossier_rbac_action_buttons_jurisdiction_and_404(self):
        # Technical Officer (view-only registration) should NOT see Update Questionnaire
        self.client.force_login(self.tech)
        res_tech = self.client.get(reverse("questions:participant_detail", args=[self.p.study_id]))
        self.assertEqual(res_tech.status_code, 200)
        tech_html = res_tech.content.decode("utf-8")
        self.assertNotIn("Update Questionnaire", tech_html)
        self.assertIn("Reconcile", tech_html)

        # Nurse from another TB unit must receive 403 Forbidden
        self.client.force_login(self.other_nurse)
        res_forbidden = self.client.get(reverse("questions:participant_detail", args=[self.p.study_id]))
        self.assertEqual(res_forbidden.status_code, 403)

        # Non-existent study_id must return 404 (not MockParticipantAdapter)
        self.client.force_login(self.sa)
        res_404 = self.client.get(reverse("questions:participant_detail", args=["NON-EXISTENT-ID-999"]))
        self.assertEqual(res_404.status_code, 404)

    def test_pending_dossier_hides_clinical_verify_queue_and_adjudication_shows_under_development(self):
        pending_p = Participant.objects.create(
            first_name="Queue",
            last_name="Dossier",
            full_name="Queue Dossier",
            study_id="ABCG-TN-TIR-2026-008803",
            age=48,
            gender="Female",
            contact_number="9876508803",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            date_enroll=timezone.localdate(),
            classification="Pending",
        )
        self.client.force_login(self.nmo)
        res_dossier = self.client.get(reverse("questions:participant_detail", args=[pending_p.study_id]))
        self.assertEqual(res_dossier.status_code, 200)
        dossier_html = res_dossier.content.decode("utf-8")
        self.assertNotIn("Clinical Verify Queue", dossier_html)
        self.assertNotIn("/dashboard/doctor/", dossier_html)

        res_adj = self.client.get(reverse("questions:adjudication"))
        self.assertEqual(res_adj.status_code, 200)
        adj_html = res_adj.content.decode("utf-8")
        self.assertIn("Under Development", adj_html)
        self.assertIn("Adjudication Pending is Under Development", adj_html)

    def test_dossier_and_reconcile_back_links_use_participants_line_list(self):
        ctrl_p = Participant.objects.create(
            first_name="Ctrl",
            last_name="BackLink",
            full_name="Ctrl BackLink",
            study_id="ABCG-TN-TIR-2026-008804",
            age=45,
            gender="Male",
            contact_number="9876508804",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            date_enroll=timezone.localdate(),
            classification="Control",
        )

        # Admin/NMO/Technical Officer viewing Case, Control, or Pending dossier goes directly to plain participants_list
        self.client.force_login(self.nmo)
        res_case = self.client.get(reverse("questions:participant_detail", args=[self.p.study_id]))
        self.assertEqual(res_case.status_code, 200)
        case_html = res_case.content.decode("utf-8")
        self.assertIn(f'href="{reverse("questions:participants_list")}"', case_html)
        self.assertIn("Back to Participants", case_html)
        self.assertNotIn("?classification=Case", case_html)
        self.assertNotIn("/dashboard/cases/", case_html)

        res_ctrl = self.client.get(reverse("questions:participant_detail", args=[ctrl_p.study_id]))
        self.assertEqual(res_ctrl.status_code, 200)
        ctrl_html = res_ctrl.content.decode("utf-8")
        self.assertIn(f'href="{reverse("questions:participants_list")}"', ctrl_html)
        self.assertIn("Back to Participants", ctrl_html)
        self.assertNotIn("?classification=Control", ctrl_html)
        self.assertNotIn("/dashboard/controls/", ctrl_html)

        # Nurse home & dossier links do not auto-apply ?type=Case/Control/Pending
        self.client.force_login(self.nurse)
        res_nurse_home = self.client.get(reverse("questions:home"))
        self.assertEqual(res_nurse_home.status_code, 200)
        nurse_home_html = res_nurse_home.content.decode("utf-8")
        self.assertNotIn("?type=Case", nurse_home_html)
        self.assertNotIn("?type=Control", nurse_home_html)
        self.assertNotIn("?type=Pending", nurse_home_html)

        res_nurse_case = self.client.get(reverse("questions:participant_detail", args=[self.p.study_id]))
        self.assertEqual(res_nurse_case.status_code, 200)
        nurse_case_html = res_nurse_case.content.decode("utf-8")
        self.assertIn(f'href="{reverse("questions:search")}"', nurse_case_html)
        self.assertIn("Back to Participants", nurse_case_html)
        self.assertNotIn("?type=Case", nurse_case_html)

        self.client.force_login(self.nmo)

        # Reconcile page routes non-nurse back to participants_list and nurse back to search
        res_rec_sa = self.client.get(reverse("questions:reconcile", args=[self.p.pk]))
        self.assertEqual(res_rec_sa.status_code, 200)
        self.assertIn(f'href="{reverse("questions:participants_list")}"', res_rec_sa.content.decode("utf-8"))

        self.client.force_login(self.nurse)
        res_rec_nurse = self.client.get(reverse("questions:reconcile", args=[self.p.pk]))
        self.assertEqual(res_rec_nurse.status_code, 200)
        self.assertIn(f'href="{reverse("questions:search")}"', res_rec_nurse.content.decode("utf-8"))


class TbUnitDailyClosureAndUniqueNurseTestCase(TestCase):
    """Tests for strict unique Project Nurse per TB Unit and Close Day / Super Admin Unlock flow."""

    def setUp(self):
        from django.utils import timezone
        from questions.models import Participant

        self.super_admin = User.objects.create_user(username="closure_sa", password="StrongPass123")
        self.super_admin.profile.role = "Super Admin"
        self.super_admin.profile.state = "GLOBAL"
        self.super_admin.profile.district = "ALL DISTRICTS"
        self.super_admin.profile.tb_unit = "ALL TB UNITS"
        self.super_admin.profile.save()

        self.admin_sci = User.objects.create_user(username="closure_sci", password="StrongPass123")
        self.admin_sci.profile.role = "Admin - Scientist"
        self.admin_sci.profile.state = "GLOBAL"
        self.admin_sci.profile.district = "ALL DISTRICTS"
        self.admin_sci.profile.tb_unit = "ALL TB UNITS"
        self.admin_sci.profile.save()

        self.nurse = User.objects.create_user(username="closure_nurse_tu1", password="StrongPass123")
        self.nurse.profile.role = "Project Nurse"
        self.nurse.profile.state = "Tamil Nadu"
        self.nurse.profile.district = "Tiruvallur"
        self.nurse.profile.tb_unit = "Tiruvallur TU"
        self.nurse.profile.save()

        self.existing_p = Participant.objects.create(
            study_id="ABCG-TN-TVL-2026-88001",
            full_name="Existing Unsynced Participant",
            first_name="Existing",
            last_name="Participant",
            age=34,
            gender="Male",
            date_enroll=timezone.localdate(),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            classification="Pending",
            created_by=self.nurse,
            synced=False,
        )

    def test_strict_unique_project_nurse_per_tb_unit(self):
        import json
        from django.core.exceptions import ValidationError

        self.client.force_login(self.super_admin)

        # Creating another Project Nurse on Tiruvallur TU must fail (strict unique)
        res_dup = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "username": "second_nurse_tu1",
                "password": "StrongPass123",
                "full_name": "Second Nurse",
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "tiruvallur tu",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_dup.status_code, 400)
        self.assertIn("already assigned to Project Nurse", res_dup.json()["message"])

        # Creating a Project Nurse on a different TB Unit succeeds
        res_other = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "username": "nurse_poonamallee",
                "password": "StrongPass123",
                "full_name": "Poonamallee Nurse",
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Poonamallee TU",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_other.status_code, 200)
        other_user = User.objects.get(username="nurse_poonamallee")

        # Reassigning Poonamallee nurse to Tiruvallur TU must fail
        res_reassign_dup = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "user_id": other_user.pk,
                "full_name": "Poonamallee Nurse",
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Tiruvallur TU",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_reassign_dup.status_code, 400)

        # Updating the same nurse on their own TB Unit succeeds
        res_self_edit = self.client.post(
            reverse("questions:rbac_users"),
            data=json.dumps({
                "user_id": self.nurse.pk,
                "full_name": "Updated Nurse Name",
                "role": "Project Nurse",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Tiruvallur TU",
                "is_active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res_self_edit.status_code, 200)

        # Model clean() also enforces uniqueness
        other_user.profile.tb_unit = "Tiruvallur TU"
        with self.assertRaises(ValidationError):
            other_user.profile.clean()

    def test_close_day_sync_gate_registration_lock_and_super_admin_unlock(self):
        import json
        from questions.models import TbUnitDailyClosure, AuditLog, IneligibleIndividual
        from django.utils import timezone

        # Add an unsynced IneligibleIndividual too, to ensure all 3 cohorts block close until synced
        IneligibleIndividual.objects.create(
            study_id="SCR-TN-TVL-2026-99001",
            full_name="Unsynced Ineligible",
            age=16,
            gender="Female",
            date_enroll=timezone.localdate(),
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
            created_by=self.nurse,
            synced=False,
        )

        self.client.force_login(self.nurse)

        # Home shows unsynced count=2 and Close entry for today button
        res_home_open = self.client.get(reverse("questions:home"))
        self.assertEqual(res_home_open.status_code, 200)
        self.assertEqual(res_home_open.context["unsynced_count"], 2)
        self.assertFalse(res_home_open.context["is_day_locked"])
        self.assertContains(res_home_open, "Close entry for today")
        self.assertContains(res_home_open, "Sync 2 &amp; Close")

        # Direct close_day_api fails while unsynced records remain
        res_close_blocked = self.client.post(
            reverse("questions:close_day_api"),
            data=json.dumps({"synced_count": 0}),
            content_type="application/json",
        )
        self.assertEqual(res_close_blocked.status_code, 400)
        self.assertEqual(res_close_blocked.json()["unsynced_count"], 2)

        # Sync pending records first
        res_sync = self.client.post(reverse("questions:pending_sync"), {"format": "json"})
        self.assertEqual(res_sync.status_code, 200)
        sync_data = res_sync.json()
        self.assertEqual(sync_data["status"], "success")
        self.assertEqual(sync_data["total_unsynced"], 0)
        self.assertEqual(sync_data["synced_count"], 2)

        # Now close_day_api succeeds
        res_close_ok = self.client.post(
            reverse("questions:close_day_api"),
            data=json.dumps({"synced_count": sync_data["synced_count"]}),
            content_type="application/json",
        )
        self.assertEqual(res_close_ok.status_code, 200)
        self.assertEqual(res_close_ok.json()["status"], "success")

        closure = TbUnitDailyClosure.objects.get(tb_unit_key="tiruvallur tu", closure_date=timezone.localdate())
        self.assertTrue(closure.is_locked)
        self.assertEqual(closure.synced_before_close_count, 2)
        self.assertEqual(closure.closed_by, self.nurse)

        # Nurse Home shows concise human-written 2-line closed banner, Day Closed badge, and Register nav link is locked
        res_home_closed = self.client.get(reverse("questions:home"))
        self.assertEqual(res_home_closed.status_code, 200)
        self.assertTrue(res_home_closed.context["is_day_locked"])
        home_closed_html = res_home_closed.content.decode("utf-8")
        self.assertIn("Day Closed", home_closed_html)
        self.assertIn("Data entry closed for Tiruvallur TU", home_closed_html)
        self.assertIn("Contact your Administrator if this was done by mistake.", home_closed_html)
        self.assertNotIn("New participant registrations are locked for the rest of today", home_closed_html)
        self.assertIn("Register (Closed)", home_closed_html)

        # New registration (GET & AJAX POST) is blocked
        res_new_get = self.client.get(reverse("questions:registration"))
        self.assertEqual(res_new_get.status_code, 302)
        self.assertEqual(res_new_get["Location"], reverse("questions:home"))

        res_new_ajax = self.client.post(
            reverse("questions:registration"),
            data={"first_name": "Blocked", "last_name": "Entry"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(res_new_ajax.status_code, 403)
        self.assertTrue(res_new_ajax.json().get("day_locked"))

        # Existing record edit, search, and pending_sync remain accessible
        res_edit_get = self.client.get(reverse("questions:registration_edit", args=[self.existing_p.pk]))
        self.assertEqual(res_edit_get.status_code, 200)
        res_search = self.client.get(reverse("questions:search"))
        self.assertEqual(res_search.status_code, 200)
        res_sync_again = self.client.post(reverse("questions:pending_sync"), {"format": "json"})
        self.assertEqual(res_sync_again.status_code, 200)

        # Non-Super Admin cannot unlock
        res_nurse_unlock = self.client.post(
            reverse("questions:unlock_day_api"),
            data=json.dumps({"tb_unit": "Tiruvallur TU"}),
            content_type="application/json",
        )
        self.assertEqual(res_nurse_unlock.status_code, 403)

        self.client.force_login(self.admin_sci)
        res_sci_unlock = self.client.post(
            reverse("questions:unlock_day_api"),
            data=json.dumps({"tb_unit": "Tiruvallur TU"}),
            content_type="application/json",
        )
        self.assertEqual(res_sci_unlock.status_code, 403)
        res_sci_settings = self.client.get(reverse("questions:settings"))
        self.assertEqual(res_sci_settings.status_code, 200)
        self.assertNotIn("unlockTbUnitToday('Tiruvallur TU'", res_sci_settings.content.decode("utf-8"))

        # Super Admin sees Unlock in Settings and can unlock today's entry
        self.client.force_login(self.super_admin)
        res_sa_settings = self.client.get(reverse("questions:settings"))
        self.assertEqual(res_sa_settings.status_code, 200)
        sa_settings_html = res_sa_settings.content.decode("utf-8")
        self.assertIn("Closed Today", sa_settings_html)
        self.assertIn("unlockTbUnitToday('Tiruvallur TU'", sa_settings_html)

        res_unlock = self.client.post(
            reverse("questions:unlock_day_api"),
            data=json.dumps({"tb_unit": "Tiruvallur TU", "reason": "Clicked by mistake"}),
            content_type="application/json",
        )
        self.assertEqual(res_unlock.status_code, 200)
        closure.refresh_from_db()
        self.assertFalse(closure.is_locked)
        self.assertEqual(closure.unlocked_by, self.super_admin)
        self.assertEqual(closure.unlock_reason, "Clicked by mistake")
        self.assertTrue(AuditLog.objects.filter(action__icontains="Unlocked daily data entry for TB Unit 'Tiruvallur TU'").exists())

        # After unlock, nurse can open New Registration again and also re-close later
        self.client.force_login(self.nurse)
        res_reopened_reg = self.client.get(reverse("questions:registration"))
        self.assertEqual(res_reopened_reg.status_code, 200)

        res_reclose = self.client.post(
            reverse("questions:close_day_api"),
            data=json.dumps({"synced_count": 0}),
            content_type="application/json",
        )
        self.assertEqual(res_reclose.status_code, 200)
        closure.refresh_from_db()
        self.assertTrue(closure.is_locked)


class NikshayOfficeSyncAndReconcileTestCase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="nikshay_admin", password="password123")
        self.admin.profile.role = "Super Admin"
        self.admin.profile.state = "Andhra Pradesh"
        self.admin.profile.district = "Guntur"
        self.admin.profile.tb_unit = "Guntur East"
        self.admin.profile.save()

        self.reviewer = User.objects.create_user(username="nikshay_reviewer", password="password123")
        self.reviewer.profile.role = "District Admin"
        self.reviewer.profile.state = "Telangana"
        self.reviewer.profile.district = "Hyderabad"
        self.reviewer.profile.tb_unit = "Hyderabad TU"
        self.reviewer.profile.save()

    def test_sync_endpoints_require_valid_token_or_superadmin(self):
        from django.test import override_settings

        outbox_url = reverse("questions:nikshay_sync_outbox_api")
        mark_url = reverse("questions:nikshay_sync_mark_submitted_api")
        ingest_url = reverse("questions:nikshay_sync_ingest_api")

        with override_settings(NIKSHAY_SYNC_TOKEN="secret-sync-token"):
            self.assertEqual(self.client.get(outbox_url).status_code, 403)
            self.assertEqual(
                self.client.get(outbox_url, HTTP_AUTHORIZATION="Bearer wrong-token").status_code,
                403,
            )
            self.assertEqual(
                self.client.post(mark_url, data=json.dumps({"items": []}), content_type="application/json").status_code,
                403,
            )
            self.assertEqual(
                self.client.post(ingest_url, data=json.dumps({"items": []}), content_type="application/json").status_code,
                403,
            )

            res_ok = self.client.get(outbox_url, HTTP_AUTHORIZATION="Bearer secret-sync-token")
            self.assertEqual(res_ok.status_code, 200)
            self.assertEqual(res_ok.json()["status"], "success")

    def test_outbox_sweep_dedup_and_mark_submitted(self):
        from django.test import override_settings
        from questions.models import NikshayRecord, NikshaySyncBatch

        # Simulate manual SQL insert bypassing Participant.save()
        Participant.objects.bulk_create([
            Participant(
                study_id="ABCG-TN-MAN-001",
                full_name="Manual Insert One",
                age=67,
                gender="Male",
                date_enroll="2026-10-01",
                nikshay_id="356068590",
                classification="Case",
                state="Tamil Nadu",
                district="Tiruvallur",
                tb_unit="Tiruvallur TU",
            ),
            Participant(
                study_id="ABCG-TN-MAN-002",
                full_name="Manual Insert Duplicate",
                age=67,
                gender="Male",
                date_enroll="2026-10-01",
                nikshay_id=" 356068590 ",
                classification="Case",
                state="Tamil Nadu",
                district="Tiruvallur",
                tb_unit="Tiruvallur TU",
            ),
            Participant(
                study_id="ABCG-TN-MAN-003",
                full_name="Manual Insert Two",
                age=25,
                gender="Female",
                date_enroll="2026-10-01",
                nikshay_id="353783608",
                classification="Control",
                state="Tamil Nadu",
                district="Tiruvallur",
                tb_unit="Tiruvallur TU",
            ),
        ])
        self.assertEqual(NikshayRecord.objects.count(), 0)

        with override_settings(NIKSHAY_SYNC_TOKEN="secret-sync-token"):
            res = self.client.get(
                reverse("questions:nikshay_sync_outbox_api"),
                HTTP_AUTHORIZATION="Bearer secret-sync-token",
            )
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertGreaterEqual(data["swept_count"], 3)
            exported_ids = [item["episode_id"] for item in data["items"]]
            self.assertEqual(exported_ids.count("356068590"), 1)
            self.assertIn("353783608", exported_ids)

            mark_res = self.client.post(
                reverse("questions:nikshay_sync_mark_submitted_api"),
                data=json.dumps({
                    "items": [{"episode_id": "356068590", "request_id": 9001}],
                    "source_host": "bcg-server",
                    "notes": "Daily export",
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer secret-sync-token",
            )
            self.assertEqual(mark_res.status_code, 200)
            self.assertGreaterEqual(mark_res.json()["updated"], 2)

            recs = NikshayRecord.objects.filter(nikshay_id="356068590")
            self.assertTrue(all(r.office_sync_status == "SUBMITTED" and r.nikshay_request_id == 9001 for r in recs))
            self.assertTrue(NikshaySyncBatch.objects.filter(direction="EXPORT_TO_NIKSHAY", source_host="bcg-server").exists())

            # Outbox should no longer emit already-submitted 356068590
            res2 = self.client.get(
                reverse("questions:nikshay_sync_outbox_api"),
                HTTP_AUTHORIZATION="Bearer secret-sync-token",
            )
            exported_ids_after = [item["episode_id"] for item in res2.json()["items"]]
            self.assertNotIn("356068590", exported_ids_after)
            self.assertIn("353783608", exported_ids_after)

    def test_ingest_handles_completed_nulls_mismatches_not_found_and_standalone(self):
        from django.test import override_settings
        from questions.models import NikshayRecord, NikshaySyncBatch

        p_match = Participant.objects.create(
            study_id="ABCG-TN-MAT-001",
            full_name="Karthik Subramanian",
            age=67,
            gender="Male",
            date_enroll="2026-10-01",
            nikshay_id="356068590",
            classification="Case",
            ptb_screened=True,
            hiv_status="Unknown",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
        )
        p_mismatch = Participant.objects.create(
            study_id="ABCG-TN-MIS-001",
            full_name="Meena Devi",
            age=30,
            gender="Female",
            contact_number="9876543210",
            date_enroll="2026-10-01",
            nikshay_id="353783699",
            classification="Case",
            ptb_screened=True,
            hiv_status="Negative",
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
        )

        payload_items = [
            {
                "episode_id": "356068590",
                "request_id": 101,
                "request_status": "COMPLETED",
                "destination_id": 5001,
                "processed_on": "2026-11-26T18:00:01",
                "payload": {
                    "Episode_ID": "356068590",
                    "DSTB_DRTB": "DSTB",
                    "Age": 67,
                    "Gender": "Male",
                    "SiteOfDisease": None,
                    "EPSite": None,
                    "DiagnosisBasis": None,
                    "DiagnosisDate": None,
                    "Treatment_Initiation_Date": None,
                    "Treatment_Outcome": None,
                    "HIVTestStatus": None,
                    "DiabetesStatus": None,
                    "VaccinationDate": None,
                    "CJ_MICRO_CONFIRMED_ULT": 0,
                },
                "history": [{"DestinationID": 5001, "Action": "Processed"}],
            },
            {
                "episode_id": "353783699",
                "request_id": 102,
                "request_status": "COMPLETED",
                "destination_id": 5002,
                "processed_on": "2026-11-26T18:00:01",
                "payload": {
                    "Episode_ID": "353783699",
                    "Patient_Name": "Meena Devi",
                    "PrimaryPhone": "9123456789",
                    "DSTB_DRTB": "DSTB",
                    "Age": 42,
                    "Gender": "Female",
                    "SiteOfDisease": "Extrapulmonary",
                    "HIVTestStatus": "Positive",
                },
                "history": [],
            },
            {
                "episode_id": "359999001",
                "request_id": 103,
                "request_status": "NOT_FOUND",
                "error_message": "Episode ID not found in Nikshay",
                "payload": {},
                "history": [],
            },
            {
                "episode_id": "359999002",
                "request_id": 104,
                "request_status": "FAILED",
                "error_message": "Timeout during processing",
                "payload": {},
                "history": [],
            },
        ]

        with override_settings(NIKSHAY_SYNC_TOKEN="secret-sync-token"):
            res = self.client.post(
                reverse("questions:nikshay_sync_ingest_api"),
                data=json.dumps({
                    "items": payload_items,
                    "source_host": "bcg-server",
                    "notes": "Morning pull",
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer secret-sync-token",
            )
            self.assertEqual(res.status_code, 200)

        rec_match = NikshayRecord.objects.get(participant=p_match)
        self.assertEqual(rec_match.office_sync_status, "COMPLETED")
        self.assertEqual(rec_match.destination_id, 5001)
        # SQL NULL fields must not trigger false "None" mismatches
        self.assertEqual(rec_match.match_status, "MATCHED")
        self.assertEqual(rec_match.mismatch_fields, [])

        rec_mismatch = NikshayRecord.objects.get(participant=p_mismatch)
        self.assertEqual(rec_mismatch.office_sync_status, "COMPLETED")
        self.assertEqual(rec_mismatch.match_status, "MISMATCH_FOUND")
        self.assertTrue(len(rec_mismatch.mismatch_fields) >= 2)

        rec_not_found = NikshayRecord.objects.get(nikshay_id="359999001")
        self.assertEqual(rec_not_found.office_sync_status, "NOT_FOUND")
        self.assertEqual(rec_not_found.last_error, "Episode ID not found in Nikshay")

        rec_failed = NikshayRecord.objects.get(nikshay_id="359999002")
        self.assertEqual(rec_failed.office_sync_status, "FAILED")
        self.assertEqual(rec_failed.last_error, "Timeout during processing")

        self.assertTrue(NikshaySyncBatch.objects.filter(direction="IMPORT_FROM_NIKSHAY", source_host="bcg-server").exists())

    def test_live_nikshay_api_reconcile_and_detail_preserve_location(self):
        from django.test import override_settings

        p = Participant.objects.create(
            study_id="ABCG-TN-REC-001",
            full_name="Arunachalam M",
            age=58,
            gender="Male",
            date_enroll="2026-10-01",
            nikshay_id="356068590",
            classification="Case",
            ptb_screened=True,
            state="Tamil Nadu",
            district="Tiruvallur",
            tb_unit="Tiruvallur TU",
        )

        with override_settings(NIKSHAY_SYNC_TOKEN="secret-sync-token"):
            self.client.post(
                reverse("questions:nikshay_sync_ingest_api"),
                data=json.dumps({
                    "items": [{
                        "episode_id": "356068590",
                        "request_id": 201,
                        "request_status": "COMPLETED",
                        "destination_id": 7788,
                        "payload": {
                            "Episode_ID": "356068590",
                            "DSTB_DRTB": "DSTB",
                            "Age": 67,
                            "Gender": "Male",
                            "SiteOfDisease": "Pulmonary",
                            "DiagnosisDate": "2026-10-15",
                            "HIVTestStatus": "Negative",
                            "VaccinationDate": "2024-10-07",
                            "CJ_Min_Date_Microscopy_FinalInterpretation": "2036-11-21",
                            "Naat_Offered": 1,
                            "Naat_Negative_Status": 1,
                            "Naat_Date_Negative": "2026-11-20",
                        },
                        "history": [],
                    }]
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer secret-sync-token",
            )

        self.client.force_login(self.admin)

        # Live API returns real payload instead of demo mock
        api_res = self.client.get(reverse("questions:nikshay_api", args=["356068590"]))
        self.assertEqual(api_res.status_code, 200)
        api_json = api_res.json()
        self.assertEqual(api_json["source_mode"], "nikshay_live")
        self.assertEqual(api_json["age"], 67)
        self.assertNotIn("14 Aug 2026", json.dumps(api_json))

        # Reconcile page uses live payload, hides manual search box when already linked, and includes All 235 Columns modal
        rec_get = self.client.get(reverse("questions:reconcile", args=[p.pk]))
        self.assertEqual(rec_get.status_code, 200)
        rec_html = rec_get.content.decode("utf-8")
        self.assertIn("356068590", rec_html)
        self.assertIn("View All 235 Nikshay Columns", rec_html)
        self.assertIn('id="manualNikshayLookupBox" class="mt-3 p-3 bg-light border rounded d-none"', rec_html)
        self.assertNotIn("14 Aug 2026", rec_html)
        self.assertNotIn("NK-123456", rec_html)

        # Saving reconciliation from admin profile (Andhra Pradesh / Guntur) must preserve participant's Tamil Nadu / Tiruvallur location
        save_res = self.client.post(
            reverse("questions:reconcile_save_api"),
            data=json.dumps({
                "participant_id": p.pk,
                "nikshay_id": "356068590",
                "fields": {"age": {"source": "nikshay", "value": 67}},
            }),
            content_type="application/json",
        )
        self.assertEqual(save_res.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.age, 67)
        self.assertEqual(p.state, "Tamil Nadu")
        self.assertEqual(p.district, "Tiruvallur")
        self.assertEqual(p.tb_unit, "Tiruvallur TU")

        # Detail page displays synced Nikshay status + View Nikshay Data modal + all 235 columns (filtering 2036 placeholder dates)
        detail_res = self.client.get(reverse("questions:participant_detail", args=[p.study_id]))
        self.assertEqual(detail_res.status_code, 200)
        detail_html = detail_res.content.decode("utf-8")
        self.assertIn("356068590", detail_html)
        self.assertIn("Nikshay Synced", detail_html)
        self.assertIn("View Nikshay Data", detail_html)
        self.assertIn("All Nikshay Columns (235)", detail_html)
        self.assertIn("Not performed (placeholder date)", detail_html)
        self.assertNotIn("2036-11-21", detail_html)

        # Searching a non-Nikshay participant name should not manufacture a fake Nikshay match
        search_res = self.client.get(reverse("questions:search"), {"q": "Unmatched Person"})
        self.assertEqual(search_res.status_code, 200)
        self.assertIsNone(search_res.context["nikshay_search_match"])

        # Searching a synced Episode ID finds the live Nikshay record
        search_hit = self.client.get(reverse("questions:search"), {"q": "356068590"})
        self.assertEqual(search_hit.status_code, 200)
        self.assertIsNotNone(search_hit.context["nikshay_search_match"])
        self.assertEqual(search_hit.context["nikshay_search_match"]["office_sync_status"], "COMPLETED")

    def test_registration_and_detail_survive_unmigrated_nikshay_schema(self):
        from unittest.mock import patch
        from django.db.utils import ProgrammingError
        from questions.models import IneligibleIndividual, NikshayRecord

        self.client.force_login(self.admin)
        with patch.object(NikshayRecord.objects, "filter", side_effect=ProgrammingError("column office_sync_status does not exist")):
            res = self.client.post(reverse("questions:registration"), data={
                "first_name": "Lakshmi",
                "last_name": "Devi",
                "age": "40",
                "current_age": "40",
                "dob": "1986-03-15",
                "gender": "Female",
                "contact_number": "9876500001",
                "nikshay_id": "356068590",
                "state": "Tamil Nadu",
                "district": "Tiruvallur",
                "tb_unit": "Tiruvallur TU",
                "facility": "Tiruvallur GH",
                "eligible_bcg_campaign": "No",
                "ptb_screened": "No",
                "eptb_screened": "No",
                "bcg_status": "No",
                "symptoms": "Asymptomatic",
                "tpt_undergone": "No",
            })
            self.assertEqual(res.status_code, 302)

            saved_obj = IneligibleIndividual.objects.filter(first_name="Lakshmi", last_name="Devi").first()
            self.assertIsNotNone(saved_obj)
            self.assertEqual(saved_obj.nikshay_id, "356068590")

            detail_res = self.client.get(reverse("questions:participant_detail", args=[saved_obj.study_id]))
            self.assertEqual(detail_res.status_code, 200)

    def test_ensure_nikshay_sync_migrated_triggers_only_when_column_missing(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from django.db import connection

        # When office_sync_status already exists, migrate is NOT invoked
        with patch("django.core.management.call_command") as mock_call:
            views._ensure_nikshay_sync_migrated()
            mock_call.assert_not_called()

        # When office_sync_status is missing, migrate questions runs automatically
        fake_cols = [SimpleNamespace(name="id"), SimpleNamespace(name="nikshay_id")]
        with patch.object(connection.introspection, "get_table_description", return_value=fake_cols):
            with patch("django.core.management.call_command") as mock_call:
                views._ensure_nikshay_sync_migrated()
                mock_call.assert_called_once_with("migrate", "questions", verbosity=0, interactive=False)























