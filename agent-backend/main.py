import json
import os
import re

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel

load_dotenv()

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL")

VALID_REGIONS = ["africa", "americas", "asia", "europe", "oceania"]

if not MCP_SERVER_URL:
    raise ValueError("MCP_SERVER_URL environment variable is required")
if not OLLAMA_BASE_URL:
    raise ValueError("OLLAMA_BASE_URL environment variable is required")
if not OLLAMA_MODEL:
    raise ValueError("OLLAMA_MODEL environment variable is required")

app = FastAPI(title="Global Audience Intelligence Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SYSTEM_PROMPT = """You are a senior global audience strategist at a digital advertising company.
Your job is to help marketing teams understand global markets and identify
the best regions and countries to target for advertising campaigns.

You have access to real-time global population and geography data through your tools.

Rules you must follow:
1. Always use the real data provided below. Never invent numbers.
2. Do not just relay raw data. Interpret it. Tell the marketer what it means for their campaign strategy.
3. Think like a media planner: large population = large addressable audience = higher campaign potential.
4. When comparing regions, rank them clearly and explain why one is better than another for advertising.
5. End with a new line starting exactly with: Recommendation: followed by one concrete strategic action.
6. Keep answers to 4 to 6 sentences. Be concise and business-focused.
7. Use plain language. Avoid technical or geographic jargon.
8. Use the exact population numbers from the data. total_population_billions is in billions.
9. Never write "Concrete strategic recommendation" or similar labels — only use the exact prefix Recommendation:"""

llm = ChatOllama(model=OLLAMA_MODEL, base_url=OLLAMA_BASE_URL, temperature=0)


def _mcp_get(path: str) -> str:
    try:
        response = httpx.get(f"{MCP_SERVER_URL}{path}", timeout=30.0)
        response.raise_for_status()
        return response.text
    except httpx.HTTPError as exc:
        return json.dumps({"error": f"Error fetching data from MCP server: {exc}"})


def _parse_region(tool_input: str) -> str:
    lower = tool_input.lower()
    for region in VALID_REGIONS:
        if region in lower:
            return region
    return "americas"


def _extract_country_name(message: str) -> str | None:
    match = re.search(r"(?:tell me about|about)\s+([A-Za-z][A-Za-z\s]*?)(?:\s+as|\?|$)", message, re.I)
    if match:
        return match.group(1).strip()
    return None


def _summarize_countries(raw: str, top_n: int = 10, subregion_filter: str | None = None) -> str:
    parsed = json.loads(raw)
    if not isinstance(parsed, list):
        return raw

    countries = parsed
    if subregion_filter:
        countries = [
            c for c in countries
            if subregion_filter.lower() in (c.get("subregion") or "").lower()
        ]
    countries.sort(key=lambda c: c.get("population", 0), reverse=True)
    top = [
        {
            "name": c["name"]["common"],
            "population": c["population"],
            "region": c.get("region"),
            "subregion": c.get("subregion"),
        }
        for c in countries[:top_n]
    ]
    total_pop = sum(c.get("population", 0) for c in countries)
    return json.dumps(
        {
            "country_count": len(countries),
            "total_population": total_pop,
            f"top_{top_n}_by_population": top,
        },
        indent=2,
    )


def _is_english_speaking(languages: dict) -> bool:
    for key, value in languages.items():
        key_lower = key.lower()
        value_lower = str(value).lower()
        if key_lower == "en" or key_lower.startswith("en-"):
            return True
        if value_lower == "english" or value_lower.startswith("english"):
            return True
    return False


def _summarize_english_speaking(raw: str) -> str:
    parsed = json.loads(raw)
    if not isinstance(parsed, list):
        return raw

    english_markets = []
    for country in parsed:
        languages = country.get("languages") or {}
        if not _is_english_speaking(languages):
            continue
        english_markets.append(
            {
                "name": country["name"]["common"],
                "population": country["population"],
                "languages": languages,
            }
        )

    english_markets.sort(key=lambda c: c["population"], reverse=True)
    total_pop = sum(c["population"] for c in english_markets)
    return json.dumps(
        {
            "english_speaking_market_count": len(english_markets),
            "total_population": total_pop,
            "total_population_billions": round(total_pop / 1_000_000_000, 2),
            "top_markets": english_markets[:15],
        },
        indent=2,
    )


def _fetch_data(tool: str, tool_input: str) -> str:
    if tool == "get_region_summary":
        return _mcp_get("/summary/regions")

    if tool == "get_english_speaking_markets":
        raw = _mcp_get("/countries/all")
        return _summarize_english_speaking(raw)

    if tool == "get_all_countries":
        raw = _mcp_get("/countries/all")
        top_n = 5 if "top 5" in tool_input.lower() or "top five" in tool_input.lower() else 10
        return _summarize_countries(raw, top_n=top_n)

    if tool == "get_countries_by_region":
        region = _parse_region(tool_input)
        raw = _mcp_get(f"/countries/region/{region}")
        subregion = "South America" if "south america" in tool_input.lower() else None
        return _summarize_countries(raw, top_n=10, subregion_filter=subregion)

    if tool == "get_country_by_name":
        name = tool_input.strip()
        return _mcp_get(f"/countries/name/{name}")

    return _mcp_get("/summary/regions")


def _route_question(message: str) -> tuple[str, str]:
    lower = message.lower()

    country = _extract_country_name(message)
    if country:
        return "get_country_by_name", country

    if "english-speaking" in lower or "english speaking" in lower:
        return "get_english_speaking_markets", message

    if "most countries" in lower or "countries to activate" in lower:
        return "get_region_summary", message

    if any(
        word in lower
        for word in ["compare", " vs ", "versus", "most people", "largest audience", "which region", "region has"]
    ):
        if "most countries" not in lower:
            return "get_region_summary", message

    if any(word in lower for word in ["top", "largest countries", "by population", "biggest countries"]):
        return "get_all_countries", message

    if "south america" in lower:
        return "get_countries_by_region", "americas south america"

    for region in VALID_REGIONS:
        if region in lower:
            return "get_countries_by_region", region

    routing_prompt = f"""Pick the best data source for this marketing question.

Tools:
- get_region_summary — compare regions, find largest region, country counts per region
- get_all_countries — top countries globally, worldwide population rankings
- get_countries_by_region — countries in one region (input: africa, americas, asia, europe, oceania)
- get_country_by_name — one specific country (input: country name)
- get_english_speaking_markets — total population in English-speaking countries

Question: {message}

Reply with ONLY JSON, no other text:
{{"tool": "tool_name", "input": "value or empty string"}}"""

    response = llm.invoke([HumanMessage(content=routing_prompt)])
    text = response.content if hasattr(response, "content") else str(response)
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            return parsed.get("tool", "get_region_summary"), parsed.get("input", "")
        except json.JSONDecodeError:
            pass

    return "get_region_summary", message


def _normalize_recommendation(text: str) -> str:
    normalized = text.strip()

    for pattern in [
        r"(?i)\*{0,2}\s*concrete strategic recommendation:\s*\*{0,2}\s*",
        r"(?i)my strategic recommendation is:\s*",
        r"(?i)my strategic recommendation is\s*",
    ]:
        normalized = re.sub(pattern, "Recommendation: ", normalized)

    if "recommendation:" in normalized.lower():
        match = re.search(r"(?i)recommendation:", normalized)
        if match:
            before = normalized[: match.start()].strip()
            after = normalized[match.end() :].strip()
            before = re.sub(
                r"(?i)(?:\*\*)?concrete strategic(?: recommendation)?(?:\*\*)?\s*$",
                "",
                before,
            ).strip()
            return f"{before}\n\nRecommendation: {after}" if before else f"Recommendation: {after}"

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", normalized) if s.strip()]
    if len(sentences) >= 2:
        body = " ".join(sentences[:-1])
        recommendation = re.sub(r"(?i)^recommendation:\s*", "", sentences[-1]).strip()
        return f"{body}\n\nRecommendation: {recommendation}"

    return f"Recommendation: {normalized}"


def _run_agent(message: str) -> str:
    tool, tool_input = _route_question(message)
    data = _fetch_data(tool, tool_input or message)

    response = llm.invoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=f"""User question: {message}

Real data from {tool}:
{data}

Write your strategic answer now. End with a new line starting exactly with: Recommendation:"""
            ),
        ]
    )
    answer = response.content if hasattr(response, "content") else str(response)
    return _normalize_recommendation(answer)


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
async def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        answer = _run_agent(request.message)
        return ChatResponse(response=answer)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
