"""Read Compose JSON from stdin without logging credentials."""

import json
import sys

services = json.load(sys.stdin)["services"]
llm = services["llm"]["environment"]
provider = float(llm["LLM_SERVICE_PROVIDER_TIMEOUT_SECONDS"])
request = float(llm["LLM_SERVICE_REQUEST_TIMEOUT_SECONDS"])
client = services["api"]["environment"]["APP_LLM_TIMEOUT_MS"]

if not 0 < provider <= request:
    sys.exit("Provider timeout must be positive and within the total LLM deadline.")
if not client.isascii() or not client.isdigit() or not request * 1000 < int(client) <= 600_000:
    sys.exit("APP_LLM_TIMEOUT_MS must exceed the LLM deadline and be at most 600000.")
