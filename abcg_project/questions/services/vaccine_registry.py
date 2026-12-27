"""
Vaccine Registry recommendation & lookup service.

Phase 1 uses LocalBcgRegistryProvider against questions.models.BcgVaccination.
Phase 2 can switch to TbWinPostgresProvider (configured via DATABASES['tbwin']
and settings.VACCINE_REGISTRY_BACKEND = 'tbwin') without changing views or UI.
"""

import datetime
import logging
import os
import re
import threading
from contextlib import contextmanager
from difflib import SequenceMatcher
from pathlib import Path
from django.conf import settings
from django.db import connections
from django.db.models import Q

logger = logging.getLogger(__name__)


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

_ADDRESS_STOPWORDS = {
    "road", "rd", "street", "st", "lane", "ln", "cross", "main", "near",
    "opp", "opposite", "behind", "beside", "village", "vill", "post", "po",
    "ps", "taluk", "taluka", "block", "tehsil", "dist", "district", "state",
    "india", "pin", "pincode", "house", "door", "flat", "plot", "no", "ward",
    "sector", "phase", "nagar", "colony", "area",
}

_DOB_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d %B %Y",
)


def normalize_mobile(raw):
    digits = re.sub(r"\D", "", str(raw or ""))
    return digits[-10:] if len(digits) >= 10 else digits


def _parse_phone_collection(raw):
    if not raw:
        return []
    items = raw if isinstance(raw, (list, tuple, set)) else re.split(r"[,;\s|]+", str(raw))
    phones = []
    seen = set()
    for item in items:
        norm = normalize_mobile(item)
        if len(norm) >= 10 and norm not in seen:
            seen.add(norm)
            phones.append(norm)
    return phones


def extract_all_mobiles(query):
    """
    Collect deduplicated 10-digit phone numbers grouped by source:
    (primary_mobile, secondary_or_prev_mobiles, contact_person_mobile, all_10digit_phones).
    """
    primary = normalize_mobile(query.get("mobile"))
    primary = primary if len(primary) >= 10 else ""

    secondary = []
    for raw_sec in (
        query.get("secondary_phones"),
        query.get("secondary_phone"),
        query.get("previous_phone_number"),
    ):
        for p in _parse_phone_collection(raw_sec):
            if p != primary and p not in secondary:
                secondary.append(p)

    contact_person = normalize_mobile(query.get("contact_person_phone"))
    contact_person = contact_person if len(contact_person) >= 10 else ""

    all_phones = []
    for p in [primary] + secondary + ([contact_person] if contact_person else []):
        if p and p not in all_phones:
            all_phones.append(p)
    return primary, secondary, contact_person, all_phones


