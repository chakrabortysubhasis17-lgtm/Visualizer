import os
import re
import sys
import json
import math
import time
import shutil
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from language_voices import get_language_profile, normalize_lang_code
from text_director_utils import translate_text_google
from fallback_director_utils import refine_text_grammar_and_punctuation

try:
    from bengali_phonetic_normalizer import normalize_bengali_phonetics
except ImportError:
    def normalize_bengali_phonetics(text: str) -> str:
        return text

import httpx

# =====================================================================
# OPTIONAL PERFORMANCE & UI LIBRARIES (Graceful Fallbacks)
# =====================================================================

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich.theme import Theme
    RICH_AVAILABLE = True
    custom_theme = Theme({
        "info": "cyan",
        "warning": "yellow",
        "error": "bold red",
        "success": "bold green",
        "highlight": "bold magenta"
    })
    console = Console(theme=custom_theme)
except ImportError:
    RICH_AVAILABLE = False
    console = None

try:
    from PIL import Image
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    import aiofiles
    AIOFILES_AVAILABLE = True
except ImportError:
    AIOFILES_AVAILABLE = False

try:
    import orjson
    ORJSON_AVAILABLE = True
except ImportError:
    import json as orjson
    ORJSON_AVAILABLE = False

try:
    from google import genai
    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    GENAI_AVAILABLE = False

# Local Pipeline Modules
from registry_utils import (
    init_session_registry,
    finalize_and_merge_master_registry,
    sync_new_characters_to_staging
)
from text_director_utils import (
    scrape_chapter_content,
    parse_chapter_via_gemini_director,
    clean_and_parse_json,
    save_staged_json_async,
    load_staged_json_async,
    is_pdf_source
)
from visual_utils import ensure_block_cover_jit, create_dynamic_outro_slate
from media_utils import (
    synthesize_chapter_task,
    master_final_audio,
    assemble_multi_image_video,
    format_timestamp,
    format_srt_time,
    prepare_sfx_assets,
    normalize_sfx_key,
)
from subtitle_utils import generate_subtitles_bundle, build_srt_subtitles


# =====================================================================
# AUDIOBOOK TEXT & TTS PHONETIC SANITIZER (* & # DE-CENSORING)
# =====================================================================

def sanitize_chapter_title(title: str) -> str:
    if not title:
        return title

    def _expand_chapter(match):
        num_str = match.group(1)
        clean_num = str(int(num_str)) if num_str.isdigit() else num_str
        return f"Chapter {clean_num}"

    # 1. Substitute from 'title' (not 'clean_title')
    clean_title = re.sub(r'(?i)\bCh(?:apter)?\.?\s*(\d+):(\d+)\b', r'Chapter \1\2', title)

    # 2. Expand 'CH 012', 'Ch. 012', 'Chapter 012' on 'clean_title'
    clean_title = re.sub(r'\b(?:CH|Ch|ch|Chapter|CHAPTER)\.?\s*0*(\d+)', _expand_chapter, clean_title)

    # 3. Expand rank tiers
    clean_title = re.sub(r'\bSSS-rank\b', 'Triple-S rank', clean_title, flags=re.IGNORECASE)
    clean_title = re.sub(r'\bSS-rank\b', 'Double-S rank', clean_title, flags=re.IGNORECASE)

    return clean_title.strip()


def is_author_note_or_meta(text: str) -> bool:
    """
    Detects author's notes, chapter commentary, and website scraping leaks
    so they are not read aloud by the audiobook narrator.
    """
    if not text:
        return False
    clean = text.strip()
    patterns = [
        r"^(?:author['’\u2019]?s?\s*notes?|a/n)\s*:",
        r"^(?:author['’\u2019]?s?\s*notes?|a/n)\b",
        r"^note\s*from\s*(?:the\s*)?author",
        r"^translator['’\u2019]?s?\s*notes?",
        r"^editor['’\u2019]?s?\s*notes?",
        # Minimal additions for Patreon, gifters, and next-book promos:
        r"(?i)\bif\s+you\s+enjoy\s+my\s+work\s+and\s+would\s+like\s+to\s+support\s+me\b",
        r"(?i)\b(?:special\s+)?hugs\s+(?:as\s+always\s+)?to\s+the\s+people\s+who\s+gave\s+extra\s+support\b",
        r"(?i)\b(?:top\s+)?golden\s+gifters?\b",
        r"(?i)\bthe\s+\w+\s+story\s+will\s+be\s+published\b",
        r"(?i)\bhere(?:'s|\s+is)\s+a\s+sneak\s+peek\s+of\s+the\s+next\s+books?\b",
        r"(?i)^\s*end\s+of\s+book\s+(?:one|two|three|\d+)\b",
        r"(?i)^\s*ch0*(\d+)\s+bonus\s+chapter\b",
        r"(?i)discord\.gg\/\S+",
        r"(?i)\b(?:vip\s+senior\s+group|fan\s+points|book\s+friends\s+group|monthly\s+tickets?)\b",
    ]
    for pat in patterns:
        if re.search(pat, clean, flags=re.IGNORECASE):
            return True
    return False


def _preserve_case_replacement(pattern: re.Pattern, replacement_template: str, text: str) -> str:
    """
    Replaces regex matches while preserving original capitalization
    (ALL CAPS, Title Case, or lower case).
    """
    def _cb(match: re.Match) -> str:
        res = match.expand(replacement_template)
        orig = match.group(0)
        if orig.isupper():
            return res.upper()
        if orig[0].isupper():
            return res.capitalize()
        return res.lower()
    return pattern.sub(_cb, text)


