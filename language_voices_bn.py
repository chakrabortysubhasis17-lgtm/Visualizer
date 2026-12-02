"""
language_voices_bn.py - Standalone Bengali (bn-IN & bn-BD) Voice & Prosody Profiles
Modeled after language_voices.py for native Bengali audiobook & audio drama synthesis.
"""

from typing import Any, Dict, Optional

# ---------------------------------------------------------------------------
# BENGALI VOICE & PROSODY CONFIGURATION
# ---------------------------------------------------------------------------
BENGALI_NARRATOR_VOICE = "bn-IN-BashkarNeural"
BENGALI_SYSTEM_VOICE = "bn-IN-TanishaaNeural"

BENGALI_MALE_VOICES = [
    "bn-IN-BashkarNeural",
    "bn-BD-PradeepNeural",
    "en-IN-PrabhatNeural",
]

BENGALI_FEMALE_VOICES = [
    "bn-IN-TanishaaNeural",
    "bn-BD-NabanitaNeural",
    "en-IN-NeerjaNeural",
    "en-IN-NeerjaExpressiveNeural",
]

BENGALI_PITCH_PROFILES: Dict[str, Dict[str, str]] = {
    # Bengali (India) Male Voice — Primary Narrator & Male Lead
    "bn-IN-BashkarNeural": {
        "abyssal_floor": "-4.8Hz", "grave_somber": "-4.0Hz", "grim_rumble": "-3.4Hz",
        "menacing_growl": "-2.8Hz", "subdued_mournful": "-2.4Hz", "intimate_whisper": "-2.2Hz",
        "authoritative_low": "-3.0Hz", "narrator_anchor": "-1.2Hz", "thoughtful_drawl": "-1.8Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.8Hz", "neutral_statement": "-1.0Hz",
        "buoyant_lift": "+2.5Hz", "inquisitive_tilt": "+3.0Hz", "lung_reset_entry": "+1.8Hz",
        "tense_strained": "+2.4Hz", "urgent_command": "+3.2Hz", "alarmed_spike": "+3.8Hz",
        "defiant_shout": "+4.2Hz", "frantic_screech": "+4.6Hz", "hysterical_peak": "+5.0Hz",
    },

    # Bengali (Bangladesh) Male Voice — Secondary Native Bengali Male Lead / Rival
    "bn-BD-PradeepNeural": {
        "abyssal_floor": "-4.5Hz", "grave_somber": "-3.8Hz", "grim_rumble": "-3.2Hz",
        "menacing_growl": "-2.6Hz", "subdued_mournful": "-2.2Hz", "intimate_whisper": "-2.0Hz",
        "authoritative_low": "-2.8Hz", "narrator_anchor": "-1.0Hz", "thoughtful_drawl": "-1.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.8Hz", "neutral_statement": "-0.8Hz",
        "buoyant_lift": "+2.4Hz", "inquisitive_tilt": "+2.8Hz", "lung_reset_entry": "+1.6Hz",
        "tense_strained": "+2.2Hz", "urgent_command": "+3.0Hz", "alarmed_spike": "+3.6Hz",
        "defiant_shout": "+4.0Hz", "frantic_screech": "+4.4Hz", "hysterical_peak": "+4.8Hz",
    },

    # Bengali (India) Female Voice — Primary Female Lead & System
    "bn-IN-TanishaaNeural": {
        "abyssal_floor": "-3.8Hz", "grave_somber": "-3.0Hz", "grim_rumble": "-2.4Hz",
        "menacing_growl": "-1.8Hz", "subdued_mournful": "-1.5Hz", "intimate_whisper": "-1.4Hz",
        "authoritative_low": "-1.2Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.8Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.4Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.6Hz", "inquisitive_tilt": "+2.8Hz", "lung_reset_entry": "+1.2Hz",
        "tense_strained": "+2.2Hz", "urgent_command": "+3.0Hz", "alarmed_spike": "+3.6Hz",
        "defiant_shout": "+4.0Hz", "frantic_screech": "+4.4Hz", "hysterical_peak": "+4.8Hz",
    },

    # Bengali (Bangladesh) Female Voice — Secondary Native Bengali Female Lead
    "bn-BD-NabanitaNeural": {
        "abyssal_floor": "-3.6Hz", "grave_somber": "-2.9Hz", "grim_rumble": "-2.3Hz",
        "menacing_growl": "-1.7Hz", "subdued_mournful": "-1.4Hz", "intimate_whisper": "-1.3Hz",
        "authoritative_low": "-1.1Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.7Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.4Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.5Hz", "inquisitive_tilt": "+2.7Hz", "lung_reset_entry": "+1.1Hz",
        "tense_strained": "+2.1Hz", "urgent_command": "+2.9Hz", "alarmed_spike": "+3.5Hz",
        "defiant_shout": "+3.9Hz", "frantic_screech": "+4.3Hz", "hysterical_peak": "+4.7Hz",
    },

    # Secondary Indian Male Voice (Supporting Male Cast)
    "en-IN-PrabhatNeural": {
        "abyssal_floor": "-4.2Hz", "grave_somber": "-3.5Hz", "grim_rumble": "-2.8Hz",
        "menacing_growl": "-2.4Hz", "subdued_mournful": "-1.8Hz", "intimate_whisper": "-1.4Hz",
        "authoritative_low": "-1.6Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.8Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.2Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.0Hz", "inquisitive_tilt": "+2.4Hz", "lung_reset_entry": "+1.0Hz",
        "tense_strained": "+2.0Hz", "urgent_command": "+2.8Hz", "alarmed_spike": "+3.4Hz",
        "defiant_shout": "+3.8Hz", "frantic_screech": "+4.2Hz", "hysterical_peak": "+4.5Hz",
    },

    # Secondary Indian Female Voices (Supporting Female Cast)
    "en-IN-NeerjaNeural": {
        "abyssal_floor": "-3.4Hz", "grave_somber": "-2.8Hz", "grim_rumble": "-2.2Hz",
        "menacing_growl": "-1.7Hz", "subdued_mournful": "-1.4Hz", "intimate_whisper": "-1.1Hz",
        "authoritative_low": "-1.0Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.2Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.2Hz", "inquisitive_tilt": "+2.4Hz", "lung_reset_entry": "+0.9Hz",
        "tense_strained": "+1.8Hz", "urgent_command": "+2.5Hz", "alarmed_spike": "+3.0Hz",
        "defiant_shout": "+3.5Hz", "frantic_screech": "+3.8Hz", "hysterical_peak": "+4.2Hz",
    },
    "en-IN-NeerjaExpressiveNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.5Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.3Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.4Hz", "inquisitive_tilt": "+2.6Hz", "lung_reset_entry": "+1.0Hz",
        "tense_strained": "+2.0Hz", "urgent_command": "+2.7Hz", "alarmed_spike": "+3.3Hz",
        "defiant_shout": "+3.8Hz", "frantic_screech": "+4.1Hz", "hysterical_peak": "+4.5Hz",
    },

    # Generalized Fallback
    "default": {
        "abyssal_floor": "-3.8Hz", "grave_somber": "-3.2Hz", "grim_rumble": "-2.6Hz",
        "menacing_growl": "-2.0Hz", "subdued_mournful": "-1.6Hz", "intimate_whisper": "-1.2Hz",
        "authoritative_low": "-1.4Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.0Hz", "inquisitive_tilt": "+2.2Hz", "lung_reset_entry": "+0.8Hz",
        "tense_strained": "+1.8Hz", "urgent_command": "+2.5Hz", "alarmed_spike": "+3.0Hz",
        "defiant_shout": "+3.4Hz", "frantic_screech": "+3.8Hz", "hysterical_peak": "+4.0Hz",
    },
}

