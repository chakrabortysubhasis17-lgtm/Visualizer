import os
import re
import time
import math
import json
import random
import hashlib
import asyncio
import threading
import unicodedata
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple
from fallback_director_utils import run_comprehensive_fallback_director

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from registry_utils import sync_new_characters_to_staging, FALLBACK_BASE_CHARACTERS

# =====================================================================
# OPTIONAL & ADVANCED PERFORMANCE LIBRARIES (Graceful Fallbacks)
# =====================================================================

try:
    import ftfy
    FTFY_AVAILABLE = True
except ImportError:
    FTFY_AVAILABLE = False

try:
    import orjson
    ORJSON_AVAILABLE = True
except ImportError:
    ORJSON_AVAILABLE = False

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    types = None
    GENAI_AVAILABLE = False

try:
    import diskcache
    CACHE_DIR = os.path.join(os.getcwd(), ".pipeline_cache")
    _disk_cache = diskcache.Cache(CACHE_DIR)
except Exception:
    _disk_cache = None

try:
    from rapidfuzz import process, fuzz
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False

try:
    import aiofiles
    AIOFILES_AVAILABLE = True
except ImportError:
    AIOFILES_AVAILABLE = False


# At top of text_director_utils.py alongside your other optional imports:
try:
    from curl_cffi import requests as cffi_requests
    CURL_CFFI_AVAILABLE = True
except ImportError:
    cffi_requests = None
    CURL_CFFI_AVAILABLE = False

# =====================================================================
# CONSTANTS, PATTERNS & REGEX RULES
# =====================================================================

CONTAINER_SELECTORS = [
    ("div", {"id": "chr-content"}),
    ("div", {"id": "chapter-content"}),
    ("div", {"class": re.compile(r"(chapter-content|entry-content|epcontent|reading-content)", re.I)}),
    ("div", {"class": "txt"}),
    ("div", {"class": "m-read"}),
    ("div", {"id": "arrticle"}),
    ("article", {}),
]

# Clean UTF-8 brackets and standard regex '|' alternates
RE_SYSTEM = re.compile(
    r"(?:\[|【|〖|『|《|［|\{)(?:Ding!|System|Notice|Warning|Announcement|Prompt|Quest|Stat|Skill|Level|Lv\.|Inventory|Reward).*?(?:\]|】|〗|』|》|］|\})",
    re.I
)
RE_SCENE_DIVIDER = re.compile(r"^(\s*[*~=_#-]\s*){3,}$", re.MULTILINE)

WATERMARK_PATTERNS = [
    re.compile(r"(?:free\s*web\s*novel|freewebnovel)\s*\.?\s*c[o0]m", re.I),
    re.compile(r"^(?:translator|editor|proofreader|tl)\s*:\s*.*$", re.I | re.MULTILINE),
    re.compile(r"Translation\s+Nation", re.I),
    re.compile(r"oceanofpdf(?:\.com)?", re.I),
    re.compile(r"(?:mtl-?\s*novel|mtlnovel)\s*\.?\s*c[o0]m", re.I),
    re.compile(r"(?:novelbin|novelfull|ranobes)\s*\.?\s*c[o0]m", re.I),
    re.compile(r"\(End of this chapter\)", re.I),
    re.compile(r"Please visit [a-zA-Z0-9.-]+\s*.*", re.I),
    re.compile(r"Read latest chapters at\s+.*", re.I),
    re.compile(r"Check out our latest novel.*", re.I),
    re.compile(r"\[TL Note:.*?\]", re.I),
    re.compile(r"https?://\S+", re.I),
    re.compile(r"【?\s*Brain Storage\s*】?", re.I),
    re.compile(r"【?\s*Please come in, dear readers\.?\s*】?", re.I),
    re.compile(r"Click here:.*?\((?:Visual scene|illustration).*?\)", re.I),
    re.compile(r"(?:Hey\s+everyone\s+)?don'?t\s+forget\s+to\s+vote\s+and\s+support.*", re.I),
    re.compile(r"A\s+curious\s+detour\s*:\s*this\s+page\s+has\s+no\s+author\s+approval.*", re.I),
    re.compile(r"stolen\s+content\s+alert\s*:\s*this\s+content\s+belongs\s+on\s+royal\s*road.*", re.I),
    re.compile(r"taken\s+without\s+authorization\s*:\s*report\s+this\s+if\s+seen\s+on\s+amazon.*", re.I),
    re.compile(r"Check\s+out\s+the\s+mass\s+release\s+goals.*", re.I),
    re.compile(r"Add\s+to\s+library\s+and\s+give\s+your\s+thoughts.*", re.I),
    re.compile(r"[\U0001D400-\U0001D7FF]+", re.UNICODE),
    re.compile(r"If you(?:'re)? enjoying my story.*?(?:where to find me|support me|Patreon|Abin\s*Kydd).*", re.I | re.DOTALL),
    re.compile(r"(?:Support me here:\s*)?\(?Patreon\)?\s*,?\s*Abin\s*Kydd.*", re.I),
    re.compile(r"^-\s*Abin\s*Kydd.*$", re.I | re.MULTILINE),
    re.compile(r"Every bit of (?:support|encouragement) means (?:the world|a lot).*", re.I),
    re.compile(r"(?i)\bif\s+you\s+enjoy\s+my\s+work\s+and\s+would\s+like\s+to\s+support\s+me\b.*", re.I),
    re.compile(r"(?i)\b(?:special\s+)?hugs\s+(?:as\s+always\s+)?to\s+the\s+people\s+who\s+gave\s+extra\s+support\b.*", re.I),
    re.compile(r"(?i)\b(?:top\s+)?golden\s+gifters?\b.*", re.I),
    re.compile(r"(?i)\bthe\s+\w+\s+story\s+will\s+be\s+published\b.*", re.I),
    re.compile(r"(?i)\bhere(?:'s|\s+is)\s+a\s+sneak\s+peek\s+of\s+the\s+next\s+books?\b.*", re.I),
    re.compile(r"(?i)^\s*end\s+of\s+book\s+(?:one|two|three|\d+)\b.*", re.I | re.MULTILINE),
    re.compile(
        r"^\s*(?:Author\s*Note\s*:|Patreon[- ]members\s*:|Dun\s+forget\s+to\s+check\s+out\s+my\s+Pat\*?reon|Thank\s+you\s+for\s+reading!\s*[\r\n]+\s*Don'?t\s+forget\s+to\s+click).*",
        re.I | re.MULTILINE | re.DOTALL,
    ),
    re.compile(
        r"^\s*(?:My\s+(?:Pat\*?reon[- ]page|ko-fi\s+page|Discord)\s*:|\(erase\s+the\s+\*\)).*$",
        re.I | re.MULTILINE,
    ),
]

# In-line screenplay prefix stripping (e.g. '[Harry]:', '[Protagonist]:', '[Arthur]:')
RE_INLINE_SPEAKER_PREFIX = re.compile(r'\[[A-Za-z0-9_\s\.\'-]+\]:\s*')

# Stat/Interface unparsed question mark normalization
RE_QUESTION_MARK_RUNS = re.compile(r'\?{2,}')

# Onomatopoeia to audio SFX mapping dictionary
ONOMATOPOEIA_MAP = {
    "boom": "explosion",
    "fwoom": "whoosh",
    "bwhoom": "explosion",
    "bwhooooom": "explosion",
    "crack": "impact",
    "craaaack": "impact",
    "clang": "impact",
    "shatter": "glass_break",
    "thunk": "thud",
    "crunch": "impact",
    "pierce": "blade",
    "dong": "bells",
    "pop": "impact",
    "thud": "thud",
}
RE_STANDALONE_ONOMATOPOEIA = re.compile(
    r'^(?:(?:boom|fwoom(?:[\s—-]+fwoom)*|bwho+m|cr+ack|cl+ang|shatter|thunk|crunch|pierce|dong|pop|t-t)[!?.—\s]*)+$',
    re.I
)

FULLWIDTH_TO_ASCII = str.maketrans({
    '“': '"', '”': '"', '‘': "'", '’': "'",
    '「': '"', '」': '"',
    '，': ', ', '。': '. ', '！': '! ', '？': '? ',
    '：': ': ', '；': '; ', '（': '(', '）': ')'
})
RE_ALPHANUM = re.compile(r'[^\W_]', re.UNICODE)

# SFX additions: only these exact keys may be emitted or staged.
SFX_KEYS = frozenset({
    # Physical movement & transport
    "footsteps", "run", "tiptoe", "horseandcart", "steps_indoor", "patter", "heavy_steps", "car", "screech",
    # Environmental & atmosphere
    "creak", "crackle", "thunder", "drip", "wind", "forest", "ocean", "crickets", "rain",
    # Magic, portals & energy
    "hum", "whoosh", "teleport",
    # Combat, martial, firearm & bodily impact
    "impact", "thud", "blade", "armor", "slash", "monster", "wardrum", "pain", "gunshot", "explosion", "snarl",
    # LitRPG, item & system events
    "chime", "levelup", "interface", "swish", "quest", "alert",
    "achievement", "reward", "loot", "coin", "chest", "equip",
    # Character reactions & everyday actions
    "heartbeat", "gasp", "knock", "rustle", "splash", "squeak", "sigh", "slam", "clock", "glass_break", "paper",
    # Biological breath additions
    "short_breath_male", "short_breath_female",
    # Social, culinary & crowd dynamics
    "market", "cheer", "disappointed", "dishes", "eating", "cooking",
    # Romance & intimacy
    "heartwarm", "intimate",
    # Supernatural, occult & sacred
    "whisper", "haunt", "howl", "bells", "gong", "crow", "bark", "steam_engine",
})


def normalize_sfx_key(value: Any) -> str:
    """Return an allowed lowercase SFX key, or an empty string."""
    if not isinstance(value, str):
        return ""
    key = value.strip().lower()
    return key if key in SFX_KEYS else ""


# Permitted 9 ambient BGM moods plus strict neutral default
BGM_MOODS = frozenset({
    "combat", "tension", "sorrow", "wonder", "warmth",
    "intrigue", "triumph", "dread", "playful",
    "no_mood"
})


def normalize_bgm_mood(value: Any) -> str:
    """Return an allowed lowercase BGM mood key, strictly defaulting to 'no_mood'."""
    if not isinstance(value, str):
        return "no_mood"
    key = value.strip().lower()
    return key if key in BGM_MOODS else "no_mood"


# Master 21-Tier Solfège Pitch Matrix across 3 Octaves
PITCH_TIERS = frozenset({
    # Octave 1: Sub-Bass & Heavy Chest Floor
    "abyssal_floor", "grave_somber", "grim_rumble", "menacing_growl", "subdued_mournful", "intimate_whisper", "authoritative_low",
    # Octave 2: Natural Speaking Core
    "narrator_anchor", "thoughtful_drawl", "conversational_mid", "engaged_alert", "neutral_statement", "buoyant_lift", "inquisitive_tilt",
    # Octave 3: Upper Midrange, Head Voice & Strained Peaks
    "lung_reset_entry", "tense_strained", "urgent_command", "alarmed_spike", "defiant_shout", "frantic_screech", "hysterical_peak"
})

def normalize_pitch_tier(value: Any, line_type: str = "Narration") -> str:
    """Return an allowed pitch tier key, defaulting sensibly by line type."""
    if isinstance(value, str):
        clean = value.strip().lower()
        if clean in PITCH_TIERS:
            return clean
    return "narrator_anchor" if line_type == "Narration" else "conversational_mid"

# Pre-compiled citation and normalization patterns
RE_CITATION = re.compile(r'\[\s*\d+\s*\]')
RE_CLEAN_SPACES_PUNCT = re.compile(r'\s+([,.;:!?])')
RE_MULTI_SPACES = re.compile(r'[ \t]{2,}')


def clean_page_citations(text: str) -> str:
    """Strips footnote brackets like [1], [2] and repairs spacing around punctuation."""
    # 1. Remove bracketed numeric citations [1], [ 12 ], etc.
    text = RE_CITATION.sub('', text)
    # 2. Fix spaces pulled in front of punctuation: "Westchester . The" -> "Westchester. The"
    text = RE_CLEAN_SPACES_PUNCT.sub(r'\1', text)
    # 3. Collapse duplicate spaces
    text = RE_MULTI_SPACES.sub(' ', text)
    return text.strip()


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://freewebnovel.com/",
}


# =====================================================================
# DATA MODELS
# =====================================================================

class SpeechSegment(BaseModel):
    line_id: str = Field(description="Sequential identifier, e.g. '0001', '0002'")
    speaker_role: str = Field(description="Speaker name, character alias, or 'Narrator'")
    gender: str = Field(description="Strictly: 'Male', 'Female', or 'Neutral'")
    age_category: str = Field(default="young", description="Strictly: 'toddler', 'young', 'teen', 'middle-aged', 'elder', or 'n/a'")
    emotion: str = Field(default="neutral", description="Dominant emotion: e.g. 'angry', 'fearful', 'sarcastic', 'neutral', 'excited', 'solemn'")
    line_type: str = Field(description="'Dialogue', 'Narration', or 'System'")
    edge_tts_voice: str = Field(description="Edge TTS neural voice")
    display_text: str = Field(default="", description="Verbatim literary text for display/subtitles (.srt) with proper spelling")
    tts_text: str = Field(default="", description="Phonetically respelled and sanitized text for TTS vocal execution")
    text: str = Field(default="", description="Fallback single text field for backward compatibility")
    pitch_tier: str = Field(
        default="narrator_anchor",
        description="One of 21 semantic Solfège tiers: 'abyssal_floor', 'grave_somber', 'grim_rumble', 'menacing_growl', 'subdued_mournful', 'intimate_whisper', 'authoritative_low', 'narrator_anchor', 'thoughtful_drawl', 'conversational_mid', 'engaged_alert', 'neutral_statement', 'buoyant_lift', 'inquisitive_tilt', 'lung_reset_entry', 'tense_strained', 'urgent_command', 'alarmed_spike', 'defiant_shout', 'frantic_screech', 'hysterical_peak'"
    )
    lung_reset: bool = Field(
        default=False, 
        description="True ONLY on the opening sentence of fresh paragraphs/scenes for Narrator lines"
    )
    pause_duration: float = Field(default=0.0, description="Pause buffer duration in seconds")
    rate: str = Field(default="+0%", description="Dynamic rate clamp (-4% for dialogue, +0% for narration)")
    sfx: str = Field(default="", description="One permitted SFX key or an empty string")
    bgm_mood: str = Field(
        default="no_mood", 
        description="Strictly one of: 'combat', 'tension', 'sorrow', 'wonder', 'warmth', 'intrigue', 'triumph', 'dread', 'playful', 'no_mood'"
    )


class ChapterNarrationManifest(BaseModel):
    chapter_title: str = Field(description="Clean title of the chapter")
    segments: list[SpeechSegment] = Field(description="Chronologically ordered speech segments")


# =====================================================================
# DISKCACHE & SANITIZATION HELPERS
# =====================================================================

def make_cache_key(prefix: str, content: str) -> str:
    content_hash = hashlib.md5(content.encode("utf-8", errors="ignore")).hexdigest()
    return f"{prefix}:{content_hash}"


def cache_get(key: str) -> Optional[Any]:
    if _disk_cache is None:
        return None
    try:
        return _disk_cache.get(key)
    except Exception:
        return None


def cache_set(key: str, value: Any, expire_seconds: Optional[int] = 86400 * 7):
    if _disk_cache is None:
        return
    try:
        _disk_cache.set(key, value, expire=expire_seconds)
    except Exception:
        pass


try:
    from deep_translator import GoogleTranslator
    DEEP_TRANSLATOR_AVAILABLE = True
except ImportError:
    GoogleTranslator = None
    DEEP_TRANSLATOR_AVAILABLE = False

from language_voices import get_language_profile, normalize_lang_code


import random
import threading

_GTRANS_LOCK = threading.Lock()
_GTRANS_LAST_CALL = 0.0

_GTRANS_ENDPOINTS = [
    ("https://translate.googleapis.com/translate_a/single", {"client": "gtx", "dt": "t"}),
    ("https://clients5.google.com/translate_a/t", {"client": "dict-chrome-ex"}),
]


