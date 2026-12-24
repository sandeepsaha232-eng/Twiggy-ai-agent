"""Explicit, per-user food preferences and locally embedded retrieval chunks."""
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select

from .models import Dish, FoodPreference, FoodPreferenceChunk, now

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CLOUDFLARE_MODEL = "@cf/baai/bge-m3"
CLOUDFLARE_VERSION = "cloudflare:@cf/baai/bge-m3:v1"


def embedding_version():
    provider = os.getenv("TWIGGY_EMBEDDING_PROVIDER", "local")
    if provider == "cloudflare":
        return CLOUDFLARE_VERSION
    if provider != "local":
        raise HTTPException(503, "Food-memory embedding provider is not configured.")
    return MODEL


DEFAULT_CACHE = Path.home() / ".cache" / "twiggy-genie" / "fastembed"


# The lock covers the cold cache miss and inference. Concurrent callers fail
# fast instead of accumulating in a queue while holding database sessions.
_embedding_lock = Lock()


@lru_cache(maxsize=1)
def embedding_model():
    from fastembed import TextEmbedding

    return TextEmbedding(
        model_name=MODEL,
        cache_dir=os.getenv("TWIGGY_EMBEDDING_CACHE", str(DEFAULT_CACHE)),
        local_files_only=True,
        threads=1,
        enable_cpu_mem_arena=False,
    )


def cloudflare_vector(text):
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    token = os.getenv("CLOUDFLARE_API_TOKEN")
    if not token or not re.fullmatch(r"[a-fA-F0-9]{32}", account):
        raise ValueError("Cloudflare embedding credentials are missing or invalid.")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{CLOUDFLARE_MODEL}"
    response = httpx.post(
        url, headers={"Authorization": f"Bearer {token}"}, json={"text": [text]},
        timeout=httpx.Timeout(10.0, connect=3.0),
    )
    response.raise_for_status()
    body = response.json()
    if body.get("success") is not True:
        raise ValueError("Cloudflare rejected embedding request.")
    result = body["result"]
    if result.get("shape") != [1, 1024] or len(result["data"]) != 1:
        raise ValueError("Unexpected Cloudflare embedding shape.")
    vector = result["data"][0]
    if not isinstance(vector, list) or len(vector) != 1024 or not all(
        type(value) in (int, float) and math.isfinite(value) for value in vector
    ):
        raise ValueError("Invalid Cloudflare embedding vector.")
    return vector


def embed(text):
    if embedding_version() == CLOUDFLARE_VERSION:
        try:
            return cloudflare_vector(text)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            # Upstream errors may contain account identifiers or input text.
            raise HTTPException(503, "Cloudflare food-memory model unavailable.") from None

    if not _embedding_lock.acquire(blocking=False):
        raise HTTPException(503, "Local food-memory model unavailable. Please retry shortly.")
    try:
        vector = [
            float(value)
            for value in next(embedding_model().embed([text], batch_size=1))
        ]
        if not vector or not all(math.isfinite(value) for value in vector):
            raise ValueError("Invalid embedding")
        return vector
    except Exception as exc:
        raise HTTPException(503, "Local food-memory model unavailable. Check the model cache.") from exc
    finally:
        _embedding_lock.release()


def canonical_value(db, kind, value):
    value = value.strip()
    if kind not in {"dish", "cuisine"} or not value or len(value) > 200:
        raise HTTPException(422, "Choose a catalogue dish or cuisine.")
    column = Dish.name if kind == "dish" else Dish.cuisine
    match = db.scalar(select(column).where(func.lower(column) == value.lower()).limit(1))
    if not match and kind == "dish":
        names = db.scalars(select(Dish.name).distinct()).all()
        pattern = re.compile(r"\b" + re.escape(value) + r"\b", re.I)
        candidates = [name for name in names if pattern.search(name)]
        if len(candidates) == 1:
            match = candidates[0]
    if not match:
        raise HTTPException(404, "That dish or cuisine is not in the catalogue.")
    return match


