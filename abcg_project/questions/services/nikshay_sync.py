"""
Nikshay synchronization, payload mapping, and discrepancy checking service.

Handles:
- Sweeping cohort tables (Participant, TptIndividual, IneligibleIndividual) so any
  manually inserted or SQL-updated Nikshay IDs are queued in NikshayRecord.
- Normalizing real rows returned from Nikshay-Reporting.dbo.DRTBCaseData_V3_NIRD.
- Automatic comparison between returned Nikshay records and local aBCG fields
  (handling SQL NULLs gracefully without false positives).
- Idempotent ingestion of COMPLETED, NOT_FOUND, FAILED, PROCESSING, and PENDING updates.
"""

import re
from django.db.models import Q
from django.utils import timezone


def _clean_str(val):
    if val is None:
        return ""
    s = str(val).strip()
    if s.lower() in ("none", "null", "nan"):
        return ""
    return s


def _norm_compare(val):
    return re.sub(r"\s+", " ", _clean_str(val).lower())


def _norm_phone(val):
    digits = re.sub(r"\D", "", _clean_str(val))
    return digits[-10:] if len(digits) >= 10 else digits


def _coerce_int(val):
    if val is None or val == "":
        return None
    try:
        return int(float(str(val).strip()))
    except (TypeError, ValueError):
        return None


def _derive_naat_summary(payload):
    if _coerce_int(payload.get("CJ_NAAT_Resistant_ULT_ULTIMATE")) == 1:
        return "MTB Detected / Rif Resistant"
    if _coerce_int(payload.get("CJ_NAAT_Sensitive_ULT_ULTIMATE")) == 1:
        return "MTB Detected / Rif Sensitive"
    if _coerce_int(payload.get("Naat_Negative_Status")) == 1:
        return "Negative"
    if _coerce_int(payload.get("Naat_Offered")) == 1:
        return "Offered / Pending Result"
    return ""


def _derive_xray_summary(payload):
    if _coerce_int(payload.get("CJ_X_RAY_Positive_ULT_ULTIMATE")) == 1:
        return "Suggestive of TB"
    if _coerce_int(payload.get("CJ_X_RAY_Negative_ULT_ULTIMATE")) == 1 or _coerce_int(payload.get("X_Ray_Negative_Status")) == 1:
        return "Normal / Negative"
    if _coerce_int(payload.get("X_Ray_Offered")) == 1:
        return "Offered / Pending"
    return ""


def _derive_microscopy_summary(payload):
    if _coerce_int(payload.get("CJ_Microscopy_FinalInterpretation_Positive_Final")) == 1:
        return "Positive"
    if _coerce_int(payload.get("Microscopy_Negative_Status")) == 1:
        return "Negative"
    if _coerce_int(payload.get("Microscopy_Offered")) == 1:
        return "Offered / Pending"
    return ""


def _derive_tb_classification(payload):
    site = _clean_str(payload.get("SiteOfDisease"))
    ep_site = _clean_str(payload.get("EPSite"))
    dstb_drtb = _clean_str(payload.get("DSTB_DRTB"))
    parts = []
    if site:
        low = site.lower()
        if "extra" in low or "ep" == low:
            parts.append(f"EPTB ({ep_site})" if ep_site else "EPTB")
        elif "pulmonary" in low or low == "ptb":
            parts.append("PTB")
        else:
            parts.append(site)
    if dstb_drtb:
        parts.append(dstb_drtb)
    return " · ".join(parts)


def _is_sentinel_placeholder_date(col_name, val):
    """Nikshay ETL writes 2036-xx-xx placeholder dates into CJ_Min_Date_* when no test occurred."""
    s = _clean_str(val)
    if not s or not str(col_name).startswith("CJ_Min_Date"):
        return False
    m = re.match(r"^(\d{4})-", s)
    if m and int(m.group(1)) >= 2035:
        return True
    return False


