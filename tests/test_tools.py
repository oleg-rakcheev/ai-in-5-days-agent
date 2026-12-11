"""Unit tests for tools, Pydantic validation, HITL predicates and guided errors."""

from __future__ import annotations

from travel_concierge.schemas import CabinClass, ExpenseCategory
from travel_concierge.tools.expense_booking_tools import (
    booking_requires_confirmation,
    create_trip_booking,
    expense_requires_confirmation,
    submit_expense_report,
    validate_expense_policy,
)
from travel_concierge.tools.travel_research_tools import (
    convert_currency,
    get_destination_weather,
    search_mock_flights,
    search_mock_hotels,
)


def test_search_mock_flights_returns_valid_flight() -> None:
    res = search_mock_flights("Munich", "London", CabinClass.ECONOMY)
    assert res["status"] == "ok"
    assert res["count"] == 1
    assert res["flights"][0]["flight_id"] == "FLT-1001"


def test_search_mock_flights_guided_error_when_missing() -> None:
    res = search_mock_flights("Munich", "Atlantis", CabinClass.ECONOMY)
    assert res["status"] == "error"
    assert "recovery_hint" in res


def test_search_mock_hotels_computes_total() -> None:
    res = search_mock_hotels("London", nights=3, max_nightly_rate_eur=250.0)
    assert res["status"] == "ok"
    assert res["hotels"][0]["hotel_id"] == "HTL-2001"
    assert res["hotels"][0]["total_eur"] == 585.0


def test_weather_rejects_unsupported_city_with_hint() -> None:
    res = get_destination_weather("Atlantis", days=3)
    assert res["status"] == "error"
    assert "supported cities" in res["recovery_hint"].lower()


def test_convert_currency_identity() -> None:
    res = convert_currency(100.0, "EUR", "EUR")
    assert res["status"] == "ok"
    assert res["converted_amount"] == 100.0


def test_validate_policy_rejects_short_haul_business_class() -> None:
    res = validate_expense_policy(
        category=ExpenseCategory.FLIGHT,
        amount_eur=680.0,
        flight_duration_hours=2.0,
        cabin_class=CabinClass.BUSINESS,
    )
    assert res["status"] == "ok"
    assert res["compliant"] is False
    assert any("6.0 hours" in v for v in res["violations"])


def test_validate_policy_rejects_disallowed_category() -> None:
    res = validate_expense_policy(category=ExpenseCategory.GAMBLING, amount_eur=50.0)
    assert res["compliant"] is False


def test_hitl_confirmation_predicates() -> None:
    assert booking_requires_confirmation(
        "Alex", "FLT-1001", "HTL-2001", 2, 600.0, "Client workshop"
    ) is True
    assert booking_requires_confirmation(
        "Alex", "FLT-1001", "HTL-2001", 1, 400.0, "Client workshop"
    ) is False
    assert expense_requires_confirmation(
        ExpenseCategory.CONFERENCE, 300.0, "CloudConf", "TRP-1111"
    ) is True
    assert expense_requires_confirmation(
        ExpenseCategory.MEALS, 45.0, "Bistro", "TRP-1111"
    ) is False


def test_create_trip_booking_redacts_pii_and_validates_ids() -> None:
    bad = create_trip_booking("Alex", "INVALID", "HTL-2001", 2, 500.0, "Summit")
    assert bad["status"] == "error"
    assert "recovery_hint" in bad

    good = create_trip_booking(
        "Alex (alex.doe@example.com)",
        "FLT-1001",
        "HTL-2001",
        2,
        600.0,
        "Client workshop in London",
    )
    assert good["status"] == "confirmed"
    assert "[REDACTED_EMAIL]" in good["traveler"]


def test_submit_expense_blocks_disallowed() -> None:
    res = submit_expense_report(
        ExpenseCategory.LUXURY_GIFTS, 120.0, "Boutique", "TRP-9999"
    )
    assert res["status"] == "blocked"
