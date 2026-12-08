from django.db import migrations


def add_widow_marital_status(apps, schema_editor):
    Question = apps.get_model("questions", "Question")
    Option = apps.get_model("questions", "Option")

    q_ms = Question.objects.filter(code="marital_status").first()
    if not q_ms:
        q_ms = Question.objects.create(
            code="marital_status",
            label="Marital Status",
            step=3,
            field_type="select",
            display_order=0,
            is_active=True,
        )

    existing_widow = Option.objects.filter(question=q_ms, name__iexact="Widow").first()
    if existing_widow:
        if not existing_widow.is_active:
            existing_widow.is_active = True
            existing_widow.save(update_fields=["is_active"])
        return

    existing_widowed = Option.objects.filter(question=q_ms, name__iexact="Widowed").first()
    if existing_widowed:
        existing_widowed.name = "Widow"
        existing_widowed.is_active = True
        existing_widowed.save(update_fields=["name", "is_active"])
        return

    max_order = (
        Option.objects.filter(question=q_ms).order_by("-display_order").values_list("display_order", flat=True).first()
    )
    next_order = (max_order + 1) if max_order is not None else 0
    code = "widow"
    if Option.objects.filter(question=q_ms, code=code).exists():
        code = "widow_status"
    Option.objects.create(
        question=q_ms,
        code=code,
        name="Widow",
        display_order=next_order,
        is_active=True,
    )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("questions", "0049_renumber_existing_participants"),
    ]

    operations = [
        migrations.RunPython(add_widow_marital_status, reverse_code=noop_reverse),
    ]
