"""The Roleplay section's scenario calls (Priya Sharma, Rajesh Verma, ...) run in the monolith, but are graded
and coached here, with the same brochure-grounded scorecard, IRDAI flags and customer pushback as lead calls."""
from types import SimpleNamespace

from .schemas import ScenarioCustomer


def as_lead(customer: ScenarioCustomer) -> SimpleNamespace:
    """The scenario customer in the shape the scorecard reads from a lead."""
    return SimpleNamespace(
        name=customer.name, age=customer.age, location=customer.location,
        intent=f"{customer.category} {customer.financial_goals}".strip(), inferred_need=customer.concerns,
        family_profile=customer.family_profile or customer.occupation, vehicle_profile="", annual_income=None,
        cibil_score=None, gst_value=customer.gst_value, vehicle_value=customer.vehicle_value,
        liabilities=customer.liabilities,
        policy_id=None, ai_guidance=None)