def parse_date_ymd(raw):
    """Parse common date formats into a datetime.date object, or None."""
    text = str(raw or "").strip()
    if not text:
        return None
    if "T" in text:
        text = text.split("T", 1)[0].strip()
    elif " " in text and re.match(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:", text):
        text = text.split(" ", 1)[0].strip()
    for fmt in _DOB_FORMATS:
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def extract_birth_year(dob_str, age_val=None):
    parsed = parse_date_ymd(dob_str)
    if parsed:
        return parsed.year
    m = re.search(r"(19|20)\d{2}", str(dob_str or ""))
    if m:
        return int(m.group(0))
    return None


def extract_all_pincodes(query):
    pincodes = []
    for key in ("pincode", "previous_pincode"):
        digits = re.sub(r"\D", "", str(query.get(key) or ""))
        if len(digits) >= 5 and digits not in pincodes:
            pincodes.append(digits[:6])
    return pincodes


def tokenize_address(raw):
    text = re.sub(r"[^a-z0-9\s]", " ", str(raw or "").lower())
    tokens = []
    seen = set()
    for tok in text.split():
        if tok in _ADDRESS_STOPWORDS:
            continue
        if len(tok) >= 3 or (tok.isdigit() and len(tok) >= 2):
            if tok not in seen:
                seen.add(tok)
                tokens.append(tok)
    return tokens


def _name_tokens(raw):
    cleaned = re.sub(r"[^a-z\s]", " ", str(raw or "").lower())
    return [t for t in cleaned.split() if t]


def _long_name_tokens(raw):
    return [t for t in _name_tokens(raw) if len(t) >= 2]


def _indian_phonetic_key(token):
    s = re.sub(r"[^a-z]", "", str(token or "").lower())
    if not s:
        return ""
    for old, new in (
        ("ksh", "x"),
        ("ph", "f"),
        ("bh", "b"),
        ("dh", "d"),
        ("gh", "g"),
        ("jh", "j"),
        ("kh", "k"),
        ("sh", "s"),
        ("th", "t"),
        ("ch", "c"),
        ("ee", "i"),
        ("oo", "u"),
        ("aa", "a"),
        ("w", "v"),
        ("y", "i"),
    ):
        s = s.replace(old, new)
    return re.sub(r"(.)\1+", r"\1", s)


def _similar_name(a, b):
    if not a or not b:
        return False
    a_low, b_low = a.lower(), b.lower()
    if a_low == b_low:
        return True
    if (len(a_low) >= 3 and len(b_low) >= 3) and (a_low.startswith(b_low) or b_low.startswith(a_low)):
        return True
    if min(len(a_low), len(b_low)) == 1 and max(len(a_low), len(b_low)) >= 2 and (a_low[0] == b_low[0]):
        return True
    pa, pb = _indian_phonetic_key(a_low), _indian_phonetic_key(b_low)
    if pa and pb and (pa == pb or (len(pa) >= 3 and len(pb) >= 3 and SequenceMatcher(None, pa, pb).ratio() >= 0.85)):
        return True
    if len(a_low) >= 4 and len(b_low) >= 4:
        return SequenceMatcher(None, a_low, b_low).ratio() >= 0.82
    return False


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


def _score_phone_signals(cand, query, reasons):
    score = 0
    c_mobiles = {
        m for m in (
            normalize_mobile(cand.get("ben_mobile_number")),
            normalize_mobile(cand.get("ben_mob")),
        )
        if len(m) >= 5
    }
    if not c_mobiles:
        return 0

    primary, secondary_list, contact_person, _ = extract_all_mobiles(query)
    if primary and primary in c_mobiles:
        score += 40
        reasons.append("Primary Mobile")
    elif secondary_list and any(sp in c_mobiles for sp in secondary_list):
        score += 35
        reasons.append("Secondary / Previous Mobile")
    elif contact_person and contact_person in c_mobiles:
        score += 25
        reasons.append("Contact Person Mobile")
    else:
        raw_mobile = normalize_mobile(query.get("mobile"))
        if raw_mobile and len(raw_mobile) >= 5 and any(raw_mobile in cm or cm in raw_mobile for cm in c_mobiles):
            score += 18
            reasons.append("Partial Mobile")
    return score


def _score_name_signals(cand, query, reasons):
    score = 0
    q_first_raw = re.sub(r"\s+", " ", (query.get("first_name") or "").strip().lower())
    q_last_raw = re.sub(r"\s+", " ", (query.get("last_name") or "").strip().lower())
    q_father_raw = re.sub(r"\s+", " ", (query.get("father_husband_name") or "").strip().lower())

    c_first = re.sub(r"\s+", " ", (cand.get("first_name") or "").strip().lower())
    c_last = re.sub(r"\s+", " ", (cand.get("last_name") or "").strip().lower())

    q_first_toks = _long_name_tokens(q_first_raw) or _name_tokens(q_first_raw)
    q_last_toks = _long_name_tokens(q_last_raw) or _name_tokens(q_last_raw)
    q_all_toks = _long_name_tokens(f"{q_first_raw} {q_last_raw}")
    c_first_toks = _long_name_tokens(c_first) or _name_tokens(c_first)
    c_last_toks = _long_name_tokens(c_last) or _name_tokens(c_last)
    c_all_toks = _long_name_tokens(f"{c_first} {c_last}")

    first_matched = False
    if q_first_raw and c_first:
        q_f0 = q_first_toks[0] if q_first_toks else q_first_raw
        c_f0 = c_first_toks[0] if c_first_toks else c_first
        if c_first == q_first_raw or (c_f0 == q_f0 and len(q_f0) >= 2):
            score += 15
            reasons.append("First Name")
            first_matched = True
        elif _similar_name(q_f0, c_f0) or (len(q_f0) >= 3 and q_f0 in c_first):
            score += 11
            reasons.append("First Name (Similar)")
            first_matched = True

    last_matched = False
    if q_last_toks and c_last_toks:
        if q_last_raw == c_last:
            score += 12
            reasons.append("Last Name")
            last_matched = True
        elif any(_similar_name(qt, ct) for qt in q_last_toks for ct in c_last_toks):
            score += 9
            reasons.append("Last Name (Similar)")
            last_matched = True

    # Combined full name inside single column or split differently (e.g. first_name="Ramesh Kumar" vs first="Ramesh", last="Kumar")
    if not (first_matched and last_matched) and len(q_all_toks) >= 2 and len(c_all_toks) >= 2:
        if q_first_toks and q_last_toks and c_first_toks and c_last_toks:
            # Check swapped order (South Indian / surname-first format)
            if _similar_name(q_first_toks[0], c_last_toks[0]) and _similar_name(q_last_toks[0], c_first_toks[0]):
                score = max(score, 22)
                if "Name (Swapped Order)" not in reasons:
                    reasons.append("Name (Swapped Order)")
                first_matched = last_matched = True

        if not (first_matched and last_matched):
            matched_tokens = sum(1 for qt in q_all_toks if any(_similar_name(qt, ct) for ct in c_all_toks))
            if matched_tokens >= 2:
                score = max(score, 23)
                if "Full Name Tokens" not in reasons:
                    reasons.append("Full Name Tokens")
                first_matched = last_matched = True

    if not last_matched and q_father_raw and c_all_toks:
        f_toks = _long_name_tokens(q_father_raw)
        if any(_similar_name(ft, ct) for ft in f_toks for ct in c_all_toks):
            score += 9
            reasons.append("Father/Husband Name")

    return min(28, score)


def _score_address_signals(cand, query, reasons):
    score = 0
    c_addr_text = f"{cand.get('address') or ''} {cand.get('village_name') or ''} {cand.get('facility') or ''}".strip()
    c_tokens = set(tokenize_address(c_addr_text))
    if not c_tokens:
        return 0

    for label, field_key, strong_pts, partial_pts in (
        ("Current Address", "address", 10, 6),
        ("Previous Address", "previous_address", 10, 6),
        ("Contact Person Address", "contact_person_address", 6, 4),
    ):
        q_tokens = tokenize_address(query.get(field_key))
        if not q_tokens:
            continue
        overlap = [t for t in q_tokens if t in c_tokens]
        if len(overlap) >= 2:
            score += strong_pts
            reasons.append(label)
        elif len(overlap) == 1 and len(overlap[0]) >= 4:
            score += partial_pts
            reasons.append(label)
    return min(16, score)


def score_candidate(cand, query):
    """Score a candidate dictionary on a 0-100 confidence scale and list matched fields."""
    score = 0
    matched_on = []

    q_id = (query.get("beneficiary_id") or "").strip().lower()
    c_id = (cand.get("beneficiary_id") or "").strip().lower()
    c_ref_id = (cand.get("beneficiary_reference_id") or "").strip().lower()
    if q_id:
        if q_id == c_id or (c_ref_id and q_id == c_ref_id):
            score += 50
            matched_on.append("Exact ID")
        elif q_id in c_id or (c_ref_id and q_id in c_ref_id):
            score += 30
            matched_on.append("Partial ID")

    score += _score_phone_signals(cand, query, matched_on)
    score += _score_name_signals(cand, query, matched_on)

    # Pincode checks (current or previous pincode)
    c_pin = re.sub(r"\D", "", str(cand.get("pincode") or ""))[:6]
    q_pins = extract_all_pincodes(query)
    if q_pins and c_pin:
        if c_pin == q_pins[0]:
            score += 10
            matched_on.append("Pincode")
        elif len(q_pins) > 1 and c_pin in q_pins[1:]:
            score += 10
            matched_on.append("Previous Pincode")
        elif any(len(qp) >= 3 and len(c_pin) >= 3 and qp[:3] == c_pin[:3] for qp in q_pins):
            score += 4
            matched_on.append("Area Pincode")

    # Gender check
    q_gender = (query.get("gender") or "").strip().lower()
    c_gender = (cand.get("beneficiary_gender") or "").strip().lower()
    if not c_gender:
        bg_code = str(cand.get("ben_gender") or "").strip()
        c_gender = {"1": "male", "2": "female", "3": "other"}.get(bg_code, "")
    if q_gender and c_gender and q_gender == c_gender:
        score += 8
        matched_on.append("Gender")

    # DOB / Birth Year / Age check
    q_dob = parse_date_ymd(query.get("dob"))
    c_dob = parse_date_ymd(cand.get("dob")) or parse_date_ymd(cand.get("ben_dob"))
    q_age_raw = str(query.get("age") or "").strip()
    dob_scored = False
    if q_dob and c_dob:
        if q_dob == c_dob:
            score += 25
            matched_on.append("Exact DOB")
            dob_scored = True
        elif abs(q_dob.year - c_dob.year) <= 1:
            score += 10
            matched_on.append("Birth Year")
            dob_scored = True

    if not dob_scored:
        c_yob = extract_birth_year(cand.get("dob") or cand.get("ben_dob"))
        if not c_yob and str(cand.get("ben_yob") or "").strip().isdigit():
            c_yob = int(str(cand.get("ben_yob")).strip()[:4])
        q_yob = q_dob.year if q_dob else (int(q_age_raw) if (q_age_raw.isdigit() and int(q_age_raw) >= 1900) else None)
        if q_yob and c_yob and abs(q_yob - c_yob) <= 2:
            score += 10
            matched_on.append("Birth Year")
        elif q_age_raw.isdigit():
            q_num = int(q_age_raw)
            c_age = cand.get("age")
            if c_age is not None and str(c_age).strip().isdigit() and abs(int(c_age) - q_num) <= 2:
                score += 10
                matched_on.append("Age")

    score += _score_address_signals(cand, query, matched_on)

    final_score = min(100, score)
    return final_score, matched_on


def _is_acceptable_candidate(score, reasons, query):
    """Accept phone/ID anchors directly; when phone differs or is absent, require >=2 corroborating signals."""
    if any(r in reasons for r in ("Exact ID", "Partial ID", "Primary Mobile", "Secondary / Previous Mobile", "Contact Person Mobile", "Partial Mobile")):
        return score >= 18
    return score >= 22 and len(reasons) >= 2


def _phone_differs_from_query(cand, query):
    _, _, _, all_phones = extract_all_mobiles(query)
    if not all_phones:
        return False
    c_mobiles = {
        m for m in (
            normalize_mobile(cand.get("ben_mobile_number")),
            normalize_mobile(cand.get("ben_mob")),
        )
        if len(m) >= 5
    }
    if not c_mobiles:
        return False
    return not any(p in c_mobiles for p in all_phones)


class LocalBcgRegistryProvider:
    """Queries the Django BcgVaccination table for vaccinated candidates across all search combinations."""

    def search_candidates(self, query, limit=10):
        from questions.models import BcgVaccination

        q_id = (query.get("beneficiary_id") or "").strip()
        _, _, _, all_phones = extract_all_mobiles(query)
        q_first = (query.get("first_name") or "").strip()
        q_last = (query.get("last_name") or "").strip()
        q_father = (query.get("father_husband_name") or "").strip()
        all_pins = extract_all_pincodes(query)
        q_dob = parse_date_ymd(query.get("dob"))
        addr_tokens = (
            tokenize_address(query.get("address"))
            + tokenize_address(query.get("previous_address"))
            + tokenize_address(query.get("contact_person_address"))
        )

        or_filter = Q()
        has_any = False

        if q_id:
            or_filter |= Q(beneficiary_id__icontains=q_id)
            has_any = True

        for ph in all_phones[:8]:
            or_filter |= Q(ben_mobile_number__icontains=ph)
            has_any = True
        raw_mobile = (query.get("mobile") or "").strip()
        if not all_phones and raw_mobile:
            or_filter |= Q(ben_mobile_number__icontains=raw_mobile)
            has_any = True

        first_toks = _long_name_tokens(q_first)
        last_toks = _long_name_tokens(q_last)
        father_toks = _long_name_tokens(q_father)
        if first_toks:
            f_pref = first_toks[0][:4] if len(first_toks[0]) >= 4 else first_toks[0]
            or_filter |= Q(first_name__icontains=f_pref) | Q(last_name__icontains=f_pref)
            if len(first_toks) > 1:
                f_last_pref = first_toks[-1][:4] if len(first_toks[-1]) >= 4 else first_toks[-1]
                or_filter |= Q(last_name__icontains=f_last_pref)
            has_any = True

        for lt in last_toks:
            l_pref = lt[:4] if len(lt) >= 4 else lt
            or_filter |= Q(last_name__icontains=l_pref) | Q(first_name__icontains=l_pref)
            has_any = True

        for ft in father_toks:
            ft_pref = ft[:4] if len(ft) >= 4 else ft
            or_filter |= Q(last_name__icontains=ft_pref)
            has_any = True

        for pin in all_pins[:2]:
            or_filter |= Q(pincode__icontains=pin)
            has_any = True

        if q_dob:
            or_filter |= (
                Q(dob__icontains=str(q_dob.year))
                | Q(dob__iexact=q_dob.strftime("%d-%b-%Y"))
                | Q(dob__iexact=q_dob.strftime("%d-%m-%Y"))
                | Q(dob__iexact=q_dob.isoformat())
            )
            has_any = True

        for tok in addr_tokens[:4]:
            if len(tok) >= 4:
                or_filter |= Q(address__icontains=tok)
                has_any = True

        if not has_any:
            return []

        pool = BcgVaccination.objects.filter(or_filter)[:150]
        scored = []
        for rec in pool:
            is_vacc = parse_is_vaccinated(rec.vaccination_status)
            if not is_vacc:
                continue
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
                "is_vaccinated": True,
                "registry_status": "Vaccinated",
                "beneficiary_type_name": rec.beneficiary_type_name or "",
                "pincode": rec.pincode or "",
                "address": rec.address or "",
                "facility_id": rec.facility_id or "",
                "site_id": rec.site_id or "",
                "approved_by": rec.approved_by or "",
                "date_created": date_created_str,
                "vaccination_date": vacc_date,
                "vaccine_name": "Adult BCG",
                "batch_number": "",
                "facility": f"Facility #{rec.facility_id}" if rec.facility_id else (f"Site #{rec.site_id}" if rec.site_id else ""),
            }
            sc, reasons = score_candidate(cand, query)
            if _is_acceptable_candidate(sc, reasons, query):
                cand["score"] = sc
                cand["confidence_tier"] = _confidence_tier(sc)
                cand["matched_on"] = reasons
                cand["phone_differs"] = _phone_differs_from_query(cand, query)
                scored.append(cand)

        scored.sort(key=lambda c: (-c["score"], c.get("full_name", "")))
        return scored[:limit]


