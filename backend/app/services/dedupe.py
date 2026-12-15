"""Listing duplicate detection + merge/unmerge service (port of legacy dedupe)."""

from __future__ import annotations

import hashlib
import hmac
import math
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from sqlalchemy.orm import Session

from ..models import Property, PropertyImage, PropertyPriceHistory, PropertyStatusHistory, User, utcnow
from ..responses import raise_error
from .audit import write_audit
from .common import iso_or_none, normalize_phone
from .properties import property_access_resource, sale_status_for
from .settings import get_app_settings

LISTING_DEDUPE_VERSION = 1
CONFIDENT_DUPLICATE_SCORE = 85
SUSPECTED_DUPLICATE_SCORE = 55

SIGNAL_MAX = {
    "location": 30,
    "area": 18,
    "price": 12,
    "type": 8,
    "direction": 3,
    "rooms": 4,
    "phone": 12,
    "title": 10,
    "description": 8,
    "image": 15,
}

STOP_WORDS = {
    "va", "cua", "cho", "cac", "mot", "nhung", "la", "co", "duoc", "voi", "tai",
    "the", "and", "for", "with", "this", "that", "ban", "can", "nha", "dat",
}


def normalize_listing_text(value: Any) -> str:
    text = str(value or "").lower().replace("đ", "d")
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@lru_cache(maxsize=8192)
def _tokens_tuple(value: str) -> tuple[str, ...]:
    return tuple(
        token
        for token in normalize_listing_text(value).split(" ")
        if len(token) >= 2 and token not in STOP_WORDS
    )


def _tokens(value: str) -> list[str]:
    return list(_tokens_tuple(value))


def _fnv1a(value: str) -> int:
    result = 0x811C9DC5
    for ch in value:
        result ^= ord(ch)
        result = (result * 0x01000193) & 0xFFFFFFFF
    return result


@lru_cache(maxsize=8192)
def compute_simhash(value: str) -> str:
    words = _tokens(value)
    if not words:
        return "0" * 16
    if len(words) < 3:
        shingles = [" ".join(words)]
    else:
        shingles = [f"{words[i]} {words[i + 1]} {words[i + 2]}" for i in range(len(words) - 2)]
    bits = [0] * 64
    for shingle in shingles:
        first = _fnv1a(shingle)
        second = _fnv1a(f"~{shingle}")
        for bit in range(32):
            bits[bit] += 1 if (first >> bit) & 1 else -1
            bits[bit + 32] += 1 if (second >> bit) & 1 else -1
    high = 0
    low = 0
    for bit in range(32):
        if bits[bit] >= 0:
            low |= 1 << bit
        if bits[bit + 32] >= 0:
            high |= 1 << bit
    return f"{high & 0xFFFFFFFF:08x}{low & 0xFFFFFFFF:08x}"


def hamming_similarity(first: str, second: str) -> float:
    if not first or not second or len(first) != len(second):
        return 0.0
    try:
        high = int(first[:8], 16) ^ int(second[:8], 16)
        low = int(first[8:], 16) ^ int(second[8:], 16)
    except ValueError:
        return 0.0
    distance = bin(high).count("1") + bin(low).count("1")
    return max(0.0, 1 - distance / 64)


def _token_jaccard(first: str, second: str) -> float:
    a = set(_tokens(first))
    b = set(_tokens(second))
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    return intersection / (len(a) + len(b) - intersection)


def _text_similarity(first: str, second: str) -> float:
    return max(hamming_similarity(compute_simhash(first), compute_simhash(second)), _token_jaccard(first, second))


def _normalize_key(value: Any) -> str:
    return re.sub(r"\s+", " ", normalize_listing_text(value)).strip()


def _js_round(value: float) -> int:
    return int(math.floor(value + 0.5))


