"""Model catalog for media generation.

Three modalities, three different discovery stories — this module exists to
hide that asymmetry behind one shape.

- **Image** and **video** have dedicated catalog endpoints
  (`/images/models`, `/videos/models`) that advertise, per model, exactly which
  resolutions / aspect ratios / durations that model accepts. We use them.
- **Audio (TTS)** has *no* discovery endpoint. `/api/v1/models` does not list
  the speech models at all — `minimax/speech-2.8-hd`, `hexgrad/kokoro-82m` and
  friends are absent from it — and voices are not exposed by any API. So the
  TTS catalog is a curated table here, and `TTS_MODELS` is the thing you edit
  when OpenRouter ships a new voice model.

The previous implementation read `output_modalities` off the top level of
`/api/v1/models`, where the field does not exist (it lives under
`architecture.output_modalities`). Every bucket came back empty, which is why
no model could be picked anywhere in the UI. Two guards now stand against a
silent repeat: `tests/test_catalog.py` asserts each bucket is non-empty
against a recorded fixture of the real payloads.

The opposite mistake was made later and is also fixed here: `normalize_*` used
to *invent* option lists for a model that advertised none. See the note above
`normalize_image_model` — a dial is offered only where the model claims it, and
only with the values it claims, because the API rejects anything else.
"""
from typing import Any, Dict, List, Optional

#: Shape returned to the frontend for every modality.
Capabilities = Dict[str, List[Dict[str, Any]]]

EMPTY_CAPABILITIES: Capabilities = {"image": [], "video": [], "audio": []}


# ── curated defaults ─────────────────────────────────────────────────────────

#: Models surfaced first in the picker. Everything else stays reachable via
#: search — this list only decides what a user sees before they type. Ordered:
#: the first entry present in the live catalog becomes the default selection.
#: Anything absent from the live catalog is skipped by `default_model_id`,
#: never offered.
#:
#: Re-curated 2026-12-12. Every id is live on /images/models or /videos/models
#: that day. The rule (the user's): a model stays only if it wins on cost,
#: speed or quality, i.e. it sits on the price/Elo frontier of the Artificial
#: Analysis arenas (AA-Image-T2I v2.1, AA-Video-T2V v2.1 with audio) or is the
#: fast tier of a frontier model. Prices are AA's, per 1k images / per minute.
#:
#: Image frontier: GPT Image 2.6 Sunburst (1266, $211, the quality leader),
#: Nano Banana 3 (1212, $34), FLUX 3.1 Image (1186 on its Fast mode, $15),
#: MAI-Image-2.7 Flash (1161, $10) and Muse Image (1126, $10, the cheapest).
#: GPT Image 2.6 Flare stays as Sunburst's speed tier (about 50% faster than
#: 2.5) and Recraft V4.1 Flash V2 as the only vector/design model. Gone, each
#: beaten on price and Elo by a row above: GPT Image 2.5 Sunburst/Flare (by
#: 2.6), Grok Imagine Image 2.0 (1167 at $60), MAI-Image-2.6 and 2.6 Flash
#: (by 2.7 Flash), Nano Banana 2 and 2 Lite (by Nano Banana 3 at the same or
#: lower price), Qwen Image 3 Pro (1091 at $40), Seedream 5 Pro (1102 at $90),
#: and Ming Image 0.1 Design (delisted). MAI-Image-2.7 (1206 at $35) is beaten
#: by Nano Banana 3 (1212 at $34).
#:
#: Video frontier: Wan 3.0 (1170, $12, the quality leader on OpenRouter and the
#: default), Gemini Omni 1.2 Flash (1149, $6.26), Hailuo 3 Max (MiniMax H3,
#: 1162 at 768p, $4.80) and HeyGen Video 1 (1147, $2.40, the cheapest). Wan 3.0
#: Prime stays as the fast tier. Gone: Seedance 2.5 (1150 at $34) and 2.0,
#: FLUX 3 Video (1136 at $14.40), Grok Imagine Video 1.5 (1050 at $15),
#: HappyHorse 1.1 (1046 at $10.80) and Veo 3.1 Fast/Lite (outside the top 30,
#: Google stays through Gemini Omni), each beaten by a row above; Kling 3.0
#: Pro left OpenRouter. FLUX 3.1 Video and HappyWan are new and unranked.
#: Everything not listed here is still reachable through search.
#:
#: Audio: see TTS_MODELS below. Gemini 3.8 Flash TTS stays the default although
#: Qwen-Audio-3.1-TTS Plus ranks higher: it is the top row with a fixed voice
#: list, and OpenRouter refuses a speech call that names no voice.
RECOMMENDED: Dict[str, List[str]] = {
    "image": [
        "openai/gpt-image-2.6-sunburst",
        "google/gemini-nano-banana-3",
        "black-forest-labs/flux-3-1-image",
        "openai/gpt-image-2.6-flare",
        "microsoft/mai-image-2.7-flash",
        "meta/muse-image",
        "recraft/recraft-v4.1-flash-v2",
    ],
    "video": [
        "alibaba/wan-3.0",
        "google/gemini-omni-1.2-flash",
        "minimax/hailuo-3-max",
        "heygen/heygen-video-1",
        "alibaba/wan-3.0-prime",
    ],
    "audio": [
        "google/gemini-3.8-flash-tts",
        "qwen/qwen-audio-3.1-tts-plus",
        "speechify/simba-3.5",
        "hexgrad/kokoro-82m",
    ],
}

