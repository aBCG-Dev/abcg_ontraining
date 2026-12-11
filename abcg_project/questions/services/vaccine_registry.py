"""
Vaccine Registry recommendation & lookup service.

Phase 1 uses LocalBcgRegistryProvider against questions.models.BcgVaccination.
Phase 2 can switch to TbWinPostgresProvider (configured via DATABASES['tbwin']
and settings.VACCINE_REGISTRY_BACKEND = 'tbwin') without changing views or UI.
"""

import re
from django.conf import settings
from django.db import connections
from django.db.models import Q


_NON_VACCINATED_STATUSES = {
    "",
    "0",
    "false",
    "no",
    "not vaccinated",
    "unvaccinated",
    "registered",
    "registered - not vaccinated",
    "pending",
    "none",
    "na",
}


def normalize_mobile(raw):
    digits = re.sub(r"\D", "", str(raw or ""))
    return digits[-10:] if len(digits) >= 10 else digits


def extract_birth_year(dob_str, age_val=None):
    m = re.search(r"(19|20)\d{2}", str(dob_str or ""))
    if m:
        return int(m.group(0))
    return None


def parse_is_vaccinated(vaccination_status, has_vaccination_row=False):
    if has_vaccination_row:
        return True
    norm = str(vaccination_status or "").strip().lower()
    if norm in _NON_VACCINATED_STATUSES:
        return False
    return True


def _confidence_tier(score):
    if score >= 70:
        return "High Match"
    if score >= 45:
        return "Medium Match"
    return "Possible Match"


def score_candidate(cand, query):
    """Score a candidate dictionary on a 0-100 confidence scale and list matched fields."""
    score = 0
    matched_on = []

    q_id = (query.get("beneficiary_id") or "").strip().lower()
    q_mobile = normalize_mobile(query.get("mobile"))
    q_first = (query.get("first_name") or "").strip().lower()
    q_last = (query.get("last_name") or "").strip().lower()
    q_pincode = (query.get("pincode") or "").strip()
    q_gender = (query.get("gender") or "").strip().lower()
    q_age_raw = str(query.get("age") or "").strip()

    c_id = (cand.get("beneficiary_id") or "").strip().lower()
    c_ref_id = (cand.get("beneficiary_reference_id") or "").strip().lower()
    if q_id:
        if q_id == c_id or (c_ref_id and q_id == c_ref_id):
            score += 50
            matched_on.append("Exact ID")
        elif q_id in c_id or (c_ref_id and q_id in c_ref_id):
            score += 30
            matched_on.append("Partial ID")

    c_mobile = normalize_mobile(cand.get("ben_mobile_number"))
    if q_mobile and c_mobile:
        if q_mobile == c_mobile:
            score += 40
            matched_on.append("Mobile Match")
        elif len(q_mobile) >= 5 and (q_mobile in c_mobile or c_mobile in q_mobile):
            score += 20
            matched_on.append("Partial Mobile")

    c_first = (cand.get("first_name") or "").strip().lower()
    c_last = (cand.get("last_name") or "").strip().lower()
    if q_first and c_first:
        q_first_tok = q_first.split()[0]
        if c_first == q_first or c_first == q_first_tok:
            score += 15
            matched_on.append("First Name")
        elif c_first.startswith(q_first_tok) or q_first_tok in c_first:
            score += 10
            matched_on.append("First Name (Approx)")
        elif not q_last and len(q_first.split()) > 1:
            # Handle when user typed "First Last" into First Name box
            q_last_guess = q_first.split()[-1]
            if c_last and (c_last == q_last_guess or c_last.startswith(q_last_guess)):
                score += 10
                matched_on.append("Last Name")

    if q_last and c_last:
        if c_last == q_last:
            score += 10
            matched_on.append("Last Name")
        elif c_last.startswith(q_last) or q_last in c_last:
            score += 6
            matched_on.append("Last Name (Approx)")

    c_pin = str(cand.get("pincode") or "").strip()
    if q_pincode and c_pin:
        if q_pincode == c_pin:
            score += 10
            matched_on.append("Pincode")
        elif len(q_pincode) >= 3 and len(c_pin) >= 3 and q_pincode[:3] == c_pin[:3]:
            score += 4
            matched_on.append("Area Pincode")

    c_gender = (cand.get("beneficiary_gender") or "").strip().lower()
    if not c_gender:
        bg_code = str(cand.get("ben_gender") or "").strip()
        c_gender = {"1": "male", "2": "female", "3": "other"}.get(bg_code, "")
    if q_gender and c_gender and q_gender == c_gender:
        score += 10
        matched_on.append("Gender")

    if q_age_raw.isdigit():
        q_num = int(q_age_raw)
        c_age = cand.get("age")
        c_yob = extract_birth_year(cand.get("dob"))
        if q_num >= 1900 and c_yob and abs(q_num - c_yob) <= 2:
            score += 10
            matched_on.append("Birth Year")
        elif c_age is not None and abs(int(c_age) - q_num) <= 2:
            score += 10
            matched_on.append("Age")

    final_score = min(100, score)
    return final_score, matched_on


