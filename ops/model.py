"""Optional model advisers. Only aggregate categories and static checks leave the app."""

import json
import os

import httpx


def ask(task, payload):
    key, model = os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_MODEL")
    if not key or not model:
        return None
    try:
        r = httpx.post(
            "https://api.openai.com/v1/responses",
            timeout=25,
            headers={"Authorization": "Bearer " + key},
            json={
                "model": model,
                "store": False,
                "instructions": task + " Return a single JSON object only.",
                "input": json.dumps(payload),
                "text": {"format": {"type": "json_object"}},
                "max_output_tokens": 1200,
            },
        )
        r.raise_for_status()
        response = r.json()
        if response["status"] == "completed":
            for item in response["output"]:
                if item["type"] == "message":
                    for part in item["content"]:
                        if part["type"] == "output_text":
                            data = json.loads(part["text"])
                            if isinstance(data, dict):
                                return data
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        pass
    return None


def choose(options, counts):
    data = ask(
        "As an investigator select a first diagnostic check for each category. Use the exact category names as JSON keys and a zero-based integer index 0 or 1 as each value.",
        {"checks": options, "counts": counts},
    )
    if (
        data
        and set(data) == set(options)
        and all(type(i) is int and i in (0, 1) for i in data.values())
    ):
        return data
    return None


def summarize(counts, priorities):
    data = ask(
        'As a middle-office reporter write a two sentence management draft. Use only these counts and suggest review priorities. Do not invent causes or recommend payments. Return JSON with key "draft".',
        {"categories": counts, "priorities": priorities},
    )
    if (
        data
        and isinstance(data.get("draft"), str)
        and 1 <= len(data["draft"].strip()) <= 800
    ):
        return data["draft"].strip()
    return None