#: Curated TTS catalog — see module docstring for why this is hand-maintained.
#: `voices` is provider-specific and unobtainable from the API; an empty list
#: means "this model takes a free-form voice id", which the UI renders as a
#: text field rather than a chip row.
#:
#: Re-curated 2026-12-12. There is still no listing endpoint, but
#: `GET /api/v1/models/<id>/endpoints` answers per id, so every row here was
#: probed that day and answers 200 with modality `text->speech`. Ranked by the
#: Artificial Analysis speech arena (Elo), with price per million characters,
#: and kept only if it wins on price or quality: Qwen-Audio-3.1-TTS Plus 1355
#: at ~$19 (the quality leader on OpenRouter), Speechify Simba 3.5 1296 at
#: ~$6.58 (better *and* cheaper than every Gemini tier), Gemini 3.8 Flash TTS
#: 1286 at ~$16 (kept as Google's row and the default, see RECOMMENDED), Kokoro
#: 1064 at $0.62 (by far the cheapest). Gone: Qwen-Audio-3.0-TTS Plus (1266,
#: superseded by 3.1 at the same price), Gemini 3.8 Flash-Lite TTS (1269 at
#: $11, beaten by Simba), Grok Voice (1134 at $15) and MAI-Voice-2 Flash (not
#: in the top 30). Eleven v4 Turbo (1346 at $40) is on OpenRouter but Qwen 3.1
#: beats it on both. A retired id still answers upstream, so a saved
#: `UserProfile.tts_model` naming one keeps working. No row declares
#: `supports_instructions` -- only the OpenAI speech models took that field.
TTS_MODELS: List[Dict[str, Any]] = [
    {
        "id": "google/gemini-3.8-flash-tts",
        "name": "Google: Gemini 3.8 Flash TTS",
        "description": "Expressive, multi-speaker capable, with a fixed voice list (the default).",
        "voices": ["Puck", "Charon", "Kore", "Fenrir", "Aoede"],
        "supports_speed": False,
    },
    {
        "id": "qwen/qwen-audio-3.1-tts-plus",
        "name": "Qwen: Qwen-Audio-3.1-TTS Plus",
        "description": "Top-rated voice in the arena; takes style instructions and emotion tags.",
        "voices": [],
        "supports_speed": False,
    },
    {
        "id": "speechify/simba-3.5",
        "name": "Speechify: Simba 3.5",
        "description": "Near the top on quality at under half the price; 48 languages.",
        "voices": [],
        "supports_speed": False,
    },
    {
        "id": "hexgrad/kokoro-82m",
        "name": "hexgrad: Kokoro 82M",
        "description": "Small open-weight TTS — by far the cheapest, for bulk narration.",
        "voices": [],
        "supports_speed": True,
    },
]


