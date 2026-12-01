import os
import json
import hashlib
from typing import Optional
from language_voices import get_language_profile, normalize_lang_code

PRIMARY_REGISTRY_FILE = "novel_entities_registry.json"
FALLBACK_REGISTRY_FILE = "mtl_regex_bible.json"

FALLBACK_BASE_CHARACTERS = {
    "narrator": {
        "display_name": "Narrator",
        "gender": "Neutral",
        "voice": "en-US-ChristopherNeural",
        "pitch": "-2Hz",
        "rate": "+0%",
        "aliases": ["narrator", "exposition", "description"],
    },
    "mc": {
        "display_name": "Protagonist",
        "gender": "Male",
        "line_type": "Dialogue",
        "voice": "en-US-GuyNeural",
        "pitch": "+0Hz",
        "rate": "+6%",
        "aliases": ["host", "mc", "boss"],
    },
    "system": {
        "display_name": "System",
        "gender": "Female",
        "line_type": "System",
        "voice": "en-US-AriaNeural",
        "pitch": "-2Hz",
        "rate": "+0%",
        "aliases": ["system", "prompt", "ding"],
    },
    "mob": {
        "display_name": "Crowd",
        "gender": "Male",
        "line_type": "Dialogue",
        "voice": "en-US-AndrewNeural",
        "pitch": "+2Hz",
        "rate": "+8%",
        "aliases": ["crowd", "people", "mob"],
    },
}


def get_active_master_registry_path(target_language: str = "en") -> str:
    """Resolves the master registry path per language (e.g., novel_entities_registry_hi.json for Hindi)."""
    lang_code = normalize_lang_code(target_language)
    if lang_code != "en":
        stem, ext = os.path.splitext(PRIMARY_REGISTRY_FILE)
        return f"{stem}_{lang_code}{ext or '.json'}"
    if os.path.exists(PRIMARY_REGISTRY_FILE):
        return PRIMARY_REGISTRY_FILE
    if os.path.exists(FALLBACK_REGISTRY_FILE):
        return FALLBACK_REGISTRY_FILE
    return PRIMARY_REGISTRY_FILE


def _map_voice_to_language(
    char_key: str,
    gender: str,
    current_voice: str,
    voice_cfg: dict,
    lang_code: str,
) -> str:
    """Maps a character's voice to the active language profile with a safe fallback (WI-137)."""
    try:
        key_low = char_key.strip().lower()
        if key_low == "narrator" or gender == "Neutral":
            return voice_cfg["narrator_voice"]
        if key_low == "system":
            return voice_cfg["system_voice"]
        if lang_code == "en" and current_voice and not current_voice.lower().startswith(("hi-", "bn-", "en-in-", "gu-", "kn-", "mr-", "ta-", "te-")):
            return current_voice

        pool = voice_cfg["female_voices"] if str(gender).strip().title() == "Female" else voice_cfg["male_voices"]
        if current_voice in pool:
            return current_voice
        h = int(hashlib.md5((key_low or "actor").encode("utf-8")).hexdigest()[:6], 16)
        return pool[h % len(pool)]
    except Exception:
        return voice_cfg.get("narrator_voice", "en-US-ChristopherNeural")


def _apply_language_voices_to_staged(
    staged_data: dict,
    target_language: str = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
    novel_slug: Optional[str] = None,
) -> dict:
    lang_code = normalize_lang_code(target_language)
    voice_cfg = get_language_profile(lang_code, narrator_voice, system_voice)
    staged_data["language"] = lang_code
    if novel_slug:
        staged_data["novel_slug"] = novel_slug

    chars = staged_data.setdefault("characters", {})
    for c_key, c_val in chars.items():
        if not isinstance(c_val, dict):
            continue
        gender = c_val.get("gender", "Male")
        c_val["voice"] = _map_voice_to_language(
            c_key,
            gender,
            str(c_val.get("voice") or ""),
            voice_cfg,
            lang_code,
        )
    return staged_data


def init_session_registry(
    novel_slug: str,
    stage_file: str,
    target_language: str = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
) -> dict:
    """
    Step 1: Reads master registry, extracts the novel's entity block,
    applies target_language voice profiles, and isolates it in stage_file.
    """
    lang_code = normalize_lang_code(target_language)
    master_path = get_active_master_registry_path(lang_code)
    staged_data = {"characters": {}, "vocatives": {}, "language": lang_code}

    if os.path.exists(stage_file):
        try:
            with open(stage_file, "r", encoding="utf-8") as f:
                staged_data = json.load(f)
            stored_slug = staged_data.get("novel_slug")
            if stored_slug and stored_slug != novel_slug:
                staged_data = {"characters": {}, "vocatives": {}, "language": lang_code, "novel_slug": novel_slug}
            staged_data = _apply_language_voices_to_staged(
                staged_data, lang_code, narrator_voice, system_voice, novel_slug=novel_slug
            )
            with open(stage_file, "w", encoding="utf-8") as f:
                json.dump(staged_data, f, indent=2, ensure_ascii=False)
            print(f"[Registry] [✓] Resumed existing session staging ({lang_code}): '{stage_file}'", flush=True)
            return staged_data
        except Exception:
            pass

    seed_master_path = master_path if os.path.exists(master_path) else get_active_master_registry_path("en")
    if os.path.exists(seed_master_path):
        try:
            with open(seed_master_path, "r", encoding="utf-8") as f:
                full_reg = json.load(f)
            if novel_slug in full_reg:
                staged_data = json.loads(json.dumps(full_reg[novel_slug]))
                print(
                    f"[Registry] [✓] Extracted '{novel_slug}' block ({len(staged_data.get('characters', {}))} characters) from '{seed_master_path}'.",
                    flush=True,
                )
        except Exception as e:
            print(f"[Registry Warning] Error reading master registry: {e}", flush=True)

    if not staged_data.get("characters"):
        print(f"[Registry] Seeding initial fallback characters for '{novel_slug}' ({lang_code}).", flush=True)
        staged_data["characters"] = {k: dict(v) for k, v in FALLBACK_BASE_CHARACTERS.items()}

    staged_data = _apply_language_voices_to_staged(
        staged_data, lang_code, narrator_voice, system_voice
    )

    os.makedirs(os.path.dirname(os.path.abspath(stage_file)), exist_ok=True)
    with open(stage_file, "w", encoding="utf-8") as f:
        json.dump(staged_data, f, indent=2, ensure_ascii=False)

    return staged_data


