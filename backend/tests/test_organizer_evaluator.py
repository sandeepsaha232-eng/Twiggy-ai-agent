"""Regression checks that need neither the organizer files nor provider access."""
import asyncio

import httpx
import pytest

from app import agent, commerce
from app.models import Restaurant, RestaurantSchedule
from evals.run_organizer import ProviderPacing


def test_overnight_restaurant_hours_and_explicit_closure():
    restaurant = Restaurant(is_open=True, schedule=RestaurantSchedule(open_hours="18:00-02:00"))
    assert not commerce.restaurant_is_open(restaurant, "17:59")
    assert commerce.restaurant_is_open(restaurant, "18:00")
    assert commerce.restaurant_is_open(restaurant, "01:59")
    assert not commerce.restaurant_is_open(restaurant, "02:00")
    restaurant.is_open = False
    assert not commerce.restaurant_is_open(restaurant, "19:00")


def test_provider_429_stops_new_requests():
    calls = []

    def provider(request):
        calls.append(request.url)
        return httpx.Response(429)

    async def run():
        gateway = agent.Gateway(None, None)
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
            paced = ProviderPacing(agent.model_completion, 30)
            args = (gateway, client, "https://provider.invalid/chat/completions", "test-key", {})
            with pytest.raises(agent.ModelUnavailable, match="HTTP 429"):
                await paced(*args)
            assert paced.rate_limited
            assert gateway.model_requests == 1
            with pytest.raises(RuntimeError, match="stopped at HTTP 429"):
                await paced(*args)
            assert gateway.model_requests == 1

    asyncio.run(run())
    assert len(calls) == 1
