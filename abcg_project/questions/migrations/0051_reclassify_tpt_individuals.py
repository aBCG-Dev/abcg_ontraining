import json
from django.db import migrations, models


def _evaluate_tpt_clinical_classification(rec):
    """Evaluate Case / Control / Pending / Excluded for existing TptIndividual records."""
    if not getattr(rec, "eligible", True):
        return "Not Eligible", "Participant is ineligible under screening criteria."

    if (getattr(rec, "consent", "") or "").strip() == "No":
        return "Excluded", "Excluded from Study: Informed consent not provided"

    try:
        ptb_details = json.loads(rec.ptb_test_details) if getattr(rec, "ptb_test_details", None) else {}
        if not isinstance(ptb_details, dict):
            ptb_details = {}
    except Exception:
        ptb_details = {}

    try:
        eptb_answers = json.loads(rec.eptb_details) if getattr(rec, "eptb_details", None) else {}
        if not isinstance(eptb_answers, dict):
            eptb_answers = {}
    except Exception:
        eptb_answers = {}

    result_details = ptb_details.get("result_details", {}) if isinstance(ptb_details.get("result_details"), dict) else {}
    cxr_details = ptb_details.get("cxr_details", {}) if isinstance(ptb_details.get("cxr_details"), dict) else {}

    undergone_testing = (ptb_details.get("undergone_testing") or "No").strip()
    result_availability = (ptb_details.get("result_availability") or "").strip()
    test_type = (ptb_details.get("test_type") or getattr(rec, "ptb_test_type", "") or "").strip()
    final_interpretation = (result_details.get("final_interpretation") or ptb_details.get("final_interpretation") or "").strip()
    naat_status = (ptb_details.get("naat_status") or getattr(rec, "ptb_test_result", "") or "").strip()
    cxr_result = (cxr_details.get("cxr_result") or ptb_details.get("cxr_result") or "").strip()
    cxr_status = (cxr_details.get("cxr_status") or ptb_details.get("cxr_status") or "").strip()
    cxr_done = (cxr_details.get("cxr_done") or ptb_details.get("cxr_done") or "").strip()

    if not cxr_done:
        if cxr_result or cxr_status in ["Normal", "Suggestive of TB", "Abnormal (Non-TB)"]:
            cxr_done = "Yes"
        else:
            cxr_done = "No"

    if undergone_testing == "No" or naat_status == "Pending/Referral" or result_availability == "Absent" or undergone_testing == "Yes, waiting for results":
        effective_naat = "Pending"
    else:
        effective_naat = (final_interpretation or naat_status or "").strip()

    mctb = "PENDING"
    if effective_naat:
        val = effective_naat.upper()
        if "MTB NOT DETECTED" in val or val in ["NEGATIVE", "NOT DETECTED", "NO GROWTH"] or ("NEGATIVE" in val and "POSITIVE" not in val and "DETECTED" not in val) or ("NO GROWTH" in val and "GROWTH OF" not in val):
            mctb = "NEGATIVE"
        elif "DETECTED" in val or "POSITIVE" in val or "RIF RESISTANT" in val or "RIF SENSITIVE" in val or "GROWTH OF" in val:
            mctb = "POSITIVE"
        elif "RIF NOT DETECTED" in val or "RIF NEGATIVE" in val:
            mctb = "NEGATIVE"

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

    symptoms_str = (getattr(rec, "symptoms", "") or "").strip()
    is_asymptomatic = (symptoms_str == "Asymptomatic" or not symptoms_str)

    has_eptb_symptoms = False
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
    if has_eptb_symptoms:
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
                    pending_sites.append(base_key.replace("eptb_investigation_", "").replace("_", " ").title())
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

    is_histopathology_positive = False
    if test_type in ["Histopathology", "Cytopathology"] and effective_naat:
        val_h = effective_naat.upper()
        if any(tok in val_h for tok in ["POSITIVE", "SUGGESTIVE", "CASEATING", "GRANULOMA", "DETECTED"]):
            is_histopathology_positive = True

    is_microbiological_case = (mctb == "POSITIVE")
    is_clinical_case = (not is_microbiological_case) and (cxr == "SUGGESTIVE_OF_TB" or eptb_status == "POSITIVE" or is_histopathology_positive)
    is_case = is_microbiological_case or is_clinical_case

    if is_case:
        if is_microbiological_case:
            if cxr == "SUGGESTIVE_OF_TB":
                reason = "Microbiologically confirmed TB case: MCTB Positive and CXR suggestive of TB"
            elif cxr == "NORMAL":
                reason = "Microbiologically confirmed TB case: MCTB Positive and Normal CXR"
            else:
                reason = "Microbiologically confirmed TB case: MCTB Positive"
        elif cxr == "SUGGESTIVE_OF_TB" and mctb == "NEGATIVE":
            reason = "Clinically diagnosed TB case: CXR suggestive of TB with MCTB Negative"
        elif cxr == "SUGGESTIVE_OF_TB":
            reason = "Clinically diagnosed TB case: Chest X-Ray suggestive of TB"
        elif eptb_status == "POSITIVE":
            reason = "Clinically diagnosed TB case: EPTB Investigation Positive"
        else:
            reason = "Clinically diagnosed TB case: Histopathology Investigation Positive"
        return "Case", reason

    if cxr == "ABNORMAL_NON_TB" and mctb == "NEGATIVE" and (eptb_symptoms_val == "NO" or eptb_status == "NEGATIVE"):
        return "Excluded", "Abnormal CXR not suggestive of TB with NAAT Negative and Negative EPTB status"

    if (cxr_done == "No" or cxr_status == "Not Done") and (undergone_testing == "No" and is_asymptomatic) and eptb_symptoms_val == "NO":
        return "Excluded", "Excluded from Study: No clinical investigations or active symptoms (CXR not done, PTB not tested/asymptomatic, EPTB not tested/asymptomatic)"

    if cxr == "NORMAL" and mctb == "NEGATIVE" and (eptb_symptoms_val == "NO" or (eptb_symptoms_val == "YES" and eptb_status == "NEGATIVE")):
        if eptb_symptoms_val == "YES" and eptb_status == "NEGATIVE":
            return "Control", "Normal CXR, Negative NAAT, and EPTB investigations confirmed negative"
        return "Control", "Normal CXR, Negative NAAT, and Negative EPTB status"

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
        reason = "One or more required investigation results are pending: " + "; ".join(pending_list) + "."
    else:
        reason = "One or more required investigation results are pending."
    return "Pending", reason


def reclassify_existing_tpt_individuals(apps, schema_editor):
    TptIndividual = apps.get_model("questions", "TptIndividual")
    for rec in TptIndividual.objects.filter(classification__in=["TPT", "TPT+BCG", ""]):
        new_cls, new_reason = _evaluate_tpt_clinical_classification(rec)
        rec.classification = new_cls
        rec.classification_reason = new_reason
        rec.save(update_fields=["classification", "classification_reason"])


class Migration(migrations.Migration):

    dependencies = [
        ("questions", "0050_add_widow_marital_status"),
    ]

    operations = [
        migrations.AlterField(
            model_name="tptindividual",
            name="classification",
            field=models.CharField(default="Pending", max_length=25),
        ),
        migrations.RunPython(reclassify_existing_tpt_individuals, migrations.RunPython.noop),
    ]
