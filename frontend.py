import os
import re
import uuid
from datetime import date, timedelta

import pydeck as pdk
import requests
import streamlit as st
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

from tools.export_tool import create_calendar_event, create_itinerary_markdown
from tools.packing_tool import create_packing_checklist
from tools.weather_tool import geocode_location, get_weather

load_dotenv()

st.set_page_config(
    page_title="AI Travel Planner",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
        --ink: #172a3a;
        --muted: #647789;
        --line: #e3eaf0;
        --accent: #d76645;
        --accent-dark: #b94d30;
        --surface: #ffffff;
    }

    [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(ellipse at 92% 0%, rgba(223, 237, 232, .62), transparent 34rem),
            #f5f7f8;
        color: var(--ink);
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stMain"] .block-container {
        max-width: 1260px;
        padding-top: 2rem;
        padding-bottom: 4rem;
    }
    [data-testid="stSidebar"] {
        background: #f0f4f4;
        border-right: 1px solid var(--line);
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: var(--muted);
    }
    h1, h2, h3 { color: var(--ink); letter-spacing: -0.035em; }
    h1 { font-size: clamp(2.2rem, 5vw, 3.65rem) !important; line-height: 1.06 !important; }
    h2 { font-size: 1.65rem !important; }
    [data-testid="stCaptionContainer"] p { color: var(--muted); }
    [data-testid="stForm"] {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 20px;
        padding: 1.45rem 1.5rem 1.2rem;
        box-shadow: 0 12px 34px rgba(27, 48, 63, .055);
    }
    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stDateInput"] input,
    [data-testid="stTextArea"] textarea {
        border-radius: 10px;
        border-color: #d9e2e9;
        background: #fff;
    }
    [data-testid="stTextInputRootElement"]:focus-within,
    [data-testid="stNumberInputRootElement"]:focus-within,
    [data-testid="stDateInputRootElement"]:focus-within,
    [data-testid="stTextAreaRootElement"]:focus-within {
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 .15rem rgba(215, 102, 69, .16) !important;
    }
    [data-testid="stBaseButton-primary"] {
        background: var(--accent);
        border-color: var(--accent);
        border-radius: 11px;
        min-height: 2.85rem;
        font-weight: 650;
    }
    [data-testid="stBaseButton-primary"]:hover {
        background: var(--accent-dark);
        border-color: var(--accent-dark);
    }
    [data-testid="stBaseButton-secondary"] {
        border-radius: 10px;
        border-color: #d8e1e7;
    }
    [data-testid="stMetric"] {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 15px;
        padding: 1rem 1.1rem;
    }
    [data-testid="stMetricLabel"] p { color: var(--muted); }
    [data-testid="stExpander"] {
        background: rgba(255, 255, 255, .76);
        border: 1px solid var(--line);
        border-radius: 13px;
    }
    [data-testid="stTabs"] button {
        font-weight: 600;
    }
    .eyebrow {
        color: var(--accent-dark);
        font-size: .76rem;
        font-weight: 750;
        letter-spacing: .14em;
        text-transform: uppercase;
        margin-bottom: .65rem;
    }
    .form-section {
        color: #647789;
        font-size: .76rem;
        font-weight: 750;
        letter-spacing: .12em;
        margin: .45rem 0 .9rem;
        text-transform: uppercase;
    }
    .soft-card {
        background: rgba(255, 255, 255, .78);
        border: 1px solid var(--line);
        border-radius: 16px;
        padding: 1.1rem 1.2rem;
        min-height: 120px;
    }
    .soft-card strong { color: var(--ink); }
    .soft-card span { color: var(--muted); font-size: .92rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=3600)
def cached_geocode(location):
    return geocode_location(location)


@st.cache_data(ttl=3600)
def cached_weather(destination, start_date, end_date):
    return get_weather(destination, start_date, end_date)


def new_thread():
    st.session_state.thread_id = f"travel-{uuid.uuid4().hex}"
    st.session_state.chat_history = []
    st.session_state.trip_data = None
    st.session_state.itinerary = ""
    st.session_state.weather_data = None
    st.session_state.weather_error = ""
    st.session_state.trip_form_version += 1


def trip_preferences(trip):
    return (
        f"Destination: {trip['destination']}\n"
        f"Dates: {trip['start_date'].isoformat()} through "
        f"{trip['end_date'].isoformat()}\n"
        f"Travelers: {trip['travelers']}\n"
        f"Budget: ${trip['budget']:,.2f} USD (user-provided planning budget)\n"
        f"Interests: {trip['interests'] or 'not specified'}\n"
        f"Preferred pace: {trip['pace']}\n"
    )