class TbWinPostgresProvider:
    """
    Phase 2 adapter for external TB-WIN PostgreSQL / CockroachDB database (~2.42 crore rows).
    Uses narrow indexed UNION ALL branches across all phone, name, DOB, pincode, and
    address combinations before joining vaccination/facility tables, and filters to vaccinated rows.
    """

    DB_ALIAS = "tbwin"
    _tls = threading.local()

    _REG_SELECT = """
        beneficiary_id,
        beneficiary_reference_id,
        first_name,
        last_name,
        beneficiary_gender,
        ben_gender,
        age,
        ben_mobile_number,
        ben_mob,
        dob,
        ben_dob,
        ben_yob,
        date,
        registration_mode,
        vaccination_status,
        beneficiary_type_name,
        pincode,
        address,
        facility_id,
        site_id,
        approved_by,
        date_created
    """

    @contextmanager
    def _cursor(self):
        dsn = (getattr(settings, "TBWIN_DATABASE_URL", "") or "").strip()
        if dsn:
            import psycopg2

            conn = getattr(self._tls, "conn", None)
            conn_dsn = getattr(self._tls, "dsn", None)
            if conn is not None and (conn.closed or conn_dsn != dsn):
                try:
                    conn.close()
                except Exception:
                    pass
                conn = None

            if conn is None:
                kwargs = {"connect_timeout": 5}
                connect_dsn = dsn
                if "sslmode=" not in connect_dsn.lower():
                    kwargs["sslmode"] = "require"
                elif "sslmode=verify-full" in connect_dsn.lower() and "sslrootcert=" not in connect_dsn.lower():
                    # Vercel serverless containers lack ~/.postgresql/root.crt; downgrade verify-full -> require cleanly
                    cert_candidates = [
                        Path.home() / ".postgresql" / "root.crt",
                        Path(os.environ.get("APPDATA", "")) / "postgresql" / "root.crt",
                    ]
                    if not any(p.is_file() for p in cert_candidates if str(p)):
                        connect_dsn = re.sub(r"(?i)sslmode=verify-full", "sslmode=require", connect_dsn)
                conn = psycopg2.connect(connect_dsn, **kwargs)
                conn.autocommit = True
                self._tls.conn = conn
                self._tls.dsn = dsn

            try:
                cur = conn.cursor()
                try:
                    yield cur
                finally:
                    cur.close()
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                self._tls.conn = None
                raise
        elif self.DB_ALIAS in connections.databases:
            with connections[self.DB_ALIAS].cursor() as cur:
                yield cur
        else:
            raise RuntimeError("No TBWIN_DATABASE_URL or DATABASES['tbwin'] configured.")

    def _build_candidate_union(self, query):
        q_id = (query.get("beneficiary_id") or "").strip()
        _, _, _, all_phones = extract_all_mobiles(query)
        q_first_toks = _long_name_tokens(query.get("first_name"))
        q_last_toks = _long_name_tokens(query.get("last_name"))
        q_father_toks = _long_name_tokens(query.get("father_husband_name"))
        all_pins = extract_all_pincodes(query)
        q_dob = parse_date_ymd(query.get("dob"))
        q_age_raw = str(query.get("age") or "").strip()
        addr_tokens = []
        for field_key in ("address", "previous_address", "contact_person_address"):
            for tok in tokenize_address(query.get(field_key)):
                if len(tok) >= 4 and tok not in addr_tokens:
                    addr_tokens.append(tok)

        yob_candidates = []
        if q_dob:
            yob_candidates = [str(q_dob.year - 1), str(q_dob.year), str(q_dob.year + 1)]
        elif q_age_raw.isdigit():
            q_num = int(q_age_raw)
            est_yob = q_num if q_num >= 1900 else (datetime.date.today().year - q_num)
            yob_candidates = [str(est_yob - 1), str(est_yob), str(est_yob + 1)]

        def _build_dob_sql():
            dob_clauses = []
            dob_params = []
            if q_dob:
                dob_iso = q_dob.isoformat()
                dob_dmy = q_dob.strftime("%d-%m-%Y")
                dob_slash = q_dob.strftime("%d/%m/%Y")
                dob_mon = q_dob.strftime("%d-%b-%Y")
                dob_clauses.extend([
                    "dob = %s", "dob = %s", "dob = %s", "dob = %s",
                    "ben_dob = %s", "ben_dob = %s", "ben_dob = %s",
                ])
                dob_params.extend([dob_iso, dob_dmy, dob_slash, dob_mon, dob_iso, dob_dmy, dob_slash])
            if yob_candidates:
                placeholders = ", ".join(["%s"] * len(yob_candidates))
                dob_clauses.append(f"ben_yob IN ({placeholders})")
                dob_params.extend(yob_candidates)
            return dob_clauses, dob_params

        def _pref(tok):
            return tok[:4] if len(tok) >= 4 else tok

        branches = []
        params = []

        # Optional ID branches (legacy compatibility)
        if q_id:
            branches.append(
                f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                "WHERE beneficiary_reference_id = %s LIMIT 10)"
            )
            params.append(q_id)
            branches.append(
                f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                "WHERE beneficiary_id = %s LIMIT 10)"
            )
            params.append(q_id)

        # 1. All phone numbers (Primary, Secondary, Previous, Contact Person) via idx_tbwin_reg_mobile
        for ph in all_phones[:8]:
            branches.append(
                f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                "WHERE ben_mobile_number = %s LIMIT 20)"
            )
            params.append(ph)

        # 2. Name permutations (normal, multi-word split, full-name-in-first, swapped, father/husband) via idx_tbwin_reg_lower_name
        if q_first_toks:
            first_prefix = _pref(q_first_toks[0])
            seen_pairs = set()

            def _add_name_pair(f_like, l_like, lim=25):
                key = (f_like, l_like)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    branches.append(
                        f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                        f"WHERE LOWER(first_name) LIKE %s AND LOWER(last_name) LIKE %s LIMIT {lim})"
                    )
                    params.extend([f_like, l_like])

            for tok in (q_last_toks[:2] + q_father_toks[:1]):
                _add_name_pair(f"{first_prefix}%", f"{_pref(tok)}%")

            if len(q_first_toks) > 1:
                _add_name_pair(f"{first_prefix}%", f"{_pref(q_first_toks[-1])}%")

            # Swapped order (e.g. "Sundaram Kavitha" vs "Kavitha Sundaram")
            for tok in q_last_toks[:1]:
                _add_name_pair(f"{_pref(tok)}%", f"{first_prefix}%", lim=20)

            # Combined full name inside first_name column (when TB-WIN last_name is blank)
            if q_last_toks:
                branches.append(
                    f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                    "WHERE LOWER(first_name) LIKE %s LIMIT 20)"
                )
                params.append(f"{first_prefix}%{_pref(q_last_toks[0])}%")

        # 3. First Name + DOB / Birth Year WITHOUT requiring Pincode or Last Name (for different phone + moved/married)
        dob_clauses, dob_params = _build_dob_sql()
        if q_first_toks and dob_clauses:
            first_scan_pattern = f"{q_first_toks[0][:4]}%" if len(q_first_toks[0]) >= 4 else q_first_toks[0]
            first_op = "LIKE" if len(q_first_toks[0]) >= 4 else "="
            branches.append(
                f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                f"WHERE LOWER(first_name) {first_op} %s AND ({' OR '.join(dob_clauses)}) LIMIT 30)"
            )
            params.append(first_scan_pattern)
            params.extend(dob_params)

        # 4-7. Pincode-anchored branches (current & previous pincode via idx_tbwin_reg_pincode*)
        for pin in all_pins[:2]:
            if q_first_toks:
                f_pref = _pref(q_first_toks[0])
                branches.append(
                    f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                    "WHERE pincode = %s AND LOWER(first_name) LIKE %s LIMIT 25)"
                )
                params.extend([pin, f"{f_pref}%"])

            if q_last_toks:
                l_pref = _pref(q_last_toks[-1])
                branches.append(
                    f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                    "WHERE pincode = %s AND LOWER(last_name) LIKE %s LIMIT 25)"
                )
                params.extend([pin, f"{l_pref}%"])

            if dob_clauses:
                branches.append(
                    f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                    f"WHERE pincode = %s AND ({' OR '.join(dob_clauses)}) LIMIT 25)"
                )
                params.append(pin)
                params.extend(dob_params)

            if addr_tokens:
                addr_clauses = " OR ".join(["LOWER(address) LIKE %s"] * len(addr_tokens[:3]))
                branches.append(
                    f"(SELECT {self._REG_SELECT} FROM tbwin_beneficiary_registration_prod_latest "
                    f"WHERE pincode = %s AND ({addr_clauses}) LIMIT 25)"
                )
                params.append(pin)
                params.extend([f"%{t}%" for t in addr_tokens[:3]])

        return branches, params

    def search_candidates(self, query, limit=10):
        has_dsn = bool((getattr(settings, "TBWIN_DATABASE_URL", "") or "").strip())
        if not has_dsn and self.DB_ALIAS not in connections.databases:
            return []

        branches, params = self._build_candidate_union(query)
        if not branches:
            return []

        non_vacc_sql = ", ".join(
            f"'{s}'" for s in sorted(_NON_VACCINATED_STATUSES)
        )
        candidates_cte = "\n            UNION ALL\n            ".join(branches)
        sql = f"""
            WITH candidates AS (
                {candidates_cte}
            )
            SELECT
                r.*,
                v.is_vaccinated AS v_is_vaccinated,
                v.vaccination_date AS v_date,
                v.batch_number AS v_batch,
                v.material_name AS v_material,
                v.village_name AS v_village_name,
                ccp.cold_chain_name AS facility_name
            FROM candidates r
            LEFT JOIN tbwin_vaccination_prod v
                ON v.beneficiary_reference_id = r.beneficiary_reference_id
            LEFT JOIN m_cold_chain_point ccp
                ON ccp.site_id = COALESCE(NULLIF(v.session_site_id, ''), r.site_id)
            WHERE (
                LOWER(TRIM(COALESCE(CAST(v.is_vaccinated AS TEXT), ''))) IN ('true', '1', 'yes', 't')
                OR LOWER(TRIM(COALESCE(CAST(r.vaccination_status AS TEXT), ''))) NOT IN ({non_vacc_sql})
            )
            LIMIT 100
        """

        by_ben_id = {}
        with self._cursor() as cursor:
            cursor.execute(sql, params)
            cols = [col[0] for col in cursor.description]
            for row in cursor.fetchall():
                rec = dict(zip(cols, row))
                has_vacc = str(rec.get("v_is_vaccinated") or "").strip().lower() in {"true", "1", "yes", "t"}
                is_vacc = parse_is_vaccinated(rec.get("vaccination_status"), has_vaccination_row=has_vacc)
                if not is_vacc:
                    continue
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
                    "ben_mob": rec.get("ben_mob") or "",
                    "dob": rec.get("dob") or rec.get("ben_dob") or "",
                    "ben_dob": rec.get("ben_dob") or "",
                    "ben_yob": rec.get("ben_yob") or "",
                    "date": rec.get("date") or "",
                    "registration_mode": rec.get("registration_mode") or "",
                    "vaccination_status": rec.get("vaccination_status") or "",
                    "is_vaccinated": True,
                    "registry_status": "Vaccinated",
                    "beneficiary_type_name": rec.get("beneficiary_type_name") or "",
                    "pincode": rec.get("pincode") or "",
                    "address": rec.get("address") or "",
                    "village_name": rec.get("v_village_name") or "",
                    "facility_id": rec.get("facility_id") or "",
                    "site_id": rec.get("site_id") or "",
                    "approved_by": rec.get("approved_by") or "",
                    "date_created": rec.get("date_created") or "",
                    "vaccination_date": v_date,
                    "vaccine_name": rec.get("v_material") or "Adult BCG",
                    "batch_number": rec.get("v_batch") or "",
                    "facility": rec.get("facility_name") or "",
                }
                sc, reasons = score_candidate(cand, query)
                if _is_acceptable_candidate(sc, reasons, query):
                    cand["score"] = sc
                    cand["confidence_tier"] = _confidence_tier(sc)
                    cand["matched_on"] = reasons
                    cand["phone_differs"] = _phone_differs_from_query(cand, query)
                    key = cand["beneficiary_id"] or cand["beneficiary_reference_id"] or str(len(by_ben_id))
                    prev = by_ben_id.get(key)
                    if prev is None or cand["score"] > prev["score"]:
                        by_ben_id[key] = cand

        scored = list(by_ben_id.values())
        scored.sort(key=lambda c: (-c["score"], c.get("full_name", "")))
        return scored[:limit]


