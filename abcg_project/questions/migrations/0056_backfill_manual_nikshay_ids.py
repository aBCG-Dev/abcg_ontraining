# Generated manually to separate data backfill from 0055 schema/index creation
# so PostgreSQL does not hit "cannot CREATE INDEX ... because it has pending trigger events".

from django.db import migrations


_PLACEHOLDERS = {"", "-", "--", "na", "n/a", "none", "null", "nil", "0"}


def _clean_id(raw):
    txt = str(raw or "").strip()
    return "" if txt.lower() in _PLACEHOLDERS else txt


def _trunc(val, max_len):
    txt = str(val or "").strip()
    return txt[:max_len] if len(txt) > max_len else txt


def backfill_manual_nikshay_ids(apps, schema_editor):
    Participant = apps.get_model("questions", "Participant")
    TptIndividual = apps.get_model("questions", "TptIndividual")
    IneligibleIndividual = apps.get_model("questions", "IneligibleIndividual")
    NikshayRecord = apps.get_model("questions", "NikshayRecord")

    # Preload all existing NikshayRecord rows in a single query for fast Postgres execution
    existing_rows = list(NikshayRecord.objects.all())
    by_study = {}
    by_nikshay = {}
    to_update = []
    seen_update_pks = set()

    for rec in existing_rows:
        cleaned = _trunc(_clean_id(rec.nikshay_id), 100)
        if cleaned and cleaned != rec.nikshay_id:
            rec.nikshay_id = cleaned
            to_update.append(rec)
            seen_update_pks.add(rec.pk)
        if rec.study_id and rec.study_id not in by_study:
            by_study[rec.study_id] = rec
        key = (cleaned or "").lower()
        if key and key not in by_nikshay:
            by_nikshay[key] = rec

    to_create = []
    cohort_specs = (
        (Participant, "Participant", "participant_id"),
        (TptIndividual, "TPT", "tpt_individual_id"),
        (IneligibleIndividual, "Ineligible", "ineligible_individual_id"),
    )
    for model_cls, cohort_label, fk_field in cohort_specs:
        qs = model_cls.objects.filter(nikshay_id__isnull=False).exclude(nikshay_id="")
        for obj in qs.iterator():
            cleaned = _trunc(_clean_id(obj.nikshay_id), 100)
            if not cleaned:
                continue
            study_id = _trunc(getattr(obj, "study_id", ""), 50)
            rec = by_study.get(study_id) if study_id else None
            if not rec:
                rec = by_nikshay.get(cleaned.lower())

            if rec is not None:
                changed = False
                if _clean_id(rec.nikshay_id).lower() != cleaned.lower():
                    rec.nikshay_id = cleaned
                    rec.office_sync_status = "PENDING_EXPORT"
                    changed = True
                if getattr(rec, fk_field) is None:
                    setattr(rec, fk_field, obj.pk)
                    changed = True
                if not rec.study_id and study_id:
                    rec.study_id = study_id
                    by_study[study_id] = rec
                    changed = True
                if changed and rec.pk and rec.pk not in seen_update_pks:
                    to_update.append(rec)
                    seen_update_pks.add(rec.pk)
            else:
                kwargs = {
                    "nikshay_id": cleaned,
                    "study_id": study_id,
                    "screening_id": _trunc(getattr(obj, "screening_id", ""), 50),
                    "cohort": cohort_label,
                    "full_name": _trunc(getattr(obj, "full_name", ""), 250),
                    "contact_number": _trunc(getattr(obj, "contact_number", ""), 20),
                    "gender": _trunc(getattr(obj, "gender", ""), 20),
                    "age": getattr(obj, "age", None),
                    "dob": getattr(obj, "dob", None),
                    "state": _trunc(getattr(obj, "state", ""), 100),
                    "district": _trunc(getattr(obj, "district", ""), 100),
                    "tb_unit": _trunc(getattr(obj, "tb_unit", ""), 100),
                    "source": "Migration Backfill",
                    "office_sync_status": "PENDING_EXPORT",
                    "match_status": "PENDING_CHECK",
                    fk_field: obj.pk,
                }
                rec = NikshayRecord(**kwargs)
                to_create.append(rec)
                if study_id and study_id not in by_study:
                    by_study[study_id] = rec
                if cleaned.lower() not in by_nikshay:
                    by_nikshay[cleaned.lower()] = rec

    if to_update:
        NikshayRecord.objects.bulk_update(
            to_update,
            [
                "nikshay_id",
                "study_id",
                "office_sync_status",
                "participant",
                "tpt_individual",
                "ineligible_individual",
            ],
            batch_size=500,
        )
    if to_create:
        NikshayRecord.objects.bulk_create(to_create, batch_size=500)


class Migration(migrations.Migration):

    dependencies = [
        ("questions", "0055_add_nikshay_sync_fields_and_backfill"),
    ]

    operations = [
        migrations.RunPython(backfill_manual_nikshay_ids, migrations.RunPython.noop),
    ]
