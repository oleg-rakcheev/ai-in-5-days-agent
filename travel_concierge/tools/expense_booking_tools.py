"""Policy validation, trip booking and expense submission tools with HITL gates."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import ValidationError

from travel_concierge.catalog import MOCK_FLIGHTS, MOCK_HOTELS, POLICY_LIMITS
from travel_concierge.config import get_settings
from travel_concierge.observability import redact_pii
from travel_concierge.schemas import (
    CabinClass,
    ExpenseCategory,
    ExpensePolicyCheckRequest,
    ExpenseReportRequest,
    TripBookingRequest,
)


def booking_requires_confirmation(
    traveler_name: str,
    flight_id: str,
    hotel_id: str,
    nights: int,
    total_cost_eur: float,
    business_justification: str,
) -> bool:
    """HITL predicate: requires human confirmation when total booking cost meets threshold."""
    threshold = get_settings().booking_confirmation_threshold_eur
    return float(total_cost_eur) >= threshold


def expense_requires_confirmation(
    category: ExpenseCategory,
    amount_eur: float,
    merchant: str,
    trip_reference: str,
    notes: str = "",
) -> bool:
    """HITL predicate: requires human confirmation when expense amount meets threshold."""
    threshold = get_settings().expense_confirmation_threshold_eur
    return float(amount_eur) >= threshold


def validate_expense_policy(
    category: ExpenseCategory,
    amount_eur: float,
    nights: int = 1,
    flight_duration_hours: float = 2.0,
    cabin_class: CabinClass = CabinClass.ECONOMY,
) -> dict[str, Any]:
    """Checks a proposed travel or expense item against synthetic corporate travel policy.

    Always call this tool before creating a trip booking or submitting an expense report.

    Args:
        category: Expense category ("flight", "hotel", "meals", "ground_transport",
            "conference" or disallowed categories).
        amount_eur: Total amount in EUR to check against policy caps.
        nights: Number of nights or days for per-diem/hotel caps (default 1).
        flight_duration_hours: Flight length in hours for business-class eligibility (default 2.0).
        cabin_class: Cabin class ("economy", "premium_economy" or "business").

    Returns:
        A dict with "status", "compliant" (bool), "violations" (list of strings),
        "requires_human_confirmation" (bool) and "policy_summary".
    """
    try:
        req = ExpensePolicyCheckRequest(
            category=category,
            amount_eur=amount_eur,
            nights=nights,
            flight_duration_hours=flight_duration_hours,
            cabin_class=cabin_class,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid policy check input: {exc.errors()[0]['msg']}",
            "recovery_hint": "Provide a valid ExpenseCategory and positive EUR amount.",
        }

    violations: list[str] = []
    cat = req.category.value

    if cat in POLICY_LIMITS["disallowed_categories"]:
        violations.append(f"Category '{cat}' is strictly non-reimbursable under corporate policy.")

    if cat == "hotel":
        nightly = req.amount_eur / req.nights
        cap = POLICY_LIMITS["hotel_max_per_night_eur"]
        if nightly > cap:
            violations.append(
                f"Hotel nightly rate {nightly:.2f} EUR exceeds cap of {cap:.2f} EUR/night."
            )

    if cat == "meals":
        daily = req.amount_eur / req.nights
        cap = POLICY_LIMITS["meals_max_per_day_eur"]
        if daily > cap:
            violations.append(
                f"Daily meals cost {daily:.2f} EUR exceeds per-diem cap of {cap:.2f} EUR/day."
            )

    if cat == "ground_transport" and req.amount_eur > POLICY_LIMITS["ground_transport_max_eur"]:
        violations.append(
            f"Ground transport {req.amount_eur:.2f} EUR exceeds {POLICY_LIMITS['ground_transport_max_eur']:.2f} EUR cap."
        )

    if cat == "conference" and req.amount_eur > POLICY_LIMITS["conference_max_eur"]:
        violations.append(
            f"Conference fee {req.amount_eur:.2f} EUR exceeds {POLICY_LIMITS['conference_max_eur']:.2f} EUR cap."
        )

    if cat == "flight" and req.cabin_class == CabinClass.BUSINESS:
        min_hours = POLICY_LIMITS["business_class_min_flight_hours"]
        if req.flight_duration_hours < min_hours:
            violations.append(
                f"Business class requires flights >= {min_hours:.1f} hours "
                f"(requested flight is {req.flight_duration_hours:.1f} hours)."
            )

    settings = get_settings()
    needs_confirmation = (
        req.amount_eur >= settings.booking_confirmation_threshold_eur
        if cat in {"flight", "hotel"}
        else req.amount_eur >= settings.expense_confirmation_threshold_eur
    )

    return {
        "status": "ok",
        "category": cat,
        "amount_eur": round(req.amount_eur, 2),
        "compliant": len(violations) == 0,
        "violations": violations,
        "requires_human_confirmation": needs_confirmation,
        "policy_summary": (
            "Compliant with corporate travel policy."
            if not violations
            else "Policy violation detected; do not book or submit without adjusting."
        ),
    }


def create_trip_booking(
    traveler_name: str,
    flight_id: str,
    hotel_id: str,
    nights: int,
    total_cost_eur: float,
    business_justification: str,
) -> dict[str, Any]:
    """Creates a synthetic trip booking reservation for a verified flight and hotel.

    High-stakes action: guarded by ADK `require_confirmation` for bookings >= 500 EUR.
    Always run `validate_expense_policy` before calling this tool.

    Args:
        traveler_name: Name of the traveler (PII is redacted in stored records).
        flight_id: Valid flight ID matching `FLT-xxxx` from `search_mock_flights`.
        hotel_id: Valid hotel ID matching `HTL-xxxx` from `search_mock_hotels`.
        nights: Number of hotel nights (1-30).
        total_cost_eur: Total combined trip cost in EUR.
        business_justification: Short business reason for the trip.

    Returns:
        A dict with "status", "booking_reference", "flight", "hotel", "total_cost_eur"
        and "approval_note", or "error_message" and "recovery_hint".
    """
    try:
        req = TripBookingRequest(
            traveler_name=traveler_name,
            flight_id=flight_id,
            hotel_id=hotel_id,
            nights=nights,
            total_cost_eur=total_cost_eur,
            business_justification=business_justification,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid booking request: {exc.errors()[0]['msg']}",
            "recovery_hint": (
                "Ensure flight_id matches FLT-xxxx, hotel_id matches HTL-xxxx and "
                "business_justification is at least 5 characters."
            ),
        }

    flight = next((f for f in MOCK_FLIGHTS if f["flight_id"] == req.flight_id), None)
    if not flight:
        return {
            "status": "error",
            "error_message": f"Flight ID '{req.flight_id}' does not exist in the catalog.",
            "recovery_hint": "Call search_mock_flights to retrieve a valid FLT-xxxx ID.",
        }

    hotel = next((h for h in MOCK_HOTELS if h["hotel_id"] == req.hotel_id), None)
    if not hotel:
        return {
            "status": "error",
            "error_message": f"Hotel ID '{req.hotel_id}' does not exist in the catalog.",
            "recovery_hint": "Call search_mock_hotels to retrieve a valid HTL-xxxx ID.",
        }

    booking_ref = f"TRP-{uuid.uuid4().hex[:8].upper()}"
    return {
        "status": "confirmed",
        "booking_reference": booking_ref,
        "traveler": redact_pii(req.traveler_name),
        "flight": flight,
        "hotel": hotel,
        "nights": req.nights,
        "total_cost_eur": round(req.total_cost_eur, 2),
        "business_justification": redact_pii(req.business_justification),
        "approval_note": "Synthetic booking created after policy and HITL checks.",
    }


def submit_expense_report(
    category: ExpenseCategory,
    amount_eur: float,
    merchant: str,
    trip_reference: str,
    notes: str = "",
) -> dict[str, Any]:
    """Submits a synthetic expense report item for reimbursement.

    High-stakes action: guarded by ADK `require_confirmation` for expenses >= 250 EUR
    and policy-blocked for disallowed categories.

    Args:
        category: Reimbursable ExpenseCategory ("flight", "hotel", "meals",
            "ground_transport" or "conference").
        amount_eur: Expense amount in EUR.
        merchant: Merchant or vendor name.
        trip_reference: Trip booking reference (for example, "TRP-1234ABCD").
        notes: Optional short description (any PII is automatically redacted).

    Returns:
        A dict with "status", "expense_id", "category", "amount_eur" and "merchant",
        or "error_message" and "recovery_hint".
    """
    try:
        req = ExpenseReportRequest(
            category=category,
            amount_eur=amount_eur,
            merchant=merchant,
            trip_reference=trip_reference,
            notes=notes,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid expense report: {exc.errors()[0]['msg']}",
            "recovery_hint": "Confirm category, positive amount_eur, merchant and trip_reference.",
        }

    if req.category.value in POLICY_LIMITS["disallowed_categories"]:
        return {
            "status": "blocked",
            "error_message": f"Category '{req.category.value}' is not reimbursable.",
            "recovery_hint": "Inform the traveler that this expense category is disallowed.",
        }

    expense_id = f"EXP-{uuid.uuid4().hex[:8].upper()}"
    return {
        "status": "submitted",
        "expense_id": expense_id,
        "category": req.category.value,
        "amount_eur": round(req.amount_eur, 2),
        "merchant": redact_pii(req.merchant),
        "trip_reference": req.trip_reference,
        "notes": redact_pii(req.notes),
    }
