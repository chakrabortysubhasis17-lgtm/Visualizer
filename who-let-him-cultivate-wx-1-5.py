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
    re.compile(r"\d+\.\s*A\s+raincoat\s+or\s+cape\s+woven\s+from\s+straw\s+or\s+palm\s+fiber\..*?☜", re.IGNORECASE | re.DOTALL),
    re.compile(r"(?:^|\n)\s*\d+\.\s+[^\n]*?Here\s+is\s+a\s+picture\s+for\s+reference\.\s*☜?\s*", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*\d+\.\s+[^\n]*?☜\s*", re.IGNORECASE),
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


BUILD_DIR = "build_who_let_him_cultivate_bn_01_10"
purge_corrupt_cache(BUILD_DIR)

CONFIG = {
    "gemini_api_key": gemini_key,
    "cf_account_id": cf_id,
    "cf_api_token": cf_token,

    # Language & Voice Routing
    "target_language": "bn",
    "use_gemini_director": False,
    "generate_video": True,
    "generate_light_video": True,
    "burn_subtitles": True,
    "source_type": "scrape",
    "start_url": "https://freewebnovel.com/novel/who-let-him-cultivate-wx/chapter-1",
    "novel_slug": "who-let-him-cultivate-wx",
    "start_chapter": 1,
    "end_chapter": 5,
    "is_start": True,
    "default_topic": "Who Let Him Cultivate",
    "cover_prompt": (
        "Xianxia cultivation comedy fantasy widescreen digital illustration in 16:9 aspect ratio, "
        "a graceful white-robed immortal senior sister standing on floating glowing white lotus blossoms "
        "in midair beneath a golden sunlit mountain sect gateway, while two surprised young male candidates "
        "peek out from a magical horse-drawn carriage below as heavy rain parts at the sect barrier, "
        "cinematic concept art style, ultra-detailed, high contrast, no text, no watermark, no logos"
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
        r"Read\s+latest\s+Chapters\s+at\s+FreeWebNovel[^\n]*",
        r"\d+\.\s*A\s+raincoat\s+or\s+cape\s+woven\s+from\s+straw\s+or\s+palm\s+fiber\..*?☜",
        r"(?:^|\n)\s*\d+\.\s+[^\n]*?Here\s+is\s+a\s+picture\s+for\s+reference\.\s*☜?\s*",
        r"(?:^|\n)\s*\d+\.\s+[^\n]*?☜\s*",
    ],

    # Catchy Dialogue Opener from Chapter 1 ("Today Is A Suitable Day For Traveling, Not For Cheating")
    "intro_hook": [
        {
            "line_id": "intro_01a_dialogue",
            "speaker": "Yun Zhi",
            "gender": "Female",
            "line_type": "Dialogue",
            "emotion": "playful",
            "age_category": "young",
            "display_text": '"I am indeed here to participate in the Dao-Seeking Sect\'s Selection Trials, but I never said I was a candidate. I\'m an examiner."',
            "tts_text": '"I am indeed here to participate in the Dao-Seeking Sect\'s Selection Trials, but I never said I was a candidate. I\'m an examiner."',
            "text": '"I am indeed here to participate in the Dao-Seeking Sect\'s Selection Trials, but I never said I was a candidate. I\'m an examiner."',
            "voice": "en-US-JennyNeural",
            "pitch_tier": "buoyant_lift",
            "pitch": "+1Hz",
            "rate": "+0%",
            "lung_reset": True,
            "pause_duration": 0.25,
            "sfx": "gasp",
            "bgm_mood": "playful",
        },
        {
            "line_id": "intro_01b_narration",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "dramatic",
            "age_category": "adult",
            "display_text": "Two clueless youths accidentally leak the Dao-Seeking Sect's exam answers right in front of the Big Senior Sister herself! Experience the hilarious cultivation journey of Lu Yang and Meng Jingzhou in Chapters 1 to 10 of Who Let Him Cultivate!",
            "tts_text": "Two clueless youths accidentally leak the Dao-Seeking Sect's exam answers right in front of the Big Senior Sister herself! Experience the hilarious cultivation journey of Lu Yang and Meng Jingzhou in Chapters 1 to 10 of Who Let Him Cultivate!",
            "text": "Two clueless youths accidentally leak the Dao-Seeking Sect's exam answers right in front of the Big Senior Sister herself! Experience the hilarious cultivation journey of Lu Yang and Meng Jingzhou in Chapters 1 to 10 of Who Let Him Cultivate!",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "authoritative_low",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.25,
            "sfx": "",
            "bgm_mood": "playful",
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
            "display_text": "Your story begins now with Chapter 1: Today Is A Suitable Day For Traveling, Not For Cheating.",
            "tts_text": "Your story begins now with Chapter 1: Today Is A Suitable Day For Traveling, Not For Cheating.",
            "text": "Your story begins now with Chapter 1: Today Is A Suitable Day For Traveling, Not For Cheating.",
            "voice": "en-US-ChristopherNeural",
            "pitch_tier": "authoritative_low",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.3,
            "sfx": "teleport",
            "bgm_mood": "wonder",
        },
    ],

    # Filepaths & Outputs
    "build_dir": BUILD_DIR,
    "final_audio": "output_who_let_him_cultivate_bn_01_10.mp3",
    "final_video": "final_who_let_him_cultivate_bn_01_10.mp4",
    "cover_image": "cover_who_let_him_cultivate_bn_01_10.jpg",
    "timestamps_file": "youtube_timestamps_who_let_him_cultivate_bn_01_10.txt",
    "subtitles_file": "subtitles_who_let_him_cultivate_bn_01_10.srt",
    "payload_file": "youtube_upload_payload_who_let_him_cultivate_bn_01_10.json",

    "branding_assets": {
        "logo": None,
        "subscribe": None,
        "like": None,
        "voice": None,
    },

    "video_title": "WHO LET HIM CULTIVATE [Chapters 1-10] | Hindi Audiobook | Being A Bong",
    "tags": [
        "Who Let Him Cultivate", "Lu Yang", "Meng Jingzhou", "Yun Zhi",
        "Xianxia Cultivation Audiobook", "Hindi Audiobook", "Audiobook", "Storytelling", "Being A Bong"
    ],
    "desc_header": "Who Let Him Cultivate — Chapters 1 to 10 (Hindi Audio Drama)\n\nTIMESTAMPS:\n",
    "desc_footer": "\n#WhoLetHimCultivate #LuYang #Xianxia #HindiAudiobook #Audiobook #Storytelling #BeingABong",
}

if __name__ == "__main__":
    asyncio.run(run_audiobook_pipeline(CONFIG))
