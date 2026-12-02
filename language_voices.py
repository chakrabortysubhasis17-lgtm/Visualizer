"""
language_voices.py - Standalone Multi-Language Voice & Prosody Profiles
Keeps audio_constants.py completely untouched.
"""

from typing import Any, Dict, Optional

# ---------------------------------------------------------------------------
# INDIAN LANGUAGES VOICE & PROSODY CONFIGURATION
# ---------------------------------------------------------------------------
HINDI_NARRATOR_VOICE = "hi-IN-MadhurNeural"
HINDI_SYSTEM_VOICE = "hi-IN-SwaraNeural"

HINDI_MALE_VOICES = [
    "hi-IN-MadhurNeural",
    "en-IN-PrabhatNeural",
]

HINDI_FEMALE_VOICES = [
    "hi-IN-SwaraNeural",
    "mr-IN-AarohiNeural",
    "en-IN-NeerjaNeural",
]

HINDI_PITCH_PROFILES: Dict[str, Dict[str, str]] = {
    # Hindi Male Voices
    "hi-IN-MadhurNeural": {
        "abyssal_floor": "-4.8Hz", "grave_somber": "-4.0Hz", "grim_rumble": "-3.4Hz",
        "menacing_growl": "-2.8Hz", "subdued_mournful": "-2.4Hz", "intimate_whisper": "-2.2Hz",
        "authoritative_low": "-3.0Hz", "narrator_anchor": "-1.2Hz", "thoughtful_drawl": "-1.8Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.8Hz", "neutral_statement": "-1.0Hz",
        "buoyant_lift": "+2.5Hz", "inquisitive_tilt": "+3.0Hz", "lung_reset_entry": "+1.8Hz",
        "tense_strained": "+2.4Hz", "urgent_command": "+3.2Hz", "alarmed_spike": "+3.8Hz",
        "defiant_shout": "+4.2Hz", "frantic_screech": "+4.6Hz", "hysterical_peak": "+5.0Hz",
    },
    "hi-IN-AaravNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.8Hz", "grim_rumble": "-2.2Hz",
        "menacing_growl": "-1.8Hz", "subdued_mournful": "-1.4Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-1.0Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.0Hz", "inquisitive_tilt": "+2.2Hz", "lung_reset_entry": "+0.8Hz",
        "tense_strained": "+1.8Hz", "urgent_command": "+2.5Hz", "alarmed_spike": "+3.0Hz",
        "defiant_shout": "+3.5Hz", "frantic_screech": "+3.8Hz", "hysterical_peak": "+4.0Hz",
    },

    # Bengali Male Voice
    "bn-IN-BashkarNeural": {
        "abyssal_floor": "-3.5Hz", "grave_somber": "-3.0Hz", "grim_rumble": "-2.5Hz",
        "menacing_growl": "-2.0Hz", "subdued_mournful": "-1.5Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-1.2Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.8Hz",
        "tense_strained": "+1.8Hz", "urgent_command": "+2.5Hz", "alarmed_spike": "+3.0Hz",
        "defiant_shout": "+3.4Hz", "frantic_screech": "+3.8Hz", "hysterical_peak": "+4.0Hz",
    },

    # English (India) Male Voice
    "en-IN-PrabhatNeural": {
        "abyssal_floor": "-3.8Hz", "grave_somber": "-3.2Hz", "grim_rumble": "-2.6Hz",
        "menacing_growl": "-2.2Hz", "subdued_mournful": "-1.6Hz", "intimate_whisper": "-1.2Hz",
        "authoritative_low": "-1.4Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.6Hz", "inquisitive_tilt": "+1.9Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.6Hz", "urgent_command": "+2.3Hz", "alarmed_spike": "+2.8Hz",
        "defiant_shout": "+3.2Hz", "frantic_screech": "+3.5Hz", "hysterical_peak": "+3.8Hz",
    },

    # Gujarati Male Voice
    "gu-IN-NiranjanNeural": {
        "abyssal_floor": "-3.6Hz", "grave_somber": "-3.0Hz", "grim_rumble": "-2.5Hz",
        "menacing_growl": "-2.0Hz", "subdued_mournful": "-1.5Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-1.2Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.8Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.6Hz", "inquisitive_tilt": "+1.8Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.2Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.6Hz",
    },

    # Kannada Male Voice
    "kn-IN-GaganNeural": {
        "abyssal_floor": "-4.2Hz", "grave_somber": "-3.6Hz", "grim_rumble": "-3.0Hz",
        "menacing_growl": "-2.5Hz", "subdued_mournful": "-2.0Hz", "intimate_whisper": "-1.4Hz",
        "authoritative_low": "-1.6Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.8Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.8Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.5Hz", "inquisitive_tilt": "+1.8Hz", "lung_reset_entry": "+0.5Hz",
        "tense_strained": "+1.4Hz", "urgent_command": "+2.0Hz", "alarmed_spike": "+2.5Hz",
        "defiant_shout": "+2.8Hz", "frantic_screech": "+3.2Hz", "hysterical_peak": "+3.5Hz",
    },

    # Tamil Male Voice
    "ta-IN-ValluvarNeural": {
        "abyssal_floor": "-4.0Hz", "grave_somber": "-3.4Hz", "grim_rumble": "-2.8Hz",
        "menacing_growl": "-2.4Hz", "subdued_mournful": "-1.8Hz", "intimate_whisper": "-1.4Hz",
        "authoritative_low": "-1.5Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.7Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.8Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.6Hz", "inquisitive_tilt": "+1.8Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.2Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.6Hz",
    },

    # Telugu Male Voice
    "te-IN-MohanNeural": {
        "abyssal_floor": "-3.8Hz", "grave_somber": "-3.2Hz", "grim_rumble": "-2.6Hz",
        "menacing_growl": "-2.2Hz", "subdued_mournful": "-1.6Hz", "intimate_whisper": "-1.2Hz",
        "authoritative_low": "-1.4Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.7Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.6Hz", "urgent_command": "+2.3Hz", "alarmed_spike": "+2.8Hz",
        "defiant_shout": "+3.2Hz", "frantic_screech": "+3.5Hz", "hysterical_peak": "+3.8Hz",
    },

    # Hindi Female Voice
    "hi-IN-SwaraNeural": {
        "abyssal_floor": "-3.8Hz", "grave_somber": "-3.0Hz", "grim_rumble": "-2.4Hz",
        "menacing_growl": "-1.8Hz", "subdued_mournful": "-1.5Hz", "intimate_whisper": "-1.4Hz",
        "authoritative_low": "-1.2Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.8Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.4Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.6Hz", "inquisitive_tilt": "+2.8Hz", "lung_reset_entry": "+1.2Hz",
        "tense_strained": "+2.2Hz", "urgent_command": "+3.0Hz", "alarmed_spike": "+3.6Hz",
        "defiant_shout": "+4.0Hz", "frantic_screech": "+4.4Hz", "hysterical_peak": "+4.8Hz",
    },

    # Bengali Female Voice
    "bn-IN-TanishaaNeural": {
        "abyssal_floor": "-3.5Hz", "grave_somber": "-2.8Hz", "grim_rumble": "-2.2Hz",
        "menacing_growl": "-1.8Hz", "subdued_mournful": "-1.4Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-1.0Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.8Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.4Hz", "urgent_command": "+2.0Hz", "alarmed_spike": "+2.5Hz",
        "defiant_shout": "+2.8Hz", "frantic_screech": "+3.2Hz", "hysterical_peak": "+3.5Hz",
    },

    # English (India) Female Voices
    "en-IN-NeerjaNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.9Hz", "inquisitive_tilt": "+2.1Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.6Hz",
    },
    "en-IN-NeerjaExpressiveNeural": {
        "abyssal_floor": "-3.0Hz", "grave_somber": "-2.4Hz", "grim_rumble": "-1.8Hz",
        "menacing_growl": "-1.4Hz", "subdued_mournful": "-1.0Hz", "intimate_whisper": "-0.8Hz",
        "authoritative_low": "-0.6Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.4Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.1Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+2.1Hz", "inquisitive_tilt": "+2.3Hz", "lung_reset_entry": "+0.8Hz",
        "tense_strained": "+1.7Hz", "urgent_command": "+2.3Hz", "alarmed_spike": "+2.9Hz",
        "defiant_shout": "+3.3Hz", "frantic_screech": "+3.6Hz", "hysterical_peak": "+3.9Hz",
    },

    # Gujarati Female Voice
    "gu-IN-DhwaniNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.9Hz", "inquisitive_tilt": "+2.1Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.6Hz",
    },

    # Kannada Female Voice
    "kn-IN-SapnaNeural": {
        "abyssal_floor": "-3.4Hz", "grave_somber": "-2.8Hz", "grim_rumble": "-2.2Hz",
        "menacing_growl": "-1.7Hz", "subdued_mournful": "-1.3Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-0.9Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.0Hz", "alarmed_spike": "+2.5Hz",
        "defiant_shout": "+2.9Hz", "frantic_screech": "+3.3Hz", "hysterical_peak": "+3.5Hz",
    },

    # Marathi Female Voice
    "mr-IN-AarohiNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.9Hz", "inquisitive_tilt": "+2.1Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.6Hz", "urgent_command": "+2.2Hz", "alarmed_spike": "+2.7Hz",
        "defiant_shout": "+3.1Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.7Hz",
    },

    # Tamil Female Voice
    "ta-IN-PallaviNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.9Hz", "inquisitive_tilt": "+2.1Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.6Hz",
    },

    # Telugu Female Voice
    "te-IN-ShrutiNeural": {
        "abyssal_floor": "-3.3Hz", "grave_somber": "-2.7Hz", "grim_rumble": "-2.1Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.3Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-0.9Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.3Hz", "hysterical_peak": "+3.6Hz",
    },

    # Multilingual Male Voices (Hindi Devanagari-capable)
    "en-US-AndrewMultilingualNeural": {
        "abyssal_floor": "-3.8Hz", "grave_somber": "-3.2Hz", "grim_rumble": "-2.6Hz",
        "menacing_growl": "-2.2Hz", "subdued_mournful": "-1.6Hz", "intimate_whisper": "-1.2Hz",
        "authoritative_low": "-1.4Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.6Hz", "inquisitive_tilt": "+1.9Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.6Hz", "urgent_command": "+2.3Hz", "alarmed_spike": "+2.8Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },
    "en-US-BrianMultilingualNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.8Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.4Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.6Hz", "urgent_command": "+2.2Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },
    "en-US-RemyMultilingualNeural": {
        "abyssal_floor": "-3.5Hz", "grave_somber": "-2.8Hz", "grim_rumble": "-2.2Hz",
        "menacing_growl": "-1.8Hz", "subdued_mournful": "-1.4Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-1.0Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.7Hz", "inquisitive_tilt": "+1.9Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.5Hz",
        "defiant_shout": "+2.9Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },

    # Multilingual Female Voices (Hindi Devanagari-capable)
    "en-US-AvaMultilingualNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },
    "en-US-EmmaMultilingualNeural": {
        "abyssal_floor": "-3.4Hz", "grave_somber": "-2.8Hz", "grim_rumble": "-2.2Hz",
        "menacing_growl": "-1.7Hz", "subdued_mournful": "-1.3Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-0.9Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.6Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.7Hz", "inquisitive_tilt": "+1.9Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.0Hz", "alarmed_spike": "+2.5Hz",
        "defiant_shout": "+2.9Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },
    "en-US-VivienneMultilingualNeural": {
        "abyssal_floor": "-3.0Hz", "grave_somber": "-2.5Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.5Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+1.0Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.9Hz", "inquisitive_tilt": "+2.1Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.6Hz", "urgent_command": "+2.2Hz", "alarmed_spike": "+2.7Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },
    "en-US-SeraphinaMultilingualNeural": {
        "abyssal_floor": "-3.2Hz", "grave_somber": "-2.6Hz", "grim_rumble": "-2.0Hz",
        "menacing_growl": "-1.6Hz", "subdued_mournful": "-1.2Hz", "intimate_whisper": "-0.9Hz",
        "authoritative_low": "-0.8Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.9Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.7Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.1Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.0Hz", "hysterical_peak": "+3.0Hz",
    },

    # Generalized Fallback
    "default": {
        "abyssal_floor": "-3.5Hz", "grave_somber": "-3.0Hz", "grim_rumble": "-2.5Hz",
        "menacing_growl": "-2.0Hz", "subdued_mournful": "-1.5Hz", "intimate_whisper": "-1.0Hz",
        "authoritative_low": "-1.2Hz", "narrator_anchor": "+0.0Hz", "thoughtful_drawl": "-0.5Hz",
        "conversational_mid": "+0.0Hz", "engaged_alert": "+0.8Hz", "neutral_statement": "+0.0Hz",
        "buoyant_lift": "+1.8Hz", "inquisitive_tilt": "+2.0Hz", "lung_reset_entry": "+0.6Hz",
        "tense_strained": "+1.5Hz", "urgent_command": "+2.2Hz", "alarmed_spike": "+2.6Hz",
        "defiant_shout": "+3.0Hz", "frantic_screech": "+3.4Hz", "hysterical_peak": "+3.6Hz",
    },
}

# ---------------------------------------------------------------------------
# BGM MOOD PITCH & RATE DELTAS (0.0 / 0 on no_mood; situational shifts in active moods)
# ---------------------------------------------------------------------------
HINDI_MOOD_PITCH_DELTAS: Dict[str, Dict[str, float]] = {
    "hi-IN-MadhurNeural": {
        "combat": 1.2, "triumph": 0.9, "playful": 0.7, "tension": 0.6, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.8, "sorrow": -1.2, "dread": -1.6,
    },
    "hi-IN-AaravNeural": {
        "combat": 1.5, "triumph": 1.2, "playful": 1.0, "tension": 0.8, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.0, "dread": -1.4,
    },
    "bn-IN-BashkarNeural": {
        "combat": 1.5, "triumph": 1.2, "playful": 1.0, "tension": 0.8, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.0, "dread": -1.4,
    },
    "en-IN-PrabhatNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.1, "dread": -1.5,
    },
    "gu-IN-NiranjanNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.1, "dread": -1.5,
    },
    "kn-IN-GaganNeural": {
        "combat": 1.2, "triumph": 0.9, "playful": 0.7, "tension": 0.6, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.6, "intrigue": -0.8, "sorrow": -1.2, "dread": -1.6,
    },
    "ta-IN-ValluvarNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.6,
    },
    "te-IN-MohanNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.3, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.1, "dread": -1.5,
    },
    "hi-IN-SwaraNeural": {
        "combat": 1.4, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": 0.0, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "bn-IN-TanishaaNeural": {
        "combat": 1.2, "triumph": 0.9, "playful": 0.8, "tension": 0.6, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.6, "intrigue": -0.8, "sorrow": -1.3, "dread": -1.7,
    },
    "en-IN-NeerjaNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.1, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "en-IN-NeerjaExpressiveNeural": {
        "combat": 1.5, "triumph": 1.1, "playful": 1.0, "tension": 0.8, "no_mood": 0.0,
        "wonder": 0.0, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "gu-IN-DhwaniNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.1, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "kn-IN-SapnaNeural": {
        "combat": 1.3, "triumph": 0.9, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.6,
    },
    "mr-IN-AarohiNeural": {
        "combat": 1.4, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": 0.0, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "ta-IN-PallaviNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.9, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.1, "warmth": -0.4, "intrigue": -0.6, "sorrow": -1.1, "dread": -1.5,
    },
    "te-IN-ShrutiNeural": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.6,
    },
    "default": {
        "combat": 1.3, "triumph": 1.0, "playful": 0.8, "tension": 0.7, "no_mood": 0.0,
        "wonder": -0.2, "warmth": -0.5, "intrigue": -0.7, "sorrow": -1.2, "dread": -1.5,
    },
}