def sanitize_audiobook_text(text: str) -> str:
    """
    Phonetic text sanitizer targeting aggregator symbols (*, #, @, $, !)
    and reading artifacts while preserving raw narrative integrity.
    """
    if not text:
        return text

    # Strip redundant consecutive chapter titles / duplicate headers
    text = re.sub(
        r'(?i)(?:^|\n)\s*(?:chapter|ch\.?)\s*\d+[\s:\-–—]*[^\n]*\n+\s*(?:chapter|ch\.?)\s*0*\d+[\s:\-–—]*[^\n]*(?=\n|$)',
        '',
        text
    )

    # 1. Strip trailing author notes if joined onto narrative lines
    text = re.sub(r'(?i)\n*(?:author[\'’\u2019]?s?\s*notes?|a/n)\s*:.*$', '', text)

    # 2. Purge aggregator scene divider symbol rows (e.g. "* * *", "###", "---", "***")
    text = re.sub(r'^\s*[\*#\-_=\s]{3,}\s*$', '', text, flags=re.MULTILINE)

    # 3. De-censor aggregator profanity masks (*, #, @, $, !) into spoken English words
    censored_patterns = [
        # Fuck stems (f*ck, f***, f***ing, mothaf**ka)
        (re.compile(r'\b(mothaf|motherf)[\*#@!$]+ck?(ing|ed|er|s)?(?!\w)', re.I), r'\1uck\2'),
        (re.compile(r'\bf[\*#@!$]+ck(ing|ed|er|s)?(?!\w)', re.I), r'fuck\1'),
        (re.compile(r'\bf[\*#]{2,}(ing|ed|er|s)?(?!\w)', re.I), r'fuck\1'),
        (re.compile(r'\bf\*k(?!\w)', re.I), r'fuck'),
        (re.compile(r'\bwt[fF]\b'), r'what the fuck'),

        # Shit stems (sh*t, sh*tty, bullsh*t)
        (re.compile(r'\b(bull|horse|dip)?sh[\*#@!$]+tt?y(?!\w)', re.I), r'\1shitty'),
        (re.compile(r'\b(bull|horse|dip)?sh[\*#@!$]+t(s)?(?!\w)', re.I), r'\1shit\2'),
        (re.compile(r'\b(bull|horse|dip)?s[\*#]{2,}t(s)?(?!\w)', re.I), r'\1shit\2'),
        (re.compile(r'\b(bull|horse|dip)?s[\*#]{3,}y(?!\w)', re.I), r'\1shitty'),

        # Bitch stems (b*tch, b****)
        (re.compile(r'\bb[\*#@!$]+tch(es|ing)?(?!\w)', re.I), r'bitch\1'),
        (re.compile(r'\bb[\*#]{3,}(es)?(?!\w)', re.I), r'bitch\1'),

        # Ass / Asshole stems (a*s, a**s, a**hole, @sshole, bad*ss)
        (re.compile(r'\b(dumb|bad|jack)?[a@][\*#@!$]+s+(es)?(?!\w)', re.I), r'\1ass\2'),
        (re.compile(r'\b(dumb|bad|jack)?[a@][\*#@!$]{2,}(?!\w)', re.I), r'\1ass'),
        (re.compile(r'\b(dumb|bad|jack)?@ss(es|hole)?(?!\w)', re.I), r'\1ass\2'),
        (re.compile(r'\b[a@][\*#@!$]*ss?hole(s)?(?!\w)', re.I), r'asshole\1'),
        (re.compile(r'\b[a@][\*#@!$]+hole(s)?(?!\w)', re.I), r'asshole\1'),

        # Damn stems (d*mn, d#mn, god-d*mn)
        (re.compile(r'\b(god-?)?d[\*#@!$]+mn?(ed|ing)?(?!\w)', re.I), r'\1damn\2'),
        (re.compile(r'\b(god-?)?d[\*#]{2,}n?(?!\w)', re.I), r'\1damn'),

        # Bastard stems
        (re.compile(r'\bb[\*#@!$]+stard(s)?(?!\w)', re.I), r'bastard\1'),
        (re.compile(r'\bb[\*#]{4,}d(s)?(?!\w)', re.I), r'bastard\1'),

        # Dick / Cock / Prick
        (re.compile(r'\bd[\*#@!$]+ck(s|head)?(?!\w)', re.I), r'dick\1'),
        (re.compile(r'\bc[\*#@!$]+ck(s)?(?!\w)', re.I), r'cock\1'),
        (re.compile(r'\bpr[\*#@!$]+ck(s)?(?!\w)', re.I), r'prick\1'),

        # Pussy / Cunt
        (re.compile(r'\bp[\*#@!$]+ssy(ies)?(?!\w)', re.I), r'pussy\1'),
        (re.compile(r'\bc[\*#@!$]+nt(s)?(?!\w)', re.I), r'cunt\1'),

        # Whore / Slut
        (re.compile(r'\bwh[\*#@!$]+re(s)?(?!\w)', re.I), r'whore\1'),
        (re.compile(r'\bsl[\*#@!$]+t(s)?(?!\w)', re.I), r'slut\1'),
    ]

    for pat, template in censored_patterns:
        text = _preserve_case_replacement(pat, template, text)

    # 4. Remove standalone and intra-word hashtag leaks (# 1 -> Number 1, stray # stripped)
    text = re.sub(r'#\s*(\d+)', r'Number \1', text)
    text = re.sub(r'(?<=\w)[#@$](?=\w)', '', text)
    text = re.sub(r'\s+#+\s+', ' ', text)

    # 5. Trailing Dash Breath Falloff (Prevents unnatural hanging high pitch)
    text = re.sub(r'(?<=[a-zA-Z0-9])[\u2014\u2013-]{1,2}(?=\s*["\'\u201d\u2019]|\s*$)', '...', text)
    text = re.sub(r'\s+[\u2014\u2013]+\s+', ', ', text)

    # 6. LitRPG / Gaming Multipliers & Terms
    text = re.sub(r'\bSSS-rank\b', 'Triple-S rank', text, flags=re.IGNORECASE)
    text = re.sub(r'\bSS-rank\b', 'Double-S rank', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)x\s+(stat|speed|strength|buff|boost|multiplier)', r'\1-times \2', text, flags=re.IGNORECASE)
    text = re.sub(r'\b1v1\b', 'one-on-one', text, flags=re.IGNORECASE)
    text = re.sub(r'\bso much DA\b', 'so much damage', text)

    # 7. Japanese Loanwords that Edge-TTS flattens
    text = re.sub(r'\bKitsune\b', 'Kit-soo-nay', text)
    text = re.sub(r'\bkitsune\b', 'kit-soo-nay', text)

    # Clamp runaway laughter loops (>= 3 repetitions)
    text = re.sub(r'(?i)\b(?:ha){3,}\b', 'Hahaha...', text)
    text = re.sub(r'(?i)\b(?:he){3,}\b', 'Hehehe...', text)

    # 1. Collapse elongated scream/sound words (e.g., Riiiiiiip! -> Rip!, Ahhhhh -> Ahh)
    text = re.sub(r'(?i)\b([a-z])\1{2,}([a-z]*)\b', r'\1\1\2', text)

    # 2. Smooth out rapid-fire staccato punctuation (Cling! Clang! -> Cling, Clang...)
    text = re.sub(r'(!\s*){2,}', '! ', text)
    text = re.sub(r'(?<=\w)!\s+(?=[A-Z][a-z]+!)', ', ', text)

    # Clean literal "Dot" vocalizations
    text = re.sub(r'([.!?]["\'”’]?)\s*Dot\s+', r'\1 ', text)

    # Clean LitRPG stat slashes so TTS doesn't say "forward slash"
    text = re.sub(r'(?i)\bforward\s+slash\b', ', ', text)
    text = re.sub(r'(\d+)\s*/\s*(\d+)', r'\1 of \2', text)

    # 8. The "World Wide Web" Stutter Trap
    text = re.sub(r'(?i)\b[wW]-[wW]-[wW]\s+what\b', 'Wh-what', text)
    text = re.sub(r'(?i)\b[wW]-[wW]-[wW]\b', 'W... w... w...', text)

    # 9. Targeted Dialogue Stutters (Preserves compound hyphenated words like 'C-rank')
    def _stutter_sub(match):
        prefix = match.group(1)
        word = match.group(2)
        if prefix.lower() == word[0].lower():
            return f"{prefix}... {word}"
        return match.group(0)

    text = re.sub(r'\b([A-Za-z])-([A-Za-z]+)\b', _stutter_sub, text)
    text = re.sub(r'\bI-I\b', 'I... I', text)
    text = re.sub(r'\bi-i\b', 'i... i', text)

    # 10. Combat Gasps, Chokes & Novel Sound Effects
    text = re.sub(r'\bGHK-?\b', '*gasp-*', text, flags=re.IGNORECASE)
    text = re.sub(r'\bTCH\b', 'Tsk', text, flags=re.IGNORECASE)
    text = re.sub(r'\bTch\b', 'Tsk', text)
    text = re.sub(r'\bPFT+T*\b', 'Pff', text, flags=re.IGNORECASE)
    text = re.sub(r'\bpfft+\b', 'pff', text, flags=re.IGNORECASE)
    text = re.sub(r'\bFu,\s*(so\s+complicated)', r'Whew, \1', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(?:THWIP\s*){2,}', 'Thwip! Thwip! ', text, flags=re.IGNORECASE)
    text = re.sub(r'\bCRK\.?\b', 'Crack!', text, flags=re.IGNORECASE)
    text = re.sub(r'\bKABAG\b', 'Kabam!', text, flags=re.IGNORECASE)

    # 11. Elongated Screams & Hyphenated Explosions
    text = re.sub(r'\bBO+BO+BO+M+\b', 'Kaboom!', text, flags=re.IGNORECASE)
    text = re.sub(r'\bB[oO]{2,}(?:-[oO]+)*-?m+\b', 'Boom!', text, flags=re.IGNORECASE)
    text = re.sub(r'\b[rR]{2,}-[oO]+-[aA]+-[rR]+\b', 'Roar!', text, flags=re.IGNORECASE)
    text = re.sub(r'\bDE-BOOM\b', 'Boom!', text, flags=re.IGNORECASE)

    # 12. Punctuation Punch on Standalone Action Words
    text = re.sub(
        r'\b(Chomp|Glug|Splat|Thud|Bang|Boom|Clang|Swish|Fwoosh|Fwush|Jingle|Whack|Thwack)\.',
        r'\1!',
        text
    )

    return text.strip()


# =====================================================================
# LOGGING & TERMINAL FORMATTING HELPERS
# =====================================================================

def log_info(msg: str):
    if RICH_AVAILABLE and console:
        console.print(f"[info][INFO][/info] {msg}")
    else:
        print(f"[INFO] {msg}", flush=True)


def log_success(msg: str):
    if RICH_AVAILABLE and console:
        console.print(f"[success][OK][/success] {msg}")
    else:
        print(f"[OK] {msg}", flush=True)


def log_warning(msg: str):
    if RICH_AVAILABLE and console:
        console.print(f"[warning][!][/warning] {msg}")
    else:
        print(f"[!] {msg}", flush=True)


def log_error(msg: str):
    if RICH_AVAILABLE and console:
        console.print(f"[error][X][/error] {msg}")
    else:
        print(f"[X] {msg}", flush=True)


def log_banner(title: str, subtitle: str = ""):
    if RICH_AVAILABLE and console:
        content = Text(f"{title}\n", style="bold cyan")
        if subtitle:
            content.append(f"{subtitle}", style="dim white")
        console.print(Panel(content, border_style="cyan", expand=False))
    else:
        print("\n" + "=" * 78)
        print(f"{title.upper()} - {subtitle}")
        print("=" * 78 + "\n", flush=True)


# =====================================================================
# DYNAMIC CHANNEL INTRO SEGMENTS
# =====================================================================

def get_channel_intro_segments(
    start_chapter: int = 1,
    intro_hook: Any = None,
    narrator_voice: str = "en-US-ChristopherNeural",
    system_voice: str = "en-US-AriaNeural",
    target_lang: str = "en",
    is_start: Optional[bool] = None,
) -> list:
    segments: List[Dict[str, Any]] = []
    if isinstance(intro_hook, list) and len(intro_hook) > 0 and isinstance(intro_hook[0], dict):
        segments = [dict(s) for s in intro_hook]
    elif isinstance(intro_hook, str) and intro_hook.strip().startswith("[") and intro_hook.strip().endswith("]"):
        try:
            parsed = json.loads(intro_hook.strip())
            if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
                segments = [dict(s) for s in parsed]
        except Exception:
            segments = []

    lang_code = normalize_lang_code(target_lang)
    voice_cfg = get_language_profile(lang_code, narrator_voice, system_voice)
    male_pool = voice_cfg.get("male_voices") or [voice_cfg["narrator_voice"]]
    female_pool = voice_cfg.get("female_voices") or [voice_cfg["system_voice"]]

    intro_tr_map: Dict[str, str] = {}
    if lang_code != "en" and segments:
        intro_inputs = []
        for idx_i, s_i in enumerate(segments):
            rd = (s_i.get("display_text") or s_i.get("text") or "").strip()
            if rd:
                intro_inputs.append((idx_i, rd))
        if intro_inputs:
            for idx_i, rd in intro_inputs:
                try:
                    has_brand = bool(re.search(r"\bBeing\s+a\s+Bong\b", rd, flags=re.I))
                    protected_rd = re.sub(r"\bBeing\s+a\s+Bong\b", "ChannelXBrand", rd, flags=re.I)
                    tr_val = translate_text_google(
                        protected_rd,
                        target_lang=lang_code,
                        source_lang="en",
                        max_chunk_chars=4600,
                    )
                    tr_val = re.sub(
                        r"(?:channel\s*x\s*brand|চ্যানেল\s*এক্স\s*ব্র্যান্ড|चैनल\s*एक्स\s*ब्रांड)",
                        "Being a Bong",
                        tr_val,
                        flags=re.I,
                    )
                    if has_brand and "Being a Bong" not in tr_val:
                        if "ওয়েলকাম" in tr_val or "স্বাগত" in tr_val:
                            tr_val = "Being a Bong-এ " + tr_val.lstrip("এ- ")
                        else:
                            tr_val = re.sub(r"পৃষ্ঠা|পেজ", "Being a Bong পেজ", tr_val, count=1)
                    if tr_val and tr_val.strip():
                        intro_tr_map[str(idx_i)] = tr_val.strip()
                except Exception as _intro_tr_err:
                    log_warning(f"Intro segment {idx_i} translation notice: {_intro_tr_err}")

    for seg_idx, seg in enumerate(segments):
        seg["language"] = lang_code
        seg["narrator_voice"] = voice_cfg["narrator_voice"]
        seg["system_voice"] = voice_cfg["system_voice"]
        ltype = seg.get("line_type", "Narration")
        sp_low = str(seg.get("speaker", "")).strip().lower()

        if ltype == "Narration" or sp_low == "narrator":
            seg["voice"] = voice_cfg["narrator_voice"]
        elif ltype == "System" or sp_low == "system":
            seg["voice"] = voice_cfg["system_voice"]
        elif lang_code != "en":
            pool = female_pool if str(seg.get("gender", "")).title() == "Female" else male_pool
            seed_idx = sum(ord(ch) for ch in (sp_low or "actor"))
            seg["voice"] = pool[seed_idx % len(pool)]

        if lang_code != "en":
            raw_d = (seg.get("display_text") or seg.get("text") or "").strip()
            if raw_d:
                tr_line = intro_tr_map.get(str(seg_idx), raw_d)
                tr_line = refine_text_grammar_and_punctuation(
                    tr_line, line_type=ltype, target_language=lang_code
                )

                if lang_code in ("hi", "bn"):
                    if tr_line and not re.search(r'[.!?…।][\]"\']?$', tr_line):
                        tr_line += "।"
                    tr_line = tr_line.replace("\u09F7", "।")
                    tts_intro = re.sub(r"[\[\]*]", "", tr_line)
                    brand_phonetic = "বিয়িং আ বং" if lang_code == "bn" else "बीइंग अ बॉन्ग"
                    tts_intro = re.sub(r"\bBeing\s+a\s+Bong\b", brand_phonetic, tts_intro, flags=re.I)
                    tts_intro = re.sub(r"[\u2014\u2013]|-{2,}|\.{2,}|…", ", ", tts_intro)
                    tts_intro = re.sub(r"\s+-\s+", ", ", tts_intro)
                    tts_intro = re.sub(r",\s*,+", ",", tts_intro)
                    seg["display_text"] = tr_line
                    seg["tts_text"] = re.sub(r"\s{2,}", " ", tts_intro).strip()
                    seg["text"] = tr_line

                    lid = str(seg.get("line_id", ""))
                    if "01a_dialogue" in lid:
                        # Opener dialogue uses a distinct character voice & slower hook pace + 0.45s gap (WI-01, WI-02)
                        if seg.get("voice") == voice_cfg["narrator_voice"]:
                            alt_m = [v for v in male_pool if v != voice_cfg["narrator_voice"]]
                            seg["voice"] = alt_m[0] if alt_m else voice_cfg["system_voice"]
                        seg["pitch_tier"] = "inquisitive_tilt"
                        seg["rate"] = "-3%"
                        seg["pause_duration"] = 0.45
                    elif "01b_narration" in lid:
                        # Episode/chapter range announcement at brisk pace (WI-04)
                        seg["rate"] = "+9%"
                        seg["pause_duration"] = 0.25
                    elif "02_trademark" in lid:
                        # Brand greeting split from motto with distinct upbeat register (WI-05)
                        seg["pitch_tier"] = "buoyant_lift"
                        seg["rate"] = "+5%"
                        seg["pause_duration"] = 0.25
                    elif "03_cta" in lid:
                        seg["rate"] = "+4%"
                        seg["pause_duration"] = 0.25
                    elif "04_bridge" in lid:
                        # Deeper, steadier motto/bridge cadence (WI-05)
                        seg["pitch_tier"] = "authoritative_low"
                        seg["rate"] = "-3%"
                        seg["pause_duration"] = 0.35
                    elif seg.get("pause_duration", 0.0) > 0.25:
                        seg["pause_duration"] = 0.25
                else:
                    seg["display_text"] = tr_line
                    seg["tts_text"] = re.sub(r"[\[\]]", "", tr_line)
                    seg["text"] = tr_line

    return segments


# =====================================================================
# IMAGE INTEGRITY CHECK
# =====================================================================

def verify_cover_integrity(image_path: str) -> bool:
    if not os.path.exists(image_path) or os.path.getsize(image_path) < 5000:
        return False

    if CV2_AVAILABLE:
        try:
            mat = cv2.imread(image_path)
            if mat is not None and mat.shape[0] >= 400 and mat.shape[1] >= 400:
                return True
        except Exception:
            pass

    if PILLOW_AVAILABLE:
        try:
            with Image.open(image_path) as img:
                img.verify()
            return True
        except Exception:
            return False

    return os.path.getsize(image_path) > 10000


def _create_fallback_cover_image(image_path: str, label: str = "Audiobook") -> bool:
    """Only runs if no cover image exists; first reuses any sibling cover/raw image in the same directory before synthesizing a matching 1920x1080 frame."""
    if verify_cover_integrity(image_path):
        return True

    target_dir = os.path.dirname(os.path.abspath(image_path))
    os.makedirs(target_dir, exist_ok=True)

    # 1. Reuse any already-generated cover_block_* or raw_block_* image in the same folder
    try:
        for fname in sorted(os.listdir(target_dir)):
            if fname.lower().endswith((".jpg", ".jpeg", ".png")) and (
                fname.startswith(("cover_", "raw_block_"))
            ):
                cand = os.path.join(target_dir, fname)
                if os.path.abspath(cand) != os.path.abspath(image_path) and verify_cover_integrity(cand):
                    shutil.copy2(cand, image_path)
                    return True
    except OSError:
        pass

    # 2. Last-resort fallback matching the 1920x1080 aspect & styling of generated covers
    if PILLOW_AVAILABLE:
        try:
            from PIL import ImageDraw
            img = Image.new("RGB", (1920, 1080), color=(14, 18, 28))
            draw = ImageDraw.Draw(img)
            draw.rectangle([40, 40, 1880, 1040], outline=(60, 80, 120), width=3)
            img.save(image_path, "JPEG", quality=92)
            if verify_cover_integrity(image_path):
                return True
        except Exception:
            pass

    if CV2_NUMPY_AVAILABLE if "CV2_NUMPY_AVAILABLE" in globals() else (CV2_AVAILABLE):
        try:
            import numpy as _np
            canvas = _np.full((1080, 1920, 3), (28, 18, 14), dtype="uint8")
            cv2.imwrite(image_path, canvas)
            if verify_cover_integrity(image_path):
                return True
        except Exception:
            pass

    try:
        import subprocess as _sp
        _sp.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=0x0e121c:s=1920x1080:d=1",
                "-frames:v", "1", "-q:v", "2", image_path,
            ],
            check=True,
        )
        return verify_cover_integrity(image_path)
    except Exception:
        return False


