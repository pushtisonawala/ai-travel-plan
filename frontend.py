import os
import uuid

import streamlit as st
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage


load_dotenv()

st.set_page_config(page_title="AI Travel Planner", page_icon="✈️")
st.title("AI Travel Planner")
st.write("Tell me where you want to go, when you plan to travel, and what you enjoy.")

if "thread_id" not in st.session_state:
    st.session_state.thread_id = f"travel-{uuid.uuid4().hex}"
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

with st.sidebar:
    st.header("Trip")
    if st.button("Start a new trip", use_container_width=True):
        st.session_state.thread_id = f"travel-{uuid.uuid4().hex}"
        st.session_state.chat_history = []
        st.rerun()

database_url = os.getenv("DATABASE_URL")
if not database_url:
    st.warning(
        "PostgreSQL connection is not configured. Add DATABASE_URL to your .env "
        "file before sending a request."
    )
    st.code(
        "DATABASE_URL=postgresql://postgres:<your-password>@localhost:5432/postgres",
        language="text",
    )

for message in st.session_state.chat_history:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input(
    "Where would you like to travel?",
    disabled=not database_url,
)

if prompt:
    st.session_state.chat_history.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Planning your trip..."):
            from main import app

            result = app.invoke(
                {
                    "messages": [HumanMessage(content=prompt)],
                    "user_query": prompt,
                    "flight_results": "",
                    "hotel_results": "",
                    "itinerary": "",
                    "llm_calls": 0,
                },
                config={
                    "configurable": {
                        "thread_id": st.session_state.thread_id,
                    }
                },
            )
            answer = str(result["messages"][-1].content)
            st.markdown(answer)

    st.session_state.chat_history.append(
        {"role": "assistant", "content": answer}
    )