# Clamped strictly to [-5%, +5%] with 0% on no_mood
HINDI_MOOD_RATE_DELTAS: Dict[str, Dict[str, int]] = {
    "hi-IN-MadhurNeural": {
        "combat": 7, "triumph": 5, "playful": 4, "tension": 3, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -3, "sorrow": -6, "dread": -7,
    },
    "hi-IN-AaravNeural": {
        "combat": 5, "triumph": 4, "playful": 3, "tension": 3, "no_mood": 0,
        "intrigue": -1, "warmth": -1, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "bn-IN-BashkarNeural": {
        "combat": 5, "triumph": 4, "playful": 3, "tension": 3, "no_mood": 0,
        "intrigue": -1, "warmth": -1, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "en-IN-PrabhatNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "gu-IN-NiranjanNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "kn-IN-GaganNeural": {
        "combat": 3, "triumph": 2, "playful": 2, "tension": 1, "no_mood": 0,
        "intrigue": -2, "warmth": -2, "wonder": -3, "sorrow": -4, "dread": -5,
    },
    "ta-IN-ValluvarNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "te-IN-MohanNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "hi-IN-SwaraNeural": {
        "combat": 6, "triumph": 4, "playful": 4, "tension": 2, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -3, "sorrow": -5, "dread": -6,
    },
    "bn-IN-TanishaaNeural": {
        "combat": 4, "triumph": 3, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -2, "warmth": -3, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "en-IN-NeerjaNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "en-IN-NeerjaExpressiveNeural": {
        "combat": 5, "triumph": 4, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "gu-IN-DhwaniNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "kn-IN-SapnaNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 1, "no_mood": 0,
        "intrigue": -2, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "mr-IN-AarohiNeural": {
        "combat": 4, "triumph": 3, "playful": 3, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "ta-IN-PallaviNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -3, "dread": -4,
    },
    "te-IN-ShrutiNeural": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
    "default": {
        "combat": 4, "triumph": 3, "playful": 2, "tension": 2, "no_mood": 0,
        "intrigue": -1, "warmth": -2, "wonder": -2, "sorrow": -4, "dread": -5,
    },
}

# ---------------------------------------------------------------------------
# MASTER LANGUAGE REGISTRY (English US untouched; all Indian languages share Indian voices)
# ---------------------------------------------------------------------------
LANGUAGE_PROFILES: Dict[str, Dict[str, Any]] = {
    "en": {
        "lang_code": "en",
        "lang_name": "English",
        "narrator_voice": "en-US-ChristopherNeural",
        "system_voice": "en-US-AriaNeural",
        "male_voices": [
            "en-US-AndrewMultilingualNeural",
            "en-US-GuyNeural",
            "en-US-BrianMultilingualNeural",
            "en-US-EricNeural",
            "en-US-SteffanNeural",
            "en-US-RogerNeural",
            "en-US-AndrewNeural",
            "en-US-BrianNeural",
        ],
        "female_voices": [
            "en-US-AvaMultilingualNeural",
            "en-US-JennyNeural",
            "en-US-EmmaMultilingualNeural",
            "en-US-AriaNeural",
            "en-US-MichelleNeural",
            "en-US-AvaNeural",
            "en-US-EmmaNeural",
        ],
        "pitch_profiles": {},
        "mood_pitch_deltas": {},
        "mood_rate_deltas": {},
    },
    "hi": {
        "lang_code": "hi",
        "lang_name": "Hindi",
        "narrator_voice": HINDI_NARRATOR_VOICE,
        "system_voice": HINDI_SYSTEM_VOICE,
        "male_voices": HINDI_MALE_VOICES,
        "female_voices": HINDI_FEMALE_VOICES,
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
    "bn": {
        "lang_code": "bn",
        "lang_name": "Bengali",
        "narrator_voice": "bn-IN-BashkarNeural",
        "system_voice": "bn-IN-TanishaaNeural",
        "male_voices": ["bn-IN-BashkarNeural", "bn-BD-PradeepNeural", "en-IN-PrabhatNeural"],
        "female_voices": ["bn-IN-TanishaaNeural", "bn-BD-NabanitaNeural", "en-IN-NeerjaNeural", "en-IN-NeerjaExpressiveNeural"],
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
    "gu": {
        "lang_code": "gu",
        "lang_name": "Gujarati",
        "narrator_voice": "gu-IN-NiranjanNeural",
        "system_voice": "gu-IN-DhwaniNeural",
        "male_voices": HINDI_MALE_VOICES,
        "female_voices": HINDI_FEMALE_VOICES,
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
    "kn": {
        "lang_code": "kn",
        "lang_name": "Kannada",
        "narrator_voice": "kn-IN-GaganNeural",
        "system_voice": "kn-IN-SapnaNeural",
        "male_voices": HINDI_MALE_VOICES,
        "female_voices": HINDI_FEMALE_VOICES,
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
    "mr": {
        "lang_code": "mr",
        "lang_name": "Marathi",
        "narrator_voice": HINDI_NARRATOR_VOICE,
        "system_voice": "mr-IN-AarohiNeural",
        "male_voices": HINDI_MALE_VOICES,
        "female_voices": HINDI_FEMALE_VOICES,
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
    "ta": {
        "lang_code": "ta",
        "lang_name": "Tamil",
        "narrator_voice": "ta-IN-ValluvarNeural",
        "system_voice": "ta-IN-PallaviNeural",
        "male_voices": HINDI_MALE_VOICES,
        "female_voices": HINDI_FEMALE_VOICES,
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
    "te": {
        "lang_code": "te",
        "lang_name": "Telugu",
        "narrator_voice": "te-IN-MohanNeural",
        "system_voice": "te-IN-ShrutiNeural",
        "male_voices": HINDI_MALE_VOICES,
        "female_voices": HINDI_FEMALE_VOICES,
        "pitch_profiles": HINDI_PITCH_PROFILES,
        "mood_pitch_deltas": HINDI_MOOD_PITCH_DELTAS,
        "mood_rate_deltas": HINDI_MOOD_RATE_DELTAS,
    },
}


def normalize_lang_code(lang: Optional[str]) -> str:
    if not lang or not isinstance(lang, str):
        return "en"
    clean = lang.strip().lower().replace("_", "-")
    return clean.split("-")[0] if clean else "en"


def get_language_profile(
    lang: Optional[str] = "en",
    narrator_voice: Optional[str] = None,
    system_voice: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolves narrator, system, and actor voice variables for the requested language."""
    code = normalize_lang_code(lang)
    if code == "bn":
        try:
            from language_voices_bn import get_bengali_language_profile
            return get_bengali_language_profile(narrator_voice=narrator_voice, system_voice=system_voice)
        except Exception:
            pass
    profile = dict(LANGUAGE_PROFILES.get(code, LANGUAGE_PROFILES["en"]))

    if narrator_voice and str(narrator_voice).strip():
        nv = str(narrator_voice).strip()
        if code == "en" or not nv.lower().startswith("en-us-"):
            profile["narrator_voice"] = nv

    if system_voice and str(system_voice).strip():
        sv = str(system_voice).strip()
        if code == "en" or not sv.lower().startswith("en-us-"):
            profile["system_voice"] = sv

    profile["lang_code"] = code
    return profile