import hashlib
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from language_voices import get_language_profile, normalize_lang_code

try:
    import ftfy
    FTFY_AVAILABLE = True
except ImportError:
    ftfy = None
    FTFY_AVAILABLE = False

try:
    from rapidfuzz import fuzz, process
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False

try:
    from flashtext2 import KeywordProcessor
    FLASHTEXT_AVAILABLE = True
except ImportError:
    try:
        from flashtext import KeywordProcessor
        FLASHTEXT_AVAILABLE = True
    except ImportError:
        KeywordProcessor = None
        FLASHTEXT_AVAILABLE = False

try:
    import nltk
    from nltk.tokenize import sent_tokenize as _nltk_sent_tokenize
    NLTK_AVAILABLE = True
except ImportError:
    nltk = None
    _nltk_sent_tokenize = None
    NLTK_AVAILABLE = False

try:
    from nltk.sentiment.vader import SentimentIntensityAnalyzer as _NltkVader
    NLTK_VADER_AVAILABLE = True
except ImportError:
    _NltkVader = None
    NLTK_VADER_AVAILABLE = False

try:
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer as _StandaloneVader
    STANDALONE_VADER_AVAILABLE = True
except ImportError:
    _StandaloneVader = None
    STANDALONE_VADER_AVAILABLE = False

try:
    from nrclex import NRCLex
    NRCLEX_AVAILABLE = True
except ImportError:
    NRCLex = None
    NRCLEX_AVAILABLE = False

try:
    import spacy
    try:
        _NLP = spacy.load("en_core_web_sm")
    except Exception:
        _NLP = None
except ImportError:
    _NLP = None

try:
    import gender_guesser.detector as _gender_mod
    _GENDER_DETECTOR = _gender_mod.Detector(case_sensitive=False)
except Exception:
    _GENDER_DETECTOR = None

try:
    import pronouncing
    PRONOUNCING_AVAILABLE = True
except ImportError:
    pronouncing = None
    PRONOUNCING_AVAILABLE = False

try:
    from num2words import num2words
    NUM2WORDS_AVAILABLE = True
except ImportError:
    num2words = None
    NUM2WORDS_AVAILABLE = False

try:
    import language_tool_python
    LANG_TOOL_AVAILABLE = True
except ImportError:
    language_tool_python = None
    LANG_TOOL_AVAILABLE = False

try:
    from deepmultilingualpunctuation import PunctuationModel
    DEEP_PUNCT_AVAILABLE = True
except ImportError:
    PunctuationModel = None
    DEEP_PUNCT_AVAILABLE = False

try:
    import torch
    from transformers import AutoTokenizer, AutoModelForTokenClassification, pipeline as _hf_pipeline
    TORCH_TRANSFORMERS_AVAILABLE = True
except ImportError:
    torch = None
    AutoTokenizer = None
    AutoModelForTokenClassification = None
    _hf_pipeline = None
    TORCH_TRANSFORMERS_AVAILABLE = False

try:
    import cadence_punctuation as _cadence_mod
    CADENCE_PUNCT_AVAILABLE = True
except ImportError:
    _cadence_mod = None
    CADENCE_PUNCT_AVAILABLE = False

_HI_PUNCT_ENGINE = None
_HI_PUNCT_INIT_FAILED = False


try:
    from lexicon_utils import apply_pronunciation_lexicon
except ImportError:
    def apply_pronunciation_lexicon(text: str) -> str:
        return text

try:
    from bengali_phonetic_normalizer import normalize_bengali_phonetics
except ImportError:
    def normalize_bengali_phonetics(text: str) -> str:
        return text

try:
    from registry_utils import FALLBACK_BASE_CHARACTERS
except ImportError:
    FALLBACK_BASE_CHARACTERS = {
        "mc": {"display_name": "Protagonist", "gender": "Male", "voice": "en-US-GuyNeural", "pitch": "+0Hz"},
        "narrator": {"display_name": "Narrator", "gender": "Neutral", "voice": "en-US-ChristopherNeural", "pitch": "-2Hz"},
        "system": {"display_name": "System", "gender": "Neutral", "voice": "en-US-AriaNeural", "pitch": "+0Hz"},
    }

# =====================================================================
# LAZY SINGLETONS FOR NLP & PHONETIC ENGINES
# =====================================================================

_PUNCT_MODEL = None
_PUNCT_INIT_FAILED = False
_LANG_TOOL = None
_LANG_TOOL_INIT_FAILED = False
_VADER_ANALYZER = None
_NLTK_PUNKT_READY: Optional[bool] = None
_NLTK_TAGGER_READY: Optional[bool] = None
_PHONETIC_KP_CS = None
_PHONETIC_KP_CI = None


def _get_punct_model():
    global _PUNCT_MODEL, _PUNCT_INIT_FAILED
    if not DEEP_PUNCT_AVAILABLE or _PUNCT_INIT_FAILED:
        return None
    if _PUNCT_MODEL is None:
        try:
            _PUNCT_MODEL = PunctuationModel()
        except Exception:
            _PUNCT_INIT_FAILED = True
            return None
    return _PUNCT_MODEL


def _get_hindi_punct_engine():
    """
    Lazy-loads cadence-punctuation first, falling back to a torch/transformers
    Indic/multilingual token-classification punctuation model on CPU/GPU.
    """
    global _HI_PUNCT_ENGINE, _HI_PUNCT_INIT_FAILED
    if _HI_PUNCT_INIT_FAILED:
        return None
    if _HI_PUNCT_ENGINE is not None:
        return _HI_PUNCT_ENGINE

    # 1. Primary: cadence-punctuation
    if CADENCE_PUNCT_AVAILABLE and _cadence_mod is not None:
        for attr in ("CadencePunctuator", "Punctuator", "PunctuationModel", "restore_punctuation", "punctuate"):
            obj = getattr(_cadence_mod, attr, None)
            if obj is not None:
                try:
                    instance = obj() if callable(obj) and isinstance(obj, type) else obj
                    _HI_PUNCT_ENGINE = ("cadence", instance)
                    return _HI_PUNCT_ENGINE
                except Exception:
                    continue

    # 2. Fallback: torch + transformers token-classification punctuation pipeline
    if TORCH_TRANSFORMERS_AVAILABLE and _hf_pipeline is not None:
        device_id = 0 if (torch is not None and torch.cuda.is_available()) else -1
        for model_id in (
            "oliverguhr/fullstop-punctuation-multilingual-large",
            "kredor/punctuate-all",
        ):
            try:
                pipe = _hf_pipeline(
                    "token-classification",
                    model=model_id,
                    aggregation_strategy="simple",
                    device=device_id,
                )
                _HI_PUNCT_ENGINE = ("hf", pipe)
                return _HI_PUNCT_ENGINE
            except Exception:
                continue

    _HI_PUNCT_INIT_FAILED = True
    return None


def _restore_hindi_punctuation_ml(text: str) -> str:
    """Runs ML punctuation restoration when a Hindi segment lacks sentence/clause breaks."""
    engine = _get_hindi_punct_engine()
    if engine is None:
        return text

    kind, model = engine
    try:
        if kind == "cadence":
            if callable(model):
                res = model(text)
            elif hasattr(model, "restore_punctuation"):
                res = model.restore_punctuation(text)
            elif hasattr(model, "punctuate"):
                res = model.punctuate(text)
            elif hasattr(model, "predict"):
                res = model.predict(text)
            else:
                return text
            if isinstance(res, list):
                res = " ".join(str(x) for x in res)
            return str(res).strip() if res else text

        if kind == "hf":
            # Strip existing weak punctuation before token-level prediction, then reconstruct
            words = text.split()
            if not words:
                return text
            preds = model(text)
            if not preds:
                return text
            # Re-attach predicted punctuation labels ('.', ',', '?', '!', '-') to token spans
            chars = list(text)
            offset_shift = 0
            for ent in preds:
                label = str(ent.get("entity_group") or ent.get("entity") or "").strip()
                end_idx = int(ent.get("end", -1))
                if end_idx <= 0 or end_idx > len(text):
                    continue
                punct_char = ""
                if label in (".", "PERIOD", "FULLSTOP", "।"):
                    punct_char = "।"
                elif label in (",", "COMMA"):
                    punct_char = ","
                elif label in ("?", "QUESTION"):
                    punct_char = "?"
                elif label in ("!", "EXCLAMATION"):
                    punct_char = "!"
                if punct_char:
                    pos = end_idx + offset_shift
                    if pos <= len(chars) and (pos == 0 or chars[pos - 1] not in ".!?,;:।"):
                        chars.insert(pos, punct_char)
                        offset_shift += 1
            return "".join(chars)
    except Exception:
        return text
    return text


def normalize_hindi_punctuation(text: str) -> str:
    """
    Cleans Google Translate & ML punctuation artifacts for Devanagari Hindi:
    - Converts sentence-ending ASCII '.' (not inside numbers/abbreviations) to '।'
    - Repairs spacing around '।', ',', '?', '!'
    - Removes duplicate/colliding marks (',।', '।,', '.।', '।.', '।]।')
    """
    if not text:
        return ""

    s = " ".join(text.strip().split())

    # 0. Repair split honorific abbreviations ("डॉ। ली" / "मि। शर्मा" -> "डॉ. ली" / "मि. शर्मा")
    s = re.sub(r"\b(डॉ|मि|श्रीमती|प्रो|असि|कर्नल|मेजर|कैप्टन)\s*[।.]\s*", r"\1. ", s)

    # 1. Convert ASCII '.' after Devanagari characters or closing quotes/brackets into '।'
    #    Preserves decimals like '78.6%' or '06.20' and Devanagari honorifics
    s = re.sub(r"(?<!डॉ)(?<!मि)(?<!प्रो)(?<=[\u0900-\u097F\"'\)\]])\.(?=\s|$|[\"'\)\]])", "।", s)

    # 2. Remove space before punctuation, ensure single space after punctuation (unless followed by quote/bracket)
    s = re.sub(r"\s+([।,!?;:])", r"\1", s)
    s = re.sub(r"([।,!?;:])(?=[\u0900-\u097FA-Za-z0-9])", r"\1 ", s)

    # 3. Collapse colliding/double punctuation from translation
    s = re.sub(r"[,;:]+\s*([।.!?])", r"\1", s)
    s = re.sub(r"([।!?])\s*[,;:.]+", r"\1", s)
    s = re.sub(r"([।.!?])([\]\)\"'])\s*[।.]+", r"\1\2", s)
    s = re.sub(r"।\s*।+", "।", s)

    return re.sub(r"\s{2,}", " ", s).strip()

def _get_language_tool():
    global _LANG_TOOL, _LANG_TOOL_INIT_FAILED
    if not LANG_TOOL_AVAILABLE or _LANG_TOOL_INIT_FAILED:
        return None
    if _LANG_TOOL is None:
        try:
            _LANG_TOOL = language_tool_python.LanguageTool("en-US")
        except Exception:
            _LANG_TOOL_INIT_FAILED = True
            return None
    return _LANG_TOOL


def _get_vader():
    global _VADER_ANALYZER
    if _VADER_ANALYZER is not None:
        return _VADER_ANALYZER
    if NLTK_VADER_AVAILABLE and _NltkVader is not None:
        try:
            _VADER_ANALYZER = _NltkVader()
            return _VADER_ANALYZER
        except Exception:
            pass
    if STANDALONE_VADER_AVAILABLE and _StandaloneVader is not None:
        try:
            _VADER_ANALYZER = _StandaloneVader()
            return _VADER_ANALYZER
        except Exception:
            pass
    return None


def _nltk_split_sentences(text: str) -> Optional[List[str]]:
    global _NLTK_PUNKT_READY
    if not NLTK_AVAILABLE or _nltk_sent_tokenize is None or _NLTK_PUNKT_READY is False:
        return None
    try:
        res = _nltk_sent_tokenize(text)
        _NLTK_PUNKT_READY = True
        return res
    except LookupError:
        _NLTK_PUNKT_READY = False
        return None
    except Exception:
        return None


def _nltk_pos_tag_words(words: List[str]) -> Optional[List[Tuple[str, str]]]:
    global _NLTK_TAGGER_READY
    if not NLTK_AVAILABLE or nltk is None or _NLTK_TAGGER_READY is False:
        return None
    try:
        tagged = nltk.pos_tag(words)
        _NLTK_TAGGER_READY = True
        return tagged
    except LookupError:
        _NLTK_TAGGER_READY = False
        return None
    except Exception:
        return None


_MALE_KINSHIP_RE = re.compile(
    r"\b(?:(?:his|her|my|their|the)\s+)?"
    r"(?:father(?:-[a-z]+)?|dad(?:dy)?|brother(?:-[a-z]+)?|bro|son(?:-[a-z]+)?|"
    r"uncle|husband|grandfather|grandpa)\b",
    re.I,
)

_FEMALE_KINSHIP_RE = re.compile(
    r"\b(?:(?:his|her|my|their|the)\s+)?"
    r"(?:mother(?:-[a-z]+)?|mom(?:my)?|sister(?:-[a-z]+)?|sis|daughter(?:-[a-z]+)?|"
    r"aunt|wife|grandmother|grandma)\b",
    re.I,
)

_FEMALE_ROLE_OR_CUE_RE = re.compile(
    r"\b(?:ms\.?|mrs\.?|miss|lady|madam|queen|princess|empress|duchess|baroness|"
    r"sister|sisters|mother|mom|aunt|wife|bride|widow|daughter-in-law|girl|woman|women|"
    r"heroine|maiden|goddess|pregnant|pregnancy)\b",
    re.I,
)
_MALE_ROLE_OR_CUE_RE = re.compile(
    r"\b(?:mr\.?|sir|lord|king|prince|emperor|duke|baron|brother|brothers|father|dad|"
    r"uncle|husband|son|boy|man|men|village\s+head|elder|grandmaster|captain|commander|"
    r"general|bishop|archbishop|priest|monk|cadet|squire|baker|smith)\b",
    re.I,
)


def identify_name_and_gender(
    raw_name: str,
    context_window: str = "",
    explicit_gender: str = "",
) -> Tuple[str, str]:
    """Resolves a clean character name and gender ('Male', 'Female', or 'Neutral') using spaCy and gender_guesser."""
    if explicit_gender in ("Male", "Female", "Neutral"):
        clean_exp = re.sub(r"[^A-Za-z0-9\s'-]", "", raw_name or "").strip()
        return (clean_exp or "Unknown", explicit_gender)

    cleaned = re.sub(r"^(?:The|A|An)\s+", "", (raw_name or "").strip(), flags=re.I)
    cleaned = re.sub(r"[^A-Za-z0-9\u0900-\u097F\s'-]", "", cleaned).strip()
    if not cleaned:
        return ("Unknown", "Neutral")

    low = cleaned.lower()
    if low in ("narrator", "system"):
        return (cleaned.title(), "Neutral")

    resolved_name = cleaned
    if _NLP is not None and context_window and len(cleaned) <= 28:
        try:
            doc = _NLP(context_window[:6000])
            for ent in doc.ents:
                if ent.label_ == "PERSON":
                    ent_clean = re.sub(r"^(?:The|A|An)\s+", "", ent.text.strip(), flags=re.I).strip()
                    if ent_clean and low in ent_clean.lower() and len(ent_clean) <= 32:
                        resolved_name = ent_clean
                        break
        except Exception:
            pass

    if resolved_name.islower() and re.fullmatch(r"[a-z0-9\s'-]+", resolved_name):
        resolved_name = " ".join(
            w.capitalize() if w.lower() not in ("of", "the", "and") else w.lower()
            for w in resolved_name.split()
        )
        if resolved_name and resolved_name[0].islower():
            resolved_name = resolved_name[0].upper() + resolved_name[1:]

    res_low = resolved_name.lower()
    tokens = res_low.split()
    first_tok = tokens[0] if tokens else ""
    last_tok = tokens[-1] if tokens else ""

    if (
        res_low in COMMON_FEMALE_NAMES
        or first_tok in COMMON_FEMALE_NAMES
        or last_tok in COMMON_FEMALE_NAMES
    ):
        return (resolved_name, "Female")

    if (
        res_low in COMMON_MALE_NAMES
        or first_tok in COMMON_MALE_NAMES
        or last_tok in COMMON_MALE_NAMES
    ):
        return (resolved_name, "Male")

    if _GENDER_DETECTOR is not None:
        candidate_tokens: List[str] = []
        for tok in (last_tok, first_tok) + tuple(tokens):
            alpha_tok = re.sub(r"[^a-z]", "", tok)
            if len(alpha_tok) >= 2 and alpha_tok not in candidate_tokens:
                candidate_tokens.append(alpha_tok)

        for alpha_tok in candidate_tokens:
            try:
                guess = _GENDER_DETECTOR.get_gender(alpha_tok)
                if guess in ("female", "mostly_female"):
                    return (resolved_name, "Female")
                if guess in ("male", "mostly_male"):
                    return (resolved_name, "Male")
            except Exception:
                pass

    combined_ctx = f"{resolved_name} {context_window}"
    f_hits = len(_FEMALE_ROLE_OR_CUE_RE.findall(combined_ctx)) + len(FEMALE_LEXICAL_CUES.findall(combined_ctx))
    m_hits = len(_MALE_ROLE_OR_CUE_RE.findall(combined_ctx)) + len(MALE_LEXICAL_CUES.findall(combined_ctx))

    if f_hits > m_hits:
        return (resolved_name, "Female")
    if m_hits > f_hits:
        return (resolved_name, "Male")

    if len(last_tok) >= 4 and last_tok.endswith(("ia", "ina", "elle", "ette", "lyn", "lily", "rose", "zhu")):
        return (resolved_name, "Female")

    return (resolved_name, "Male")


# =====================================================================
# AUTHORIZED DIRECTIVE CONSTANTS & VOICE POOLS
# =====================================================================

AUTHORIZED_FEMALE_VOICES = [
    "en-US-AvaMultilingualNeural",
    "en-US-JennyNeural",
    "en-US-EmmaMultilingualNeural",
    "en-US-AriaNeural",
    "en-US-MichelleNeural",
    "en-US-AvaNeural",
    "en-US-EmmaNeural",
]

AUTHORIZED_MALE_VOICES = [
    "en-US-AndrewMultilingualNeural",
    "en-US-GuyNeural",
    "en-US-BrianMultilingualNeural",
    "en-US-EricNeural",
    "en-US-SteffanNeural",
    "en-US-RogerNeural",
    "en-US-AndrewNeural",
    "en-US-BrianNeural",
]

FEMALE_VOICE_SET = set(AUTHORIZED_FEMALE_VOICES)
MALE_VOICE_SET = set(AUTHORIZED_MALE_VOICES) | {"en-US-ChristopherNeural"}

SFX_KEYS = frozenset({
    "footsteps", "run", "tiptoe", "horseandcart", "steps_indoor", "patter", "heavy_steps", "car", "screech",
    "creak", "crackle", "thunder", "drip", "wind", "forest", "ocean", "crickets", "rain",
    "hum", "whoosh", "teleport",
    "impact", "thud", "blade", "armor", "slash", "monster", "wardrum", "pain", "gunshot", "explosion", "snarl",
    "chime", "levelup", "interface", "swish", "quest", "alert",
    "achievement", "reward", "loot", "coin", "chest", "equip",
    "heartbeat", "gasp", "knock", "rustle", "splash", "squeak", "sigh", "slam", "clock", "glass_break", "paper",
    "short_breath_male", "short_breath_female",
    "market", "cheer", "disappointed", "dishes", "eating", "cooking",
    "heartwarm", "intimate",
    "whisper", "haunt", "howl", "bells", "gong", "crow", "bark", "steam_engine",
})

BGM_MOODS = frozenset({
    "combat", "tension", "sorrow", "wonder", "warmth",
    "intrigue", "triumph", "dread", "playful", "no_mood",
})

PITCH_TIERS = frozenset({
    "abyssal_floor", "grave_somber", "grim_rumble", "menacing_growl",
    "subdued_mournful", "intimate_whisper", "authoritative_low",
    "narrator_anchor", "thoughtful_drawl", "conversational_mid",
    "engaged_alert", "neutral_statement", "buoyant_lift", "inquisitive_tilt",
    "lung_reset_entry", "tense_strained", "urgent_command", "alarmed_spike",
    "defiant_shout", "frantic_screech", "hysterical_peak",
})