NIRD_ALL_COLUMNS = (
    "Id", "Episode_ID",
    "Current_Spectrum_State_Id", "Current_Spectrum_State",
    "Current_Spectrum_District_Id", "Current_Spectrum_District",
    "Current_Spectrum_TBU_Id", "Current_Spectrum_TBU",
    "Current_Spectrum_HF_Id", "Current_Spectrum_HF", "Current_Spectrum_HF_Type",
    "IsCurrent_Spectrum_Medical_College", "IsCurrent_Spectrum_HWC",
    "Current_Spectrum_Parent_PHI_ID", "Current_Spectrum_HWC",
    "Diagnosing_Spectrum_State_Id", "Diagnosing_Spectrum_State",
    "Diagnosing_Spectrum_District_Id", "Diagnosing_Spectrum_District",
    "Diagnosing_Spectrum_TBU_Id", "Diagnosing_Spectrum_TBU",
    "Diagnosing_Spectrum_HF_Id", "Diagnosing_Spectrum_HF", "Diagnosis_Spectrum_HF_Type",
    "IsDiagnosing_Spectrum_Medical_College", "IsDiagnosing_Spectrum_HWC",
    "Modified_Diag_Spectrum_HF_Type",
    "Enrolment_Spectrum_State_Id", "Enrolment_Spectrum_State",
    "Enrolment_Spectrum_District_Id", "Enrolment_Spectrum_District",
    "Enrolment_Spectrum_TBU_Id", "Enrolment_Spectrum_TBU",
    "Enrolment_Spectrum_HF_Id", "Enrolment_Spectrum_HF", "Enrolment_Spectrum_HF_Type",
    "IsEnrolment_Spectrum_Medical_College",
    "Residence_Spectrum_State_Id", "Residence_Spectrum_State",
    "Residence_Spectrum_District_Id", "Residence_Spectrum_District",
    "Residence_Spectrum_TBU_Id", "Residence_Spectrum_TBU",
    "Residence_Spectrum_HF_Id", "Residence_Spectrum_HF", "Residence_Spectrum_HF_Type",
    "HierarchyMapping_Diagnosed", "HierarchyMapping_Current",
    "HierarchyMapping_Enrollment", "HierarchyMapping_Residence",
    "Year_ART_Initiation", "Patient_Name", "Type_Of_Case", "DSTB_DRTB", "TypeOfPatient",
    "DiagnosisBasis", "Age", "Age_Group", "Gender", "Height", "Weight", "Keypopulation",
    "SiteOfDisease", "TreatmentType", "DiagBasisType", "HIVTestStatus", "RegimenType",
    "Stage", "DiabetesStatus", "CONJOINT_Initial_mWRD",
    "RegistrationDate", "DiagnosisDate", "DiagnosisDate_Updated",
    "Treatment_Initiation_Date", "Treatment_Outcome", "Treatment_Outcome_Date",
    "Caselabel", "Instance", "Modified_Instance",
    "CJ_MICRO_CONFIRMED_ULT", "CJ_MC_ULTIMATE", "CJ_Initial_mWRD",
    "CJ_RIF_AVAILABLE_ULTIMATE", "CJ_RIF_RESISTANCE_ULTIMATE", "CJ_RIF_SENSITIVE_ULTIMATE",
    "CJ_INH_AVAILABLE_ULTIMATE", "CJ_INH_RESISTANCE_ULTIMATE", "CJ_INH_SENSITIVE_ULTIMATE",
    "CJ_FQ_AVAILABLE_ULTIMATE", "CJ_FQ_RESISTANCE_ULTIMATE", "CJ_FQ_SENSITIVE_ULTIMATE",
    "CJ_SLI_AVAILABLE_ULTIMATE", "CJ_SLI_RESISTANCE_ULTIMATE", "CJ_SLI_SENSITIVE_ULTIMATE",
    "CJ_BDQ_RESISTANCE_ULTIMATE", "CJ_BDQ_SENSITIVE_ULTIMATE",
    "CJ_LZD_RESISTANCE_ULTIMATE", "CJ_LZD_SENSITIVE_ULTIMATE",
    "CJ_RR_MDR_EXCLUDING_PREXDR_XDR", "CJ_RR_WITH_PREXDR_XDR_PATTERN",
    "CJ_PREXDR_XDR_ONLY_FQ", "CJ_XDR_FQ_BDQ_LZD", "CJ_H_MONOPOLY",
    "CJ_RR_WITH_INH_RESISTANCE", "CJ_RR_WITH_INH_SENSITIVE",
    "CJ_RS_WITH_INH_SENSITIVE", "CJ_RS_WITH_INH_RESISTANT",
    "CJ_RR_AVAILABLE_WITH_INH_AVAILABLE", "CJ_RS_WITH_INH_AVAILABLE",
    "CJ_FQ_AVAILABLE_IN_RIF_RESISTANT", "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDRES_BDQ_RES",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZD_BDQ_RES_OR_SEN",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDRES_OR_BDQ_RES",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDRES_BDQ_SEN",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDRES_BDQ_UNKNOWN",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDSEN_BDQ_RES",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDSEN_BDQ_SEN",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDSEN_BDQ_UNKNOWN",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDUNKNOWN_BDQ_RES",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDUNKNOWN_BDQ_SEN",
    "CJ_FQ_RESISTANT_IN_RIF_RESISTANT_CASES_WITH_LZDUNKNOWN_BDQ_UNKNOWN",
    "CJ_BDQ_RESISTANT_IN_RIF_RESISTANT_CASES",
    "CJ_LZD_RESISTANT_IN_RIF_RESISTANT_CASES",
    "CJ_PMDT_WITHOUT_DST",
    "CJ_Min_Date_RIF_AVAILABLE_RAPID_ULT", "CJ_Min_Date_INH_AVAILABLE_ULT",
    "CJ_Min_Date_FQ_AVAILABLE_ULT", "CJ_Min_DateSLLPA_AVAILABLE_OLD_ULT",
    "CJ_Min_Date_RIF_RESISTANT_RAPID_ULT", "CJ_Min_Date_FLLPA_ULT",
    "CJ_Min_Date_RIF_SENSITIVE_RAPID_ULT", "CJ_Min_Date_INH_SENSITIVE_ULT",
    "CJ_Min_Date_INH_RESISTANT_ULT", "CJ_Min_Date_FQ_RESISTANT_ULT",
    "CJ_Min_Date_SLLPA_ULT", "CJ_Min_Date_FQ_RESISTANT_RAPID_ULT",
    "CJ_Min_Date_FQ_SENSITIVE_ULT", "CJ_Min_Date_FQ_SENSITIVE_RAPID_ULT",
    "CJ_Min_Date_DST_Valid_ULT", "CJ_Min_Date_NAAT_ULT",
    "CJ_Min_DateBacConfirmed_ULT", "CJ_Min_Date_IGRA_TST_Positive_ULT",
    "CJ_Min_Date_IGRA_TST_Negative_ULT", "CJ_Min_Date_X_Ray_Positive_ULT",
    "CJ_Min_Date_Other_Positive_ULT", "CJ_Min_Date_X_Ray_Negative_ULT",
    "CJ_Min_Date_Other_Negative_ULT", "CJ_Min_Date_NAAT_Resistant_ULT",
    "CJ_Min_Date_NAAT_Sensitive_ULT", "CJ_Min_Date_FLLPA_INH_SENSITIVE_ULT",
    "CJ_Min_Date_FLLPA_INH_RESISTANT_ULT", "CJ_Min_Date_DST_H_Susceptible_ULT",
    "CJ_Min_Date_DST_H_Resistant_ULT", "CJ_Min_Date_DST_FQ_Resistant_ULT",
    "CJ_Min_Date_DST_FQ_Susceptible_ULT",
    "CJ_IGRA_TST_Positive_ULT_ULTIMATE", "CJ_IGRA_TST_Negative_ULT_ULTIMATE",
    "CJ_X_RAY_Positive_ULT_ULTIMATE", "CJ_X_RAY_Negative_ULT_ULTIMATE",
    "CJ_OTHER_Positive_ULT_ULTIMATE", "CJ_OTHER_Negative_ULT_ULTIMATE",
    "CJ_FLLPA_Resistant_ULT_ULTIMATE", "CJ_FLLPA_Sensitive_ULT_ULTIMATE",
    "CJ_SLLPA_Resistant_ULT_ULTIMATE", "CJ_SLLPA_Sensitive_ULT_ULTIMATE",
    "CJ_NAAT_Resistant_ULT_ULTIMATE", "CJ_NAAT_Sensitive_ULT_ULTIMATE",
    "TypeOfTreatment", "TypeOfCase_New", "TobaccoType", "HoAlcoholIntake", "otherComorbidity",
    "SPECTRUM_PRESUMPTIVE_FROM_DATE", "SPECTRUM_PRESUMPTIVE_TILL_DATE",
    "SPECTRUM_DIAGNOSIS_DATE", "SPECTRUM_ENROLLMENT_DATE",
    "SPECTRUM_CURRENT_PHI_ID", "SPECTRUM_RESIDENCE_PHI_ID",
    "SPECTRUM_TREATMENT_INITIATION_DATE", "SPECTRUM_DIAG_HF",
    "SPECTRUM_ENROLLMENT_HF", "SPECTRUM_Caselabel",
    "EPSite", "DateOf_HIVTesting", "PIDNumber", "DateOf_CPTDelivered",
    "CurrentTobaccoUser", "LinkedForCessation", "LinkedForDeaddiction",
    "Covid19Status", "PregnancyStatus",
    "IsEnrollment_Spectrum_HWC", "IsResidence_Spectrum_HWC",
    "SpectrumModifiedDiagFacility", "SpectrumModifiedDiagFacility_State_Id",
    "SpectrumModifiedDiagFacility_State", "SpectrumModifiedDiagFacility_District_Id",
    "SpectrumModifiedDiagFacility_District", "SpectrumModifiedDiagFacility_TBU_Id",
    "SpectrumModifiedDiagFacility_TBU", "SpectrumModifiedDiagFacility_HF_Id",
    "SpectrumModifiedDiagFacility_HF", "SpectrumModifiedDiagFacility_HF_Type",
    "IsSpectrumModifiedDiagFacility_Medical_College", "IsSpectrumModifiedDiagFacility_HWC",
    "PrimaryPhone", "Address", "Occupation", "FathersName", "Taluka",
    "Latitude", "Longitude", "Town", "Area", "Ward", "Landmark", "Pincode",
    "Symptom", "PersonId", "VaccinationDate", "MonitoringMethod", "TypeOfCaseFinding",
    "CJ_Min_Date_Microscopy_FinalInterpretation", "CJ_Microscopy_FinalInterpretation_Positive_Final",
    "Naat_Offered", "Microscopy_Offered", "X_Ray_Offered",
    "Naat_Negative_Status", "Microscopy_Negative_Status", "X_Ray_Negative_Status",
    "Naat_Date_Negative", "Microscopy_Date_Negative", "X_Ray_Date_Negative",
    "ResistancePattern",
)


