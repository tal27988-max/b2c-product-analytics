import streamlit as st
from app import ask_agent


# Page configuration
st.set_page_config(
    page_title="B2C Analytics AI Assistant",
    page_icon="📊",
    layout="wide"
)


# Header
st.title("📊 B2C Analytics AI Assistant")

st.caption(
    "AI-powered business insights using Snowflake, dbt and OpenAI"
)


# Architecture overview
col1, col2, col3 = st.columns(3)

with col1:
    st.info("Data Platform: Snowflake")

with col2:
    st.info("Metrics: Semantic Layer")

with col3:
    st.info("AI Engine: OpenAI")

st.divider()


# Sidebar
with st.sidebar:

    st.header("Configuration")

    passphrase = st.text_input(
        "Private key passphrase",
        type="password"
    )

    st.caption(
        "Used locally to authenticate the Snowflake service user."
    )

    st.divider()

    st.subheader("Supported Analytics")

    st.markdown("""
    - Global trial-to-paid conversion
    - Conversion by country
    - Natural language questions
    """)

    st.subheader("Example Questions")

    st.markdown("""
    - What is our trial-to-paid conversion rate?
    - What is our conversion rate in Israel?
    - What is our conversion rate in Germany?
    """)

    st.divider()

    if st.button("Clear conversation", use_container_width=True):

        st.session_state.messages = []

        st.rerun()


# Session state
if "messages" not in st.session_state:

    st.session_state.messages = []


# Render message
def render_message(message):

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        metric = message.get("metric_result")

        if metric and metric["value"] is not None:

            st.metric(
                label=(
                    "Trial-to-Paid Conversion Rate — "
                    + metric["scope"].upper()
                ),
                value=f'{metric["value"]:.2f}%'
            )

        if message.get("tool_details"):

            with st.expander("Tool Execution Details"):

                st.json(message["tool_details"])

        if metric:

            with st.expander("Data Source & Metric Details"):

                st.json(metric)


# Display conversation history
for message in st.session_state.messages:

    render_message(message)


# Chat input
question = st.chat_input(
    "Ask a business question...",
    disabled=not bool(passphrase)
)


if not passphrase:

    st.info(
        "Enter your private key passphrase in the sidebar to begin."
    )


if question:

    user_message = {
        "role": "user",
        "content": question
    }

    st.session_state.messages.append(user_message)

    render_message(user_message)

    try:

        with st.spinner("Analyzing your question..."):

            result = ask_agent(
                question=question,
                passphrase=passphrase
            )

        assistant_message = {
            "role": "assistant",
            "content": result["answer"],
            "tool_details": result["tool_details"],
            "metric_result": result["metric_result"]
        }

        st.session_state.messages.append(
            assistant_message
        )

        render_message(assistant_message)

    except Exception:

        st.error(
            "Unable to process the request. "
            "Check your credentials, API access "
            "and Snowflake configuration."
        )