def view(preference):
    return {
        "id": preference.id,
        "kind": preference.kind,
        "value": preference.value,
        "sentiment": preference.sentiment,
        "updated_at": preference.updated_at,
        "source": "explicit_feedback",
    }


def save_preference(db, user, kind, value, sentiment):
    if sentiment not in {"like", "dislike"}:
        raise HTTPException(422, "Choose like or dislike.")
    value = canonical_value(db, kind, value)
    text = f"Customer explicitly {'likes' if sentiment == 'like' else 'dislikes'} the {kind} {value}."
    # Embed before changing either row, so a model failure leaves the previous memory intact.
    vector = embed(text)
    preference = db.scalar(select(FoodPreference).where(
        FoodPreference.user_id == user.id, FoodPreference.kind == kind, FoodPreference.value == value
    ))
    if preference is None:
        preference = FoodPreference(user_id=user.id, kind=kind, value=value, sentiment=sentiment)
        db.add(preference)
        db.flush()
    else:
        preference.sentiment = sentiment
        preference.updated_at = now()
    chunk = db.get(FoodPreferenceChunk, preference.id)
    if chunk is None:
        chunk = FoodPreferenceChunk(preference_id=preference.id)
        db.add(chunk)
    chunk.text = text
    chunk.model = embedding_version()
    chunk.vector = vector
    db.flush()
    return view(preference)


def list_preferences(db, user):
    rows = db.scalars(select(FoodPreference).where(FoodPreference.user_id == user.id)
                      .order_by(FoodPreference.updated_at.desc(), FoodPreference.id)).all()
    return [view(row) for row in rows]


def delete_preference(db, user, preference_id):
    row = db.scalar(select(FoodPreference).where(
        FoodPreference.user_id == user.id, FoodPreference.id == preference_id
    ))
    if row is None:
        raise HTTPException(404, "Preference not found.")
    db.delete(row)
    db.flush()


def cosine(left, right):
    if len(left) != len(right):
        return 0.0
    denominator = math.sqrt(sum(x*x for x in left) * sum(y*y for y in right))
    return sum(x*y for x, y in zip(left, right)) / denominator if denominator else 0.0


def search_preferences(db, user, query, limit=5):
    rows = db.execute(select(FoodPreference, FoodPreferenceChunk)
                      .join(FoodPreferenceChunk, FoodPreference.id == FoodPreferenceChunk.preference_id)
                      .where(FoodPreference.user_id == user.id, FoodPreferenceChunk.model == embedding_version())).all()
    if not rows:
        return []
    query_vector = embed(query)
    matches = [{**view(preference), "score": round(cosine(query_vector, chunk.vector), 4)}
               for preference, chunk in rows]
    # A query naming a saved dish or cuisine directly should surface that
    # preference, even if a related entry has higher cosine similarity.
    exact_query = query.strip().casefold()
    return sorted(matches, key=lambda row: (
        row["value"].casefold() != exact_query, -row["score"],
        -row["updated_at"], row["id"],
    ))[:limit]


def export_chunks(db, user):
    rows = db.execute(select(FoodPreference, FoodPreferenceChunk)
                      .join(FoodPreferenceChunk, FoodPreference.id == FoodPreferenceChunk.preference_id)
                      .where(FoodPreference.user_id == user.id)
                      .order_by(FoodPreference.id)).all()
    return [{**view(preference), "text": chunk.text, "embedding_model": chunk.model}
            for preference, chunk in rows]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Prepare the local food-memory embedding model.")
    parser.add_argument("--download-model", action="store_true", required=True)
    parser.parse_args()
    from fastembed import TextEmbedding

    TextEmbedding(model_name=MODEL, cache_dir=os.getenv("TWIGGY_EMBEDDING_CACHE", str(DEFAULT_CACHE)), threads=1, enable_cpu_mem_arena=False)
    print("Food-memory model is ready.")