def build_nikshay_display_sections(payload, history=None):
    """
    Build two clean structures from a raw 235-column DRTBCaseData_V3_NIRD payload:
      1. `sections`: Grouped human-readable cards with only populated real values
         (hiding empty/NULL, 0 bitflags, internal numeric *_Id, and 2036 placeholder dates).
      2. `raw_columns`: Ordered 235-column list with flags so users can inspect every raw column.
    """
    if not isinstance(payload, dict):
        payload = {}

    def _val(key):
        v = _clean_str(payload.get(key))
        if not v or _is_sentinel_placeholder_date(key, v):
            return ""
        return v

    # Active positive/resistance CJ flags (only show ones explicitly set to 1)
    active_cj_labels = []
    cj_flag_map = [
        ("CJ_MICRO_CONFIRMED_ULT", "Microbiologically Confirmed (Ultimate)"),
        ("CJ_Initial_mWRD", "Initial mWRD Done"),
        ("CJ_NAAT_Sensitive_ULT_ULTIMATE", "NAAT: Rif Sensitive"),
        ("CJ_NAAT_Resistant_ULT_ULTIMATE", "NAAT: Rif Resistant"),
        ("CJ_FLLPA_Sensitive_ULT_ULTIMATE", "FL-LPA: Sensitive"),
        ("CJ_FLLPA_Resistant_ULT_ULTIMATE", "FL-LPA: Resistant"),
        ("CJ_SLLPA_Sensitive_ULT_ULTIMATE", "SL-LPA: Sensitive"),
        ("CJ_SLLPA_Resistant_ULT_ULTIMATE", "SL-LPA: Resistant"),
        ("CJ_X_RAY_Positive_ULT_ULTIMATE", "X-Ray: Positive"),
        ("CJ_X_RAY_Negative_ULT_ULTIMATE", "X-Ray: Negative"),
        ("CJ_OTHER_Positive_ULT_ULTIMATE", "Other Test: Positive"),
        ("CJ_Microscopy_FinalInterpretation_Positive_Final", "Microscopy: Positive"),
        ("CJ_H_MONOPOLY", "Isoniazid Mono-resistant (Hr-TB)"),
        ("CJ_RR_MDR_EXCLUDING_PREXDR_XDR", "MDR/RR-TB (excl. Pre-XDR/XDR)"),
        ("CJ_RR_WITH_PREXDR_XDR_PATTERN", "Pre-XDR / XDR Pattern"),
    ]
    for k, label in cj_flag_map:
        if _coerce_int(payload.get(k)) == 1:
            active_cj_labels.append(label)

    section_specs = [
        (
            "Demographics & Identity",
            [
                ("Episode ID", _val("Episode_ID")),
                ("Patient Name", _val("Patient_Name")),
                ("Father / Husband Name", _val("FathersName")),
                ("Age", f"{_val('Age')} ({_val('Age_Group')})" if _val("Age") and _val("Age_Group") else _val("Age")),
                ("Gender", _val("Gender")),
                ("Primary Phone", _val("PrimaryPhone")),
                ("Occupation", _val("Occupation")),
                ("Nikshay Person ID", _val("PersonId")),
            ],
        ),
        (
            "Location & Health Facilities",
            [
                ("Address", _val("Address")),
                ("Area / Type", _val("Area")),
                ("Taluka / Town / Ward", " · ".join(x for x in [_val("Taluka"), _val("Town"), _val("Ward"), _val("Landmark")] if x)),
                ("Pincode", _val("Pincode")),
                ("Current Hierarchy (State / District / TU / HF)", " / ".join(x for x in [_val("Current_Spectrum_State"), _val("Current_Spectrum_District"), _val("Current_Spectrum_TBU"), _val("Current_Spectrum_HF")] if x)),
                ("Current Facility Type / HWC", " · ".join(x for x in [_val("Current_Spectrum_HF_Type"), f"HWC: {_val('IsCurrent_Spectrum_HWC')}" if _val("IsCurrent_Spectrum_HWC") else "", _val("Current_Spectrum_HWC") if _val("Current_Spectrum_HWC") not in ("Assigned to PHI_PVTHF", "") else ""] if x)),
                ("Diagnosing Facility", " / ".join(x for x in [_val("Diagnosing_Spectrum_State"), _val("Diagnosing_Spectrum_District"), _val("Diagnosing_Spectrum_TBU"), _val("Diagnosing_Spectrum_HF")] if x)),
                ("Enrollment Facility", " / ".join(x for x in [_val("Enrolment_Spectrum_State"), _val("Enrolment_Spectrum_District"), _val("Enrolment_Spectrum_TBU"), _val("Enrolment_Spectrum_HF")] if x)),
                ("Residence Hierarchy", " / ".join(x for x in [_val("Residence_Spectrum_State"), _val("Residence_Spectrum_District"), _val("Residence_Spectrum_TBU"), _val("Residence_Spectrum_HF")] if x)),
            ],
        ),
        (
            "TB Classification, Staging & Treatment",
            [
                ("Patient Sector", "Private Sector" if "private" in _val("TypeOfPatient").lower() else ("Public Sector" if "public" in _val("TypeOfPatient").lower() else _val("TypeOfPatient"))),
                ("Case Finding Type", _val("TypeOfCaseFinding")),
                ("Stage", _val("Stage")),
                ("DSTB / DRTB", _val("DSTB_DRTB")),
                ("Resistance Pattern", _val("ResistancePattern")),
                ("Site of Disease", _val("SiteOfDisease")),
                ("EP Site", _val("EPSite")),
                ("Type of Case", _val("Type_Of_Case") or _val("TypeOfCase_New")),
                ("Diagnosis Basis", _val("DiagnosisBasis")),
                ("Registration Date", _val("RegistrationDate")[:10] if _val("RegistrationDate") else ""),
                ("Diagnosis Date", _val("DiagnosisDate")[:10] if _val("DiagnosisDate") else ""),
                ("Treatment Initiation Date", _val("Treatment_Initiation_Date")[:10] if _val("Treatment_Initiation_Date") else ""),
                ("Regimen Type", _val("RegimenType")),
                ("Treatment Outcome", _val("Treatment_Outcome")),
                ("Outcome Date", _val("Treatment_Outcome_Date")[:10] if _val("Treatment_Outcome_Date") else ""),
                ("Monitoring Method", _val("MonitoringMethod")),
            ],
        ),
        (
            "Diagnostics & Lab Tests",
            [
                ("NAAT Summary", _derive_naat_summary(payload) + (f" (Negative on {_val('Naat_Date_Negative')[:10]})" if _val("Naat_Date_Negative") and _coerce_int(payload.get("Naat_Negative_Status")) == 1 else "")),
                ("Microscopy Summary", _derive_microscopy_summary(payload) + (f" (Negative on {_val('Microscopy_Date_Negative')[:10]})" if _val("Microscopy_Date_Negative") and _coerce_int(payload.get("Microscopy_Negative_Status")) == 1 else "")),
                ("X-Ray Summary", _derive_xray_summary(payload) + (f" (Negative on {_val('X_Ray_Date_Negative')[:10]})" if _val("X_Ray_Date_Negative") and _coerce_int(payload.get("X_Ray_Negative_Status")) == 1 else "")),
                ("Confirmed Test / DST Flags", ", ".join(active_cj_labels)),
            ],
        ),
        (
            "Clinical Profile, Comorbidities & BCG",
            [
                ("Symptoms", _val("Symptom").rstrip(", ")),
                ("Key Population / Risk Group", _val("Keypopulation")),
                ("Height / Weight", " · ".join(x for x in [f"{_val('Height')} cm" if _val("Height") else "", f"{_val('Weight')} kg" if _val("Weight") else ""] if x)),
                ("HIV Test Status", _val("HIVTestStatus")),
                ("HIV Test Date", _val("DateOf_HIVTesting")[:10] if _val("DateOf_HIVTesting") else ""),
                ("PID Number", _val("PIDNumber")),
                ("Diabetes Status", _val("DiabetesStatus")),
                ("Tobacco User / Type", " · ".join(x for x in [_val("CurrentTobaccoUser"), _val("TobaccoType") if _val("TobaccoType") != "N/A" else ""] if x)),
                ("Alcohol Intake", _val("HoAlcoholIntake") if _val("HoAlcoholIntake") != "N/A" else ""),
                ("Other Comorbidity", _val("otherComorbidity")),
                ("COVID-19 Status", _val("Covid19Status")),
                ("Pregnancy Status", _val("PregnancyStatus")),
                ("Vaccination Date", _val("VaccinationDate")[:10] if _val("VaccinationDate") else ""),
            ],
        ),
    ]

    sections = []
    for title, items in section_specs:
        filtered = [{"label": lbl, "value": val} for lbl, val in items if val]
        if filtered:
            sections.append({"title": title, "rows": filtered})

    # Canonical 235-column table + any unexpected extra keys
    raw_columns = []
    seen_cols = set()
    ordered_keys = list(NIRD_ALL_COLUMNS)
    for k in payload.keys():
        if k not in ordered_keys:
            ordered_keys.append(k)

    populated_count = 0
    for idx, col in enumerate(ordered_keys, start=1):
        if col in seen_cols:
            continue
        seen_cols.add(col)
        raw_val = payload.get(col)
        s_val = _clean_str(raw_val)
        is_sentinel = _is_sentinel_placeholder_date(col, s_val)
        is_zero_flag = (s_val == "0" and (col.startswith("CJ_") or col.endswith("_Offered") or col.endswith("_Status") or col in ("CONJOINT_Initial_mWRD", "TreatmentType", "DiagBasisType", "Caselabel", "SPECTRUM_Caselabel")))
        is_empty = (s_val == "" or is_sentinel)
        if not is_empty and not is_zero_flag:
            populated_count += 1
        raw_columns.append({
            "index": idx,
            "column": col,
            "value": "" if is_sentinel else s_val,
            "is_empty": is_empty,
            "is_sentinel": is_sentinel,
            "is_zero_flag": is_zero_flag,
        })

    return {
        "sections": sections,
        "raw_columns": raw_columns,
        "total_columns": len(raw_columns),
        "populated_columns": populated_count,
        "history": list(history or []),
    }