ONOMATOPOEIA_MAP = {
    "boom": "explosion",
    "booom": "explosion",
    "boooom": "explosion",
    "boooooom": "explosion",
    "kaboom": "explosion",
    "kabooooom": "explosion",
    "krakoom": "explosion",
    "kraakoom": "explosion",
    "thoom": "explosion",
    "fwoom": "whoosh",
    "whoosh": "whoosh",
    "whooooom": "whoosh",
    "bwhoom": "explosion",
    "bwhooooom": "explosion",
    "bang": "gunshot",
    "twang": "blade",
    "shing": "blade",
    "shaaa": "slash",
    "crack": "impact",
    "craaaack": "impact",
    "clang": "impact",
    "clink": "coin",
    "scratch": "rustle",
    "shatter": "glass_break",
    "thunk": "thud",
    "thock": "thud",
    "thud": "thud",
    "crunch": "impact",
    "pierce": "blade",
    "dong": "bells",
    "bong": "bells",
    "chime": "chime",
    "pop": "impact",
    "poof": "whoosh",
    "rip": "slash",
    "pu": "slash",
    "hum": "hum",
    "hiss": "steam_engine",
    "zap": "impact",
    "zzz": "impact",
    "gasp": "gasp",
    "beep": "alert",
    "ring": "chime",
    "ding": "chime",
    "roar": "monster",
    "roooaaar": "monster",
    "rooooooaaaaarrrr": "monster",
    "graaaah": "monster",
    "ggrrraaaaaahhhhh": "monster",
    "shriek": "monster",
    "shrieeeek": "monster",
    "bwooooooom": "wardrum",
    "rumble": "thunder",
}

# =====================================================================
# FLASHTEXT2 + REGEX PRONUNCIATION & TTS SANITIZATION ENGINE
# =====================================================================

STATIC_PHONETIC_CASE_SENSITIVE: Dict[str, str] = {
    "Qi": "Chee",
    "qi": "chee",
    "AoE": "A-O-E",
    "HP": "H-P",
    "MP": "M-P",
    "XP": "X-P",
    "DNA": "D-N-A",
    "HUD": "H-U-D",
}

STATIC_PHONETIC_CASE_INSENSITIVE: Dict[str, str] = {
    # Cultivation, Fantasy & LitRPG Core Terms
    "Dantian": "Dahn-tyen",
    "Mana": "Mah-nah",
    "Wyvern": "Why-vern",
    "Aether": "Ee-ther",
    "Nephilim": "Neh-fih-lim",
    "Incubus": "In-kyoo-bus",
    "Succubus": "Suk-yoo-bus",
    "Homunculi": "Ho-mung-kyoo-lye",
    "Homunculus": "Ho-mung-kyoo-lus",
    "Alraune": "Ahl-row-neh",
    "Chthonic": "Thon-ik",
    "Wuxia": "Woo-shyah",
    # Proper Names, Places & Clans across novels
    "Aedan": "Ay-dan",
    "Brocéliande": "Bro-say-lee-ahnd",
    "Broceliande": "Bro-say-lee-ahnd",
    "Nimue": "Nim-way",
    "Gawain": "Gah-wayn",
    "Caer-Londin": "Kair Lon-din",
    "Caerleon": "Kair-lee-on",
    "Tintagel": "Tin-taj-el",
    "Caliburn": "Kal-ih-burn",
    "Excalibur": "Eks-kal-ih-bur",
    "Aethelon": "Ay-theh-lon",
    "Malakor": "Mal-ah-kor",
    "Dubricus": "Doo-brih-kus",
    "Pellinore": "Pel-ih-nor",
    "Fomorian": "Fo-mor-ee-an",
    "Seimei": "Say-may",
    "Virigil": "Vih-rih-jil",
    "Ying Yue": "Ying Yweh",
    "Bingyue": "Bing-yweh",
    "Wan Er": "Wahn Air",
    "Wan Li": "Wahn Lee",
    "Luo": "Lwo",
    "Erebus": "Eh-reh-bus",
    "Lilieth": "Lil-ee-eth",
    "Xenos": "Zee-nos",
    "Yuffy": "Yoo-fee",
    "Celia": "See-lee-ah",
    "Olgor": "Ol-gor",
    "Fatima": "Fah-tee-mah",
    # Censored & Stripped Profanity
    "b**ch": "bitch",
    "b*tch": "bitch",
    "bch": "bitch",
    "s**t": "shit",
    "sht": "shit",
    "a**": "ass",
    # Interjections & Casual Contractions
    "Ahn": "Ahhn",
    "Opsss": "Oops",
    "Opss": "Oops",
    "C'mon": "Come on",
    "ba-dump": "ba dump",
    "Guha": "Guh-ha",
}

PHONETIC_REGEX_FALLBACK_MAP: List[Tuple[re.Pattern, Any]] = [
    (re.compile(r"\bLv\.?\s*(\d+)", re.I), r"Level \1"),
    (re.compile(r"\bf\*\*k(?:ing|ed|er)?\b", re.I), lambda m: "fuck" + m.group(0)[4:]),
    (re.compile(r"\bfck(?:ing|ed|er)?\b", re.I), lambda m: "fuck" + m.group(0)[3:]),
    (re.compile(r"\bSh-!"), "Shh!"),
    # System / Technical Syntax, Ratios & Version Strings ($44/120$, 14/20, v2.4, ==, |, <>)
    (re.compile(r"\s*<>\s*"), " the game "),
    (re.compile(r"\$(\d+)/(\d+)\$"), r"\1 of \2"),
    (re.compile(r"\b(\d+)/(\d+)\b"), r"\1 of \2"),
    (re.compile(r"\bv(\d+)\.(\d+)\b", re.I), r"version \1 point \2"),
    (re.compile(r"\s*==\s*"), " equals "),
    (re.compile(r"\s*\|\s*"), ". "),
    # Time Stamps & Slash Word Compounds
    (re.compile(r"\s*-->\s*"), " to "),
    (re.compile(r"\(\+\)"), " Plus"),
    (re.compile(r"\b(\d{1,2})\.(\d{2})\s*(AM|PM)\b", re.I), r"\1:\2 \3"),
    (re.compile(r"\b([a-zA-Z]{2,})/([a-zA-Z]{2,})\b"), r"\1 and \2"),
    (re.compile(r"\bNO\.\s*YOU\.\s*DON'?T!+", re.I), "No, you don't!"),
]


def _get_phonetic_processors():
    global _PHONETIC_KP_CS, _PHONETIC_KP_CI
    if not FLASHTEXT_AVAILABLE or KeywordProcessor is None:
        return None, None
    if _PHONETIC_KP_CS is None:
        kp_cs = KeywordProcessor(case_sensitive=True)
        for k, v in STATIC_PHONETIC_CASE_SENSITIVE.items():
            kp_cs.add_keyword(k, v)
        _PHONETIC_KP_CS = kp_cs
    if _PHONETIC_KP_CI is None:
        kp_ci = KeywordProcessor(case_sensitive=False)
        for k, v in STATIC_PHONETIC_CASE_INSENSITIVE.items():
            kp_ci.add_keyword(k, v)
        _PHONETIC_KP_CI = kp_ci
    return _PHONETIC_KP_CS, _PHONETIC_KP_CI


def apply_fast_phonetic_rules(text: str) -> str:
    """Applies O(N) flashtext2 bulk respellings plus dynamic regex & num2words conversions."""
    kp_cs, kp_ci = _get_phonetic_processors()
    if kp_cs is not None and kp_ci is not None:
        text = kp_cs.replace_keywords(text)
        text = kp_ci.replace_keywords(text)
    else:
        for k, v in STATIC_PHONETIC_CASE_SENSITIVE.items():
            text = re.sub(rf"\b{re.escape(k)}\b", v, text)
        for k, v in STATIC_PHONETIC_CASE_INSENSITIVE.items():
            text = re.sub(rf"\b{re.escape(k)}\b", v, text, flags=re.I)

    for pat, repl in PHONETIC_REGEX_FALLBACK_MAP:
        text = pat.sub(repl, text)

    if NUM2WORDS_AVAILABLE and num2words is not None:
        # Convert standalone percentage decimals ("38.4%" -> "38 point 4 percent") cleanly
        text = re.sub(
            r"\b(\d+)\.(\d+)%",
            lambda m: f"{m.group(1)} point {m.group(2)} percent",
            text,
        )

    return text


def is_known_english_word(word: str) -> bool:
    """Uses CMU Pronouncing Dictionary (pronouncing) to check if a word has standard English phonemes."""
    if not PRONOUNCING_AVAILABLE or pronouncing is None:
        return True
    clean = re.sub(r"[^a-zA-Z]", "", word).lower()
    if len(clean) <= 2:
        return True
    try:
        return bool(pronouncing.phones_for_word(clean))
    except Exception:
        return True


# =====================================================================
# CROSS-CHAPTER ALIASES, NAME LEXICONS & EPITHET MAPPINGS
# =====================================================================

KNOWN_ALIAS_GROUPS: Dict[str, Tuple[str, ...]] = {
    "fang": ("fang", "fong", "fawn"),
    "wan li": ("wan li", "wanli", "wanley"),
    "wan er": ("wan er", "waner", "wan air", "one air"),
    "luo bingyue": ("luo bingyue", "ingue", "ying yue", "yurining yua"),
    "aedan": ("aedan", "devlin", "devlin vance", "devlin-aedan"),
    "morgan le fay": ("morgan le fay", "morgan", "queen morgan", "lady morgan"),
}

COMMON_FEMALE_NAMES = frozenset({
    "fatima", "ember", "fang", "fong", "fawn", "helen", "wan li", "wan er", "luo bingyue", "ying yue",
    "ingue", "fina", "julia", "ada", "zeta", "pearl", "camila", "emma", "olivia", "celia", "mia",
    "diamond", "ivy", "luna", "yuffy", "maria", "foxy", "lilieth", "gabrielle", "kitty", "tiffany",
    "ruby", "briar", "morwenna", "nimue", "seraphina", "vespera", "morgan", "morgana", "elda",
    "lyra", "sera", "alice", "amelia", "anna", "aria", "athena", "audrey", "aurora", "ava", "bella",
    "charlotte", "chloe", "claire", "clara", "daisy", "diana", "elena", "elizabeth", "ella", "ellie",
    "elise", "emily", "eris", "eva", "evelyn", "felicia", "fiona", "freya", "grace", "hannah", "harper",
    "hazel", "iris", "isabella", "jade", "jane", "jasmine", "jenny", "jessica", "kate", "katherine",
    "katie", "kayla", "kylie", "laura", "layla", "leah", "lily", "lucy", "lydia", "madison", "maya",
    "megan", "melissa", "michelle", "mira", "molly", "naomi", "natalie", "nicole", "nina", "nora",
    "paige", "penelope", "rachel", "rebecca", "riley", "rose", "rosie", "sadie", "samantha", "sara",
    "sarah", "savannah", "scarlett", "selena", "serena", "sophia", "sophie", "stella", "summer",
    "sylvia", "taylor", "valerie", "vanessa", "victoria", "violet", "vivian", "wendy", "yuna", "zoe",
    "angel", "goddess", "queen", "princess", "duchess", "lady", "madam", "maiden", "woman", "girl",
    "sister", "mother", "aunt", "wife", "bride", "maid", "waitress", "receptionist", "heroine",
    "daughter-in-law", "gossipmonger", "housewife", "housewives", "villager", "peasant", "ruozhu",
    "yun zhi", "zhi", "dryad", "lynx", "lamia", "serpent", "navigatrix", "baroness",
})

COMMON_MALE_NAMES = frozenset({
    "will", "cloud", "ethan", "damian", "erebus", "damon", "xenos", "bern", "ian", "miguel", "yihong",
    "zepei", "zehao", "shugen", "liu", "san", "lu yang", "meng jingzhou", "dai bufan", "man gu", "river spirit",
    "zashan", "heiden", "aster", "alvero", "zen", "aedan", "devlin", "merlin", "arthur", "kay",
    "ector", "geraint", "gawain", "pellinore", "thrain", "marcus", "brannoc", "lot", "mark",
    "urien", "carados", "brandegoris", "dubricus", "accolon", "malakor", "vane", "hollis",
    "torin", "wulfstan", "uther", "adam", "aiden", "alex", "alexander", "andrew", "anthony",
    "ben", "benjamin", "brad", "brandon", "brian", "caleb", "carlos", "charles", "chris",
    "christopher", "cole", "connor", "daniel", "david", "derek", "devon", "dominic", "dylan",
    "edward", "eli", "elijah", "eric", "evan", "felix", "frank", "gabriel", "garrett", "gavin",
    "george", "grant", "greg", "guy", "harry", "henry", "hunter", "isaac", "ivan", "jack",
    "jackson", "jacob", "jake", "james", "jason", "jay", "jeff", "jeremy", "john", "jonathan",
    "jordan", "joseph", "josh", "joshua", "julian", "justin", "kai", "kane", "kevin", "kyle",
    "lance", "leo", "leon", "liam", "logan", "lucas", "luke", "martin", "mason", "matt",
    "matthew", "max", "michael", "miles", "nathan", "nicholas", "nick", "noah", "nolan", "oliver",
    "oscar", "owen", "patrick", "paul", "peter", "philip", "ray", "raymond", "rex", "richard",
    "robert", "roger", "roman", "ryan", "sam", "samuel", "scott", "sean", "sebastian", "seth",
    "shane", "simon", "steffan", "stephen", "steve", "steven", "thomas", "tim", "tom", "tony",
    "travis", "trevor", "tristan", "tyler", "victor", "vincent", "walter", "warren", "wayne",
    "william", "wyatt", "xavier", "zach", "king", "prince", "duke", "lord", "sir", "father",
    "brother", "uncle", "husband", "boy", "man", "guard", "knight", "commander", "captain",
    "master", "elder", "grandmaster", "emperor", "baron", "archbishop", "admiral", "baker", "cadet",
})

# =====================================================================
# COMPILED REGEX PATTERNS (CORE DIRECTIVES 1 - 6)
# =====================================================================

RE_ALPHANUM = re.compile(r"[^\W_]", re.UNICODE)
RE_SCENE_BREAK = re.compile(r"^[\s*\-=~_#]{3,}$")

RE_AD_OR_NOTE_LINE = re.compile(
    r"^(?:"
    r"Ads\s+by\s+Pubfuture|Pubfuture\s+Ads|"
    r">?\s*Read\s+more\s+than\s+\d+\s+chapters|"
    r">?\s*NEW!\s*(?:Extra\s+R18|\[18\+\s*ASMR\])|"
    r"My\s+(?:Patreon-?page|ko-fi\s+page|Discord)|"
    r"Note\s*:|P\.?S\.?\s*:|"
    r"ACT\s+[IVX]+\s*:.*|"
    r"CHAPTER\s+\d+\s*:.*|"
    r"Chapter\s+\d+\.\s+.*|"
    r".*?\s+Chapter\s+\d+\.\s+.*"
    r")$",
    re.I,
)

RE_SYSTEM_LINE = re.compile(
    r"^(?:[\[\【\〖\『\《\［\{]\s*)?"
    r"(?:Ding!|The\s+Pendragon\s+Codex|Corrupted\s+System|Corrupted\s+Codex|Caer-Londin\s+Harbor\s+Status|"
    r"Rebel\s+Coalition\s+Fracture\s+Event|System(?:\s+(?:Alert|Message|Warning|Notice|Notification))?|"
    r"Warning!|Notice:|Announcement:|Prompt:|Quest(?:\s+(?:Updated|Alert|Complete))?:|"
    r"Status(?:\s+Window)?:|Stats?(?:\s+Points)?\s*:|Skill(?:\s+Acquired)?:|Level\s+Up!?|Your\s+level\s+has\s+increased|"
    r"You\s+Have\s+Killed|Rank\s*:|Duration\s*:|Cooldown\s*:|Investment\s+Complete|Target\s*:|"
    r"First\s+Investment|Bond\s+Established|Host\s+System|Due\s+to\s+successful|Dual\s+Affinity|"
    r"Permanent\s+Stat\s+Gains|Starter\s+Survivor\s+Pack|Claim\s+now\??|"
    r"(?:Strength|Agility|Vitality|Perception|Intelligence|Endurance|Luck|Resistance|Speed|HP|MP|SP)\s*:\s*[+-]?\d+|"
    r"Inventory:|Reward:|Job\s+selection\s+complete\.|Naming\s+successful\.|Please\s+select\s+a\s+birthplace|City\s+confirmed\.)"
    r".*$",
    re.I,
)
RE_BRACKETED_SYSTEM_PARA = re.compile(r"^[\[\【\〖\『\《\［]([^\]\】\〗\』\》\］]{1,500})[\]\】\〗\』\》\］]$", re.S)
RE_SYSTEM_INLINE = re.compile(
    r"(?:[\[\【\〖\『\《\［\{])(?:Ding!|The\s+Pendragon\s+Codex|System|Notice|Warning|Announcement|Prompt|Quest|Stat|Skill|Level|Lv\.|Inventory|Reward|Host|Instilling|Rank|Duration|Cooldown|Investment|Target|Dual\s+Affinity|Starter).*?(?:[\]\】\〗\』\》\］\}])",
    re.I,
)

RE_QUOTE_SPAN = re.compile(r'("[^"]+"|\u201c[^\u201d]+\u201d)')
RE_INLINE_SINGLE_THOUGHT = re.compile(
    r"(?:^|(?<=\s))['\u2018\u2019]((?:[^'\u2019]|(?<=\w)['\u2019](?=\w)){3,220}?)['\u2019](?=\s|$|[.,!?])"
)
RE_MULTI_ASTERISK_SFX = re.compile(r"^\*[^*]{1,35}\*(?:\s+\*[^*]{1,35}\*)*$")
RE_STANDALONE_ONOMATOPOEIA = re.compile(
    r"^\*?(?:(?:b+o+m|kab+o+m|kr+ak+o+m|th+o+m|fwoom(?:[\s\u2014-]+fwoom)*|wh+o+m|bwho+m|bang|twang|shing|shaaa|beep|ring|ding|cr+ack|cl+ang|clink|scratch|shatter|thunk|thock|thud|crunch|pierce|dong|bong|chime|pop|poof|hiss|zap|z{2,}|gasp|r+o+a+r+|g+r+a+h+|shri+e+k|bwo+m|rumble|t-t)[!?.,\u2014\s*-]*)+\*?$",
    re.I,
)

SPEECH_VERBS = (
    r"said|replied|asked|whispered|murmured|shouted|yelled|screamed|muttered|"
    r"laughed|chuckled|sighed|groaned|growled|snarled|barked|snapped|hissed|"
    r"exclaimed|declared|announced|continued|added|answered|called|cried|"
    r"stammered|stuttered|pleaded|begged|teased|joked|mocked|sneered|scoffed|"
    r"pouted|breathed|gasped|whimpered|roared|bellowed|commanded|ordered|"
    r"conducted|enumerated|reminded|apologized|interrupted|blurted|retorted|"
    r"complained|explained|clarified|guessed|suggested|concluded|refused|"
    r"greeted|followed|defended|commented|tried|spoke|told|warned|cheered|"
    r"purred|drawled|wheezed|grumbled|observed|countered|advised|demanded|"
    r"vowed|proclaimed|crowed|interjected|rumbled|noted|reported|exhaled|echoed|finished|"
    r"कहा|जवाब दिया|पूछा|फुसफुसाया|बड़बड़ाया|चिल्लाया|चीखा|गुस्से से चिल्लाया|बुदबुदाया|"
    r"हँसा|मुस्कुराया|आह भरी|कराहा|गुर्राया|दहाड़ा|भौंका|झल्लाया|फुफकारा|"
    r"चौंका|घोषणा की|ऐलान किया|आगे कहा|जोड़ा|उत्तर दिया|पुकारा|रोया|"
    r"हकलाया|लड़खड़ाया|विनती की|गिड़गिड़ाया|चिढ़ाया|मज़ाक किया|मज़ाक उड़ाया|व्यंग्य किया|ताने मारे|"
    r"मुँह फुलाया|साँस ली|हाँफा|सिसका|गरजा|ज़ोर से चिल्लाया|हुक्म दिया|आदेश दिया|"
    r"संचालन किया|गिनाया|याद दिलाया|माफ़ी माँगी|टोका|बोल पड़ा|पलटवार किया|"
    r"शिकायत की|समझाया|स्पष्ट किया|अंदाज़ा लगाया|सुझाव दिया|निष्कर्ष निकाला|मना किया|"
    r"अभिवादन किया|पीछे आया|बचाव किया|टिप्पणी की|कोशिश की|बोला|बताया|चेतावनी दी|उत्साह बढ़ाया|"
    r"म्याऊँ किया|खींचकर बोला|हाँफते हुए बोला|भुनभुनाया|गौर किया|विरोध किया|सलाह दी|माँग की|"
    r"कसम खाई|दावा किया|शेखी बघारी|बीच में बोला|गड़गड़ाया|ध्यान दिया|सूचना दी|साँस छोड़ी|दोहराया|खत्म किया"
)