# ── helpers ──────────────────────────────────────────────────────────────────

def provider_of(model_id: str) -> str:
    """`black-forest-labs/flux.2-pro` -> `black-forest-labs`.

    The frontend renders this as the secondary line under a model name. It used
    to read `m.provider`, which no serializer ever produced, so the line was
    always blank.
    """
    return (model_id or "").split("/")[0]


def _enum_values(spec: Any) -> List[Any]:
    """Pull the value list out of an `/images/models` parameter spec.

    Specs are typed objects, e.g. `{"type": "enum", "values": ["1K", "2K"]}` or
    `{"type": "range", "min": 1, "max": 4}`. Only enums carry a choice list;
    an absent or non-enum spec yields `[]`, which means *this model exposes no
    such control* and is never to be papered over — see `normalize_image_model`.
    """
    if isinstance(spec, dict) and spec.get("type") == "enum":
        values = spec.get("values")
        if isinstance(values, list):
            return values
    return []


def _range(spec: Any) -> Optional[Dict[str, int]]:
    """`{"type": "range", "min": 1, "max": 4}` -> `{"min": 1, "max": 4}`.

    None when the model does not advertise the parameter at all, which is the
    difference between "you may ask for 1 to 4" and "do not send this key".
    """
    if not isinstance(spec, dict) or spec.get("type") != "range":
        return None
    try:
        return {"min": int(spec.get("min", 0)), "max": int(spec.get("max", 0))}
    except (TypeError, ValueError):
        return None


# ── normalizers ──────────────────────────────────────────────────────────────

# There are deliberately no default option lists here any more.
#
# `_clean` used to substitute `["1K", "2K"]` (and five aspect ratios) whenever a
# model advertised none, so the panel would never render a dead control. The
# cost of that kindness was measured against the live API: a model advertising
# `["2K", "4K"]` answers a request for `1K` with
#
#   400 — resolution "512": not supported. Accepted: 2K, 4K
#
# and a model that advertises no `resolution` at all silently ignores the key,
# so the control moved nothing while looking like it did. Both failures come
# from the same place — offering a dial the model never claimed. An empty list
# now means exactly that, and the UI renders no control for it.
#
# The dials below are the complete set `POST /api/v1/images` and
# `POST /api/v1/videos` accept, as advertised per model by `/images/models` and
# `/videos/models`.


def normalize_image_model(raw: Dict[str, Any]) -> Dict[str, Any]:
    """`/api/v1/images/models` entry -> our capability shape.

    Every key in `supported_parameters` is surfaced, because every one of them
    is a request parameter the user is entitled to set. The union across the
    live catalog is: aspect_ratio, background, input_references, n,
    output_compression, output_format, quality, resolution, seed — and they are
    genuinely per-model (only the OpenAI image models take `quality` and
    `background`; only the vector and FLUX families take `output_format`).
    """
    model_id = raw.get("id") or ""
    params = raw.get("supported_parameters") or {}
    architecture = raw.get("architecture") or {}

    references = _range(params.get("input_references"))
    batch = _range(params.get("n"))
    compression = _range(params.get("output_compression"))

    return {
        "id": model_id,
        "name": raw.get("name") or model_id,
        "provider": provider_of(model_id),
        "description": raw.get("description") or "",
        "resolutions": _enum_values(params.get("resolution")),
        "aspect_ratios": _enum_values(params.get("aspect_ratio")),
        "qualities": _enum_values(params.get("quality")),
        "output_formats": _enum_values(params.get("output_format")),
        "backgrounds": _enum_values(params.get("background")),
        #: {min,max} or None. None means "do not send this key".
        "output_compression": compression,
        "batch": batch,
        # Retained as the flat number the picker already reads; `batch` is the
        # authority, and 0 means the model does not take `n` at all.
        "max_batch": (batch or {}).get("max", 0),
        "max_references": (references or {}).get("max", 0),
        "supports_seed": bool(params.get("seed")),
        "supports_streaming": bool(raw.get("supports_streaming")),
        # Kept for the existing picker badge. Note it is now strictly about
        # whether references may be *sent*, not about input modalities: a model
        # that lists `image` under inputs but advertises no `input_references`
        # range has nowhere to put one.
        "supports_references": (references or {}).get("max", 0) > 0,
        "input_modalities": list(architecture.get("input_modalities") or []),
    }


