

import operator
import os
from typing import Annotated, TypedDict

import psycopg
from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    AIMessage,
    SystemMessage,
)
from langchain_groq import ChatGroq
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph

from dotenv import load_dotenv

from tools.flight_tool import search_flights
from tools.tavily_tool import tavily_search

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

llm = ChatGroq(
    model="openai/gpt-oss-20b",
)


class TravelState(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]
    user_query: str
    flight_results: str
    hotel_results: str
    itinerary: str
    llm_calls: int
    preferences: str
    mode: str
    origin: str
    destination: str
    destination_airport: str


def flight_agent(state: TravelState):
    flight_data = search_flights(
        state["user_query"],
        state.get("origin", ""),
        state.get("destination_airport", ""),
    )
    return {
        "flight_results": flight_data,
        "messages": [AIMessage(content="Flight-status research complete.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def hotel_agent(state: TravelState):
    query = f"Places to stay in {state.get('destination', '')}. {state['user_query']}"
    hotel_results = tavily_search(query)
    return {
        "hotel_results": hotel_results,
        "messages": [AIMessage(content="Accommodation research complete.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def itinerary_agent(state: TravelState):
    prompt = f"""
    Create a practical, day-by-day travel itinerary using the user's request and
    preferences. Distinguish researched facts from suggestions. Do not invent
    flight prices, hotel prices, bookings, or availability. Flight search results
    are flight-status information, not ticket fares. Include links from the
    accommodation research where available.

    User request:
    {state['user_query']}

    Trip preferences:
    {state.get('preferences', '')}

    Flight-status research:
    {state['flight_results']}

    Accommodation research:
    {state['hotel_results']}
    """

    response = llm.invoke([
        SystemMessage(content="You are an expert, careful travel planner."),
        HumanMessage(content=prompt),
    ])
    return {
        "itinerary": response.content,
        "messages": [response],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def refinement_agent(state: TravelState):
    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    "You are an expert travel planner. Revise the existing itinerary "
                    "according to the user's latest request. Preserve useful details, "
                    "avoid inventing prices or booking confirmations, and return the "
                    "complete revised itinerary."
                )
            ),
            HumanMessage(
                content=(
                    f"Existing itinerary:\n{state.get('itinerary', '')}\n\n"
                    f"Trip preferences:\n{state.get('preferences', '')}\n\n"
                    f"Requested change:\n{state['user_query']}"
                )
            ),
        ]
    )
    return {
        "itinerary": response.content,
        "messages": [response],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def choose_start_node(state: TravelState):
    return "refinement_agent" if state.get("mode") == "refine" else "flight_agent"


graph = StateGraph(TravelState)
graph.add_node("flight_agent", flight_agent)
graph.add_node("hotel_agent", hotel_agent)
graph.add_node("itinerary_agent", itinerary_agent)
graph.add_node("refinement_agent", refinement_agent)

graph.add_conditional_edges(
    START,
    choose_start_node,
    {
        "flight_agent": "flight_agent",
        "refinement_agent": "refinement_agent",
    },
)
graph.add_edge("flight_agent", "hotel_agent")
graph.add_edge("hotel_agent", "itinerary_agent")
graph.add_edge("itinerary_agent", END)
graph.add_edge("refinement_agent", END)

_conn = psycopg.connect(DATABASE_URL, autocommit=True)
checkpointer = PostgresSaver(_conn)
checkpointer.setup()

app = graph.compile(checkpointer=checkpointer)


if __name__ == "__main__":
    config = {"configurable": {"thread_id": "user_aarohi"}}
    user_input = input("Enter travel request: ")
    result = app.invoke(
        {
            "messages": [HumanMessage(content=user_input)],
            "user_query": user_input,
            "flight_results": "",
            "hotel_results": "",
            "itinerary": "",
            "llm_calls": 0,
            "preferences": "",
            "mode": "plan",
            "origin": "",
            "destination": "",
            "destination_airport": "",
        },
        config=config,
    )
    print("\nFINAL RESPONSE:\n")
    print(result["itinerary"])