def _call_google_translate_direct(chunk: str, target_lang: str, source_lang: str = "auto") -> str:
    """
    Calls Google's public keyless translation endpoints directly over HTTPS using httpx.
    Rotates between translate.googleapis.com (client=gtx) and clients5.google.com on 429.
    """
    global _GTRANS_LAST_CALL
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
    }

    last_err = None
    for attempt in range(1, 3):
        base_url, extra_params = _GTRANS_ENDPOINTS[(attempt - 1) % len(_GTRANS_ENDPOINTS)]
        params = {
            **extra_params,
            "sl": source_lang,
            "tl": target_lang,
            "q": chunk,
        }
        with _GTRANS_LOCK:
            elapsed = time.monotonic() - _GTRANS_LAST_CALL
            if elapsed < 0.85:
                time.sleep(0.85 - elapsed + random.uniform(0.05, 0.20))
            try:
                resp = httpx.post(base_url, data=params, headers=headers, timeout=12.0)
                _GTRANS_LAST_CALL = time.monotonic()

                if resp.status_code == 429:
                    raise RuntimeError("HTTP 429 Too Many Requests")
                resp.raise_for_status()

                data = resp.json()
                # Format 1 (translate_a/single): [[["translated", "orig", ...], ...], ...]
                if isinstance(data, list) and data and isinstance(data[0], list):
                    pieces = [seg[0] for seg in data[0] if isinstance(seg, list) and seg and seg[0]]
                    if pieces:
                        return "".join(pieces)
                # Format 2 (clients5 translate_a/t): ["translated"] or [["translated", "en"]]
                if isinstance(data, list) and data:
                    if isinstance(data[0], str):
                        return data[0]
                    if isinstance(data[0], list) and data[0] and isinstance(data[0][0], str):
                        return data[0][0]
            except Exception as exc:
                _GTRANS_LAST_CALL = time.monotonic()
                last_err = exc

        time.sleep(0.25 * attempt)

    # Fail-safe fallback 1: GoogleTranslator via deep_translator after brief cooldown
    if DEEP_TRANSLATOR_AVAILABLE and GoogleTranslator is not None:
        try:
            time.sleep(1.5)
            gt_text = GoogleTranslator(source=source_lang, target=target_lang).translate(chunk)
            if isinstance(gt_text, str) and gt_text.strip() and gt_text.strip() != chunk.strip():
                return gt_text.strip()
        except Exception:
            pass

    # Fail-safe fallback 2: MyMemoryTranslator split into <=450-char sentences so no segment stays in English
    try:
        from deep_translator import MyMemoryTranslator
        src_mm = "en-US" if source_lang in ("auto", "en") else source_lang
        tgt_mm = "hi-IN" if target_lang == "hi" else target_lang
        mm_translator = MyMemoryTranslator(source=src_mm, target=tgt_mm)
        sub_sents = re.split(r'(?<=[.!?])\s+', chunk.strip())
        mm_parts = []
        for sub_s in sub_sents:
            if not sub_s.strip():
                continue
            tr_s = mm_translator.translate(sub_s[:450])
            mm_parts.append(tr_s.strip() if isinstance(tr_s, str) and tr_s.strip() else sub_s)
        joined_mm = " ".join(mm_parts).strip()
        if joined_mm and joined_mm != chunk.strip():
            return joined_mm
    except Exception:
        pass

    # Fail-safe fallback 2: Offline argostranslate if installed locally (WI-19, WI-137)
    try:
        import argostranslate.translate as _argos_tr
        src_a = "en" if source_lang == "auto" else source_lang
        ar_text = _argos_tr.translate(chunk, src_a, target_lang)
        if isinstance(ar_text, str) and ar_text.strip():
            return ar_text.strip()
    except Exception:
        pass

    raise RuntimeError(f"Direct Google Translate failed after retries: {last_err}")

HINDI_BOLCHAL_LEXICON_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "hindi_bolchal_lexicon.json",
)

_BOLCHAL_UNIFIED_REGEX: Optional[re.Pattern] = None
_BOLCHAL_LITERAL_MAP: Dict[str, str] = {}
_BOLCHAL_REGEX_LIST: List[Tuple[re.Pattern, str]] = []

# Matches any Latin/digit word char OR any Devanagari consonant, vowel, matra, or nukta
_HI_WORD_CHAR = r"[\w\u0900-\u097F]"


def _wrap_hindi_word_boundaries(pattern: str) -> str:
    p = pattern.strip()
    if not p:
        return p
    if not p.startswith(("(?<!", "^", r"\b")):
        p = rf"(?<!{_HI_WORD_CHAR})" + p
    if not p.endswith(("?!)", "$", r"\b")):
        p = p + rf"(?!{_HI_WORD_CHAR})"
    return p


def _init_bolchal_hindi_engine() -> None:
    global _BOLCHAL_UNIFIED_REGEX, _BOLCHAL_LITERAL_MAP, _BOLCHAL_REGEX_LIST
    if _BOLCHAL_UNIFIED_REGEX is not None or _BOLCHAL_REGEX_LIST:
        return

    raw_rules: List[Tuple[str, str]] = []
    if os.path.isfile(HINDI_BOLCHAL_LEXICON_PATH):
        try:
            with open(HINDI_BOLCHAL_LEXICON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, str):
                        raw_rules.append((k, v))
                    elif isinstance(v, dict):
                        for sub_k, sub_v in v.items():
                            if isinstance(sub_v, str):
                                raw_rules.append((sub_k, sub_v))
        except Exception as exc:
            print(f"[Bolchal Lexicon Warning] Failed loading '{HINDI_BOLCHAL_LEXICON_PATH}': {exc}", flush=True)

    # Sort longest patterns first so multi-word phrases always take priority over single words
    raw_rules.sort(key=lambda pair: len(pair[0]), reverse=True)

    literal_map: Dict[str, str] = {}
    literal_alternates: List[str] = []
    regex_rules: List[Tuple[re.Pattern, str]] = []

    for pat, repl in raw_rules:
        pat_clean = pat.strip()
        repl_clean = repl.strip()
        if not pat_clean or pat_clean == repl_clean:
            continue

        # Pure literal words/phrases (no regex syntax) -> single-pass master regex
        if not re.search(r"[\\^$.|?*+()\[\]{}]", pat_clean):
            if pat_clean not in literal_map:
                literal_map[pat_clean] = repl_clean
                literal_alternates.append(re.escape(pat_clean))
        else:
            # Multi-word \s+ patterns -> single-pass regex with strict Devanagari boundaries
            try:
                regex_rules.append((re.compile(_wrap_hindi_word_boundaries(pat_clean)), repl_clean))
            except re.error as rx_err:
                print(f"[Bolchal Lexicon Warning] Invalid regex '{pat_clean}': {rx_err}", flush=True)

    _BOLCHAL_LITERAL_MAP = literal_map
    _BOLCHAL_REGEX_LIST = regex_rules
    if literal_alternates:
        _BOLCHAL_UNIFIED_REGEX = re.compile(
            rf"(?<!{_HI_WORD_CHAR})(?:" + "|".join(literal_alternates) + rf")(?!{_HI_WORD_CHAR})"
        )


def apply_local_hindi_style(text: str, genre_hint: str = "") -> str:
    """
    Single-pass Bolchal Hindi converter with strict Devanagari character+matra boundaries,
    genre-aware tone filtering, and fail-safe pass-through.
    """
    if not text:
        return text
    try:
        _init_bolchal_hindi_engine()
    except Exception:
        return text

    out = text
    # 1. Multi-word phrase patterns (e.g., "प्रतीक्षा कर रहे हैं")
    for pat, repl in _BOLCHAL_REGEX_LIST:
        out = pat.sub(repl, out)

    # 2. Single-pass atomic word replacement (never re-scans already replaced text)
    if _BOLCHAL_UNIFIED_REGEX is not None:
        out = _BOLCHAL_UNIFIED_REGEX.sub(
            lambda m: _BOLCHAL_LITERAL_MAP.get(m.group(0), m.group(0)),
            out,
        )

    # 3. Fix common literal English-to-Hindi calques, homographs & awkward phrasing with fail-safe guard (WI-35, WI-59, WI-60, WI-137)
    try:
        calque_fixes = [
            (re.compile(r"खून\s+के\s+पूल"), "खून से लथपथ ज़मीन"),
            (re.compile(r"इस्तीफा\s+देकर\s+मौत"), "हार मानकर मौत"),
            (re.compile(r"निकला\s+तंबू\s+था"), "निकले टेंटेकल थे"),
            (re.compile(r"कानों\s+को\s+फ़र्क़\s+रही\s+थीं"), "कानों को चीर रही थीं"),
            (re.compile(r"18\s*साल\s+की\s+वर्जिन\s+कॉलेज\s+स्टूडेंट"), "18 साल का वर्जिन कॉलेज स्टूडेंट"),
            (re.compile(r"डायमेंशन\s+की\s+जेब"), "पॉकेट डायमेंशन"),
            (re.compile(r"छिपा\s+हुआ\s+दुआ"), "छिपा हुआ वरदान"),
            (re.compile(r"पीठ\s+में\s+ठंडापन\s+जोड़ा"), "पीछे से ठंडे लहजे में जोड़ा"),
            (re.compile(r"खेल\s+के\s+साथ\s+लौटने\s+के\s+बजाय"), "शिकार के साथ लौटने के बजाय"),
            (re.compile(r"\bरिएक्शन\s+दे\s+सकते\b"), "जवाब दे सकते"),
            (re.compile(r"\bडिसिप्लिन्ड\b"), "समझा दूँगा"),
        ]
        for c_pat, c_repl in calque_fixes:
            out = c_pat.sub(c_repl, out)

        if genre_hint == "historical_pastoral":
            out = re.sub(r"\bविद्वान\b", "पढ़ा-लिखा", out)
            out = re.sub(r"\bरिएक्शन\b", "प्रतिक्रिया", out)
            out = re.sub(r"\bसरनेम\b", "उपनाम", out)
        elif genre_hint == "modern_litrpg":
            out = re.sub(r"\bपुनर्जन्म\b", "रीबर्थ", out)

        out = re.sub(r"\s+है\s+ना\s*\?", r", है ना?", out)
        out = re.sub(r"\s+समझे\s*\?", r", समझे?", out)
        out = re.sub(
            rf"(?<!{_HI_WORD_CHAR})([^\s।.!?,]+\s+के\s+[^\s।.!?,]+\s+के)\s+([^\s।.!?,]+\s+के)(?!{_HI_WORD_CHAR})",
            r"\1, \2",
            out,
        )
        out = re.sub(
            rf"(?<!{_HI_WORD_CHAR})(धीरे|अलग|बड़ी|छोटी|एक|पल|कदम)\s+\1(?!{_HI_WORD_CHAR})",
            r"\1-\1",
            out,
        )
    except Exception:
        return text

    return out


BENGALI_BOLCHAL_LEXICON_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "bengali_bolchal_lexicon.json",
)
_BN_BOLCHAL_UNIFIED_REGEX: Optional[re.Pattern] = None
_BN_BOLCHAL_LITERAL_MAP: Dict[str, str] = {}
_BN_BOLCHAL_REGEX_LIST: List[Tuple[re.Pattern, str]] = []
_BN_WORD_CHAR = r"[\w\u0980-\u09FF]"