# ---------------------------------------------------------------------------
# BGM MOOD PITCH & RATE DELTAS (0.0 / 0 on no_mood; situational shifts in active moods)
# ---------------------------------------------------------------------------
BENGALI_MOOD_PITCH_DELTAS: Dict[str, Dict[str, float]] = {
    "bn-IN-BashkarNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.8, "sorrow": -1.2, "dread": -1.6,
    },
    "bn-BD-PradeepNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.8, "sorrow": -1.2, "dread": -1.6,
    },
    "bn-IN-TanishaaNeural": {
        "combat": 1.4, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.1, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.6,
    },
    "bn-BD-NabanitaNeural": {
        "combat": 1.4, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.1, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.6,
    },
    "en-IN-PrabhatNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.1, "dread": -1.5,
    },
    "en-IN-NeerjaNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.1, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "en-IN-NeerjaExpressiveNeural": {
        "combat": 1.5, "triumph": 1.1, "playful": 1.0, "tension": 0.8, "no_mood": 0.0,
        "wonder": 0.0, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "default": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.5,
    },
}

BENGALI_MOOD_RATE_DELTAS: Dict[str, Dict[str, int]] = {
    "bn-IN-BashkarNeural": {
        "combat": 7, "triumph": 5, "playful": 4, "tension": 3, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -3, "sorrow": -6, "dread": -7,
    },
    "bn-BD-PradeepNeural": {
        "combat": 6, "triumph": 5, "playful": 4, "tension": 3, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -3, "sorrow": -6, "dread": -7,
    },
    "bn-IN-TanishaaNeural": {
        "combat": 6, "triumph": 4, "playful": 4, "tension": 2, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -3, "sorrow": -5, "dread": -6,
    },
    "bn-BD-NabanitaNeural": {
        "combat": 6, "triumph": 4, "playful": 4, "tension": 2, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -3, "sorrow": -5, "dread": -6,
    },
    "en-IN-PrabhatNeural": {
        "combat": 5, "triumph": 4, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "en-IN-NeerjaNeural": {
        "combat": 5, "triumph": 3, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "en-IN-NeerjaExpressiveNeural": {
        "combat": 5, "triumph": 4, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "default": {
        "combat": 5, "triumph": 4, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
}

BENGALI_LANGUAGE_PROFILE: Dict[str, Any] = {
    "lang_code": "bn",
    "lang_name": "Bengali",
    "narrator_voice": BENGALI_NARRATOR_VOICE,
    "system_voice": BENGALI_SYSTEM_VOICE,
    "male_voices": BENGALI_MALE_VOICES,
    "female_voices": BENGALI_FEMALE_VOICES,
    "pitch_profiles": BENGALI_PITCH_PROFILES,
    "mood_pitch_deltas": BENGALI_MOOD_PITCH_DELTAS,
    "mood_rate_deltas": BENGALI_MOOD_RATE_DELTAS,
}


def get_bengali_language_profile(
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolves narrator, system, and actor voice variables for Bengali (bn-IN & bn-BD)."""
    profile = dict(BENGALI_LANGUAGE_PROFILE)

    if narrator_voice and str(narrator_voice).strip():
        nv = str(narrator_voice).strip()
        if not nv.lower().startswith("en-us-"):
            profile["narrator_voice"] = nv

    if system_voice and str(system_voice).strip():
        sv = str(system_voice).strip()
        if not sv.lower().startswith("en-us-"):
            profile["system_voice"] = sv

    return profile
