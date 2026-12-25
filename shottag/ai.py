"""Where was this photo taken? Asked to Google Gemini (default) or Anthropic Claude, only for
photos you choose, only after you saw the number of photos and the estimated cost and said yes.

What leaves the computer: a copy of the photo at most 768 pixels wide, re-encoded without any
metadata, with every face covered by a grey box first. Names, face fingerprints and the
other metadata never leave."""
import base64, io, json, math, urllib.request
from dataclasses import dataclass, field
from PIL import Image, ImageDraw
from . import faces as F, proposals as P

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
SEND_SIDE = 768
GEMINI_IMAGE_TOKENS = 560        # media resolution MEDIUM on Gemini 3 models
PROMPT_TOKENS = 250
OUTPUT_TOKENS = 400              # the JSON answer plus the model's reasoning, generous
MARGIN = 1.3                     # the estimate is an upper bound

PROMPT = ("Where was this photo taken? Use only what you can see: landmarks, landscape, signs, "
          "architecture, vegetation. Give the most precise place you are confident about, with its "
          "latitude and longitude in decimal degrees. If you cannot tell where it is, set confidence "
          "to \"low\" and latitude and longitude to 0.")
SCHEMA = {
    "type": "object",
    "properties": {
        "place": {"type": "string"},
        "country": {"type": "string"},
        "latitude": {"type": "number"},
        "longitude": {"type": "number"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["place", "country", "latitude", "longitude", "confidence"],
    "additionalProperties": False,
}


class NotApproved(RuntimeError):
    pass


def price(provider, model, today=None):
    import datetime as dt
    p = PROVIDERS[provider]["models"][model]
    today = today or dt.date.today()
    if "from_2027" in p and today >= dt.date(2027, 1, 1):
        return p["from_2027"]
    return p


def sent_size(w, h):
    s = min(1.0, SEND_SIDE / max(w, h)) if w and h else 1.0
    return max(1, int(w * s)), max(1, int(h * s))


def image_tokens(provider, w, h):
    if provider == "gemini":
        return GEMINI_IMAGE_TOKENS
    sw, sh = sent_size(w or SEND_SIDE, h or SEND_SIDE)
    return math.ceil(sw / 28) * math.ceil(sh / 28)


@dataclass
class Estimate:
    provider: str
    model: str
    paths: list
    input_tokens: int
    output_tokens: int
    usd: float


def estimate(items, provider, model):
    """What asking about these photos would cost, at most. Opens no connection."""
    p = price(provider, model)
    tin = sum(image_tokens(provider, i.width, i.height) + PROMPT_TOKENS for i in items)
    tout = OUTPUT_TOKENS * len(items)
    usd = (tin * p["input"] + tout * p["output"]) / 1e6 * MARGIN
    return Estimate(provider, model, [str(i.path) for i in items], int(tin * MARGIN), int(tout * MARGIN), usd)


@dataclass
class Approval:
    """Made only by approve(), which the interface calls after the user said yes to an Estimate."""
    estimate: Estimate
    used: set = field(default_factory=set)


def approve(est):
    return Approval(est)


def prepare(path, face_model):
    """The JPEG bytes that are sent: small, upright, no metadata, faces covered."""
    if face_model is None:
        raise NotApproved("Faces must be covered before a photo is sent; the face model is not available.")
    img = F.load_image(path, SEND_SIDE)
    img.thumbnail((SEND_SIDE, SEND_SIDE))
    dets = face_model.detect(img)
    draw = ImageDraw.Draw(img)
    for box, _s, _k in dets:
        x1, y1, x2, y2 = box
        mx, my = (x2 - x1) * 0.25, (y2 - y1) * 0.3
        draw.rectangle([x1 - mx, y1 - my, x2 + mx, y2 + my], fill=(128, 128, 128))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)          # no exif= argument: no metadata goes out
    return buf.getvalue(), len(dets)


# --- Transports. Each takes (key, model, jpeg bytes) and returns the answer as a dict.

def gemini_json(key, model, jpeg, prompt, schema, max_tokens=None):
    config = {"responseMimeType": "application/json", "responseJsonSchema": schema,
              "mediaResolution": "MEDIA_RESOLUTION_MEDIUM"}
    if max_tokens:
        config["maxOutputTokens"] = max_tokens
    body = {
        "contents": [{"parts": [
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
            {"text": prompt}]}],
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


def gemini_call(key, model, jpeg):
    return gemini_json(key, model, jpeg, PROMPT, SCHEMA)


def claude_call(key, model, jpeg):
    return claude_json(key, model, [claude_image(jpeg), {"type": "text", "text": PROMPT}], SCHEMA, "low", 2000)


TRANSPORTS = {"gemini": gemini_call, "claude": claude_call}


def ask(items, approval, key, face_model, transport=None, progress=None, cancelled=lambda: False):
    """Asks about each approved photo. Returns (proposals, errors {path: message})."""
    if not isinstance(approval, Approval):
        raise NotApproved("No approved estimate: nothing is sent.")
    est = approval.estimate
    allowed = set(est.paths) - approval.used
    if any(str(i.path) not in allowed for i in items):
        raise NotApproved("A photo outside the approved estimate: nothing is sent.")
    call = transport or TRANSPORTS[est.provider]
    label = PROVIDERS[est.provider]["label"]
    props, errors = [], {}
    for n, it in enumerate(items):
        if cancelled():
            break
        approval.used.add(str(it.path))
        try:
            jpeg, _covered = prepare(it.path, face_model)
            a = call(key, est.model, jpeg)
            lat, lon = float(a["latitude"]), float(a["longitude"])
            if a.get("confidence") in ("high", "medium") and (lat, lon) != (0.0, 0.0) and -90 <= lat <= 90 and -180 <= lon <= 180:
                props.append(P.Proposal(str(it.path), P.GPS, [lat, lon], None, "scenery",
                                        dict(ai=label, place=f"{a.get('place', '')}, {a.get('country', '')}".strip(", ")),
                                        group=it.folder))
            else:
                errors[str(it.path)] = "not recognised"
        except Exception as e:
            errors[str(it.path)] = f"{type(e).__name__}: {e}"
        if progress:
            progress(n + 1, len(items))
    return props, errors