class LocalBcgRegistryProvider:
    """Queries the Django BcgVaccination table and scores candidates."""

    def search_candidates(self, query, limit=10):
        from questions.models import BcgVaccination

        q_id = (query.get("beneficiary_id") or "").strip()
        q_mobile = normalize_mobile(query.get("mobile"))
        q_first = (query.get("first_name") or "").strip()
        q_last = (query.get("last_name") or "").strip()
        q_pincode = (query.get("pincode") or "").strip()

        or_filter = Q()
        has_any = False

        if q_id:
            or_filter |= Q(beneficiary_id__icontains=q_id)
            has_any = True
        if q_mobile and len(q_mobile) >= 4:
            or_filter |= Q(ben_mobile_number__icontains=q_mobile)
            has_any = True
        elif (query.get("mobile") or "").strip():
            or_filter |= Q(ben_mobile_number__icontains=(query.get("mobile") or "").strip())
            has_any = True
        if q_first:
            first_tok = q_first.split()[0]
            or_filter |= Q(first_name__icontains=first_tok)
            if len(q_first.split()) > 1 and not q_last:
                or_filter |= Q(last_name__icontains=q_first.split()[-1])
            has_any = True
        if q_last:
            or_filter |= Q(last_name__icontains=q_last)
            has_any = True
        if q_pincode:
            or_filter |= Q(pincode__icontains=q_pincode)
            has_any = True

        if not has_any:
            return []

        pool = BcgVaccination.objects.filter(or_filter)[:100]
        scored = []
        for rec in pool:
            is_vacc = parse_is_vaccinated(rec.vaccination_status)
            date_created_str = rec.date_created or ""
            vacc_date = date_created_str.split("T")[0] if "T" in date_created_str else date_created_str[:10]
            cand = {
                "beneficiary_id": rec.beneficiary_id,
                "beneficiary_reference_id": rec.beneficiary_id,
                "first_name": rec.first_name or "",
                "last_name": rec.last_name or "",
                "full_name": f"{rec.first_name or ''} {rec.last_name or ''}".strip(),
                "beneficiary_gender": rec.beneficiary_gender or "",
                "ben_gender": rec.ben_gender or "",
                "age": rec.age,
                "ben_mobile_number": rec.ben_mobile_number or "",
                "dob": rec.dob or "",
                "date": rec.date or "",
                "registration_mode": rec.registration_mode or "",
                "vaccination_status": rec.vaccination_status or "",
                "is_vaccinated": is_vacc,
                "registry_status": "Vaccinated" if is_vacc else "Registered - Not Vaccinated",
                "beneficiary_type_name": rec.beneficiary_type_name or "",
                "pincode": rec.pincode or "",
                "address": rec.address or "",
                "facility_id": rec.facility_id or "",
                "site_id": rec.site_id or "",
                "approved_by": rec.approved_by or "",
                "date_created": date_created_str,
                "vaccination_date": vacc_date if is_vacc else "",
                "vaccine_name": "Adult BCG" if is_vacc else "",
                "batch_number": "",
                "facility": f"Facility #{rec.facility_id}" if rec.facility_id else (f"Site #{rec.site_id}" if rec.site_id else ""),
            }
            sc, reasons = score_candidate(cand, query)
            if sc > 0:
                cand["score"] = sc
                cand["confidence_tier"] = _confidence_tier(sc)
                cand["matched_on"] = reasons
                scored.append(cand)

        scored.sort(key=lambda c: (-c["score"], -int(c["is_vaccinated"])))
        return scored[:limit]