ROLE_EPITHETS = (
    r"cadet|baker|baron|captain|sergeant|priest|bishop|archbishop|king|duke|queen|"
    r"navigatrix|admiral|smith|dwarf|elf|dryad|lynx|lamia|serpent|scout|knight|"
    r"warden|guard|woman|girl|man|boy|witch|envoy|fence|monarch|lord|lady|daughter-in-law|"
    r"spirit|river\s+spirit|teacher|instructor|professor|student|friend|classmate|"
    r"examiner|host|disciple|senior|junior|elder|youth|young\s+man|old\s+man|homeowner|spokesman"
)

RE_POST_QUOTE_SV = re.compile(
    rf"^[,.\s]*((?:[A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?|he|she|they|i|the\s+(?:[a-z-]+\s+){{0,3}}(?:{ROLE_EPITHETS}))"
    rf"(?:,\s*[^.!?]+?,|\s+[a-z]+ly|\s+suddenly|\s+quickly|\s+slowly|\s+also|\s+just|\s+quietly|\s+angrily|\s+shyly|\s+calmly|\s+grimly|\s+softly|\s+sharply|\s+warmly|\s+darkly|\s+smoothly|\s+hoarsely|\s+fiercely|\s+cleanly|\s+evenly|\s+dryly|\s+lightly)?"
    rf"\s+(?:{SPEECH_VERBS})\b[^.!?]*[.!?]?)",
    re.I,
)
RE_POST_QUOTE_VS = re.compile(
    rf"^[,.\s]*(?:{SPEECH_VERBS})\s+((?:[A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?|he|she|they|i|the\s+(?:[a-z-]+\s+){{0,3}}(?:{ROLE_EPITHETS})))\b",
    re.I,
)
RE_POST_QUOTE_INDIRECT = re.compile(
    r"^(?:(?:finally|then|after|ignoring|hearing|with|at)\s+)?"
    r"(?:(her|his|my)\s+(?:voice|words|complaint|plea|sweet\s+moans|question|reminder|tone|answer|reply|giggle|laughter|sigh)|"
    r"([A-Z][a-zA-Z'-]{2,20})'s\s+(?:voice|words|reminder|complaint|plea|question|reply|answer|tone))",
    re.I,
)
RE_NEXT_PARA_ACTOR = re.compile(
    r"^(?:Saying\s+[^,.]+,\s*|After\s+[^,.]+,\s*|With\s+[^,.]+,\s*)?"
    r"([A-Z][a-zA-Z'-]{2,20}(?:\s+[A-Z][a-zA-Z'-]{2,20})?)\b"
)
RE_NAMED_CHARACTER_LEAD = re.compile(
    r"^(?:[A-Z][^,.]{1,45},\s+)?"
    r"([A-Z][a-zA-Z'-]{2,20}(?:\s+[A-Z][a-zA-Z'-]{2,20})?)"
    r"(?:,\s*[^.!?]+?,|\s+(?:quickly|slowly|suddenly|finally|shyly|quietly|softly|gently|simply|just|also|then|angrily|happily|audibly))*\s+"
    r"(?:stood\s+up|spoke|said|replied|asked|answered|whispered|murmured|shouted|muttered|sighed|giggled|laughed|chuckled|"
    r"smiled|frowned|pouted|nodded|shrugged|greeted|complained|retorted|explained|turned(?:\s+towards?)?|looked|stared|landed|dashed|"
    r"took\s+a\s+deep\s+breath|leaned|stopped|blocked|chased|followed|called|added|continued|enumerated|announced|apologized)\b",
)
RE_PRE_QUOTE_TAG = re.compile(
    rf"((?:[A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?|he|she|they|i|the\s+(?:[a-z-]+\s+){{0,3}}(?:{ROLE_EPITHETS}))"
    rf"[^.!?]*?\b(?:{SPEECH_VERBS}|giggled|smiled|frowned|nodded|shrugged|turned(?:\s+towards?)?|stared|looked\s+at|took\s+a\s+deep\s+breath|leaned|stopped)\b[^.!?]*?[:,.]?)\s*$",
    re.I,
)
RE_THOUGHT_TAG = re.compile(
    r"\b(?:I|he|she)\s+(?:thought|wondered|pondered|mused|grumbled\s+internally|asked\s+(?:myself|himself|herself)|"
    r"swore\s+(?:in\s+my\s+heart|to\s+(?:myself|himself|herself))|was\s+thinking)\b",
    re.I,
)

RE_DETACHED_STUTTER = re.compile(r"\b([a-zA-Z])(?:\s+\1){1,4}\s+([a-zA-Z]{2,})\b", re.I)
RE_MULTI_HYPHEN_STUTTER = re.compile(r"\b([a-zA-Z])(?:-\1){1,4}-([a-zA-Z]{2,})\b", re.I)
RE_ELONGATION = re.compile(r"([a-zA-Z])\1{3,}")
RE_SPACED_ELONGATION = re.compile(r"\b([a-zA-Z]{1,3})\s+([a-zA-Z])(?:\s+\2){2,}\b", re.I)

NON_SPEAKER_PROPER_NOUNS = frozenset({
    "i", "me", "my", "mine", "myself", "he", "him", "his", "himself", "she", "her", "hers", "herself",
    "they", "them", "their", "theirs", "themselves", "we", "us", "our", "ours", "ourselves",
    "you", "your", "yours", "yourself", "it", "its", "itself", "this", "that", "these", "those",
    "someone", "somebody", "everyone", "everybody", "anyone", "anybody", "nobody", "none", "both",
    "all", "some", "many", "few", "other", "others", "another", "each", "either", "neither",
    "the", "a", "an", "and", "but", "or", "for", "nor", "yet", "so", "if", "when", "while", "after",
    "before", "as", "then", "however", "therefore", "meanwhile", "suddenly", "finally", "still",
    "even", "although", "though", "because", "since", "until", "unless", "once", "here", "there",
    "what", "who", "whom", "whose", "which", "where", "why", "how", "yes", "no", "oh", "ah", "hey",
    "well", "now", "just", "only", "very", "too", "also", "not", "never", "always", "instead",
    "besides", "moreover", "otherwise", "unfortunately", "fortunately", "luckily", "thankfully",
    "actually", "apparently", "obviously", "probably", "simply", "quickly", "slowly", "quietly",
    "softly", "gently", "loudly", "reflexively", "involuntarily", "immediately", "instantly",
    "sometimes", "occasionally", "usually", "already", "almost", "nearly", "barely", "merely",
    "despite", "without", "within", "inside", "outside", "through", "across", "around", "between",
    "among", "behind", "beneath", "beside", "toward", "towards", "upon", "from", "into", "onto",
    "over", "under", "with", "about", "against", "during", "following", "including", "regarding",
    "again", "anyway", "anyways", "somehow", "honestly", "basically", "literally", "certainly",
    "clearly", "strangely", "weirdly", "next", "first", "second", "third", "last", "today",
    "tomorrow", "yesterday", "morning", "afternoon", "evening", "night", "later", "soon",
    "chapter", "act", "system", "void", "beast", "god", "tamer", "administrator", "skill", "quest",
    "level", "status", "warning", "alert", "notice", "ding", "damn", "holy", "black", "hole",
    "boulder", "done", "shoot", "stop", "remember", "wait", "fine", "true", "right", "sorry",
    "thanks", "thank", "please", "pardon", "truth", "ancient", "family", "families", "kingdom", "kraken",
    "krakens", "demon", "demons", "angel", "angels", "nephilim", "incubus", "devil", "space",
    "dark", "light", "forest", "town", "square", "park", "hotel", "room", "door", "clock", "hearing",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "christmas", "halloween", "patreon", "discord",
    "warden", "sky-beacon", "iron-heart", "camelot", "logres", "lothian", "cornwall", "avalon",
    "hanging monastery", "dao-seeking sect", "tao-seeking sect", "ancient barbarian tribe", "heart-seeking mountain",
})

FEMALE_LEXICAL_CUES = re.compile(
    r"\b(?:she|her|hers|herself|lady|miss|madam|queen|princess|girl|woman|women|female|"
    r"sister|sisters|mother|mom|aunt|maiden|goddess|wife|daughter-in-law|fiancee|old\s+lady|young\s+miss|"
    r"dryad|lynx|lamia|serpent|navigatrix|baroness|dress|skirt|makeup|handbag|maid|actress|"
    r"slut|bitch|plump|mounds|underwear|blush(?:ed|ing)?|bosom|gown)\b",
    re.I,
)
MALE_LEXICAL_CUES = re.compile(
    r"\b(?:he|him|his|himself|lord|sir|mr|king|prince|boy|man|men|male|"
    r"brother|father|dad|uncle|youth|lad|husband|kid|bastard|son|boyfriend|nephew|"
    r"baron|duke|admiral|archbishop|bishop|priest|baker|cadet|sergeant|smith|dwarf|squire)\b",
    re.I,
)


# =====================================================================
# NLP REFINEMENT LAYER (ftfy, Punctuation, LanguageTool, VADER & NRCLex)
# =====================================================================

def refine_text_grammar_and_punctuation(text: str, line_type: str, target_language: str = "en") -> str:
    if FTFY_AVAILABLE and ftfy is not None:
        try:
            text = ftfy.fix_text(text)
        except Exception:
            pass

    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""

    lang_code = normalize_lang_code(target_language)
    words = cleaned.split()

    if lang_code == "hi":
        cleaned = _normalize_hindi_text(cleaned, target_language="hi")
        return _normalize_hindi_text(normalize_hindi_punctuation(cleaned), target_language="hi")
    elif lang_code == "bn":
        cleaned = re.sub(r"(?<=[\u0980-\u09FF\"'\)\]])\.(?=\s|$|[\"'\)\]])", "।", cleaned)
        cleaned = re.sub(r"\s+([।,!?;:])", r"\1", cleaned)
        cleaned = re.sub(r"([।,!?;:])(?=[\u0980-\u09FFA-Za-z0-9])", r"\1 ", cleaned)
        cleaned = re.sub(r"[,;:]+\s*([।.!?])", r"\1", cleaned)
        cleaned = re.sub(r"([।!?])\s*[,;:.]+", r"\1", cleaned)
        cleaned = re.sub(r"([।.!?])([\]\)\"'])\s*[।.]+", r"\1\2", cleaned)
        cleaned = re.sub(r"।\s*।+", "।", cleaned)
        return re.sub(r"\s{2,}", " ", cleaned).strip()

    if len(words) >= 16 and not re.search(r"[.!?,;:।]", cleaned):
        punct_model = _get_punct_model()
        if punct_model is not None:
            try:
                restored = punct_model.restore_punctuation(cleaned)
                if restored and len(restored.split()) == len(words):
                    cleaned = restored.strip()
            except Exception:
                pass

    if lang_code == "en" and line_type in ("Narration", "System") and len(words) >= 4:
        lt = _get_language_tool()
        if lt is not None:
            try:
                corrected = lt.correct(cleaned)
                if corrected and abs(len(corrected) - len(cleaned)) <= max(12, int(len(cleaned) * 0.15)):
                    cleaned = corrected.strip()
            except Exception:
                pass

    return cleaned


def analyze_affect_vader_nrc(text: str) -> Dict[str, Any]:
    compound = 0.0
    vader = _get_vader()
    if vader is not None:
        try:
            scores = vader.polarity_scores(text)
            compound = float(scores.get("compound", 0.0))
        except Exception:
            pass

    nrc_scores: Dict[str, float] = {}
    top_nrc = ""
    if NRCLEX_AVAILABLE and NRCLex is not None:
        try:
            emo_obj = NRCLex(text)
            raw_freq = getattr(emo_obj, "raw_emotion_scores", {}) or {}
            specific = {
                k: float(v)
                for k, v in raw_freq.items()
                if k in ("fear", "anger", "anticipation", "trust", "surprise", "sadness", "disgust", "joy") and v > 0
            }
            nrc_scores = specific
            if specific:
                top_nrc = max(specific.items(), key=lambda kv: kv[1])[0]
        except Exception:
            pass

    return {
        "compound": compound,
        "top_nrc": top_nrc,
        "nrc_scores": nrc_scores,
    }

    # =====================================================================
# DYNAMIC CAST, REGISTRY LOCK & CROSS-PARAGRAPH SPEAKER TRACKER
# =====================================================================

RE_FEMALE_VOICE_INTRO = re.compile(
    r"\b(?:foreign\s+female\s+voice|familiar\s+female\s+voice|woman'?s\s+voice|"
    r"figure\s+of\s+a\s+woman|that\s+angel|the\s+angel|a\s+woman\s+(?:with|in)|"
    r"a\s+beautiful\s+(?:woman|elf|lady|girl)|a\s+lamia\b)\b",
    re.I,
)
RE_MALE_VOICE_INTRO = re.compile(
    r"\b(?:foreign\s+male\s+voice|familiar\s+male\s+voice|man'?s\s+voice|"
    r"deep\s+male\s+voice|booming\s+male\s+voice|a\s+man\s+in\s+a\s+(?:neat\s+)?suit)\b",
    re.I,
)
RE_FIRST_PERSON_ACTION = re.compile(
    r"^(?:I|my\s+(?:voice|gaze|words|mind|question|heart|disappointment|eyes|hands|lips))\b",
    re.I,
)
RE_FEMALE_ACTION_LEAD = re.compile(
    r"^(?:She|Her\s+(?:eyes|face|expression|voice|words|lips|steps|hands|gaze|pupils|complaint|plea|sweet\s+moans|body))\b",
    re.I,
)
RE_MALE_ACTION_LEAD = re.compile(
    r"^(?:He|His\s+(?:eyes|face|expression|voice|words|lips|steps|hands|gaze))\b",
    re.I,
)
RE_INTIMATE_FEMALE_MOAN = re.compile(
    r"^(?:ah+n?[!~.\s]*|sh-?slow\s+down|n-?no[!,\s]+you\s+idiot|w-?what\?!?\s+t-?that'?s\s+outrageous)",
    re.I,
)


def _load_disk_character_registries(target_language: str = "en") -> Dict[str, Any]:
    """Only loads the active session registry in cwd (prevents cross-novel character leakage)."""
    lang_code = normalize_lang_code(target_language)
    lang_suffix = "" if lang_code == "en" else f"_{lang_code}"
    staged_filename = f"session_entities_staged{lang_suffix}.json"

    merged: Dict[str, Any] = {}
    staged_p = os.path.join(os.getcwd(), staged_filename)
    if os.path.isfile(staged_p):
        try:
            with open(staged_p, "r", encoding="utf-8") as sf:
                sdata = json.load(sf)
            if isinstance(sdata, dict) and isinstance(sdata.get("characters"), dict):
                for ck, cv in sdata["characters"].items():
                    if isinstance(cv, dict):
                        merged[ck.strip().lower()] = dict(cv)
        except Exception:
            pass
    return merged


