from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

REST_COUNTRIES_BASE = "https://restcountries.com/v3.1"
GEOCODED_BASE = "https://api.geocoded.me/v2"
VALID_REGIONS = {"africa", "americas", "asia", "europe", "oceania"}
REGION_DISPLAY = {
    "africa": "Africa",
    "americas": "Americas",
    "asia": "Asia",
    "europe": "Europe",
    "oceania": "Oceania",
}

app = FastAPI(title="MCP Server - REST Countries Wrapper")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_all_countries_cache: Optional[list[dict[str, Any]]] = None
_timezone_cache: Optional[dict[str, list[str]]] = None


class CountryName(BaseModel):
    common: str


class Country(BaseModel):
    name: CountryName
    population: int
    region: str
    subregion: Optional[str] = None
    languages: Optional[dict[str, str]] = None
    area: Optional[float] = None
    timezones: list[str]
    capital: Optional[list[str]] = None


class LargestCountry(BaseModel):
    name: str
    population: int


class RegionSummary(BaseModel):
    country_count: int
    total_population: int
    largest_country_by_population: LargestCountry


class RegionsSummaryResponse(BaseModel):
    total_countries: int
    regions: dict[str, RegionSummary]
    most_populated_region: str
    largest_market: LargestCountry


class HealthResponse(BaseModel):
    status: str


def _extract_country(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": {"common": raw.get("name", {}).get("common", "Unknown")},
        "population": raw.get("population", 0),
        "region": raw.get("region", ""),
        "subregion": raw.get("subregion"),
        "languages": raw.get("languages"),
        "area": raw.get("area"),
        "timezones": raw.get("timezones", []),
        "capital": raw.get("capital"),
    }


def _is_deprecated_response(data: Any) -> bool:
    return isinstance(data, dict) and data.get("success") is False


def _languages_to_dict(languages: Any) -> Optional[dict[str, str]]:
    if not languages:
        return None
    if isinstance(languages, dict):
        return languages
    if isinstance(languages, list):
        return {lang: lang for lang in languages}
    return None


async def _get_timezone_map() -> dict[str, list[str]]:
    global _timezone_cache
    if _timezone_cache is not None:
        return _timezone_cache

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(f"{GEOCODED_BASE}/timezones", params={"limit": 500})
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError:
        _timezone_cache = {}
        return _timezone_cache

    mapping: dict[str, list[str]] = {}
    for entry in payload.get("data", []):
        tz = entry.get("timezone")
        if not tz:
            continue
        for code in entry.get("countryCodes", []):
            mapping.setdefault(code, [])
            if tz not in mapping[code]:
                mapping[code].append(tz)

    _timezone_cache = mapping
    return _timezone_cache


def _extract_geocoded_country(raw: dict[str, Any], timezone_map: dict[str, list[str]]) -> dict[str, Any]:
    iso2 = raw.get("iso2", "")
    capital = raw.get("capital")
    return {
        "name": {"common": raw.get("name", "Unknown")},
        "population": raw.get("population", 0) or 0,
        "region": raw.get("region", ""),
        "subregion": raw.get("subregion"),
        "languages": _languages_to_dict(raw.get("languages")),
        "area": raw.get("areaSqKm"),
        "timezones": timezone_map.get(iso2, []),
        "capital": [capital] if capital else None,
    }


async def _fetch_from_geocoded() -> list[dict[str, Any]]:
    timezone_map = await _get_timezone_map()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(f"{GEOCODED_BASE}/countries", params={"limit": 300})
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError:
        raise HTTPException(
            status_code=503,
            detail="Country data API is currently unreachable. Please try again later.",
        )

    countries = [
        _extract_geocoded_country(country, timezone_map)
        for country in payload.get("data", [])
        if country.get("region")
    ]
    return countries


async def _fetch_restcountries(url: str) -> list[dict[str, Any]]:
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError:
        raise HTTPException(
            status_code=503,
            detail="REST Countries API is currently unreachable. Please try again later.",
        )

    if _is_deprecated_response(data):
        return await _fetch_from_geocoded()

    if isinstance(data, list):
        return [_extract_country(c) for c in data]
    return []