class TbWinPostgresProvider:
    """
    Phase 2 adapter for external TB-WIN PostgreSQL database (2.42 crore rows).
    Uses indexed narrow lookups on tbwin_beneficiary_registration_prod_latest
    and left-joins tbwin_vaccination_prod + m_cold_chain_point on top candidates.
    """

    DB_ALIAS = "tbwin"

    def search_candidates(self, query, limit=10):
        if self.DB_ALIAS not in connections.databases:
            return []

        q_id = (query.get("beneficiary_id") or "").strip()
        q_mobile = normalize_mobile(query.get("mobile"))
        q_first = (query.get("first_name") or "").strip()
        q_last = (query.get("last_name") or "").strip()
        q_pincode = (query.get("pincode") or "").strip()

        where_parts = []
        params = []
        if q_id:
            where_parts.append("(r.beneficiary_reference_id = %s OR r.beneficiary_id = %s)")
            params.extend([q_id, q_id])
        if q_mobile and len(q_mobile) >= 10:
            where_parts.append("r.ben_mobile_number = %s")
            params.append(q_mobile)
        if q_pincode:
            where_parts.append("r.pincode = %s")
            params.append(q_pincode)
        if q_first and q_last:
            where_parts.append("(LOWER(r.first_name) LIKE %s AND LOWER(r.last_name) LIKE %s)")
            params.extend([f"{q_first.lower()}%", f"{q_last.lower()}%"])
        elif q_first and (q_mobile or q_pincode):
            where_parts.append("LOWER(r.first_name) LIKE %s")
            params.append(f"{q_first.split()[0].lower()}%")

        if not where_parts:
            return []

        sql = f"""
            SELECT
                r.beneficiary_id,
                r.beneficiary_reference_id,
                r.first_name,
                r.last_name,
                r.beneficiary_gender,
                r.ben_gender,
                r.age,
                r.ben_mobile_number,
                r.dob,
                r.date,
                r.registration_mode,
                r.vaccination_status,
                r.beneficiary_type_name,
                r.pincode,
                r.address,
                r.facility_id,
                r.site_id,
                r.approved_by,
                r.date_created,
                v.is_vaccinated AS v_is_vaccinated,
                v.vaccination_date AS v_date,
                v.batch_number AS v_batch,
                v.material_name AS v_material,
                ccp.cold_chain_name AS facility_name
            FROM tbwin_beneficiary_registration_prod_latest r
            LEFT JOIN tbwin_vaccination_prod v
                ON v.beneficiary_reference_id = r.beneficiary_reference_id
            LEFT JOIN m_cold_chain_point ccp
                ON ccp.site_id = COALESCE(NULLIF(v.session_site_id, ''), r.site_id)
            WHERE {" OR ".join(where_parts)}
            LIMIT 50
        """

        scored = []
        with connections[self.DB_ALIAS].cursor() as cursor:
            cursor.execute(sql, params)
            cols = [col[0] for col in cursor.description]
            for row in cursor.fetchall():
                rec = dict(zip(cols, row))
                has_vacc = str(rec.get("v_is_vaccinated") or "").strip().lower() in {"true", "1", "yes"}
                is_vacc = parse_is_vaccinated(rec.get("vaccination_status"), has_vaccination_row=has_vacc)
                v_date_raw = str(rec.get("v_date") or "")
                v_date = v_date_raw.split("T")[0] if "T" in v_date_raw else v_date_raw[:10]
                cand = {
                    "beneficiary_id": rec.get("beneficiary_id") or "",
                    "beneficiary_reference_id": rec.get("beneficiary_reference_id") or "",
                    "first_name": rec.get("first_name") or "",
                    "last_name": rec.get("last_name") or "",
                    "full_name": f"{rec.get('first_name') or ''} {rec.get('last_name') or ''}".strip(),
                    "beneficiary_gender": rec.get("beneficiary_gender") or "",
                    "ben_gender": rec.get("ben_gender") or "",
                    "age": rec.get("age"),
                    "ben_mobile_number": rec.get("ben_mobile_number") or "",
                    "dob": rec.get("dob") or "",
                    "date": rec.get("date") or "",
                    "registration_mode": rec.get("registration_mode") or "",
                    "vaccination_status": rec.get("vaccination_status") or "",
                    "is_vaccinated": is_vacc,
                    "registry_status": "Vaccinated" if is_vacc else "Registered - Not Vaccinated",
                    "beneficiary_type_name": rec.get("beneficiary_type_name") or "",
                    "pincode": rec.get("pincode") or "",
                    "address": rec.get("address") or "",
                    "facility_id": rec.get("facility_id") or "",
                    "site_id": rec.get("site_id") or "",
                    "approved_by": rec.get("approved_by") or "",
                    "date_created": rec.get("date_created") or "",
                    "vaccination_date": v_date if is_vacc else "",
                    "vaccine_name": rec.get("v_material") or ("Adult BCG" if is_vacc else ""),
                    "batch_number": rec.get("v_batch") or "",
                    "facility": rec.get("facility_name") or "",
                }
                sc, reasons = score_candidate(cand, query)
                if sc > 0:
                    cand["score"] = sc
                    cand["confidence_tier"] = _confidence_tier(sc)
                    cand["matched_on"] = reasons
                    scored.append(cand)

        scored.sort(key=lambda c: (-c["score"], -int(c["is_vaccinated"])))
        return scored[:limit]