class FallbackCastTracker:
    def __init__(
        self,
        char_map: Optional[Dict[str, Any]] = None,
        target_language: str = "en",
        narrator_voice: Optional[str] = None,
        system_voice: Optional[str] = None,
    ):
        self.lang_code = normalize_lang_code(target_language)
        self.voice_cfg = get_language_profile(self.lang_code, narrator_voice, system_voice)
        self.narrator_voice = self.voice_cfg["narrator_voice"]
        self.system_voice = self.voice_cfg["system_voice"]
        self.female_pool = self.voice_cfg["female_voices"]
        self.male_pool = self.voice_cfg["male_voices"]
        self.registry: Dict[str, Dict[str, Any]] = {}
        self.alias_to_key: Dict[str, str] = {}
        self.locked_keys: set[str] = set()
        self._female_idx = 0
        self._male_idx = 0
        self.mc_key = "mc"
        self.mc_display = "Protagonist"
        self.mc_gender = "Male"
        self.mc_aliases: set[str] = {"mc", "protagonist", "i", "me"}

        self.last_active_speaker: Optional[str] = None
        self.last_female_speaker: Optional[str] = None
        self.last_male_speaker: Optional[str] = None
        self.recent_speakers: List[str] = []
        self.scene_solo_speaker: Optional[str] = None

        combined_map = _load_disk_character_registries(self.lang_code)
        if char_map:
            for k, v in char_map.items():
                if isinstance(v, dict):
                    combined_map[k.strip().lower()] = dict(v)

        for k, meta in combined_map.items():
            if not isinstance(meta, dict):
                continue
            key_low = k.strip().lower()
            if key_low in NON_SPEAKER_PROPER_NOUNS and key_low not in ("mc", "narrator", "system"):
                continue

            disp = str(meta.get("display_name") or k.replace("_", " ").title()).strip()
            if disp.lower() in NON_SPEAKER_PROPER_NOUNS and key_low not in ("mc", "narrator", "system"):
                continue

            raw_gender = str(meta.get("gender") or "").strip().title()
            gender = raw_gender if raw_gender in ("Male", "Female", "Neutral") else self._infer_gender(disp, "")
            if key_low in ("narrator", "system"):
                gender = "Neutral"

            stored_voice = str(meta.get("voice") or "").strip()
            voice = self._enforce_gender_voice(stored_voice, gender, key_low)

            aliases = [str(a).strip() for a in meta.get("aliases", []) if str(a).strip()]
            if disp and disp not in aliases:
                aliases.append(disp)
            clean_key_label = key_low.replace("_", " ").title()
            if clean_key_label.lower() not in [a.lower() for a in aliases]:
                aliases.append(clean_key_label)

            for _, group in KNOWN_ALIAS_GROUPS.items():
                if key_low in group or disp.lower() in group or any(a.lower() in group for a in aliases):
                    for g_alias in group:
                        if g_alias not in [a.lower() for a in aliases]:
                            aliases.append(g_alias.title())

            loaded_age = str(meta.get("age_category") or "young").lower()
            if loaded_age == "elder" and not any(
                t in disp.lower() for t in ("old ", "elder", "grandma", "grandpa", "ancient", "archbishop", "patriarch", "master", "abbot")
            ):
                loaded_age = "young"

            self.registry[key_low] = {
                "display_name": disp,
                "gender": gender,
                "voice": voice,
                "pitch": str(meta.get("pitch") or "+0Hz"),
                "age_category": loaded_age,
                "aliases": aliases,
            }
            self.locked_keys.add(key_low)
            self.alias_to_key[key_low] = key_low
            self.alias_to_key[disp.lower()] = key_low
            for al in aliases:
                if al.lower() not in NON_SPEAKER_PROPER_NOUNS:
                    self.alias_to_key.setdefault(al.lower(), key_low)

        if "mc" in self.registry:
            self.mc_key = "mc"
            self.mc_display = self.registry["mc"]["display_name"]
            reg_mc_gender = self.registry["mc"]["gender"]
            if self.mc_gender == "Female" and reg_mc_gender == "Male":
                self.registry["mc"]["gender"] = "Female"
                self.registry["mc"]["voice"] = self._enforce_gender_voice("", "Female", "mc")
            else:
                self.mc_gender = reg_mc_gender
            for al in self.registry["mc"].get("aliases", []):
                self.mc_aliases.add(al.lower())
            self.mc_aliases.add(self.mc_display.lower())
        else:
            mc_candidates = [
                (k, v) for k, v in self.registry.items()
                if k not in ("narrator", "system") and str(v.get("role", "")).lower() == "mc"
            ]
            if not mc_candidates:
                mc_candidates = [
                    (k, v) for k, v in self.registry.items()
                    if k not in ("narrator", "system")
                ]
            if mc_candidates:
                k, v = mc_candidates[0]
                self.mc_key = k
                self.mc_display = v["display_name"]
                self.mc_gender = v["gender"]
                self.mc_aliases.add(self.mc_display.lower())

    def _infer_gender(self, name: str, context_window: str = "", explicit_gender: str = "") -> str:
        _, detected_gender = identify_name_and_gender(
            name,
            context_window=context_window,
            explicit_gender=explicit_gender,
        )
        return detected_gender

    def _next_voice_for_gender(self, gender: str, seed_name: str = "") -> str:
        pool = self.female_pool if gender == "Female" else self.male_pool
        if seed_name:
            h = int(hashlib.md5(seed_name.lower().encode("utf-8")).hexdigest()[:6], 16)
            return pool[h % len(pool)]
        if gender == "Female":
            v = pool[self._female_idx % len(pool)]
            self._female_idx += 1
            return v
        v = pool[self._male_idx % len(pool)]
        self._male_idx += 1
        return v

    def _enforce_gender_voice(self, voice: str, gender: str, seed_name: str = "") -> str:
        if gender == "Neutral":
            return self.narrator_voice
        if self.lang_code == "hi":
            if gender == "Female":
                hi_female = [v for v in self.female_pool if v.startswith("hi-IN-")]
                return hi_female[0] if hi_female else "hi-IN-SwaraNeural"
            if seed_name.strip().lower() in ("mc", "protagonist"):
                return "hi-IN-MadhurNeural"
            hi_male = [v for v in self.male_pool if v.startswith("hi-IN-")]
            return hi_male[0] if hi_male else "hi-IN-MadhurNeural"
        else:
            if self.lang_code != "en":
                if seed_name.strip().lower() in ("mc", "protagonist") and str(gender).title() == "Male":
                    for cand_v in self.male_pool:
                        if cand_v != self.narrator_voice:
                            return cand_v
                return self._next_voice_for_gender(gender, seed_name)
            if gender == "Female":
                return voice if voice in FEMALE_VOICE_SET else self._next_voice_for_gender("Female", seed_name)
            return voice if voice in MALE_VOICE_SET else self._next_voice_for_gender("Male", seed_name)

    def _lookup_locked_profile(self, name: str) -> Optional[Dict[str, Any]]:
        low = re.sub(r"[^a-zA-Z0-9\s'-]", "", name).strip().lower()
        if not low:
            return None
        key = self.alias_to_key.get(low)
        if key and key in self.registry:
            return self.registry[key]
        for _, group in KNOWN_ALIAS_GROUPS.items():
            if low in group:
                for g_alias in group:
                    k = self.alias_to_key.get(g_alias)
                    if k and k in self.registry:
                        self.alias_to_key[low] = k
                        return self.registry[k]
        return None

    def register_or_get(self, name: str, context_window: str = "", force_gender: str = "") -> Dict[str, Any]:
        existing = self._lookup_locked_profile(name)
        if existing is not None:
            return existing

        clean = re.sub(r"[^a-zA-Z0-9\s'-]", "", name).strip()
        if not clean:
            return self.get_mc()

        low = clean.lower()
        if low in self.mc_aliases or low in ("i", "me", "my", "myself", "mc", "protagonist"):
            return self.get_mc()

        if low in NON_SPEAKER_PROPER_NOUNS:
            if low in ("she", "her", "hers", "herself"):
                return self.get_active_female()
            if low in ("he", "him", "his", "himself"):
                return self.get_active_male()
            return self.get_mc()

        if RAPIDFUZZ_AVAILABLE and self.alias_to_key:
            match = process.extractOne(low, list(self.alias_to_key.keys()), scorer=fuzz.WRatio)
            if match and match[1] >= 88.0:
                return self.registry[self.alias_to_key[match[0]]]

        canonical_name, gender = identify_name_and_gender(
            clean,
            context_window=context_window,
            explicit_gender=force_gender,
        )
        age_cat = "young"
        # Only assign 'elder' when the character's OWN name/title is an elder, not when talking about "clan elders"
        if any(t in low for t in ("old ", "elder", "grandma", "grandpa", "ancient", "archbishop", "patriarch", "master", "senior")):
            age_cat = "elder"
        elif any(t in low or t in context_window.lower() for t in ("kid", "teen", "boy", "girl", "young", "youth", "cadet", "squire", "sixteen")):
            age_cat = "teen"

        voice = self._next_voice_for_gender(gender, canonical_name)
        aliases = [canonical_name]
        if clean.lower() != canonical_name.lower():
            aliases.append(clean)
        for _, group in KNOWN_ALIAS_GROUPS.items():
            if low in group or canonical_name.lower() in group:
                aliases.extend([g.title() for g in group if g not in [a.lower() for a in aliases]])

        meta = {
            "display_name": canonical_name,
            "gender": gender,
            "voice": voice,
            "pitch": "+0Hz",
            "age_category": age_cat,
            "aliases": aliases,
        }
        self.registry[low] = meta
        self.locked_keys.add(low)
        for al in aliases:
            if al.lower() not in NON_SPEAKER_PROPER_NOUNS:
                self.alias_to_key.setdefault(al.lower(), low)
        return meta

    def get_mc(self) -> Dict[str, Any]:
        if self.mc_key in self.registry:
            meta = dict(self.registry[self.mc_key])
            if self.mc_gender == "Female" and meta.get("gender") == "Male":
                meta["gender"] = "Female"
                meta["voice"] = self._enforce_gender_voice("", "Female", self.mc_key)
            return meta
        mc_gender = self.mc_gender
        return {
            "display_name": self.mc_display,
            "gender": mc_gender,
            "voice": self._enforce_gender_voice("", mc_gender, "mc"),
            "pitch": "+0Hz",
            "age_category": "young",
            "aliases": [self.mc_display],
        }

    def get_active_female(self, preferred_label: str = "Mysterious Woman") -> Dict[str, Any]:
        if self.last_female_speaker:
            locked = self._lookup_locked_profile(self.last_female_speaker)
            if locked and locked["gender"] == "Female":
                return locked
        for sp_name in reversed(self.recent_speakers):
            locked = self._lookup_locked_profile(sp_name)
            if locked and locked["gender"] == "Female":
                return locked
        for meta in self.registry.values():
            if meta["gender"] == "Female":
                return meta
        return self.register_or_get(preferred_label, "she her woman female", force_gender="Female")

    def get_active_male(self) -> Dict[str, Any]:
        if self.last_male_speaker:
            locked = self._lookup_locked_profile(self.last_male_speaker)
            if locked and locked["gender"] == "Male":
                return locked
        return self.get_mc()

    def reset_scene(self, upcoming_text: str = "") -> None:
        self.recent_speakers.clear()
        self.last_active_speaker = None
        self.scene_solo_speaker = None

        if upcoming_text and not re.search(r"\b(I|me|my|myself)\b", upcoming_text[:350]):
            for alias_low, key_low in sorted(self.alias_to_key.items(), key=lambda x: -len(x[0])):
                if len(alias_low) >= 3 and key_low not in (self.mc_key, "narrator", "system"):
                    if re.search(rf"\b{re.escape(alias_low)}\b", upcoming_text[:200], re.I):
                        meta = self.registry[key_low]
                        self.scene_solo_speaker = meta["display_name"]
                        self._record_turn(meta["display_name"])
                        break

    def note_narration_context(self, narr_text: str) -> None:
        if not narr_text:
            return

        if self.scene_solo_speaker and re.search(r"\b(I|me|my|myself)\b", narr_text):
            self.scene_solo_speaker = None

        if RE_FEMALE_VOICE_INTRO.search(narr_text):
            low_n = narr_text.lower()
            if "angel" in low_n or "wings" in low_n:
                label = "Angel"
            elif "lamia" in low_n:
                label = "Mia"
            elif "lobby" in low_n or "office dress" in low_n:
                label = "Receptionist"
            else:
                label = "Mysterious Woman"
            f_meta = self.register_or_get(label, narr_text, force_gender="Female")
            self.last_female_speaker = f_meta["display_name"]
            self._record_turn(f_meta["display_name"])

        if RE_MALE_VOICE_INTRO.search(narr_text):
            m_meta = self.register_or_get("Unknown Man", narr_text, force_gender="Male")
            self.last_male_speaker = m_meta["display_name"]

        for alias_low, key_low in sorted(self.alias_to_key.items(), key=lambda x: -len(x[0])):
            if len(alias_low) >= 3 and key_low not in (self.mc_key, "narrator", "system"):
                if re.search(rf"\b{re.escape(alias_low)}\b", narr_text, re.I):
                    meta = self.registry[key_low]
                    if meta["gender"] == "Female":
                        self.last_female_speaker = meta["display_name"]
                    elif meta["gender"] == "Male":
                        self.last_male_speaker = meta["display_name"]

    def _detect_female_heroine(self, text: str) -> bool:
        if re.search(
            r"\b(?:pregnant|pregnancy|unwed\s+mother|abandoned\s+(?:woman|wife|girl)|"
            r"her\s+(?:belly|womb|stomach|predecessor)|"
            r"my\s+(?:breasts?|nipples?|bra|panties|mound|pearl|lower\s+lips|clit|pussy|womb|skirt|dress|gown|makeup|handbag))\b",
            text,
            re.I,
        ):
            return True
        if re.search(r"(गर्भवती|प्रेग्नेंट|माँ\s+बनने|पेट\s+में\s+पल\s+रहे\s+बच्चे|परित्यक्ता)", text):
            return True
        return False

    def pre_scan_chapter_entities(self, text: str) -> None:
        if self._detect_female_heroine(text):
            self.mc_gender = "Female"
            if self.mc_display == "Protagonist":
                self.mc_display = "Heroine"
            if self.mc_key in self.registry:
                if self.registry[self.mc_key].get("display_name") == "Protagonist":
                    self.registry[self.mc_key]["display_name"] = "Heroine"
                self.registry[self.mc_key]["gender"] = "Female"
                self.registry[self.mc_key]["voice"] = self._enforce_gender_voice(
                    self.registry[self.mc_key].get("voice", ""), "Female", self.mc_key
                )

        # 1. Discover 1st-person protagonist name when 1st-person narration or self-introduction appears
        has_first_person_narr = bool(re.search(r"(?:^|\.\s+|\n)(?:I|My)\s+[a-z]", text[:4000]))
        if has_first_person_narr:
            mc_patterns = [
                re.compile(r"\b(?:my\s+name\s+is|the\s+name's|call\s+me|I\s+am|I'm)\s+([A-Z][a-zA-Z]{2,18}(?:\s+[A-Z][a-zA-Z]{2,18})?)\b"),
                re.compile(r"\b(?:You\s+are\s+so\s+beautiful|Don't\s+be\s+afraid|I\s+can\s+smell\s+your\s+desire|That's\s+it)\s+([A-Z][a-zA-Z]{2,18})\b"),
            ]
            for pat in mc_patterns:
                for m in pat.finditer(text):
                    grp = m.group(1)
                    if grp and grp.lower() not in NON_SPEAKER_PROPER_NOUNS:
                        if self.mc_display in ("Protagonist", "Heroine"):
                            self.mc_display = grp
                            if self.mc_key in self.registry:
                                self.registry[self.mc_key]["display_name"] = grp
                        self.mc_aliases.add(grp.lower())
                        self.alias_to_key[grp.lower()] = self.mc_key

        # Register frequent 2-word character names intact so bare surnames never split into separate speakers
        from collections import Counter
        pair_counts = Counter(re.findall(r"\b([A-Z][a-zA-Z]{1,12}\s+[A-Z][a-zA-Z]{2,14})\b", text[:12000]))
        for full_pair, cnt in pair_counts.items():
            w1, w2 = full_pair.split()
            if cnt >= 2 and w1.lower() not in NON_SPEAKER_PROPER_NOUNS and w2.lower() not in NON_SPEAKER_PROPER_NOUNS:
                self.register_or_get(full_pair, text[:4000])

        # 2. Optional spaCy PERSON NER pass
        if _NLP is not None:
            try:
                doc = _NLP(text[:28000])
                for ent in doc.ents:
                    if ent.label_ == "PERSON":
                        ent_name = ent.text.strip()
                        first_w = ent_name.split()[0].lower() if ent_name.split() else ""
                        if 2 <= len(ent_name) <= 28 and ent_name.lower() not in NON_SPEAKER_PROPER_NOUNS and first_w not in NON_SPEAKER_PROPER_NOUNS:
                            start = max(0, ent.start_char - 140)
                            end = min(len(text), ent.end_char + 140)
                            self.register_or_get(ent_name, text[start:end])
            except Exception:
                pass

        # 3. Deterministic SV + VS speech-tag character discovery with NLTK POS-tag guard
        sv_pat = re.compile(
            rf"\b([A-Z][a-zA-Z'-]{{2,20}}(?:\s+[A-Z][a-zA-Z'-]{{2,20}})?)\b[^.!?]{{0,45}}\b(?:{SPEECH_VERBS})\b",
        )
        vs_pat = re.compile(
            rf"\b(?:{SPEECH_VERBS})\s+([A-Z][a-zA-Z'-]{{2,20}})\b",
        )
        for pat in (sv_pat, vs_pat):
            for m in pat.finditer(text):
                cand = m.group(1).strip()
                first_w = cand.split()[0].lower()
                if cand.lower() in NON_SPEAKER_PROPER_NOUNS or first_w in NON_SPEAKER_PROPER_NOUNS:
                    continue
                # Verify via NLTK POS tagger that capitalized token isn't an adjective/adverb/verb
                pos_tags = _nltk_pos_tag_words(["He", "saw", cand.split()[0], "today"])
                if pos_tags and pos_tags[2][1] in ("JJ", "RB", "VBG", "VBN", "IN", "DT"):
                    continue
                start = max(0, m.start() - 140)
                end = min(len(text), m.end() + 140)
                self.register_or_get(cand, text[start:end])

    def _match_signature_address(self, quote_text: str) -> Optional[Dict[str, Any]]:
        q_low = quote_text.lower().strip()
        if "his highness" in q_low:
            return self.get_active_female()
        if any(p in q_low for p in ("i'm your aunt", "my sister's son", "my nephew", "morning, handsome")):
            return self.get_active_female()
        if RE_INTIMATE_FEMALE_MOAN.match(q_low):
            return self.get_active_female()
        return None

    def _extract_subject_from_tag(self, tag_clause: str, wide_context: str) -> Optional[Dict[str, Any]]:
        clean_tag = tag_clause.strip()
        low_tag = clean_tag.lower()

        if re.match(r"^i\b", low_tag):
            return self.get_mc()
        if re.match(r"^(?:she|her)\b", low_tag):
            return self.get_active_female()
        if re.match(r"^(?:he|his)\b", low_tag):
            return self.get_active_male()

        for alias_low, key_low in sorted(self.alias_to_key.items(), key=lambda x: -len(x[0])):
            if len(alias_low) >= 3 and re.search(rf"\b{re.escape(alias_low)}\b", low_tag):
                return self.registry[key_low]

        if re.search(r"\b(?:the\s+woman|the\s+girl|the\s+angel|daughter-in-law|dryad|lynx|lamia|navigatrix|witch)\b", low_tag):
            return self.get_active_female()
        if re.search(r"\b(?:the\s+man|the\s+boy|cadet|baker|baron|captain|sergeant|priest|archbishop|king|duke|admiral|smith|dwarf|knight|guard)\b", low_tag):
            # Register descriptive male epithet if no specific male speaker is active
            epithet_m = re.search(rf"\b(the\s+(?:[a-z-]+\s+){{0,3}}(?:{ROLE_EPITHETS}))\b", low_tag)
            if epithet_m:
                return self.register_or_get(epithet_m.group(1), wide_context, force_gender="Male")
            return self.get_active_male()

        cap_m = re.match(r"^([A-Z][a-zA-Z'-]{2,20}(?:\s+[A-Z][a-zA-Z'-]{2,20})?)\b", clean_tag)
        if cap_m:
            cand = cap_m.group(1).strip()
            first_w = cand.split()[0].lower()
            if cand.lower() not in NON_SPEAKER_PROPER_NOUNS and first_w not in NON_SPEAKER_PROPER_NOUNS:
                return self.register_or_get(cand, wide_context)

        return None

    def _extract_post_speaker(self, text_after: str, wide_ctx: str) -> Optional[Dict[str, Any]]:
        s = text_after.strip()
        if not s:
            return None

        if re.match(
            r"^(?:(?:even\s+)?before\s+I\s+(?:completed|finished)|at\s+my\s+question|upon\s+my\s+words|"
            r"my\s+(?:voice|words|disappointment)\b|seeing\s+a\s+stray\s+boulder.*I\s+warned)",
            s,
            re.I,
        ):
            return self.get_mc()

        kin_named_m = re.search(
            r"\b[A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?'s\s+"
            r"(?:father(?:-[a-z]+)?|dad(?:dy)?|brother(?:-[a-z]+)?|son(?:-[a-z]+)?|uncle|husband|"
            r"mother(?:-[a-z]+)?|mom(?:my)?|sister(?:-[a-z]+)?|daughter(?:-[a-z]+)?|aunt|wife),\s*"
            r"([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?)",
            s,
            re.I,
        )
        if kin_named_m:
            k_cand = kin_named_m.group(1).strip()
            has_f = bool(_FEMALE_KINSHIP_RE.search(kin_named_m.group(0)))
            has_m = bool(_MALE_KINSHIP_RE.search(kin_named_m.group(0)))
            forced_g = "Female" if has_f and not has_m else ("Male" if has_m and not has_f else "")
            return self.register_or_get(k_cand, wide_ctx, force_gender=forced_g)

        has_m_kin = bool(_MALE_KINSHIP_RE.search(s))
        has_f_kin = bool(_FEMALE_KINSHIP_RE.search(s))
        if has_m_kin and not has_f_kin:
            m_sp = self.get_active_male()
            if m_sp and m_sp.get("gender") == "Male":
                return m_sp
        if has_f_kin and not has_m_kin:
            f_sp = self.get_active_female()
            if f_sp and f_sp.get("gender") == "Female":
                return f_sp

        vs_m = RE_POST_QUOTE_VS.match(s)
        if vs_m:
            subj = self._extract_subject_from_tag(vs_m.group(1), wide_ctx)
            if subj:
                return subj

        sv_m = RE_POST_QUOTE_SV.match(s)
        if sv_m:
            subj = self._extract_subject_from_tag(sv_m.group(1), wide_ctx)
            if subj:
                return subj

        act_m = RE_NAMED_CHARACTER_LEAD.match(s)
        if act_m:
            cand = act_m.group(1).strip()
            if cand.lower() not in NON_SPEAKER_PROPER_NOUNS:
                return self.register_or_get(cand, wide_ctx)

        ind_m = RE_POST_QUOTE_INDIRECT.match(s)
        if ind_m:
            pron = (ind_m.group(1) or "").lower()
            named = (ind_m.group(2) or "").strip()
            if named and named.lower() not in NON_SPEAKER_PROPER_NOUNS:
                return self.register_or_get(named, wide_ctx)
            if pron == "her":
                return self.get_active_female()
            if pron == "his":
                return self.get_active_male()
            if pron == "my":
                return self.get_mc()

        if re.match(r"^(?:when\s+she\s+said|as\s+she\s+spoke|this\s+time\s+her\s+voice|that\s+voice\s+came|the\s+woman'?s\s+voice)", s, re.I):
            return self.get_active_female()
        if re.match(r"^(?:a|another)\s+voice\s+(?:came\s+from|called|spoke|answered|replied)\b", s, re.I):
            scan_blob = f"{s} {wide_ctx}"
            self.note_narration_context(scan_blob)
            if RE_FEMALE_VOICE_INTRO.search(scan_blob) or (
                re.search(r"\b(?:woman|female|girl|lady|lamia)\b", s, re.I)
                and not re.search(r"\b(?:man|male|boy|sir)\b", s, re.I)
            ):
                return self.get_active_female()
            return self.register_or_get("Unknown Man", wide_ctx, force_gender="Male")
        if re.match(r"^as\s+I\s+(?:was\s+staring|gave\s+the\s+signal|reflect\s+on\s+myself|quickly\s+conducted)", s, re.I):
            called_m = re.search(rf",\s*([A-Z][a-zA-Z'-]{{2,20}})\s+(?:{SPEECH_VERBS})\b", s)
            if called_m and called_m.group(1).lower() not in NON_SPEAKER_PROPER_NOUNS:
                return self.register_or_get(called_m.group(1), wide_ctx)
            return self.get_mc()

        return None

    def _extract_pre_speaker(self, text_before: str, wide_ctx: str) -> Optional[Dict[str, Any]]:
        s = text_before.strip()
        if not s:
            return None

        sents = _nltk_split_sentences(s) or re.split(r"(?<=[.!?])\s+", s)
        last_sent = sents[-1].strip() if sents else s

        pre_m = RE_PRE_QUOTE_TAG.search(last_sent)
        if pre_m:
            subj = self._extract_subject_from_tag(pre_m.group(1), wide_ctx)
            if subj:
                return subj

        act_m = RE_NAMED_CHARACTER_LEAD.search(last_sent)
        if act_m:
            cand = act_m.group(1).strip()
            if cand.lower() not in NON_SPEAKER_PROPER_NOUNS:
                return self.register_or_get(cand, wide_ctx)

        if RE_FEMALE_ACTION_LEAD.match(last_sent) or re.search(r"\b(?:on|from)\s+her\s+(?:lips|face|eyes)\b", last_sent, re.I):
            return self.get_active_female()
        if RE_MALE_ACTION_LEAD.match(last_sent):
            return self.get_active_male()
        if RE_FIRST_PERSON_ACTION.match(last_sent) and not re.search(r"\b(?:she|her)\b", last_sent[-35:], re.I):
            return self.get_mc()

        return None

    def resolve_dialogue_speaker(
        self,
        quote_text: str,
        pre_context: str,
        post_context: str,
        prev_para_text: str = "",
        next_para_text: str = "",
        next2_para_text: str = "",
    ) -> Dict[str, Any]:
        wide_ctx = f"{prev_para_text[-140:]} {pre_context} {post_context} {next_para_text[:140]} {next2_para_text[:120]}"

        # 0. Direct self-introduction inside dialogue ("My name is Lu Yang" / "The name's Meng Jingzhou" / "I am the River Spirit")
        self_intro_m = re.search(
            r"\b(?:my\s+name\s+is|the\s+name's|i\s+am(?:\s+the)?|i'm(?:\s+the)?)\s+([A-Z][a-zA-Z'-]{1,18}(?:\s+[A-Z][a-zA-Z'-]{1,18})?)\b",
            quote_text,
        )
        if self_intro_m:
            intro_name = self_intro_m.group(1).strip()
            if intro_name.lower() not in NON_SPEAKER_PROPER_NOUNS:
                sp = self.register_or_get(intro_name, f"{quote_text} {wide_ctx}")
                self._record_turn(sp["display_name"])
                return sp

        # 1. Same-paragraph post-quote attribution
        if post_context.strip():
            sp = self._extract_post_speaker(post_context, wide_ctx)
            if sp:
                self._record_turn(sp["display_name"])
                return sp

        # 2. Same-paragraph pre-quote attribution
        if pre_context.strip():
            sp = self._extract_pre_speaker(pre_context, wide_ctx)
            if sp:
                self._record_turn(sp["display_name"])
                return sp

        # 3. Cross-paragraph NEXT-paragraph attribution (skips standalone *SFX* / *ROAR!* lines)
        if not post_context.strip():
            for cand_next in (next_para_text.strip(), next2_para_text.strip()):
                if not cand_next:
                    continue
                if RE_MULTI_ASTERISK_SFX.match(cand_next) or RE_STANDALONE_ONOMATOPOEIA.fullmatch(cand_next):
                    continue
                if not cand_next.startswith(('"', "\u201c")):
                    sp = self._extract_post_speaker(cand_next, wide_ctx)
                    if sp:
                        self._record_turn(sp["display_name"])
                        return sp
                    if not re.match(r"^(?:I|We|My)\b", cand_next, re.I):
                        lead_actor_m = RE_NEXT_PARA_ACTOR.match(cand_next)
                        if lead_actor_m:
                            cand = lead_actor_m.group(1).strip()
                            first_w = cand.split()[0].lower()
                            if cand.lower() not in NON_SPEAKER_PROPER_NOUNS and first_w not in NON_SPEAKER_PROPER_NOUNS:
                                locked = self._lookup_locked_profile(cand)
                                if locked:
                                    self._record_turn(locked["display_name"])
                                    return locked
                break

        # 4. Character-signature address & female intimate moans
        sig_meta = self._match_signature_address(quote_text)
        if sig_meta:
            self._record_turn(sig_meta["display_name"])
            return sig_meta

        # 5. 3rd-person solo scene lock
        if self.scene_solo_speaker:
            locked = self._lookup_locked_profile(self.scene_solo_speaker)
            if locked:
                self._record_turn(locked["display_name"])
                return locked

        # 6. Cross-paragraph PREVIOUS-paragraph lead-in (uses trailing narration after any quote)
        if not pre_context.strip() and prev_para_text.strip():
            prev_tail = prev_para_text.rsplit('"', 1)[-1].rsplit("\u201d", 1)[-1].strip()
            if prev_tail:
                sp = self._extract_pre_speaker(prev_tail, wide_ctx)
                if sp:
                    self._record_turn(sp["display_name"])
                    return sp

        # 7. Vocative inside the quote (including "Ms/Mrs/Mr <Name>" and "Brother <MC>")
        if re.match(r"^(?:Brother|Boss)\s+([A-Z][a-zA-Z]{2,18})\b", quote_text.strip()):
            voc_target = re.match(r"^(?:Brother|Boss)\s+([A-Z][a-zA-Z]{2,18})\b", quote_text.strip()).group(1).lower()
            if voc_target in self.mc_aliases:
                m_meta = self.get_active_male()
                if m_meta["display_name"].lower() in self.mc_aliases:
                    m_meta = self.register_or_get("Companion", wide_ctx, force_gender="Male")
                self._record_turn(m_meta["display_name"])
                return m_meta

        hon_voc_m = re.search(r"\b(Ms|Mrs|Miss|Lady|Mr|Sir|Lord)\.?\s+([A-Z][a-zA-Z]{2,18})\b", quote_text.strip())
        if hon_voc_m:
            hon_title = hon_voc_m.group(1).lower()
            hon_name = hon_voc_m.group(2)
            hon_gender = "Female" if hon_title in ("ms", "mrs", "miss", "lady") else "Male"
            self.register_or_get(hon_name, wide_ctx, force_gender=hon_gender)
            mc = self.get_mc()
            self._record_turn(mc["display_name"])
            return mc

        voc_m = re.search(r"(?:^|[,\s]+)([A-Z][a-zA-Z]{2,18})(?:[?!.,]|$)", quote_text.strip())
        if voc_m:
            addressed = voc_m.group(1).lower()
            if addressed in self.mc_aliases or addressed in ("will", "ethan", "damian", "erebus", "aedan", "devlin"):
                f_meta = self.get_active_female()
                self._record_turn(f_meta["display_name"])
                return f_meta
            addressed_locked = self._lookup_locked_profile(addressed)
            if addressed_locked and addressed.lower() not in self.mc_aliases:
                if prev_para_text:
                    prev_sents = _nltk_split_sentences(prev_para_text.strip()) or re.split(r"(?<=[.!?])\s+", prev_para_text.strip())
                    prev_actor_m = RE_NAMED_CHARACTER_LEAD.search(prev_sents[-1])
                    if prev_actor_m:
                        actor_locked = self._lookup_locked_profile(prev_actor_m.group(1))
                        if actor_locked and actor_locked["display_name"].lower() != addressed:
                            self._record_turn(actor_locked["display_name"])
                            return actor_locked
                if addressed_locked["gender"] == "Female" and (
                    self.last_active_speaker == self.mc_display
                    or re.search(r"\b(?:I|me|my)\b", prev_para_text[-120:])
                ):
                    mc = self.get_mc()
                    self._record_turn(mc["display_name"])
                    return mc

        # 8. Two-way turn alternation for un-tagged back-and-forth dialogue
        if self.last_active_speaker:
            curr_locked = self._lookup_locked_profile(self.last_active_speaker)
            if curr_locked:
                if (
                    ('"' in prev_para_text or "\u201c" in prev_para_text)
                    and not pre_context.strip()
                    and not post_context.strip()
                ):
                    # Pick the other recent participant in this scene if available, otherwise MC
                    for prev_sp_name in reversed(self.recent_speakers[:-1]):
                        other_locked = self._lookup_locked_profile(prev_sp_name)
                        if other_locked and other_locked["display_name"] != curr_locked["display_name"]:
                            self._record_turn(other_locked["display_name"])
                            return other_locked
                    if curr_locked["display_name"].lower() not in self.mc_aliases:
                        mc = self.get_mc()
                        self._record_turn(mc["display_name"])
                        return mc
                return curr_locked

        mc = self.get_mc()
        self._record_turn(mc["display_name"])
        return mc

    def _record_turn(self, speaker_name: str) -> None:
        self.last_active_speaker = speaker_name
        locked = self._lookup_locked_profile(speaker_name)
        if locked:
            g = locked["gender"]
            if g == "Female":
                self.last_female_speaker = locked["display_name"]
            elif g == "Male" and locked["display_name"].lower() not in self.mc_aliases:
                self.last_male_speaker = locked["display_name"]

        if not self.recent_speakers or self.recent_speakers[-1] != speaker_name:
            self.recent_speakers.append(speaker_name)
            if len(self.recent_speakers) > 6:
                self.recent_speakers.pop(0)


