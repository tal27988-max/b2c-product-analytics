import os
import json
from pathlib import Path
from getpass import getpass
from dotenv import load_dotenv
from openai import OpenAI
import snowflake.connector

BASE_DIR = Path(__file__).resolve().parents[1]

load_dotenv(BASE_DIR / ".env")

MODEL = "gpt-6.1-terra"


# Snowflake connection
def connect_to_snowflake(passphrase):

    return snowflake.connector.connect(
        account=os.getenv("SNOWFLAKE_ACCOUNT"),
        user=os.getenv("SNOWFLAKE_USER"),
        authenticator=os.getenv("SNOWFLAKE_AUTHENTICATOR"),
        private_key_file=str(
            BASE_DIR / os.getenv("SNOWFLAKE_PRIVATE_KEY_PATH")
        ),
        private_key_file_pwd=passphrase,
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
        database=os.getenv("SNOWFLAKE_DATABASE"),
        schema=os.getenv("SNOWFLAKE_SCHEMA"),
        role=os.getenv("SNOWFLAKE_ROLE"),
        enable_server_session_keep_alive_auto_detection=False
    )


# Business metric tool
def get_trial_conversion_rate(passphrase, country=None):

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
                "scope": "global" if country is None else country,
                "source": "SV_TRIAL_CONVERSION"
            }


# Tool definition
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


# Agent instructions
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


# Reusable AI Agent function
def ask_agent(question, passphrase):

    client = OpenAI()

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
                    passphrase=passphrase,
                    country=arguments.get("country")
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


# Terminal execution
if __name__ == "__main__":

    question = input("Ask a business question: ")

    passphrase = getpass("Private key passphrase: ")

    result = ask_agent(question, passphrase)

    print("\nAI Answer:")
    print(result["answer"])

    if result["tool_details"]:
        print("\nTool details:")
        print(result["tool_details"])