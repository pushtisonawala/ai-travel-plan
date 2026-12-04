import unittest
from datetime import date, timedelta
from unittest.mock import patch

from tools.export_tool import create_calendar_event, create_itinerary_markdown
from tools.flight_tool import search_flights
from tools.packing_tool import create_packing_checklist
from tools.weather_tool import get_weather


class TravelHelperTests(unittest.TestCase):
    def test_calendar_export_uses_exclusive_end_and_escapes_text(self):
        calendar = create_calendar_event(
            "Tokyo, Japan",
            date(2026, 12, 4),
            date(2026, 12, 8),
            "Day 1: Food; museums",
        )

        self.assertIn("DTSTART;VALUE=DATE:20261204", calendar)
        self.assertIn("DTEND;VALUE=DATE:20261209", calendar)
        self.assertIn("SUMMARY:Trip to Tokyo\\, Japan", calendar)
        self.assertIn("DESCRIPTION:Day 1: Food\\; museums", calendar)
        self.assertTrue(calendar.endswith("\r\n"))

    def test_calendar_export_rejects_reversed_dates(self):
        with self.assertRaises(ValueError):
            create_calendar_event("Tokyo", date(2026, 12, 9), date(2026, 12, 8), "")

    def test_markdown_export_contains_trip_context(self):
        markdown = create_itinerary_markdown(
            "Tokyo",
            date(2026, 12, 4),
            date(2026, 12, 8),
            "Day 1: Explore",
            "2 travelers; relaxed pace",
        )

        self.assertIn("# Trip to Tokyo", markdown)
        self.assertIn("2026-12-04 to 2026-12-08", markdown)
        self.assertIn("Day 1: Explore", markdown)

    def test_packing_list_adapts_to_weather_and_interests(self):
        checklist = create_packing_checklist(
            4,
            "beach hiking",
            [{"code": 63, "low_c": 7}],
        )
        entries = {item for _, item, _ in checklist}

        self.assertIn("Compact rain jacket or umbrella", entries)
        self.assertIn("Warm layers", entries)
        self.assertIn("Swimwear", entries)
        self.assertIn("Small daypack", entries)

    @patch("tools.weather_tool.requests.get")
    def test_weather_request_is_limited_to_forecast_window(self, get):
        class Response:
            def __init__(self, data):
                self.data = data

            def raise_for_status(self):
                return None

            def json(self):
                return self.data

        get.side_effect = [
            Response(
                {
                    "results": [
                        {
                            "name": "Tokyo",
                            "country": "Japan",
                            "latitude": 35.68,
                            "longitude": 139.69,
                        }
                    ]
                }
            ),
            Response(
                {
                    "daily": {
                        "time": ["2026-12-04"],
                        "weather_code": [0],
                        "temperature_2m_max": [12],
                        "temperature_2m_min": [5],
                        "precipitation_probability_max": [10],
                    }
                }
            ),
        ]
        start = date.today()
        end = start + timedelta(days=30)

        result = get_weather("Tokyo", start, end)

        forecast_params = get.call_args.kwargs["params"]
        self.assertEqual(
            forecast_params["end_date"],
            (start + timedelta(days=15)).isoformat(),
        )
        self.assertIn("16 days", result["message"])
        self.assertEqual(result["daily"][0]["condition"], "Clear sky")

    @patch("tools.flight_tool.requests.get")
    def test_flight_search_filters_route_and_discloses_status_only(self, get):
        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "data": [
                        {
                            "airline": {"name": "Example Air"},
                            "flight": {"iata": "EA123"},
                            "flight_date": "2026-12-04",
                            "departure": {
                                "airport": "San Francisco",
                                "scheduled": "2026-12-04T08:00:00+00:00",
                            },
                            "arrival": {
                                "airport": "Tokyo Haneda",
                                "scheduled": "2026-12-05T12:00:00+00:00",
                            },
                            "flight_status": "scheduled",
                        }
                    ]
                }

        get.return_value = Response()
        with patch("tools.flight_tool.API_KEY", "test-key"):
            result = search_flights("Trip to Tokyo", "sfo", "hnd")

        self.assertIn("dep_iata", get.call_args.kwargs["params"])
        self.assertEqual(get.call_args.kwargs["params"]["dep_iata"], "SFO")
        self.assertEqual(get.call_args.kwargs["params"]["arr_iata"], "HND")
        self.assertIn("not ticket prices", result)
        self.assertIn("Example Air EA123", result)


if __name__ == "__main__":
    unittest.main()