# =====================================================================
# DUAL-TEXT & ANTICIPATORY PROSODY SCULPTOR (CORE DIRECTIVE 1 & 3)
# =====================================================================

def normalize_repetitive_phonetics(text: str) -> str:
    text = RE_DETACHED_STUTTER.sub(lambda m: f"{m.group(1)}-{m.group(2).lower()}", text)
    text = RE_MULTI_HYPHEN_STUTTER.sub(lambda m: f"{m.group(1)}-{m.group(2).lower()}", text)
    text = RE_SPACED_ELONGATION.sub(lambda m: f"{m.group(1)}{m.group(2).lower() * 2}...", text)
    text = RE_ELONGATION.sub(lambda m: m.group(1) * 3, text)
    return text


_HI_PHONETIC_RULES: List[Tuple[re.Pattern, Any]] = [
    (re.compile(r"\bBeing\s+a\s+Bong\b", re.I), "बीइंग अ बॉन्ग"),
    (re.compile(r"\bLevel\s+(\d+)\b", re.I), r"लेवल \1"),
    (re.compile(r"\bSkill(?:s)?\b", re.I), "स्किल"),
    (re.compile(r"\bBoss(?:es)?\b", re.I), "बॉस"),
    (re.compile(r"\bCritical\s+Hit\b", re.I), "क्रिटिकल हिट"),
    (re.compile(r"\bRank\b", re.I), "रैंक"),
    (re.compile(r"\bHP\b", re.I), "एच-पी"),
    (re.compile(r"\bMP\b", re.I), "एम-पी"),
    (re.compile(r"\bXP\b", re.I), "एक्स-पी"),
    (re.compile(r"\bNPC(?:s)?\b", re.I), "एन-पी-सी"),
    (re.compile(r"\bAoE\b", re.I), "ए-ओ-ई"),
    (re.compile(r"\bHmph!+", re.I), "हूँह!"),
    (re.compile(r"\bTch!+", re.I), "धत्त!"),
    (re.compile(r"\bAhem!+", re.I), "अहम्!"),
    (re.compile(r"\bGasp!+", re.I), "आह!"),
    (re.compile(r"क़त्ल"), "कत्ल"),
    (re.compile(r"ज़ख़्म"), "ज़खम"),
    (re.compile(r"अफ़सोस"), "अफसोस"),
    (re.compile(r"बख़्श"), "बख्श"),
    (re.compile(r"दुःख"), "दुख"),
    (re.compile(r"निःसंदेह"), "निस्संदेह"),
    (re.compile(r"स्तब्ध"), "सन्न"),
    (re.compile(r"अकस्मात"), "अचानक"),
    (re.compile(r"\b(\d+)\s+दशमलव\s+(\d+)\b"), r"\1 दशमलव \2"),
    (re.compile(r"\b1/3\b"), "एक तिहाई"),
    (re.compile(r"\b1/2\b"), "आधा"),
    (re.compile(r"\b(\d+)x\b", re.I), r"\1 गुना"),
    (re.compile(r"\b(\d+)%"), r"\1 प्रतिशत"),
]


def _sculpt_hindi_tts_text(clean_display: str) -> str:
    """Applies Hindi-only TTS phonetic shaping with a fail-safe guard (WI-137)."""
    if not clean_display:
        return ""
    try:
        out = clean_display
        out = re.sub(r"\[([^\]]+)\]", r"\1", out)
        out = out.replace("~", "")
        out = re.sub(r"(?:^|(?<=\s))-+(?=[\w\u0900-\u097F])", "", out)
        out = re.sub(r"[\u2014\u2013]|-{2,}|\s+-\s+", ", ", out)
        out = re.sub(r"\.{2,}|…", ", ", out)
        for pat, repl in _HI_PHONETIC_RULES:
            out = pat.sub(repl, out)
        out = re.sub(r",\s*([।.!?])", r"\1", out)
        out = re.sub(r",\s*,+", ",", out)
        out = re.sub(r"\s{2,}", " ", out).strip()
        if not out or len(out) < int(len(clean_display) * 0.5):
            return clean_display
        if not re.search(r'[.!?।][\]\)"\']?$', out):
            out += "।"
        return out
    except Exception:
        return clean_display


def build_dual_texts(
    raw_segment: str,
    line_type: str,
    pitch_tier: str,
    target_language: str = "en",
) -> Tuple[str, str]:
    lang_code = normalize_lang_code(target_language)
    clean = refine_text_grammar_and_punctuation(raw_segment, line_type, target_language=lang_code)

    if not clean:
        return "", ""

    clean = re.sub(r"^[.,;:\s]+(?=[A-Za-z0-9\"'\[\(])", "", clean).strip()
    if not clean:
        return "", ""

    # Strip stray trailing commas/colons/semicolons, colliding marks (.,), and raw asterisk sound markers
    clean = re.sub(r"\*([^*]{1,30})\*", r"\1", clean)
    clean = re.sub(r"([.!?])\s*,+", r"\1", clean)
    clean = re.sub(r",\s*([.!?…।])", r"\1", clean)
    clean = re.sub(r"\b([a-z]{3,})\.\s+([a-z]{3,})\b", r"\1 \2", clean)
    if lang_code in ("hi", "bn"):
        clean = re.sub(r"[,;:\s]+$", "", clean).strip()
        if not clean:
            return "", ""
        if not re.search(r'[.!?…।][\]\)"\']?$', clean):
            clean += "।"
        if line_type == "Narration" and clean.endswith(("...", "…")) and pitch_tier in (
            "narrator_anchor", "neutral_statement", "conversational_mid"
        ):
            clean = clean.rstrip(".…").strip() + "।"
    else:
        clean = re.sub(r"[,;:\s]+$", "", clean).strip()
        if not clean:
            return "", ""
        clean = re.sub(r"\.{2}([!?])", r"...\1", clean)
        if not re.search(r'[.!?…][\]\)"\']?$', clean):
            clean += "."
        if line_type == "Narration" and clean.endswith("...") and pitch_tier in (
            "narrator_anchor", "neutral_statement", "conversational_mid"
        ):
            clean = clean[:-3].rstrip() + "."

    display_text = clean
    if lang_code == "hi":
        return display_text, _sculpt_hindi_tts_text(display_text)
    if lang_code == "bn":
        bn_tts = normalize_bengali_phonetics(display_text)
        bn_tts = re.sub(r"[\[\]*]", "", bn_tts)
        bn_tts = re.sub(r"[\u2014\u2013]|-{2,}|\.{2,}|…", ", ", bn_tts)
        bn_tts = re.sub(r",\s*([।.!?])", r"\1", bn_tts)
        bn_tts = re.sub(r",\s*,+", ",", bn_tts)
        bn_tts = re.sub(r"\s{2,}", " ", bn_tts).strip()
        return display_text, (bn_tts or display_text)

    tts_text = clean
    tts_text = re.sub(r"\[([^\]]+)\]", r"\1", tts_text)
    tts_text = tts_text.replace("~", "")
    tts_text = re.sub(r"(?:^|(?<=\s))-+(?=[\w\u0900-\u097F])", "", tts_text)
    dash_repl = " ... "
    tts_text = re.sub(r"-{2,}", dash_repl, tts_text)
    tts_text = re.sub(r"[\u2014\u2013]", dash_repl, tts_text)
    tts_text = re.sub(r"\s+-\s+", dash_repl, tts_text)
    tts_text = normalize_repetitive_phonetics(tts_text)
    tts_text = re.sub(r"\ba{2,}r{2,}g{2,}h+\s*!+", "Aaargh!", tts_text, flags=re.I)
    tts_text = re.sub(r"\s+([!?])", r"\1", tts_text)

    tts_text = apply_pronunciation_lexicon(tts_text)
    tts_text = apply_fast_phonetic_rules(tts_text)

    if line_type == "Dialogue" and "..." not in tts_text:
        tts_text = re.sub(
            r"\b(realized\s+that|unless)\s+([a-zA-Z0-9'\"-]+[.!?])$",
            r"\1... \2",
            tts_text,
            count=1,
            flags=re.I,
        )

    tts_text = re.sub(r"\s{2,}", " ", tts_text).strip()
    if not re.search(r'[.!?…][\]\)"\']?$', tts_text):
        tts_text += "."

    return display_text, tts_text


# =====================================================================
# 21-TIER SOLFÈGE PITCH MATRIX & AFFECT REFINER (CORE DIRECTIVE 3)
# =====================================================================

def classify_solfege_pitch_tier(
    text: str,
    line_type: str,
    is_paragraph_start: bool,
    bgm_mood: str,
    speaker_meta: Dict[str, Any],
    affect: Dict[str, Any],
) -> Tuple[str, str, bool]:
    low = text.lower()
    age = speaker_meta.get("age_category", "young")
    compound = affect.get("compound", 0.0)
    top_nrc = affect.get("top_nrc", "")
    nrc_scores = affect.get("nrc_scores", {})

    if line_type == "System":
        if any(w in low for w in ("warning", "danger", "alert", "critical", "error", "fatality", "cancelled", "intrusion", "tamper", "breach")) or top_nrc == "fear":
            return "urgent_command", "urgent", False
        return "neutral_statement", "neutral", False

    if line_type == "Narration":
        # Evaluate dramatic situations BEFORE generic paragraph-start lung_reset
        if bgm_mood == "dread" or any(w in low for w in ("eldritch", "abyss", "void beast", "horror", "corpse", "blood", "nothingness", "miasma", "monster", "demon", "devour", "gnaw", "ash")):
            return "grave_somber", "fearful", is_paragraph_start
        if bgm_mood == "combat" or any(w in low for w in ("exploded", "charged", "slashed", "roared", "shockwave", "clashed", "pulverized", "detonated", "attacked", "pierced", "scream", "agony", "pain")):
            return "tense_strained", "urgent", is_paragraph_start
        if bgm_mood == "sorrow" or any(w in low for w in ("tears", "crying", "died", "sacrific", "grief", "mourn", "fallen comrades", "sobs", "broken heart", "passed away", "accident")):
            return "subdued_mournful", "solemn", is_paragraph_start
        if any(w in low for w in ("kiss", "moans", "panting", "pounded", "pounding", "thrusts", "climax", "embrace", "underwear", "slipped", "caressing", "soft lips")):
            return "intimate_whisper", "romantic", is_paragraph_start
        if bgm_mood == "tension" or any(w in low for w in ("heart", "breath", "quietly", "crept", "shadow", "watching", "trembled", "pale", "sweat", "nervous", "locked")):
            return "engaged_alert", "tense", is_paragraph_start
        if any(w in low for w in ("thought", "wondered", "noticed", "realized", "memory", "recalled", "mirror", "reflection")):
            return "thoughtful_drawl", "thoughtful", is_paragraph_start
        if is_paragraph_start:
            return "lung_reset_entry", "engaged", True
        if compound <= -0.45 or top_nrc == "sadness":
            return "subdued_mournful", "solemn", False
        if top_nrc in ("fear", "anticipation"):
            return "engaged_alert", "tense", False
        return "narrator_anchor", "neutral", False

    # Dialogue pitch & emotion classification
    if re.fullmatch(r"[A-Za-z!\s-]+", text.strip()) and text.strip().endswith("!") and len(text.strip()) >= 5:
        return "hysterical_peak", "angry", False

    if "!" in text and any(w in low for w in ("die", "kill", "bastard", "idiot", "dare", "stop", "impossible", "no!", "b**ch", "bch", "no. you. don't", "fire!", "ignite", "charge", "never")):
        if text.isupper() or "!!!" in text:
            return "hysterical_peak", "angry", False
        return "defiant_shout", "angry", False

    if any(w in low for w in ("help", "h...e...l...p", "run!", "watch out", "look out", "dodge", "hurry", "quick!", "incoming", "shoot!", "go, now", "wait!", "hold the line", "clear the")):
        return "alarmed_spike", "fearful", False

    if re.search(r"\b(?:y-you|n-no|w-what|t-that|w-we|i-i|sh-slow|b-briar)\b", low) or ("?!" in text) or ("!?" in text) or (
        nrc_scores.get("surprise", 0) >= 1 and nrc_scores.get("fear", 0) >= 1
    ):
        return "alarmed_spike", "fearful", False

    if any(w in low for w in ("whisper", "secret", "quietly", "kiss", "blush", "love", "forgive me", "ahh", "ahn", "turn~", "forget about me", "husband", "give up on your life", "lucky day")):
        return "intimate_whisper", "romantic", False

    if any(w in low for w in ("sorry", "excuse me", "died", "sacrific", "tears", "comrades", "foolish", "sad", "hurt", "can't", "failed", "no need to wait")) or (
        top_nrc == "sadness" and compound <= -0.35
    ):
        return "subdued_mournful", "solemn", False

    if any(w in low for w in ("kill you", "crush you", "regret", "prey", "pathetic", "kneel", "butcher", "flay", "no need")) or (
        top_nrc in ("anger", "disgust") and compound <= -0.45
    ):
        return "menacing_growl", "angry", False

    # Check questions & exclamations BEFORE elder/authoritative lock so questions always lift in pitch
    if "?" in text:
        if "!" in text:
            return "alarmed_spike", "fearful", False
        return "inquisitive_tilt", "curious", False

    if "!" in text:
        if "!!" in text or text.count("!") >= 2:
            return "defiant_shout", "angry", False
        return "buoyant_lift", "excited", False

    if age == "elder" or any(w in low for w in ("decree", "order", "silenced", "obey", "council", "laws and rules", "hearken", "witness", "sit down", "come in", "attention")):
        return "authoritative_low", "solemn", False

    if (
        any(w in low for w in ("haha", "hehe", "joked", "thanks", "thank you", "great", "congratulations", "welcome", "kid", "old lady", "good work", "morning", "evening", "good luck", "bravo", "hah!"))
        or (compound >= 0.35 and top_nrc in ("joy", "trust"))
    ):
        return "buoyant_lift", "playful", False

    if bgm_mood in ("combat", "tension", "dread") or top_nrc in ("fear", "anticipation"):
        return "tense_strained", "tense", False

    return "conversational_mid", "neutral", False


