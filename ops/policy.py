import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PATH = Path(__file__).with_name("playbooks.json")


async def lookup(names):
    params = StdioServerParameters(
        command=sys.executable, args=[str(PATH.with_name("tools.py"))]
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        result = await client.call_tool("investigation_checks", {"categories": names})
        if result.isError:
            raise ValueError("Playbook lookup failed")
        return json.loads(result.content[0].text)


def checks(names):
    data = PATH.read_bytes()
    book = json.loads(data)
    expected = {n: book[n] for n in names}
    key = "ops:checks:" + hashlib.sha256(data + json.dumps(names).encode()).hexdigest()
    url = os.getenv("REDIS_URL")
    cache = None
    if url:
        import redis

        try:
            cache = redis.Redis.from_url(
                url,
                socket_connect_timeout=1,
                socket_timeout=1,
                retry=redis.retry.Retry(redis.backoff.NoBackoff(), 0),
            )
            value = cache.get(key)
            if value and json.loads(value) == expected:
                return expected, "Redis · verified MCP cache"
        except (redis.RedisError, ValueError):
            cache = None
    try:
        actual = asyncio.run(asyncio.wait_for(lookup(names), timeout=30))
        if actual != expected:
            raise ValueError("Unexpected response")
    except (
        OSError,
        ValueError,
        TimeoutError,
        ExceptionGroup,
        IndexError,
        AttributeError,
    ):
        return expected, "Local fallback · MCP unavailable"
    if cache:
        try:
            cache.setex(key, 600, json.dumps(actual))
        except redis.RedisError:
            pass
    return actual, "MCP · stdio"
