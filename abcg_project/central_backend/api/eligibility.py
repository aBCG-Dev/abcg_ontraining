from .models import GlobalSettings

class RulesEngine:
    """
    Decoupled clinical eligibility logic engine.
    Reads global thresholds dynamically from the database (GlobalSettings) to easily
    adapt to frequent stakeholder changes without requiring code deployments.
    """
    
    @staticmethod
    def get_settings():
        settings = GlobalSettings.objects.first()
        if not settings:
            # Fallback to standard protocol defaults
            settings = GlobalSettings(
                bmi_threshold=18.0,
                age_threshold=60,
                campaign_period="Jan 2025 - Mar 2025"
            )
        return settings

    @classmethod
    def evaluate_eligibility(cls, participant_data):
        """
        Evaluates the participant against study eligibility gates.
        Returns a tuple: (eligible, match_hrg, reason)
        """
        settings = cls.get_settings()
        age = participant_data.get("age", 0)
        bmi = participant_data.get("bmi", 0.0)
        risk_factors = participant_data.get("risk_factors", "")
        eligible_bcg_campaign_raw = participant_data.get("eligible_bcg_campaign", "Yes")
        bcg_eligibility_criteria = participant_data.get("bcg_eligibility_criteria", "")

        # Extract risk list
        risk_factors_str = risk_factors or ""
        risks_list = [r.strip() for r in risk_factors_str.split(",") if r.strip()]
        
        try:
            age_val = int(age or 0)
        except (TypeError, ValueError):
            age_val = 0

        dob_age = None
        dob_raw = participant_data.get("dob")
        if dob_raw:
            import datetime as _dt
            from django.utils import timezone as _tz
            try:
                dob_d = dob_raw if isinstance(dob_raw, _dt.date) else _dt.datetime.strptime(str(dob_raw)[:10], "%Y-%m-%d").date()
                enroll_raw = participant_data.get("date_enroll")
                ref_d = _tz.localdate()
                if enroll_raw:
                    try:
                        ref_d = enroll_raw if isinstance(enroll_raw, _dt.date) else _dt.datetime.strptime(str(enroll_raw)[:10], "%Y-%m-%d").date()
                    except ValueError:
                        pass
                dob_age = ref_d.year - dob_d.year - ((ref_d.month, ref_d.day) < (dob_d.month, dob_d.day))
            except ValueError:
                pass

        # 0. Adult Gate (Protocol: participants must be >= 18 years)
        is_adult = (age_val >= 18) and (dob_age >= 18 if dob_age is not None else True)

        # 1. Age Gate
        is_elderly = age_val >= settings.age_threshold or "Individuals aged 60 years or above" in risks_list
        
        # 2. BMI Gate
        is_malnourished = bmi < settings.bmi_threshold or "Individuals with a Body Mass Index of less than 18 kg per sq.mts" in risks_list
        
        # 3. Comorbidities & other HRGs
        is_contact = any("contact" in r.lower() for r in risks_list)
        is_diabetes = any("diabetes" in r.lower() for r in risks_list)
        is_past_tb = any("past history" in r.lower() or "episode of tb" in r.lower() for r in risks_list)
        is_smoker = any("smoking" in r.lower() or "smoker" in r.lower() for r in risks_list)
        
        has_hrg = is_elderly or is_malnourished or is_contact or is_diabetes or is_past_tb or is_smoker
        
        # 4. Campaign period gate
        bcg_criteria_str = bcg_eligibility_criteria or ""
        has_bcg_criteria = len([c.strip() for c in bcg_criteria_str.split(",") if c.strip()]) > 0
        eligible_bcg_campaign = True if (eligible_bcg_campaign_raw in [True, "Yes", "true", "True", 1] and has_bcg_criteria) else False
        
        eligible = is_adult and has_hrg and eligible_bcg_campaign
        
        match_hrg = "None"
        if eligible:
            if is_past_tb:
                match_hrg = "Past TB"
            elif is_contact:
                match_hrg = "Close Contact"
            elif is_diabetes:
                match_hrg = "Diabetes"
            elif is_malnourished:
                match_hrg = f"Malnourished (BMI < {settings.bmi_threshold})"
            elif is_elderly:
                match_hrg = f"Elderly (Age >= {settings.age_threshold})"
            elif is_smoker:
                match_hrg = "History of smoking tobacco"
            else:
                match_hrg = "Target High Risk Group"
        else:
            reasons = []
            if not is_adult:
                reasons.append("Participant must be an adult (age >= 18 years)")
            if not has_hrg:
                reasons.append("Does not match any Target High Risk Group (HRG)")
            if not eligible_bcg_campaign:
                reasons.append("Not eligible for BCG vaccine during campaign period")
            match_hrg = " & ".join(reasons)
            
        return eligible, match_hrg, match_hrg

    @classmethod
    def evaluate_classification(cls, participant_data):
        """
        Server-side validation/audit of cohort classification.
        Recomputes classification and classification_reason based on clinical metrics.
        Returns a tuple: (classification, classification_reason)
        """
        import json
        from django.utils import timezone
        
        # 1. Evaluate basic eligibility
        eligible, match_hrg, hrg_reason = cls.evaluate_eligibility(participant_data)
        
        if not eligible:
            return "Not Eligible", "Participant is ineligible under screening criteria."
            
        consent = participant_data.get("consent", "Yes")
        if consent == "No":
            return "Excluded", "Excluded from Study: Informed consent not provided"

        # TPT cohort check: If TPT == Yes, participant is routed to TptIndividual irrespective of BCG or Case/Control/Pending/Excluded status
        tpt_undergone = participant_data.get("tpt_undergone", "No")
        if tpt_undergone == "Yes":
            return "TPT", "Eligible for TPT Cohort: Individual has undergone TB Preventive Treatment (TPT)"

        # Parse ptb_test_details and eptb_details to determine mctb, cxr, and eptb_status
        ptb_details_raw = participant_data.get("ptb_test_details", "{}")
        try:
            ptb_details = json.loads(ptb_details_raw) if isinstance(ptb_details_raw, str) else (ptb_details_raw or {})
        except Exception:
            ptb_details = {}
            
        result_details = ptb_details.get("result_details", {}) if isinstance(ptb_details.get("result_details"), dict) else {}
        cxr_details = ptb_details.get("cxr_details", {}) if isinstance(ptb_details.get("cxr_details"), dict) else {}

        undergone_testing = ptb_details.get("undergone_testing", "No")
        result_availability = ptb_details.get("result_availability", "")
        final_interpretation = result_details.get("final_interpretation") or ptb_details.get("final_interpretation", "")
        naat_status = ptb_details.get("naat_status") or participant_data.get("ptb_test_result", "")
        cxr_result = cxr_details.get("cxr_result") or ptb_details.get("cxr_result", "")
        cxr_status = cxr_details.get("cxr_status") or ptb_details.get("cxr_status", "")
        cxr_done = cxr_details.get("cxr_done") or ptb_details.get("cxr_done", "")
        
        mctb = "PENDING"
        if undergone_testing in ["No", "Yes, waiting for results"] or result_availability == "Absent" or naat_status == "Pending/Referral":
            effective_naat = "Pending"
        else:
            effective_naat = (final_interpretation or naat_status or "").strip()
        if effective_naat:
            val = effective_naat.upper()
            if "MTB NOT DETECTED" in val or val in ["NEGATIVE", "NOT DETECTED"] or ("NEGATIVE" in val and "POSITIVE" not in val and "DETECTED" not in val):
                mctb = "NEGATIVE"
            elif "MTB DETECTED" in val or "POSITIVE" in val or "RIF RESISTANT" in val or "RIF SENSITIVE" in val:
                mctb = "POSITIVE"
            elif "RIF NOT DETECTED" in val or "RIF NEGATIVE" in val:
                mctb = "NEGATIVE"
            else:
                mctb = "PENDING"
        elif undergone_testing == "No":
            mctb = "PENDING"
        else:
            mctb = "PENDING"
                    
        # Determine CXR status independently of PTB sputum testing
        effective_cxr_result = (cxr_result or cxr_status or "").strip()
        is_asymptomatic = participant_data.get("symptoms") == "Asymptomatic" or not participant_data.get("symptoms")
        if cxr_done == "Yes":
            if "Suggestive of TB" in effective_cxr_result:
                cxr = "SUGGESTIVE_OF_TB"
            elif "Abnormal (Non-TB)" in effective_cxr_result:
                cxr = "ABNORMAL_NON_TB"
            elif "Normal" in effective_cxr_result:
                cxr = "NORMAL"
            else:
                cxr = "PENDING"
        elif cxr_done == "No" or cxr_status == "Not Done":
            cxr = "NOT_DONE"
        else:
            cxr = "PENDING"
                
        # EPTB symptoms & status
        eptb_details_raw = participant_data.get("eptb_details", "{}")
        try:
            eptb_answers = json.loads(eptb_details_raw) if isinstance(eptb_details_raw, str) else (eptb_details_raw or {})
        except Exception:
            eptb_answers = {}
            
        has_eptb_symptoms = False
        if isinstance(eptb_answers, dict):
            for k, v in eptb_answers.items():
                if k.startswith("eptb_q") and k.endswith("a") and v == "Yes":
                    has_eptb_symptoms = True
                    break
                if k in ["eptb_q7", "eptb_q8", "eptb_q9", "eptb_q10", "eptb_q11"] and v == "Yes":
                    has_eptb_symptoms = True
                    break
                    
        eptb_symptoms_val = "YES" if has_eptb_symptoms else "NO"
        
        eptb_status = "NEGATIVE"
        pending_sites = []
        if has_eptb_symptoms and isinstance(eptb_answers, dict):
            any_performed = False
            any_pending = False
            any_positive = False
            for k, v in eptb_answers.items():
                if k.startswith("eptb_investigation_") and k.endswith("_performed") and v == "Yes":
                    any_performed = True
                    base_key = k[:-10]
                    result_val = (eptb_answers.get(f"{base_key}_final_interpretation") or eptb_answers.get(f"{base_key}_result_findings") or "").strip()
                    res_upper = result_val.upper()
                    if not result_val or "PENDING" in res_upper:
                        any_pending = True
                        site_name = base_key.replace("eptb_investigation_", "").replace("_", " ").title()
                        pending_sites.append(site_name)
                    elif "NOT DETECTED" in res_upper or "NEGATIVE" in res_upper or "NORMAL" in res_upper:
                        pass
                    elif "POSITIVE" in res_upper or "SUGGESTIVE" in res_upper or "DETECTED" in res_upper or "GROWTH OF" in res_upper:
                        any_positive = True
            if any_positive:
                eptb_status = "POSITIVE"
            elif any_pending:
                eptb_status = "PENDING"
            elif any_performed:
                eptb_status = "NEGATIVE"
            else:
                eptb_status = "PENDING"
                pending_sites.append("presumptive EPTB investigation")
                
        classification = "Pending"
        classification_reason = "One or more required investigation results are pending."
        
        is_completely_uninvestigated = (
            (cxr_done == "No" or cxr_status == "Not Done") and
            (undergone_testing == "No" and is_asymptomatic) and
            (eptb_symptoms_val == "NO")
        )

        if mctb == "POSITIVE" or cxr == "SUGGESTIVE_OF_TB" or eptb_status == "POSITIVE":
            classification = "Case"
            if mctb == "POSITIVE" and cxr == "SUGGESTIVE_OF_TB":
                classification_reason = "MCTB Positive and CXR suggestive of TB"
            elif mctb == "POSITIVE" and cxr == "NORMAL":
                classification_reason = "MCTB Positive and Normal CXR"
            elif mctb == "POSITIVE":
                classification_reason = "MCTB Positive"
            elif cxr == "SUGGESTIVE_OF_TB" and mctb == "NEGATIVE":
                classification_reason = "CXR suggestive of TB with MCTB Negative"
            elif cxr == "SUGGESTIVE_OF_TB":
                classification_reason = "Chest X-Ray suggestive of TB"
            else:
                classification_reason = "EPTB Investigation Positive"
        elif cxr == "ABNORMAL_NON_TB" and mctb == "NEGATIVE" and (eptb_symptoms_val == "NO" or eptb_status == "NEGATIVE"):
            classification = "Excluded"
            classification_reason = "Abnormal CXR not suggestive of TB with NAAT Negative and Negative EPTB status"
        elif is_completely_uninvestigated:
            classification = "Excluded"
            classification_reason = "Excluded from Study: No clinical investigations or active symptoms (CXR not done, PTB not tested/asymptomatic, EPTB not tested/asymptomatic)"
        elif cxr == "NORMAL" and mctb == "NEGATIVE" and (eptb_symptoms_val == "NO" or (eptb_symptoms_val == "YES" and eptb_status == "NEGATIVE")):
            classification = "Control"
            if eptb_symptoms_val == "YES" and eptb_status == "NEGATIVE":
                classification_reason = "Normal CXR, Negative NAAT, and EPTB investigations confirmed negative"
            else:
                classification_reason = "Normal CXR, Negative NAAT, and Negative EPTB status"
            
        if classification == "Pending" and classification_reason == "One or more required investigation results are pending.":
            pending_list = []
            if mctb == "PENDING":
                if undergone_testing == "No":
                    pending_list.append("NAAT (MCTB) is pending because clinical testing has not been undergone")
                else:
                    pending_list.append("NAAT (MCTB) is pending because test result is blank or not recorded")
            if cxr in ["PENDING", "NOT_DONE"]:
                if cxr_done == "No":
                    pending_list.append("Chest X-Ray has not been performed")
                elif not effective_cxr_result:
                    pending_list.append("Chest X-Ray is pending because interpretation findings are blank or not recorded")
                else:
                    pending_list.append("Chest X-Ray investigation is pending")
            if eptb_status == "PENDING":
                if pending_sites:
                    pending_list.append(f"EPTB is pending because investigation results are not recorded for {', '.join(pending_sites)}")
                else:
                    pending_list.append("EPTB is pending because one or more investigation findings are blank or not recorded")
            
            if pending_list:
                classification_reason = "One or more required investigation results are pending: " + "; ".join(pending_list) + "."
                
        return classification, classification_reason