# =====================================================================
# MAIN PIPELINE ORCHESTRATOR
# =====================================================================

async def run_audiobook_pipeline(config: dict) -> dict:
    build_dir = config["build_dir"]
    os.makedirs(build_dir, exist_ok=True)

    # SFX assets are copied up front so the build directory is self-contained.
    # synthesize_chapter_task also calls this helper defensively; the helper is idempotent.
    sfx_dir = prepare_sfx_assets(build_dir)
    log_info(f"SFX asset directory ready: '{sfx_dir}'")

    target_lang = normalize_lang_code(config.get("target_language") or config.get("language") or "en")
    voice_cfg = get_language_profile(
        target_lang,
        narrator_voice=config.get("narrator_voice"),
        system_voice=config.get("system_voice"),
    )
    narrator_voice = voice_cfg["narrator_voice"]   # "en-US-ChristopherNeural" for English, "hi-IN-MadhurNeural" for Hindi
    system_voice = voice_cfg["system_voice"]       # "en-US-AriaNeural" for English, "hi-IN-SwaraNeural" for Hindi
    lang_suffix = "" if target_lang == "en" else f"_{target_lang}"

    novel_slug = config.get("novel_slug", "novel")
    start_ch = config["start_chapter"]
    end_ch = config["end_chapter"]
    branding = config.get("branding_assets", {})
    generate_video = bool(config.get("generate_video", True))
    light_mode = bool(config.get("generate_light_video", False))
    # Never use Gemini for non-English languages
    use_gemini_director = bool(config.get("use_gemini_director", True)) and (target_lang == "en")

    log_banner(
        f"AUDIOBOOK PRODUCTION PIPELINE: {novel_slug.upper()}",
        f"Chapters {start_ch} to {end_ch} | Build Dir: '{build_dir}'"
    )

    # 1. Sync Branding Assets
    for _, fname in branding.items():
        if fname and os.path.exists(fname):
            dst = os.path.join(build_dir, os.path.basename(fname))
            shutil.copy2(fname, dst)
            log_success(f"Branding Asset Synced: '{fname}' -> '{build_dir}'")

    # 2. Session Registry Isolation
    stage_file = os.path.join(build_dir, f"session_entities_staged{lang_suffix}.json")
    init_session_registry(
        novel_slug,
        stage_file,
        target_language=target_lang,
        narrator_voice=narrator_voice,
        system_voice=system_voice,
    )
    log_success(f"Session character registry initialized: '{stage_file}'")

    # 3. Initialize Gemini Client
    gemini_client = None
    gemini_key = config.get("gemini_api_key", "")
    if not use_gemini_director:
        log_info("Direct fallback mode active (use_gemini_director=False). Gemini prompt bypassed.")
    elif GENAI_AVAILABLE and genai and gemini_key:
        try:
            gemini_client = genai.Client(api_key=gemini_key)
            log_success("Gemini Director client initialized successfully.")
        except Exception as e:
            log_warning(f"Gemini client initialization skipped: {e}. Rule-based fallback active.")
    else:
        log_info("Gemini API key not supplied or SDK missing. Rule-based staging active.")

    # ---------------------------------------------------------
    # STEP 2: Visual Engine (Background Task)
    # ---------------------------------------------------------
    blocks = config.get("blocks", [])
    if not blocks:
        single_cover = config.get("cover_image", os.path.join(build_dir, "cover.jpg"))
        blocks = [{"index": 0, "range": (start_ch, end_ch), "cover_file": single_cover}]

    primary_thumb = config.get("cover_image", os.path.join(build_dir, "cover.jpg"))

    async def _execute_visuals_async():
        if not generate_video:
            log_info(f"[{novel_slug}] [Step 2: Visual Engine] Skipped (generate_video=False).")
            return

        if light_mode:
            r_start, r_end = blocks[0]["range"] if blocks else (start_ch, end_ch)
            b_idx = blocks[0].get("index", 1) if blocks else 1
            blk_cover = os.path.join(build_dir, f"cover_block_{r_start}_{r_end}.jpg")

            if verify_cover_integrity(primary_thumb):
                log_success(f"Reusing existing single image for light video: '{primary_thumb}'")
                return

            log_info(f"[{novel_slug}] [Step 2: Visual Engine] Light video mode: generating single image '{os.path.basename(blk_cover)}'...")
            first_blk = dict(blocks[0]) if blocks else {"index": b_idx, "range": (r_start, r_end)}
            first_blk.setdefault("index", b_idx)
            first_blk.setdefault("range", (r_start, r_end))
            first_blk.setdefault("topic", config.get("default_topic", novel_slug))
            custom_cov_prompt = config.get("cover_prompt") or config.get("image_prompt")
            if custom_cov_prompt:
                first_blk["prompt"] = custom_cov_prompt
                first_blk["cover_prompt"] = custom_cov_prompt
            first_blk["cover_file"] = blk_cover
            try:
                res = ensure_block_cover_jit(
                    first_blk,
                    build_dir,
                    branding,
                    config.get("cf_account_id"),
                    config.get("cf_api_token"),
                )
                if asyncio.iscoroutine(res):
                    await res
            except Exception as vis_err:
                log_warning(f"Light cover generation notice: {vis_err}")

            for raw_cand in (
                blk_cover,
                os.path.join(build_dir, f"raw_block_{b_idx}.jpg"),
                os.path.join(build_dir, f"raw_block_{b_idx:02d}.jpg"),
                os.path.join(build_dir, "raw_block_0.jpg"),
                os.path.join(build_dir, f"raw_block_{r_start}_{r_end}.jpg"),
            ):
                if verify_cover_integrity(raw_cand):
                    shutil.copy2(raw_cand, primary_thumb)
                    break

            if not verify_cover_integrity(primary_thumb):
                _create_fallback_cover_image(primary_thumb, label=novel_slug)
            if verify_cover_integrity(primary_thumb):
                log_success(f"Single image ready for light video: '{primary_thumb}'")
            return

        log_info(f"[{novel_slug}] [Step 2: Visual Engine] Generating {len(blocks)} background covers and outro slate...")
        for cfg in blocks:
            r_start, r_end = cfg["range"]
            b_idx = cfg.get("index", 1)
            cfg["cover_file"] = os.path.join(build_dir, f"cover_block_{r_start}_{r_end}.jpg")
            try:
                res = ensure_block_cover_jit(
                    cfg,
                    build_dir,
                    branding,
                    config.get("cf_account_id"),
                    config.get("cf_api_token")
                )
                if asyncio.iscoroutine(res):
                    await res
            except Exception as vis_err:
                log_warning(f"Block {b_idx:02d} post-process notice: {vis_err}")

            # If cover_block_X_Y.jpg wasn't written (e.g. textless/logoless mode),
            # promote the clean raw_block image directly so no Cloudflare credits are wasted.
            if not verify_cover_integrity(cfg["cover_file"]):
                raw_candidates = [
                    os.path.join(build_dir, f"raw_block_{b_idx}.jpg"),
                    os.path.join(build_dir, f"raw_block_{b_idx:02d}.jpg"),
                    os.path.join(build_dir, f"raw_block_{r_start}_{r_end}.jpg"),
                ]
                for raw_path in raw_candidates:
                    if verify_cover_integrity(raw_path):
                        shutil.copy2(raw_path, cfg["cover_file"])
                        log_info(f"Block {b_idx:02d}: Promoted clean '{os.path.basename(raw_path)}' -> '{os.path.basename(cfg['cover_file'])}'")
                        break

            if verify_cover_integrity(cfg["cover_file"]):
                log_success(f"Block {b_idx:02d} Cover verified: '{os.path.basename(cfg['cover_file'])}'")
            else:
                log_warning(f"Block {b_idx:02d} Cover missing or invalid: '{cfg['cover_file']}'")

        outro_slate = os.path.join(build_dir, "outro_slate_card.jpg")
        try:
            outro_res = create_dynamic_outro_slate(outro_slate, build_dir, branding, next_ch_num=end_ch + 1)
            if asyncio.iscoroutine(outro_res):
                await outro_res
        except Exception as outro_err:
            log_warning(f"Outro slate generation warning: {outro_err}")

        if verify_cover_integrity(outro_slate):
            log_success("Outro slate card verified.")

        if blocks and os.path.exists(blocks[0]["cover_file"]) and not os.path.exists(primary_thumb):
            shutil.copy2(blocks[0]["cover_file"], primary_thumb)
            log_success(f"Primary thumbnail created: '{primary_thumb}'")

    visuals_background_task = asyncio.create_task(_execute_visuals_async())

    # ---------------------------------------------------------
    # STEPS 1 & 3: STREAMING PIPELINE (Producer -> Consumer via Queue)
    # ---------------------------------------------------------
    parallel_chapters = config.get("parallel_chapters", 2 if target_lang != "en" else 3)
    global_max_tts = config.get("global_max_tts", 6)
    tts_workers_per_chapter = max(1, global_max_tts // parallel_chapters)
    narration_threshold = config.get("max_narration_merge", 650)
    # (Deleted duplicate narrator_voice = config.get(...) that was resetting it to Christopher)

    chapter_queue: asyncio.Queue = asyncio.Queue(maxsize=parallel_chapters * 2)
    synthesized_results: List[Tuple[int, str, float, str, list]] = []
    results_lock = asyncio.Lock()

    # Step 3 Consumer Worker
    async def tts_consumer_worker(worker_id: int):
        while True:
            item = await chapter_queue.get()
            if item is None:
                chapter_queue.task_done()
                break
            ch_num, rows, title = item
            ch_sem = asyncio.Semaphore(tts_workers_per_chapter)
            log_info(f"[TTS Worker {worker_id}] Spawning Chapter {ch_num:03d} execution ({len(rows)} segments)...")
            res = await synthesize_chapter_task(ch_num, rows, title, build_dir, ch_sem)
            async with results_lock:
                synthesized_results.append(res)
            chapter_queue.task_done()

    consumer_tasks = [
        asyncio.create_task(tts_consumer_worker(i + 1))
        for i in range(parallel_chapters)
    ]

    def _fix_hindi_speaker_gender_grammar(hi_text: str, gender: str) -> str:
        """Aligns first-person Hindi verb endings with the speaker's actual gender."""
        if not hi_text:
            return hi_text
        g = str(gender or "Male").strip().title()
        s = hi_text
        if g == "Male":
            s = re.sub(r"चाहती\s+थी", "चाहता था", s)
            s = re.sub(r"सकती\s+थी", "सकता था", s)
            s = re.sub(r"चिल्लाई([।.!?])", r"चिल्लाया\1", s)
            s = re.sub(r"पहुंची([।.!?,\s])", r"पहुंचा\1", s)
            s = re.sub(r"गई\s+थी([।.!?,\s])", r"गया था\1", s)
            s = re.sub(r"रही\s+थी([।.!?,\s])", r"रहा था\1", s)
            s = re.sub(r"कर\s+सकता\s+हूँ", "कर सकता हूँ", s)
        elif g == "Female":
            s = re.sub(r"कर\s+सकता\s+हूँ", "कर सकती हूँ", s)
            s = re.sub(r"चाहता\s+था", "चाहती थी", s)
            s = re.sub(r"सकता\s+था", "सकती थी", s)
            s = re.sub(r"आया\s+हूँ", "आई हूँ", s)
            s = re.sub(r"गया\s+था([।.!?,\s])", r"गई थी\1", s)
            s = re.sub(r"रहा\s+था([।.!?,\s])", r"रही थी\1", s)
        s = re.sub(
            r"(सीलिया|सिलिया|क्लीया|मिया|तानिया|किटी|लिलीथ|बाई\s+रुओज़ू|बाई\s+रूओझू|लिन\s+पिंगर|लियू\s+सैन\s+की\s+बीवी)([^।.!?]{0,65})(कर|चाहता|सकता|सोच|देख|सहला|ले\s+जा|बनना\s+चाहता)\s+(?:रहा\s+)?था",
            lambda m: f"{m.group(1)}{m.group(2)}{m.group(3).replace('चाहता', 'चाहती').replace('सकता', 'सकती')} रही थी"
            if m.group(3) in ("कर", "सोच", "देख", "सहला", "ले जा")
            else f"{m.group(1)}{m.group(2)}{m.group(3).replace('चाहता', 'चाहती').replace('सकता', 'सकती')} थी",
            s,
        )
        s = re.sub(r"\bकुँवारा\s+(है\s+और\s+प्रेग्नेंट|मां|माँ|लड़की)", r"कुँवारी \1", s)
        return s

    def _merge_hindi_breath_groups(hi_rows: List[Dict[str, Any]], max_chars: int = 1100) -> List[Dict[str, Any]]:
        """
        Merges consecutive Hindi Narration segments (including short attribution tags like 'मैंने कहा।')
        into longer, uninterrupted storyteller breath groups when no SFX or scene break separates them.
        """
        merged: List[Dict[str, Any]] = []
        for r in hi_rows:
            cur = dict(r)
            cur_disp = (cur.get("display_text") or cur.get("text") or "").strip()
            cur_tts = (cur.get("tts_text") or cur_disp).strip()
            is_pause = not cur_disp or not re.search(r"[^\W_]", cur_disp, re.UNICODE)

            if (
                merged
                and not is_pause
                and cur.get("line_type") == "Narration"
                and not cur.get("sfx")
            ):
                prev = merged[-1]
                prev_disp = (prev.get("display_text") or prev.get("text") or "").strip()
                prev_tts = (prev.get("tts_text") or prev_disp).strip()
                prev_is_pause = not prev_disp or not re.search(r"[^\W_]", prev_disp, re.UNICODE)

                if (
                    not prev_is_pause
                    and prev.get("line_type") == "Narration"
                    and prev.get("voice") == cur.get("voice")
                    and (len(prev_disp) + 1 + len(cur_disp)) <= max_chars
                ):
                    prev["display_text"] = f"{prev_disp} {cur_disp}".strip()
                    prev["tts_text"] = f"{prev_tts} {cur_tts}".strip()
                    prev["text"] = prev["display_text"]
                    continue

            merged.append(cur)

        for idx, item in enumerate(merged, 1):
            item["line_id"] = f"{idx:04d}"
        return merged

    # Step 1 Producer
    def _parse_single_chapter_sync(session, ch_num, curr_url):
        config_is_start = config.get("is_start")
        if config_is_start is not None:
            is_start_val = bool(config_is_start) if ch_num == start_ch else False
        else:
            is_start_val = (ch_num == start_ch)

        # 1. Reuse existing target-language staged manifest if valid
        ch_json = os.path.join(build_dir, f"ch_{ch_num:03d}{lang_suffix}_staged.json")
        if os.path.exists(ch_json):
            try:
                with open(ch_json, "r", encoding="utf-8") as f:
                    cached = clean_and_parse_json(f.read())

                rows = cached.get("rows", [])
                if len(rows) < 8 or any("Exposition details continue" in r.get("text", "") for r in rows):
                    raise ValueError(f"Corrupt or placeholder manifest in Ch {ch_num}")

                parsed_rows = [
                    r for r in rows
                    if not str(r.get("line_id", "")).startswith("intro_")
                ]
                if any("sfx" not in r for r in parsed_rows):
                    refresh_legacy_sfx = bool(config.get("refresh_legacy_cache_for_sfx", False))
                    if curr_url and refresh_legacy_sfx:
                        raise ValueError(f"Legacy staged manifest missing SFX field in Ch {ch_num}")
                    for r in rows:
                        r.setdefault("sfx", "")

                title = cached.get("title", f"Ch {ch_num:03d}")
                cached_next = cached.get("next_url")
                if is_pdf_source(curr_url):
                    pass
                elif cached_next:
                    curr_url = cached_next
                elif curr_url:
                    curr_url = scrape_chapter_content(
                        session, curr_url, ch_num, config.get("default_topic", "Arc")
                    )[2]

                sync_new_characters_to_staging(
                    stage_file,
                    rows,
                    target_language=target_lang,
                    narrator_voice=narrator_voice,
                    system_voice=system_voice,
                )
                log_success(f"Ch {ch_num:03d}: Manifest verified and characters synced ({len(rows)} segments).")
                return title, rows, curr_url
            except Exception:
                pass

        # 2. Always stage/load canonical English director rows first so situation, emotion,
        #    pitch_tier, rate, sfx, and bgm_mood are 100% identical across English and Hindi.
        en_stage_json = os.path.join(build_dir, f"ch_{ch_num:03d}_staged.json")
        en_rows = None
        en_title = None
        en_next_url = None

        if os.path.exists(en_stage_json):
            try:
                with open(en_stage_json, "r", encoding="utf-8") as f:
                    cached_en = clean_and_parse_json(f.read())
                cand_rows = cached_en.get("rows", [])
                if len(cand_rows) >= 8 and not any("Exposition details continue" in r.get("text", "") for r in cand_rows):
                    en_rows = [dict(r) for r in cand_rows if not str(r.get("line_id", "")).startswith("intro_")]
                    en_title = cached_en.get("title", f"Ch {ch_num:03d}")
                    en_next_url = cached_en.get("next_url")
            except Exception:
                en_rows = None

        if en_rows is None:
            if not curr_url:
                log_warning(f"End of novel or missing next URL at Chapter {ch_num:03d}")
                return None, None, None
            en_title, text, next_url = scrape_chapter_content(
                session, curr_url, ch_num, config.get("default_topic", "Arc"), is_start=is_start_val
            )
            if not text:
                return None, None, None

            en_rows = parse_chapter_via_gemini_director(
                gemini_client,
                en_title,
                text,
                stage_file,
                narration_threshold,
                refresh_legacy_cache_for_sfx=bool(config.get("refresh_legacy_cache_for_sfx", False)),
                use_gemini_director=use_gemini_director,
                target_language="en",
                narrator_voice="en-US-ChristopherNeural",
                system_voice="en-US-AriaNeural",
            )
            en_next_url = curr_url if (is_pdf_source(curr_url) and next_url) else next_url

            if target_lang != "en":
                with open(en_stage_json, "w", encoding="utf-8") as ef:
                    json.dump({"title": en_title, "rows": en_rows, "next_url": en_next_url}, ef, indent=2, ensure_ascii=False)

        title = en_title
        rows = [dict(r) for r in en_rows]
        effective_next = en_next_url or curr_url

        # 3. Translate text & map language voice IDs while keeping emotion/situation tags untouched
        genre_hint = str(config.get("genre_profile") or config.get("default_topic") or "").strip().lower()
        if "histor" in genre_hint or "period" in genre_hint or "pastoral" in genre_hint:
            genre_hint = "historical_pastoral"
        elif "litrpg" in genre_hint or "system" in genre_hint or "game" in genre_hint:
            genre_hint = "modern_litrpg"
        else:
            genre_hint = ""

        if target_lang != "en":
            log_info(f"Ch {ch_num:03d}: Translating {len(rows)} segments into '{target_lang}'...")
            male_pool = voice_cfg.get("male_voices") or [narrator_voice]
            female_pool = voice_cfg.get("female_voices") or [system_voice]

            unique_texts: List[str] = []
            seen_texts = set()
            for r in rows:
                raw_d = (r.get("display_text") or r.get("text") or "").strip()
                if raw_d and raw_d not in seen_texts:
                    seen_texts.add(raw_d)
                    unique_texts.append(raw_d)

            def _prep_litrpg_en_for_hi(s_in: str) -> str:
                s_out = re.sub(r"\b([A-Za-z])(?:\.\.\.[A-Za-z]){2,}\b", lambda m: m.group(0).replace("...", ""), s_in)
                if target_lang == "hi":
                    glossary = [
                        (r"\bSword\s+Magician\b", "स्वॉर्ड मैजिशियन"),
                        (r"\bNovice\s+Sword\b", "नौसिखिया तलवार"),
                        (r"\bStabbing\s+Heart\b", "स्टैबिंग हार्ट"),
                        (r"\bLonely\s+Snow\b", "लोनली स्नो"),
                        (r"\bOne-Handed\s+Sword\b", "एक-हाथ की तलवार"),
                        (r"\bTwo-Handed\s+Sword\b", "दो-हाथ की तलवार"),
                        (r"\brespawn(?:ed|ing)?\b", "रीस्पॉन"),
                        (r"\bevil\s+Werewolf\b", "दुष्ट वेयरवोल्फ"),
                        (r"\bevil\s+beings\b", "दुष्ट प्राणी"),
                        (r"\bforces\s+of\s+evil\b", "बुरी ताकतों"),
                        (r"\bfruit\s+stall\b", "फलों की दुकान"),
                    ]
                    for g_pat, g_rep in glossary:
                        s_out = re.sub(g_pat, g_rep, s_out, flags=re.I)
                elif target_lang == "bn":
                    # Disambiguate English homographs & idioms in pure English BEFORE Google Translate
                    s_out = re.sub(r"\baxes\b", "war axes", s_out, flags=re.I)
                    s_out = re.sub(r"\bDao-Seeking\s+Sect\b", "Tao-Seeking Sect", s_out, flags=re.I)
                    s_out = re.sub(r"\bwho\s+let\s+him\s+cultivate\b", "Who Let Him Practice Cultivation", s_out, flags=re.I)
                    s_out = re.sub(r"\bQi\s+Training\b", "Ki Training", s_out, flags=re.I)
                    s_out = re.sub(r"\bSword\s+Qi\b", "Sword Ki", s_out, flags=re.I)
                    s_out = re.sub(r"\bright\s+on\s+the\s+money\b", "completely accurate", s_out, flags=re.I)
                    s_out = re.sub(r"\bover\s+the\s+moon\b", "ecstatic", s_out, flags=re.I)
                    s_out = re.sub(r"\bon\s+the\s+same\s+page\b", "in complete agreement", s_out, flags=re.I)
                    s_out = re.sub(r"\bparted\s+(?:his|her)\s+lips\b", "opened his mouth", s_out, flags=re.I)
                    s_out = re.sub(r"\bshot\s+up\s+to\b", "rose rapidly to", s_out, flags=re.I)
                    s_out = re.sub(r"\bno\s+nails\b", "no iron nails", s_out, flags=re.I)
                    s_out = re.sub(r"\bwithout\s+nails\b", "without iron nails", s_out, flags=re.I)
                    s_out = re.sub(r"\bframe-ups\b", "false accusations", s_out, flags=re.I)
                    s_out = re.sub(r"\bHow\s+refined\s+of\s+you\b", "How stylish of you", s_out, flags=re.I)
                    s_out = re.sub(r"\bgingerly\b", "carefully", s_out, flags=re.I)
                    s_out = re.sub(r"\bsoil\s+the\s+interior\b", "dirty the inside", s_out, flags=re.I)
                    s_out = re.sub(r"\bhoisted\s+himself\s+into\s+the\s+refuge\s+of\b", "climbed into", s_out, flags=re.I)
                    s_out = re.sub(r"\boverly\s+abysmal\b", "extremely poor", s_out, flags=re.I)
                    s_out = re.sub(r"\bkindred\s+spirit\b", "soulmate friend", s_out, flags=re.I)
                    s_out = re.sub(r"\bold\s+fogies\b", "old masters", s_out, flags=re.I)
                    s_out = re.sub(r"\bpupils\s+constricted\b", "eyes narrowed in shock", s_out, flags=re.I)
                    s_out = re.sub(r"\bcuss\s+under\s+their\s+breaths\b", "curse quietly", s_out, flags=re.I)
                    s_out = re.sub(r"\bcrisp\s+scent\b", "earthy scent", s_out, flags=re.I)
                    s_out = re.sub(r"\bconstitution\b", "physique", s_out, flags=re.I)
                    s_out = re.sub(r"\baberrant\s+breed\b", "rare mutated breed", s_out, flags=re.I)
                    s_out = re.sub(r"\bcouldn't\s+afford\s+it\b", "had no money to buy it", s_out, flags=re.I)
                    s_out = re.sub(r"\bscrape\s+by\b", "survive with difficulty", s_out, flags=re.I)
                    s_out = re.sub(r"\bunkempt\s+Daoist\s+priest\s+scammers\b", "scruffy fake Daoist priests", s_out, flags=re.I)
                    s_out = re.sub(r"\bNo\s+one\s+left\b", "Nobody walked away", s_out, flags=re.I)
                    s_out = re.sub(r"\bburly\s+man\b", "muscular man", s_out, flags=re.I)
                    s_out = re.sub(r"\bnovice\s+monk\b", "beginner monk", s_out, flags=re.I)
                    s_out = re.sub(r"\bstudied\s+the\s+little\s+novice\s+monk\b", "watched the little beginner monk", s_out, flags=re.I)
                    s_out = re.sub(r"\btwenty-ninth\b", "29th", s_out, flags=re.I)
                    s_out = re.sub(r"\bbefore\s+long\b", "soon", s_out, flags=re.I)
                    s_out = re.sub(r"\bget\s+the\s+hang\s+of\s+it\b", "understand the pattern", s_out, flags=re.I)
                return s_out

            all_items_orig = [title] + unique_texts
            all_items_clean = [_prep_litrpg_en_for_hi(t) for t in all_items_orig]

            char_chunks: List[List[Tuple[int, str]]] = []
            cur_chunk: List[Tuple[int, str]] = []
            cur_chars = 0
            max_payload_chars = 4400

            for idx_item, c_txt in enumerate(all_items_clean):
                tagged = f"〔{idx_item:04d}〕 {c_txt}"
                if cur_chunk and (cur_chars + len(tagged) + 2) > max_payload_chars:
                    char_chunks.append(cur_chunk)
                    cur_chunk = [(idx_item, tagged)]
                    cur_chars = len(tagged)
                else:
                    cur_chunk.append((idx_item, tagged))
                    cur_chars += len(tagged) + 2
            if cur_chunk:
                char_chunks.append(cur_chunk)

            log_info(f"Ch {ch_num:03d}: Translating {len(unique_texts)} segments in {len(char_chunks)} batch call(s)...")
            indexed_results: Dict[int, str] = {}

            for chunk_items in char_chunks:
                joined_en = "\n\n".join(t_str for _, t_str in chunk_items)
                joined_tr = translate_text_google(
                    joined_en,
                    target_lang=target_lang,
                    source_lang="en",
                    max_chunk_chars=4800,
                    genre_hint=genre_hint,
                )
                matches = list(re.finditer(r"(?:〔\s*0*(\d+)\s*〕|(?:^|(?<=\s))0(\d{3})(?=\s))", joined_tr))
                for m_idx, m in enumerate(matches):
                    raw_num = m.group(1) if m.group(1) is not None else m.group(2)
                    item_id = int(raw_num)
                    start_pos = m.end()
                    end_pos = matches[m_idx + 1].start() if (m_idx + 1) < len(matches) else len(joined_tr)
                    seg_tr = re.sub(r"〔\s*\d+\s*〕", "", joined_tr[start_pos:end_pos]).strip()
                    seg_tr = re.sub(r"(?:^|(?<=\s))0\d{3}(?=\s|[।.!?]|$)", "", seg_tr).strip()
                    seg_tr = re.sub(r"^@\s*(?:SEG\d*\s*)?", "", seg_tr, flags=re.I).strip()
                    if seg_tr:
                        indexed_results[item_id] = seg_tr

            def _needs_retranslate(src_txt: str, cand_txt: str) -> bool:
                if not src_txt.strip() or not cand_txt.strip():
                    return False
                if cand_txt.strip() == src_txt.strip():
                    return True
                if target_lang in ("hi", "bn"):
                    letters = [ch for ch in cand_txt if ch.isalpha()]
                    if len(letters) >= 12:
                        latin_cnt = sum(1 for ch in letters if "a" <= ch.lower() <= "z")
                        if (latin_cnt / len(letters)) > 0.55:
                            return True
                return False

            missing_indices: List[int] = []
            for idx_all, o_item in enumerate(all_items_orig):
                got_item = indexed_results.get(idx_all, "")
                if not got_item or _needs_retranslate(all_items_clean[idx_all], got_item):
                    missing_indices.append(idx_all)

            if missing_indices:
                fallback_batch = [all_items_clean[m_i] for m_i in missing_indices]
                joined_fb = "\n\n<<<SEG_SPLIT>>>\n\n".join(fallback_batch)
                tr_fb = translate_text_google(
                    joined_fb,
                    target_lang=target_lang,
                    source_lang="en",
                    max_chunk_chars=2400,
                    genre_hint=genre_hint,
                )
                parts_fb = [p.strip() for p in re.split(r"\s*<<<\s*SEG_SPLIT\s*>>>\s*", tr_fb)]
                if len(parts_fb) == len(missing_indices):
                    for m_i, fb_val in zip(missing_indices, parts_fb):
                        if fb_val and not _needs_retranslate(all_items_clean[m_i], fb_val):
                            indexed_results[m_i] = fb_val

                still_missing = [
                    m_i for m_i in missing_indices
                    if not indexed_results.get(m_i) or _needs_retranslate(all_items_clean[m_i], indexed_results[m_i])
                ]
                for m_i in still_missing:
                    single_tr = translate_text_google(
                        all_items_clean[m_i],
                        target_lang=target_lang,
                        source_lang="en",
                        max_chunk_chars=2400,
                        genre_hint=genre_hint,
                    )
                    if single_tr and single_tr.strip() and not _needs_retranslate(all_items_clean[m_i], single_tr):
                        indexed_results[m_i] = single_tr.strip()

            title = indexed_results.get(0, title)
            translated_map: Dict[str, str] = {}
            for u_idx, o_txt in enumerate(unique_texts, start=1):
                translated_map[o_txt] = indexed_results.get(u_idx, o_txt)


            for r in rows:
                ltype = r.get("line_type", "Narration")
                sp_low = str(r.get("speaker", "")).strip().lower()
                gender = str(r.get("gender", "Male")).strip().title()

                if ltype == "System" or sp_low == "system":
                    r["voice"] = system_voice
                elif ltype == "Narration" or sp_low == "narrator":
                    r["voice"] = narrator_voice
                elif sp_low in ("mc", "protagonist") and gender == "Male":
                    alt_males = [v for v in male_pool if v != narrator_voice]
                    r["voice"] = alt_males[0] if alt_males else narrator_voice
                else:
                    pool = female_pool if gender == "Female" else male_pool
                    seed_idx = sum(ord(ch) for ch in (sp_low or "actor"))
                    r["voice"] = pool[seed_idx % len(pool)]

                orig_d = (r.get("display_text") or r.get("text") or "").strip()
                if orig_d and orig_d in translated_map:
                    tr_line = refine_text_grammar_and_punctuation(
                        translated_map[orig_d],
                        line_type=ltype,
                        target_language=target_lang,
                    )
                    if target_lang == "hi":
                        eff_gender = "Male" if (ltype == "Narration" or sp_low == "narrator") else gender
                        tr_line = _fix_hindi_speaker_gender_grammar(tr_line, eff_gender)
                        tr_line = re.sub(r"\*([^*]{1,30})\*", r"\1", tr_line)
                        tr_line = re.sub(r",\s*([।.!?…])", r"\1", tr_line)
                        if ltype == "Narration" and tr_line.endswith(("...", "…")) and r.get("pitch_tier") in (
                            "narrator_anchor", "neutral_statement", "conversational_mid"
                        ):
                            tr_line = tr_line.rstrip(".…").strip() + "।"
                        elif tr_line and not re.search(r'[.!?…।][\]\)"\']?$', tr_line):
                            tr_line += "।"

                        r["display_text"] = tr_line
                        tts_hi = re.sub(r"[\[\]*]", "", tr_line)
                        tts_hi = re.sub(r"[\u2014\u2013]|-{2,}", ", ", tts_hi)
                        tts_hi = re.sub(r"\s+-\s+", ", ", tts_hi)
                        tts_hi = re.sub(r"\.{2,}|…", ", ", tts_hi)
                        tts_hi = re.sub(r",\s*([।.!?…])", r"\1", tts_hi)
                        tts_hi = re.sub(r",\s*,+", ",", tts_hi)
                        r["tts_text"] = re.sub(r"\s{2,}", " ", tts_hi).strip()
                        r["text"] = tr_line
                    elif target_lang == "bn":
                        from text_director_utils import apply_local_bengali_style
                        tr_line = apply_local_bengali_style(tr_line, genre_hint=genre_hint)
                        tr_line = tr_line.replace("\u09F7", "।")
                        tr_line = re.sub(r"\*([^*]{1,30})\*", r"\1", tr_line)
                        tr_line = re.sub(r"।\s*\.+", "।", tr_line)
                        tr_line = re.sub(r",\s*([।.!?…])", r"\1", tr_line)
                        if ltype == "Narration" and tr_line.endswith(("...", "…")) and r.get("pitch_tier") in (
                            "narrator_anchor", "neutral_statement", "conversational_mid"
                        ):
                            tr_line = tr_line.rstrip(".…").strip() + "।"
                        elif tr_line and not re.search(r'[.!?…।][\]\)"\']?$', tr_line):
                            tr_line += "।"

                        r["display_text"] = tr_line
                        tts_bn = normalize_bengali_phonetics(tr_line)
                        tts_bn = re.sub(r"[\[\]*]", "", tts_bn)
                        tts_bn = re.sub(r"[\u2014\u2013]|-{2,}", ", ", tts_bn)
                        tts_bn = re.sub(r"\s+-\s+", ", ", tts_bn)
                        tts_bn = re.sub(r"\.{2,}|…", ", ", tts_bn)
                        tts_bn = re.sub(r",\s*([।.!?…])", r"\1", tts_bn)
                        tts_bn = re.sub(r",\s*,+", ",", tts_bn)
                        r["tts_text"] = re.sub(r"\s{2,}", " ", tts_bn).strip()
                        r["text"] = tr_line
                    else:
                        tr_line = re.sub(r",\s*([.!?…])", r"\1", tr_line)
                        if tr_line and not re.search(r'[.!?…][\]"\']?$', tr_line):
                            tr_line += "."
                        r["display_text"] = tr_line
                        r["tts_text"] = re.sub(r",\s*([.!?…])", r"\1", re.sub(r"[\[\]]", "", tr_line)).strip()
                        r["text"] = tr_line

                if target_lang in ("hi", "bn"):
                    if r.get("pause_duration", 0.0) > 0.38:
                        r["pause_duration"] = 0.38
                    if r.get("sfx") in ("short_breath_male", "short_breath_female", "rustle"):
                        r["sfx"] = ""

            if target_lang in ("hi", "bn"):
                rows = _merge_hindi_breath_groups(rows, max_chars=480)

            sync_new_characters_to_staging(
                stage_file,
                rows,
                target_language=target_lang,
                narrator_voice=narrator_voice,
                system_voice=system_voice,
            )

        return title, rows, effective_next

    async def step1_producer_scrape_and_parse():
        log_info(f"[{novel_slug}] [Streaming Pipe] Step 1 (Scraper/Director) & Step 3 (TTS) active concurrently...")
        try:
            with httpx.Client(follow_redirects=True, timeout=30.0) as session:
                curr_url = config.get("start_url")
                for ch_num in range(start_ch, end_ch + 1):
                    title, rows, next_url = await asyncio.to_thread(
                        _parse_single_chapter_sync, session, ch_num, curr_url
                    )
                    if rows is None:
                        break
                    curr_url = next_url

                    # Normalize title pronunciation
                    title = sanitize_chapter_title(title)

                    # Explicitly apply any custom strip_patterns from config before standard sanitization
                    extra_strip_regexes = []
                    for pat_item in (config.get("strip_patterns") or []):
                        if isinstance(pat_item, re.Pattern):
                            extra_strip_regexes.append(pat_item)
                        elif isinstance(pat_item, str) and pat_item.strip():
                            try:
                                extra_strip_regexes.append(re.compile(pat_item, re.IGNORECASE | re.DOTALL))
                            except re.error as pat_err:
                                log_warning(f"Invalid config strip_pattern '{pat_item}': {pat_err}")

                    def _apply_config_strip(val: str) -> str:
                        if not val or not extra_strip_regexes:
                            return val
                        out_val = val
                        for rx in extra_strip_regexes:
                            out_val = rx.sub("", out_val)
                        return re.sub(r"[ \t]{2,}", " ", out_val).strip()

                    # Clean text and filter out author notes across dual-text fields
                    cleaned_rows = []
                    for r in rows:
                        if "text" in r and r["text"]:
                            r["text"] = _apply_config_strip(r["text"])
                        if "display_text" in r and r["display_text"]:
                            r["display_text"] = _apply_config_strip(r["display_text"])
                        if "tts_text" in r and r["tts_text"]:
                            r["tts_text"] = _apply_config_strip(r["tts_text"])

                        txt = (r.get("display_text") or r.get("text") or "").strip()
                        is_pause_row = (not txt and float(r.get("pause_duration", 0.0) or 0.0) > 0.0)
                        if (not txt and not is_pause_row) or is_author_note_or_meta(txt):
                            continue

                        r["text"] = sanitize_audiobook_text(r.get("text", ""))
                        if "display_text" in r and r["display_text"]:
                            r["display_text"] = sanitize_audiobook_text(r["display_text"])
                        if "tts_text" in r and r["tts_text"]:
                            r["tts_text"] = sanitize_audiobook_text(r["tts_text"])
                            r["tts_text"] = re.sub(r"\b(HP|MP|H P|M P)\s+perception\s+(second|minute)\b", r"\1 per \2", r["tts_text"], flags=re.I)

                        r["sfx"] = normalize_sfx_key(r.get("sfx", ""))
                        cleaned_rows.append(r)
                    rows = cleaned_rows

                    # Prepend or defer channel intro cleanly based on Reels vs. standard episode mode
                    if ch_num == start_ch:
                        intro_hook = config.get("intro_hook", "")
                        intro_segments = get_channel_intro_segments(
                                start_chapter=start_ch,
                                intro_hook=intro_hook,
                                narrator_voice=narrator_voice,
                                system_voice=system_voice,
                                target_lang=target_lang,
                                is_start=config.get("is_start"),
                        )
                        non_intro_rows = [r for r in rows if not str(r.get("line_id", "")).startswith("intro_")]
                        is_reel_mode = bool(config.get("is_reel", False) or light_mode)
                        if is_reel_mode and target_lang == "hi" and len(intro_segments) > 1:
                            rows = [intro_segments[0]] + non_intro_rows + intro_segments[1:]
                        else:
                            rows = intro_segments + non_intro_rows

                    # Normalize all rows again after intro insertion
                    for r in rows:
                        r["language"] = target_lang
                        r["narrator_voice"] = narrator_voice
                        r["system_voice"] = system_voice
                        r["sfx"] = normalize_sfx_key(r.get("sfx", ""))

                    # Pre-TTS lint check for Hindi staging (in-memory only so async loop never blocks)
                    if target_lang == "hi":
                        try:
                            for _r in rows:
                                if _r.get("line_type") == "Dialogue" and _r.get("voice") == narrator_voice:
                                    _alt_pool = voice_cfg.get("male_voices") if str(_r.get("gender", "")).title() == "Male" else voice_cfg.get("female_voices")
                                    if _alt_pool:
                                        _r["voice"] = _alt_pool[0]
                        except Exception as _lint_err:
                            log_warning(f"Pre-TTS lint notice on Ch {ch_num:03d}: {_lint_err}")

                    manifest_data = {"title": title, "rows": rows, "next_url": curr_url}
                    ch_json = os.path.join(build_dir, f"ch_{ch_num:03d}{lang_suffix}_staged.json")
                    if AIOFILES_AVAILABLE:
                        async with aiofiles.open(ch_json, "w", encoding="utf-8") as f:
                            await f.write(json.dumps(manifest_data, indent=2, ensure_ascii=False))
                    else:
                        with open(ch_json, "w", encoding="utf-8") as f:
                            json.dump(manifest_data, f, indent=2, ensure_ascii=False)

                    await chapter_queue.put((ch_num, rows, title))

            log_info(f"[{novel_slug}] Persisting staged character discoveries to master registry...")
            finalize_and_merge_master_registry(novel_slug, stage_file, target_language=target_lang)
            log_success(f"Master novel_entities_registry{lang_suffix}.json updated successfully.")
        finally:
            for _ in range(parallel_chapters):
                await chapter_queue.put(None)

    await step1_producer_scrape_and_parse()

    await asyncio.gather(
        visuals_background_task,
        asyncio.gather(*consumer_tasks)
    )
    log_success("Steps 1, 2, and 3 complete: Staging, background visuals, and audio synthesis verified.")

    synthesized_results.sort(key=lambda x: x[0])

    chapter_files, chapter_durations, timestamps, all_subtitles = [], {}, [], []
    offset = 0.0

    for ch_num, mp3_path, dur, title, rel_subs in synthesized_results:
        chapter_files.append(mp3_path)
        chapter_durations[ch_num] = dur
        timestamps.append(f"{format_timestamp(offset)} - {title}")

        for item in rel_subs:
            if isinstance(item, (tuple, list)):
                s_rel, e_rel, text = item[0], item[1], item[2]
            elif isinstance(item, dict):
                s_rel, e_rel, text = item["start"], item["end"], item["text"]
            else:
                continue
            all_subtitles.append((offset + s_rel, offset + e_rel, text))

        offset += dur

    block_durations = {
        cfg["index"]: sum(chapter_durations.get(c, 0.0) for c in range(cfg["range"][0], cfg["range"][1] + 1))
        for cfg in blocks
    }

    # Save Timestamps
    base_timestamps = config.get("timestamps_file", os.path.join(build_dir, "timestamps.txt"))
    if target_lang == "en":
        timestamps_file = base_timestamps
    else:
        t_stem, t_ext = os.path.splitext(base_timestamps)
        timestamps_file = f"{t_stem}_{target_lang}{t_ext or '.txt'}"
    timestamps_content = "\n".join(timestamps)
    if AIOFILES_AVAILABLE:
        async with aiofiles.open(timestamps_file, "w", encoding="utf-8") as f:
            await f.write(timestamps_content)
    else:
        with open(timestamps_file, "w", encoding="utf-8") as f:
            f.write(timestamps_content)
    log_success(f"Timestamps file written: '{timestamps_file}'")

    # English Master Subtitles
    base_subtitles = config.get("subtitles_file", os.path.join(build_dir, "subtitles.srt"))
    if target_lang == "en":
        subtitles_file = base_subtitles
    else:
        s_stem, s_ext = os.path.splitext(base_subtitles)
        subtitles_file = f"{s_stem}_{target_lang}{s_ext or '.srt'}"
    build_srt_subtitles(all_subtitles, subtitles_file)
    log_success(f"Master Subtitles ({target_lang}) written: '{subtitles_file}'")

    # -------------------------------------------------------
    # PHASE 4: Audio Normalization (-14 LUFS) & VST3 Mastering
    # -------------------------------------------------------
    base_final_audio = config.get("final_audio", os.path.join(build_dir, "final_audio.mp3"))
    if target_lang == "en":
        final_audio = base_final_audio
    else:
        stem, ext = os.path.splitext(base_final_audio)
        final_audio = config.get("final_audio_lang") or f"{stem}_{target_lang}{ext or '.mp3'}"

    
    if (
        not config.get("force_remaster", False)
        and os.path.isfile(final_audio)
        and os.path.getsize(final_audio) > 100_000
    ):
        log_success(f"[{novel_slug}] [Phase 4/5] Reusing existing Master Audio: '{final_audio}'")
    else:
        log_info(f"[{novel_slug}] [Phase 4/5] Normalizing Audio to -14 LUFS with Studio Mastering...")
        master_final_audio(
            chapter_files=chapter_files,
            build_dir=build_dir,
            final_audio_path=final_audio,
            enable_voicefixer=config.get("enable_voicefixer", False)
        )
        log_success(f"Master Audio complete: '{final_audio}'")

    if generate_video:
        # Ensure background visual generation task has completely finished before Phase 5
        if not visuals_background_task.done():
            log_info(f"[{novel_slug}] Waiting for all {len(blocks)} background images to finish generating...")
            await visuals_background_task

        if light_mode:
            if not verify_cover_integrity(primary_thumb):
                if blocks and verify_cover_integrity(blocks[0].get("cover_file", "")):
                    shutil.copy2(blocks[0]["cover_file"], primary_thumb)
                else:
                    _create_fallback_cover_image(primary_thumb, label=novel_slug)
            if blocks:
                blocks[0]["cover_file"] = primary_thumb
        else:
            for cfg in blocks:
                cov_path = cfg.get("cover_file") or os.path.join(build_dir, f"cover_block_{cfg.get('index', 0)}.jpg")
                cfg["cover_file"] = cov_path
                if not verify_cover_integrity(cov_path):
                    b_idx = cfg.get("index", 1)
                    r_start, r_end = cfg.get("range", (start_ch, end_ch))
                    raw_candidates = [
                        os.path.join(build_dir, f"raw_block_{b_idx}.jpg"),
                        os.path.join(build_dir, f"raw_block_{b_idx:02d}.jpg"),
                        os.path.join(build_dir, f"raw_block_{r_start}_{r_end}.jpg"),
                        primary_thumb,
                    ]
                    promoted = False
                    for raw_p in raw_candidates:
                        if raw_p and os.path.abspath(raw_p) != os.path.abspath(cov_path) and verify_cover_integrity(raw_p):
                            shutil.copy2(raw_p, cov_path)
                            promoted = True
                            break
                    if not promoted:
                        log_warning(f"Cover missing for '{os.path.basename(cov_path)}'; creating fallback cover...")
                        _create_fallback_cover_image(cov_path, label=novel_slug)

            if not verify_cover_integrity(primary_thumb) and blocks and verify_cover_integrity(blocks[0].get("cover_file", "")):
                shutil.copy2(blocks[0]["cover_file"], primary_thumb)

            missing_covers = [
                cfg["cover_file"] for cfg in blocks
                if not verify_cover_integrity(cfg.get("cover_file", ""))
            ]
            if missing_covers:
                raise RuntimeError(
                    f"Cannot build 5-minute HUD loop: {len(missing_covers)}/{len(blocks)} background images are missing: {missing_covers}"
                )

    # ---------------------------------------------------------
    # PHASE 5: Multiplexing Final Video
    # ---------------------------------------------------------
    final_video = None
    if generate_video:
        base_final_video = config.get("final_video", os.path.join(build_dir, "final_video.mp4"))
        if target_lang == "en":
            final_video = base_final_video
        else:
            v_stem, v_ext = os.path.splitext(base_final_video)
            final_video = f"{v_stem}_{target_lang}{v_ext or '.mp4'}"

        log_info(
            f"[{novel_slug}] [Phase 5/5] Multiplexing {'Lightweight Single-Image' if light_mode else 'Full HUD'} Video & Subtitles..."
        )
        assemble_multi_image_video(
            blocks=blocks,
            block_durations=block_durations,
            build_dir=build_dir,
            final_audio_path=final_audio,
            output_video_path=final_video,
            subtitles_srt_path=subtitles_file,
            animate_hud_images=bool(config.get("animate_hud_images", True)),
            light_mode=light_mode,
            burn_subtitles=bool(config.get("burn_subtitles", True)),
            primary_lang=target_lang,
        )
        log_success(f"Final Video rendered: '{final_video}'")
    else:
        log_info(f"[{novel_slug}] [Phase 5/5] Video multiplexing skipped (generate_video=False). Output finalized at MP3.")

    # Save Complete Upload Payload
    payload_file = None
    if generate_video:
        base_payload = config.get("payload_file", os.path.join(build_dir, "upload_payload.json"))
        if target_lang == "en":
            payload_file = base_payload
        else:
            p_stem, p_ext = os.path.splitext(base_payload)
            payload_file = f"{p_stem}_{target_lang}{p_ext or '.json'}"
        payload = {
            "snippet": {
                "title": config.get("video_title", f"{novel_slug.upper()} Ch {start_ch}-{end_ch}"),
                "description": f"{config.get('desc_header', '')}{chr(10).join(timestamps)}{config.get('desc_footer', '')}",
                "tags": config.get("tags", []),
                "categoryId": "24",
                "defaultLanguage": "hi-IN" if target_lang == "hi" else ("bn-IN" if target_lang == "bn" else "en-US")
            },
            "status": {
                "privacyStatus": config.get("privacy_status", "unlisted"),
                "selfDeclaredMadeForKids": False
            },
            "assets": {
                "video_file": os.path.abspath(final_video),
                "thumbnail_file": os.path.abspath(primary_thumb),
                "subtitles_file": os.path.abspath(subtitles_file),
                "subtitles_dir": os.path.abspath(os.path.join(build_dir, "subtitles")),
                "timestamps_file": os.path.abspath(timestamps_file)
            }
        }
        if AIOFILES_AVAILABLE:
            async with aiofiles.open(payload_file, "w", encoding="utf-8") as f:
                await f.write(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            with open(payload_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        log_success(f"Upload payload generated: '{payload_file}'")

    # ---------------------------------------------------------
    # STEP 3: Closed-Loop Registry Final Safety Flush
    # ---------------------------------------------------------
    finalize_and_merge_master_registry(novel_slug, stage_file, target_language=target_lang)
    log_success(f"Master novel_entities_registry{lang_suffix}.json merged and verified.")

    # ---------------------------------------------------------
    # PHASE 6: Multilingual Subtitles Engine
    # ---------------------------------------------------------
    subtitles_bundle = {}
    if config.get("enable_subtitles", target_lang == "en"):
        log_info(f"[{novel_slug}] Starting Post-Render Multilingual Subtitle Translations...")
        target_langs = config.get("subtitle_languages", [
            "de", "es", "pt", "ru", "hi", "bn", "ms", "tl", "fr", "fi", "ja", "pl", "ur", "ar", "vi"
        ])
        subtitles_bundle = generate_subtitles_bundle(
            base_subtitles=all_subtitles,
            build_dir=build_dir,
            target_languages=target_langs
        )
        log_success(f"Multilingual subtitles complete: '{os.path.join(build_dir, 'subtitles')}' ({len(subtitles_bundle)} tracks)")

    # ---------------------------------------------------------
    # PHASE 7: Summary Dashboard
    # ---------------------------------------------------------
    video_status_label = (
        f"{os.path.getsize(final_video) // (1024*1024)} MB"
        if final_video and os.path.exists(final_video)
        else "Skipped (Audio-Only)"
    )

    if RICH_AVAILABLE and console:
        summary_table = Table(title="Production Run Summary", border_style="cyan")
        summary_table.add_column("Artifact", style="bold white")
        summary_table.add_column("Path / Specification", style="cyan")
        summary_table.add_column("Status", style="bold green")

        summary_table.add_row("Total Chapters", f"{start_ch} to {end_ch} ({len(chapter_files)} chs)", "Completed")
        summary_table.add_row("Run Duration", format_timestamp(offset), "Verified")
        summary_table.add_row("Master Audio", final_audio, f"{os.path.getsize(final_audio) // (1024*1024)} MB")
        #summary_table.add_row("Final Video", final_video, f"{os.path.getsize(final_video) // (1024*1024)} MB")
        summary_table.add_row("Final Video", final_video or "Disabled (generate_video=False)", video_status_label)
        summary_table.add_row("Subtitles Tracks", f"{len(subtitles_bundle)} Languages in build/subtitles/", "Soft CC Ready")
        summary_table.add_row("YouTube Payload", payload_file or "No Payload Generated", "Metadata Ready")

        console.print("\n")
        console.print(summary_table)
        console.print("\n")
    else:
        print("\n" + "=" * 78)
        print("PRODUCTION RUN COMPLETED SUCCESSFULLY")
        print(f"* Audio: {final_audio} ({os.path.getsize(final_audio) // (1024*1024)} MB)")
        if final_video and os.path.exists(final_video):
            print(f"* Video: {final_video} ({video_status_label})")
        else:
            print("* Video: Skipped (generate_video=False)")
        print(f"* Subtitles: {len(subtitles_bundle)} tracks in build/subtitles/")
        print(f"* Duration: {format_timestamp(offset)}")
        print("=" * 78 + "\n", flush=True)

    return {
        "status": "success",
        "audio_path": final_audio,
        "video_path": final_video,
        "audio_file": final_audio,
        "video_file": final_video,
        "duration": offset,
        "timestamps_path": timestamps_file,
        "timestamps_file": timestamps_file,
        "subtitles_path": subtitles_file,
        "subtitles": subtitles_bundle,
        "payload_path": payload_file,
        "upload_payload": payload_file
    }