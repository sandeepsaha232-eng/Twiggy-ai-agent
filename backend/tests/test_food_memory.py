"""Check preference isolation, synchronization and the chat integration."""
import asyncio
import json

import pytest
from fastapi import HTTPException

from app import agent, food_memory
from test_commerce import auth, context
from test_adversarial_mcp import call_tool, result


@pytest.fixture
def local_embeddings(monkeypatch):
    def embed(text):
        words = text.casefold()
        return [float("paneer" in words), float("italian" in words),
                float("dislike" in words or "avoid" in words), 0.1]
    monkeypatch.setattr(food_memory, "embed", embed)


def save(client, headers, kind, value, sentiment):
    return client.post("/api/food-memory", headers=headers,
                       json={"kind": kind, "value": value, "sentiment": sentiment})


def test_memory_isolation_and_team_access(context, local_embeddings):
    client, _ = context
    owner, other = auth(client), auth(client)
    assert client.get("/api/food-memory").status_code == 401
    saved = save(client, owner, "dish", "Paneer", "like")
    assert saved.status_code == 200
    preference_id = saved.json()["id"]
    assert client.get("/api/food-memory", headers=other).json()["preferences"] == []
    assert client.delete("/api/food-memory/" + preference_id, headers=other).status_code == 404
    access = client.post("/api/food-memory/access", headers=owner,
                         json={"team": "Synthetic recommendations"}).json()
    team = {"Authorization": "Bearer " + access["token"]}
    endpoint = "/api/integrations/food-memory"
    assert client.get(endpoint, headers=owner).status_code == 401
    assert client.get("/api/profile", headers=team).status_code == 401
    first = client.get(endpoint, headers=team).json()
    assert first["preferences"][0]["sentiment"] == "like"
    changed = save(client, owner, "dish", "Paneer", "dislike")
    assert changed.json()["id"] == preference_id
    second = client.get(endpoint, headers=team, params={"q": "avoid paneer"}).json()
    assert second["preferences"][0]["sentiment"] == "dislike"
    exported = client.get("/api/food-memory/export", headers=owner)
    assert json.loads(exported.text)["text"].startswith("Customer explicitly dislikes")
    assert client.delete("/api/food-memory/" + preference_id, headers=owner).status_code == 204
    assert client.get(endpoint, headers=team).json()["preferences"] == []
    assert client.delete("/api/food-memory/access/" + access["id"], headers=other).status_code == 204
    assert client.get(endpoint, headers=team).status_code == 200
    assert client.delete("/api/food-memory/access/" + access["id"], headers=owner).status_code == 204
    assert client.get(endpoint, headers=team).status_code == 401


def test_failed_embedding_keeps_existing_preference(context, local_embeddings, monkeypatch):
    client, _ = context
    owner = auth(client)
    assert save(client, owner, "dish", "Paneer", "like").status_code == 200

    def unavailable(_):
        raise HTTPException(503, "Unavailable")

    monkeypatch.setattr(food_memory, "embed", unavailable)
    assert save(client, owner, "dish", "Paneer", "dislike").status_code == 503
    assert client.get("/api/food-memory", headers=owner).json()["preferences"][0]["sentiment"] == "like"


def test_mcp_feedback_and_personalization(context, local_embeddings, monkeypatch):
    client, factory = context
    owner = auth(client)
    monkeypatch.setattr(agent, "SessionLocal", factory)

    class Gateway:
        async def call(self, name, **arguments):
            return result(call_tool(client, name, arguments, owner))["structuredContent"]

    gateway = Gateway()
    reply, _ = asyncio.run(agent.process(gateway, "I like Paneer", {}))
    assert "remember" in reply
    reply, _ = asyncio.run(agent.process(gateway, "I don't like North Indian", {}))
    assert "dislike" in reply
    subject = client.get("/api/profile", headers=owner).json()["id"]
    gateway.food_preferences, gateway.food_matches = agent.load_food_context(subject, "What do I like?")
    assert len(gateway.food_preferences) == 2
    choices = [{"name": "Spicy Paneer Bowl", "cuisine": "North Indian"},
               {"name": "Spicy Paneer Bowl", "cuisine": "South Indian"},
               {"name": "Rice", "cuisine": "South Indian"}]
    ranked, note = agent.personalize_choices(gateway, choices)
    assert ranked == choices[1:]
    assert "Paneer" in note
    reply, _ = asyncio.run(agent.process(gateway, "What are my favorites?", {}))
    assert "Paneer" in reply and "North Indian" in reply