def _num(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return number


def _coordinate_pair(prop: dict) -> dict | None:
    lat = _num(prop.get("map_latitude"))
    lng = _num(prop.get("map_longitude"))
    if lat == 0 or lng == 0:
        return None
    if abs(lat) > 90 or abs(lng) > 180:
        return None
    return {"lat": lat, "lng": lng}


def hash_seller_phone(phone: str | None) -> str | None:
    normalized = normalize_phone(phone) if phone else None
    if not normalized:
        return None
    salt = os.environ.get("DEDUPE_HASH_SALT") or "bdsdanang-listing-dedupe-v1"
    return hmac.new(salt.encode("utf-8"), normalized.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _collect_image_hashes(prop: dict) -> list[str]:
    hashes = prop.get("image_hashes")
    if not isinstance(hashes, list):
        return []
    return [value for value in hashes if isinstance(value, str) and len(value) == 16]


def build_listing_fingerprint(prop: dict) -> dict:
    project_key = _normalize_key(prop.get("project_name")) or None
    block_key = _normalize_key(prop.get("block")) or None
    lot_key = _normalize_key(prop.get("lot")) or None
    street_key = _normalize_key(prop.get("street")) or None
    asset_key = f"{project_key or '?'}|{block_key}|{lot_key}" if block_key and lot_key else None
    description = " ".join(
        str(item)
        for item in [prop.get("description"), prop.get("rich_description"), *(prop.get("selling_points") or [])]
        if item
    )
    area = _num(prop.get("area"))
    price = _num(prop.get("price"))
    bedrooms = _num(prop.get("bedrooms"))
    bathrooms = _num(prop.get("bathrooms"))
    return {
        "version": LISTING_DEDUPE_VERSION,
        "assetKey": asset_key,
        "streetKey": street_key,
        "locationKey": _normalize_key(prop.get("location")) or None,
        "projectKey": project_key,
        "coordinates": _coordinate_pair(prop),
        "area": area if area > 0 else None,
        "price": price if price > 0 else None,
        "type": _normalize_key(prop.get("type")) or None,
        "transaction": _normalize_key(prop.get("transaction_type")) or None,
        "direction": _normalize_key(prop.get("direction")) or None,
        "bedrooms": bedrooms if bedrooms > 0 else None,
        "bathrooms": bathrooms if bathrooms > 0 else None,
        "phoneHash": prop.get("phone_hash") or hash_seller_phone(prop.get("contact_phone")),
        "titleFingerprint": compute_simhash(str(prop.get("title") or "")),
        "descriptionFingerprint": compute_simhash(description),
        "imageHashes": _collect_image_hashes(prop),
    }


def haversine_meters(first: dict, second: dict) -> float:
    radius = 6371000.0
    to_rad = lambda value: value * math.pi / 180  # noqa: E731
    delta_lat = to_rad(second["lat"] - first["lat"])
    delta_lng = to_rad(second["lng"] - first["lng"])
    lat1 = to_rad(first["lat"])
    lat2 = to_rad(second["lat"])
    a = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lng / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _relative_diff(first: float | None, second: float | None) -> float | None:
    if not first or not second or first <= 0 or second <= 0:
        return None
    return abs(first - second) / max(first, second)


def _location_points(first: dict, second: dict) -> dict:
    evidence: list[str] = []
    best = 0
    available = False
    conflict = None

    if first["assetKey"] and second["assetKey"]:
        available = True
        if first["assetKey"] == second["assetKey"]:
            best = SIGNAL_MAX["location"]
            evidence.append("cung block/lo")
        else:
            return {"points": 0, "available": True, "evidence": "block/lo khac", "conflict": "block/lo khac nhau"}

    if first["coordinates"] and second["coordinates"]:
        available = True
        distance = haversine_meters(first["coordinates"], second["coordinates"])
        if distance <= 25:
            best = max(best, SIGNAL_MAX["location"])
            evidence.append(f"toa do cach {round(distance)}m")
        elif distance <= 80:
            best = max(best, 22)
            evidence.append(f"toa do cach {round(distance)}m")
        elif distance <= 200:
            best = max(best, 12)
            evidence.append(f"toa do cach {round(distance)}m")
        elif distance <= 500:
            best = max(best, 6)
            evidence.append(f"toa do cach {round(distance)}m")
        elif distance > 1000:
            return {"points": 0, "available": available, "evidence": "toa do qua xa", "conflict": f"toa do cach {round(distance)}m"}

    if not best and first["streetKey"] and second["streetKey"]:
        available = True
        if first["streetKey"] == second["streetKey"]:
            best = 16
            evidence.append("cung duong")

    if not best and first["projectKey"] and second["projectKey"]:
        available = True
        if first["projectKey"] == second["projectKey"]:
            best = 8
            evidence.append("cung du an")

    if not best and first["locationKey"] and second["locationKey"]:
        available = True
        if first["locationKey"] == second["locationKey"]:
            best = 20
            evidence.append("cung dia chi")
        else:
            similarity = _text_similarity(first["locationKey"], second["locationKey"])
            if similarity >= 0.75:
                best = _js_round(similarity * 20)
                evidence.append(f"dia chi tuong tu {_js_round(similarity * 100)}%")

    return {"points": best, "available": available, "evidence": "; ".join(evidence), "conflict": conflict}


def score_listing_pair(first_prop: dict, second_prop: dict) -> dict:
    first = build_listing_fingerprint(first_prop)
    second = build_listing_fingerprint(second_prop)
    points: dict[str, int] = {}
    max_points: dict[str, int] = {}
    evidence: list[str] = []
    conflicts: list[str] = []

    location = _location_points(first, second)
    if location["available"]:
        points["location"] = location["points"]
        max_points["location"] = SIGNAL_MAX["location"]
        if location["evidence"]:
            evidence.append(location["evidence"])
        if location["conflict"]:
            conflicts.append(location["conflict"])

    area_diff = _relative_diff(first["area"], second["area"])
    if area_diff is not None:
        max_points["area"] = SIGNAL_MAX["area"]
        if area_diff <= 0.005:
            points["area"] = SIGNAL_MAX["area"]
            evidence.append("dien tich khop")
        elif area_diff <= 0.02:
            points["area"] = 12
            evidence.append(f"dien tich lech {_js_round(area_diff * 100)}%")
        elif area_diff <= 0.05:
            points["area"] = 6
        elif area_diff > 0.2:
            conflicts.append(f"dien tich lech {_js_round(area_diff * 100)}%")
        else:
            points["area"] = 0

    price_diff = _relative_diff(first["price"], second["price"])
    if price_diff is not None:
        max_points["price"] = SIGNAL_MAX["price"]
        if price_diff <= 0.005:
            points["price"] = SIGNAL_MAX["price"]
            evidence.append("gia khop")
        elif price_diff <= 0.02:
            points["price"] = 9
            evidence.append(f"gia lech {_js_round(price_diff * 100)}%")
        elif price_diff <= 0.05:
            points["price"] = 5
        elif price_diff > 0.3:
            conflicts.append(f"gia lech {_js_round(price_diff * 100)}%")
        else:
            points["price"] = 0

    if first["type"] and second["type"]:
        max_points["type"] = SIGNAL_MAX["type"]
        if first["type"] != second["type"]:
            conflicts.append("loai hinh khac")
        else:
            if first["transaction"] and second["transaction"] and first["transaction"] != second["transaction"]:
                points["type"] = 5
                conflicts.append("nhu cau mua/thue khac")
            else:
                points["type"] = SIGNAL_MAX["type"]
                if first["transaction"] and second["transaction"]:
                    evidence.append("cung loai hinh/nhu cau")

    if first["direction"] and second["direction"]:
        max_points["direction"] = SIGNAL_MAX["direction"]
        if first["direction"] == second["direction"]:
            points["direction"] = SIGNAL_MAX["direction"]

    if (first["bedrooms"] or first["bathrooms"]) and (second["bedrooms"] or second["bathrooms"]):
        max_points["rooms"] = SIGNAL_MAX["rooms"]
        room_points = 0
        if first["bedrooms"] and first["bedrooms"] == second["bedrooms"]:
            room_points += 2
        if first["bathrooms"] and first["bathrooms"] == second["bathrooms"]:
            room_points += 2
        points["rooms"] = room_points

    if first["phoneHash"] and second["phoneHash"]:
        max_points["phone"] = SIGNAL_MAX["phone"]
        if first["phoneHash"] == second["phoneHash"]:
            points["phone"] = SIGNAL_MAX["phone"]
            evidence.append("trung so dien thoai (hash)")

    title_similarity = _text_similarity(str(first_prop.get("title") or ""), str(second_prop.get("title") or ""))
    if title_similarity > 0:
        max_points["title"] = SIGNAL_MAX["title"]
        points["title"] = _js_round(title_similarity * SIGNAL_MAX["title"])
        if title_similarity >= 0.8:
            evidence.append(f"tieu de giong {_js_round(title_similarity * 100)}%")

    description_a = " ".join(
        str(item) for item in [first_prop.get("description"), first_prop.get("rich_description")] if item
    )
    description_b = " ".join(
        str(item) for item in [second_prop.get("description"), second_prop.get("rich_description")] if item
    )
    description_similarity = _text_similarity(description_a, description_b)
    if description_similarity > 0:
        max_points["description"] = SIGNAL_MAX["description"]
        points["description"] = _js_round(description_similarity * SIGNAL_MAX["description"])
        if description_similarity >= 0.8:
            evidence.append(f"mo ta giong {_js_round(description_similarity * 100)}%")

    if first["imageHashes"] and second["imageHashes"]:
        max_points["image"] = SIGNAL_MAX["image"]
        best = 0.0
        for a in first["imageHashes"]:
            for b in second["imageHashes"]:
                best = max(best, hamming_similarity(a, b))
        points["image"] = _js_round(best * SIGNAL_MAX["image"])
        if best >= 0.9:
            evidence.append("anh trung khop")

    max_total = sum(max_points.values())
    raw_points = sum(points.values())
    total = _js_round((raw_points / max_total) * 100) if max_total > 0 else 0

    hard_conflict = (
        bool(first["type"] and second["type"] and first["type"] != second["type"])
        or bool(first["transaction"] and second["transaction"] and first["transaction"] != second["transaction"])
        or any("block/lo" in item for item in conflicts)
        or any("toa do" in item for item in conflicts)
    )
    if hard_conflict:
        total = min(total, 30)

    area_conflict = any("dien tich" in item for item in conflicts)
    price_conflict = any("gia lech" in item for item in conflicts)
    if area_conflict:
        total = min(total, 35)
    if price_conflict:
        total = min(total, 45)

    asset_match = bool(first["assetKey"] and second["assetKey"] and first["assetKey"] == second["assetKey"])
    coords_close = bool(
        first["coordinates"]
        and second["coordinates"]
        and haversine_meters(first["coordinates"], second["coordinates"]) <= 25
    )
    area_exact = area_diff is not None and area_diff <= 0.005
    price_close = price_diff is not None and price_diff <= 0.05
    if not hard_conflict and not area_conflict and not price_conflict:
        if asset_match:
            total = max(total, 90)
        elif coords_close and area_exact and price_close:
            total = max(total, 88)

    core_score = max(
        (points.get("location", 0) / max_points["location"]) if max_points.get("location") else 0.0,
        (points.get("area", 0) / max_points["area"]) if max_points.get("area") else 0.0,
        (points.get("price", 0) / max_points["price"]) if max_points.get("price") else 0.0,
        (points.get("phone", 0) / max_points["phone"]) if max_points.get("phone") else 0.0,
        (points.get("image", 0) / max_points["image"]) if max_points.get("image") else 0.0,
    )
    if core_score < 0.5 and total >= CONFIDENT_DUPLICATE_SCORE:
        total = CONFIDENT_DUPLICATE_SCORE - 1
        conflicts.append("chi giong van ban, thieu bang chung dinh danh")

    total = max(0, min(100, total))
    confidence = (
        "confident"
        if total >= CONFIDENT_DUPLICATE_SCORE
        else "suspected"
        if total >= SUSPECTED_DUPLICATE_SCORE
        else "different"
    )
    return {
        "total": total,
        "confidence": confidence,
        "points": points,
        "max": max_points,
        "evidence": evidence,
        "conflicts": conflicts,
    }


def _now_ms() -> float:
    return datetime.now(timezone.utc).timestamp() * 1000


def _parse_ms(value: Any) -> float:
    if not value:
        return 0.0
    text = str(value).strip()
    if not text:
        return 0.0
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp() * 1000


def listing_completeness(prop: dict) -> dict:
    total = 0
    factors: list[str] = []

    def add(condition: bool, value: int, label: str) -> None:
        nonlocal total
        if condition:
            total += value
            factors.append(label)

    add(len(str(prop.get("title") or "").strip()) >= 10, 5, "tieu de")
    add(bool(prop.get("type")), 3, "loai hinh")
    add(bool(prop.get("transaction_type")), 2, "nhu cau")
    add(len(str(prop.get("location") or "").strip()) >= 10, 8, "vi tri")
    add(bool(prop.get("project_name") or prop.get("street")), 4, "du an/duong")
    add(bool(prop.get("block") and prop.get("lot")), 4, "block/lo")
    add(_num(prop.get("area")) > 0, 8, "dien tich")
    add(_num(prop.get("price")) > 0, 8, "gia")
    add(bool(str(prop.get("legal_status") or "").strip()), 8, "phap ly")
    add(bool(prop.get("direction")), 2, "huong")
    add(_num(prop.get("road_width")) > 0, 2, "duong")
    add(_num(prop.get("bedrooms")) > 0 or _num(prop.get("bathrooms")) > 0, 4, "phong")
    add(_num(prop.get("floors")) > 0, 2, "so tang")
    add(len(str(prop.get("description") or "")) >= 100, 6, "mo ta")
    add(len(str(prop.get("rich_description") or "")) >= 200, 6, "mo ta chi tiet")
    add(isinstance(prop.get("selling_points"), list) and len(prop["selling_points"]) >= 2, 4, "diem noi bat")
    gallery = prop.get("gallery_images") if isinstance(prop.get("gallery_images"), list) else []
    images_count = len([item for item in gallery if item]) if gallery else (1 if str(prop.get("images") or "").strip() else 0)
    add(images_count >= 3, 12, "anh that >=3")
    add(0 < images_count < 3, 6, "co anh")
    add(bool(_coordinate_pair(prop)), 4, "toa do")
    updated = _parse_ms(prop.get("updated_at"))
    add(updated > 0 and _now_ms() - updated <= 30 * 24 * 60 * 60 * 1000, 4, "cap nhat moi")
    return {"total": min(100, total), "factors": factors}


def is_dedupe_candidate(first_prop: dict, second_prop: dict) -> bool:
    a = build_listing_fingerprint(first_prop)
    b = build_listing_fingerprint(second_prop)
    owner_a = str(first_prop.get("owner_key") or "").strip()
    owner_b = str(second_prop.get("owner_key") or "").strip()
    if not owner_a or not owner_b or owner_a != owner_b:
        return False
    if a["type"] and b["type"] and a["type"] != b["type"]:
        return False
    if a["transaction"] and b["transaction"] and a["transaction"] != b["transaction"]:
        return False
    if a["assetKey"] and b["assetKey"] and a["assetKey"] != b["assetKey"]:
        return False
    area_diff = _relative_diff(a["area"], b["area"])
    if area_diff is not None and area_diff > 0.35:
        return False
    price_diff = _relative_diff(a["price"], b["price"])
    if price_diff is not None and price_diff > 0.5:
        return False
    if a["coordinates"] and b["coordinates"] and haversine_meters(a["coordinates"], b["coordinates"]) > 2000:
        return False
    return True


def find_duplicate_clusters(properties: list[dict], *, min_score: int = SUSPECTED_DUPLICATE_SCORE) -> list[dict]:
    active = []
    for prop in properties:
        status = prop.get("dedupe") if isinstance(prop.get("dedupe"), dict) else None
        if not status or (not status.get("canonical_property_id") and status.get("status") != "duplicate"):
            active.append(prop)
    if len(active) < 2:
        return []

    parent: dict[str, str] = {}

    def find(item_id: str) -> str:
        root = parent.get(item_id) or item_id
        if root == item_id:
            return item_id
        resolved = find(root)
        parent[item_id] = resolved
        return resolved

    def union(a: str, b: str) -> None:
        root_a = find(a)
        root_b = find(b)
        if root_a != root_b:
            parent[root_b] = root_a

    pairs_by_root: dict[str, list[dict]] = {}
    for i in range(len(active)):
        for j in range(i + 1, len(active)):
            if not is_dedupe_candidate(active[i], active[j]):
                continue
            score = score_listing_pair(active[i], active[j])
            if score["total"] < min_score:
                continue
            union(active[i]["id"], active[j]["id"])
            root = find(active[i]["id"])
            pairs_by_root.setdefault(root, []).append(
                {
                    "firstId": active[i]["id"],
                    "secondId": active[j]["id"],
                    "score": score["total"],
                    "confidence": score["confidence"],
                }
            )

    groups: dict[str, list[dict]] = {}
    for prop in active:
        root = find(prop["id"])
        groups.setdefault(root, []).append(prop)

    clusters: list[dict] = []
    for root, members in groups.items():
        if len(members) < 2:
            continue
        pairs = pairs_by_root.get(root, [])
        max_score = max((pair["score"] for pair in pairs), default=0)
        # Deterministic ranking mirroring legacy: completeness desc, updated desc, created asc.
        ranked = sorted(
            members,
            key=lambda item: (
                -listing_completeness(item)["total"],
                _neg_str(str(item.get("updated_at") or "")),
                str(item.get("created_at") or ""),
            ),
        )
        sorted_ids = sorted(item["id"] for item in ranked)
        clusters.append(
            {
                "id": f"cluster-{'-'.join(sorted_ids)}",
                "propertyIds": [item["id"] for item in ranked],
                "maxScore": max_score,
                "confidence": "confident" if max_score >= CONFIDENT_DUPLICATE_SCORE else "suspected",
                "recommendedCanonicalId": ranked[0]["id"],
                "pairs": pairs,
            }
        )
    clusters.sort(key=lambda item: -item["maxScore"])
    return clusters


def _neg_str(value: str) -> tuple[int, ...]:
    # Sort helper to emulate descending string order inside ascending tuple.
    return tuple(-ord(ch) for ch in value)


def find_duplicate_matches(target: dict, pool: list[dict], *, min_score: int = SUSPECTED_DUPLICATE_SCORE, limit: int = 5) -> list[dict]:
    matches: list[dict] = []
    for prop in pool:
        if prop.get("id") == target.get("id"):
            continue
        if not is_dedupe_candidate(target, prop):
            continue
        score = score_listing_pair(target, prop)
        if score["total"] < min_score:
            continue
        matches.append(
            {
                "firstId": target.get("id"),
                "secondId": prop.get("id"),
                "score": score["total"],
                "confidence": score["confidence"],
                "property": prop,
            }
        )
    matches.sort(key=lambda item: -item["score"])
    return matches[:limit]


def get_dedupe_settings(settings: dict) -> dict:
    attribution = settings.get("dedupe_lead_attribution")
    if attribution not in ("origin_sale", "canonical_owner", "both"):
        attribution = "both"
    return {
        "enabled": settings.get("dedupe_enabled") is not False,
        "warnOnCreate": settings.get("dedupe_warn_on_create") is not False,
        "confidentThreshold": int(settings.get("dedupe_confident_threshold") or CONFIDENT_DUPLICATE_SCORE),
        "suspectedThreshold": int(settings.get("dedupe_suspected_threshold") or SUSPECTED_DUPLICATE_SCORE),
        "leadAttribution": attribution,
        "expiryDays": int(settings.get("listing_expiry_days") or 45),
    }


def dedupe_settings_for_db(db: Session) -> dict:
    return get_dedupe_settings(get_app_settings(db))


def _owner_key_from(meta: dict, *candidates: Any) -> str | None:
    if meta.get("first_sale_user_id"):
        return str(meta["first_sale_user_id"]).strip() or None
    for value in candidates:
        if value:
            return str(value).strip() or None
    return None


def property_owner_key(prop: Property) -> str | None:
    meta = prop.meta if isinstance(prop.meta, dict) else {}
    return _owner_key_from(meta, prop.created_by_user_id, prop.owner_user_id)


def property_to_dedupe_input(prop: Property, *, meta_override: dict | None = None) -> dict:
    meta = meta_override if meta_override is not None else (prop.meta if isinstance(prop.meta, dict) else {})
    return {
        "id": prop.id,
        "owner_key": _owner_key_from(meta, prop.created_by_user_id, prop.owner_user_id),
        "title": prop.title or "",
        "type": prop.property_type or "",
        "transaction_type": prop.transaction_type or "Bán",
        "location": prop.location or "",
        "project_name": prop.project_name or "",
        "block": prop.block or "",
        "lot": prop.lot or "",
        "street": prop.street or "",
        "area": float(prop.area_m2 or 0),
        "price": float(prop.price or 0),
        "direction": prop.direction or "",
        "bedrooms": prop.bedrooms,
        "bathrooms": prop.bathrooms,
        "floors": prop.floors,
        "road_width": float(prop.road_width_m or 0),
        "description": prop.description or "",
        "rich_description": prop.rich_description or "",
        "selling_points": prop.selling_points or [],
        "gallery_images": [],
        "images": prop.cover_image or "",
        "map_latitude": meta.get("map_latitude"),
        "map_longitude": meta.get("map_longitude"),
        "contact_phone": prop.contact_phone,
        "phone_hash": meta.get("phone_hash") or hash_seller_phone(prop.contact_phone),
        "image_hashes": meta.get("image_hashes") if isinstance(meta.get("image_hashes"), list) else [],
        "legal_status": prop.legal_status or "",
        "updated_at": iso_or_none(prop.updated_at),
        "created_at": iso_or_none(prop.created_at),
        "dedupe": meta.get("dedupe"),
    }


def _input_from_draft(draft: dict) -> dict:
    phone = draft.get("contact_phone") or draft.get("phone")
    draft_meta = draft.get("meta") if isinstance(draft.get("meta"), dict) else {}
    return {
        "id": str(draft.get("id") or "draft"),
        "owner_key": _owner_key_from(
            draft_meta,
            draft.get("first_sale_user_id"),
            draft.get("created_by_user_id"),
            draft.get("owner_user_id"),
        ),
        "title": str(draft.get("title") or ""),
        "type": str(draft.get("type") or draft.get("property_type") or ""),
        "transaction_type": str(draft.get("transaction_type") or "Bán"),
        "location": str(draft.get("location") or ""),
        "project_name": str(draft.get("project_name") or ""),
        "block": str(draft.get("block") or ""),
        "lot": str(draft.get("lot") or ""),
        "street": str(draft.get("street") or ""),
        "area": _num(draft.get("area") if draft.get("area") is not None else draft.get("area_m2")),
        "price": _num(draft.get("price")),
        "direction": str(draft.get("direction") or ""),
        "bedrooms": _num(draft.get("bedrooms")) or None,
        "bathrooms": _num(draft.get("bathrooms")) or None,
        "floors": _num(draft.get("floors")) or None,
        "road_width": _num(draft.get("road_width") if draft.get("road_width") is not None else draft.get("road_width_m")),
        "description": str(draft.get("description") or ""),
        "rich_description": str(draft.get("rich_description") or ""),
        "selling_points": draft.get("selling_points") if isinstance(draft.get("selling_points"), list) else [],
        "gallery_images": draft.get("gallery_images") if isinstance(draft.get("gallery_images"), list) else [],
        "images": draft.get("images") or draft.get("cover_image") or "",
        "map_latitude": draft.get("map_latitude"),
        "map_longitude": draft.get("map_longitude"),
        "contact_phone": phone,
        "phone_hash": hash_seller_phone(phone),
        "image_hashes": draft.get("image_hashes") if isinstance(draft.get("image_hashes"), list) else [],
        "legal_status": str(draft.get("legal_status") or ""),
        "updated_at": draft.get("updated_at"),
        "created_at": draft.get("created_at"),
        "dedupe": draft.get("dedupe"),
    }


def _image_urls(db: Session, property_id: str) -> list[str]:
    rows = (
        db.query(PropertyImage)
        .filter(PropertyImage.property_id == property_id)
        .order_by(PropertyImage.sort_order.asc(), PropertyImage.created_at.asc())
        .all()
    )
    return [row.url for row in rows if row.url]


def _price_history(db: Session, property_id: str) -> list[dict]:
    rows = (
        db.query(PropertyPriceHistory)
        .filter(PropertyPriceHistory.property_id == property_id)
        .order_by(PropertyPriceHistory.changed_at.asc())
        .all()
    )
    result: list[dict] = []
    previous = None
    for row in rows:
        entry = {
            "price": float(row.price or 0),
            "changed_by": row.changed_by,
            "changed_at": iso_or_none(row.changed_at),
            "note": row.note,
        }
        if previous is not None:
            entry["previous_price"] = previous
        result.append(entry)
        previous = float(row.price or 0)
    return result


def _status_history(db: Session, property_id: str) -> list[dict]:
    rows = (
        db.query(PropertyStatusHistory)
        .filter(PropertyStatusHistory.property_id == property_id)
        .order_by(PropertyStatusHistory.changed_at.asc())
        .all()
    )
    return [
        {
            "from": row.from_status,
            "to": row.to_status,
            "reason": row.reason,
            "changed_by": row.changed_by,
            "changed_at": iso_or_none(row.changed_at),
        }
        for row in rows
    ]


def to_dedupe_member_view(db: Session, prop: Property, *, user_names: dict[str, str] | None = None) -> dict:
    meta = prop.meta if isinstance(prop.meta, dict) else {}
    seller_id = meta.get("first_sale_user_id") or prop.created_by_user_id or prop.owner_user_id
    seller_name = "Không rõ"
    if seller_id:
        if user_names is not None and seller_id in user_names:
            seller_name = user_names[seller_id]
        else:
            user = db.query(User).filter(User.id == seller_id).first()
            seller_name = (user.name if user and user.name else seller_id) or seller_id
    gallery = _image_urls(db, prop.id)
    if not gallery and prop.cover_image:
        gallery = [prop.cover_image]
    base = property_to_dedupe_input(prop)
    completeness = listing_completeness(base)
    view = {
        "id": prop.id,
        "title": prop.title,
        "type": prop.property_type,
        "transaction_type": prop.transaction_type or "Bán",
        "location": prop.location or "",
        "project_name": prop.project_name or "",
        "block": prop.block or "",
        "lot": prop.lot or "",
        "street": prop.street or "",
        "area": float(prop.area_m2 or 0),
        "price": float(prop.price or 0),
        "direction": prop.direction or "",
        "bedrooms": prop.bedrooms,
        "bathrooms": prop.bathrooms,
        "floors": prop.floors,
        "road_width": float(prop.road_width_m or 0),
        "description": prop.description or "",
        "rich_description": prop.rich_description or "",
        "selling_points": prop.selling_points or [],
        "gallery_images": gallery,
        "images": prop.cover_image or (gallery[0] if gallery else ""),
        "map_latitude": meta.get("map_latitude"),
        "map_longitude": meta.get("map_longitude"),
        "contact_phone": prop.contact_phone,
        "phone_hash": base.get("phone_hash"),
        "image_hashes": base.get("image_hashes") or [],
        "legal_status": prop.legal_status or "",
        "created_at": iso_or_none(prop.created_at),
        "updated_at": iso_or_none(prop.updated_at),
        "completeness": completeness["total"],
        "completenessFactors": completeness["factors"],
        "seller_name": seller_name,
        "seller_id": seller_id,
        "price_history": _price_history(db, prop.id),
        "status_history": _status_history(db, prop.id),
        "dedupe": meta.get("dedupe"),
        "sale_status": sale_status_for(prop.status),
    }
    return view


def _user_name_map(db: Session) -> dict[str, str]:
    return {user.id: (user.name or user.id) for user in db.query(User).all()}


def scoped_dedupe_properties(db: Session, ctx) -> list[Property]:
    rows = db.query(Property).order_by(Property.created_at.desc(), Property.id.desc()).all()
    return [prop for prop in rows if ctx.can_access(property_access_resource(prop), "property.distribute")]


def list_open_clusters(db: Session, properties: list[Property], settings: dict) -> list[dict]:
    inputs = [property_to_dedupe_input(prop) for prop in properties]
    clusters = find_duplicate_clusters(inputs, min_score=settings["suspectedThreshold"])
    by_id = {prop.id: prop for prop in properties}
    users = _user_name_map(db)
    result: list[dict] = []
    for cluster in clusters:
        if cluster["maxScore"] < settings["suspectedThreshold"]:
            continue
        members = [
            to_dedupe_member_view(db, by_id[prop_id], user_names=users)
            for prop_id in cluster["propertyIds"]
            if prop_id in by_id
        ]
        result.append(
            {
                "id": cluster["id"],
                "maxScore": cluster["maxScore"],
                "confidence": "confident"
                if cluster["maxScore"] >= settings["confidentThreshold"]
                else "suspected",
                "recommendedCanonicalId": cluster["recommendedCanonicalId"],
                "members": members,
                "pairs": cluster["pairs"],
            }
        )
    return result


def find_create_warnings(db: Session, draft: dict, properties: list[Property], settings: dict, exclude_id: str | None = None) -> list[dict]:
    pool = [
        prop
        for prop in properties
        if prop.id != exclude_id
        and not (
            isinstance(prop.meta, dict)
            and isinstance(prop.meta.get("dedupe"), dict)
            and prop.meta["dedupe"].get("status") == "duplicate"
        )
        and sale_status_for(prop.status) not in ("hidden", "sold")
    ]
    pool_inputs = {prop.id: property_to_dedupe_input(prop) for prop in pool}
    matches = find_duplicate_matches(
        draft,
        list(pool_inputs.values()),
        min_score=settings["suspectedThreshold"],
        limit=6,
    )
    users = _user_name_map(db)
    by_id = {prop.id: prop for prop in pool}
    warnings: list[dict] = []
    for match in matches:
        prop = by_id.get(match["secondId"])
        if not prop:
            continue
        breakdown = score_listing_pair(draft, pool_inputs[prop.id])
        warnings.append(
            {
                "score": match["score"],
                "confidence": "confident" if match["confidence"] == "confident" else "suspected",
                "evidence": breakdown["evidence"],
                "conflicts": breakdown["conflicts"],
                "property": to_dedupe_member_view(db, prop, user_names=users),
            }
        )
    return warnings


def _touch_property(db: Session, prop: Property, meta: dict, actor_id: str) -> None:
    prop.meta = meta
    prop.last_updated_by = actor_id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = utcnow()
    db.add(prop)


def merge_listings(db: Session, ctx, body: dict, properties: list[Property]) -> dict:
    canonical_id = str(body.get("canonicalId") or body.get("canonical_id") or "").strip()
    raw_duplicates = body.get("duplicateIds") if isinstance(body.get("duplicateIds"), list) else body.get("duplicate_ids")
    duplicate_ids = [str(item) for item in (raw_duplicates or [])]
    reason = str(body.get("reason") or "").strip()
    approve_redirect = bool(body.get("approveRedirect"))
    supply_notes = body.get("supplyNotes") if isinstance(body.get("supplyNotes"), dict) else {}

    allowed = {prop.id: prop for prop in properties}
    if canonical_id not in allowed or any(item not in allowed for item in duplicate_ids):
        raise_error(403, "Bạn không có quyền gộp các tin này.")
    canonical = allowed[canonical_id]
    duplicate_ids = list(dict.fromkeys(item for item in duplicate_ids if item != canonical_id))
    if not duplicate_ids:
        raise_error(400, "Chưa chọn tin trùng để gộp.")
    canonical_owner = property_owner_key(canonical)
    for duplicate_id in duplicate_ids:
        if not canonical_owner or property_owner_key(allowed[duplicate_id]) != canonical_owner:
            raise_error(400, "Chỉ gộp các tin trùng trong cùng một tài khoản.")
    if not reason:
        raise_error(400, "Vui lòng nhập lý do gộp tin.")

    now = utcnow()
    now_iso = iso_or_none(now)
    canonical_meta = dict(canonical.meta or {})
    canonical_dedupe = dict(canonical_meta.get("dedupe") or {}) if isinstance(canonical_meta.get("dedupe"), dict) else {}
    group_id = canonical_dedupe.get("group_id") or f"dg-{int(time.time() * 1000)}"
    canonical_dedupe.update(
        {
            "group_id": group_id,
            "status": "canonical",
            "reviewed_by": ctx.user.id,
            "reviewed_at": now_iso,
            "reason": reason,
            "redirect_approved": False,
        }
    )
    canonical_dedupe.pop("canonical_property_id", None)
    canonical_meta["dedupe"] = canonical_dedupe
    _touch_property(db, canonical, canonical_meta, ctx.user.id)

    saved_duplicates: list[Property] = []
    for duplicate_id in duplicate_ids:
        duplicate = allowed[duplicate_id]
        breakdown = score_listing_pair(
            property_to_dedupe_input(canonical, meta_override=canonical_meta),
            property_to_dedupe_input(duplicate),
        )
        dup_meta = dict(duplicate.meta or {})
        prev_dedupe = dup_meta.get("dedupe") if isinstance(dup_meta.get("dedupe"), dict) else {}
        source_sale = (
            prev_dedupe.get("source_sale_user_id")
            or dup_meta.get("first_sale_user_id")
            or duplicate.created_by_user_id
            or duplicate.owner_user_id
        )
        supply_note = supply_notes.get(duplicate.id) or prev_dedupe.get("supply_note") or dup_meta.get("supply_note")
        dup_meta["dedupe"] = {
            "group_id": group_id,
            "status": "duplicate",
            "canonical_property_id": canonical.id,
            "score": breakdown["total"],
            "reviewed_by": ctx.user.id,
            "reviewed_at": now_iso,
            "reason": reason,
            "redirect_approved": approve_redirect,
            "source_sale_user_id": source_sale,
            "supply_note": supply_note,
        }
        _touch_property(db, duplicate, dup_meta, ctx.user.id)
        saved_duplicates.append(duplicate)

    duplicate_set = set(duplicate_ids)
    for prop in properties:
        if prop.id in duplicate_set or prop.id == canonical_id:
            continue
        meta = prop.meta if isinstance(prop.meta, dict) else {}
        dedupe = meta.get("dedupe") if isinstance(meta.get("dedupe"), dict) else None
        if not dedupe or dedupe.get("status") != "duplicate":
            continue
        if dedupe.get("canonical_property_id") not in duplicate_set:
            continue
        next_meta = dict(meta)
        next_dedupe = dict(dedupe)
        next_dedupe.update(
            {
                "canonical_property_id": canonical.id,
                "group_id": group_id,
                "redirect_approved": False,
                "reviewed_by": ctx.user.id,
                "reviewed_at": now_iso,
            }
        )
        next_meta["dedupe"] = next_dedupe
        _touch_property(db, prop, next_meta, ctx.user.id)

    write_audit(
        db,
        ctx.user.id,
        "merge_duplicate",
        "property",
        canonical.id,
        before={"dedupe": canonical_dedupe if canonical_dedupe else None},
        after={"canonical_id": canonical.id, "duplicate_ids": duplicate_ids, "reason": reason},
    )
    db.commit()
    db.refresh(canonical)
    for duplicate in saved_duplicates:
        db.refresh(duplicate)
    users = _user_name_map(db)
    return {
        "canonical": to_dedupe_member_view(db, canonical, user_names=users),
        "duplicates": [to_dedupe_member_view(db, duplicate, user_names=users) for duplicate in saved_duplicates],
    }


def unmerge_listing(db: Session, ctx, duplicate_id: str, reason: str = "") -> dict:
    duplicate = db.query(Property).filter(Property.id == duplicate_id).first()
    if not duplicate:
        raise_error(404, "Không tìm thấy tin trùng.")
    meta = dict(duplicate.meta or {})
    dedupe = meta.get("dedupe") if isinstance(meta.get("dedupe"), dict) else None
    if not dedupe or dedupe.get("status") != "duplicate":
        raise_error(400, "Tin này không nằm trong nhóm đã gộp.")
    before = dict(dedupe)
    meta.pop("dedupe", None)
    if dedupe.get("supply_note") and not meta.get("supply_note"):
        meta["supply_note"] = dedupe.get("supply_note")
    _touch_property(db, duplicate, meta, ctx.user.id)
    write_audit(
        db,
        ctx.user.id,
        "unmerge_duplicate",
        "property",
        duplicate.id,
        before={"dedupe": before},
        after={"reason": reason or None},
    )
    db.commit()
    db.refresh(duplicate)
    return to_dedupe_member_view(db, duplicate, user_names=_user_name_map(db))


def set_redirect_approval(db: Session, ctx, duplicate_id: str, approved: bool) -> dict:
    duplicate = db.query(Property).filter(Property.id == duplicate_id).first()
    if not duplicate:
        raise_error(404, "Không tìm thấy tin trùng.")
    meta = dict(duplicate.meta or {})
    dedupe = meta.get("dedupe") if isinstance(meta.get("dedupe"), dict) else None
    if not dedupe or dedupe.get("status") != "duplicate" or not dedupe.get("canonical_property_id"):
        raise_error(400, "Tin này chưa được gộp vào tin chính.")
    next_dedupe = dict(dedupe)
    next_dedupe["redirect_approved"] = approved
    next_dedupe["reviewed_by"] = ctx.user.id
    next_dedupe["reviewed_at"] = iso_or_none(utcnow())
    meta["dedupe"] = next_dedupe
    _touch_property(db, duplicate, meta, ctx.user.id)
    write_audit(
        db,
        ctx.user.id,
        "approve_redirect",
        "property",
        duplicate.id,
        before={"redirect_approved": bool(dedupe.get("redirect_approved"))},
        after={"redirect_approved": approved},
    )
    db.commit()
    db.refresh(duplicate)
    return to_dedupe_member_view(db, duplicate, user_names=_user_name_map(db))


def resolve_lead_attribution(db: Session, prop: Property | None, raw: dict | None, rule: str) -> dict:
    if prop is not None:
        meta = prop.meta if isinstance(prop.meta, dict) else {}
        dedupe = meta.get("dedupe") if isinstance(meta.get("dedupe"), dict) else None
        source_sale = meta.get("first_sale_user_id") or prop.created_by_user_id or prop.owner_user_id
        if dedupe and dedupe.get("status") == "duplicate" and dedupe.get("canonical_property_id"):
            canonical_id = dedupe["canonical_property_id"]
            canonical = db.query(Property).filter(Property.id == canonical_id).first()
            canonical_owner = canonical.owner_user_id or canonical.created_by_user_id if canonical else None
            if rule == "origin_sale":
                attributed = source_sale
            elif rule == "canonical_owner":
                attributed = canonical_owner
            else:
                attributed = canonical_owner or source_sale
            return {
                "property_id": prop.id,
                "canonical_property_id": canonical_id,
                "attributed_user_id": attributed,
                "source_sale_user_id": source_sale,
            }
        return {
            "property_id": prop.id,
            "attributed_user_id": source_sale,
            "source_sale_user_id": source_sale,
        }
    draft = raw or {}
    dedupe = draft.get("dedupe") if isinstance(draft.get("dedupe"), dict) else None
    if dedupe and dedupe.get("status") == "duplicate" and dedupe.get("canonical_property_id"):
        canonical = db.query(Property).filter(Property.id == dedupe["canonical_property_id"]).first()
        canonical_owner = (canonical.owner_user_id or canonical.created_by_user_id) if canonical else None
        source_sale = dedupe.get("source_sale_user_id") or draft.get("created_by_user_id")
        if rule == "origin_sale":
            attributed = source_sale
        elif rule == "canonical_owner":
            attributed = canonical_owner
        else:
            attributed = canonical_owner or source_sale
        return {
            "property_id": draft.get("id"),
            "canonical_property_id": dedupe.get("canonical_property_id"),
            "attributed_user_id": attributed,
            "source_sale_user_id": source_sale,
        }
    source_sale = draft.get("first_sale_user_id") or draft.get("created_by_user_id") or draft.get("owner_user_id")
    return {
        "property_id": draft.get("id"),
        "attributed_user_id": source_sale,
        "source_sale_user_id": source_sale,
    }


def build_dedupe_weekly_report(db: Session, properties: list[Property], settings: dict) -> dict:
    now = _now_ms()
    stale_cutoff = now - settings["expiryDays"] * 24 * 60 * 60 * 1000
    active = [prop for prop in properties if sale_status_for(prop.status) != "hidden"]
    duplicates = [
        prop
        for prop in active
        if isinstance(prop.meta, dict)
        and isinstance(prop.meta.get("dedupe"), dict)
        and prop.meta["dedupe"].get("status") == "duplicate"
    ]
    users = _user_name_map(db)
    seller_counts: dict[str, dict[str, int]] = {}
    area_counts: dict[str, dict[str, int]] = {}
    missing: list[dict] = []
    stale_ids: list[str] = []
    for prop in active:
        meta = prop.meta if isinstance(prop.meta, dict) else {}
        seller_id = meta.get("first_sale_user_id") or prop.created_by_user_id or prop.owner_user_id or "unknown"
        seller_name = users.get(seller_id) or seller_id
        seller = seller_counts.setdefault(seller_name, {"total": 0, "duplicates": 0})
        seller["total"] += 1
        dedupe = meta.get("dedupe") if isinstance(meta.get("dedupe"), dict) else None
        is_dup = bool(dedupe and dedupe.get("status") == "duplicate")
        if is_dup:
            seller["duplicates"] += 1
        area_label = prop.market_zone or prop.location or "Khác"
        area_key = str(area_label).split(",")[0].strip() or "Khác"
        area = area_counts.setdefault(area_key, {"total": 0, "duplicates": 0})
        area["total"] += 1
        if is_dup:
            area["duplicates"] += 1
        completeness = listing_completeness(property_to_dedupe_input(prop))["total"]
        if completeness < 60:
            missing.append({"id": prop.id, "title": prop.title, "completeness": completeness})
        touched = prop.updated_at or prop.created_at
        updated = 0.0
        if touched is not None:
            updated = touched.replace(tzinfo=timezone.utc).timestamp() * 1000 if touched.tzinfo is None else touched.timestamp() * 1000
        if sale_status_for(prop.status) == "available" and not is_dup and (not updated or updated < stale_cutoff):
            stale_ids.append(prop.id)
    by_seller = [
        {"seller": seller, **counts}
        for seller, counts in sorted(seller_counts.items(), key=lambda entry: (-entry[1]["duplicates"], -entry[1]["total"]))
    ]
    by_area = [
        {"area": area, **counts}
        for area, counts in sorted(area_counts.items(), key=lambda entry: (-entry[1]["duplicates"], -entry[1]["total"]))
    ]
    missing.sort(key=lambda item: item["completeness"])
    return {
        "generated_at": iso_or_none(utcnow()),
        "total_listings": len(active),
        "duplicate_listings": len(duplicates),
        "duplicate_rate": round(len(duplicates) / len(active), 3) if active else 0,
        "open_clusters": len(list_open_clusters(db, active, settings)),
        "missing_data": len(missing),
        "stale_listings": len(stale_ids),
        "by_seller": by_seller,
        "by_area": by_area,
        "missing_data_listings": missing[:50],
        "stale_listing_ids": stale_ids,
    }