def compute_segment_rate(line_type: str, pitch_tier: str, target_language: str = "en") -> str:
    lang_code = normalize_lang_code(target_language)
    if lang_code in ("hi", "bn"):
        if line_type == "System":
            return "+3%"
        if line_type == "Dialogue":
            if pitch_tier in ("hysterical_peak", "frantic_screech", "alarmed_spike", "urgent_command", "defiant_shout"):
                return "+4%"
            if pitch_tier in ("buoyant_lift", "inquisitive_tilt", "tense_strained"):
                return "+0%"
            if pitch_tier in ("intimate_whisper", "subdued_mournful", "grave_somber", "thoughtful_drawl"):
                return "-6%"
            if pitch_tier in ("grim_rumble", "menacing_growl", "abyssal_floor", "authoritative_low"):
                return "-5%"
            return "-2%"
        if pitch_tier in ("tense_strained", "engaged_alert", "urgent_command", "alarmed_spike"):
            return "+3%"
        if pitch_tier in ("lung_reset_entry", "buoyant_lift"):
            return "+2%"
        if pitch_tier in ("inquisitive_tilt",):
            return "-2%"
        if pitch_tier in ("grave_somber", "subdued_mournful", "intimate_whisper", "thoughtful_drawl", "abyssal_floor"):
            return "-4%"
        return "+1%"

    if line_type == "System":
        return "+2%"
    if line_type == "Dialogue":
        if pitch_tier in ("grim_rumble", "menacing_growl", "grave_somber", "abyssal_floor"):
            return "-5%"
        return "-4%"
    return "+0%"

# =====================================================================
# CONTEXT-AWARE SFX ENGINE (100% Parity + Metaphor Guards)
# =====================================================================

def detect_literal_sfx(text: str, line_type: str, bgm_mood: str, speaker_gender: str) -> str:
    """Matches all 74 authorized SFX keys with strict metaphor and false-positive guards."""
    t_low = text.lower()
    is_brief = len(text.split()) < 24

    if re.search(r"(?:\b(?:gasp|gasps|gasped|sharp\s+intake\s+of\s+breath)\b|हाँफ|तेज़\s+साँस\s+ली)", t_low) and is_brief:
        return "gasp"
    if re.search(r"(?:\b(?:badump|ba\s+dump|thump-thump|heart\s+(?:is\s+)?(?:thunder|pound)(?:ed|ing)|heartbeat\s+starts|pounding\s+heart)\b|दिल\s+की\s+धड़कन|दिल\s+तेज़ी\s+से\s+धड़क)", t_low):
        return "heartbeat"
    if re.search(r"(?:\b(?:sigh(?:ed|s|ing)?\s+(?:in\s+relief|audibly)|soft\s+sigh|audibly\s+sighed|let\s+out\s+a\s+(?:long\s+)?sigh|weary\s+exhale)\b|आह\s+भरी|चैन\s+की\s+साँस|गहरी\s+साँस\s+छोड़ी)", t_low) and is_brief:
        return "sigh"

    if re.search(r"\b(gunshot|shot\s+rang|fired\s+(?:his|her|a|the)\s+(?:gun|revolver|pistol|rifle|shotgun|sniper)|shot\s+both\s+her\s+pistols|pulled\s+the\s+trigger)\b", t_low):
        return "gunshot"
    if re.search(r"\b(grenade\s+exploded|bomb\s+went\s+off|detonated|violent\s+explosion|exploded\s+into\s+shards|atomic\s+bomb|erupted\s+upward\s+in\s+roaring|fire-?pitch\s+met)\b", t_low):
        if not re.search(r"\b(temper|rage|anger|fury|laughter|burst\s+out)\b", t_low):
            return "explosion"
    if line_type != "Dialogue" and re.search(
        r"\b(drew|drawn|unsheathed?|pulled\s+out\s+(?:his|her|their)\s+(?:sword|blade|dagger|caliper))\b", t_low
    ):
        return "blade"
    if line_type != "Dialogue" and re.search(r"\b(blade\s+sliced|sword\s+severed|slashed\s+across|cleaved\s+through|clove\s+cleanly|tore\s+my\s+skin)\b", t_low):
        return "slash"
    if re.search(r"\b(hammer\s+slammed|blunt\s+collision|fist\s+landed|crashed\s+into\s+the\s+(?:wall|ground|shield)|landed\s+a\s+clean\s+punch|pulverized\s+the\s+boulder|slammed\s+square\s+into)\b", t_low):
        return "impact"
    if re.search(r"\b(stomp|stomps|stomping|body\s+collapsed|collapsed\s+lifelessly|slammed\s+onto\s+the\s+ground|fell\s+to\s+(?:his|her)\s+knees|slumped\s+heavily)\b", t_low):
        if not re.search(r"\b(stopped|clenched\s+(?:his|her|their)\s+fists?)\b", t_low):
            return "thud"
    if re.search(r"\b(armor|plate|chainmail|cuirass|greaves?|gauntlets?|pauldron)\b", t_low) and re.search(
        r"\b(clank|clanked|rattled|shifted|donned|unbuckled)\b", t_low
    ):
        return "armor"
    if (
        (line_type != "Dialogue" and is_brief and re.search(
            r"\b(groaned\s+in\s+agony|sharp\s+gasp\s+of\s+pain|painful\s+screams?|clutched\s+(?:his|her)\s+bleeding\s+wound|shattering\s+my\s+right\s+shoulder)\b", t_low
        ))
        or (line_type == "Dialogue" and re.fullmatch(r"[A-Za-z!\s-]+", text.strip()) and len(text.strip()) >= 6)
    ):
        if not re.search(r"\b(illness|disease|cryosis|sickness|fever)\b", t_low):
            return "pain"
    if re.search(r"\b(beast\s+roared|monster\s+roared|turned\s+into\s+a\s+werewolf|screeched\s+violently|deafening\s+roar|loud\s+roar\s+echoed|agonized\s+cry|dragon-roar|leonine\s+roar)\b", t_low):
        return "monster"
    if re.search(r"\b(low\s+snarl|snarled\s+menacingly|growled\s+with\s+bared\s+fangs|lupine\s+betrayal|hissed\s+loudly|bared\s+its\s+fangs)\b", t_low):
        return "snarl"
    if re.search(r"\b(war\s+drums?\s+beat|marching\s+drums?\s+echoed|assault-drums|war-horns?)\b", t_low):
        return "wardrum"

    if re.search(r"\b(sprint(?:s|ed|ing)?|dashes\s+forward|dashed\s+forward|fled\s+at\s+top\s+speed|charging\s+forward|ran\s+at\s+the\s+fastest\s+speed)\b", t_low):
        if not re.search(r"\b(tears?\s+running|running\s+down\s+(?:her|his|their)\s+cheeks?)\b", t_low):
            return "run"
    if re.search(r"\b(paced\s+(?:toward|across|around)|rushed\s+(?:in|into|out\s+of)\s+the\s+room|walked\s+into\s+the\s+(?:room|hall|study|chamber|cave|tunnel)|strode\s+onto\s+the\s+stairs|spiral\s+stair)\b", t_low):
        return "steps_indoor"
    if re.search(r"\b(walked\s+down\s+the|stepped\s+across\s+the\s+courtyard|traveled\s+along\s+the\s+(?:road|path|trail)|strolling\s+in\s+a\s+park|steps\s+on\s+.*street|marching\s+boots)\b", t_low):
        return "footsteps"
    if re.search(r"\b(tiptoe(?:d|s|ing)?|sneak(?:s|ed|ing)?|creeping|cautious\s+steps?|light\s+footing)\b", t_low):
        return "tiptoe"
    if re.search(r"\b(tiny\s+paws|cat\s+padded|paws\s+pattered|claws\s+scuttled|scurrying\s+steps?|bare\s+feet\s+padded)\b", t_low):
        return "patter"
    if re.search(r"\b(ground\s+shook\s+with\s+(?:each|every)\s+step|colossus\s+marched|giant\s+stomped|behemoth\s+strode|forty-foot\s+titan|twenty-foot\s+strides)\b", t_low):
        return "heavy_steps"
    if re.search(r"\b(carriage\s+rolled|wheels?\s+rattled|wagon\s+approached|horses?\s+trotted|hoofbeats)\b", t_low):
        return "horseandcart"
    if re.search(r"\b(car\s+(?:engine|sped|drove)|engine\s+roared\s+to\s+life|vehicle\s+rolled|drove\s+us\s+back)\b", t_low):
        return "car"
    if re.search(r"\b(tires?\s+screeched|screeching\s+tires?|braked\s+violently|skidded\s+to\s+a\s+halt|friction-shoes)\b", t_low):
        return "screech"
    if re.search(r"\b(steam\s+engine|locomotive|train\s+whistle|chugged\s+along\s+the\s+tracks|steam-whistle|iron-heart\s+one)\b", t_low):
        return "steam_engine"
    if re.search(r"\b(dog\s+barked|barked\s+loudly|canine\s+yelp|hounds?\s+.*baying)\b", t_low):
        return "bark"

    if re.search(r"\b(slammed\s+(?:the\s+)?door|closed\s+the\s+door|door\s+being\s+locked|slammed\s+shut|iron\s+grate\s+slammed|portcullises\s+slamming)\b", t_low):
        return "slam"
    if re.search(r"\b(doors?\s+creak(?:ed|s|ing)?|opened\s+the\s+door|hinges?\s+groaned|creaked\s+open|groaned\s+silently\s+open)\b", t_low):
        return "creak"
    if re.search(r"\b(knocked\s+on\s+the\s+door|rapped\s+on\s+the\s+wood|iron\s+knocker\s+boomed)\b", t_low):
        return "knock"
    if re.search(r"\b(window\s+shattered|glass\s+shattered|vial\s+smashed|potion\s+bottle\s+shattered|made\s+of\s+glass|shattering\s+into\s+frozen\s+mud)\b", t_low):
        return "glass_break"
    if re.search(r"\b(turned\s+the\s+page|tore\s+the\s+(?:termination\s+)?(?:contract|letter|paper|page)|unfolded\s+(?:the\s+)?(?:letter|map|scroll|parchment)|parchment\s+rustled)\b", t_low):
        return "paper"
    if re.search(r"\b(ticking\s+of\s+(?:the\s+)?clock|grandfather\s+clock\s+ticked|pendulum\s+swung|electronic\s+alarm)\b", t_low):
        return "clock"
    if re.search(r"\b(rain\s+(?:poured|drummed|lashed)|raindrops?\s+tapped|freezing\s+rain|sleet\s+drummed|downpour)\b", t_low):
        return "rain"
    if re.search(r"\b(thunder\s+(?:roared|clapped|rumbled)|bolt\s+of\s+lightning\s+struck|flash\s+of\s+lightning|white-silver\s+lightning\s+struck)\b", t_low):
        if not re.search(r"\b(like\s+lightning|as\s+if\s+lightning)\b", t_low):
            return "thunder"
    if re.search(r"\b(fire\s+crackled|flames?\s+crackled|logs?\s+crackled|campfire|hearth-fire|birch\s+logs\s+burning)\b", t_low):
        return "crackle"
    if re.search(r"\b(water\s+dripped|dripping\s+water|droplet\s+fell)\b", t_low):
        return "drip"
    if re.search(r"\b(splashed\s+into\s+the\s+(?:water|pool|river|lake)|splashing\s+loudly\s+into)\b", t_low):
        return "splash"
    if re.search(r"\b(wind\s+howled|howling\s+gale|chilling\s+draft|northern\s+gale)\b", t_low):
        return "wind"
    if re.search(r"\b(primeval\s+forest|rustling\s+canopy|whispering\s+woods)\b", t_low):
        return "forest"
    if re.search(r"\b(waves\s+crashed\s+against|ocean\s+surf|tidal\s+wall|boiling\s+sea)\b", t_low):
        return "ocean"
    if re.search(r"\b(crickets?\s+chirped|crickets?\s+sang)\b", t_low):
        return "crickets"
    if re.search(r"\b(crows?\s+cawed|ravens?\s+cawed|croak\s+of\s+a\s+raven)\b", t_low):
        return "crow"
    if re.search(
        r"\b(fidgeting\s+with\s+(?:my|her|his)\s+sleeves|straightening\s+(?:his|her)\s+coat|bow(?:s|ed)?\s+low|"
        r"bow(?:s|ed)?\s+in\s+(?:perfect\s+)?sync|kneel(?:s|ed|ing)?\b.*?\bunison\b|kneel(?:s|ed|ing)?\s+before|"
        r"outfit\s+adjusts|leaned\s+on\s+the\s+wall|took\s+out\s+a\s+towel|removed\s+her\s+clothes|dressed\s+up)\b",
        t_low,
    ):
        return "rustle"

    if re.search(r"\b(teleported|teleportation|spatial\s+flash|spatial\s+warp|vanished\s+into\s+thin\s+air|vanished\s+in\s+a\s+flash\s+of\s+light|ejected\s+from\s+that\s+space)\b", t_low):
        return "teleport"
    if re.search(r"\b(spatial\s+rift|portal\s+formed|burst\s+of\s+air\s+whooshed|swept\s+past|sucking\s+the\s+air)\b", t_low):
        return "whoosh"
    if re.search(r"\b(glowing\s+(?:strands|crystal|runes)|aura\s+hummed|energy\s+strands\s+flying|golden\s+light|hands\s+glowed\s+in\s+white|leyline\s+current|harmonic\s+hum)\b", t_low):
        return "hum"
    if line_type == "System" or re.search(r"\b(ding!|system\s+notification|system\s+message|pendragon\s+codex)\b", t_low):
        if any(w in t_low for w in ("warning", "danger", "alert", "error", "fatality", "cancelled", "intrusion", "tamper", "breach")):
            return "alert"
        if "level up" in t_low:
            return "levelup"
        if "quest" in t_low:
            return "quest"
        if "achievement" in t_low or "milestone" in t_low:
            return "achievement"
        if "reward" in t_low:
            return "reward"
        return "chime" if "ding" in t_low else "interface"
    if re.search(r"\b(coins?\s+(?:clinked|jingled|dropped)|pouch\s+of\s+coins?|gold\s+sovereigns)\b", t_low):
        return "coin"
    if re.search(r"\b(opened\s+the\s+(?:treasure\s+)?chest|(?:ornament\s+)?box\s+slowly\s+opened|chest\s+lid\s+opened|cedar\s+chest)\b", t_low):
        return "chest"
    if re.search(r"\b(equipped\s+the|donned\s+the\s+(?:armor|ring|blade))\b", t_low):
        return "equip"

    if re.search(r"\b(bustling\s+market|vendors\s+shouting|noisy\s+bazaar)\b", t_low):
        return "market"
    if re.search(r"\b(stadium\s+erupted|crowd\s+cheered|applause\s+echoed|roaring\s+cheers)\b", t_low):
        return "cheer"
    if re.search(r"\b(crowd\s+groaned|disappointed\s+murmurs?)\b", t_low):
        return "disappointed"
    if re.search(r"\b(set\s+down\s+the\s+plates?|plates?\s+clattered|dishes\s+clattered|clattering\s+trenchers)\b", t_low):
        return "dishes"
    if re.search(r"\b(chewed\s+hungrily|chewing\s+the\s+meat|took\s+a\s+bite\s+of\s+(?:the\s+)?food)\b", t_low):
        if not re.search(r"\b(water|drink|drank|potion|elixir|chugged)\b", t_low):
            return "eating"
    if re.search(r"\b(sizzled\s+in\s+the\s+pan|pot\s+bubbled\s+over|seared\s+the\s+meat)\b", t_low):
        return "cooking"
    if re.search(r"\b(lips\s+and\s+hers\s+were\s+touching|closed\s+her\s+eyes.*released\s+the\s+tension|leaned\s+in\s+close|tongues\s+intertwined|sweet\s+moans|pounded\s+her|rode\s+on\s+top\s+of\s+me|claimed\s+her\s+waiting\s+lips)\b", t_low):
        return "intimate"
    if (
        not re.search(r"\b(tomato|rage|enraged|blood|hostile|crimson)\b", t_low)
        and re.search(r"\b(bright\s+red|shyly\s+smiled|patted\s+(?:her|his)\s+head|laced\s+(?:her|his|our)\s+fingers|fingers\s+slipped\s+through|hugged\s+one\s+of\s+my\s+arms|snuggling\s+my|kiss\s+on\s+my\s+cheek)\b", t_low)
    ):
        return "heartwarm"
    if line_type != "Dialogue" and re.search(r"\b(phantom\s+murmurs?|eldritch\s+whispers?|voices?\s+coiling\s+in\s+(?:his|her)\s+head|chanting\s+lowly|muttered\s+an\s+incantation)\b", t_low):
        return "whisper"
    if re.search(r"\b(unnatural\s+chill|temperature\s+dropped|chilling\s+presence|spine\s+chilled|goosebumps\s+rose|pitch-black\s+abyss)\b", t_low):
        return "haunt"
    if re.search(r"\b(distant\s+howl|wolf\s+howl(?:ed|ing)?)\b", t_low):
        return "howl"
    if re.search(r"\b(bells?\s+(?:chimed|tolled|rang)|bronze\s+chime)\b", t_low):
        return "bells"
    if re.search(r"\b(spiritual\s+gong|temple\s+gong|gong\s+sounded|boarding-gongs)\b", t_low):
        return "gong"

    if bgm_mood in ("combat", "tension", "dread") and len(text.split()) >= 25:
        return "short_breath_female" if speaker_gender == "Female" else "short_breath_male"

    return ""


# =====================================================================
# SUSTAINED SCENE BGM MOOD CLASSIFIER (Rules + VADER + NRCLex)
# =====================================================================

MOOD_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "combat": (
        "battle", "attack", "slash", "roar", "explosion", "boom", "sniper", "bullet",
        "void beast", "mock battle", "barehanded", "clashed", "strike", "weapon", "ballista", "javelin",
        "siege", "breach", "mortars", "broadsword", "halberd", "dreadnought", "pierced", "scream",
    ),
    "tension": (
        "danger", "d-day", "sweat", "heart", "breath", "quietly", "crept", "searched",
        "approached", "shadow", "stiffened", "surprise", "concealment", "detection range", "spies", "sabotage",
        "surrounded", "curtain", "sly", "prey", "locked", "pale", "trembl",
    ),
    "sorrow": (
        "crying", "tears", "fallen comrades", "sacrific", "died", "casualties", "foolish",
        "old lady's history", "sad", "grief", "mourn", "loss", "weeping", "sobs", "anguished", "regret",
        "failed", "broken heart", "gloomy",
    ),
    "wonder": (
        "crystal", "golden energy", "purple strands", "amazement", "illuminating",
        "core", "dimension", "administrator", "ancient", "carved on the wall", "black hole", "wings", "white light",
        "starlight", "leyline", "sky-beacon", "portal",
    ),
    "warmth": (
        "kiss", "towel", "handkerchief", "shyly", "pat", "console",
        "bright red", "shoulders", "tender", "warm", "trust", "hugged", "snuggling", "moans", "embrace", "cheerful",
    ),
    "intrigue": (
        "clue", "eliminating", "secret", "scheme", "plan", "method", "studying",
        "nobility", "contract", "guilt", "suspicious", "ancient families", "bloodline", "seimei", "virigil",
        "kingdom", "politics", "economy", "competitors", "demon lords", "holy barrier", "cipher", "blueprint",
    ),
    "triumph": (
        "victory", "granted", "achievement", "conquered", "breakthrough", "celebrat",
        "champion", "won", "succeed", "vanquished", "annihilation",
    ),
    "dread": (
        "horror", "corpse", "blood", "abyss", "curse", "eldritch", "nightmare",
        "void", "despair", "chill", "crumble", "darkness", "fatality", "miasma", "void-rot",
        "monster", "rat", "rats", "gnaw", "devour", "tentacle",
    ),
    "playful": (
        "idiot", "joked", "poutily", "teenager", "cute", "banter", "giggle",
        "teas", "kid", "flustered", "plump ass", "winked playfully", "colourblind", "fashion expert", "mock",
    ),
}

NRC_TO_BGM_MAP = {
    "anger": "combat",
    "fear": "tension",
    "sadness": "sorrow",
    "surprise": "wonder",
    "trust": "warmth",
    "anticipation": "intrigue",
    "joy": "playful",
    "disgust": "dread",
}


