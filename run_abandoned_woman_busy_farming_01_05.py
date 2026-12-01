import os
import re
import json
import asyncio
from pipeline_orchestrator import run_audiobook_pipeline

CREDENTIALS_FILE = "api_credentials.json"


def load_credentials(file_path: str = CREDENTIALS_FILE) -> dict:
    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[Warning] Failed to parse '{file_path}': {e}", flush=True)
    return {}


creds = load_credentials()

gemini_key = creds.get("gemini_api_key")
if not gemini_key and creds.get("gemini_api_keys"):
    for k in creds["gemini_api_keys"]:
        if k and not k.startswith("PASTE_") and not k.startswith("YOUR_"):
            gemini_key = k
            break
gemini_key = gemini_key or os.environ.get("GEMINI_API_KEY", "")

cf_id = creds.get("cloudflare_account_id")
cf_token = creds.get("cloudflare_api_token")
if (not cf_id or not cf_token) and creds.get("cloudflare_accounts"):
    for acc in creds["cloudflare_accounts"]:
        if isinstance(acc, dict) and acc.get("account_id") and not acc.get("account_id").startswith("PASTE_"):
            cf_id = cf_id or acc.get("account_id")
            cf_token = cf_token or acc.get("api_token")
            break
cf_id = cf_id or os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
cf_token = cf_token or os.environ.get("CLOUDFLARE_API_TOKEN", "")

WATERMARK_PATTERNS = [
    re.compile(r"Please\s+read\s+the\s+original\s+on\s+WebNovel[^\n]*", re.IGNORECASE),
    re.compile(r"https?://(?:m\.)?webnovel\.com/[^\s\"']+", re.IGNORECASE),
    re.compile(r"Ads\s+by\s+Pubfuture", re.IGNORECASE),
    re.compile(r"Pubfuture\s+Ads", re.IGNORECASE),
    re.compile(r"Read\s+latest\s+Chapters\s+at\s+FreeWebNovel[^\n]*", re.IGNORECASE),
    re.compile(r"Two\s+points\s*~\s*[\s\S]*?(?=\n\n|$)", re.IGNORECASE),
    re.compile(r"1\.\s*The\s+VIP\s+Senior\s+Group\s+is\s+established[^\n]*(?:\n[^\n]+)*", re.IGNORECASE),
    re.compile(r"2\.\s*Asking\s+for\s+monthly\s+tickets[^\n]*", re.IGNORECASE),
]


