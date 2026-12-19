"""
Pure-Python participant eligibility and clinical classification core.

Shared by both `questions.views` and `central_backend.api.eligibility` so
classification rules stay consistent without cross-app Django model imports.
"""

import datetime as _dt
import json
import re


def _today_date():
    """Return local date using Django timezone when available, else system date."""
    try:
        from django.utils import timezone as _tz
        return _tz.localdate()
    except Exception:
        return _dt.date.today()


def _parse_json_dict(raw):
    """Safely parse a JSON object string or dict into a dict."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _split_csv_or_list(raw):
    """Normalize a list/tuple or comma-separated string into stripped items."""
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    if raw is None:
        return []
    return [x.strip() for x in str(raw).split(",") if x.strip()]


def evaluate_eligibility_core(participant_data, bmi_threshold=18.0, age_threshold=60):
    """
    Evaluate study eligibility gates for a participant payload.
    Returns (eligible: bool, match_hrg: str, reason: str).
    """
    age = participant_data.get("age", 0)
    bmi_raw = participant_data.get("bmi", 0.0)
    risk_factors = participant_data.get("risk_factors", "")
    eligible_bcg_campaign_raw = participant_data.get("eligible_bcg_campaign", "Yes")
    bcg_eligibility_criteria = participant_data.get("bcg_eligibility_criteria", "")

    risks_list = _split_csv_or_list(risk_factors)
    bcg_criteria_list = _split_csv_or_list(bcg_eligibility_criteria)
    # Derive HRG flags from bcg_eligibility_criteria if risk_factors is blank/omitted
    effective_hrgs = risks_list if risks_list else bcg_criteria_list

    try:
        age_val = int(age or 0)
    except (TypeError, ValueError):
        age_val = 0

    try:
        bmi_val = float(bmi_raw or 0.0)
    except (TypeError, ValueError):
        bmi_val = 0.0

    dob_age = None
    dob_raw = participant_data.get("dob")
    if dob_raw:
        try:
            dob_d = dob_raw if isinstance(dob_raw, _dt.date) else _dt.datetime.strptime(str(dob_raw)[:10], "%Y-%m-%d").date()
            enroll_raw = participant_data.get("date_enroll")
            ref_d = _today_date()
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
    is_elderly = age_val >= age_threshold or any(
        "60 years" in r.lower() or "elderly" in r.lower() for r in effective_hrgs
    )

    # 2. BMI Gate (require positive recorded BMI so missing 0.0 is not treated as malnourished)
    is_malnourished = (0 < bmi_val < bmi_threshold) or any(
        "less than 18" in r.lower()
        or "bmi < 18" in r.lower()
        or "bmi <18" in r.lower()
        or "malnourished" in r.lower()
        or "undernourished" in r.lower()
        for r in effective_hrgs
    )

    # 3. Comorbidities & other HRGs
    is_contact = any("contact" in r.lower() for r in effective_hrgs)
    is_diabetes = any("diabetes" in r.lower() for r in effective_hrgs)
    is_past_tb = any(
        "past history" in r.lower()
        or "episode of tb" in r.lower()
        or "past tb" in r.lower()
        or "previous tb" in r.lower()
        for r in effective_hrgs
    )
    is_smoker = any("smoking" in r.lower() or "smoker" in r.lower() for r in effective_hrgs)

    has_hrg = is_elderly or is_malnourished or is_contact or is_diabetes or is_past_tb or is_smoker

    # 4. Campaign period gate
    has_bcg_criteria = len(bcg_criteria_list) > 0
    eligible_bcg_campaign = (
        eligible_bcg_campaign_raw in [True, "Yes", "true", "True", 1]
        and has_bcg_criteria
    )

    eligible = is_adult and has_hrg and eligible_bcg_campaign

    if eligible:
        if is_past_tb:
            match_hrg = "Past TB"
        elif is_contact:
            match_hrg = "Close Contact"
        elif is_diabetes:
            match_hrg = "Diabetes"
        elif is_malnourished:
            match_hrg = f"Malnourished (BMI < {bmi_threshold})"
        elif is_elderly:
            match_hrg = f"Elderly (Age >= {age_threshold})"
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


def _parse_naat_mctb(effective_naat):
    """Classify microbiological NAAT/culture interpretation as NEGATIVE, POSITIVE, or PENDING."""
    if not effective_naat:
        return "PENDING"
    val = effective_naat.strip().upper()
    if "INVALID" in val or "INDETERMINATE" in val or val in ("PENDING", "PENDING/REFERRAL"):
        return "PENDING"
    if (
        "MTB NOT DETECTED" in val
        or val in ("NEGATIVE", "NOT DETECTED", "NO GROWTH")
        or ("NO GROWTH" in val and "GROWTH OF" not in val)
        or ("NEGATIVE" in val and "POSITIVE" not in val and "DETECTED" not in val)
        or (
            "NOT DETECTED" in val
            and "MTB DETECTED" not in val
            and "POSITIVE" not in val
            and "RESISTANCE DETECTED" not in val
            and "RIF RESIST" not in val
            and "RIF SENSITIVE" not in val
        )
    ):
        return "NEGATIVE"
    if (
        "MTB DETECTED" in val
        or "DETECTED" in val
        or "POSITIVE" in val
        or "RIF RESIST" in val
        or "RIF SENSITIVE" in val
        or "GROWTH OF" in val
    ):
        return "POSITIVE"
    if "RIF NOT DETECTED" in val or "RIF NEGATIVE" in val:
        return "NEGATIVE"
    return "PENDING"


def _is_histopathology_positive(test_type, effective_naat):
    """Return True if histopathology/cytopathology result indicates TB without false non-caseating matches."""
    if test_type not in ("Histopathology", "Cytopathology") or not effective_naat:
        return False
    val_h = effective_naat.strip().upper()
    if "NOT DETECTED" in val_h or val_h in ("NEGATIVE", "NORMAL"):
        return False
    # Strip negations before checking keywords so "NON-CASEATING" does not match "CASEATING"
    clean_h = re.sub(r"\bNON[-\s]+CASEATING\b", "", val_h)
    clean_h = re.sub(r"\bNO\s+GRANULOMA\b", "", clean_h)
    return any(
        tok in clean_h
        for tok in ("POSITIVE", "SUGGESTIVE", "CASEATING", "GRANULOMA", "DETECTED")
    )


def _evaluate_eptb(eptb_answers):
    """Evaluate EPTB symptom presence, overall EPTB status, and any pending site names."""
    has_eptb_symptoms = False
    if isinstance(eptb_answers, dict):
        for k, v in eptb_answers.items():
            if k.startswith("eptb_q") and k.endswith("a") and v == "Yes":
                has_eptb_symptoms = True
                break
            if k in ("eptb_q7", "eptb_q8", "eptb_q9", "eptb_q10", "eptb_q11") and v == "Yes":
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
                result_val = (
                    eptb_answers.get(f"{base_key}_final_interpretation")
                    or eptb_answers.get(f"{base_key}_result_findings")
                    or ""
                ).strip()
                res_upper = result_val.upper()
                site_name = base_key.replace("eptb_investigation_", "").replace("_", " ").title()

                if not result_val or "PENDING" in res_upper or "INVALID" in res_upper or "INDETERMINATE" in res_upper:
                    any_pending = True
                    pending_sites.append(site_name)
                elif (
                    "NOT DETECTED" in res_upper
                    or "NOT SUGGESTIVE" in res_upper
                    or "NEGATIVE" in res_upper
                    or "ABNORMAL (NON-TB)" in res_upper
                    or "NORMAL" in res_upper
                    or ("NO GROWTH" in res_upper and "GROWTH OF" not in res_upper)
                ):
                    continue
                elif (
                    "POSITIVE" in res_upper
                    or "SUGGESTIVE" in res_upper
                    or "DETECTED" in res_upper
                    or "GROWTH OF" in res_upper
                    or "CASEATING" in re.sub(r"\bNON[-\s]+CASEATING\b", "", res_upper)
                ):
                    any_positive = True
                else:
                    # Unrecognized non-empty result (e.g., "Inconclusive", "Other (...)") -> Pending
                    any_pending = True
                    pending_sites.append(site_name)

        if any_positive:
            eptb_status = "POSITIVE"
        elif any_pending:
            eptb_status = "PENDING"
        elif any_performed:
            eptb_status = "NEGATIVE"
        else:
            eptb_status = "PENDING"
            pending_sites.append("presumptive EPTB investigation")

    return eptb_symptoms_val, eptb_status, pending_sites


def classify_clinical_status(participant_data, eligible=True, is_asymptomatic_override=None):
    """
    Evaluate participant classification and reason according to PARTICIPANT_CLASSIFICATION_RULES.md.
    Returns (classification: str, classification_reason: str).
    """
    if not eligible:
        return "Not Eligible", "Participant is ineligible under screening criteria."

    consent = str(participant_data.get("consent", "Yes") or "").strip()
    if consent == "No":
        return "Excluded", "Excluded from Study: Informed consent not provided"

    ptb_details = _parse_json_dict(participant_data.get("ptb_test_details", "{}"))
    result_details = ptb_details.get("result_details") if isinstance(ptb_details.get("result_details"), dict) else {}
    cxr_details = ptb_details.get("cxr_details") if isinstance(ptb_details.get("cxr_details"), dict) else {}

    undergone_testing = (
        ptb_details.get("undergone_testing")
        or participant_data.get("undergone_testing")
        or "No"
    )
    result_availability = (
        ptb_details.get("result_availability")
        or participant_data.get("result_availability")
        or ""
    )
    final_interpretation = (
        result_details.get("final_interpretation")
        or ptb_details.get("final_interpretation")
        or participant_data.get("final_interpretation")
        or ""
    ).strip()
    naat_status = (
        ptb_details.get("naat_status")
        or participant_data.get("naat_status")
        or participant_data.get("ptb_test_result")
        or ""
    ).strip()
    test_type = (
        ptb_details.get("test_type")
        or participant_data.get("ptb_test_type")
        or participant_data.get("test_type")
        or ""
    ).strip()

    cxr_result = (
        cxr_details.get("cxr_result")
        or ptb_details.get("cxr_result")
        or participant_data.get("cxr_result")
        or ""
    ).strip()
    cxr_status = (
        cxr_details.get("cxr_status")
        or ptb_details.get("cxr_status")
        or participant_data.get("cxr_status")
        or ""
    ).strip()
    cxr_done = (
        cxr_details.get("cxr_done")
        or ptb_details.get("cxr_done")
        or participant_data.get("cxr_done")
        or ""
    ).strip()

    # Only force NAAT pending on Absent if no definitive interpretation/naat_status was provided
    has_definitive_naat = bool(
        final_interpretation
        or (naat_status and naat_status.lower() not in ("pending", "pending/referral"))
    )
    if (
        undergone_testing in ("No", "Yes, waiting for results")
        or naat_status == "Pending/Referral"
        or (result_availability == "Absent" and not has_definitive_naat)
    ):
        effective_naat = "Pending"
    else:
        effective_naat = (final_interpretation or naat_status or "").strip()

    mctb = _parse_naat_mctb(effective_naat)

    # Determine CXR status independently of PTB sputum testing
    effective_cxr_result = (cxr_result or cxr_status or "").strip()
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

    eptb_answers = _parse_json_dict(participant_data.get("eptb_details", "{}"))
    eptb_symptoms_val, eptb_status, pending_sites = _evaluate_eptb(eptb_answers)

    histopath_positive = _is_histopathology_positive(test_type, effective_naat)

    if is_asymptomatic_override is not None:
        is_asymptomatic = bool(is_asymptomatic_override)
    else:
        is_asymptomatic = str(participant_data.get("symptoms") or "").strip().lower() == "asymptomatic"

    is_microbiological_case = (mctb == "POSITIVE")
    is_clinical_case = (not is_microbiological_case) and (
        cxr == "SUGGESTIVE_OF_TB" or eptb_status == "POSITIVE" or histopath_positive
    )
    is_case = is_microbiological_case or is_clinical_case

    is_completely_uninvestigated = (
        (cxr_done == "No" or cxr_status == "Not Done")
        and (undergone_testing == "No" and is_asymptomatic)
        and (eptb_symptoms_val == "NO")
    )

    classification = "Pending"
    classification_reason = "One or more required investigation results are pending."

    if is_case:
        classification = "Case"
        if is_microbiological_case:
            if cxr == "SUGGESTIVE_OF_TB":
                classification_reason = "Microbiologically confirmed TB case: MCTB Positive and CXR suggestive of TB"
            elif cxr == "NORMAL":
                classification_reason = "Microbiologically confirmed TB case: MCTB Positive and Normal CXR"
            else:
                classification_reason = "Microbiologically confirmed TB case: MCTB Positive"
        else:
            if cxr == "SUGGESTIVE_OF_TB" and mctb == "NEGATIVE":
                classification_reason = "Clinically diagnosed TB case: CXR suggestive of TB with MCTB Negative"
            elif cxr == "SUGGESTIVE_OF_TB":
                classification_reason = "Clinically diagnosed TB case: Chest X-Ray suggestive of TB"
            elif eptb_status == "POSITIVE":
                classification_reason = "Clinically diagnosed TB case: EPTB Investigation Positive"
            else:
                classification_reason = "Clinically diagnosed TB case: Histopathology Investigation Positive"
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

    if classification == "Pending":
        pending_list = []
        if mctb == "PENDING":
            if undergone_testing == "No":
                pending_list.append("NAAT (MCTB) is pending because clinical testing has not been undergone")
            else:
                pending_list.append("NAAT (MCTB) is pending because test result is blank or not recorded")
        if cxr in ("PENDING", "NOT_DONE"):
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