def score_segment_bgm_mood(text: str, affect: Dict[str, Any]) -> str:
    low = text.lower()
    best_mood = "no_mood"
    best_score = 0
    for mood, keywords in MOOD_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in low)
        if score > best_score:
            best_score = score
            best_mood = mood

    if best_score >= 1:
        return best_mood

    top_nrc = affect.get("top_nrc", "")
    compound = affect.get("compound", 0.0)
    if top_nrc in NRC_TO_BGM_MAP and abs(compound) >= 0.35:
        mapped = NRC_TO_BGM_MAP[top_nrc]
        if mapped == "playful" and compound >= 0.55 and "!" not in text:
            return "warmth"
        return mapped

    return "no_mood"


def enforce_bgm_governing_rules(segments: List[Dict[str, Any]]) -> None:
    n = len(segments)
    if n == 0:
        return

    # 1. Unify adjacent dramatic/emotional cluster transitions (e.g., tension -> dread -> combat)
    action_cluster = {"combat", "tension", "dread"}
    emotive_cluster = {"sorrow", "warmth"}
    for i in range(1, n):
        prev_m = segments[i - 1]["bgm_mood"]
        curr_m = segments[i]["bgm_mood"]
        if prev_m != "no_mood" and curr_m != "no_mood" and prev_m != curr_m:
            if prev_m in action_cluster and curr_m in action_cluster:
                segments[i]["bgm_mood"] = prev_m
            elif prev_m in emotive_cluster and curr_m in emotive_cluster:
                segments[i]["bgm_mood"] = prev_m

    # 2. Bridge single neutral lines sandwiched between identical moods
    for i in range(1, n - 1):
        if segments[i]["bgm_mood"] == "no_mood":
            prev_m = segments[i - 1]["bgm_mood"]
            next_m = segments[i + 1]["bgm_mood"]
            if prev_m != "no_mood" and prev_m == next_m:
                segments[i]["bgm_mood"] = prev_m

    # 3. Purge isolated single-row mood spikes (< 2 rows)
    i = 0
    while i < n:
        m = segments[i]["bgm_mood"]
        if m != "no_mood":
            j = i
            while j < n and segments[j]["bgm_mood"] == m:
                j += 1
            if (j - i) < 2:
                for k in range(i, j):
                    segments[k]["bgm_mood"] = "no_mood"
            i = j
        else:
            i += 1

    # 4. Prevent abrupt jarring jumps between unrelated active moods
    for i in range(1, n):
        prev_m = segments[i - 1]["bgm_mood"]
        curr_m = segments[i]["bgm_mood"]
        if prev_m != "no_mood" and curr_m != "no_mood" and prev_m != curr_m:
            segments[i]["bgm_mood"] = "no_mood"


# =====================================================================
# SCARE-QUOTE GUARD, TOKENIZER & CROSS-PARAGRAPH CONSOLIDATION
# =====================================================================

HINDI_GLOSSARY_REPLACEMENTS: List[Tuple[re.Pattern, str]] = [
    # Remove stale cross-novel names & fix character/guild/location drift
    (re.compile(r"\bCelia\b", re.I), "Blackie"),
    (re.compile(r"नरम\s+हिम", re.I), "जेंटल स्नो"),
    (re.compile(r"जेंटल\s+स्नो\s+अचानक\s+गॉड्स\s+डोमेन\s+से\s+गायब\s+हो\s+गया", re.I), "जेंटल स्नो अचानक गॉड्स डोमेन से ग़ायब हो गईं"),
    (re.compile(r"जेंटल\s+स्नो\s+की\s+साया\s+तक\s+ही\s+देख\s+सकता\s+था", re.I), "जेंटल स्नो की परछाईं तक ही देख सकता था"),
    (re.compile(r"एक\s+टॉप\s+स्तरीय\s+एक्सपर्ट\s+बन\s+गया\s+था", re.I), "एक टॉप स्तरीय एक्सपर्ट बन गई थीं"),
    (re.compile(r"ऑरोबोरोस", re.I), "ओरोबोरोस"),
    (re.compile(r"(?:धधकते|जलते\s+हुए|जलता\s+हुआ)\s+(?:टाइगर|बाघ)", re.I), "फ्लेमिंग टाइगर"),
    (re.compile(r"हैमर\s+ट्रेडिंग", re.I), "हैमर ट्रेडिंग"),
    (re.compile(r"लोनली\s+स्नो", re.I), "लोनली स्नो"),
    (re.compile(r"ख़ामोश\s+भेड़िया", re.I), "क्वाइट वुल्फ"),
    (re.compile(r"ख़ामोश\s+वुल्फ", re.I), "क्वाइट वुल्फ"),
    (re.compile(r"\[साया\]", re.I), "[शैडो]"),
    (re.compile(r"साया\s+हत्यारे", re.I), "शैडो के असैसिन्स"),
    (re.compile(r"\bसाया\b", re.I), "शैडो"),
    (re.compile(r"\bछाया\b", re.I), "शैडो"),
    (re.compile(r"फेंग\s+भाई", re.I), "भाई फेंग"),
    (re.compile(r"ब्रदर\s+फेंग", re.I), "भाई फेंग"),
    (re.compile(r"एक्सपर्ट\s+भाई", re.I), "एक्सपर्ट भाई"),
    (re.compile(r"आने\s+के\s+लिए\s+आज़ाद\s+होंगे", re.I), "आने के लिए फ़्री होंगे"),

    # Unify RPG stats, skills, items, classes, dungeons & mechanics
    (re.compile(r"(?:रेयर\s+अमीर|अमीर\s+राक्षस|रेयर\s+अभिजात\s+क्लास)", re.I), "रेयर एलीट"),
    (re.compile(r"ग्रेविटी\s+आज़ादी", re.I), "ग्रेविटी लिबरेशन"),
    (re.compile(r"(?:गड़गड़ाहट\s+फ़्लैश|बिजली\s+की\s+गड़गड़ाहट)", re.I), "थंडरिंग फ़्लैश"),
    (re.compile(r"जानलेवा\s+झटका", re.I), "फ़ैटल ब्लो"),
    (re.compile(r"नूब\s+तलवारें", re.I), "नोविस स्वॉर्ड"),
    (re.compile(r"टियरिंग\s+बाइट", re.I), "टियरिंग बाइट"),
    (re.compile(r"खून\s+बहना\s+नुक़सान", re.I), "ब्लीडिंग डैमेज"),
    (re.compile(r"पीले\s+नाम\s+की\s+हालत", re.I), "येलो नेम स्टेट"),
    (re.compile(r"ब्लैकवुड\s+स्टाफ", re.I), "ब्लैकवुड स्टाफ़"),
    (re.compile(r"हेल्थ\s*\+1", re.I), "वाइटैलिटी +1"),
    (re.compile(r"मन\s*\+30", re.I), "माना +30"),
    (re.compile(r"फॉक्स\s+चमड़ी\s+ग्लव्स", re.I), "फ़ॉक्स स्किन ग्लव्स"),
    (re.compile(r"नॉर्मल\s+चमड़े\s+के\s+बूट्स", re.I), "कॉमन लेदर शूज़"),
    (re.compile(r"नॉर्मल\s+कपड़े\s+का\s+आर्मर", re.I), "कॉमन क्लॉथ आर्मर"),
    (re.compile(r"मैजिकल\s+पानी", re.I), "मैजिक वॉटर"),
    (re.compile(r"गहरे\s+तीर", re.I), "डार्क एरो"),
    (re.compile(r"ताम्रपत्रों", re.I), "कॉपर्स"),
    (re.compile(r"रिक्रूट\s+के\s+वारबूट्स", re.I), "रिक्रूट्स वारबूट्स"),
    (re.compile(r"रफ़्तार\s+रफ़्तार\s*\+1", re.I), "मूवमेंट स्पीड +1"),
    (re.compile(r"मीटियर\s+(?:कच्ची\s+धातु|अयस्कों)", re.I), "मीटियोराइट ओर"),
    (re.compile(r"(?:मौत\s+जंगल|मौत\s+के\s+जंगल|डेथली\s+फॉरेस्ट)", re.I), "डेथली फ़ॉरेस्ट"),
    (re.compile(r"(?:\[चमक\s+और\s+तेज़\]|\[तेज़\s+और\s+तेज़\]|फास्ट\s+एंड\s+निंबले)", re.I), "फ़ास्ट एंड निंबल"),
    (re.compile(r"रोमिंग\s+(?:गनोम|ग्नोम्स)", re.I), "रोमिंग ग्नोम"),
    (re.compile(r"कोबोल्ड्स", re.I), "कोबोल्ड"),
    (re.compile(r"शील्ड\s+फ़ाइटर", re.I), "शील्ड वॉरियर"),
    (re.compile(r"आदमी\s+मौलवी", re.I), "क्लैरिक"),
    (re.compile(r"बद्दुआ\s+देने\s+वाला", re.I), "कर्समैन्सर"),
    (re.compile(r"लेवल\s+2\s+बनना।?", re.I), "लेवल 2 के हो गए।"),
    (re.compile(r"उनका\s+लेवल\s+अचानक\s+2\s+से\s+कम\s+हो\s+गया", re.I), "उनका लेवल 2 कम दिखने लगा"),
    (re.compile(r"जिससे\s+खिलाड़ी\s+का\s+हिम्मत\s+काफ़ी\s+बढ़\s+गया", re.I), "जिससे लेवल के फ़र्क का असर कम दिखने लगा"),

    # Fix literal idioms, broken Hindi phrases & awkward translations
    (re.compile(r"अंदर\s+की\s+आवाज़", re.I), "अंतर्ज्ञान"),
    (re.compile(r"ऐसा\s+कोई\s+हुकूमत\s+भी\s+न\s+बताता", re.I), "ऐसा कोई राज़ भी न बताता"),
    (re.compile(r"आराम\s+करें", re.I), "आराम से रहो"),
    (re.compile(r"हाथापाई!\s*ये\s+भाई\s+सीधा\s+है!", re.I), "भागो यहाँ से! ये भाई स्ट्रेट है!"),
    (re.compile(r"गहरे\s+पानी\s+की\s+तरह\s+दुखी\s+थी", re.I), "बेहद उदास और मायूसी भरी थी"),
    (re.compile(r"\bइज़हार\b", re.I), "चेहरे के हावभाव"),
    (re.compile(r"एडवांस्ड\s+फोर्जिंग\s+प्रशिक्षु", re.I), "एडवांस्ड फ़ोर्जिंग अप्रेंटिस"),
    (re.compile(r"बुलाया\s+हुआ\s+करना", re.I), "इनवाइट करना"),
    (re.compile(r"किस\s+कुत्ते\s+का\s+पाद\s+एक्सपर्ट\?", re.I), "ये कौन सा फ़ालतू एक्सपर्ट है?"),
    (re.compile(r"अपनी\s+जेबों\s+से\s+बाहर\s+आ\s+रही\s+थीं", re.I), "आँखों के गड्ढों से बाहर आ रही थीं"),
    (re.compile(r"चल\s+दर।", re.I), "चलो, यहाँ से निकलो।"),
    (re.compile(r"बूट\s+करना\s+शुरू\s+कर\s+दिया", re.I), "बफ़ देना शुरू कर दिया"),
    (re.compile(r"मेरा\s+नाम\s+पीछे\s+की\s+ओर\s+पढ़ा\s+जाएगा", re.I), "मैं अपना नाम बदल लूँगा"),
    (re.compile(r"सुख\s+के\s+बाद\s+दुख\s+आता\s+है", re.I), "सुख के बाद दुख ज़रूर आता है"),
    (re.compile(r"शी\s+फेंग\s+और\s+ब्लैकी\s+ने\s+कुछ\s+नहीं\s+किया", re.I), "शी फेंग और ब्लैकी हाथ पर हाथ धरे नहीं बैठे थे"),
    (re.compile(r"सिर\s+पर\s+एक\s+हथौड़ा\s+तोहफ़ा\s+में\s+दिया\s+गया", re.I), "सिर पर हथौड़े की ज़ोरदार मार पड़ी"),
    (re.compile(r"लेट\s+जाते\s+हैं,\s*फिर\s+कभी\s+नहीं\s+उठते", re.I), "लेट गए और फिर कभी नहीं उठे"),
    (re.compile(r"\bबमबारी\b", re.I), "ताबड़तोड़ हमले"),
    (re.compile(r"(बाई\s+रुओ[ज़झ]ू[^।.!?]{0,45})(करना\s+चाहता|सकता)\s+था"), r"\1\2 थी"),
    (re.compile(r"(लियू\s+सान\s+की\s+बीवी[^।.!?]{0,45})(बुलाना\s+चाहता|सकता)\s+था"), r"\1\2 थी"),
    (re.compile(r"(लियू\s+सान\s+की\s+बीवी[^।.!?]{0,30})(डर\s+गया|चिल्ला\s+उठा)"), r"\1डर गई"),
]


def _normalize_hindi_text(text: str, target_language: str = "en") -> str:
    if not text:
        return text
    if normalize_lang_code(target_language) == "hi":
        out = text.replace('""', '"').replace("''", "'")
        out = re.sub(r"^([“\"])\s*(?:शी\s+फेंग\s+चिल्लाया\.\s*)?[“\"]+", r"\1", out)
        for pat, repl in HINDI_GLOSSARY_REPLACEMENTS:
            out = pat.sub(repl, out)
        return out
    else:
        return text


def _balance_quotes(p: str, target_language: str = "en") -> str:
    if normalize_lang_code(target_language) == "hi":
        p = _normalize_hindi_text(p, target_language="hi")
        p = p.replace("\u201c", '"').replace("\u201d", '"')
        if p.count('"') % 2 != 0:
            if re.search(rf"\b(?:{SPEECH_VERBS})\b", p, re.I):
                p = p + '"'
            else:
                p = '"' + p
        return p
    else:
        p = p.replace("\u201c", '"').replace("\u201d", '"')
        if p.count('"') % 2 != 0:
            if re.search(rf"\b(?:{SPEECH_VERBS})\b", p, re.I):
                p = p + '"'
            else:
                p = '"' + p
        return p


def _is_scare_quote(spoken: str, pre_ctx: str, post_ctx: str) -> bool:
    pre_s = pre_ctx.strip()
    post_s = post_ctx.strip()
    words = spoken.split()

    if len(words) == 1 and re.fullmatch(r"[0-9A-Za-z]+", spoken) and not re.search(r"[!?]$", spoken):
        if re.search(r"\b(?:shaped\s+like\s+a|massive|letter|number|symbol)\s*$", pre_s, re.I) or re.match(
            r"^(?:[-–—]|\s*[-–—])", post_s
        ):
            return True

    if not pre_s:
        return False

    if re.search(rf"\b(?:{SPEECH_VERBS}|tell\s+\w+\s+that|say|saying|thought|muttered|whispered)\b[^.!?]{{0,25}}$", pre_s, re.I):
        return False
    if pre_s.endswith((":", ",")) and spoken[0:1].isupper():
        return False

    if len(words) <= 3 and not re.search(r"[!?]$", spoken):
        if re.match(r"^(?:\.\s+[A-Z]|\.$|[a-z]|,\s*[a-z])", post_s) or (
            not post_s and re.search(r"\b(?:the|a|an|her|his|my|our|their|inside|called|as)\s*$", pre_s, re.I)
        ):
            return True

    return False


def _is_inline_single_quote_thought(inner: str, lead_text: str, tail_text: str) -> bool:
    if tail_text.lstrip().startswith("-"):
        return False
    if len(inner.split()) < 2:
        return False
    lead_s = lead_text.strip()
    tail_s = tail_text.strip()

    if re.search(r"\b(?:the|a|an|another|that|this|called|said\s+the)\s*$", lead_s, re.I):
        return False

    if not lead_s or lead_s.endswith((".", "!", "?", ":")):
        return True
    if RE_THOUGHT_TAG.search(tail_s[:60]) or RE_THOUGHT_TAG.search(lead_s[-60:]):
        return True
    if re.search(r"[!?…]$", inner) and len(inner.split()) >= 3:
        return True
    return False


def _split_sentences(text: str, max_len: int = 650) -> List[str]:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return []
    if len(cleaned) <= max_len:
        return [cleaned]

    # Prefer NLTK punkt sentence tokenizer so abbreviations (Lv. 9, Mr., St.) never split mid-sentence
    nltk_sents = _nltk_split_sentences(cleaned)
    if nltk_sents and len(nltk_sents) > 1:
        out: List[str] = []
        buf: List[str] = []
        acc = 0
        for s in nltk_sents:
            s_clean = s.strip()
            if not s_clean:
                continue
            if acc + len(s_clean) + 1 > max_len and buf:
                out.append(" ".join(buf))
                buf = [s_clean]
                acc = len(s_clean)
            else:
                buf.append(s_clean)
                acc += len(s_clean) + 1
        if buf:
            out.append(" ".join(buf))
        if out:
            return out

    sent_pat = re.compile(r'.*?[.!?…]["\')]?(?=\s+|$)', re.DOTALL)
    out = []
    rem = cleaned
    while rem:
        if len(rem) <= max_len:
            out.append(rem)
            break
        buf = []
        acc = 0
        last_end = 0
        for m in sent_pat.finditer(rem):
            s = m.group(0).strip()
            buf.append(s)
            acc += len(s) + 1
            last_end = m.end()
            if acc >= max_len:
                break
        if buf and last_end > 0:
            out.append(" ".join(buf))
            rem = rem[last_end:].strip()
        else:
            out.append(rem)
            break
    return out


def _map_onomatopoeia_to_sfx(raw_sound: str) -> str:
    tokens = re.findall(r"[a-zA-Z]+", raw_sound.lower())
    for w in tokens:
        if w in ONOMATOPOEIA_MAP:
            return ONOMATOPOEIA_MAP[w]
        if w.startswith(("roar", "rooo", "graa", "ggrr", "shriek")):
            return "monster"
        if w.startswith(("booo", "kaboo", "krakoo")):
            return "explosion"
        if w.startswith("beep"):
            return "alert"
        if w.startswith("bwooo"):
            return "wardrum"
    return "impact"


RE_UNQUOTED_1P_THOUGHT_PIVOT = re.compile(
    r"(?<=[.!?])\s+(?=(?:I\s+(?:was|am|have|had|don't|didn't|can't|couldn't|guess|wonder|hope|remember|just|simply|naturally|truly|actually)\b|"
    r"So\s+what\s+if\s+I\b|What\s+if\s+I\b|Why\s+didn't\s+you\b|How\s+did\s+[A-Z]\w+\s+make\b|"
    r"How\s+can\s+there\s+be\b|There's\s+no\s+way\s+(?:she|he)\b|Not\s+once\s+have\s+I\b|"
    r"After\s+all,\s+this\s+is\b|As\s+for\s+[A-Z]\w+,\s+I\b|If\s+I\s+remember\s+correctly\b|"
    r"The\s+[A-Z]\w+\s+Family\s+has\b|Could\s+this\s+third\s+round\b|Did\s+we\s+clear\s+it\b))",
)


# =====================================================================
# MAIN FALLBACK DIRECTOR ENTRY POINT
# =====================================================================