def get_registry_provider():
    backend = getattr(settings, "VACCINE_REGISTRY_BACKEND", "local")
    if backend == "tbwin" and "tbwin" in connections.databases:
        return TbWinPostgresProvider()
    return LocalBcgRegistryProvider()


def search_vaccine_registry(query, limit=10):
    has_criteria = any(
        str(query.get(k) or "").strip()
        for k in ("beneficiary_id", "mobile", "first_name", "last_name", "pincode")
    )
    if not has_criteria:
        return {
            "exists": False,
            "total_matches": 0,
            "matches": [],
            "error": "Please enter at least one search criterion (Beneficiary ID, Mobile, Name, or Pincode).",
        }

    provider = get_registry_provider()
    matches = provider.search_candidates(query, limit=limit)
    if not matches:
        return {"exists": False, "total_matches": 0, "matches": []}

    top = matches[0]
    response = {
        "exists": True,
        "total_matches": len(matches),
        "matches": matches,
    }
    # Preserve top-level fields for backward compatibility with single-record callers
    for key in (
        "beneficiary_id",
        "beneficiary_reference_id",
        "first_name",
        "last_name",
        "beneficiary_gender",
        "ben_gender",
        "age",
        "ben_mobile_number",
        "dob",
        "date",
        "registration_mode",
        "vaccination_status",
        "is_vaccinated",
        "registry_status",
        "beneficiary_type_name",
        "pincode",
        "address",
        "facility_id",
        "site_id",
        "approved_by",
        "date_created",
        "vaccination_date",
        "vaccine_name",
        "batch_number",
        "facility",
    ):
        response[key] = top.get(key)
    return response
