from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

@dataclass(slots=True)
class Venue:
    name: str | None = None
    address: str | None = None
    country_code: str | None = None
    country_name: str | None = None
    admin_level_1: str | None = None
    admin_level_1_code: str | None = None
    admin_level_2: str | None = None
    admin_level_2_code: str | None = None
    locality: str | None = None
    postal_code: str | None = None
    timezone: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    website_url: str | None = None

@dataclass(slots=True)
class EventRecord:
    source_key: str
    source_url: str
    title: str
    external_id: str | None = None
    description: str | None = None
    event_type: str = "other"
    subcategory: str | None = None
    tags: list[str] = field(default_factory=list)
    language_code: str | None = None
    country_code: str | None = None
    artist_level: str = "unknown"
    status: str = "announced"
    start_at: datetime | None = None
    end_at: datetime | None = None
    timezone: str | None = None
    ticket_url: str | None = None
    image_url: str | None = None
    poster_url: str | None = None
    is_free: bool | None = None
    price_min: float | None = None
    price_max: float | None = None
    currency: str | None = None
    venue: Venue | None = None
    artist_names: list[str] = field(default_factory=list)
    raw_payload: dict[str, Any] = field(default_factory=dict)