def run_comprehensive_fallback_director(
    raw_text: str,
    char_map: Dict[str, Any],
    max_narr_merge: int = 650,
    target_language: str = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
) -> List[Dict[str, Any]]:
    lang_code = normalize_lang_code(target_language)
    if lang_code == "hi":
        max_narr_merge = min(max_narr_merge, 550)
    cast = FallbackCastTracker(
        char_map,
        target_language=lang_code,
        narrator_voice=narrator_voice,
        system_voice=system_voice,
    )
    cast.pre_scan_chapter_entities(raw_text)

    paragraphs = [
        p.strip()
        for p in raw_text.split("\n\n")
        if p.strip() and not RE_AD_OR_NOTE_LINE.match(p.strip())
    ]

    staged_rows: List[Dict[str, Any]] = []
    prev_spoken_speaker: Optional[str] = None
    narr_buffer: List[Tuple[str, bool]] = []

    def _split_long_hindi_conjunctions(text_in: str, max_words: int = 24) -> str:
        """Splits overly long Hindi sentences at natural conjunction pivots with failsafe fallback."""
        if lang_code != "hi" or not text_in:
            return text_in
        try:
            parts_s = re.split(r"(?<=[।!?])\s+", text_in.strip())
            rebuilt_s: List[str] = []
            for seg_s in parts_s:
                if len(seg_s.split()) > max_words:
                    split_s = re.sub(
                        r"\s+(लेकिन|हालाँकि|क्योंकि|जबकि|वहीं\s+दूसरी\s+तरफ़)\s+",
                        r"। \1 ",
                        seg_s,
                    )
                    rebuilt_s.append(split_s)
                else:
                    rebuilt_s.append(seg_s)
            out_s = " ".join(rebuilt_s).strip()
            return out_s if out_s else text_in
        except Exception:
            return text_in

    def _flush_narration_buffer() -> None:
        nonlocal prev_spoken_speaker
        if not narr_buffer:
            return
        full_narr = _split_long_hindi_conjunctions(" ".join(chunk_txt for chunk_txt, _ in narr_buffer))
        first_is_para_start = narr_buffer[0][1]
        narr_buffer.clear()

        for c_idx, chunk in enumerate(_split_sentences(full_narr, max_len=max_narr_merge)):
            cast.note_narration_context(chunk)
            affect = analyze_affect_vader_nrc(chunk)
            mood_val = score_segment_bgm_mood(chunk, affect)
            tier, emo, l_reset = classify_solfege_pitch_tier(
                chunk,
                "Narration",
                is_paragraph_start=(first_is_para_start and c_idx == 0),
                bgm_mood=mood_val,
                speaker_meta={"age_category": "adult"},
                affect=affect,
            )
            disp_t, tts_t = build_dual_texts(chunk, "Narration", tier, target_language=lang_code)

            if not disp_t:
                continue
            sfx_val = detect_literal_sfx(disp_t, "Narration", mood_val, cast.mc_gender)

            staged_rows.append({
                "line_id": "0000",
                "speaker": "Narrator",
                "gender": "Neutral",
                "line_type": "Narration",
                "emotion": emo,
                "age_category": "adult",
                "display_text": disp_t,
                "tts_text": tts_t,
                "text": disp_t,
                "voice": cast.narrator_voice,
                "pitch_tier": tier,
                "pitch": "-2Hz",
                "rate": compute_segment_rate("Narration", tier, lang_code) if lang_code == "hi" else "+0%",
                "lung_reset": l_reset,
                "pause_duration": 0.0,
                "sfx": sfx_val,
                "bgm_mood": mood_val,
            })
            prev_spoken_speaker = "Narrator"

    total_paras = len(paragraphs)
    for p_idx, raw_para in enumerate(paragraphs):
        prev_para_raw = paragraphs[p_idx - 1] if p_idx > 0 else ""
        next_para_raw = paragraphs[p_idx + 1] if (p_idx + 1) < total_paras else ""
        next2_para_raw = paragraphs[p_idx + 2] if (p_idx + 2) < total_paras else ""

        # 0. Scene Divider ("---" / "***") -> 0.85s pause row + reset scene POV tracking
        if RE_SCENE_BREAK.match(raw_para):
            _flush_narration_buffer()
            upcoming_window = " ".join(paragraphs[p_idx + 1: min(total_paras, p_idx + 3)])
            cast.reset_scene(upcoming_window)
            staged_rows.append({
                "line_id": "0000",
                "speaker": "Narrator",
                "gender": "Neutral",
                "line_type": "Narration",
                "emotion": "neutral",
                "age_category": "adult",
                "display_text": "",
                "tts_text": "",
                "text": "",
                "voice": cast.narrator_voice,
                "pitch_tier": "narrator_anchor",
                "pitch": "-2Hz",
                "rate": "+0%",
                "lung_reset": False,
                "pause_duration": 0.85,
                "sfx": "",
                "bgm_mood": "no_mood",
            })
            continue

        if lang_code == "hi":
            para = _balance_quotes(raw_para, target_language="hi")
        else:
            para = _balance_quotes(raw_para, target_language="en")
        if not para or not RE_ALPHANUM.search(para):
            continue

        # 1. Standalone Onomatopoeia & Asterisk Sound Interception
        if RE_STANDALONE_ONOMATOPOEIA.fullmatch(para) or (
            RE_MULTI_ASTERISK_SFX.match(para) and len(para.split()) <= 6
        ):
            _flush_narration_buffer()
            sfx_hit = _map_onomatopoeia_to_sfx(para)
            staged_rows.append({
                "line_id": "0000",
                "speaker": "Narrator",
                "gender": "Neutral",
                "line_type": "Narration",
                "emotion": "neutral",
                "age_category": "adult",
                "display_text": "",
                "tts_text": "",
                "text": "",
                "voice": cast.narrator_voice,
                "pitch_tier": "narrator_anchor",
                "pitch": "-2Hz",
                "rate": "+0%",
                "lung_reset": False,
                "pause_duration": 0.45,
                "sfx": sfx_hit,
                "bgm_mood": "combat" if sfx_hit in ("explosion", "impact", "blade", "gunshot", "monster") else "no_mood",
            })
            continue

        # 2. System Window Detection (explicit prefix, bracketed cards, or inline System prompt)
        if '"' not in para and (
            RE_SYSTEM_LINE.match(para)
            or RE_BRACKETED_SYSTEM_PARA.match(para)
            or RE_SYSTEM_INLINE.search(para)
        ):
            _flush_narration_buffer()
            affect = analyze_affect_vader_nrc(para)
            mood_val = score_segment_bgm_mood(para, affect)
            tier, emo, _ = classify_solfege_pitch_tier(
                para, "System", False, mood_val, {"age_category": "n/a"}, affect
            )
            disp_t, tts_t = build_dual_texts(para, "System", tier, target_language=lang_code)

            sfx_val = detect_literal_sfx(disp_t, "System", mood_val, "Neutral")
            staged_rows.append({
                "line_id": "0000",
                "speaker": "System",
                "gender": "Neutral",
                "line_type": "System",
                "emotion": emo,
                "age_category": "n/a",
                "display_text": disp_t,
                "tts_text": tts_t,
                "text": disp_t,
                "voice": cast.system_voice,
                "pitch_tier": tier,
                "pitch": "+0Hz",
                "rate": compute_segment_rate("System", tier, lang_code) if lang_code == "hi" else "+2%",
                "lung_reset": False,
                "pause_duration": 0.25,
                "sfx": sfx_val,
                "bgm_mood": mood_val,
            })
            prev_spoken_speaker = "System"
            continue

        # 3. Inline Single-Quoted First-Person Internal Thought
        if '"' not in para and RE_INLINE_SINGLE_THOUGHT.search(para):
            matches = list(RE_INLINE_SINGLE_THOUGHT.finditer(para))
            valid_thoughts = [
                m for m in matches
                if _is_inline_single_quote_thought(m.group(1).strip(), para[:m.start()], para[m.end():])
            ]
            if valid_thoughts:
                _flush_narration_buffer()
                mc_meta = cast.get_mc()
                cursor = 0
                for m in valid_thoughts:
                    lead_narr = para[cursor:m.start()].strip()
                    if lead_narr and RE_ALPHANUM.search(lead_narr):
                        narr_buffer.append((lead_narr, cursor == 0))
                        _flush_narration_buffer()

                    inner = m.group(1).strip()
                    affect = analyze_affect_vader_nrc(inner)
                    mood_val = score_segment_bgm_mood(inner, affect)
                    tier, emo, _ = classify_solfege_pitch_tier(inner, "Dialogue", False, mood_val, mc_meta, affect)
                    if tier == "conversational_mid":
                        tier = "thoughtful_drawl"
                    disp_t, tts_t = build_dual_texts(inner, "Dialogue", tier, target_language=lang_code)

                    sfx_val = detect_literal_sfx(disp_t, "Dialogue", mood_val, mc_meta["gender"])
                    staged_rows.append({
                        "line_id": "0000",
                        "speaker": mc_meta["display_name"],
                        "gender": mc_meta["gender"],
                        "line_type": "Dialogue",
                        "emotion": emo,
                        "age_category": mc_meta["age_category"],
                        "display_text": disp_t,
                        "tts_text": tts_t,
                        "text": disp_t,
                        "voice": mc_meta["voice"],
                        "pitch_tier": tier,
                        "pitch": mc_meta.get("pitch", "+0Hz"),
                        "rate": compute_segment_rate("Dialogue", tier, lang_code),
                        "lung_reset": False,
                        "pause_duration": 0.15,
                        "sfx": sfx_val,
                        "bgm_mood": mood_val,
                    })
                    prev_spoken_speaker = mc_meta["display_name"]
                    cursor = m.end()

                tail_narr = para[cursor:].strip()
                if tail_narr and RE_ALPHANUM.search(tail_narr):
                    narr_buffer.append((tail_narr, False))
                continue

        # 4. Mixed Dialogue & Narration Segmentation (with Scare-Quote Guard & 2-Para Lookahead)
        tokens = [t for t in RE_QUOTE_SPAN.split(para) if t and t.strip()]
        is_first_narr_in_para = True

        for t_idx, tok in enumerate(tokens):
            tok_clean = tok.strip()
            if not tok_clean or not RE_ALPHANUM.search(tok_clean):
                continue

            is_quote = tok_clean.startswith('"') and tok_clean.endswith('"')
            pre_ctx = " ".join(tokens[:t_idx])
            post_ctx = " ".join(tokens[t_idx + 1:])

            if is_quote:
                spoken = tok_clean.strip('"').strip()
                if not spoken or not RE_ALPHANUM.search(spoken):
                    continue

                if _is_scare_quote(spoken, pre_ctx, post_ctx):
                    if narr_buffer:
                        prev_txt, prev_flag = narr_buffer[-1]
                        narr_buffer[-1] = (f"{prev_txt} {spoken}", prev_flag)
                    else:
                        narr_buffer.append((spoken, is_first_narr_in_para))
                        is_first_narr_in_para = False
                    continue

                _flush_narration_buffer()

                if RE_THOUGHT_TAG.search(f"{pre_ctx[-60:]} {post_ctx[:60]}") and not re.search(
                    rf"\b(?:{SPEECH_VERBS})\b", f"{pre_ctx[-60:]} {post_ctx[:60]}", re.I
                ):
                    sp_meta = cast.get_mc()
                else:
                    sp_meta = cast.resolve_dialogue_speaker(
                        quote_text=spoken,
                        pre_context=pre_ctx,
                        post_context=post_ctx,
                        prev_para_text=prev_para_raw,
                        next_para_text=next_para_raw,
                        next2_para_text=next2_para_raw,
                    )

                # Always enforce locked registry profile if present
                locked_sp = cast._lookup_locked_profile(sp_meta["display_name"])
                if locked_sp:
                    sp_meta = locked_sp

                sp_name = sp_meta["display_name"]
                affect = analyze_affect_vader_nrc(f"{spoken} {post_ctx[:80]}")
                mood_val = score_segment_bgm_mood(f"{spoken} {post_ctx[:80]}", affect)

                if prev_spoken_speaker and prev_spoken_speaker != sp_name and prev_spoken_speaker != "Narrator":
                    prev_text = staged_rows[-1].get("display_text", "") if staged_rows else ""
                    if prev_text.endswith("-") or prev_text.endswith("--"):
                        turn_pause = 0.06
                    elif lang_code == "hi":
                        turn_pause = 0.16 if (mood_val == "combat" or "!" in spoken) else 0.22
                    elif mood_val == "combat" or ("!" in spoken and "!" in prev_text):
                        turn_pause = 0.18
                    else:
                        turn_pause = 0.28

                    staged_rows.append({
                        "line_id": "0000",
                        "speaker": "Narrator",
                        "gender": "Neutral",
                        "line_type": "Narration",
                        "emotion": "neutral",
                        "age_category": "adult",
                        "display_text": "",
                        "tts_text": "",
                        "text": "",
                        "voice": cast.narrator_voice,
                        "pitch_tier": "narrator_anchor",
                        "pitch": "-2Hz",
                        "rate": "+0%",
                        "lung_reset": False,
                        "pause_duration": turn_pause,
                        "sfx": "",
                        "bgm_mood": "no_mood",
                    })

                tier, emo, _ = classify_solfege_pitch_tier(spoken, "Dialogue", False, mood_val, sp_meta, affect)
                disp_t, tts_t = build_dual_texts(spoken, "Dialogue", tier, target_language=lang_code)
                if not disp_t:
                    continue
                sfx_val = detect_literal_sfx(f"{disp_t} {post_ctx[:80]}", "Dialogue", mood_val, sp_meta["gender"])
                rate_str = compute_segment_rate("Dialogue", tier, lang_code)

                staged_rows.append({
                    "line_id": "0000",
                    "speaker": sp_name,
                    "gender": sp_meta["gender"],
                    "line_type": "Dialogue",
                    "emotion": emo,
                    "age_category": sp_meta["age_category"],
                    "display_text": disp_t,
                    "tts_text": tts_t,
                    "text": disp_t,
                    "voice": sp_meta["voice"],
                    "pitch_tier": tier,
                    "pitch": sp_meta.get("pitch", "+0Hz"),
                    "rate": rate_str,
                    "lung_reset": False,
                    "pause_duration": 0.0,
                    "sfx": sfx_val,
                    "bgm_mood": mood_val,
                })
                prev_spoken_speaker = sp_name

            else:
                if tok_clean.startswith((".", ",", ";", ":")) and narr_buffer:
                    prev_txt, prev_flag = narr_buffer[-1]
                    if re.match(r"^[.,;:]\s*$", tok_clean):
                        narr_buffer[-1] = (prev_txt + tok_clean.strip(), prev_flag)
                        continue
                    punct_char = tok_clean[0]
                    rest_txt = tok_clean[1:].strip()
                    narr_buffer[-1] = (prev_txt + punct_char, prev_flag)
                    if rest_txt and RE_ALPHANUM.search(rest_txt):
                        narr_buffer.append((rest_txt, False))
                    continue

                narr_clean = re.sub(r"^[,;:\s]+", "", tok_clean).strip()
                if not narr_clean or not RE_ALPHANUM.search(narr_clean):
                    continue

                # Extract inline single-quoted thoughts/memories embedded inside mixed narration tokens
                sq_matches = [
                    m for m in RE_INLINE_SINGLE_THOUGHT.finditer(narr_clean)
                    if _is_inline_single_quote_thought(m.group(1).strip(), narr_clean[:m.start()], narr_clean[m.end():])
                ]
                if sq_matches:
                    sub_cursor = 0
                    for sqm in sq_matches:
                        pre_sq = narr_clean[sub_cursor:sqm.start()].strip()
                        if pre_sq and RE_ALPHANUM.search(pre_sq):
                            cast.note_narration_context(pre_sq)
                            narr_buffer.append((pre_sq, is_first_narr_in_para))
                            is_first_narr_in_para = False
                        _flush_narration_buffer()

                        inner_sq = sqm.group(1).strip()
                        # Attribute memory quote to active female if preceded by "her screams/voice"
                        if re.search(r"\bher\s+(?:screams?|voice|words)\b", pre_sq[-45:], re.I):
                            sq_sp = cast.get_active_female()
                        else:
                            sq_sp = cast.get_mc()
                        sq_affect = analyze_affect_vader_nrc(inner_sq)
                        sq_mood = score_segment_bgm_mood(inner_sq, sq_affect)
                        sq_tier, sq_emo, _ = classify_solfege_pitch_tier(inner_sq, "Dialogue", False, sq_mood, sq_sp, sq_affect)
                        if sq_tier == "conversational_mid":
                            sq_tier = "thoughtful_drawl"
                        sq_disp, sq_tts = build_dual_texts(inner_sq, "Dialogue", sq_tier, target_language=lang_code)
                        if sq_disp:
                            staged_rows.append({
                                "line_id": "0000",
                                "speaker": sq_sp["display_name"],
                                "gender": sq_sp["gender"],
                                "line_type": "Dialogue",
                                "emotion": sq_emo,
                                "age_category": sq_sp["age_category"],
                                "display_text": sq_disp,
                                "tts_text": sq_tts,
                                "text": sq_disp,
                                "voice": sq_sp["voice"],
                                "pitch_tier": sq_tier,
                                "pitch": sq_sp.get("pitch", "+0Hz"),
                                "rate": compute_segment_rate("Dialogue", sq_tier, lang_code),
                                "lung_reset": False,
                                "pause_duration": 0.0,
                                "sfx": detect_literal_sfx(sq_disp, "Dialogue", sq_mood, sq_sp["gender"]),
                                "bgm_mood": sq_mood,
                            })
                            prev_spoken_speaker = sq_sp["display_name"]
                        sub_cursor = sqm.end()

                    post_sq = narr_clean[sub_cursor:].strip()
                    if post_sq and RE_ALPHANUM.search(post_sq):
                        cast.note_narration_context(post_sq)
                        narr_buffer.append((post_sq, False))
                    continue

                # Separate unquoted 1st-person internal thoughts glued after 3rd-person narration sentences
                if not re.search(r"(?:^|\.\s+)(?:I|My)\s+[a-z]", raw_text[:1500]):
                    pivot_m = RE_UNQUOTED_1P_THOUGHT_PIVOT.search(narr_clean)
                    if pivot_m:
                        pre_narr = narr_clean[:pivot_m.start()].strip()
                        thought_tail = narr_clean[pivot_m.end():].strip()
                        if pre_narr and RE_ALPHANUM.search(pre_narr):
                            cast.note_narration_context(pre_narr)
                            narr_buffer.append((pre_narr, is_first_narr_in_para))
                            is_first_narr_in_para = False
                        _flush_narration_buffer()

                        if thought_tail and RE_ALPHANUM.search(thought_tail):
                            thinker = cast._extract_pre_speaker(pre_narr or prev_para_raw, f"{pre_narr} {thought_tail}") or cast.get_mc()
                            th_affect = analyze_affect_vader_nrc(thought_tail)
                            th_mood = score_segment_bgm_mood(thought_tail, th_affect)
                            th_tier, th_emo, _ = classify_solfege_pitch_tier(thought_tail, "Dialogue", False, th_mood, thinker, th_affect)
                            if th_tier == "conversational_mid":
                                th_tier = "thoughtful_drawl"
                            th_disp, th_tts = build_dual_texts(thought_tail, "Dialogue", th_tier, target_language=lang_code)
                            if th_disp:
                                staged_rows.append({
                                    "line_id": "0000",
                                    "speaker": thinker["display_name"],
                                    "gender": thinker["gender"],
                                    "line_type": "Dialogue",
                                    "emotion": th_emo,
                                    "age_category": thinker["age_category"],
                                    "display_text": th_disp,
                                    "tts_text": th_tts,
                                    "text": th_disp,
                                    "voice": thinker["voice"],
                                    "pitch_tier": th_tier,
                                    "pitch": thinker.get("pitch", "+0Hz"),
                                    "rate": compute_segment_rate("Dialogue", th_tier, lang_code),
                                    "lung_reset": False,
                                    "pause_duration": 0.0,
                                    "sfx": detect_literal_sfx(th_disp, "Dialogue", th_mood, thinker["gender"]),
                                    "bgm_mood": th_mood,
                                })
                                prev_spoken_speaker = thinker["display_name"]
                        continue

                cast.note_narration_context(narr_clean)
                narr_buffer.append((narr_clean, is_first_narr_in_para))
                is_first_narr_in_para = False
                curr_len = sum(len(x[0]) for x in narr_buffer)
                if curr_len >= max_narr_merge:
                    _flush_narration_buffer()

    _flush_narration_buffer()

    enforce_bgm_governing_rules(staged_rows)

    is_culinary_story = bool(
        re.search(r"\b(?:cuisine|dish|dishes|cooking|kitchen|chef|recipe|food|soup|stew|banquet)\b", raw_text[:4000], re.I)
        or re.search(r"(रसोई|पकवान|खाना|सूप|दलिया|चूल्हा|व्यंजन)", raw_text[:4000])
    )

    for idx, row in enumerate(staged_rows, 1):
        row["line_id"] = f"{idx:04d}"
        sfx_cur = row.get("sfx", "")

        # Block combat weapon/injury SFX in non-combat/culinary stories & enforce gender match (WI-07, WI-124, WI-137)
        if sfx_cur in ("blade", "slash", "pain") and (
            is_culinary_story or (row.get("bgm_mood") not in ("combat", "tension", "dread") and row.get("line_type") != "System")
        ):
            sfx_cur = ""
        if sfx_cur == "short_breath_male" and row.get("gender") == "Female":
            sfx_cur = "short_breath_female"
        elif sfx_cur == "short_breath_female" and row.get("gender") == "Male":
            sfx_cur = "short_breath_male"
        if sfx_cur in ("short_breath_male", "short_breath_female") and row.get("bgm_mood") == "no_mood":
            sfx_cur = ""

        if sfx_cur:
            recent_sfx = [r["sfx"] for r in staged_rows[max(0, idx - 4): idx - 1] if r.get("sfx")]
            if sfx_cur in recent_sfx:
                sfx_cur = ""
        row["sfx"] = sfx_cur

        # Chapter finale dramatic pacing cushion on final spoken line (WI-50)
        if idx == len(staged_rows) and row.get("display_text"):
            if lang_code == "hi" and row.get("pitch_tier") in ("narrator_anchor", "conversational_mid"):
                row["pitch_tier"] = "subdued_mournful"
                row["rate"] = "-4%"

    return staged_rows