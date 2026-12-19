from .models import GlobalSettings
from .classification_core import classify_clinical_status, evaluate_eligibility_core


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
        return evaluate_eligibility_core(
            participant_data,
            bmi_threshold=settings.bmi_threshold,
            age_threshold=settings.age_threshold,
        )

    @classmethod
    def evaluate_classification(cls, participant_data):
        """
        Server-side validation/audit of cohort classification.
        Recomputes classification and classification_reason based on clinical metrics.
        Returns a tuple: (classification, classification_reason)
        """
        eligible, _, _ = cls.evaluate_eligibility(participant_data)
        return classify_clinical_status(participant_data, eligible=eligible)


