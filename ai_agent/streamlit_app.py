
import streamlit as st
from app import ask_agent


# ============================================================
# Page Configuration
# ============================================================

st.set_page_config(
    page_title="B2C Analytics AI Assistant",
    page_icon="📊",
    layout="wide"
)


# ============================================================
# Configuration
# ============================================================

def get_cloud_passphrase():

    try:
        return st.secrets.get(
            "SNOWFLAKE_PRIVATE_KEY_PASSPHRASE"
        )

    except Exception:
        return None


cloud_passphrase = get_cloud_passphrase()


# ============================================================
# Header
# ============================================================

st.title("📊 B2C Analytics AI Assistant")

st.caption(
    "AI-powered business insights using Snowflake, dbt and OpenAI"
)


# ============================================================
# Architecture Overview
# ============================================================

col1, col2, col3 = st.columns(3)

with col1:
    st.info("Data Platform: Snowflake")

with col2:
    st.info("Metrics: Semantic Layer")

with col3:
    st.info("AI Engine: OpenAI")

st.divider()


# ============================================================
# Sidebar
# ============================================================

with st.sidebar:

    st.header("About")

    st.markdown("""
    This assistant retrieves business metrics
    from the Snowflake Semantic Layer.

    **Supported analytics:**

    - Global trial-to-paid conversion
    - Conversion by country

    **Example questions:**

    - What is our trial-to-paid conversion rate?
    - What is our conversion rate in Israel?
    - What is our conversion rate in Germany?
    """)

    st.divider()

    if cloud_passphrase:

        passphrase = None

        st.success("Cloud authentication configured")

    else:

        st.subheader("Local Configuration")

        passphrase = st.text_input(
            "Private key passphrase",
            type="password"
        )

        st.caption(
            "Required for local execution."
        )

    st.divider()

    if st.button(
        "Clear conversation",
        use_container_width=True
    ):

        st.session_state.messages = []

        st.rerun()


# ============================================================
# Session State
# ============================================================

if "messages" not in st.session_state:

    st.session_state.messages = []


# ============================================================
# Render Message
# ============================================================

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


# ============================================================
# Display Conversation History
# ============================================================

for message in st.session_state.messages:

    render_message(message)


# ============================================================
# Chat Input
# ============================================================

local_auth_ready = bool(
    cloud_passphrase or passphrase
)

question = st.chat_input(
    "Ask a business question...",
    disabled=not local_auth_ready
)


if not local_auth_ready:

    st.info(
        "Enter your private key passphrase in the sidebar to begin."
    )


# ============================================================
# Process Business Question
# ============================================================

if question:

    user_message = {
        "role": "user",
        "content": question
    }

    st.session_state.messages.append(user_message)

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

        st.rerun()

    except Exception as e:

        st.error(
            "Unable to process the request."
        )

        st.exception(e)