def normalize_nird_payload_for_ui(payload, nikshay_id=""):
    """
    Map a 235-column row from dbo.DRTBCaseData_V3_NIRD into a clean dictionary for
    reconcile.html and API consumers. Keeps empty strings for SQL NULLs.
    """
    if not isinstance(payload, dict):
        payload = {}

    ep_id = _clean_str(payload.get("Episode_ID")) or _clean_str(nikshay_id)
    state = (
        _clean_str(payload.get("Current_Spectrum_State"))
        or _clean_str(payload.get("Diagnosing_Spectrum_State"))
        or _clean_str(payload.get("Residence_Spectrum_State"))
        or _clean_str(payload.get("Enrolment_Spectrum_State"))
    )
    district = (
        _clean_str(payload.get("Current_Spectrum_District"))
        or _clean_str(payload.get("Diagnosing_Spectrum_District"))
        or _clean_str(payload.get("Residence_Spectrum_District"))
        or _clean_str(payload.get("Enrolment_Spectrum_District"))
    )
    tb_unit = (
        _clean_str(payload.get("Current_Spectrum_TBU"))
        or _clean_str(payload.get("Diagnosing_Spectrum_TBU"))
        or _clean_str(payload.get("Residence_Spectrum_TBU"))
        or _clean_str(payload.get("Enrolment_Spectrum_TBU"))
    )
    facility = (
        _clean_str(payload.get("Current_Spectrum_HF"))
        or _clean_str(payload.get("Diagnosing_Spectrum_HF"))
        or _clean_str(payload.get("Enrolment_Spectrum_HF"))
    )

    address_parts = [
        _clean_str(payload.get("Address")),
        _clean_str(payload.get("Town")),
        _clean_str(payload.get("Area")),
        _clean_str(payload.get("Ward")),
        _clean_str(payload.get("Taluka")),
    ]
    seen_addr = []
    for part in address_parts:
        if part and part.lower() not in {p.lower() for p in seen_addr}:
            seen_addr.append(part)

    vacc_date = _clean_str(payload.get("VaccinationDate"))[:10]
    hiv_status = _clean_str(payload.get("HIVTestStatus"))
    if hiv_status.lower() == "unknown":
        hiv_status = "Unknown"

    patient_type = _clean_str(payload.get("TypeOfPatient"))
    if "private" in patient_type.lower():
        sector = "Private Sector"
    elif "public" in patient_type.lower():
        sector = "Public Sector"
    else:
        sector = _clean_str(payload.get("Current_Spectrum_HF_Type"))

    mapped = {
        "nikshay_id": ep_id,
        "full_name": _clean_str(payload.get("Patient_Name")),
        "age": _coerce_int(payload.get("Age")) if payload.get("Age") is not None else "",
        "gender": _clean_str(payload.get("Gender")),
        "father_husband_name": _clean_str(payload.get("FathersName")),
        "occupation": _clean_str(payload.get("Occupation")),
        "contact_number": _clean_str(payload.get("PrimaryPhone")),
        "address": ", ".join(seen_addr),
        "village": _clean_str(payload.get("Town")) or _clean_str(payload.get("Area")),
        "taluka_block": _clean_str(payload.get("Taluka")),
        "demographic_area": _clean_str(payload.get("Area")),
        "pincode": _clean_str(payload.get("Pincode")),
        "state": state,
        "district": district,
        "tb_unit": tb_unit,
        "facility": facility,
        "sector": sector,
        "case_finding_type": _clean_str(payload.get("TypeOfCaseFinding")),
        "tb_classification": _derive_tb_classification(payload),
        "site_of_disease": _clean_str(payload.get("SiteOfDisease")),
        "ep_site": _clean_str(payload.get("EPSite")),
        "dstb_drtb": _clean_str(payload.get("DSTB_DRTB")),
        "type_of_case": _clean_str(payload.get("Type_Of_Case")) or _clean_str(payload.get("TypeOfCase_New")),
        "diagnosis_basis": _clean_str(payload.get("DiagnosisBasis")) or _clean_str(payload.get("DiagBasisType")),
        "diagnosis_date": _clean_str(payload.get("DiagnosisDate"))[:10],
        "registration_date": _clean_str(payload.get("RegistrationDate"))[:10],
        "treatment_initiation_date": _clean_str(payload.get("Treatment_Initiation_Date"))[:10],
        "tb_treatment_status": _clean_str(payload.get("Treatment_Outcome")) or _clean_str(payload.get("Stage")),
        "treatment_outcome_date": _clean_str(payload.get("Treatment_Outcome_Date"))[:10],
        "regimen_type": _clean_str(payload.get("RegimenType")),
        "symptoms": _clean_str(payload.get("Symptom")).rstrip(", "),
        "risk_factors": _clean_str(payload.get("Keypopulation")),
        "height_cm": _coerce_int(payload.get("Height")) if payload.get("Height") not in (None, "") else "",
        "weight_kg": _coerce_int(payload.get("Weight")) if payload.get("Weight") not in (None, "") else "",
        "hiv_status": hiv_status,
        "diabetes_status": _clean_str(payload.get("DiabetesStatus")),
        "resistance_pattern": _clean_str(payload.get("ResistancePattern")),
        "naat_result": _derive_naat_summary(payload),
        "cxr_result": _derive_xray_summary(payload),
        "microscopy_result": _derive_microscopy_summary(payload),
        "bcg_vaccination_status": "Vaccinated" if vacc_date else "",
        "bcg_vaccination_date": vacc_date,
        "eptb_screened": "Yes" if ("extra" in _clean_str(payload.get("SiteOfDisease")).lower()) else "",
    }

    return mapped


