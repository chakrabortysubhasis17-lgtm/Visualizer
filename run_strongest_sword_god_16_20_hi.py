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


BUILD_DIR = "build_strongest_sword_god_16_20_hi"
purge_corrupt_cache(BUILD_DIR)

CONFIG = {
    "gemini_api_key": gemini_key,
    "cf_account_id": cf_id,
    "cf_api_token": cf_token,

    # Language & Voice Routing (Hindi Audio Drama, Fallback Director)
    "target_language": "hi",
    "use_gemini_director": False,
    "generate_video": True,
    "generate_light_video": True,
    "burn_subtitles": True,
    "source_type": "scrape",
    "start_url": "https://freewebnovel.com/novel/reincarnation-of-the-strongest-sword-god/chapter-16",
    "novel_slug": "reincarnation-of-the-strongest-sword-god",
    "start_chapter": 16,
    "end_chapter": 20,
    "is_start": False,
    "default_topic": "Reincarnation of the Strongest Sword God",
    "cover_prompt": (
        "Dark fantasy VRMMO widescreen digital illustration in 16:9 aspect ratio, a determined young "
        "East Asian swordsman holding a glowing dark-green star crystal and sword inside a deep rocky "
        "mine cavern facing an armored level-5 kobold chieftain with glowing eyes and floating sparks, "
        "dramatic volumetric rim lighting, deep shadows, cinematic concept art style, ultra-detailed, "
        "high contrast, no text, no watermark, no logos"
    ),

    "batch_size": 15,
    "parallel_chapters": 3,
    "global_max_tts": 6,
    "max_narration_merge": 550,
    "force_remaster": False,
    "enable_subtitles": True,

    "strip_patterns": [
        r"Please\s+read\s+the\s+original\s+on\s+WebNovel[^\n]*",
        r"https?://(?:m\.)?webnovel\.com/[^\s\"']+",
        r"Ads\s+by\s+Pubfuture",
        r"Pubfuture\s+Ads",
        r"Read\s+latest\s+Chapters\s+at\s+FreeWebNovel[^\n]*",
    ],

    # Catchy Dialogue Opener from Chapter 16 ("Everyone's A Liar")
    "intro_hook": [
        {
            "line_id": "intro_01a_dialogue",
            "speaker": "Shi Feng",
            "gender": "Male",
            "line_type": "Dialogue",
            "emotion": "playful",
            "age_category": "young",
            "display_text": '"It\'s for eating, but not for players."',
            "tts_text": '"It\'s for eating, but not for players."',
            "text": '"It\'s for eating, but not for players."',
            "voice": "en-IN-PrabhatNeural",
            "pitch_tier": "buoyant_lift",
            "pitch": "+1Hz",
            "rate": "+0%",
            "lung_reset": True,
            "pause_duration": 0.25,
            "sfx": "coin",
            "bgm_mood": "wonder",
        },
        {
            "line_id": "intro_01b_narration",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "emotion": "dramatic",
            "age_category": "adult",
            "display_text": "Claiming a rare sword skill book and a priceless Star Crystal while facing a deadly Level 5 Kobold Chieftain on the Road of Forging, Shi Feng pushes deeper into danger in Chapters 16 to 20 of Reincarnation of the Strongest Sword God!",
            "tts_text": "Claiming a rare sword skill book and a priceless Star Crystal while facing a deadly Level 5 Kobold Chieftain on the Road of Forging, Shi Feng pushes deeper into danger in Chapters 16 to 20 of Reincarnation of the Strongest Sword God!",
            "text": "Claiming a rare sword skill book and a priceless Star Crystal while facing a deadly Level 5 Kobold Chieftain on the Road of Forging, Shi Feng pushes deeper into danger in Chapters 16 to 20 of Reincarnation of the Strongest Sword God!",
            "voice": "hi-IN-MadhurNeural",
            "pitch_tier": "authoritative_low",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.25,
            "sfx": "",
            "bgm_mood": "combat",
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
            "voice": "hi-IN-MadhurNeural",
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
            "voice": "hi-IN-MadhurNeural",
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
            "display_text": "Hit the Like button, share with friends and follow Being a Bong page so you never miss the next Hindi audiobook episode.",
            "tts_text": "Hit the Like button, share with friends and follow Being a Bong page so you never miss the next Hindi audiobook episode.",
            "text": "Hit the Like button, share with friends and follow Being a Bong page so you never miss the next Hindi audiobook episode.",
            "voice": "hi-IN-MadhurNeural",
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
            "display_text": "Your story begins now with Chapter 16: Everyone's A Liar.",
            "tts_text": "Your story begins now with Chapter 16: Everyone's A Liar.",
            "text": "Your story begins now with Chapter 16: Everyone's A Liar.",
            "voice": "hi-IN-MadhurNeural",
            "pitch_tier": "authoritative_low",
            "pitch": "+0Hz",
            "rate": "+0%",
            "lung_reset": False,
            "pause_duration": 0.3,
            "sfx": "teleport",
            "bgm_mood": "combat",
        },
    ],

    # Filepaths & Outputs (Orchestrator automatically writes _hi.mp3, _hi.srt, and _hi.txt)
    "build_dir": BUILD_DIR,
    "final_audio": "output_strongest_sword_god_16_20.mp3",
    "final_video": "final_strongest_sword_god_16_20.mp4",
    "cover_image": "cover_strongest_sword_god_16_20.jpg",
    "timestamps_file": "youtube_timestamps_strongest_sword_god_16_20.txt",
    "subtitles_file": "subtitles_strongest_sword_god_16_20.srt",
    "payload_file": "youtube_upload_payload_strongest_sword_god_16_20.json",

    "branding_assets": {
        "logo": None,
        "subscribe": None,
        "like": None,
        "voice": None,
    },

    "video_title": "REINCARNATION OF THE STRONGEST SWORD GOD [Chapters 16-20] | Hindi Audiobook | Being A Bong",
    "tags": [
        "Reincarnation of the Strongest Sword God", "Strongest Sword God Hindi",
        "Shi Feng", "Star Crystal", "Kobold Chieftain", "Hindi Audiobook", "Fantasy Audiobook Hindi", "Being A Bong"
    ],
    "desc_header": "Reincarnation of the Strongest Sword God — Chapters 16 to 20 (Hindi Audio Drama)\n\nTIMESTAMPS:\n",
    "desc_footer": "\n#StrongestSwordGod #ShiFeng #HindiAudiobook #FantasyStory #BeingABong",
}

if __name__ == "__main__":
    asyncio.run(run_audiobook_pipeline(CONFIG))