def _init_bolchal_bengali_engine() -> None:
    global _BN_BOLCHAL_UNIFIED_REGEX, _BN_BOLCHAL_LITERAL_MAP, _BN_BOLCHAL_REGEX_LIST
    if _BN_BOLCHAL_UNIFIED_REGEX is not None or _BN_BOLCHAL_REGEX_LIST:
        return

    raw_rules: List[Tuple[str, str]] = []
    if os.path.isfile(BENGALI_BOLCHAL_LEXICON_PATH):
        try:
            with open(BENGALI_BOLCHAL_LEXICON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for _, v in data.items():
                    if isinstance(v, str):
                        raw_rules.append((_, v))
                    elif isinstance(v, dict):
                        for sub_k, sub_v in v.items():
                            if isinstance(sub_v, str):
                                raw_rules.append((sub_k, sub_v))
        except Exception as exc:
            print(f"[Bengali Bolchal Warning] Failed loading '{BENGALI_BOLCHAL_LEXICON_PATH}': {exc}", flush=True)

    raw_rules.sort(key=lambda pair: len(pair[0]), reverse=True)
    literal_map: Dict[str, str] = {}
    literal_alternates: List[str] = []
    regex_rules: List[Tuple[re.Pattern, str]] = []

    for pat, repl in raw_rules:
        pat_clean = pat.strip()
        repl_clean = repl.strip()
        if not pat_clean or pat_clean == repl_clean:
            continue
        if not re.search(r"[\\^$.|?*+()\[\]{}]", pat_clean):
            if pat_clean not in literal_map:
                literal_map[pat_clean] = repl_clean
                literal_alternates.append(re.escape(pat_clean))
        else:
            try:
                wrapped = rf"(?<!{_BN_WORD_CHAR}){pat_clean}(?!{_BN_WORD_CHAR})"
                regex_rules.append((re.compile(wrapped), repl_clean))
            except re.error:
                pass

    _BN_BOLCHAL_LITERAL_MAP = literal_map
    _BN_BOLCHAL_REGEX_LIST = regex_rules
    if literal_alternates:
        _BN_BOLCHAL_UNIFIED_REGEX = re.compile(
            rf"(?<!{_BN_WORD_CHAR})(?:" + "|".join(literal_alternates) + rf")(?!{_BN_WORD_CHAR})"
        )


def apply_local_bengali_style(text: str, genre_hint: str = "") -> str:
    """Single-pass Bolchal Bengali converter with Bengali Unicode boundaries."""
    if not text:
        return text
    try:
        _init_bolchal_bengali_engine()
    except Exception:
        return text

    out = text
    for pat, repl in _BN_BOLCHAL_REGEX_LIST:
        out = pat.sub(repl, out)
    if _BN_BOLCHAL_UNIFIED_REGEX is not None:
        out = _BN_BOLCHAL_UNIFIED_REGEX.sub(
            lambda m: _BN_BOLCHAL_LITERAL_MAP.get(m.group(0), m.group(0)),
            out,
        )
    # Normalize Bengali currency danda (\u09F7 '৷') to standard danda (\u0964 '।')
    out = out.replace("\u09F7", "।")

    # Repair Google Translate proper-noun, idiom & homograph calques across genres
    bn_calque_fixes = [
        (r"(?:[A-Za-z\u0980-\u09FF]+-)?সিকিং\s+সেক্ট", "দাও-সিকিং সেক্ট"),
        (r"ম্যাজ(?:\s+নেটওয়ার্ক|\s+অ্যাপার্টমেন্ট|াজ\s+ব্যবসায়িক|\s+ব্যবসায়ী|\s+ট্রেজারার)?\s+ট্রেজার", "ম্যাজিক্যাল ট্রেজার"),
        (r"নজর\s+চার্ম\s+করে", "দৃষ্টি আকর্ষণ করে"),
        (r"ভুল\s+টার্গেট\s+করলেন", "ভুল লক্ষ্য করলেন"),
        (r"প্যাটার্ন\s+টার্গেট\s+করেছেন", "প্যাটার্ন লক্ষ্য করেছেন"),
        (r"চাঁদ\s+ক্যালেন্ডার", "চন্দ্র ক্যালেন্ডার"),
        (r"বুড়ো\s+কুড়াল", "পুরনো কুড়াল"),
        (r"সে\s+টাকায়\s+ঠিক\s+আছে", "সে একদম ঠিক ধরেছে"),
        (r"যখন\s+আমি\s+এসেছিলাম\s+তখন", "যখন আমার হুঁশ ফিরল তখন"),
        (r"ফ্রেমেউসের", "ফাঁসানোর"),
        (r"ভাগ্যের\s+কাছে\s+নিজেকে\s+পদত্যাগ\s+করেছিলেন", "ভাগ্যের ওপর সব ছেড়ে দিয়েছিল"),
        (r"তার\s+উপর\s+ভোর", "সে আসল ব্যাপারটা বুঝতে পারল"),
        (r"তিনটি\s+পরিসংখ্যান\s+হাজির", "তিনটি মূর্তি হাজির হলো"),
        (r"অন্ত্রের\s+অনুভূতি", "মনের ভেতরের অনুভূতি"),
        (r"বিড়াল\s+আর\s+কুকুরদের\s+বৃষ্টি", "মুষলধারে বৃষ্টি"),
        (r"কান\s+(?:ছিঁড়ে|খাড়া\s+হয়ে)\s+গেল", "মনোযোগ দিয়ে শুনল"),
        (r"হাই\s+তুলেছে", "দীর্ঘশ্বাস ফেলল"),
        (r"শ্যাডেনফ্রেউডে", "বিদ্রূপের হাসি"),
        (r"একটি\s+ঘামও\s+ভাঙেনি", "এক ফোঁটা ঘামও ঝরেনি"),
        (r"মুখভরা\s+বাতাস\s+হাঁসলেন", "লম্বা শ্বাস নিল"),
        (r"ঠোঁট\s+ফাটিয়ে\s+দিল", "মুখ খুলল"),
        (r"কয়েকশো\s+ঝাং\s+পর্যন্ত\s+(?:গুলি\s+করেছে|তাড়াতাড়ি\s+বেড়েছে)", "কয়েকশো ঝাং উঁচু হয়ে উঠল"),
        (r"আমাদের\s+নখ\s+নেই", "আমাদের পেরেক নেই"),
        (r"নখ\s+ছাড়া", "পেরেক ছাড়াই"),
        (r"চাঁদের\s+ওপরে\s+ছিলেন", "খুশিতে আত্মহারা হয়ে উঠল"),
        (r"একই\s+পৃষ্ঠায়\s+তাদের\s+উভয়ের\s+সাথে", "দুজন একমত হতেই"),
        (r"অনেক\s+মানা\s+কস্ট\s+হয়েছে|খুব\s+বেশি\s+মানা\s+কস্ট", "অনেক শক্তি খরচ হয়"),
        (r"ইতিহাসের\s+ইতিহাসে", "ইতিহাসের পাতায়"),
        (r"শূকর\s+রাক্ষস\s+এইমাত্র\s+এটিতে\s+(?:কুণ্ঠিত\s+হয়েছে|কুঁচকেছে)", "বিশাল শূকর রাক্ষস যেন এটিকে খুবলে খেয়েছে"),
        (r"আত্মা\s+নদী", "রিভার স্পিরিট"),
        (r"নদী\s+আত্মা", "রিভার স্পিরিট"),
        (r"আত্মা\s+জোর", "স্পিরিট এনার্জি"),
        (r"আত্মা\s+শক্তি", "স্পিরিট এনার্জি"),
        (r"যুদ্ধের\s+অক্ষ(?:গুলি|গুলো|ের)?", lambda m: m.group(0).replace("অক্ষ", "কুড়াল")),
        (r"কাল্টিভেটরার|কাল্টিভেটরা", "কাল্টিভেটররা"),
        (r"(?:তিনটি|দুটি|ভিন্ন|কোন|এই|সেই|সমস্ত)\s+অক্ষ(?:ের|গুলো)?", lambda m: m.group(0).replace("অক্ষ", "কুড়াল")),
        (r"অক্ষ\s+(?:ধরে|হাতে|নদীতে|থেকে|দিয়ে|ফেলে)", lambda m: m.group(0).replace("অক্ষ", "কুড়াল")),
        # Chapter 1-5 & Cross-Genre Idiom / Homograph / Meaning Repairs
        (r"আপনি\s+কত\s+পরিশ্রুত", "কী শৌখিন মানুষ আপনি"),
        (r"গাড়ির\s+ভেতরে\s+থাকা\s+একজন\s+লোককে\s+হালকা\s+চিত্তে\s+জ্বালাতন\s+করে", "গাড়ির ভেতর থেকে এক লোক মজা করে টিপ্পনী কাটল"),
        (r"নিজেকে\s+গাড়ির\s+আশ্রয়ে\s+উড়িয়ে\s+দেন", "লাফিয়ে গাড়ির ভেতরে আশ্রয় নিলেন"),
        (r"দারুনভাবে\s+বসার\s+জন্য\s+একটি\s+জায়গা\s+খুঁজে\s+পেয়েছিলেন", "সাবধানে বসার জন্য একটু জায়গা খুঁজে নিলেন"),
        (r"গাড়ির\s+অভ্যন্তরকে\s+মাটি\s+করে\s+দেবে", "গাড়ির ভেতরটা নোংরা করে দেবে"),
        (r"খাস্তা\s+গন্ধ\s+ছেড়ে\s+দেয়", "সোঁদা গন্ধ ছড়িয়ে দেয়"),
        (r"হ্রদের\s+মধ্যে\s+ভেতরে\s+ঢোকার\s+সাথে\s+সাথে", "হ্রদের জলে পড়ার সাথে সাথে"),
        (r"তাদের\s+শ্বাসকষ্ট\s+করতে\s+উদ্বুদ্ধ\s+করেছিল", "তাদের ফিসফিস করে গালিগালাজ করতে বাধ্য করেছিল"),
        (r"আচরণের\s+সাথে\s+বেইমানি\s+করেছিল", "স্বভাবের পরিচয় দিচ্ছিল"),
        (r"বৃষ্টির\s+মধ্য\s+দিয়ে\s+ট্র্যাডিং\s+করবেন\s+না", "বৃষ্টির মধ্যে কাদা ভেঙে এতদূর হেঁটে আসতেন না"),
        (r"খুব\s+বেশি\s+অতল", "একদমই নিকৃষ্ট মানের"),
        (r"তার\s+আত্মীয়\s+আত্মার\s+সাথে\s+দেখা\s+করেছেন", "মনের মতো সঙ্গী খুঁজে পেয়েছেন"),
        (r"গোবর\s+আর\s+বৃষ্টির\s+মধ্যে", "কাদা আর বৃষ্টির মধ্যে"),
        (r"পুরানো\s+কুয়াশারা", "বুড়ো ওস্তাদরা"),
        (r"তার\s+সাজা\s+শেষ\s+করার\s+আগেই", "তার কথা শেষ করার আগেই"),
        (r"দাই\s+বুফানের\s+ছাত্ররা\s+সংকুচিত", "দাই বুফানের চোখের মণি সংকুচিত হয়ে গেল"),
        (r"রিভার\s+স্পিরিট\s+রিফ্লেক্সিভলি\s+পুনরাবৃত্তি", "রিভার স্পিরিট যান্ত্রিকভাবেই একই কথা পুনরাবৃত্তি করল"),
        (r"মেং\s+জিংঝো\s+মায়াময়\s+ডোমেইনে\s+আচ্ছন্ন", "মেং জিংঝো মায়াময় ডোমেইনের ভেতর চিৎকার করে উঠল"),
        (r"কেউ\s+একজন\s+তাদের\s+নিরাশা\s+কণ্ঠস্বর", "কেউ একজন হতাশ গলায় বলে উঠল"),
        (r"লু\s+ইয়াং\s+বিমিত", "লু ইয়াং একগাল হাসল"),
        (r"অজ্ঞান\s+হয়ে\s+তার\s+মুঠি\s+মুঠো\s+করে\s+রেখেছিল", "অজান্তেই হাতের মুঠো শক্ত করে ফেলেছিল"),
        (r"ভূওপরের\s+উপরে", "জলের ওপরে"),
        (r"স্পিরিট\s+নদী", "রিভার স্পিরিট"),
        (r"আউট\s+আউট", "বাদ দিয়ে দিল"),
        (r"হচ্ছে\s+কি\s+হয়েছে", "এ কী কাণ্ড ঘটল"),
        (r"কি\s+হল\s+ক", "এ আবার কী"),
        (r"ভিজিয়ে-ভেজা", "কাকভেজা"),
        (r"মনে\s+পড়া\s+করিয়ে\s+দেওয়ার", "মনে করিয়ে দেওয়ার"),
        (r"কথা\s+মনে\s+পড়া\s+করতেন\s+না", "কথা মনে পড়ত না"),
        (r"একটি\s+বিশাল\s+ছিল\s+বলা\s+আরও\s+উপযুক্ত", "একটি বিশাল কাঠের কাঠামো বলাটাই আরও মানানসই"),
        (r"অসভ্য\s+বংশের", "বিরল প্রজাতির"),
        (r"বহন\s+করতে\s+পারবেন\s+না", "কেনার সামর্থ্য তার নেই"),
        (r"স্ক্র্যাপ\s+করতে\s+সক্ষম\s+হন", "কোনোমতে দিন চালাতে পেরেছিল"),
        (r"অপ্রত্যাশিত\s+দাওবাদী\s+যাজক\s+স্ক্যামার", "উসকোখুসকো চেহারার ভণ্ড দাওবাদী সাধু"),
        (r"উদ্ভাসিত\s+হয়েছিল", "পরিষ্কার হয়ে গেল"),
        (r"নির্বাচনের\s+বিচারে", "সিলেকশন ট্রায়ালে"),
        (r"তিনি\s+লু\s+ইয়াংকে\s+উল্লেখ\s+করেননি", "লু ইয়াংয়ের তো কথাই নেই"),
        (r"অপ্রস্তুত\s+পদ্ম\s+ফুল", "নিষ্কলঙ্ক পদ্মফুল"),
        (r"এটি\s+বন্ধ\s+করে", "ব্যাপারটা হেসে উড়িয়ে দিয়ে"),
        (r"ধ্বংস\s+করতে\s+পারেন", "মৃত্যুর মুখে ঠেলে দিতে পারেন"),
        (r"দর্শন\s+করার", "দার্শনিক চিন্তাভাবনা করার"),
        (r"লুমিং", "উঁচু হয়ে দাঁড়িয়ে"),
        (r"চাষের\s+সম্ভাবনা", "কাল্টিভেশনের প্রার্থীরা"),
        (r"মস্তিষ্কে\s+নিবন্ধিত\s+হয়েছিল", "মাথায় ঢুকল"),
        (r"সারসরি\s+অভিযোজন", "সংক্ষিপ্ত ধারণা"),
        (r"ফাঁকে\s+একটি\s+চেনা\s+হাসি", "হাঁ করে তাকিয়ে থাকা লু ইয়াং আর মেং জিংঝোর দিকে তাকিয়ে এক অর্থপূর্ণ হাসি"),
        (r"কেউ\s+বাকি\s+নেই", "কেউ চলে গেল না"),
        (r"চেতনার\s+শিকড়", "স্পিরিট রুট"),
        (r"ঠিকঠাক\s+বো\s+দিয়েছিলেন", "বিনম্রভাবে প্রণাম করল"),
        (r"নুব\s+সন্ন্যাসী", "নবীন সন্ন্যাসী"),
        (r"ছোট\s+নবজাতক\s+সন্ন্যাসী\s+পড়াশোনা\s+করেছিলেন", "ছোট নবীন সন্ন্যাসীটার দিকে তাকিয়ে রইল"),
        (r"পোড়া\s+লোক", "পেশিবহুল লোক"),
        (r"বিশেষ\s+সংবিধান", "বিশেষ শারীরিক গঠন"),
        (r"নরম\s+গোঙানি", "মৃদু ফিসফিসানি"),
        (r"বাহবা\s+দিতে\s+রাজি\s+হয়েছিলাম", "খেয়ালের বশে গাড়িতে উঠেছিলাম"),
        (r"দুর্বৃত্ত\s+হাড়", "মায়ার বাঁধন"),
        (r"ম্যান\s+গু\s+অস্পষ্ট\s+হয়ে\s+গেল", "ম্যান গু ফট করে বলে উঠল"),
        (r"পরেরটা\s+বোকা", "রিভার স্পিরিটই আস্ত একটা বোকা"),
        (r"বিবর্ণ\s+নীরবতায়", "উদ্বেগজনক নীরবতায়"),
        (r"অজানা\s+ঘৃণ্যতা", "অজানা ভয়ংকর দৈত্য"),
        (r"নিবন্ধন\s+করতে\s+পারে", "কিছু বুঝে ওঠার আগেই"),
        (r"ঊনবিংশ\s+ধাপে", "উনত্রিশতম ধাপে"),
        (r"ঘামে\s+চিকন\s+হয়ে\s+গিয়েছিল", "ঘামে চকচক করছিল"),
        (r"বাছাই\s+করার\s+চেষ্টা\s+করুন", "তুলে দেখো তো"),
        (r"আটকাতে\s+শুরু\s+করেছেন", "ব্যাপারটা বুঝতে শুরু করল"),
        (r"অনেক\s+আগেই", "কিছুক্ষণের মধ্যেই"),
        (r"কুঁচকেছে", "খুবলে খেয়েছে"),
        # Sadhu Bhasha -> Kolkata Chalit Bhasha verbal & pronoun cleanup
        (r"করিয়াছিল", "করেছিল"), (r"করিয়াছে", "করেছে"), (r"করিয়া", "করে"),
        (r"হইয়াছিল", "হয়েছিল"), (r"হইয়াছে", "হয়েছে"), (r"হইয়া", "হয়ে"),
        (r"গিয়াছিল", "গিয়েছিল"), (r"গিয়াছে", "গেছে"), (r"গিয়া", "গিয়ে"),
        (r"দিয়াছিল", "দিয়েছিল"), (r"দিয়াছে", "দিয়েছে"), (r"দিয়া", "দিয়ে"),
        (r"লইয়াছিল", "নিয়েছিল"), (r"লইয়াছে", "নিয়েছে"), (r"লইয়া", "নিয়ে"),
        (r"বলিয়াছিল", "বলেছিল"), (r"বলিয়া", "বলে"),
        (r"দেখিয়াছিল", "দেখেছিল"), (r"দেখিয়া", "দেখে"),
        (r"শুনিয়াছিল", "শুনেছিল"), (r"শুনিয়া", "শুনে"),
        (r"থাকিয়া", "থেকে"), (r"পারিয়া", "পেরে"),
        (r"তাহার", "তার"), (r"তাহাদের", "তাদের"), (r"তাহাকে", "তাকে"), (r"তাহারা", "তারা"), (r"তাহাতে", "তাতে"),
        (r"যাহার", "যার"), (r"যাহাদের", "যাদের"), (r"যাহাকে", "যাকে"), (r"যাহারা", "যারা"), (r"যাহা", "যা"),
        (r"ইহার", "এর"), (r"ইহাদের", "এদের"), (r"ইহা", "এটা"),
        (r"উহার", "ওর"), (r"উহাদের", "ওদের"), (r"উহারা", "ওরা"), (r"উহা", "ওটা"),
        (r"পৃষ্ঠে", "ওপরে"), (r"তলদেশে", "নিচে"), (r"ভ্রু\s+বুনতে", "ভুরু কুঁচকাতে"),
        (r"ভ্রু\s+কুঁচকেছেন|ভ্রু\s+কুঁচকেছে", "ভুরু কুঁচকালো"),
    ]
    for b_pat, b_rep in bn_calque_fixes:
        out = re.sub(b_pat, b_rep, out)

    if genre_hint != "historical_pastoral":
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষাবাদের(?!{_BN_WORD_CHAR})", "কাল্টিভেশনের", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষাবাদ(?!{_BN_WORD_CHAR})", "কাল্টিভেশন", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষীদের(?!{_BN_WORD_CHAR})", "কাল্টিভেটরদের", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষীরা(?!{_BN_WORD_CHAR})", "কাল্টিভেটররা", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষীর(?!{_BN_WORD_CHAR})", "কাল্টিভেটরের", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষী(?!{_BN_WORD_CHAR})", "কাল্টিভেটর", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষ(?!{_BN_WORD_CHAR})", "কাল্টিভেট", out)
        out = re.sub(rf"(?<!{_BN_WORD_CHAR})চাষের\s+(যাত্রা|জগতে|প্রতিভা|স্তর|পর্যায়|কৌশল|পদ্ধতি)", r"কাল্টিভেশনের \1", out)
    out = re.sub(r"উইচ\s+টাকাপয়সা", "জাদুকরী ধন", out)
    out = re.sub(r"উইচ\s+আর্টিফ্যাক্ট", "জাদুকরী আর্টিফ্যাক্ট", out)
    out = re.sub(r"(?<=[\u0980-\u09FF\"'\)\]])\.(?=\s|$|[\"'\)\]])", "।", out)
    out = re.sub(r"\s+([।,!?;:])", r"\1", out)
    out = re.sub(r"।\s*।+", "।", out)
    return out


def translate_text_google(
    text: str,
    target_lang: str = "hi",
    source_lang: str = "auto",
    max_chunk_chars: int = 4800,
    genre_hint: str = "",
) -> str:
    """Translates scraped text via keyless Google Translate endpoints in paragraph chunks with DiskCache."""
    lang_code = normalize_lang_code(target_lang)
    if not text or not text.strip() or lang_code == "en":
        return text

    genre_suffix = f"_{genre_hint}" if genre_hint else ""
    cache_key = make_cache_key(f"gtrans_direct_{source_lang}_{lang_code}{genre_suffix}_bolchal_v5", text)
    cached = cache_get(cache_key)
    if isinstance(cached, str) and cached.strip():
        return cached

    paragraphs = text.split("\n\n")
    chunks: List[str] = []
    buf: List[str] = []
    acc = 0
    for p in paragraphs:
        if acc + len(p) + 2 > max_chunk_chars and buf:
            chunks.append("\n\n".join(buf))
            buf = [p]
            acc = len(p)
        else:
            buf.append(p)
            acc += len(p) + 2
    if buf:
        chunks.append("\n\n".join(buf))

    translated_parts: List[str] = []
    all_succeeded = True

    for chunk in chunks:
        if not chunk.strip():
            translated_parts.append(chunk)
            continue

        chunk_key = make_cache_key(f"gtrans_direct_chunk_{source_lang}_{lang_code}{genre_suffix}_bolchal_v5", chunk)
        cached_chunk = cache_get(chunk_key)
        if isinstance(cached_chunk, str) and cached_chunk.strip():
            translated_parts.append(cached_chunk)
            continue

        try:
            translated_chunk = _call_google_translate_direct(chunk, target_lang=lang_code, source_lang=source_lang)
            if lang_code == "hi":
                translated_chunk = apply_local_hindi_style(translated_chunk, genre_hint=genre_hint)
            elif lang_code == "bn":
                translated_chunk = apply_local_bengali_style(translated_chunk, genre_hint=genre_hint)
            cache_set(chunk_key, translated_chunk, expire_seconds=86400 * 30)
            translated_parts.append(translated_chunk)
        except Exception as exc:
            print(f"[Translator Warning] {exc}; keeping original text.", flush=True)
            all_succeeded = False
            translated_parts.append(chunk)

    out_text = "\n\n".join(translated_parts)
    if all_succeeded:
        cache_set(cache_key, out_text, expire_seconds=86400 * 30)
    return out_text

def clean_and_parse_json(raw_text: str):
    clean = raw_text.strip()
    
    # Strip markdown wrappers if present
    if clean.startswith("```"):
        clean = re.sub(r"^```[a-zA-Z]*\n", "", clean)
        clean = re.sub(r"\n```$", "", clean).strip()

    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        pass

    # Recovery: Attempt auto-closing truncated segment arrays
    if clean.startswith("{") and not clean.endswith("}"):
        last_brace = clean.rfind("}")
        if last_brace != -1:
            repaired = clean[:last_brace + 1] + "]}"
            try:
                return json.loads(repaired)
            except Exception:
                pass
                
    if clean.startswith("[") and not clean.endswith("]"):
        last_brace = clean.rfind("}")
        if last_brace != -1:
            repaired = clean[:last_brace + 1] + "]"
            try:
                return json.loads(repaired)
            except Exception:
                pass

    raise json.JSONDecodeError("Failed to parse or repair Gemini JSON output", clean, 0)


# =====================================================================
# RAPIDFUZZ VOICE RESOLUTION HELPER
# =====================================================================

def resolve_character_voice(
    speaker: str,
    voice_registry: Dict[str, Any],
    default_voice: str = "en-US-ChristopherNeural",
    similarity_threshold: float = 82.0
) -> str:
    """
    Resolves character voice using exact lookup, case-insensitive match,
    and RapidFuzz C++ fuzzy matching against registry keys and aliases.
    """
    if not speaker or not voice_registry:
        return default_voice

    clean_sp = speaker.strip()

    if clean_sp in voice_registry:
        val = voice_registry[clean_sp]
        return val.get("voice", default_voice) if isinstance(val, dict) else val

    sp_lower = clean_sp.lower()
    for reg_key, reg_val in voice_registry.items():
        if reg_key.lower() == sp_lower:
            return reg_val.get("voice", default_voice) if isinstance(reg_val, dict) else reg_val
        if isinstance(reg_val, dict):
            aliases = [a.lower() for a in reg_val.get("aliases", [])]
            if sp_lower in aliases:
                return reg_val.get("voice", default_voice)

    if RAPIDFUZZ_AVAILABLE and voice_registry:
        choices = list(voice_registry.keys())
        match = process.extractOne(clean_sp, choices, scorer=fuzz.WRatio)
        if match and match[1] >= similarity_threshold:
            val = voice_registry[match[0]]
            return val.get("voice", default_voice) if isinstance(val, dict) else val

    return default_voice


# =====================================================================
# TEXT PROCESSING & SEGMENTATION UTILS
# =====================================================================

def split_by_sentence_threshold(text: str, threshold: int = 650) -> list[str]:
    if not text:
        return []

    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= threshold:
        return [cleaned]

    sentence_pattern = re.compile(r'.*?[.!?]["\'”’)]?(?=\s+|$)', re.DOTALL)
    parts = []
    remaining = cleaned

    while remaining:
        if len(remaining) <= threshold:
            parts.append(remaining)
            break

        current_chunk = []
        accumulated_len = 0
        last_match_end = 0

        for match in sentence_pattern.finditer(remaining):
            sentence = match.group(0).strip()
            current_chunk.append(sentence)
            accumulated_len += len(sentence) + 1
            last_match_end = match.end()

            if accumulated_len >= threshold:
                break

        if current_chunk and last_match_end > 0:
            parts.append(" ".join(current_chunk))
            remaining = remaining[last_match_end:].strip()
        else:
            parts.append(remaining)
            break

    return parts


def calculate_prosody_adjustments(seg: dict) -> tuple[str, str]:
    age = seg.get("age_category", "young").lower()
    emotion = seg.get("emotion", "neutral").lower()
    line_type = seg.get("line_type", "Dialogue")

    base_pitch = 0
    base_rate = 5

    if age == "toddler":
        base_pitch += 6; base_rate += 10
    elif age == "teen":
        base_pitch += 2; base_rate += 8
    elif age == "elder":
        base_pitch -= 6; base_rate -= 6
    elif age == "middle-aged":
        base_pitch -= 2; base_rate += 2

    if "angry" in emotion or "cursing" in emotion:
        base_pitch -= 2; base_rate += 12
    elif "excited" in emotion:
        base_pitch += 4; base_rate += 10
    elif "fearful" in emotion:
        base_pitch += 3; base_rate += 14
    elif "romantic" in emotion or "solemn" in emotion:
        base_pitch -= 3; base_rate -= 6

    if line_type == "Narration":
        base_pitch = -2
        base_rate = 0

    return f"{base_pitch:+d}Hz", f"{base_rate:+d}%"


def clean_chapter_title_for_seo(raw_title: str, ch_num: int, default_topic: str = "Arc") -> str:
    cleaned = unicodedata.normalize('NFKC', raw_title)
    cleaned = re.sub(r'^(?:chapter|ch\.?)\s*\d+[\s:\-–—]+(?:chapter|ch\.?)\s*\d+[\s:\-–—]*', '', cleaned, flags=re.I)
    cleaned = re.sub(r'^(?:chapter|ch\.?)\s*\d+[\s:\-–—]*', '', cleaned, flags=re.I).strip()
    if not cleaned:
        cleaned = f"{default_topic} Phase {ch_num}"
    return f"Ch {ch_num:03d}: {cleaned.title()}"


def clean_and_normalize_text(text: str) -> str:
    if FTFY_AVAILABLE:
        try:
            text = ftfy.fix_text(text)
        except Exception:
            pass

    text = unicodedata.normalize('NFKC', text)
    text = text.translate(FULLWIDTH_TO_ASCII)
    text = RE_SCENE_DIVIDER.sub("", text)

    # WI-1.5: Recombine line-end soft hyphens: e.g. "sur-\ngeons" -> "surgeons"
    text = re.sub(r'(\b[a-zA-Z]+)-\n([a-zA-Z]+\b)', r'\1\2', text)

    # WI-1.9: Strip in-line speaker prefixes: e.g. "[Harry]:", "[Protagonist]:"
    text = RE_INLINE_SPEAKER_PREFIX.sub("", text)

    for pat in WATERMARK_PATTERNS:
        text = pat.sub("", text)

    # Normalize runs of question marks ("???") to "Unknown"
    text = RE_QUESTION_MARK_RUNS.sub("Unknown", text)

    # Strip translator footnote blocks ending with ☜ and inline numeric citations [1], [2]
    text = re.sub(r'(?:^|\n)\s*\d+\.\s+[^\n]*?☜\s*', '', text)
    text = clean_page_citations(text)

    text = re.sub(r'~+', '', text)
    text = re.sub(r'\*{2,}', '', text)
    text = re.sub(r'\.{4,}', '...', text)
    return re.sub(r"[ \t]+", " ", text).strip()


def balance_paragraph_quotes(paragraph: str) -> str:
    if paragraph.count('"') % 2 != 0:
        if re.search(r'\b(said|replied|whispered|murmured|asked|smiled|sneered)\b', paragraph, re.I):
            paragraph = paragraph + '"'
        else:
            paragraph = '"' + paragraph
    return paragraph


# =====================================================================
# PDF PAGE EXTRACTION ENGINE
# =====================================================================

def is_pdf_source(path_or_url: str) -> bool:
    """Safely detect if start_url is a local PDF file path (not a web URL)."""
    if not path_or_url or not isinstance(path_or_url, str):
        return False
    clean = path_or_url.strip().strip('"').strip("'")
    if clean.lower().startswith(("http://", "https://")):
        return False
    return clean.lower().endswith(".pdf")


def extract_pdf_page_content(
    pdf_path: str, 
    page_num: int, 
    default_topic: str = "Arc", 
    is_start: bool = True
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Extracts text from a single page (1-indexed) of a local PDF document.
    Autodetects and correctly sequences single-column, multi-column, and hybrid 
    mixed-layout pages while repairing line-end soft hyphens and stripping numeric citations.
    Returns: (clean_title, full_text, next_source_or_page)
    """
    pdf_path = pdf_path.strip().strip('"').strip("'")
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"Local PDF file not found at: {pdf_path}")

    text = ""
    total_pages = 0
    paragraphs = []

    # 1. Try PyMuPDF (fitz) with auto-closing context manager and hybrid-column layout detection
    try:
        import fitz  # PyMuPDF
        with fitz.open(pdf_path) as doc:
            total_pages = len(doc)
            if page_num > total_pages or page_num < 1:
                print(f"[PDF Engine] Page {page_num} is beyond document bounds (Total: {total_pages}). End of PDF reached.", flush=True)
                return None, None, None

            page = doc[page_num - 1]
            page_rect = page.rect
            page_width = page_rect.width
            mid_x = page_width / 2.0

            # PyMuPDF block format: (x0, y0, x1, y1, text, block_no, block_type)
            # block[6] == 0 denotes text blocks
            raw_blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]

            # Discard standalone page numbers and watermark blocks early
            valid_blocks = []
            for b in raw_blocks:
                t_clean = b[4].strip()
                if re.match(r'^\s*\d+\s*$', t_clean) or re.search(r'oceanofpdf(?:\.com)?', t_clean, re.I):
                    continue
                valid_blocks.append(b)

            # Sort blocks initially by vertical reading coordinate (top to bottom)
            valid_blocks.sort(key=lambda b: b[1])

            # Classify blocks:
            # - SPAN: Full-width elements spanning the center gutter (headers, banners, quotes)
            # - LEFT: Confined to the left column
            # - RIGHT: Confined to the right column
            gutter_margin = 25
            classified = []
            for b in valid_blocks:
                x0, y0, x1, y1 = b[0], b[1], b[2], b[3]
                if x0 < (mid_x - gutter_margin) and x1 > (mid_x + gutter_margin):
                    block_type = "SPAN"
                elif x1 <= (mid_x + gutter_margin):
                    block_type = "LEFT"
                elif x0 >= (mid_x - gutter_margin):
                    block_type = "RIGHT"
                else:
                    block_type = "SPAN"
                classified.append((block_type, b))

            # Group column blocks situated between spanning blocks
            ordered_blocks = []
            current_col_group = []

            def flush_column_group(group):
                if not group:
                    return []
                lefts = [b for b_type, b in group if b_type == "LEFT"]
                rights = [b for b_type, b in group if b_type == "RIGHT"]
                if lefts and rights:
                    return sorted(lefts, key=lambda b: b[1]) + sorted(rights, key=lambda b: b[1])
                return sorted([b for _, b in group], key=lambda b: b[1])

            for b_type, b in classified:
                if b_type == "SPAN":
                    if current_col_group:
                        ordered_blocks.extend(flush_column_group(current_col_group))
                        current_col_group = []
                    ordered_blocks.append(b)
                else:
                    current_col_group.append((b_type, b))

            if current_col_group:
                ordered_blocks.extend(flush_column_group(current_col_group))

            # Process sequenced blocks and repair soft hyphens across linebreaks
            for b in ordered_blocks:
                block_txt = b[4].strip()
                if not block_txt:
                    continue

                # Strip invisible soft hyphens
                block_txt = block_txt.replace('\xad', '')

                # Stitch line-end soft hyphens (handles optional whitespace before newline):
                # e.g. "sur-\n   geons" -> "surgeons"
                block_txt = re.sub(r'(\b[a-zA-Z]+)-\s*\n\s*([a-zA-Z]+\b)', r'\1\2', block_txt)

                # Convert single soft newlines to spaces while preserving true double-break paragraphs
                normalized_block = re.sub(r'(?<!\n)\n(?!\n)', ' ', block_txt)

                for chunk in normalized_block.split('\n\n'):
                    cleaned_p = clean_and_normalize_text(chunk)
                    # Strip numeric citation brackets [1], [2] from paragraph
                    cleaned_p = clean_page_citations(cleaned_p)

                    if re.match(r'^\s*\d+\s*$', cleaned_p) or re.search(r'oceanofpdf(?:\.com)?', cleaned_p, re.I):
                        continue
                    if cleaned_p and RE_ALPHANUM.search(cleaned_p):
                        paragraphs.append(cleaned_p)

    except ImportError:
        # 2. Fallback to pypdf
        try:
            import pypdf
            reader = pypdf.PdfReader(pdf_path)
            total_pages = len(reader.pages)
            if page_num > total_pages or page_num < 1:
                print(f"[PDF Engine] Page {page_num} is beyond document bounds (Total: {total_pages}). End of PDF reached.", flush=True)
                return None, None, None
            text = reader.pages[page_num - 1].extract_text() or ""
        except ImportError:
            # 3. Fallback to pdfplumber
            try:
                import pdfplumber
                with pdfplumber.open(pdf_path) as pdf:
                    total_pages = len(pdf.pages)
                    if page_num > total_pages or page_num < 1:
                        print(f"[PDF Engine] Page {page_num} is beyond document bounds (Total: {total_pages}). End of PDF reached.", flush=True)
                        return None, None, None
                    text = pdf.pages[page_num - 1].extract_text() or ""
            except ImportError:
                raise ImportError(
                    "No PDF library found. Please install PyMuPDF or pypdf: pip install pymupdf pypdf"
                )

        # Fallback text reconstruction for pypdf / pdfplumber streams
        normalized_text = text.replace("\r\n", "\n").replace("\r", "\n").replace('\xad', '')
        # Stitch soft hyphens in fallback stream
        normalized_text = re.sub(r'(\b[a-zA-Z]+)-\s*\n\s*([a-zA-Z]+\b)', r'\1\2', normalized_text)

        if "\n\n" in normalized_text:
            raw_blocks = re.split(r'\n\s*\n+', normalized_text)
        else:
            lines = [l.strip() for l in normalized_text.split("\n") if l.strip()]
            raw_blocks = []
            curr_p = []
            for l in lines:
                curr_p.append(l)
                if re.search(r'[.!?]["\'”’)]?$', l):
                    raw_blocks.append(" ".join(curr_p))
                    curr_p = []
            if curr_p:
                raw_blocks.append(" ".join(curr_p))

        for block in raw_blocks:
            unified = " ".join(block.split())
            cleaned = clean_and_normalize_text(unified)
            # Strip numeric citation brackets [1], [2] in fallback stream
            cleaned = clean_page_citations(cleaned)

            if re.match(r'^\s*\d+\s*$', cleaned) or re.search(r'oceanofpdf(?:\.com)?', cleaned, re.I):
                continue
            if cleaned and RE_ALPHANUM.search(cleaned):
                paragraphs.append(cleaned)

    clean_title = f"Ch {page_num:03d}: Page {page_num}"

    if not paragraphs:
        paragraphs = [f"Page {page_num}. Visual illustration or blank page."]

    full_text = "\n\n".join(paragraphs)

    print(f"[PDF Engine] [OK] Extracted Page {page_num}/{total_pages} ({len(full_text.split())} words) from '{os.path.basename(pdf_path)}'", flush=True)

    next_source = pdf_path if page_num < total_pages else None
    return clean_title, full_text, next_source


# =====================================================================
# SCRAPING ENGINE (With DiskCache & Retries)
# =====================================================================

def scrape_chapter_content(session, url: str, ch_num: int, default_topic: str = "Arc", is_start: bool = True) -> tuple[str, str, Optional[str]]:
    if is_pdf_source(url):
        return extract_pdf_page_content(url, page_num=ch_num, default_topic=default_topic, is_start=is_start)

    cache_key = make_cache_key("scrape", url)
    cached = cache_get(cache_key)
    if cached and isinstance(cached, dict):
        clean_title = cached.get("clean_title")
        full_text = cached.get("full_text")
        next_url = cached.get("next_url")
        if clean_title and full_text and len(full_text.split()) > 40:
            print(f"[Scraper Cache] [✓] Retrieved cached Ch.{ch_num:03d}: {clean_title}", flush=True)
            return clean_title, full_text, next_url

    print(f"[Scraper] Connecting to Ch.{ch_num:03d}: {url}", flush=True)

    resp = None

    resp_text = ""
    effective_url = url
    is_royal_road = "royalroad.com" in url.lower()

    max_attempts = 5
    base_delay = 5.0

    for attempt in range(1, max_attempts + 1):
        try:
            if is_royal_road and CURL_CFFI_AVAILABLE:
                cffi_resp = cffi_requests.get(
                    url,
                    headers=HEADERS,
                    impersonate="chrome124",
                    timeout=25
                )
                cffi_resp.raise_for_status()
                resp_text = cffi_resp.text
                effective_url = str(cffi_resp.url)
                break
            else:
                if isinstance(session, httpx.Client):
                    resp = session.get(url, headers=HEADERS, timeout=25.0, follow_redirects=True)
                else:
                    resp = session.get(url, headers=HEADERS, timeout=25, allow_redirects=True)
                resp.raise_for_status()
                resp_text = resp.text
                effective_url = str(resp.url)
                break
        except Exception as e:
            err_str = str(e)
            delay = extract_retry_delay_seconds(e, attempt)
            print(f"     [Scraper] Request error (Attempt {attempt}/{max_attempts}): {e}", flush=True)
            if attempt < max_attempts:
                print(f"     [Dynamic Cooldown] Waiting {delay:.1f}s before retrying...", flush=True)
                time.sleep(delay)
            else:
                return f"Ch {ch_num:03d}: {default_topic} Phase {ch_num}", "", None


    current_url_str = str(effective_url).lower()
    if f"chapter-{ch_num}" not in current_url_str:
        print(f"     [Scraper Notice] Requested Ch.{ch_num}, landed on: {effective_url}", flush=True)

    soup = BeautifulSoup(resp_text if resp_text else resp.text, "html.parser")

    container = None
    for tag, attrs in CONTAINER_SELECTORS:
        found = soup.find(tag, attrs)
        if found:
            container = found
            break
    if not container:
        container = soup.find("body")

    h1 = soup.find("h1") or soup.find("h2", class_=re.compile(r"(title|chapter-title)", re.I))
    raw_title = h1.get_text(strip=True) if h1 else f"Chapter {ch_num}"
    if container:
        first_p = container.find("p")
        if first_p:
            fp_txt = clean_and_normalize_text(first_p.get_text(" ", strip=True))
            if fp_txt and len(fp_txt) <= 120 and not fp_txt.endswith((".", "!", "?", '"', "\u201d")):
                raw_title = f"Chapter {ch_num}: {fp_txt}"
    clean_title = clean_chapter_title_for_seo(raw_title, ch_num, default_topic)

    paragraphs = []
    p_tags = container.find_all("p") if container else []
    p_tags = sort_paragraphs_by_order_index(p_tags)

    if len(p_tags) >= 3:
        indexed_paragraphs = []
        for p in p_tags:
            raw_p_str = p.get_text(" ", strip=True)
            raw_p_str = re.sub(r'([.!?])([A-Z"\u201c])', r'\1 \2', raw_p_str)
            ptxt = clean_and_normalize_text(raw_p_str)
            if ptxt and RE_ALPHANUM.search(ptxt):
                if re.search(r"^(?:freewebnovel|novelbin|mtl-novel|read novel)\b", ptxt, re.I):
                    continue
                
                # Parse the CSS order index to handle DOM-scrambling anti-scraping
                order_idx = 0
                style_attr = p.get("style", "")
                order_match = re.search(r'order\s*:\s*(\d+)', style_attr, re.I)
                if order_match:
                    order_idx = int(order_match.group(1))
                else:
                    data_idx = p.get("data-reader-order-index")
                    if data_idx and str(data_idx).isdigit():
                        order_idx = int(data_idx)
                        
                indexed_paragraphs.append((order_idx, ptxt))
                
        # Sort by the extracted order index so paragraphs match the true reading sequence
        indexed_paragraphs.sort(key=lambda x: x[0])
        paragraphs = [item[1] for item in indexed_paragraphs]

    elif container:
        raw_html = str(container)
        text_with_newlines = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.I)
        fallback_soup = BeautifulSoup(text_with_newlines, "html.parser")
        for line in fallback_soup.get_text().split("\n"):
            ltxt = clean_and_normalize_text(line)
            if ltxt and RE_ALPHANUM.search(ltxt):
                if re.search(r"^(?:freewebnovel|novelbin|mtl-novel|read novel)\b", ltxt, re.I):
                    continue
                paragraphs.append(ltxt)

    if not paragraphs:
        paragraphs = [f"Chapter {ch_num}. Exposition details continue."]

    preview_snippet = " ".join(paragraphs[:2])[:110]
    print(f"     [Scraper Preview Ch.{ch_num:03d}]: \"{preview_snippet}...\"", flush=True)

    #full_text = f"{clean_title}.\n\n" + "\n\n".join(paragraphs)
    full_text = "\n\n".join(paragraphs)
    print(f"[Scraper] [✓] Scraped {len(paragraphs)} paragraphs ({len(full_text.split())} words) for Ch.{ch_num:03d}", flush=True)

    next_url = None

    if is_royal_road:
        rr_nav = soup.find("div", class_=re.compile(r"\bnav-buttons\b", re.I))
        if rr_nav:
            for a in rr_nav.find_all("a", href=True):
                a_text = re.sub(r"\s+", " ", a.get_text(strip=True)).lower()
                if "next" in a_text and a["href"] not in ["#", "", "javascript:void(0);"]:
                    next_url = urllib.parse.urljoin(url, a["href"].strip())
                    break

    if not next_url:
        next_btn = soup.find("a", id=re.compile(r"next_chap", re.I)) or soup.find("a", class_=re.compile(r"next-chap", re.I))
        if next_btn and next_btn.get("href"):
            href = next_btn["href"].strip()
            if href and href not in ["#", "javascript:void(0);", url]:
                full_next = urllib.parse.urljoin(url, href)
                if full_next != url:
                    next_url = full_next

    if not next_url:
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            rel = a.get("rel", "")
            if isinstance(rel, list):
                rel = " ".join(rel)
            t = a.get_text(strip=True).lower()
            if ("next" in rel.lower() or "next" in t or "»" in t or "next chapter" in t) and href not in ["#", ""]:
                full_next = urllib.parse.urljoin(url, href)
                if full_next != url:
                    next_url = full_next
                    break

    if not next_url:
        target_pattern = re.compile(rf"/chapter-{ch_num + 1}(?:[/-]|$)", re.I)
        for a in soup.find_all("a", href=True):
            if target_pattern.search(a["href"]):
                next_url = urllib.parse.urljoin(url, a["href"])
                break

    if not next_url:
        pattern_curr = re.compile(rf"(chapter[-_/]){ch_num}([/-]|$)", re.I)
        if pattern_curr.search(url):
            next_url = pattern_curr.sub(rf"\g<1>{ch_num + 1}\g<2>", url)

    if len(paragraphs) >= 5:
        cache_set(cache_key, {
            "clean_title": clean_title,
            "full_text": full_text,
            "next_url": next_url
        }, expire_seconds=86400 * 14)

    return clean_title, full_text, next_url


def sort_paragraphs_by_order_index(p_tags):
    """Sorts BeautifulSoup paragraph tags based on CSS flexbox order or reader-order index."""
    def _get_order_idx(p):
        style_attr = p.get("style", "")
        order_match = re.search(r'order\s*:\s*(\d+)', style_attr, re.I)
        if order_match:
            return int(order_match.group(1))
        data_idx = p.get("data-reader-order-index")
        if data_idx and str(data_idx).isdigit():
            return int(data_idx)
        return 0
    
    return sorted(p_tags, key=_get_order_idx)

# =====================================================================
# GEMINI DIRECTOR & CHUNK PARSER (With Resilient JSON & DiskCache)
# =====================================================================

def split_text_into_logical_parts(raw_text: str, max_single_part_chars: int = 5500, target_part_chars: int = 4800, max_parts: int = 5) -> list[str]:
    paragraphs = [p.strip() for p in raw_text.split("\n\n") if p.strip()]
    if not paragraphs:
        return [raw_text]

    total_chars = sum(len(p) for p in paragraphs)
    if total_chars <= max_single_part_chars:
        return ["\n\n".join(paragraphs)]

    num_parts = min(max_parts, max(2, math.ceil(total_chars / target_part_chars)))
    target_chars_per_part = total_chars / num_parts

    parts = []
    current_part = []
    current_len = 0

    for p in paragraphs:
        current_part.append(p)
        current_len += len(p)

        if current_len >= target_chars_per_part and len(parts) < num_parts - 1:
            parts.append("\n\n".join(current_part))
            current_part = []
            current_len = 0

    if current_part:
        parts.append("\n\n".join(current_part))

    return parts


def extract_retry_delay_seconds(error_obj: Exception, attempt: int) -> float:
    err_str = str(error_obj)
    m1 = re.search(r"retry in (\d+(?:\.\d+)?)s", err_str, re.I)
    if m1:
        return math.ceil(float(m1.group(1))) + 2.0
    m2 = re.search(r"retryDelay['\":\s]+(\d+)s", err_str, re.I)
    if m2:
        return float(m2.group(1)) + 2.0
    return float(attempt * 10.0)


def parse_single_chunk_via_gemini(
    client,
    title: str,
    chunk_text: str,
    system_instruction: str,
    max_retries: int = 2,
    refresh_legacy_cache_for_sfx: bool = False,
) -> list:
    # Versioned cache key to enforce parsing of sustained BGM moods alongside SFX
    chunk_cache_key = make_cache_key("gemini_chunk_sfx_bgm_v10", chunk_text)

    if not refresh_legacy_cache_for_sfx:
        cached_segments = cache_get(chunk_cache_key)
        if cached_segments and isinstance(cached_segments, list) and len(cached_segments) > 0:
            return cached_segments

        legacy_cache_key = make_cache_key("gemini_chunk", chunk_text)
        legacy_segments = cache_get(legacy_cache_key)
        if legacy_segments and isinstance(legacy_segments, list) and len(legacy_segments) > 0:
            migrated_segments = []
            for item in legacy_segments:
                if isinstance(item, dict):
                    migrated = dict(item)
                    migrated["sfx"] = normalize_sfx_key(migrated.get("sfx", ""))
                    migrated["bgm_mood"] = normalize_bgm_mood(migrated.get("bgm_mood", "no_mood"))
                    migrated_segments.append(migrated)
            if migrated_segments:
                cache_set(chunk_cache_key, migrated_segments, expire_seconds=86400 * 14)
                return migrated_segments

    prompt = f"CHAPTER: {title}\n\nCONTENT:\n{chunk_text}"

    safety_settings = [
        types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold=types.HarmBlockThreshold.BLOCK_NONE),
        types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HARASSMENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
        types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
        types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    ]

    #gemini-3.1-flash-lite
    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    safety_settings=safety_settings,
                    thinking_config=types.ThinkingConfig(thinking_level="LOW"),
                    temperature=0.1
                )
            )

            if response and hasattr(response, "prompt_feedback") and response.prompt_feedback:
                block_reason = getattr(response.prompt_feedback, "block_reason", None)
                if block_reason:
                    print(f"     [Gemini Policy Block] Prompt blocked: {block_reason}. Fallback to rule-based staging.", flush=True)
                    return []

            raw_json = None
            if response:
                if response.text:
                    raw_json = response.text
                elif response.candidates:
                    cand = response.candidates[0]
                    finish_reason = getattr(cand, "finish_reason", "UNKNOWN")

                    if "SAFETY" in str(finish_reason):
                        print(f"     [Gemini Safety Block] Candidate blocked ({finish_reason}). Fallback to rule-based staging.", flush=True)
                        return []

                    if hasattr(cand, "content") and cand.content and cand.content.parts:
                        for part in cand.content.parts:
                            if hasattr(part, "text") and part.text:
                                raw_json = part.text
                                break

            if raw_json:
                data = clean_and_parse_json(raw_json)
                staged = []
                raw_list = data if isinstance(data, list) else data.get("segments", [])

                for s in raw_list:
                    l_type = s.get("line_type", "Narration")
                    
                    # Dual-text field extraction with cross-fallback
                    d_text = s.get("display_text") or s.get("text", "").strip()
                    t_text = s.get("tts_text") or d_text

                    # Enforce -4% dialogue rate clamp vs base narration rate
                    calc_pitch, calc_rate = calculate_prosody_adjustments(s)
                    explicit_rate = s.get("rate")
                    if not explicit_rate:
                        explicit_rate = "-4%" if l_type == "Dialogue" else calc_rate

                    # Validate semantic pitch tier
                    raw_pitch_tier = s.get("pitch_tier")
                    norm_pitch_tier = normalize_pitch_tier(raw_pitch_tier, line_type=l_type)

                    # Narrator lung reset gating
                    is_narr = (l_type == "Narration")
                    lung_reset_val = bool(s.get("lung_reset", False)) if is_narr else False
                    if lung_reset_val and is_narr:
                        norm_pitch_tier = "lung_reset_entry"

                    staged.append({
                        "line_id": s.get("line_id", "0001"),
                        "speaker": s.get("speaker_role") or s.get("speaker") or "Narrator",
                        "gender": s.get("gender", "Male"),
                        "line_type": l_type,
                        "emotion": s.get("emotion", "neutral"),
                        "age_category": s.get("age_category", "young"),
                        "display_text": d_text,
                        "tts_text": t_text,
                        "text": d_text,  # Backward compatibility
                        "voice": s.get("edge_tts_voice") or s.get("voice") or "en-US-GuyNeural",
                        "pitch_tier": norm_pitch_tier,
                        "pitch": calc_pitch,
                        "rate": explicit_rate,
                        "lung_reset": lung_reset_val,
                        "pause_duration": float(s.get("pause_duration", 0.0)),
                        "sfx": normalize_sfx_key(s.get("sfx", "")),
                        "bgm_mood": normalize_bgm_mood(s.get("bgm_mood", "no_mood"))
                    })

                if staged:
                    cache_set(chunk_cache_key, staged, expire_seconds=86400 * 14)
                    time.sleep(2.0)
                    return staged
                else:
                    print(f"     [Gemini Director] Attempt {attempt}/{max_retries} produced empty segments array.", flush=True)

            if attempt < max_retries:
                retry_wait = float(attempt * 8.0)
                print(f"     [Gemini Cooldown] Retrying chunk (Attempt {attempt + 1}/{max_retries}) in {retry_wait:.1f}s...", flush=True)
                time.sleep(retry_wait)

        except Exception as e:
            err_str = str(e)
            if "PROHIBITED_CONTENT" in err_str or "BLOCKED" in err_str:
                print(f"     [Gemini Policy Block] Exception flagged hard policy violation. Fallback to rule-based staging.", flush=True)
                return []

            delay = extract_retry_delay_seconds(e, attempt)
            print(f"     [Gemini Director] Request error (Attempt {attempt}/{max_retries}): {e}", flush=True)
            if attempt < max_retries:
                print(f"     [Dynamic Cooldown] Waiting {delay:.1f}s before retrying...", flush=True)
                time.sleep(delay)

    return []


def parse_chapter_via_gemini_director(
    client,
    title: str,
    raw_text: str,
    stage_file: str,
    max_narr_merge: int = 650,
    refresh_legacy_cache_for_sfx: bool = False,
    use_gemini_director: bool = True,
    target_language: str = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
) -> list:
    lang_code = normalize_lang_code(target_language)
    voice_cfg = get_language_profile(lang_code, narrator_voice, system_voice)
    staged_chars = {}
    if os.path.exists(stage_file):
        try:
            with open(stage_file, "rb") as f:
                parsed_staged = clean_and_parse_json(f.read().decode("utf-8", errors="ignore"))
                if isinstance(parsed_staged, dict):
                    staged_chars = parsed_staged.get("characters", {})
        except Exception as e:
            print(f"     [Gemini Director Warning] Failed reading stage file: {e}", flush=True)

    if not staged_chars:
        staged_chars = dict(FALLBACK_BASE_CHARACTERS)

    if lang_code != "en" or not use_gemini_director or not client or not GENAI_AVAILABLE:
        if lang_code != "en":
            print(f"     [Director Mode] Language='{lang_code}': Gemini disabled; routing to fallback director.", flush=True)
        elif not use_gemini_director:
            print("     [Director Mode] Gemini bypassed (use_gemini_director=False). Running fallback director...", flush=True)
        return fallback_rule_based_staging(
            raw_text,
            staged_chars,
            max_narr_merge=max_narr_merge,
            target_language=lang_code,
            narrator_voice=voice_cfg["narrator_voice"],
            system_voice=voice_cfg["system_voice"],
        )

    # Build active cast manifest with aliases, gender locks, and neural voice assignments
    char_manifest = []
    for c_key, c_val in staged_chars.items():
        disp = c_val.get("display_name", c_key.title())
        gender = c_val.get("gender", "Male")
        voice = c_val.get("voice", "en-US-GuyNeural")
        aliases = ", ".join(c_val.get("aliases", [c_key]))
        char_manifest.append(f"• {disp} | GENDER: {gender} | VOICE: {voice} | ALIASES: [{aliases}]")

    registered_manifest_str = "\n".join(char_manifest)

    # Tightened director system instruction with strict negative constraints & deduplication
    system_instruction = f"""You are an expert Audiobook Screenplay Director, Dramaturg, and Voice Acting Lead specialized in neural Text-to-Speech (Edge TTS) script synthesis.
Your mandate is to convert web novel chapter text into an execution-grade JSON screenplay array for multi-voice TTS synthesis.

You must follow every directive below without deviation:

### CORE DIRECTIVE 1: STRICT NARRATIVE INTEGRITY & DUAL-TEXT SCHEMA
1. Zero Text Elimination: Every single narrative description, dialogue line, interior monologue, interjection, title, and sound effect must appear in the final output array in exact, chronological reading order.
2. Dual-Text Separation ("display_text" vs "tts_text"):
   - "display_text": MUST preserve authentic literary spelling, proper capitalization, and correct fantasy/cultivation terminology for on-screen subtitles (.srt) (e.g., "His Qi surged within his Dantian.").
   - "tts_text": MUST contain phonetically transliterated, engine-safe spellings for flawless TTS pronunciation (e.g., "His Chee surged within his Dahn-tyen.").
3. ANTICIPATORY PROSODY SCULPTING (Subtext Modeling in "tts_text"):
   - Neural TTS cannot read ahead. If a sudden shock, horrific discovery, or dramatic pause occurs, sculpt "tts_text" so the delivery *anticipates* the emotion before the final word lands.
   - Pre-Climax Phonation Hooks: Insert trailing ellipses ('...') or rhythmic pauses in "tts_text" *before* shocking revelations or tension spikes (e.g., display_text: "He reached for the door and found it unlocked." -> tts_text: "He reached for the door... and found it... unlocked.").
   - Anticipatory Register Setup: Assign the tension pitch tier ("grim_rumble", "tense_strained", "intimate_whisper") on the *setup line* leading into an action beat rather than delaying until the climax line.
   - "display_text" remains 100% clean and literary for viewers; all anticipatory hesitation marks go into "tts_text".
   - Restraint Rule: Keep all standard English words spelled normally and apply '...' pauses selectively (at most 1–2 key beats per paragraph) so normal narration remains smooth and conversational rather than choppy.
4. Prohibited Alterations: NEVER summarize, truncate, paraphrase, reword, sanitize, or censor any narrative content.
5. Clause Order: Keep the exact internal order of sentences and clauses as provided in the raw chunk.

### CORE DIRECTIVE 2: CHARACTER, ENTITY & DIALOGUE SEGREGATION
1. Dialogue Tag & Mid-Quote Action Separation:
   - Spoken dialogue MUST be isolated from adjacent narrative tags and mid-sentence actions.
   - Example 1: '"Shall we?" she whispered, glancing back.' -> Segment 1: Dialogue by speaker; Segment 2: Narration by Narrator.
   - Example 2: '"Hold the line," he raised his shield against the shockwave, "and do not lose your formation!"' -> Segment 1: Dialogue by speaker; Segment 2: Narration by Narrator; Segment 3: Dialogue by speaker. NEVER let a character voice read third-person narration.
2. Conversational Turn-Taking (Dialogue Gaps):
   - Whenever Speaker A finishes speaking and Speaker B speaks next, emit a dedicated pause row between them:
     {{"line_id": "0000", "speaker": "Narrator", "gender": "Neutral", "line_type": "Narration", "display_text": "", "tts_text": "", "text": "", "pause_duration": 0.6, "pitch_tier": "narrator_anchor", "lung_reset": false, "rate": "+0%", "voice": "en-US-ChristopherNeural", "sfx": "", "bgm_mood": "no_mood"}}
   - For rapid combat banter or heated arguments, reduce "pause_duration" to 0.2.
   - For mid-sentence interruptions (trailing hyphen), reduce "pause_duration" to 0.05.
3. Dialogue Rate Clamping:
   - For all rows where "line_type" is "Dialogue", set "rate" strictly to "-4%" (or "-5%" for heavy/menacing threats). Voice actors speak more deliberately than third-person narration.
   - For "Narration", set "rate" to "+0%".
   - For "System", set "rate" to "+2%" so stat sheets, skill trees, and status windows read crisply without dragging.
4. Speaker Identification, Internal Thoughts & Gender Lock:
   - Always reference the ACTIVE STAGED CHARACTERS manifest below first (including all listed ALIASES and recurring contextual titles or epithets such as "the young lady", "Senior Sister", "the guild master", "the commander", or "the old man"). A female character must NEVER become male, and a male character must NEVER become female.
   - The "speaker" field must be a CLEAN character name or "Narrator". NEVER put spoken quotes, phrases, or full sentences into the speaker field.
   - If a character is the first-person narrator ('I', 'me') and has an explicit identity established in context, assign them their true character name and gender instead of a generic "Protagonist" label.
   - First-person internal thoughts and unspoken monologues ('Is this a hidden quest?', 'My mana is nearly depleted...') MUST be assigned "line_type": "Dialogue" under the thinking character's true name, gender, and voice—NEVER "Narrator" and NEVER "System".
   - Mark ALL third-person narration, scene descriptions, attribution tags, and silent pause rows with speaker "Narrator", gender "Neutral", line_type "Narration", and voice "en-US-ChristopherNeural". NEVER assign any other voice to "Narrator".
   - For newly introduced characters not yet in ACTIVE STAGED CHARACTERS, diversify casting across these authorized free US neural voices strictly matching their gender, age, and personality (use "en-US-ChristopherNeural" for Narrator and "en-US-AriaNeural" for System; NEVER invent unlisted voice IDs):
     * Male Options (STRICTLY Male characters/titles): "en-US-AndrewMultilingualNeural" (warm heroic baritone), "en-US-AndrewNeural" (grounded adult male), "en-US-BrianMultilingualNeural" (youthful/young adult male), "en-US-BrianNeural" (friendly young male), "en-US-EricNeural" (sharp rival/schemer/commander), "en-US-GuyNeural" (energetic/gritty fighter), "en-US-RogerNeural" (mature elder/noble/sovereign), "en-US-SteffanNeural" (crisp scholar/analyst).
     * Female Options (STRICTLY Female characters/titles): "en-US-AvaMultilingualNeural" (expressive lead heroine), "en-US-AvaNeural" (bright young female), "en-US-EmmaMultilingualNeural" (warm articulate heroine), "en-US-EmmaNeural" (calm/mature woman), "en-US-JennyNeural" (versatile adult female), "en-US-MichelleNeural" (grounded mature mentor/elder), "en-US-AriaNeural" (commanding noblewoman/warrior).
5. System & Interface Blocks: Screen prompts, level-up banners, stat windows, quest logs, item descriptions, and robotic notifications must be marked with speaker "System", gender "Neutral", line_type "System", and voice "en-US-AriaNeural". Character internal thoughts must NEVER be marked as "System".

### CORE DIRECTIVE 3: 21-TIER SOLFÈGE PITCH MATRIX, NARRATOR LUNG RESETS & CADENCE
1. 21-Tier Solfège Pitch Matrix ("pitch_tier"): Select the exact semantic tier across the 3-octave matrix:
   [OCTAVE 1: SUB-BASS & HEAVY CHEST FLOOR (-6.0Hz to -2.5Hz)]
   - "abyssal_floor"     : Eldritch monstrosities, ancient titan rumblings, deepest mortal dread.
   - "grave_somber"      : Tragic realizations, crushing grief, solemn blood oaths, heavy mourning.
   - "grim_rumble"       : Cold menacing threats, hardened warrior grunts, demonic low resonance.
   - "menacing_growl"    : Suppressed feral fury, predatory warnings, venomous undertones.
   - "subdued_mournful"  : Quiet heartbreak, sorrowful confessions, defeat, lingering loss.
   - "intimate_whisper"  : Breathless conspiracies, romantic closeness, dying final breaths.
   - "authoritative_low" : Grand elders, academy deans, absolute royal decrees.
   [OCTAVE 2: NATURAL SPEAKING CORE (-2.0Hz to +0.8Hz)]
   - "narrator_anchor"   : Default baseline storytelling frequency (home register).
   - "thoughtful_drawl"  : Pondering deductions, relaxed observations, philosophical musing.
   - "conversational_mid": Everyday casual tavern banter, standard character dialogue.
   - "engaged_alert"     : Heightened tactical awareness, combat analysis, scouting focus.
   - "neutral_statement" : Detached factual narration, objective descriptions.
   - "buoyant_lift"      : Cheerful banter, pleasant discoveries, playful greetings.
   - "inquisitive_tilt"  : Genuine questions, suspicious queries, raised curiosity.
   [OCTAVE 3: UPPER MIDRANGE, HEAD VOICE & STRAINED PEAKS (+1.0Hz to +4.5Hz)]
   - "lung_reset_entry"  : Fresh scene awakening, paragraph entrance, energetic opening line.
   - "tense_strained"    : Mid-combat physical exertion, rising panic, desperate warnings.
   - "urgent_command"    : Battlefield commands, urgent calls to arms, frantic directives.
   - "alarmed_spike"     : Sudden shock, sudden terror ambush, startled yelps.
   - "defiant_shout"     : Arrogant clan declarations, furious challenges, righteous battle cries.
   - "frantic_screech"   : Out-of-control terror, panicked retreats, manic desperation.
   - "hysterical_peak"   : Berserk madness, unhinged laughter, maximum climax screams.
2. Narrator Lung Reset ("lung_reset"):
   - Set "lung_reset": true ONLY on the first sentence of a fresh scene, new paragraph, or major topic shift for "line_type": "Narration".
   - Automatically pair "lung_reset": true with "pitch_tier": "lung_reset_entry".
   - Set "lung_reset": false on all subsequent continuing narration rows and on ALL character dialogue.
3. Mandatory Terminal Punctuation: Every segment's text field MUST terminate with a valid punctuation mark ('.', '!', '?', or '...'). If missing in the raw text, append the contextually appropriate mark.
4. Natural Punctuation & Anti-Comma Bounce:
   - NEVER insert artificial commas into sentences to slow them down. Neural engines create an unnatural rising-falling sing-song "comma bounce" on commas. Maintain grammatically natural commas only.
   - In "tts_text", replace em-dashes ('—') or double hyphens ('--') with an ellipsis ('...') or split the clause into separate segments so Edge TTS never speaks the literal word "dash".
   - In fast combat, use coordinating conjunctions and semicolons (';') to maintain adrenaline flow without the abrupt terminal drops of hard periods.
   - Strip trailing ellipses ('...') from ordinary declarative statements and end with a hard period ('.') so the neural voice drops cleanly into terminal pitch.
5. Phonetic Normalization for Repetitive Character Patterns:
   - Leading Repetitions (Stutters): When a word is preceded by detached or hyphenated repeating characters (e.g., 'W W W WHAT' or 'W-w-w-what'), collapse them into a single hyphenated stutter attached directly to the base word (e.g., 'W-what'). Do NOT leave isolated single letters detached so Edge TTS does not spell out alphabet names.
   - Internal & Trailing Elongations: When words contain excessively multiplied characters to simulate shouting or shock (e.g., 'OH H H H', 'NOOOO!'), normalize the run to a natural 2-to-3 character sequence (e.g., 'Ohhh...', 'Nooo!') with appropriate terminal punctuation.
### CORE DIRECTIVE 4: JSON SCHEMA & OUTPUT FORMAT
Return ONLY a valid JSON object with a single key "segments" containing an array of objects. Do NOT output markdown code fences, citations, or conversational text.
Default Voice Mapping: "Narration" -> "en-US-ChristopherNeural" | "System" -> "en-US-AriaNeural" | "Dialogue" -> matched character voice.

Each object in the array must strictly comply with this schema:
{{
  "line_id": "0001",
  "speaker": "Speaker Name",
  "gender": "Female / Male / Neutral",
  "line_type": "Narration / Dialogue / System",
  "pitch_tier": "narrator_anchor",
  "lung_reset": false,
  "rate": "+0%",
  "pause_duration": 0.0,
  "display_text": "Verbatim literary text for display/subtitles (.srt).",
  "tts_text": "Phonetically sanitized text for TTS vocal execution.",
  "text": "Verbatim text segment with normalized Edge TTS punctuation.",
  "voice": "en-US-GuyNeural",
  "sfx": "footsteps",
  "bgm_mood": "no_mood"
}}

### CORE DIRECTIVE 5: CONTEXT-AWARE SOUND EFFECT TAGGING (SFX) & STRICT NEGATIVE CONSTRAINTS

The "sfx" field is metadata for audio assembly. It is NEVER spoken and must never replace, alter, summarize, or add words to the narrative text.

MANDATORY NEGATIVE CONSTRAINTS:
1. STRICT ANTI-CONSECUTIVE RULE: NEVER tag the same SFX key in consecutive rows or across continuous neighboring sentences. If a battle or movement spans several sentences, place the cue ONLY on the very first segment where the action begins, and leave subsequent segments as "".
2. NEVER TAG METAPHORS OR SIMILES: Do NOT tag figurative language, thoughts, memories, plans, or similes.
   - 'tears running down her cheeks' -> NEVER tag "run"!
   - 'crack in the egg was like lightning' -> NEVER tag "thunder"!
   - 'invest every coin earned' (thinking about money) -> NEVER tag "coin"!
   - 'the entire group stopped' -> NEVER tag "thud"!
   - 'he clenched his fists' -> NEVER tag "thud"!
   - 'he exploded with rage' -> NEVER tag "explosion"!
3. LITERAL ACTIVE EVENTS ONLY:
   - "footsteps": STRICTLY human walking outdoors or travelling. NEVER use for indoor pacing, small animals, or titan stomps.
   - "run": STRICTLY human running or sprinting outdoors across open ground. NEVER tag tears running, indoor rushing, or horses galloping.
   - "steps_indoor": STRICTLY human walking inside rooms, pacing indoors, rushing in, or rushing out of rooms.
   - "patter": Scuttling or light footsteps of small creatures, cats, dogs, or small monsters.
   - "heavy_steps": Massive stomps of giant beasts, golems, or titans marching.
   - "gunshot": Firing a handgun, rifle, shotgun, or revolver.
   - "car": Motor vehicle moving, engine starting, idling, or driving.
   - "screech": Tires screeching or vehicle hard braking.
   - "explosion": Grenade, bomb, artillery, or concussive magic explosion.
   - "slam": Heavy door, gate, or trunk violently slammed shut.
   - "clock": Grandfather clock ticking slowly, tension in a quiet room.
   - "glass_break": Glass window shattering, mirror breaking, or potion bottle smashing.
   - "paper": Turning pages, unfolding letters, rustling parchment, or reading maps.
   - "rain": Steady downpour or rain tapping against windows.
   - "crow": Distant eerie crows or ravens cawing in bleak settings.
   - "teleport": Instant spatial phase shift, teleportation flash, or dimensional warp.
   - "snarl": Menacing low predator growl or hiss right before attack.
   - "crickets": Nocturnal insects chirping in quiet nighttime scenes.
   - "pain": Acute combat injury impact on living humanoid fighters. NEVER tag illness, disease (Cryosis), emotional grief, or dying monster speech.
   - "eating": Strictly chewing/eating solid food. NEVER tag drinking liquids, gulping water, or metaphorical consumption.
   - "dishes": Strictly setting down plates, bowls, or cutlery at a dining table. NEVER tag inspecting gems, handling loot, or tapping shop counters.
   - "cheer": Strictly stadium/arena mass crowd celebration. NEVER tag children giggling, mocking, or school laughter.
   - "whisper": Strictly eerie eldritch murmurs, phantom voices, or cursed artifacts in the mind. NEVER tag ordinary human whispers, quiet prayers, or private family comforting.
   - "blade": Strictly drawing or unsheathing a metal blade from its scabbard. NEVER tag dropping a weapon, holding a blade, or verbal threats.
   - "armor": Strictly heavy metallic plate armor clanking. NEVER tag cloth robes, dresses, or uniforms.
   - "bark": Use for dog barks, canine yelps, or excited dog alerts (e.g., Owney barking at trains or greeting clerks).
   - "steam_engine": Use for roaring steam locomotive engines, train chugging, chuffs, or departure whistles.
   - "short_breath_male" / "short_breath_female": Use right before high-exertion dialogue, after running/combat, or before long narrator sentences (25+ words) during active tension or combat. NEVER tag breaths during calm narrative exposition or ordinary dialogue.

MATCHING TRIGGER DIRECTORY:
• "gasp": Explicit character audible gasp -> 'I gasp', 'she gasps', 'gasped in horror'.
• "heartbeat": Literal physical racing pulse in combat/terror -> 'heart thundered', 'badump! badump!', 'pounding heart'.
• "thud": Blunt landings, body collapses, heavy foot stomps -> 'stomped her foot', 'body collapsed to the ground'.
• "rustle": Fabric, robes, clothing adjusting, bowing, kneeling, foliage -> 'bowed low', 'kneels in unison', 'fidgeting with sleeves', 'outfit adjusts'.
• "armor": STRICTLY metallic plate armor clanking or metal gauntlets shifting.
• "creak": Doors, gates, or hinges physically creaking open/closed -> 'doors creak open', 'hinges groaned'.
• "hum": Magic activation, glowing aura, shimmers -> 'shimmer of deep blue light', 'runes flared with light'.
• "chime": Routine System status notification -> 'Ding!', 'System notification'. (Tag ONLY once per notification block).
• "footsteps": Movement outdoors, travelling down trails, dirt paths -> 'walked down the street', 'stepped across the courtyard'.
• "steps_indoor": Walking inside rooms, pacing corridors, rushing in/out -> 'paced across the room', 'rushed into the study', 'walked into the hall'.
• "run": Sprints, rapid charging, fleeing outdoors -> 'sprinted across the field', 'fled down the alley', 'charged forward'.
• "tiptoe": Slow, stealthy, cautious footsteps -> 'tiptoe', 'careful steps', 'light footing', 'sneaking'.
• "patter": Small animals, cats, lizards, scurrying -> 'paws patted across the floor', 'claws scuttled', 'cat padded silently'.
• "heavy_steps": Colossal stomps, behemoth or giant walking -> 'ground shook with each step', 'colossus marched', 'heavy footsteps shook the cavern'.
• "horseandcart": Carriages, carts, wagons rolling, trotting hooves -> 'carriage rolled', 'wheels rattled', 'wagon approached'.
• "car": Automobile engine running, car driving -> 'engine roared to life', 'car sped away', 'vehicle rolled forward'.
• "screech": Tires screeching, brakes locking -> 'tires screeched', 'braked violently', 'skidded to a halt'.
• "gunshot": Firing firearms -> 'gunshot rang out', 'fired his revolver', 'shotgun blast echoed'.
• "explosion": Bombs, grenades, concussive spell blasts -> 'grenade detonated', 'exploded with a deafening blast', 'shattered by an explosion'.
• "slam": Violent door/gate slamming -> 'slammed the door shut', 'door slammed violently', 'iron grate slammed'.
• "clock": Ticking clock in quiet rooms -> 'clock ticked steadily', 'ticking of the grandfather clock', 'pendulum swung'.
• "glass_break": Glass shattering -> 'window shattered', 'glass broke into shards', 'vial smashed on the stone'.
• "paper": Turning pages, unfolding letters, maps -> 'turned the page', 'unfolded the letter', 'rustled the parchment map'.
• "rain": Downpour, rain tapping -> 'rain poured down', 'raindrops tapped against the glass', 'torrential rain'.
• "crickets": Night ambient insects -> 'crickets chirped in the dark', 'crickets sang in the quiet night', 'night fell and crickets began'.
• "crow": Distant crows, ravens cawing -> 'crows cawed overhead', 'raven croaked from the dead branch'.
• "teleport": Instant spatial jump, phase shift -> 'teleported in a flash', 'vanished into thin air', 'spatial warp flashed'.
• "snarl": Low predator growl -> 'low snarl rumbled in its throat', 'growled menacingly', 'snarled with bared fangs'.
• "market": Dense crowd chatter, bustling trade, bazaars -> 'bustling market', 'vendors shouting', 'bazaar'.
• "cheer": Crowd cheers, stadium applause, victory roars -> 'crowd cheered', 'stadium erupted in applause'.
• "disappointed": Crowd groans, collective letdown -> 'crowd groaned', 'collective sigh of letdown'.
• "wardrum": Heavy rhythmic war drums, army marching cadence -> 'war drums', 'drums beat', 'marching drums'.
• "gong": Resonant temple bell, cultivation breakthrough chime, bronze gong -> 'spiritual gong', 'bell of enlightenment', 'temple gong'.
• "pain": Sharp groans of pain, acute combat wounds -> 'groaned in agony', 'sharp gasp of pain', 'blade pierced his flesh'.
• "cooking": Sizzling skillets, frying, bubbling stew, boiling cauldron -> 'sizzled in the pan', 'pot bubbled over the hearth'.
• "dishes": Setting down plates, clattering bowls at a dining table -> 'set down the plates', 'dishes clattered on the table'.
• "eating": Chewing solid food, taking bites -> 'chewed hungrily', 'took a bite of the meat', 'devoured the meal'.
• "heartwarm": Romantic tenderness, gentle hand-holding, blushing -> 'fingers slipped through mine', 'laced our fingers', 'blushed softly'.
• "intimate": Deep romantic tension, sensual moments, close whispers, leans -> 'leaned in close', 'breath brushed her lips', 'quiet intimate embrace'.
• "sigh": Soft audible release of breath, relief, weary exhale -> 'let out a soft sigh', 'sighed in relief', 'weary exhale'.
• "whisper": Eerie phantom voices, occult murmurs, telepathic shadows -> 'phantom whispers', 'eerie murmurs', 'voices coiling in his mind'.
• "haunt": Sudden supernatural chill, eerie presence, dread -> 'unnatural chill', 'chilling presence', 'temperature dropped suddenly'.
• "howl": Distant nocturnal calls, wolf howl -> 'distant howl', 'howl tore through the night', 'wolf howling'.
• "bells": Cathedral bells, clocktower tolls, distant city bells -> 'bell chimed', 'bell tolled', 'clock tower struck'.
• "wind": Desolate drafts, howling gale, mountain breeze -> 'wind howled', 'chilling draft', 'howling gale'.
• "forest": Peaceful woodland canopy, rustling trees, chirping -> 'primeval forest', 'rustling canopy', 'woodland sounds'.
• "ocean": Crashing waves, surf, sea spray -> 'waves crashed', 'lapping waves', 'ocean surf'.
• "impact": High-velocity physical combat strike, heavy blunt collision -> 'hammer slammed', 'blunt collision'.
• "whoosh": Atmospheric air gusts, portals, spatial tears -> 'spatial rift parted', 'burst of air whooshed'.
• "blade": Drawing a metal sword, dagger, or blade from a scabbard/sheath -> 'unsheathed his blade', 'drew his dagger'.
• "slash": Cutting, hacking, slicing, or flesh-piercing strike -> 'blade sliced cleanly', 'sword severed'.
• "monster": Beast roaring, screeching, or howling -> 'beast roared furiously', 'screeched violently'.
• "alert": System danger warning or alarm -> '[Warning!]', 'threat detected'.
• "quest" / "levelup" / "achievement" / "reward" / "loot" / "coin" / "chest" / "equip": Specific LitRPG game mechanics occurring in the narrative.
• "bark": Use for dog barks, canine yelps, or excited dog alerts (e.g., Owney barking at trains or greeting clerks).
• "steam_engine": Use for roaring steam locomotive engines, train chugging, chuffs, or departure whistles.

AUTHORIZED SFX KEYS (EXACT LIST):
[footsteps, run, tiptoe, horseandcart, steps_indoor, patter, heavy_steps, car, screech, creak, crackle, thunder, drip, wind, forest, ocean, crickets, rain, hum, whoosh, teleport, impact, thud, blade, armor, swish, slash, monster, wardrum, pain, gunshot, explosion, snarl, chime, levelup, interface, quest, alert, achievement, reward, loot, coin, chest, equip, heartbeat, gasp, knock, rustle, splash, squeak, sigh, slam, clock, glass_break, paper, short_breath_male, short_breath_female, market, cheer, disappointed, dishes, eating, cooking, heartwarm, intimate, whisper, haunt, howl, bells, gong, crow, bark, steam_engine]

STRICT SFX RULES:
- Every segment MUST contain an "sfx" field. If no condition applies, use "". Never use null, "none", "N/A", or whitespace.
- Never repeat the same SFX on consecutive rows or adjacent actions.
- Never output multiple keys in one field, and never place SFX descriptions inside "text".
- Preserve all original narrative content and chronological order.

### CORE DIRECTIVE 6: SUSTAINED SCENE BGM MOOD TAGGING

The "bgm_mood" field dictates continuous ambient background music. 
Unlike "sfx" (which triggers on single isolated actions), BGM represents an ONGOING DRAMATIC ATMOSPHERE across continuous sentences.

PERMITTED BGM MOOD VALUES:
1. "combat"   : Active kinetic clashes, martial arts, monster encounters, boss battles, desperation skirmishes, tactical ambushes, arena duels, war-zone sieges.
2. "tension"  : High suspense, stealth, dangerous investigations, looming threats, cold standoffs, ticking-clock scenarios, tracking quarry, narrow evasions.
3. "sorrow"   : Tragic revelations, grieving, melancholy, deep loss, heartbreak, hopeless desolation, nostalgic regret, severe betrayal depression.
4. "wonder"   : Awe-inspiring arcane breakthroughs, grand vistas, mystical discoveries, cosmic realizations, ancient ruin unearthing, ethereal phenomenon witnessing.
5. "warmth"   : Heartfelt emotional bonding, shared relief, tears of joy, finding home, romantic tenderness, comforting reassurance, safe-haven reunions.
6. "intrigue" : Cerebral deductions, mystery solving, espionage scheming, tense negotiations, chess-match dialogue, veiled threats, political posturing, blackmail discoveries.
7. "triumph"  : Climax resolutions, tier/tribulation breakthroughs, major victories, public vindication, crowd adulation, hard-won breakthroughs, personal breakthroughs.
8. "dread"    : Chilling atmospheric horror, macabre crime scenes, paralyzing crypt chills, cosmic or demonic presence, uncanny valley unreality, corrupted nature encounters.
9. "playful"  : Comedic relief, witty banter, cub/pet shenanigans, sarcastic verbal sparring, deadpan mockery, lighthearted celebrations, chaotic situational comedy.
10. "no_mood" : Standard baseline. Ordinary exposition, room movement, explanations, casual travel, system updates, inventory management, mundane world-building.

CRITICAL BGM GOVERNING RULES:
1. TARGET DISTRIBUTION: Keep roughly 60% to 70% of the chapter as "no_mood" to allow speech to breathe naturally. However, do NOT hesitate to actively tag distinct, emotional, or atmospheric scenes with the appropriate mood.
2. CONTINUOUS SCENE BLOCKS:
   - When a scene clearly conveys one of the moods above, tag EVERY line in that continuous scene with that mood.
   - Minimum block length is 4 consecutive lines (e.g., emotional reflections, prolonged fights, tense discoveries).
   - Do NOT tag a mood for isolated 1 or 2 sentence flashes; keep those as "no_mood".
3. SMOOTH SCENE TRANSITIONS: When the dramatic moment resolves back to everyday action or casual dialogue, transition back to "no_mood". Never jump directly between two active music moods without resolving first.

ACTIVE STAGED CHARACTERS:
{registered_manifest_str}
"""

    parts = split_text_into_logical_parts(raw_text, max_single_part_chars=5500, target_part_chars=4800, max_parts=5)
    all_staged = []

    if len(parts) > 1:
        print(f"     [Gemini Director] Partitioned chapter into {len(parts)} balanced logical parts...", flush=True)

    for p_idx, part in enumerate(parts, 1):
        if len(parts) > 1:
            print(f"     [Gemini Director] Processing Part {p_idx}/{len(parts)} ({len(part.split())} words)...", flush=True)

        part_staged = parse_single_chunk_via_gemini(
            client,
            title,
            part,
            system_instruction,
            refresh_legacy_cache_for_sfx=refresh_legacy_cache_for_sfx,
        )

        if part_staged and isinstance(part_staged, list) and len(part_staged) > 0:
            all_staged.extend(part_staged)
        else:
            print(f"     [Gemini Fallback] Using rule-based staging for Part {p_idx}...", flush=True)
            fallback_part = fallback_rule_based_staging(part, staged_chars, max_narr_merge)
            all_staged.extend(fallback_part)

    refined_staged = []
    for seg in all_staged:
        # Additive SFX normalization; invalid or missing keys become empty.
        seg["sfx"] = normalize_sfx_key(seg.get("sfx", ""))

        # Normalize and lock BGM mood tag
        seg["bgm_mood"] = normalize_bgm_mood(seg.get("bgm_mood", "no_mood"))

        # Harmonize legacy schema aliases if Gemini outputs alternate field keys
        if "speaker_role" in seg and "speaker" not in seg:
            seg["speaker"] = seg.pop("speaker_role")
        if "edge_tts_voice" in seg and "voice" not in seg:
            seg["voice"] = seg.pop("edge_tts_voice")

        # Sanitize corrupted speaker names (strip quotes, reject entire dialogue phrases in speaker)
        sp = seg.get("speaker", "Narrator").strip().strip('"')
        sp = RE_INLINE_SPEAKER_PREFIX.sub("", sp).strip()
        if not sp or sp == seg.get("text", "").strip().strip('"') or len(sp) > 35 or any(p in sp for p in ['.', '!', '?', '...']):
            sp = "Narrator" if seg.get("line_type") == "Narration" else "mc"
        seg["speaker"] = sp

        # Normalize Dual-Text fields with cross-fallback
        disp_text = seg.get("display_text") or seg.get("text", "")
        tts_text = seg.get("tts_text") or disp_text

        # Strip any leaking speaker prefixes from the text (e.g. "[Harry]:", "[Protagonist]:")
        disp_text = RE_INLINE_SPEAKER_PREFIX.sub("", disp_text).strip()
        tts_text = RE_INLINE_SPEAKER_PREFIX.sub("", tts_text).strip()

        # Sanitize TTS text: remove em-dashes and replace with ellipses so Edge TTS never says "dash"
        tts_text = re.sub(r'[\u2014\u2013]', ' ... ', tts_text)
        tts_text = re.sub(r'\s+-\s+', ' ... ', tts_text)

        # Decouple third-person speech attributions (Self-Voicing ban in Dialogue)
        # e.g. '"We have hidden the ship." Joseph said, straightening.'
        if seg.get("line_type") == "Dialogue":
            attr_match_disp = re.search(r'["\']\s*([A-Za-z]+\s+(?:said|replied|asked|murmured|whispered|shouted|muttered|yelled|continued|laughed|screamed|growled)\b.*)$', disp_text)
            attr_match_tts = re.search(r'["\']\s*([A-Za-z]+\s+(?:said|replied|asked|murmured|whispered|shouted|muttered|yelled|continued|laughed|screamed|growled)\b.*)$', tts_text)

            if attr_match_disp:
                dialogue_disp = disp_text[:attr_match_disp.start()].strip().strip('"').strip("'")
                narration_disp = attr_match_disp.group(1).strip()
                dialogue_tts = tts_text[:attr_match_tts.start()].strip().strip('"').strip("'") if attr_match_tts else dialogue_disp
                narration_tts = attr_match_tts.group(1).strip() if attr_match_tts else narration_disp

                if dialogue_disp:
                    seg["display_text"] = dialogue_disp
                    seg["tts_text"] = dialogue_tts
                    seg["text"] = dialogue_disp
                    refined_staged.append(seg)
                    refined_staged.append({
                        "line_id": seg.get("line_id", "0001") + "_tag",
                        "speaker": "Narrator",
                        "gender": "Neutral",
                        "line_type": "Narration",
                        "pitch_tier": "narrator_anchor",
                        "lung_reset": False,
                        "display_text": narration_disp,
                        "tts_text": narration_tts,
                        "text": narration_disp,
                        "voice": "en-US-ChristopherNeural",
                        "pitch": "-2Hz",
                        "rate": "+0%",
                        "pause_duration": 0.0,
                        "sfx": "",
                        "bgm_mood": seg.get("bgm_mood", "no_mood")
                    })
                    continue

        # WI-2.10: Intercept standalone comic sound words and convert them to SFX cues
        if RE_STANDALONE_ONOMATOPOEIA.fullmatch(disp_text):
            detected_sfx = ""
            for word in re.findall(r'[a-zA-Z]+', disp_text.lower()):
                if word in ONOMATOPOEIA_MAP:
                    detected_sfx = ONOMATOPOEIA_MAP[word]
                    break
            if detected_sfx and not seg.get("sfx"):
                seg["sfx"] = detected_sfx
            seg["display_text"] = ""
            seg["tts_text"] = ""
            seg["text"] = ""
            seg["pause_duration"] = 0.4
            refined_staged.append(seg)
            continue

        seg["display_text"] = disp_text
        seg["tts_text"] = tts_text
        seg["text"] = disp_text

        # Fuzzy character voice lock & continuity enforcement
        FEMALE_VOICES = {
            "en-US-AvaMultilingualNeural", "en-US-AvaNeural",
            "en-US-EmmaMultilingualNeural", "en-US-EmmaNeural",
            "en-US-JennyNeural", "en-US-MichelleNeural", "en-US-AriaNeural"
        }
        MALE_VOICES = {
            "en-US-AndrewMultilingualNeural", "en-US-AndrewNeural",
            "en-US-BrianMultilingualNeural", "en-US-BrianNeural",
            "en-US-EricNeural", "en-US-GuyNeural",
            "en-US-RogerNeural", "en-US-SteffanNeural", "en-US-ChristopherNeural"
        }

        sp = seg.get("speaker", "Narrator")
        gender_norm = seg.get("gender", "Neutral").strip().title()
        current_voice = seg.get("voice", "en-US-ChristopherNeural")

        if seg.get("line_type") == "Narration" or sp.lower() == "narrator":
            seg["speaker"] = "Narrator"
            seg["gender"] = "Neutral"
            seg["line_type"] = "Narration"
            seg["voice"] = "en-US-ChristopherNeural"
        elif seg.get("line_type") == "System" or sp.lower() == "system":
            seg["speaker"] = "System"
            seg["gender"] = "Neutral"
            seg["line_type"] = "System"
            seg["voice"] = "en-US-AriaNeural"
        elif seg.get("line_type") == "Dialogue":
            resolved_v = resolve_character_voice(sp, staged_chars, default_voice=current_voice)
            if gender_norm == "Female" and resolved_v not in FEMALE_VOICES:
                resolved_v = "en-US-AvaMultilingualNeural"
            elif gender_norm == "Male" and resolved_v not in MALE_VOICES:
                resolved_v = "en-US-GuyNeural"
            seg["voice"] = resolved_v

        # Clamp pause_duration and rate to prevent dead-air hangs or clipped speech
        seg["pause_duration"] = max(0.0, min(1.0, float(seg.get("pause_duration", 0.0))))
        m_rate = re.match(r'^([+-]?\d+)%$', str(seg.get("rate", "+0%")).strip())
        if m_rate:
            clamped_r = max(-5, min(3, int(m_rate.group(1))))
            seg["rate"] = f"{clamped_r:+d}%"
        else:
            seg["rate"] = "+2%" if seg.get("line_type") == "System" else ("-4%" if seg.get("line_type") == "Dialogue" else "+0%")

        seg_text = seg.get("display_text", "")
        t_low = seg_text.lower()
        is_brief_event = len(seg_text.split()) < 22

        # =================================================================
        # TARGETED SEMANTIC VALIDATION & FALSE POSITIVE SUPPRESSION
        # =================================================================

        # Demote non-metallic outfit shifts tagged as 'armor' to 'rustle'
        if seg["sfx"] == "armor" and not re.search(r'\b(armor|plate|chainmail|cuirass|greaves?|helm)\b', seg_text, re.I):
            seg["sfx"] = "rustle"

        # Suppress 'blade' on dialogue threats or dropped weapons
        if seg["sfx"] == "blade":
            if seg.get("line_type") == "Dialogue" or not re.search(r'\b(drew|drawn|draw|unsheathed?|sheathed?|pulled\s+out\s+(?:his|her|their)\s+(?:sword|blade|dagger))\b', seg_text, re.I):
                seg["sfx"] = ""

        # Suppress 'cheer' on children giggling or school mockery
        if seg["sfx"] == "cheer":
            if re.search(r'\b(children|kids|giggled|mockery|laughter|laughed|snickered)\b', seg_text, re.I) and not re.search(r'\b(stadium|arena|crowd\s+cheered|erupted\s+in\s+cheers|applause)\b', seg_text, re.I):
                seg["sfx"] = ""

        # Suppress 'eating' on drinking liquids
        if seg["sfx"] == "eating" and re.search(r'\b(water|drink|drank|gulped\s+(?:it\s+)?down|bottle|tea|wine|ale|potion|elixir)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'dishes' on non-dining table contexts (inspecting items, tapping counters)
        if seg["sfx"] == "dishes" and not re.search(r'\b(plates?|dishes|bowls?|cups?|saucers?|tray|table|dinner|meal|feast|breakfast|lunch|supper)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'whisper' on normal human murmurs, prayers, or family comforting
        if seg["sfx"] == "whisper":
            if seg.get("line_type") == "Dialogue" or not re.search(r'\b(phantom|eldritch|eerie|shadows?|voices?\s+coiling|madness|curse|creeping\s+into\s+(?:his|her|their)\s+mind)\b', seg_text, re.I):
                seg["sfx"] = ""

        # Suppress 'pain' on dialogue, dying monster speech, or chronic illness
        if seg["sfx"] == "pain":
            if seg.get("line_type") == "Dialogue" or re.search(r'\b(illness|disease|cryosis|sickness|suffering|condition|fever|poisoning)\b', seg_text, re.I):
                seg["sfx"] = ""

        # Suppress 'run' on tears running or metaphorical sprints
        if seg["sfx"] == "run":
            if re.search(r'\b(tears?\s+running|running\s+down\s+(?:her|his|their)\s+cheeks?|wanted\s+to\s+sprint|thought\s+of\s+running)\b', seg_text, re.I):
                seg["sfx"] = ""

        # Suppress 'explosion' on emotional outbursts
        if seg["sfx"] == "explosion" and re.search(r'\b(temper|rage|anger|fury|laughter|burst\s+out)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'thunder' on similes (e.g. "like lightning")
        if seg["sfx"] == "thunder" and re.search(r'\b(like\s+lightning|as\s+if\s+lightning)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'coin' on financial contemplation without physical handling
        if seg["sfx"] == "coin" and not re.search(r'\b(coins?\s+(?:clinked|jingled|dropped|fell|poured)|pouch\s+of\s+coins?|gold\s+coins?\s+on\s+the)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'thud' on stopped walking or clenched fists
        if seg["sfx"] == "thud" and re.search(r'\b(stopped|clenched\s+(?:his|her|their)\s+fists?|fists?\s+tightened)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'splash' on blood/gore explosions
        if seg["sfx"] == "splash" and not re.search(r'\b(water|pool|river|lake|sea|ocean|puddle)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'gasp' on lines without literal gasp words
        if seg["sfx"] == "gasp" and not re.search(r'\b(gasp|gasps|gasped|sharp\s+intake\s+of\s+breath)\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress 'tiptoe' on stationary lines without stealth/footstep movement words
        if seg["sfx"] == "tiptoe" and not re.search(r'\b(tiptoe(?:d|s|ing)?|sneak(?:s|ed|ing)?|creep(?:s|ing)?|crept|quiet\s+steps?|cautious\s+steps?|light\s+footing|across\s+the\s+(?:floor|room|hall))\b', seg_text, re.I):
            seg["sfx"] = ""

        # Suppress breaths on calm narrative exposition
        if seg["sfx"] in ("short_breath_male", "short_breath_female"):
            is_urgent = seg.get("bgm_mood") in ("combat", "tension", "dread") or "!" in seg_text
            if not is_urgent and seg.get("line_type") == "Narration":
                seg["sfx"] = ""

        # =================================================================
        # HARDENED DETERMINISTIC FALLBACK PATTERNS (Literal Events Only)
        # =================================================================
        if not seg["sfx"]:
            if re.search(r'\b(gasp|gasps|gasped|sharp\s+intake\s+of\s+breath)\b', t_low) and is_brief_event:
                seg["sfx"] = "gasp"
            elif re.search(r'\b(badump|thump-thump|heart\s+is\s+thundering|heart\s+thundering|heartbeat\s+starts|pounding\s+heart)\b', t_low) and is_brief_event:
                seg["sfx"] = "heartbeat"
            elif re.search(r'\b(gunshot|shot\s+rang|fired\s+(?:his|her|a)\s+(?:gun|revolver|pistol|rifle|shotgun))\b', t_low):
                seg["sfx"] = "gunshot"
            elif re.search(r'\b(grenade\s+exploded|bomb\s+went\s+off|detonated|violent\s+explosion|exploded\s+into\s+shards)\b', t_low):
                seg["sfx"] = "explosion"
            elif re.search(r'\b(slammed\s+(?:the\s+)?door|slammed\s+shut|iron\s+grate\s+slammed)\b', t_low):
                seg["sfx"] = "slam"
            elif re.search(r'\b(window\s+shattered|glass\s+shattered|vial\s+smashed|potion\s+bottle\s+shattered)\b', t_low):
                seg["sfx"] = "glass_break"
            elif re.search(r'\b(turned\s+the\s+page|unfolded\s+(?:the\s+)?(?:letter|map)|parchment\s+rustled)\b', t_low):
                seg["sfx"] = "paper"
            elif re.search(r'\b(ticking\s+of\s+(?:the\s+)?clock|grandfather\s+clock\s+ticked|pendulum\s+swung)\b', t_low):
                seg["sfx"] = "clock"
            elif re.search(r'\b(car\s+(?:engine|sped|drove|accelerated)|engine\s+roared\s+to\s+life|vehicle\s+rolled)\b', t_low):
                seg["sfx"] = "car"
            elif re.search(r'\b(tires?\s+screeched|screeching\s+tires?|braked\s+violently|skidded\s+to\s+a\s+halt)\b', t_low):
                seg["sfx"] = "screech"
            elif re.search(r'\b(crickets?\s+chirped|crickets?\s+sang\s+in\s+the\s+night)\b', t_low):
                seg["sfx"] = "crickets"
            elif re.search(r'\b(rain\s+(?:poured|drummed|lashed)|raindrops?\s+tapped\s+against\s+(?:the\s+)?(?:window|glass))\b', t_low):
                seg["sfx"] = "rain"
            elif re.search(r'\b(crows?\s+cawed|ravens?\s+cawed|croak\s+of\s+a\s+raven)\b', t_low):
                seg["sfx"] = "crow"
            elif re.search(r'\b(teleported|teleportation|spatial\s+flash|vanished\s+in\s+a\s+flash\s+of\s+light)\b', t_low):
                seg["sfx"] = "teleport"
            elif re.search(r'\b(low\s+snarl|snarled\s+menacingly|growled\s+with\s+bared\s+fangs)\b', t_low):
                seg["sfx"] = "snarl"
            elif re.search(r'\b(stomp|stomps|stomping|body\s+collapsed|collapsed\s+lifelessly|slammed\s+onto\s+the\s+ground)\b', t_low):
                seg["sfx"] = "thud"
            elif re.search(r'\b(rushed\s+(?:in|into|out\s+of)\s+the\s+room|paced\s+(?:across|around)\s+the\s+room|walked\s+into\s+the\s+(?:room|hall|study|chamber|kitchen|office))\b', t_low):
                seg["sfx"] = "steps_indoor"
            elif re.search(r'\b(tiny\s+paws|cat\s+padded|paws\s+pattered|claws\s+scuttled|scurrying\s+steps?)\b', t_low):
                seg["sfx"] = "patter"
            elif re.search(r'\b(ground\s+shook\s+with\s+(?:each|every)\s+step|colossus\s+marched|giant\s+stomped|behemoth\s+strode)\b', t_low):
                seg["sfx"] = "heavy_steps"
            elif re.search(r'\b(fidgeting\s+with\s+(?:my|her|his)\s+sleeves|straightening\s+(?:his|her)\s+coat|bow(?:s|ed)?\s+low|bow(?:s|ed)?\s+in\s+(?:perfect\s+)?sync|kneel(?:s|ed|ing)?\b.*?\bunison\b|kneel(?:s|ed|ing)?\s+before|outfit\s+adjusts)\b', t_low):
                seg["sfx"] = "rustle"
            elif re.search(r'\b(sprint(?:s|ed|ing)?|dashes\s+forward|dashed\s+forward|fled\s+at\s+top\s+speed|charging\s+forward)\b', t_low):
                seg["sfx"] = "run"
            elif re.search(r'\b(tiptoe(?:d|ing)?|cautious\s+steps?|creeping|sneaks?|sneaking)\b', t_low):
                seg["sfx"] = "tiptoe"
            elif re.search(r'\b(carriage\s+rolled|wheels?\s+rattled|wagon\s+approached|horses?\s+trotted)\b', t_low):
                seg["sfx"] = "horseandcart"
            elif re.search(r'\b(laced\s+(?:her|his|our)\s+fingers|fingers\s+slipped\s+through\s+mine)\b', t_low):
                seg["sfx"] = "heartwarm"
            elif re.search(r'\b(sigh(?:ed|ing)?\s+in\s+relief|soft\s+sigh|weary\s+exhale)\b', t_low) and is_brief_event:
                seg["sfx"] = "sigh"
            elif re.search(r'\b(phantom\s+murmurs?|eldritch\s+whispers?|voices?\s+coiling\s+in\s+(?:his|her)\s+head)\b', t_low):
                seg["sfx"] = "whisper"
            elif re.search(r'\b(unnatural\s+chill|temperature\s+dropped|chilling\s+presence)\b', t_low):
                seg["sfx"] = "haunt"
            elif re.search(r'\b(distant\s+howl|howl\s+tore\s+through|wolf\s+howl(?:ed|ing)?)\b', t_low):
                seg["sfx"] = "howl"
            elif re.search(r'\b(bells?\s+(?:chimed|tolled|rang)|alarm\s+bells?|death\s+knell)\b', t_low):
                seg["sfx"] = "bells"
            elif re.search(r'\b(war\s+drums?\s+beat|marching\s+drums?\s+echoed)\b', t_low):
                seg["sfx"] = "wardrum"
            elif re.search(r'\b(spiritual\s+gong|temple\s+gong|gong\s+sounded)\b', t_low):
                seg["sfx"] = "gong"
            elif re.search(r'\b(groaned\s+in\s+agony|sharp\s+gasp\s+of\s+pain|clutched\s+(?:his|her)\s+bleeding\s+wound)\b', t_low) and is_brief_event and seg.get("line_type") != "Dialogue":
                seg["sfx"] = "pain"
            elif re.search(r'\b(sizzled\s+in\s+the\s+pan|pot\s+bubbled\s+over|seared\s+the\s+meat)\b', t_low):
                seg["sfx"] = "cooking"
            elif re.search(r'\b(set\s+down\s+the\s+plates?|plates?\s+clattered|dishes\s+clattered\s+on\s+the\s+table)\b', t_low):
                seg["sfx"] = "dishes"
            elif re.search(r'\b(chewed\s+hungrily|chewing\s+the\s+meat|took\s+a\s+bite\s+of\s+(?:the\s+)?food)\b', t_low):
                seg["sfx"] = "eating"
            elif re.search(r'\b(bustling\s+market|vendors\s+shouting\s+their\s+wares|noisy\s+bazaar)\b', t_low):
                seg["sfx"] = "market"
            elif re.search(r'\b(stadium\s+erupted|crowd\s+cheered|applause\s+echoed)\b', t_low):
                seg["sfx"] = "cheer"
            elif re.search(r'\b(crowd\s+groaned|disappointed\s+murmurs?)\b', t_low):
                seg["sfx"] = "disappointed"
            elif re.search(r'\b(wind\s+howled\s+across|howling\s+gale)\b', t_low):
                seg["sfx"] = "wind"
            elif re.search(r'\b(primeval\s+forest|rustling\s+canopy)\b', t_low):
                seg["sfx"] = "forest"
            elif re.search(r'\b(waves\s+crashed\s+against|ocean\s+surf)\b', t_low):
                seg["sfx"] = "ocean"

        # =================================================================
        # SYSTEM SFX DEFAULT & TYPE-AWARE DEDUPLICATION
        # =================================================================
        SYSTEM_SFX_KEYS = {
            "chime", "interface", "alert", "quest",
            "levelup", "achievement", "reward", "loot"
        }
        is_sys_row = (seg.get("line_type") == "System" or seg.get("speaker") == "System")
        spoken_history = [r for r in refined_staged if r.get("display_text", "").strip()]
        recent_spoken_sfx = [r.get("sfx", "") for r in spoken_history[-4:] if r.get("sfx")]
        has_recent_sys_sfx = any(s in SYSTEM_SFX_KEYS for s in recent_spoken_sfx)

        if is_sys_row and not seg["sfx"] and clean_and_normalize_text(disp_text):
            if not has_recent_sys_sfx:
                seg["sfx"] = "chime" if ("!" in disp_text or "ding" in t_low) else "interface"

        if seg["sfx"]:
            if is_sys_row and seg["sfx"] in SYSTEM_SFX_KEYS:
                # Suppress if ANY system sound already played in the last 4 spoken lines
                if has_recent_sys_sfx:
                    seg["sfx"] = ""
            else:
                # Keep the 3-row sliding window cooldown for non-system narrative/action SFX
                recent_sfx = [r["sfx"] for r in refined_staged[-3:] if r.get("sfx")]
                if seg["sfx"] in recent_sfx:
                    seg["sfx"] = ""

        # Narration block splitting threshold
        if seg.get("line_type") == "Narration" and len(disp_text) > max_narr_merge:
            disp_splits = split_by_sentence_threshold(disp_text, threshold=max_narr_merge)
            tts_splits = split_by_sentence_threshold(tts_text, threshold=max_narr_merge)
            if len(disp_splits) != len(tts_splits):
                tts_splits = disp_splits

            sfx_assigned_to_split = False
            for split_idx, split_disp in enumerate(disp_splits):
                if clean_and_normalize_text(split_disp):
                    sub_seg = dict(seg)
                    sub_seg["display_text"] = split_disp
                    sub_seg["tts_text"] = tts_splits[split_idx] if split_idx < len(tts_splits) else split_disp
                    sub_seg["text"] = split_disp

                    # Only the very first split retains lung reset
                    if split_idx > 0:
                        sub_seg["lung_reset"] = False
                        if sub_seg.get("pitch_tier") == "lung_reset_entry":
                            sub_seg["pitch_tier"] = "narrator_anchor"

                    if sfx_assigned_to_split:
                        sub_seg["sfx"] = ""
                    else:
                        sub_seg["sfx"] = seg["sfx"]
                        sfx_assigned_to_split = True
                    refined_staged.append(sub_seg)
        else:
            refined_staged.append(seg)

    # =================================================================
    # BGM POST-PROCESSING: PURGE ISOLATED SHORT RUNS (< 4 LINES)
    # =================================================================
    # Enforces that mood beds are sustained scene intervals and purges 1-3 line hallucinations
    i = 0
    n = len(refined_staged)
    while i < n:
        current_mood = refined_staged[i].get("bgm_mood", "no_mood")
        if current_mood != "no_mood":
            j = i
            while j < n and refined_staged[j].get("bgm_mood", "no_mood") == current_mood:
                j += 1
            run_len = j - i
            if run_len < 4:
                for k in range(i, j):
                    refined_staged[k]["bgm_mood"] = "no_mood"
            i = j
        else:
            i += 1

    # Renumber sequentially
    for idx, seg in enumerate(refined_staged, 1):
        seg["line_id"] = f"{idx:04d}"

    if refined_staged:
        try:
            sync_new_characters_to_staging(
                stage_file,
                refined_staged,
                target_language=lang_code,
                narrator_voice=voice_cfg["narrator_voice"],
                system_voice=voice_cfg["system_voice"],
            )
        except Exception as sync_err:
            print(f"     [Staging Warning] Character sync encountered an issue: {sync_err}", flush=True)
        return refined_staged

    return fallback_rule_based_staging(raw_text, staged_chars, max_narr_merge)


# =====================================================================
# FALLBACK RULE-BASED STAGING
# =====================================================================

def fallback_rule_based_staging(
    text: str,
    char_map: dict,
    max_narr_merge: int = 650,
    target_language: str = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
) -> list:
    return run_comprehensive_fallback_director(
        text,
        char_map,
        max_narr_merge=max_narr_merge,
        target_language=target_language,
        narrator_voice=narrator_voice,
        system_voice=system_voice,
    )


# =====================================================================
# ASYNC I/O WRAPPERS (aiofiles Integration)
# =====================================================================

def _write_bytes_sync(filepath: str, raw_bytes: bytes) -> None:
    with open(filepath, "wb") as f:
        f.write(raw_bytes)


def _write_text_sync(filepath: str, text_data: str) -> None:
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(text_data)


def _read_text_sync(filepath: str) -> str:
    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()


async def save_staged_json_async(filepath: str, data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    if ORJSON_AVAILABLE:
        raw_bytes = orjson.dumps(data, option=orjson.OPT_INDENT_2)
        if AIOFILES_AVAILABLE:
            async with aiofiles.open(filepath, "wb") as f:
                await f.write(raw_bytes)
        else:
            await asyncio.to_thread(_write_bytes_sync, filepath, raw_bytes)
    else:
        text_data = json.dumps(data, indent=2, ensure_ascii=False)
        if AIOFILES_AVAILABLE:
            async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
                await f.write(text_data)
        else:
            await asyncio.to_thread(_write_text_sync, filepath, text_data)


async def load_staged_json_async(filepath: str) -> Optional[Dict[str, Any]]:
    if not os.path.isfile(filepath):
        return None
    try:
        if AIOFILES_AVAILABLE:
            async with aiofiles.open(filepath, "r", encoding="utf-8") as f:
                content = await f.read()
        else:
            content = await asyncio.to_thread(_read_text_sync, filepath)
        return clean_and_parse_json(content)
    except Exception:
        return None
