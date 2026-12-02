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
    re.compile(r"Read\s+latest\s+Chapters\s+at\s+(?:FreeWebNovel|MTLNovel)[^\n]*", re.IGNORECASE),
    re.compile(r"mtl-?\s*novel\s*\.?\s*com[^\n]*", re.IGNORECASE),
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


BUILD_DIR = "build_sss_level_original_sin_01_10"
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
    "start_url": "https://mtl-novel.com/novel/awakening-to-sss-level-original-sin-his-ex-girlfriend-regretted-it/chapter-1-the-ex-girlfriend-who-awakened-an-ss-grade-ability/",
    "novel_slug": "awakening-to-sss-level-original-sin-his-ex-girlfriend-regretted-it",
    "start_chapter": 1,
    "end_chapter": 10,
    "is_start": True,
    "default_topic": "SSS-Level Original Sin Awakening",
    "genre_profile": "modern_litrpg",
    "cover_prompt": (
        "Dark urban fantasy awakening anime illustration in 16:9 aspect ratio, a lone young man standing "
        "in a rain-slicked street at night as dark crimson and violet SSS-rank aura rings erupt behind him, "
        "contrasting with a glowing golden SS-grade light beside a shocked former partner, dramatic rim "
        "lighting, cinematic concept art style, no text, no watermark, no logos"
    ),

    "batch_size": 15,
    "parallel_chapters": 2,
    "global_max_tts": 6,
    "max_narration_merge": 650,
    "force_remaster": False,
    "enable_subtitles": True,

    "strip_patterns": [
        r"Please\s+read\s+the\s+original\s+on\s+WebNovel[^\n]*",
        r"https?://(?:m\.)?webnovel\.com/[^\s\"']+",
        r"Ads\s+by\s+Pubfuture",
        r"Pubfuture\s+Ads",
        r"Read\s+latest\s+Chapters\s+at\s+(?:FreeWebNovel|MTLNovel)[^\n]*",
        r"mtl-?\s*novel\s*\.?\s*com[^\n]*",
    ],

    # Catchy Dialogue Opener
    "intro_hook": [
        {
            "line_id": "intro_01a_dialogue",
            "speaker": "Protagonist",
            "gender": "Male",
            "line_type": "Dialogue",
            "emotion": "defiant",
            "age_category": "young",
            "display_text": '"You awakened an SS-grade ability and left me behind—now watch what happens when I awaken SSS-level Original Sin!"',
            "tts_text": '"You awakened an SS-grade ability and left me behind—now watch what happens when I awaken SSS-level Original Sin!"',
            "text": '"You awakened an SS-grade ability and left me behind—now watch what happens when I awaken SSS-level Original Sin!"',
            "voice": "en-US-GuyNeural",
            "pitch_tier": "defiant_shout",
            "pitch": "+1Hz",
            "rate": "+0%",
            "lung_reset": True,
            "pause_duration": 0.25,
            "sfx": "alert",
            "bgm_mood": "tension",
        },
        {
            "line_id": "intro_01b_narration",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "dramatic",
            "age_category": "adult",
            "display_text": "Betrayed right as his ex-girlfriend awakens an SS-grade ability, he unlocks a forbidden SSS-level Original Sin power that makes her regret everything in Chapters 1 to 10!",
            "tts_text": "Betrayed right as his ex-girlfriend awakens an SS-grade ability, he unlocks a forbidden SSS-level Original Sin power that makes her regret everything in Chapters 1 to 10!",
            "text": "Betrayed right as his ex-girlfriend awakens an SS-grade ability, he unlocks a forbidden SSS-level Original Sin power that makes her regret everything in Chapters 1 to 10!",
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
            "display_text": "Your story begins now with Chapter 1: The Ex-Girlfriend Who Awakened an SS-Grade Ability.",
            "tts_text": "Your story begins now with Chapter 1: The Ex-Girlfriend Who Awakened an SS-Grade Ability.",
            "text": "Your story begins now with Chapter 1: The Ex-Girlfriend Who Awakened an SS-Grade Ability.",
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
    "final_audio": "output_sss_level_original_sin_01_10.mp3",
    "final_video": "final_sss_level_original_sin_01_10.mp4",
    "cover_image": "cover_sss_level_original_sin_01_10.jpg",
    "timestamps_file": "youtube_timestamps_sss_level_original_sin_01_10.txt",
    "subtitles_file": "subtitles_sss_level_original_sin_01_10.srt",
    "payload_file": "youtube_upload_payload_sss_level_original_sin_01_10.json",

    "branding_assets": {
        "logo": None,
        "subscribe": None,
        "like": None,
        "voice": None,
    },

    "video_title": "AWAKENING TO SSS-LEVEL ORIGINAL SIN [Chapters 1-10] | Hindi Audiobook | Being A Bong",
    "tags": [
        "SSS-Level Original Sin", "Awakening Audiobook", "Ex-Girlfriend Regretted It",
        "LitRPG Hindi Audiobook", "Hindi Audiobook", "Storytelling", "Being A Bong"
    ],
    "desc_header": "Awakening to SSS-Level Original Sin: His Ex-Girlfriend Regretted It — Chapters 1 to 10 (Hindi Audio Drama)\n\nTIMESTAMPS:\n",
    "desc_footer": "\n#SSSLevelOriginalSin #HindiAudiobook #LitRPG #Audiobook #Storytelling #BeingABong",
}

if __name__ == "__main__":
    asyncio.run(run_audiobook_pipeline(CONFIG))