def sweep_unindexed_nikshay_ids():
    """
    Scan Participant, TptIndividual, and IneligibleIndividual for any non-empty nikshay_id
    missing from NikshayRecord or updated directly via SQL, creating/updating NikshayRecord rows.
    """
    from questions.models import (
        Participant, TptIndividual, IneligibleIndividual,
        NikshayRecord, clean_nikshay_id, sync_nikshay_record,
    )

    existing_by_study = {
        r["study_id"]: (r["id"], clean_nikshay_id(r["nikshay_id"]).lower())
        for r in NikshayRecord.objects.exclude(study_id__isnull=True).exclude(study_id="").values("id", "study_id", "nikshay_id")
    }
    created_or_updated = 0

    for model_cls in (Participant, TptIndividual, IneligibleIndividual):
        qs = model_cls.objects.filter(nikshay_id__isnull=False).exclude(nikshay_id="")
        for obj in qs.iterator():
            cleaned = clean_nikshay_id(obj.nikshay_id)
            if not cleaned:
                continue
            existing = existing_by_study.get(obj.study_id)
            if existing and existing[1] == cleaned.lower():
                continue
            sync_nikshay_record(obj, cleaned, user=getattr(obj, "created_by", None))
            existing_by_study[obj.study_id] = (0, cleaned.lower())
            created_or_updated += 1

    return created_or_updated