def render_budget(trip):
    st.caption(
        "These are editable planning allocations—not live airfare, hotel quotes, "
        "or confirmed prices."
    )
    defaults = {
        "Flights": 0.40,
        "Accommodation": 0.30,
        "Meals": 0.15,
        "Local transport": 0.10,
        "Activities": 0.05,
    }
    allocations = []
    columns = st.columns(2)
    for index, (category, share) in enumerate(defaults.items()):
        with columns[index % 2]:
            amount = st.number_input(
                f"{category} allocation (USD)",
                min_value=0.0,
                max_value=max(10000.0, trip["budget"] * 3),
                value=round(trip["budget"] * share, 2),
                step=25.0,
                key=f"budget-{st.session_state.thread_id}-{category}",
            )
        allocations.append((category, amount))

    allocated_total = sum(amount for _, amount in allocations)
    difference = trip["budget"] - allocated_total
    metric_columns = st.columns(3)
    metric_columns[0].metric("Trip budget", f"${trip['budget']:,.2f}")
    metric_columns[1].metric("Allocated", f"${allocated_total:,.2f}")
    metric_columns[2].metric(
        "Remaining" if difference >= 0 else "Over budget",
        f"${abs(difference):,.2f}",
        delta="Within budget" if difference >= 0 else "Reduce allocations",
        delta_color="normal" if difference >= 0 else "inverse",
    )
    st.bar_chart(
        {
            "Category": [category for category, _ in allocations],
            "Allocation (USD)": [amount for _, amount in allocations],
        },
        x="Category",
        y="Allocation (USD)",
    )


