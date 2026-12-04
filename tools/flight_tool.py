
# Example free API usage
# - AviationStack


# create api key
# https://aviationstack.com/
# pip install requests

import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("AVIATIONSTACK_API_KEY")
API_URL = "https://api.aviationstack.com/v1/flights"


def search_flights(query, origin="", destination=""):
    if not API_KEY:
        raise RuntimeError("AVIATIONSTACK_API_KEY is not configured.")
    if not origin or not destination:
        return "Enter both origin and destination IATA airport codes to search flights."
    if not re.fullmatch(r"[A-Za-z]{3}", origin) or not re.fullmatch(
        r"[A-Za-z]{3}", destination
    ):
        raise ValueError("Origin and destination must be three-letter IATA airport codes.")

    params = {
        "access_key": API_KEY,
        "limit": 5,
        "dep_iata": origin.upper(),
        "arr_iata": destination.upper(),
    }

    response = requests.get(API_URL, params=params, timeout=20)
    response.raise_for_status()
    data = response.json()
    if data.get("error"):
        raise RuntimeError(f"AviationStack error: {data['error'].get('message', data['error'])}")

    flights = []
    if "data" in data:
        for flight in data["data"]:
            airline = flight.get("airline", {}).get("name", "Unknown")
            flight_number = flight.get("flight", {}).get("iata", "Unknown")
            flight_date = flight.get("flight_date", "Unknown")
            departure = flight.get("departure", {})
            arrival = flight.get("arrival", {})
            status = flight.get("flight_status", "Unknown")
            flights.append(
                f"- {airline} {flight_number} ({flight_date}): "
                f"{departure.get('airport', 'Unknown')} "
                f"({departure.get('scheduled', 'time unavailable')}) → "
                f"{arrival.get('airport', 'Unknown')} "
                f"({arrival.get('scheduled', 'time unavailable')}); status: {status}"
            )

    if not flights:
        return (
            f"No flight-status results were found for {origin.upper()} → "
            f"{destination.upper()}. AviationStack provides flight status, not ticket prices."
        )
    return (
        "Flight status results (not ticket prices):\n"
        + "\n".join(flights)
        + f"\n\nSearch context: {query}"
    )