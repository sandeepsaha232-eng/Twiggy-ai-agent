"""Explicit, per-user food preferences and locally embedded retrieval chunks."""
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select

from .models import Dish, FoodPreference, FoodPreferenceChunk, now

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_CACHE = Path.home() / ".cache" / "twiggy-genie" / "fastembed"


@lru_cache(maxsize=1)
def embedding_model():
    from fastembed import TextEmbedding

    return TextEmbedding(
        model_name=MODEL,
        cache_dir=os.getenv("TWIGGY_EMBEDDING_CACHE", str(DEFAULT_CACHE)),
        local_files_only=True,
        threads=2,
    )


def embed(text):
    try:
        vector = [float(value) for value in next(embedding_model().embed([text]))]
        if not vector or not all(math.isfinite(value) for value in vector):
            raise ValueError("Invalid embedding")
        return vector
    except Exception as exc:
        raise HTTPException(503, "Local food-memory model unavailable. Check the model cache.") from exc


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
    chunk.model = MODEL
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
                      .where(FoodPreference.user_id == user.id, FoodPreferenceChunk.model == MODEL)).all()
    if not rows:
        return []
    query_vector = embed(query)
    matches = [{**view(preference), "score": round(cosine(query_vector, chunk.vector), 4)}
               for preference, chunk in rows]
    return sorted(matches, key=lambda row: (-row["score"], -row["updated_at"], row["id"]))[:limit]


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

    TextEmbedding(model_name=MODEL, cache_dir=os.getenv("TWIGGY_EMBEDDING_CACHE", str(DEFAULT_CACHE)), threads=2)
    print("Food-memory model is ready.")