async def _get_all_countries_raw() -> list[dict[str, Any]]:
    global _all_countries_cache
    if _all_countries_cache is not None:
        return _all_countries_cache

    countries = await _fetch_restcountries(f"{REST_COUNTRIES_BASE}/all")
    _all_countries_cache = countries
    return _all_countries_cache


@app.get("/health", response_model=HealthResponse)
async def health():
    return {"status": "ok"}


@app.get("/countries/all", response_model=list[Country])
async def get_all_countries():
    return await _get_all_countries_raw()


@app.get("/countries/region/{region}", response_model=list[Country])
async def get_countries_by_region(region: str):
    region_lower = region.lower()
    if region_lower not in VALID_REGIONS:
        raise HTTPException(
            status_code=404,
            detail=f"Invalid region '{region}'. Valid regions are: africa, americas, asia, europe, oceania.",
        )

    try:
        data = await _fetch_restcountries(f"{REST_COUNTRIES_BASE}/region/{region_lower}")
        if data and data[0].get("region") == REGION_DISPLAY[region_lower]:
            return data
    except HTTPException:
        raise

    all_countries = await _get_all_countries_raw()
    target_region = REGION_DISPLAY[region_lower]
    filtered = [c for c in all_countries if c.get("region", "").lower() == target_region.lower()]
    if not filtered:
        raise HTTPException(
            status_code=404,
            detail=f"No countries found for region '{region}'.",
        )
    return filtered


@app.get("/countries/name/{name}", response_model=Country)
async def get_country_by_name(name: str):
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(f"{REST_COUNTRIES_BASE}/name/{name}")
            if response.status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail=f"Country '{name}' not found.",
                )
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail=f"Country '{name}' not found.",
            )
        raise HTTPException(
            status_code=503,
            detail="REST Countries API is currently unreachable. Please try again later.",
        )
    except httpx.HTTPError:
        raise HTTPException(
            status_code=503,
            detail="REST Countries API is currently unreachable. Please try again later.",
        )

    if _is_deprecated_response(data):
        all_countries = await _get_all_countries_raw()
        name_lower = name.lower()
        exact = [c for c in all_countries if c["name"]["common"].lower() == name_lower]
        if exact:
            return exact[0]
        starts_with = [
            c for c in all_countries
            if c["name"]["common"].lower().startswith(name_lower)
        ]
        if len(starts_with) == 1:
            return starts_with[0]
        if starts_with:
            return max(starts_with, key=lambda c: c["population"])
        raise HTTPException(
            status_code=404,
            detail=f"Country '{name}' not found.",
        )

    if not data:
        raise HTTPException(
            status_code=404,
            detail=f"Country '{name}' not found.",
        )

    return _extract_country(data[0])


@app.get("/summary/regions", response_model=RegionsSummaryResponse)
async def get_regions_summary():
    countries = await _get_all_countries_raw()

    regions: dict[str, dict[str, Any]] = {}
    global_largest_name = ""
    global_largest_pop = 0

    for country in countries:
        region = country["region"]
        if not region:
            continue
        pop = country["population"]
        country_name = country["name"]["common"]

        if region not in regions:
            regions[region] = {
                "country_count": 0,
                "total_population": 0,
                "largest_country_by_population": {"name": country_name, "population": pop},
            }

        regions[region]["country_count"] += 1
        regions[region]["total_population"] += pop

        if pop > regions[region]["largest_country_by_population"]["population"]:
            regions[region]["largest_country_by_population"] = {
                "name": country_name,
                "population": pop,
            }

        if pop > global_largest_pop:
            global_largest_pop = pop
            global_largest_name = country_name

    most_populated_region = max(
        regions.keys(),
        key=lambda r: regions[r]["total_population"],
    )

    formatted_regions = {
        r: RegionSummary(
            country_count=info["country_count"],
            total_population=info["total_population"],
            largest_country_by_population=LargestCountry(
                name=info["largest_country_by_population"]["name"],
                population=info["largest_country_by_population"]["population"],
            ),
        )
        for r, info in regions.items()
    }

    return RegionsSummaryResponse(
        total_countries=len(countries),
        regions=formatted_regions,
        most_populated_region=most_populated_region,
        largest_market=LargestCountry(name=global_largest_name, population=global_largest_pop),
    )