def normalize_video_model(raw: Dict[str, Any]) -> Dict[str, Any]:
    """`/api/v1/videos/models` entry -> our capability shape.

    The video catalog advertises its dials as plain lists rather than typed
    specs. `supported_sizes` and `supported_frame_images` were being dropped:
    the first is the explicit `WIDTHxHEIGHT` alternative to a resolution tier,
    the second is what makes image-to-video possible at all — a model taking
    `first_frame` can be handed the picture a clip should start from.
    """
    model_id = raw.get("id") or ""
    return {
        "id": model_id,
        "name": raw.get("name") or model_id,
        "provider": provider_of(model_id),
        "description": raw.get("description") or "",
        "resolutions": list(raw.get("supported_resolutions") or []),
        "aspect_ratios": list(raw.get("supported_aspect_ratios") or []),
        "sizes": list(raw.get("supported_sizes") or []),
        "durations": list(raw.get("supported_durations") or []),
        #: `first_frame` / `last_frame` — which ends of the clip may be pinned.
        "frame_slots": list(raw.get("supported_frame_images") or []),
        "supports_audio": bool(raw.get("generate_audio")),
        "supports_seed": bool(raw.get("seed")),
    }


#: What `POST /api/v1/audio/speech` returns. `pcm` is the API default; we ask
#: for `mp3` unless told otherwise, because a `<audio>` element can play it.
AUDIO_RESPONSE_FORMATS = ["mp3", "pcm"]

#: The documented range. The slider used to run 0.25–4.0, which is the OpenAI
#: chat-TTS range, not this endpoint's — anything outside is a provider error.
AUDIO_SPEED_RANGE = {"min": 0.5, "max": 2.0}


def normalize_audio_model(raw: Dict[str, Any]) -> Dict[str, Any]:
    model_id = raw.get("id") or ""
    return {
        "id": model_id,
        "name": raw.get("name") or model_id,
        "provider": provider_of(model_id),
        "description": raw.get("description") or "",
        "voices": list(raw.get("voices") or []),
        "supports_speed": bool(raw.get("supports_speed")),
        "speed_range": dict(AUDIO_SPEED_RANGE) if raw.get("supports_speed") else None,
        "response_formats": list(AUDIO_RESPONSE_FORMATS),
        #: Tone direction ("speak warmly"). An OpenAI-family extra, forwarded
        #: as a provider option — declared per model so the box is not offered
        #: where it would be dropped on the floor.
        "supports_instructions": bool(raw.get("supports_instructions")),
    }


def audio_catalog() -> List[Dict[str, Any]]:
    return [normalize_audio_model(m) for m in TTS_MODELS]


# ── ordering ─────────────────────────────────────────────────────────────────

def sort_by_recommendation(kind: str, models: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Recommended models first (in their curated order), then the rest.

    The rest keep the catalog's own order, which OpenRouter returns newest
    first — so an unlisted brand-new model still surfaces near the top.
    """
    ranking = {model_id: i for i, model_id in enumerate(RECOMMENDED.get(kind, []))}
    return sorted(models, key=lambda m: ranking.get(m["id"], len(ranking)))


def default_model_id(kind: str, models: List[Dict[str, Any]]) -> Optional[str]:
    """First recommended model that actually exists in the live catalog."""
    available = {m["id"] for m in models}
    for model_id in RECOMMENDED.get(kind, []):
        if model_id in available:
            return model_id
    return models[0]["id"] if models else None


def find_model(caps: Capabilities, kind: str, model_id: str) -> Optional[Dict[str, Any]]:
    for model in caps.get(kind) or []:
        if model["id"] == model_id:
            return model
    return None
