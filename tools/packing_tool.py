def create_packing_checklist(days, interests="", forecast=None):
    days = max(1, days)
    interests = interests.lower()
    forecast = forecast or []
    checklist = [
        ("Documents", "Passport or government ID", "1 per traveler"),
        ("Documents", "Bookings, travel insurance, and emergency contacts", "1 set"),
        ("Essentials", "Phone, chargers, and power bank", "1 set per traveler"),
        ("Essentials", "Prescription medicines and basic first aid", "As needed"),
        ("Clothing", "Everyday outfits", f"{days} per traveler"),
        ("Clothing", "Underwear and socks", f"{days} per traveler"),
        ("Clothing", "Comfortable walking shoes", "1 pair per traveler"),
        ("Toiletries", "Personal toiletries and sunscreen", "Travel size"),
    ]

    codes = {day.get("code") for day in forecast if day.get("code") is not None}
    if codes.intersection({51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99}):
        checklist.append(("Weather", "Compact rain jacket or umbrella", "1 per traveler"))
    if any(
        day.get("low_c") is not None and day["low_c"] < 10
        for day in forecast
    ):
        checklist.append(("Weather", "Warm layers", "At least 1 per traveler"))
    if any(word in interests for word in ("beach", "swim", "snorkel")):
        checklist.extend(
            [
                ("Activities", "Swimwear", "1 per traveler"),
                ("Activities", "Waterproof bag", "Optional"),
            ]
        )
    if any(word in interests for word in ("hike", "hiking", "trek", "outdoor")):
        checklist.extend(
            [
                ("Activities", "Hiking footwear and reusable water bottle", "1 set per traveler"),
                ("Activities", "Small daypack", "1 per traveler"),
            ]
        )

    return checklist