def evaluate_nikshay_discrepancies(obj, normalized_nikshay):
    """
    Compare local participant fields with non-empty returned Nikshay fields.
    Fields missing/NULL in either system are not treated as conflicts.
    """
    if not obj or not normalized_nikshay:
        return "PENDING_CHECK", []

    mismatches = []

    def _check_text(label, local_val, nikshay_val):
        nl, nn = _norm_compare(local_val), _norm_compare(nikshay_val)
        if nl and nn and nl != nn:
            mismatches.append({"field": label, "local": str(local_val), "nikshay": str(nikshay_val)})

    _check_text("Name", getattr(obj, "full_name", ""), normalized_nikshay.get("full_name", ""))
    _check_text("Gender", getattr(obj, "gender", ""), normalized_nikshay.get("gender", ""))

    l_age = _coerce_int(getattr(obj, "age", None))
    n_age = _coerce_int(normalized_nikshay.get("age"))
    if l_age is not None and n_age is not None and l_age != n_age:
        mismatches.append({"field": "Age", "local": str(l_age), "nikshay": str(n_age)})

    l_phone = _norm_phone(getattr(obj, "contact_number", ""))
    n_phone = _norm_phone(normalized_nikshay.get("contact_number", ""))
    if l_phone and n_phone and l_phone != n_phone:
        mismatches.append({"field": "Primary Phone", "local": l_phone, "nikshay": n_phone})

    l_pin = _clean_str(getattr(obj, "pincode", ""))
    n_pin = _clean_str(normalized_nikshay.get("pincode", ""))
    if l_pin and n_pin and l_pin != n_pin:
        mismatches.append({"field": "Pincode", "local": l_pin, "nikshay": n_pin})

    l_vacc = getattr(obj, "bcg_vaccination_date", None)
    n_vacc = _clean_str(normalized_nikshay.get("bcg_vaccination_date", ""))
    if l_vacc and n_vacc:
        l_vacc_str = l_vacc.strftime("%Y-%m-%d") if hasattr(l_vacc, "strftime") else str(l_vacc)[:10]
        if l_vacc_str != n_vacc:
            mismatches.append({"field": "BCG Vaccination Date", "local": l_vacc_str, "nikshay": n_vacc})

    status = "MISMATCH_FOUND" if mismatches else "MATCHED"
    return status, mismatches