def purge_corrupt_cache(build_dir: str):
    if not os.path.exists(build_dir):
        return
    removed = 0
    for fname in os.listdir(build_dir):
        if fname.startswith("ch_") and fname.endswith("_staged.json"):
            fpath = os.path.join(build_dir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                rows = data.get("rows", [])
                has_watermark = any(
                    any(
                        pat.search(r.get("display_text") or r.get("tts_text") or r.get("text", ""))
                        for pat in WATERMARK_PATTERNS
                    )
                    for r in rows
                )
                if len(rows) < 8 or has_watermark or any(
                    "Exposition details continue" in (r.get("display_text") or r.get("tts_text") or r.get("text", ""))
                    for r in rows
                ):
                    os.remove(fpath)
                    removed += 1
            except Exception:
                try:
                    os.remove(fpath)
                    removed += 1
                except OSError:
                    pass
    if removed > 0:
        print(f"[Pre-Flight Cleanup] [OK] Purged {removed} stale/watermark cache files.", flush=True)


BUILD_DIR = "build_abandoned_woman_busy_farming_01_05"
purge_corrupt_cache(BUILD_DIR)

CONFIG = {
    "gemini_api_key": gemini_key,
    "cf_account_id": cf_id,
    "cf_api_token": cf_token,

    # Language & Voice Routing
    "target_language": "hi",
    "use_gemini_director": False,
    "generate_video": True,
    "generate_light_video": True,
    "burn_subtitles": True,
    "source_type": "scrape",
    "start_url": "https://freewebnovel.com/novel/abandoned-woman-busy-farming/chapter-1",
    "novel_slug": "abandoned-woman-busy-farming",
    "start_chapter": 1,
    "end_chapter": 5,
    "is_start": True,
    "default_topic": "Abandoned Woman, Busy Farming",
    "cover_prompt": (
        "Historical East Asian pastoral drama widescreen digital illustration in 16:9 aspect ratio, "
        "a determined young woman in traditional rustic clothing standing tall in a sunlit mountain "
        "village courtyard beside a lush green farm field and distant mist-covered peaks, warm golden "
        "hour rim lighting, cinematic concept art style, ultra-detailed, high contrast, no text, "
        "no watermark, no logos"
    ),

    "batch_size": 15,
    "parallel_chapters": 3,
    "global_max_tts": 6,
    "max_narration_merge": 650,
    "force_remaster": False,
    "enable_subtitles": True,

    "strip_patterns": [
        r"Please\s+read\s+the\s+original\s+on\s+WebNovel[^\n]*",
        r"https?://(?:m\.)?webnovel\.com/[^\s\"']+",
        r"Ads\s+by\s+Pubfuture",
        r"Pubfuture\s+Ads",
        r"Read\s+latest\s+Chapters\s+at\s+FreeWebNovel[^\n]*",
        r"Two\s+points\s*~\s*[\s\S]*?(?=\n\n|$)",
        r"1\.\s*The\s+VIP\s+Senior\s+Group\s+is\s+established[^\n]*(?:\n[^\n]+)*",
        r"2\.\s*Asking\s+for\s+monthly\s+tickets[^\n]*",
    ],

    # Catchy Dialogue Opener from Chapter 1 ("The Abandoned Pregnant Woman")
    "intro_hook": [
        {
            "line_id": "intro_01a_dialogue",
            "speaker": "Bai Ruozhu",
            "gender": "Female",
            "line_type": "Dialogue",
            "emotion": "defiant",
            "age_category": "young",
            "display_text": '"See? Blood is visible, are you trying to murder me?"',
            "tts_text": '"See? Blood is visible, are you trying to murder me?"',
            "text": '"See? Blood is visible, are you trying to murder me?"',
            "voice": "en-US-JennyNeural",
            "pitch_tier": "defiant_shout",
            "pitch": "+1Hz",
            "rate": "+0%",
            "lung_reset": True,
            "pause_duration": 0.25,
            "sfx": "gasp",
            "bgm_mood": "tension",
        },
        {
            "line_id": "intro_01b_narration",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "dramatic",
            "age_category": "adult",
            "display_text": "Waking up in an ancient village nearly six months pregnant after a tragic accident, a sharp-witted dentist refuses to be bullied as she fights to protect her family and build a new life in Chapters 1 to 5 of Abandoned Woman, Busy Farming!",
            "tts_text": "Waking up in an ancient village nearly six months pregnant after a tragic accident, a sharp-witted dentist refuses to be bullied as she fights to protect her family and build a new life in Chapters 1 to 5 of Abandoned Woman, Busy Farming!",
            "text": "Waking up in an ancient village nearly six months pregnant after a tragic accident, a sharp-witted dentist refuses to be bullied as she fights to protect her family and build a new life in Chapters 1 to 5 of Abandoned Woman, Busy Farming!",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "authoritative_low",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.25,
            "sfx": "",
            "bgm_mood": "tension",
        },
        {
            "line_id": "intro_pause_01",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "neutral",
            "age_category": "adult",
            "display_text": "",
            "tts_text": "",
            "text": "",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "narrator_anchor",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.25,
            "sfx": "",
            "bgm_mood": "no_mood",
        },
        {
            "line_id": "intro_02_trademark",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "confident",
            "age_category": "adult",
            "display_text": "Welcome to Being a Bong. We turn stories into living worlds.",
            "tts_text": "Welcome to Being a Bong. We turn stories into living worlds.",
            "text": "Welcome to Being a Bong. We turn stories into living worlds.",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "engaged_alert",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.25,
            "sfx": "whoosh",
            "bgm_mood": "no_mood",
        },
        {
            "line_id": "intro_03_cta",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "persuasive",
            "age_category": "adult",
            "display_text": "Hit the Like button, share with friends and follow Being a Bong page so you never miss the next audiobook episode.",
            "tts_text": "Hit the Like button, share with friends and follow Being a Bong page so you never miss the next audiobook episode.",
            "text": "Hit the Like button, share with friends and follow Being a Bong page so you never miss the next audiobook episode.",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "conversational_mid",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.25,
            "sfx": "interface",
            "bgm_mood": "no_mood",
        },
        {
            "line_id": "intro_04_bridge",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "dramatic",
            "age_category": "adult",
            "display_text": "Your story begins now with Chapter 1: The Abandoned Pregnant Woman.",
            "tts_text": "Your story begins now with Chapter 1: The Abandoned Pregnant Woman.",
            "text": "Your story begins now with Chapter 1: The Abandoned Pregnant Woman.",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "authoritative_low",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.3,
            "sfx": "teleport",
            "bgm_mood": "tension",
        },
    ],

    # Filepaths & Outputs
    "build_dir": BUILD_DIR,
    "final_audio": "output_abandoned_woman_busy_farming_01_05.mp3",
    "final_video": "final_abandoned_woman_busy_farming_01_05.mp4",
    "cover_image": "cover_abandoned_woman_busy_farming_01_05.jpg",
    "timestamps_file": "youtube_timestamps_abandoned_woman_busy_farming_01_05.txt",
    "subtitles_file": "subtitles_abandoned_woman_busy_farming_01_05.srt",
    "payload_file": "youtube_upload_payload_abandoned_woman_busy_farming_01_05.json",

    "branding_assets": {
        "logo": None,
        "subscribe": None,
        "like": None,
        "voice": None,
    },

    "video_title": "ABANDONED WOMAN, BUSY FARMING [Chapters 1-5] | Audiobook | Being A Bong",
    "tags": [
        "Abandoned Woman Busy Farming", "Bai Ruozhu", "Transmigration Audiobook",
        "Historical Drama Audiobook", "Audiobook", "Storytelling", "Being A Bong"
    ],
    "desc_header": "Abandoned Woman, Busy Farming — Chapters 1 to 5 (Audio Drama)\n\nTIMESTAMPS:\n",
    "desc_footer": "\n#AbandonedWomanBusyFarming #BaiRuozhu #Audiobook #Storytelling #BeingABong",
}

if __name__ == "__main__":
    asyncio.run(run_audiobook_pipeline(CONFIG))