def get_registry_provider():
    backend = getattr(settings, "VACCINE_REGISTRY_BACKEND", "local")
    has_dsn = bool((getattr(settings, "TBWIN_DATABASE_URL", "") or "").strip())
    if backend == "tbwin" and (has_dsn or "tbwin" in connections.databases):
        return TbWinPostgresProvider()
    return LocalBcgRegistryProvider()


def search_vaccine_registry(query, limit=10):
    has_criteria = any(
        str(query.get(k) or "").strip()
        for k in (
            "beneficiary_id",
            "mobile",
            "secondary_phones",
            "secondary_phone",
            "previous_phone_number",
            "contact_person_phone",
            "first_name",
            "last_name",
            "father_husband_name",
            "dob",
            "pincode",
            "previous_pincode",
            "address",
            "previous_address",
            "contact_person_address",
        )
    )
    if not has_criteria:
        return {
            "exists": False,
            "total_matches": 0,
            "matches": [],
            "error": "Please enter at least one search criterion (Mobile, Name, DOB, Pincode, or Address).",
        }

    provider = get_registry_provider()
    try:
        matches = provider.search_candidates(query, limit=limit)
    except Exception as exc:
        logger.warning("Vaccine registry lookup failed (%s): %s", type(provider).__name__, exc)
        return {
            "exists": False,
            "total_matches": 0,
            "matches": [],
            "error": "Vaccine registry lookup is temporarily unavailable. You may enter vaccination details manually below.",
        }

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