def _find_linked_cohort_record(nikshay_record):
    from questions.models import Participant, TptIndividual, IneligibleIndividual

    if nikshay_record.participant_id:
        return nikshay_record.participant
    if nikshay_record.tpt_individual_id:
        return nikshay_record.tpt_individual
    if nikshay_record.ineligible_individual_id:
        return nikshay_record.ineligible_individual

    ep_id = _clean_str(nikshay_record.nikshay_id)
    if not ep_id:
        return None
    for m_cls in (Participant, TptIndividual, IneligibleIndividual):
        found = m_cls.objects.filter(nikshay_id__iexact=ep_id).first()
        if found:
            return found
    return None


def ingest_nikshay_results(items, source_host="", notes=""):
    """
    Ingest batch updates from Nikshay-Reporting via bcg-server.
    Each item dict can include:
      episode_id, request_id, request_status, error_message, processed_on,
      destination_id, payload (dict from DRTBCaseData_V3_NIRD), history (list)
    """
    from questions.models import NikshayRecord, NikshaySyncBatch, clean_nikshay_id, sync_nikshay_record

    sweep_unindexed_nikshay_ids()
    now = timezone.now()
    stats = {
        "processed": 0,
        "completed": 0,
        "not_found": 0,
        "failed": 0,
        "pending": 0,
        "matched": 0,
        "mismatched": 0,
        "standalone_created": 0,
    }

    for item in items or []:
        ep_id = clean_nikshay_id(item.get("episode_id") or item.get("Episode_ID"))
        if not ep_id:
            continue

        raw_status = _clean_str(item.get("request_status") or item.get("Request_Status") or "PENDING").upper()
        status_map = {
            "PENDING": "SUBMITTED",
            "PROCESSING": "PROCESSING",
            "COMPLETED": "COMPLETED",
            "NOT_FOUND": "NOT_FOUND",
            "FAILED": "FAILED",
        }
        mapped_status = status_map.get(raw_status, "SUBMITTED")
        req_id = _coerce_int(item.get("request_id") or item.get("Request_ID"))
        dest_id = _coerce_int(item.get("destination_id") or (item.get("payload") or {}).get("Id"))
        err_msg = _clean_str(item.get("error_message") or item.get("Error_Message"))
        payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        history = item.get("history") if isinstance(item.get("history"), list) else []

        records = list(NikshayRecord.objects.filter(nikshay_id__iexact=ep_id))
        if not records:
            # Check if cohort tables have this Episode_ID directly
            from questions.models import Participant, TptIndividual, IneligibleIndividual
            linked_obj = None
            for m_cls in (Participant, TptIndividual, IneligibleIndividual):
                linked_obj = m_cls.objects.filter(nikshay_id__iexact=ep_id).first()
                if linked_obj:
                    break
            if linked_obj:
                rec = sync_nikshay_record(linked_obj, ep_id, user=getattr(linked_obj, "created_by", None))
                records = [rec]
            else:
                norm_preview = normalize_nird_payload_for_ui(payload, ep_id) if payload else {}
                rec = NikshayRecord.objects.create(
                    nikshay_id=ep_id,
                    full_name=norm_preview.get("full_name", ""),
                    contact_number=norm_preview.get("contact_number", ""),
                    gender=norm_preview.get("gender", ""),
                    age=_coerce_int(norm_preview.get("age")),
                    state=norm_preview.get("state", ""),
                    district=norm_preview.get("district", ""),
                    tb_unit=norm_preview.get("tb_unit", ""),
                    source="Nikshay Office Sync",
                )
                records = [rec]
                stats["standalone_created"] += 1

        for rec in records:
            rec.office_sync_status = mapped_status
            if req_id is not None:
                rec.nikshay_request_id = req_id
            if dest_id is not None:
                rec.destination_id = dest_id
            if history:
                rec.nikshay_history = history
            rec.last_error = err_msg

            if mapped_status == "COMPLETED" and payload:
                rec.nikshay_payload = payload
                rec.returned_at = now
                linked_obj = _find_linked_cohort_record(rec)
                if linked_obj is not None:
                    if rec.participant_id is None and rec.tpt_individual_id is None and rec.ineligible_individual_id is None:
                        sync_nikshay_record(linked_obj, ep_id, user=getattr(linked_obj, "created_by", None))
                        rec.refresh_from_db()
                    norm_ui = normalize_nird_payload_for_ui(payload, ep_id)
                    m_status, diffs = evaluate_nikshay_discrepancies(linked_obj, norm_ui)
                    rec.match_status = m_status
                    rec.mismatch_fields = diffs
                    if m_status == "MATCHED":
                        stats["matched"] += 1
                    else:
                        stats["mismatched"] += 1
                else:
                    rec.match_status = "PENDING_CHECK"
                    rec.mismatch_fields = []
            elif mapped_status == "NOT_FOUND":
                rec.returned_at = now
                rec.last_error = err_msg or "Not found in Nikshay registry"
                rec.match_status = "NOT_FOUND"
                rec.mismatch_fields = []
            elif mapped_status == "FAILED":
                rec.returned_at = now
                rec.match_status = "FAILED"
                rec.mismatch_fields = []
            elif mapped_status in ("SUBMITTED", "PROCESSING"):
                if not rec.submitted_at:
                    rec.submitted_at = now

            rec.save()

        stats["processed"] += 1
        if mapped_status == "COMPLETED":
            stats["completed"] += 1
        elif mapped_status == "NOT_FOUND":
            stats["not_found"] += 1
        elif mapped_status == "FAILED":
            stats["failed"] += 1
        else:
            stats["pending"] += 1

    NikshaySyncBatch.objects.create(
        direction="IMPORT_FROM_NIKSHAY",
        records_processed=stats["processed"],
        completed_count=stats["completed"],
        not_found_count=stats["not_found"],
        failed_count=stats["failed"],
        pending_count=stats["pending"],
        source_host=_clean_str(source_host)[:150],
        notes=_clean_str(notes),
    )
    return stats
