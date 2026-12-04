from datetime import date, timedelta

import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Rain showers",
    82: "Heavy rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with hail",
}


def geocode_location(name):
    response = requests.get(
        GEOCODING_URL,
        params={"name": name, "count": 1, "language": "en", "format": "json"},
        timeout=15,
    )
    response.raise_for_status()
    results = response.json().get("results", [])
    if not results:
        return None

    location = results[0]
    return {
        "name": location.get("name", name),
        "region": location.get("admin1", ""),
        "country": location.get("country", ""),
        "latitude": location["latitude"],
        "longitude": location["longitude"],
    }


def get_weather(destination, start_date, end_date):
    if end_date < start_date:
        raise ValueError("Trip end date cannot be before its start date.")

    location = geocode_location(destination)
    if not location:
        return {"location": None, "daily": [], "message": f"Could not find {destination}."}

    today = date.today()
    latest_forecast_date = today + timedelta(days=15)
    if start_date > latest_forecast_date:
        return {
            "location": location,
            "daily": [],
            "message": "A reliable forecast is not available yet for these trip dates.",
        }

    forecast_end = min(end_date, latest_forecast_date)
    forecast_start = max(start_date, today)
    response = requests.get(
        FORECAST_URL,
        params={
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max"
            ),
            "timezone": "auto",
            "start_date": forecast_start.isoformat(),
            "end_date": forecast_end.isoformat(),
        },
        timeout=20,
    )
    response.raise_for_status()
    daily = response.json().get("daily", {})
    forecast = []
    for index, forecast_date in enumerate(daily.get("time", [])):
        code = daily.get("weather_code", [None])[index]
        forecast.append(
            {
                "date": forecast_date,
                "condition": WEATHER_CODES.get(code, "Conditions unavailable"),
                "code": code,
                "high_c": daily.get("temperature_2m_max", [None])[index],
                "low_c": daily.get("temperature_2m_min", [None])[index],
                "precipitation_probability": daily.get(
                    "precipitation_probability_max", [None]
                )[index],
            }
        )

    message = ""
    if end_date > latest_forecast_date:
        message = "Forecast shown only for the next 16 days; later dates are not available yet."
    return {"location": location, "daily": forecast, "message": message}
