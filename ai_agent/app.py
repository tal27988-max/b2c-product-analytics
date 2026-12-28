
import os
import json
from pathlib import Path
from getpass import getpass

from dotenv import load_dotenv
from openai import OpenAI
import snowflake.connector
import streamlit as st

from cryptography.hazmat.primitives import serialization


# ============================================================
# Configuration
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

load_dotenv(BASE_DIR / ".env")

MODEL = "gpt-6.1-terra"


def get_setting(name, default=None):
    """Read configuration from Streamlit Secrets or local .env."""

    try:
        value = st.secrets.get(name)

        if value is not None and value != "":
            return value

    except Exception:
        pass

    return os.getenv(name, default)


# ============================================================
# Snowflake Authentication
# ============================================================

def load_private_key(passphrase=None):
    """Load encrypted RSA key and convert it to DER format."""

    key_content = get_setting("SNOWFLAKE_PRIVATE_KEY")
    key_path = get_setting("SNOWFLAKE_PRIVATE_KEY_PATH")

    if key_content:

        pem_data = str(key_content).encode("utf-8")

    elif key_path:

        pem_path = Path(key_path)

        if not pem_path.is_absolute():
            pem_path = BASE_DIR / pem_path

        pem_data = pem_path.read_bytes()

    else:
        raise ValueError(
            "Snowflake private key is not configured."
        )

    if passphrase is None:

        passphrase = get_setting(
            "SNOWFLAKE_PRIVATE_KEY_PASSPHRASE"
        )

    if not passphrase:
        raise ValueError(
            "RSA private key passphrase is missing."
        )

    private_key = serialization.load_pem_private_key(
        pem_data,
        password=str(passphrase).encode("utf-8")
    )

    return private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )


def connect_to_snowflake(passphrase=None):
    """Establish an authenticated Snowflake connection."""

    private_key_der = load_private_key(passphrase)

    return snowflake.connector.connect(
        account=get_setting("SNOWFLAKE_ACCOUNT"),
        user=get_setting("SNOWFLAKE_USER"),
        authenticator=get_setting(
            "SNOWFLAKE_AUTHENTICATOR",
            "SNOWFLAKE_JWT"
        ),
        private_key=private_key_der,
        warehouse=get_setting("SNOWFLAKE_WAREHOUSE"),
        database=get_setting("SNOWFLAKE_DATABASE"),
        schema=get_setting("SNOWFLAKE_SCHEMA"),
        role=get_setting("SNOWFLAKE_ROLE"),
        enable_server_session_keep_alive_auto_detection=False
    )


# ============================================================
# Business Metric Tool
# ============================================================

def get_trial_conversion_rate(country=None, passphrase=None):
    """Retrieve trial-to-paid conversion from Snowflake."""

    with connect_to_snowflake(passphrase) as conn:

        with conn.cursor() as cursor:

            cursor.execute("USE SECONDARY ROLES NONE")

            if country is None:

                cursor.execute("""
                    SELECT *
                    FROM SEMANTIC_VIEW(
                        FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION
                        METRICS trials.trial_to_paid_conversion_rate
                    )
                """)

            else:

                country = country.upper().strip()

                cursor.execute("""
                    SELECT trial_to_paid_conversion_rate
                    FROM SEMANTIC_VIEW(
                        FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION
                        DIMENSIONS users.country
                        METRICS trials.trial_to_paid_conversion_rate
                    )
                    WHERE country = %s
                """, (country,))

            result = cursor.fetchone()

            return {
                "metric": "trial_to_paid_conversion_rate",

                "value": (
                    float(result[0])
                    if result and result[0] is not None
                    else None
                ),

                "unit": "percent",

                "country": country,

                "scope": (
                    "global"
                    if country is None
                    else country
                ),

                "source": "SV_TRIAL_CONVERSION"
            }


# ============================================================
# OpenAI Function Tool Definition
# ============================================================

tools = [
    {
        "type": "function",
        "name": "get_trial_conversion_rate",

        "description": (
            "Retrieve the actual trial-to-paid conversion rate "
            "from the Snowflake Semantic Layer. "
            "Supports global results or filtering by one country."
        ),

        "parameters": {
            "type": "object",

            "properties": {
                "country": {
                    "type": ["string", "null"],

                    "description": (
                        "ISO two-letter country code. "
                        "Examples: Israel=IL, United States=US, "
                        "Germany=DE, United Kingdom=GB. "
                        "Use null for global results."
                    )
                }
            },

            "required": ["country"],

            "additionalProperties": False
        },

        "strict": True
    }
]


# ============================================================
# AI Agent Instructions
# ============================================================

instructions = (
    "You are a business analytics assistant. "
    "Use the available tool to retrieve actual business metrics. "
    "Never invent data. "
    "Convert country names into ISO two-letter country codes. "
    "Use null for global metrics. "
    "Do not substitute global results for country-specific results. "
    "If the tool returns null, explain that no data is available. "
    "Do not call the tool for unsupported metrics or filters. "
    "Only global and single-country conversion rates are supported. "
    "Present percentages rounded to two decimal places."
)


# ============================================================
# Reusable AI Agent
# ============================================================

def ask_agent(question, passphrase=None):
    """Process a business question using OpenAI and Snowflake."""

    api_key = get_setting("OPENAI_API_KEY")

    if not api_key:
        raise ValueError(
            "OpenAI API key is not configured."
        )

    client = OpenAI(api_key=api_key)

    messages = [
        {
            "role": "user",
            "content": question
        }
    ]

    tool_details = None
    metric_result = None

    response = client.responses.create(
        model=MODEL,
        instructions=instructions,
        input=messages,
        tools=tools,
        parallel_tool_calls=False
    )

    messages.extend(response.output)

    for item in response.output:

        if item.type == "function_call":

            if item.name == "get_trial_conversion_rate":

                arguments = json.loads(item.arguments)

                tool_details = {
                    "tool": item.name,
                    "arguments": arguments
                }

                metric_result = get_trial_conversion_rate(
                    country=arguments.get("country"),
                    passphrase=passphrase
                )

                messages.append({
                    "type": "function_call_output",
                    "call_id": item.call_id,
                    "output": json.dumps(metric_result)
                })

                response = client.responses.create(
                    model=MODEL,
                    instructions=instructions,
                    input=messages,
                    tools=tools,
                    tool_choice="none"
                )

    return {
        "answer": response.output_text,
        "tool_details": tool_details,
        "metric_result": metric_result
    }


# ============================================================
# Local Terminal Execution
# ============================================================

if __name__ == "__main__":

    question = input("Ask a business question: ")

    passphrase = getpass(
        "Private key passphrase: "
    )

    result = ask_agent(
        question=question,
        passphrase=passphrase
    )

    print("\nAI Answer:")
    print(result["answer"])

    if result["tool_details"]:

        print("\nTool details:")
        print(result["tool_details"])
