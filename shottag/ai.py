"""Cloud AI: the two providers, their prices, the yes that must come before anything is sent (Approval), and how a question
goes out. What is asked is in look.py."""
import base64, json, urllib.request
from dataclasses import dataclass, field

PRICES_CHECKED = "2026-12-06"
# USD per million tokens, from the providers' pricing pages on PRICES_CHECKED:
# ai.google.dev/gemini-api/docs/pricing and platform.claude.com/docs/en/about-claude/pricing
PROVIDERS = {
    "gemini": dict(label="Google Gemini", default="gemini-3.5-flash-lite", models={
        "gemini-3.5-flash-lite": dict(input=0.30, output=2.50),
        "gemini-3.8-flash": dict(input=0.75, output=3.75, from_2027=dict(input=1.50, output=7.50)),
    }),
    "claude": dict(label="Anthropic Claude", default="claude-haiku-5-5", models={
        "claude-haiku-5-5": dict(input=0.10, output=0.50),
        "claude-sonnet-5-5": dict(input=2.00, output=10.00),
        "claude-sonnet-5-6": dict(input=2.00, output=10.00),       # checked 2026-12-25
    }),
}
GEMINI_IMAGE_TOKENS = 560        # media resolution MEDIUM on Gemini 3 models
class NotApproved(RuntimeError):
    pass


def price(provider, model, today=None):
    import datetime as dt
    p = PROVIDERS[provider]["models"][model]
    today = today or dt.date.today()
    if "from_2027" in p and today >= dt.date(2027, 1, 1):
        return p["from_2027"]
    return p


@dataclass
class Approval:
    """Made only by approve(), which the interface calls after the user said yes to an Estimate."""
    estimate: object            # what was agreed to: look.Estimate
    used: set = field(default_factory=set)


def approve(est):
    return Approval(est)


# --- Transports. Each takes (key, model, jpeg bytes) and returns the answer as a dict.

def gemini_json(key, model, jpeg, prompt, schema, max_tokens=None):
    config = {"responseMimeType": "application/json", "responseJsonSchema": schema,
              "mediaResolution": "MEDIA_RESOLUTION_MEDIUM"}
    if max_tokens:
        config["maxOutputTokens"] = max_tokens
    image = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}] if jpeg else []
    body = {
        "contents": [{"parts": image + [{"text": prompt}]}],
        "generationConfig": config,
    }
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.loads(r.read())
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def claude_image(jpeg):
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.standard_b64encode(jpeg).decode()}}


def claude_json(key, model, content, schema, effort, max_tokens, timeout=90):
    """One question, one JSON answer. No sampling or thinking parameter: Sonnet 5.6 refuses them."""
    import anthropic
    client = anthropic.Anthropic(api_key=key, max_retries=2, timeout=timeout)
    resp = client.messages.create(
        model=model, max_tokens=max_tokens,
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": content}])
    if resp.stop_reason == "refusal":
        raise RuntimeError("the model declined")
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"the answer is not complete ({resp.stop_reason})")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))