def sync_new_characters_to_staging(
    stage_file: str,
    segments: list,
    mc_aliases: list = None,
    target_language: str = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
):
    """
    Step 2: Analyzes parsed lines for newly identified characters and writes
    them immediately to the session staging file for subsequent chapter continuity.
    """
    if not os.path.exists(stage_file):
        return

    try:
        with open(stage_file, "r", encoding="utf-8") as f:
            staged_data = json.load(f)
    except Exception:
        return

    lang_code = normalize_lang_code(staged_data.get("language") or target_language)
    voice_cfg = get_language_profile(lang_code, narrator_voice, system_voice)
    default_actor_voice = voice_cfg["male_voices"][0]

    chars = staged_data.setdefault("characters", {})
    alias_lookup = {}
    for c_key, c_val in chars.items():
        alias_lookup[c_key.lower()] = c_key
        for alias in c_val.get("aliases", []):
            alias_lookup[alias.lower()] = c_key

    mc_aliases = [a.lower() for a in (mc_aliases or ["mc", "host"])]
    updated = False

    for seg in segments:
        spk = seg.get("speaker", "").strip()
        spk_lower = spk.lower()
        if not spk or spk_lower in ["narrator", "narrator:"] or spk_lower in alias_lookup:
            continue

        gender = seg.get("gender", "Male")
        fallback_v = voice_cfg["female_voices"][0] if str(gender).title() == "Female" else default_actor_voice
        voice = seg.get("voice") or fallback_v
        pitch = seg.get("pitch", "+0Hz")
        rate = seg.get("rate", "+5%")
        line_type = seg.get("line_type", "Dialogue")
        role = "system" if line_type == "System" else ("mc" if spk_lower in mc_aliases else "supporting_character")

        chars[spk_lower] = {
            "display_name": spk,
            "gender": gender,
            "age_category": seg.get("age_category", "young"),
            "role": role,
            "voice": voice,
            "pitch": pitch,
            "rate": rate,
            "aliases": [spk_lower],
        }
        alias_lookup[spk_lower] = spk_lower
        updated = True
        print(f"[Registry Learn] [★] Staged New Character ({lang_code}): '{spk}' | Gender: {gender} | Voice: {voice}", flush=True)

    if updated:
        with open(stage_file, "w", encoding="utf-8") as f:
            json.dump(staged_data, f, indent=2, ensure_ascii=False)


def finalize_and_merge_master_registry(
    novel_slug: str,
    stage_file: str,
    target_language: str = "en",
):
    """
    Step 3: Merges newly discovered characters from session staging back into
    the language-specific master registry (e.g. novel_entities_registry_hi.json).
    """
    lang_code = normalize_lang_code(target_language)
    master_path = get_active_master_registry_path(lang_code)
    if not os.path.exists(stage_file):
        return

    try:
        with open(stage_file, "r", encoding="utf-8") as f:
            staged_data = json.load(f)
    except Exception:
        return

    staged_chars = staged_data.get("characters", {})
    if not staged_chars:
        return

    master_data = {}
    if os.path.exists(master_path):
        try:
            with open(master_path, "r", encoding="utf-8") as f:
                master_data = json.load(f)
        except Exception:
            master_data = {}

    novel_master = master_data.setdefault(novel_slug, {"characters": {}, "vocatives": {}})
    master_chars = novel_master.setdefault("characters", {})

    merged_count = 0
    for c_key, c_val in staged_chars.items():
        if c_key.lower() not in [k.lower() for k in master_chars.keys()]:
            master_chars[c_key] = c_val
            merged_count += 1
            print(f"[Registry Finalize] Merging '{c_key.title()}' ({c_val.get('gender')}) -> '{master_path}'.", flush=True)

    if merged_count > 0:
        try:
            with open(master_path, "w", encoding="utf-8") as f:
                json.dump(master_data, f, indent=2, ensure_ascii=False)
            print(f"[Registry Finalize] [✓] Successfully merged {merged_count} new characters into '{master_path}'!", flush=True)
        except Exception as e:
            print(f"[Registry Finalize Error] Failed writing to '{master_path}': {e}", flush=True)
    else:
        print(f"[Registry Finalize] Master registry '{master_path}' is up to date.", flush=True)