def render_weather():
    weather_data = st.session_state.weather_data
    if st.session_state.weather_error:
        st.warning(f"Weather service unavailable: {st.session_state.weather_error}")
    elif not weather_data:
        st.info("Weather outlook is available after creating a trip.")
    elif weather_data["daily"]:
        location = weather_data["location"]
        place = ", ".join(
            part
            for part in (location["name"], location["region"], location["country"])
            if part
        )
        st.caption(f"Forecast for {place}; conditions may change.")
        if weather_data["message"]:
            st.info(weather_data["message"])
        st.dataframe(
            [
                {
                    "Date": day["date"],
                    "Forecast": day["condition"],
                    "High °C": day["high_c"],
                    "Low °C": day["low_c"],
                    "Rain chance %": day["precipitation_probability"],
                }
                for day in weather_data["daily"]
            ],
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info(weather_data["message"])


def render_map(trip):
    route_specs = []
    for line in trip["map_stops"].splitlines():
        if not line.strip():
            continue
        day, separator, places = line.partition(":")
        day_label = day.strip() if separator and day.strip() else "Route"
        stops = [
            stop.strip()
            for stop in re.split(r"[,\n]", places if separator else line)
            if stop.strip()
        ]
        if stops:
            route_specs.append((day_label, stops))
    if not route_specs:
        route_specs = [("Route", [trip["destination"]])]

    routes = []
    locations = []
    geocode_error = ""
    for day_label, stops in route_specs:
        route = []
        for stop in stops:
            try:
                location = cached_geocode(stop)
            except requests.RequestException as error:
                geocode_error = str(error)
                break
            if location:
                route.append({**location, "stop": stop, "day": day_label})
            else:
                st.warning(f"Could not locate map stop: {stop}")
        if route:
            routes.append(route)
            locations.extend(route)
        if geocode_error:
            break

    if geocode_error:
        st.warning(f"Map service unavailable: {geocode_error}")
    elif locations:
        markers = [
            {**location, "label": f"{location['day']}: {location['stop']}"}
            for location in locations
        ]
        layers = [
            pdk.Layer(
                "ScatterplotLayer",
                data=markers,
                get_position="[longitude, latitude]",
                get_radius=500,
                get_fill_color=[35, 115, 210, 210],
                pickable=True,
            )
        ]
        route_colors = (
            [240, 125, 45],
            [60, 160, 100],
            [150, 90, 200],
            [220, 80, 90],
        )
        for index, route in enumerate(routes):
            if len(route) > 1:
                layers.append(
                    pdk.Layer(
                        "PathLayer",
                        data=[
                            {
                                "path": [
                                    [point["longitude"], point["latitude"]]
                                    for point in route
                                ]
                            }
                        ],
                        get_path="path",
                        get_color=list(route_colors[index % len(route_colors)]),
                        width_scale=15,
                        width_min_pixels=3,
                    )
                )
        st.pydeck_chart(
            pdk.Deck(
                layers=layers,
                initial_view_state=pdk.ViewState(
                    latitude=sum(location["latitude"] for location in locations)
                    / len(locations),
                    longitude=sum(location["longitude"] for location in locations)
                    / len(locations),
                    zoom=10 if len(locations) == 1 else 8,
                    pitch=35,
                ),
                tooltip={"text": "{label}"},
            ),
            use_container_width=True,
        )
        st.caption(
            "Stops are connected in the order entered with straight lines, not "
            "turn-by-turn road directions."
        )
        st.dataframe(
            [
                {"Day": location["day"], "Stop": location["stop"]}
                for location in locations
            ],
            hide_index=True,
            use_container_width=True,
        )


def render_packing_and_exports(trip):
    days = (trip["end_date"] - trip["start_date"]).days + 1
    weather_data = st.session_state.weather_data
    forecast = weather_data["daily"] if weather_data else []
    checklist = create_packing_checklist(days, trip["interests"], forecast)
    st.caption("Check items off as you pack; your checklist stays with this trip.")
    for index, (category, item, quantity) in enumerate(checklist):
        st.checkbox(
            f"**{category}** · {item} — {quantity}",
            key=f"packing-{st.session_state.thread_id}-{index}",
        )

    markdown_export = create_itinerary_markdown(
        trip["destination"],
        trip["start_date"],
        trip["end_date"],
        st.session_state.itinerary,
        f"{trip['travelers']} traveler(s); {trip['pace']} pace; "
        f"interests: {trip['interests'] or 'not specified'}",
    )
    calendar_export = create_calendar_event(
        trip["destination"],
        trip["start_date"],
        trip["end_date"],
        st.session_state.itinerary,
    )
    download_name = (
        re.sub(r"[^a-z0-9]+", "-", trip["destination"].lower()).strip("-")
        or "trip"
    )
    st.divider()
    export_columns = st.columns(2)
    export_columns[0].download_button(
        "Download itinerary",
        data=markdown_export,
        file_name=f"{download_name}-itinerary.md",
        mime="text/markdown",
        use_container_width=True,
    )
    export_columns[1].download_button(
        "Add trip to calendar",
        data=calendar_export,
        file_name="travel-itinerary.ics",
        mime="text/calendar",
        use_container_width=True,
    )
    with st.expander("Copy and share this trip"):
        st.caption("Copy the plan below into a message to share it with a companion.")
        st.text_area(
            "Shareable itinerary",
            value=markdown_export,
            height=220,
            label_visibility="collapsed",
        )


for key, default in (
    ("thread_id", f"travel-{uuid.uuid4().hex}"),
    ("chat_history", []),
    ("trip_data", None),
    ("itinerary", ""),
    ("weather_data", None),
    ("weather_error", ""),
    ("trip_form_version", 0),
):
    if key not in st.session_state:
        st.session_state[key] = default

with st.sidebar:
    st.markdown("### ✈️ Wayfinder")
    st.caption("Your trip, thoughtfully put together.")
    if st.button("＋  Plan a new trip", use_container_width=True):
        new_thread()
        st.rerun()

    trip = st.session_state.trip_data
    if trip:
        st.divider()
        st.markdown("#### Current trip")
        with st.container(border=True):
            st.markdown(f"**{trip['destination']}**")
            st.caption(
                f"{trip['start_date'].strftime('%b %d')} — "
                f"{trip['end_date'].strftime('%b %d, %Y')}"
            )
            st.caption(
                f"{trip['travelers']} traveler(s) · "
                f"${trip['budget']:,.0f} budget"
            )
            st.caption(f"{trip['pace']} pace")
    st.divider()
    st.caption("Flight lookups show status data, not ticket prices.")

database_url = os.getenv("DATABASE_URL")

st.markdown('<div class="eyebrow">YOUR PERSONAL TRAVEL PLANNER</div>', unsafe_allow_html=True)
st.title("Plan a trip worth remembering.")
st.markdown(
    "Tell us where you’re headed and what you love. We’ll shape a trip around you."
)

if not database_url:
    st.warning(
        "Add DATABASE_URL to your .env file to create or refine trips. "
        "Weather and maps work without an API key."
    )
    st.code(
        "DATABASE_URL=postgresql://postgres:<your-password>@localhost:5432/postgres",
        language="text",
    )

with st.form(
    f"trip_preferences-{st.session_state.trip_form_version}",
    border=True,
    enter_to_submit=False,
):
    st.markdown('<div class="form-section">01 &nbsp; Destination and dates</div>', unsafe_allow_html=True)
    destination_col, origin_col, arrival_col = st.columns([1.5, 1, 1])
    with destination_col:
        destination = st.text_input(
            "Where to?",
            placeholder="Tokyo, Japan",
            key=f"destination-{st.session_state.trip_form_version}",
        )
    with origin_col:
        origin = st.text_input(
            "Flying from",
            placeholder="SFO",
            help="Three-letter IATA airport code, such as SFO.",
            key=f"origin-{st.session_state.trip_form_version}",
        ).strip().upper()
    with arrival_col:
        destination_airport = st.text_input(
            "Arriving at",
            placeholder="HND",
            help="Three-letter IATA airport code, such as HND.",
            key=f"arrival-{st.session_state.trip_form_version}",
        ).strip().upper()

    date_col, return_col, travelers_col, budget_col = st.columns(4)
    with date_col:
        start_date = st.date_input(
            "Departure",
            value=date.today(),
            key=f"departure-{st.session_state.trip_form_version}",
        )
    with return_col:
        end_date = st.date_input(
            "Return",
            value=date.today() + timedelta(days=5),
            key=f"return-{st.session_state.trip_form_version}",
        )
    with travelers_col:
        travelers = st.number_input(
            "Travelers",
            min_value=1,
            value=1,
            step=1,
            key=f"travelers-{st.session_state.trip_form_version}",
        )
    with budget_col:
        budget = st.number_input(
            "Budget (USD)",
            min_value=0.0,
            value=2500.0,
            step=100.0,
            key=f"budget-total-{st.session_state.trip_form_version}",
        )

    st.markdown('<div class="form-section">02 &nbsp; Your travel style</div>', unsafe_allow_html=True)
    interests_col, pace_col = st.columns([2, 1])
    with interests_col:
        interests = st.text_input(
            "What are you into?",
            placeholder="Food, museums, architecture, hiking",
            help="Add a few interests so the itinerary feels like yours.",
            key=f"interests-{st.session_state.trip_form_version}",
        )
    with pace_col:
        pace = st.select_slider(
            "Preferred pace",
            options=["Relaxed", "Balanced", "Packed"],
            value="Balanced",
            key=f"pace-{st.session_state.trip_form_version}",
        )

    with st.expander("Add day-by-day stops for your map (optional)"):
        map_stops = st.text_area(
            "One day per line; separate stops with commas",
            placeholder="Day 1: Tokyo Station, Shibuya\nDay 2: Senso-ji, Ueno Park",
            help="If left blank, the map will show your destination.",
            key=f"stops-{st.session_state.trip_form_version}",
        )
    st.caption(
        "Flight data shows route status where available. It does not include ticket prices."
    )
    plan_submitted = st.form_submit_button(
        "Build my trip  →",
        type="primary",
        use_container_width=True,
        disabled=not database_url,
    )

if plan_submitted:
    if not destination.strip():
        st.error("Add a destination to get started.")
    elif end_date < start_date:
        st.error("Your return date must be on or after your departure date.")
    elif not re.fullmatch(r"[A-Z]{3}", origin) or not re.fullmatch(
        r"[A-Z]{3}", destination_airport
    ):
        st.error("Enter a valid three-letter IATA code for both airports.")
    elif origin == destination_airport:
        st.error("Origin and destination airports must be different.")
    else:
        trip_data = {
            "destination": destination.strip(),
            "origin": origin,
            "destination_airport": destination_airport,
            "start_date": start_date,
            "end_date": end_date,
            "travelers": int(travelers),
            "budget": float(budget),
            "interests": interests.strip(),
            "pace": pace,
            "map_stops": map_stops.strip(),
        }
        query = (
            f"Plan a trip to {trip_data['destination']} from "
            f"{start_date.isoformat()} to {end_date.isoformat()}."
        )
        with st.spinner("Researching your trip and creating your itinerary..."):
            from main import app

            result = app.invoke(
                {
                    "messages": [HumanMessage(content=query)],
                    "user_query": query,
                    "flight_results": "",
                    "hotel_results": "",
                    "itinerary": "",
                    "llm_calls": 0,
                    "preferences": trip_preferences(trip_data),
                    "mode": "plan",
                    "origin": origin,
                    "destination": trip_data["destination"],
                    "destination_airport": destination_airport,
                },
                config={
                    "configurable": {"thread_id": st.session_state.thread_id}
                },
            )
        st.session_state.trip_data = trip_data
        st.session_state.itinerary = str(result["itinerary"])
        st.session_state.chat_history = [
            {"role": "user", "content": query},
            {"role": "assistant", "content": st.session_state.itinerary},
        ]
        st.session_state.weather_error = ""
        try:
            st.session_state.weather_data = cached_weather(
                trip_data["destination"], start_date, end_date
            )
        except requests.RequestException as error:
            st.session_state.weather_data = None
            st.session_state.weather_error = str(error)

if st.session_state.trip_data and st.session_state.itinerary:
    trip = st.session_state.trip_data
    duration = (trip["end_date"] - trip["start_date"]).days + 1

    st.markdown("---")
    st.markdown(f"### Your trip to {trip['destination']}")
    summary_columns = st.columns(4)
    summary_columns[0].metric("Dates", f"{trip['start_date']:%b %d} – {trip['end_date']:%b %d}")
    summary_columns[1].metric("Duration", f"{duration} days")
    summary_columns[2].metric("Travelers", trip["travelers"])
    summary_columns[3].metric("Budget", f"${trip['budget']:,.0f}")

    itinerary_tab, budget_tab, weather_tab, map_tab, packing_tab = st.tabs(
        ["Itinerary", "Budget", "Weather", "Map & stops", "Packing & share"]
    )

    with itinerary_tab:
        with st.container(border=True):
            st.markdown(st.session_state.itinerary)
        with st.expander("Planning conversation"):
            for message in st.session_state.chat_history:
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])
        with st.form(
            "refine_itinerary",
            border=True,
            enter_to_submit=False,
        ):
            st.markdown("#### Make it yours")
            refinement = st.text_input(
                "What would you like to change?",
                placeholder="Make day 2 more relaxed, or add a local food tour...",
            )
            refine_submitted = st.form_submit_button(
                "Update itinerary",
                type="primary",
                disabled=not database_url,
            )
        if refine_submitted:
            if not refinement.strip():
                st.error("Describe the change you would like to make.")
            else:
                with st.spinner("Updating your itinerary..."):
                    from main import app

                    result = app.invoke(
                        {
                            "messages": [HumanMessage(content=refinement)],
                            "user_query": refinement,
                            "flight_results": "",
                            "hotel_results": "",
                            "itinerary": st.session_state.itinerary,
                            "llm_calls": 0,
                            "preferences": trip_preferences(trip),
                            "mode": "refine",
                            "origin": trip["origin"],
                            "destination": trip["destination"],
                            "destination_airport": trip["destination_airport"],
                        },
                        config={
                            "configurable": {
                                "thread_id": st.session_state.thread_id
                            }
                        },
                    )
                st.session_state.itinerary = str(result["itinerary"])
                st.session_state.chat_history.extend(
                    [
                        {"role": "user", "content": refinement},
                        {
                            "role": "assistant",
                            "content": st.session_state.itinerary,
                        },
                    ]
                )
                st.rerun()

    with budget_tab:
        with st.container(border=True):
            st.subheader("A budget that works for you")
            render_budget(trip)

    with weather_tab:
        with st.container(border=True):
            st.subheader("Weather outlook")
            render_weather()

    with map_tab:
        with st.container(border=True):
            st.subheader("Your stops, in order")
            st.caption(
                "Add stops in the trip form to make a day-by-day route. "
                "Without stops, we’ll map the destination."
            )
            render_map(trip)

    with packing_tab:
        with st.container(border=True):
            st.subheader("Packing checklist")
            render_packing_and_exports(trip)
else:
    st.markdown("---")
    st.markdown("### A thoughtful plan, without the tab overload")
    intro_columns = st.columns(3)
    cards = (
        (
            "01 · Research",
            "Route and stay",
            "Get flight-status context and accommodation ideas for your destination.",
        ),
        (
            "02 · Personalize",
            "Your kind of trip",
            "Shape a day-by-day itinerary around your dates, pace, budget, and interests.",
        ),
        (
            "03 · Take it with you",
            "Ready when you are",
            "Check weather, map your stops, and export a plan you can share.",
        ),
    )
    for column, (eyebrow, title, description) in zip(intro_columns, cards):
        with column:
            st.markdown(
                f'<div class="soft-card"><span>{eyebrow}</span><br>'
                f"<strong>{title}</strong><br><span>{description}</span></div>",
                unsafe_allow_html=True,
            )
