import os
import time
import json
import copy
import asyncio
from pipeline_orchestrator import run_audiobook_pipeline

CREDENTIALS_FILE = "api_credentials.json"
PDF_PATH = r"D:\Projects\visualer\ebooks\The_Kingmakers_Codex_Vol1.pdf"

# Sequential queue: builds Ep 1 -> waits -> Ep 2 -> ... -> Ep 10
# To resume from a specific episode, change to e.g. [4, 5, 6, 7, 8, 9, 10]
EPISODES_TO_RUN = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]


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
                if len(rows) < 8 or any(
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
        print(f"[Pre-Flight Cleanup] [OK] Purged {removed} placeholder cache files in '{build_dir}'.", flush=True)


def build_intro_hook(
    dialogue_speaker: str,
    dialogue_gender: str,
    dialogue_voice: str,
    dialogue_pitch: str,
    dialogue_display: str,
    dialogue_tts: str,
    narration_display: str,
    narration_tts: str,
    bridge_display: str,
    bridge_tts: str,
) -> list:
    """5-Beat Intro Hook tailored for each ~1-hour episode on Rumble."""
    return [
        # Beat 1a: Catchy In-Character Dialogue Opener
        {
            "line_id": "intro_01a_dialogue",
            "speaker": dialogue_speaker,
            "gender": dialogue_gender,
            "line_type": "Dialogue",
            "pitch_tier": "lung_reset_entry",
            "lung_reset": True,
            "rate": "-2%",
            "pause_duration": 0.3,
            "display_text": dialogue_display,
            "tts_text": dialogue_tts,
            "text": dialogue_display,
            "voice": dialogue_voice,
            "pitch": dialogue_pitch,
            "sfx": "hum",
            "bgm_mood": "combat",
        },
        # Beat 1b: Episode Teaser Hook (Christopher Anchor)
        {
            "line_id": "intro_01b_narration",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "authoritative_low",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.4,
            "display_text": narration_display,
            "tts_text": narration_tts,
            "text": narration_display,
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "",
            "bgm_mood": "combat",
        },
        {
            "line_id": "intro_pause_01",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "narrator_anchor",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.4,
            "display_text": "",
            "tts_text": "",
            "text": "",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "",
            "bgm_mood": "no_mood",
        },
        # Beat 2: Channel Trademark Signature
        {
            "line_id": "intro_02_trademark",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "engaged_alert",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.3,
            "display_text": "Welcome to Being a Bong. We narrate the unreal worlds to life.",
            "tts_text": "Welcome to Being a Bong. We narrate the unreal worlds to life.",
            "text": "Welcome to Being a Bong. We narrate the unreal worlds to life.",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "whoosh",
            "bgm_mood": "no_mood",
        },
        {
            "line_id": "intro_pause_02",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "narrator_anchor",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.3,
            "display_text": "",
            "tts_text": "",
            "text": "",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "",
            "bgm_mood": "no_mood",
        },
        # Beat 3: In-Universe Call to Action (Rumble: Like + Follow)
        {
            "line_id": "intro_03_cta",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "conversational_mid",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.3,
            "display_text": "Kingmaker System Decree: To synchronize your leyline channels and unlock the next episode of this original Being a Bong saga, hit that Like button and Follow the channel on Rumble. In the Realm of Logres, only the true architect sets the plumb-line of destiny.",
            "tts_text": "Kingmaker System Decree: To synchronize your leyline channels and unlock the next episode of this original Being a Bong saga, hit that Like button and Follow the channel on Rumble. In the Realm of Logres, only the true architect sets the plumb-line of destiny.",
            "text": "Kingmaker System Decree: To synchronize your leyline channels and unlock the next episode of this original Being a Bong saga, hit that Like button and Follow the channel on Rumble. In the Realm of Logres, only the true architect sets the plumb-line of destiny.",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "interface",
            "bgm_mood": "no_mood",
        },
        {
            "line_id": "intro_pause_03",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "narrator_anchor",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.3,
            "display_text": "",
            "tts_text": "",
            "text": "",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "",
            "bgm_mood": "no_mood",
        },
        # Beat 4: Episode Premiere Bridge
        {
            "line_id": "intro_04_bridge",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "narrator_anchor",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.4,
            "display_text": bridge_display,
            "tts_text": bridge_tts,
            "text": bridge_display,
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "",
            "bgm_mood": "wonder",
        },
        # Beat 5: Transition SFX & Lead-in Silence
        {
            "line_id": "intro_05_scene_sfx",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "narrator_anchor",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 0.2,
            "display_text": "",
            "tts_text": "",
            "text": "",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "impact",
            "bgm_mood": "no_mood",
        },
        {
            "line_id": "intro_06_lead_in_silence",
            "speaker": "Narrator",
            "gender": "Neutral",
            "line_type": "Narration",
            "pitch_tier": "narrator_anchor",
            "lung_reset": False,
            "rate": "+0%",
            "pause_duration": 1.0,
            "display_text": "",
            "tts_text": "",
            "text": "",
            "voice": "en-US-ChristopherNeural",
            "pitch": "-2Hz",
            "sfx": "",
            "bgm_mood": "no_mood",
        },
    ]


BASE_CONFIG = {
    "gemini_api_key": gemini_key,
    "cf_account_id": cf_id,
    "cf_api_token": cf_token,

    "source_type": "pdf",
    "pdf_path": PDF_PATH,
    "start_url": PDF_PATH,
    "is_start": True,
    "default_topic": "Kingmaker System: The Pendragon Codex",

    "use_gemini_director": False,
    "generate_video": True,
    "animate_hud_images": False,  # Lightweight 1-image composite HUD loop

    "batch_size": 15,
    "parallel_chapters": 3,
    "global_max_tts": 6,
    "max_narration_merge": 650,
    "narrator_voice": "en-US-ChristopherNeural",
    "force_remaster": False,

    "branding_assets": {
        "logo": None,
        "subscribe": None,
        "like": None,
        "voice": None,
    },

    "tags": [
        "litrpg", "litrpg audiobook", "kingmaker system", "the kingmakers codex",
        "original audiobook", "full audiobook", "progression fantasy", "gamelit",
        "kingdom building", "arthurian fantasy", "isekai audiobook", "fantasy audiobook",
        "epic fantasy", "system fantasy", "monster girl fantasy", "audio drama",
    ],

    "desc_footer": (
        "\n==============================================\n\n"
        "GENRES & LISTENER SEARCH INDEX:\n"
        "LitRPG Audiobook | Full LitRPG Audiobook | GameLit | Progression Fantasy Audiobook | "
        "Kingdom Building | System Interface Fantasy | Isekai & Reincarnation Fantasy | "
        "Arthurian Fantasy Audiobook | Monster Girl Companions | Smart MC LitRPG | Full-Cast Audio Drama\n\n"
        "SUPPORT THIS ORIGINAL SERIES:\n"
        "1. Hit the RUMBLE (+) / LIKE button so more LitRPG fans discover this series!\n"
        "2. Click FOLLOW on the channel so you're notified the second the next episode drops!\n\n"
        "#LitRPG #Audiobook #ProgressionFantasy #FullAudiobook #KingmakerSystem #TheKingmakersCodex #BeingABong"
    ),
}


EPISODE_DEFINITIONS = {
    1: {
        "ep_num": 1,
        "ep_title": "Debugging The Starwood & The Empty Robe",
        "chapters_label": "Chapters 1-5",
        "start_chapter": 1,
        "end_chapter": 22,
        "tag_code": "vol1_ep01_p001_022",
        "novel_slug": "kingmaker-system-vol1-ep01",
        "video_title": "He Treated Magic Like Broken Source Code! | Kingmaker System Vol. 1 Ep. 1 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 2!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 1 (Chapters 1-5) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "Reincarnated onto the parallel high-fantasy world of Aethelon as nineteen-year-old hedge apprentice Aedan (Devlin Vance), "
            "a senior Earth systems architect unlocks [The Pendragon Codex]—a diagnostic HUD that renders ancient magic as debuggable source code! "
            "When an outer-planar Fomorian Void-Herald tears open Whispering Woods and Arch-Druid Merlin sacrifices his 78-level core to seal the breach, "
            "Aedan inherits Merlin's Arch-Administrator Key and outbluffs a ruthless northern envoy using an empty robe, fog vents, and acoustic tricks!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 1:\n"
            "- Chapter 1: Debugging the Starwood\n"
            "- Chapter 2: The Rot in the Roots\n"
            "- Chapter 3: The Breach at Whispering Woods\n"
            "- Chapter 4: Inheritance of Ashes\n"
            "- Chapter 5: The Empty Robe\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Aedan",
            dialogue_gender="Male",
            dialogue_voice="en-US-GuyNeural",
            dialogue_pitch="+1Hz",
            dialogue_display='"Whoever compiled this elven stabilization array either wrote the recursive loop drunk on honey-mead, or wanted the Starwood to choke on its own mana!"',
            dialogue_tts='"Whoever compiled this elven stabilization array either wrote the recursive loop drunk on honey-mead, or wanted the Starwood to choke on its own mana!"',
            narration_display="Reincarnated onto the parallel high-fantasy world of Aethelon as hedge apprentice Aedan, an Earth systems architect debugs ancient World-Tree leylines like broken source code, survives a Level 50 Fomorian Void-Herald breach, inherits Arch-Druid Merlin's root clearance, and bluffs a northern warlord's envoy with an empty robe!",
            narration_tts="Reincarnated onto the parallel high-fantasy world of Ay-the-lon as hedge apprentice Ay-dan, an Earth systems architect debugs ancient World-Tree leylines like broken source code, survives a Level 50 Fomorian Void-Herald breach, inherits Arch-Druid Merlin's root clearance, and bluffs a northern warlord's envoy with an empty robe!",
            bridge_display="Your immersion begins now in Volume 1, Episode 1 of Kingmaker System: Debugging the Starwood and the Empty Robe. Put on your headphones, activate The Pendragon Codex, and step into the dying light of Broceliande.",
            bridge_tts="Your immersion begins now in Volume 1, Episode 1 of Kingmaker System: Debugging the Starwood and the Empty Robe. Put on your headphones, activate The Pendragon Codex, and step into the dying light of Bro-seh-lee-ahnd.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (1, 22),
                "fallback_color": (16, 22, 34),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, floating translucent cyan LitRPG System HUD rings and glowing runic code swirling around his raised hand and white ash staff. "
                    "BACKGROUND: Towering ancient crystal spires inside a twilight forest sanctum with glowing emerald World-Tree roots and a distant violet planar rift. "
                    "High-contrast electric sapphire, emerald jade, and twilight violet palette --ar 16:9"
                ),
            },
        ],
    },
    2: {
        "ep_num": 2,
        "ep_title": "The Thorn-Bound Dryad & Silver-Eared Cage",
        "chapters_label": "Chapters 6-10",
        "start_chapter": 23,
        "end_chapter": 42,
        "tag_code": "vol1_ep02_p023_042",
        "novel_slug": "kingmaker-system-vol1-ep02",
        "video_title": "He Debugged Her Cursed Collar Without A Key! | Kingmaker System Vol. 1 Ep. 2 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 3!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 2 (Chapters 6-10) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "After wiping out a nocturnal Hyena-kin ambush in his sunken herb garden with dwarven gravity stones and fire-oil, "
            "Aedan tracks a dying distress beacon deep into Broceliande to free Heartwood Oak-Dryad Briar from a parasitic Fomorian siphon collar! "
            "Together they bargain with Lady Nimue on the frozen Mist-Lake of Avalon and infiltrate Caer-Londin's underground Lantern Tunnels "
            "to rescue Tempest-Lynx Morwenna from an illegal dwarven mana-throttle cage!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 2:\n"
            "- Chapter 6: First Blood in the Mud\n"
            "- Chapter 7: The Thorn-Bound Dryad\n"
            "- Chapter 8: Root and Oath\n"
            "- Chapter 9: Bargain at the Mist-Lake\n"
            "- Chapter 10: The Silver-Eared Cage\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Briar",
            dialogue_gender="Female",
            dialogue_voice="en-US-JennyNeural",
            dialogue_pitch="-1Hz",
            dialogue_display='"Stay behind your dead rock, steel-scented human! Take three steps closer and see how fast my last arrow-thorns open your throat!"',
            dialogue_tts='"Stay behind your dead rock, steel-scented human! Take three steps closer and see how fast my last arrow-thorns open your throat!"',
            narration_display="After incinerating nocturnal raiders in a sunken mud-trap, arcana engineer Aedan unbinds Heartwood Oak-Dryad Briar from a parasitic leech-collar, repairs Lady Nimue's Avalon mist-barrier, and rescues silver-eared Tempest-Lynx Morwenna from an undercity slaver cage beneath Caer-Londin!",
            narration_tts="After incinerating nocturnal raiders in a sunken mud-trap, arcana engineer Ay-dan unbinds Heartwood Oak-Dryad Briar from a parasitic leech-collar, repairs Lady Nimue's Avalon mist-barrier, and rescues silver-eared Tempest-Lynx Morwenna from an undercity slaver cage beneath Care-Lon-din!",
            bridge_display="Your immersion continues now in Volume 1, Episode 2 of Kingmaker System: The Thorn-Bound Dryad and the Silver-Eared Cage. Step into the deep Starwood, forge your first party oaths, and descend into Caer-Londin's Lantern Tunnels.",
            bridge_tts="Your immersion continues now in Volume 1, Episode 2 of Kingmaker System: The Thorn-Bound Dryad and the Silver-Eared Cage. Step into the deep Starwood, forge your first party oaths, and descend into Care-Lon-din's Lantern Tunnels.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (23, 42),
                "fallback_color": (14, 24, 28),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, channeling glowing cyan and emerald runic synthesis threads from his white ash staff. "
                    "MID-GROUND (BEHIND HIS SHOULDER): Fierce emerald-haired Oak-Dryad Briar in living dark-oak armor and silver-eared Tempest-Lynx Morwenna crackling blue lightning inside a misty forest glade. "
                    "High-contrast electric sapphire, emerald green, and silver-mist palette --ar 16:9"
                ),
            },
        ],
    },
    3: {
        "ep_num": 3,
        "ep_title": "The Bruised Squire & Dark-Elf Poison",
        "chapters_label": "Chapters 11-15",
        "start_chapter": 43,
        "end_chapter": 63,
        "tag_code": "vol1_ep03_p043_063",
        "novel_slug": "kingmaker-system-vol1-ep03",
        "video_title": "The Future King Was Poisoned As A Stable Boy! | Kingmaker System Vol. 1 Ep. 3 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 4!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 3 (Chapters 11-15) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "Decrypting Merlin's first astral memory crystal reveals a deadly race against Witch-Queen Morgan le Fay: "
            "High King Uther's hidden heir is sixteen-year-old squire Arthur Pendragon—throttled at Level 3 by containment seals and slowly dying "
            "from a dark-elf spine-curse planted in Sir Ector's border keep! After crushing a Tintagel blood-cultist ambush on the King's Road, "
            "Aedan diagnoses Arthur's poisoned belt-clasp and recruits cynical quartermaster Sir Kay by upgrading his shield with dwarven runes!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 3:\n"
            "- Chapter 11: Merlin's Encrypted Warning\n"
            "- Chapter 12: Shadows on the King's Road\n"
            "- Chapter 13: The Bruised Squire\n"
            "- Chapter 14: Testing the Bloodline\n"
            "- Chapter 15: The Cynical Quartermaster\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Sir Kay",
            dialogue_gender="Male",
            dialogue_voice="en-US-DavisNeural",
            dialogue_pitch="-1Hz",
            dialogue_display='"Midnight curfew, silent boots, and glowing thief-tools sneaking straight out of my father\'s locked weapon-rack? Give me one honest reason why I shouldn\'t haul you down to the keep cellar in chains!"',
            dialogue_tts='"Midnight curfew, silent boots, and glowing thief-tools sneaking straight out of my father\'s locked weapon-rack? Give me one honest reason why I shouldn\'t haul you down to the keep cellar in chains!"',
            narration_display="Uncovering Witch-Queen Morgan le Fay's plot to assassinate High King Uther's secret heir, arcana engineer Aedan crushes a Tintagel ambush on the King's Road, uncovers a dark-elf spine-curse strangling sixteen-year-old squire Arthur at Sir Ector's keep, and wins over Sir Kay with dwarven runic steel!",
            narration_tts="Uncovering Witch-Queen Morgan le Fay's plot to assassinate High King Uther's secret heir, arcana engineer Ay-dan crushes a Tintagel ambush on the King's Road, uncovers a dark-elf spine-curse strangling sixteen-year-old squire Arthur at Sir Ector's keep, and wins over Sir Kay with dwarven runic steel!",
            bridge_display="Your immersion resumes now in Volume 1, Episode 3 of Kingmaker System: The Bruised Squire and Dark-Elf Poison. March up the northern King's Road and enter Sir Ector's besieged border keep.",
            bridge_tts="Your immersion resumes now in Volume 1, Episode 3 of Kingmaker System: The Bruised Squire and Dark-Elf Poison. March up the northern King's Road and enter Sir Ector's besieged border keep.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (43, 63),
                "fallback_color": (20, 20, 32),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, inspecting glowing golden-and-crimson bloodline telemetry runes floating above his outstretched palm. "
                    "BACKGROUND: Rain-swept medieval border stone keep at twilight with torchlit battlements and a young blond squire holding a rune-etched heater shield. "
                    "High-contrast electric sapphire, crimson amber, and slate-indigo palette --ar 16:9"
                ),
            },
        ],
    },
    4: {
        "ep_num": 4,
        "ep_title": "The Key-Blade & The First Soul-Tether",
        "chapters_label": "Chapters 16-20",
        "start_chapter": 64,
        "end_chapter": 83,
        "tag_code": "vol1_ep04_p064_083",
        "novel_slug": "kingmaker-system-vol1-ep04",
        "video_title": "Guarding A Burning Gate & Claiming Caliburn! | Kingmaker System Vol. 1 Ep. 4 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 5!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 4 (Chapters 16-20) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "After drilling Arthur in the rain to clear his poisoned meridians and repelling thirty Wolfkin raiders storming Sir Ector's burning gatehouse, "
            "Aedan reveals his audacious plan to crown Arthur through a rigged leyline miracle in Caer-Londin! First, he and Oak-Dryad Briar "
            "descend into the flooded undead rotunda of Blackbarrow Shrine to defeat a Level 18 Tomb-Wight, recover Uther's blood-keyed sword Caliburn, "
            "and forge their permanent Soul-Tether Consort Pact!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 4:\n"
            "- Chapter 16: Secret Drills in the Rain\n"
            "- Chapter 17: Wolves at the Manor Gate\n"
            "- Chapter 18: The Covenant of Three\n"
            "- Chapter 19: The Key-Blade & The First Tether\n"
            "- Chapter 20: Road to the Grand Conclave\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Aedan",
            dialogue_gender="Male",
            dialogue_voice="en-US-GuyNeural",
            dialogue_pitch="+1Hz",
            dialogue_display='"Hold the cobblestone funnel, Ector men! Lock boot-heels onto dry porch stones and let the gateway funnel do half your killing!"',
            dialogue_tts='"Hold the cobblestone funnel, Ector men! Lock boot-heels onto dry porch stones and let the gateway funnel do half your killing!"',
            narration_display="Repelling thirty Wolfkin raiders storming Sir Ector's burning courtyard, arcana engineer Aedan and Oak-Dryad Briar brave the flooded undead vaults of Blackbarrow Shrine, shatter a Level 18 Tomb-Wight to claim High King Uther's silver sword Caliburn, and forge their permanent Soul-Tether Pact!",
            narration_tts="Repelling thirty Wolfkin raiders storming Sir Ector's burning courtyard, arcana engineer Ay-dan and Oak-Dryad Briar brave the flooded undead vaults of Blackbarrow Shrine, shatter a Level 18 Tomb-Wight to claim High King Uther's silver sword Caliburn, and forge their permanent Soul-Tether Pact!",
            bridge_display="Your immersion continues now in Volume 1, Episode 4 of Kingmaker System: The Key-Blade and the First Soul-Tether. Defend the manor gate and descend into Blackbarrow Shrine.",
            bridge_tts="Your immersion continues now in Volume 1, Episode 4 of Kingmaker System: The Key-Blade and the First Soul-Tether. Defend the manor gate and descend into Blackbarrow Shrine.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (64, 83),
                "fallback_color": (16, 22, 34),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, unleashing blinding white-blue starlight from Merlin's ash staff while gripping the gleaming silver broadsword Caliburn. "
                    "BACKGROUND: Flooded subterranean limestone tomb-shrine lit by bioluminescent violet moss and swirling emerald-gold runic energy. "
                    "High-contrast celestial silver, electric sapphire, and emerald-gold palette --ar 16:9"
                ),
            },
        ],
    },
    5: {
        "ep_num": 5,
        "ep_title": "He Hacked The Sword In The Stone!",
        "chapters_label": "Chapters 21-25",
        "start_chapter": 84,
        "end_chapter": 103,
        "tag_code": "vol1_ep05_p084_103",
        "novel_slug": "kingmaker-system-vol1-ep05",
        "video_title": "He Hacked The Sword In The Stone! | Kingmaker System Vol. 1 Ep. 5 | Full LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 6!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 5 (Chapters 21-25) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "At midnight before Caer-Londin's Grand Conclave, Aedan sneaks into the flooded Roman rainwater cisterns beneath Light-Cathedral Plaza, "
            "splices into the city's primary leyline artery, and locks Caliburn upright inside a rune-forged basalt anvil keyed exclusively to Uther's bloodline! "
            "After fending off Witch-Queen Morgan le Fay's remote firewall hack and watching King Lot and King Pellinore fail publicly, "
            "sixteen-year-old Arthur draws Caliburn effortlessly—igniting sixty feet of golden Astral-Dragon fire before five thousand witnesses!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 5:\n"
            "- Chapter 21: Whispers in the Undercity\n"
            "- Chapter 22: Engineering the Anvil\n"
            "- Chapter 23: The Veiled Witch in the Gallery\n"
            "- Chapter 24: The Sword in the Stone\n"
            "- Chapter 25: The Oath of the Anvil\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Morgan le Fay",
            dialogue_gender="Female",
            dialogue_voice="en-US-AriaNeural",
            dialogue_pitch="-1Hz",
            dialogue_display='"Such lovely dwarven plumbing beneath old stones, little Starwood clerk. Sleep fast before sunrise, darling—tomorrow at noon, we test whose Codex compiles sharper."',
            dialogue_tts='"Such lovely dwarven plumbing beneath old stones, little Starwood clerk. Sleep fast before sunrise, darling... tomorrow at noon, we test whose Codex compiles sharper."',
            narration_display="Splicing into Caer-Londin's subterranean cistern leylines at midnight, arcana engineer Aedan forges the Anvil Altar before the Light-Cathedral, blocks Witch-Queen Morgan le Fay's firewall intrusion, and crowns sixteen-year-old Arthur in a sixty-foot pillar of golden Astral-Dragon fire!",
            narration_tts="Splicing into Care-Lon-din's subterranean cistern leylines at midnight, arcana engineer Ay-dan forges the Anvil Altar before the Light-Cathedral, blocks Witch-Queen Morgan le Fay's firewall intrusion, and crowns sixteen-year-old Arthur in a sixty-foot pillar of golden Astral-Dragon fire!",
            bridge_display="Your immersion reaches the iconic Sword in the Stone now in Volume 1, Episode 5 of Kingmaker System. Descend beneath Cathedral Square and witness a rigged miracle rewrite history.",
            bridge_tts="Your immersion reaches the iconic Sword in the Stone now in Volume 1, Episode 5 of Kingmaker System. Descend beneath Cathedral Square and witness a rigged miracle rewrite history.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (84, 103),
                "fallback_color": (24, 20, 32),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, floating translucent cyan LitRPG System HUD rings swirling around his raised hand and white ash staff. "
                    "MID-GROUND ACTION (BEHIND HIS SHOULDER): A blinding 60-foot pillar of molten gold Astral-Dragon fire erupting from the Sword in the Stone on snowy Cathedral steps with a spectral golden dragon in the twilight sky. "
                    "High-contrast molten gold, electric sapphire, and twilight violet palette --ar 16:9"
                ),
            },
        ],
    },
    6: {
        "ep_num": 6,
        "ep_title": "Breakout To Caerleon & The Crimson Lamia",
        "chapters_label": "Chapters 26-30",
        "start_chapter": 104,
        "end_chapter": 124,
        "tag_code": "vol1_ep06_p104_124",
        "novel_slug": "kingmaker-system-vol1-ep06",
        "video_title": "Unchaining A Crimson Lamia Beneath Caerleon! | Kingmaker System Vol. 1 Ep. 6 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 7!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 6 (Chapters 26-30) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "Trapped inside Caer-Londin behind slammed iron portcullises by five thousand rebel spears, King Arthur and Aedan blow the flooded "
            "West-Dock river sluices under Morwenna's lightning fog and march King Pellinore's Ursine axemen to the cliffside fortress of Caerleon! "
            "After foiling dark-elf assassin Accolon's poisoned wine goblet at the royal banquet, Aedan descends sixty feet beneath the citadel's wells "
            "to confront the ancient Crimson Lamia sovereign Seraphina—while Morgan le Fay mutates Abyssal Void-Hounds in her war-pavilion!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 6:\n"
            "- Chapter 26: Flight to Caerleon\n"
            "- Chapter 27: The Poisoned Goblet\n"
            "- Chapter 28: The Serpent of the Aqueducts\n"
            "- Chapter 29: Storm-Tether & Sunken Pipes\n"
            "- Chapter 30: Morgan's Crimson Glitch\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Seraphina",
            dialogue_gender="Female",
            dialogue_voice="en-US-AvaNeural",
            dialogue_pitch="-2Hz",
            dialogue_display='"Fifty years of crawling maggots promised me freedom to steal my scales. Tell me cleanly right now—can you actually shatter this cursed dwarven iron?"',
            dialogue_tts='"Fifty years of crawling maggots promised me freedom to steal my scales. Tell me cleanly right now... can you actually shatter this cursed dwarven iron?"',
            narration_display="Breaking out of besieged Caer-Londin through flooded river sluices to Caerleon Citadel, arcana engineer Aedan stops a dark-elf poison assassination, confronts the chained Crimson Lamia sovereign Seraphina sixty feet beneath the wells, and seals his Storm-Tether Pact with Tempest-Lynx Morwenna!",
            narration_tts="Breaking out of besieged Care-Lon-din through flooded river sluices to Care-lee-on Citadel, arcana engineer Ay-dan stops a dark-elf poison assassination, confronts the chained Crimson Lamia sovereign Seraphina sixty feet beneath the wells, and seals his Storm-Tether Pact with Tempest-Lynx Morwenna!",
            bridge_display="Your immersion enters Act 3 now in Volume 1, Episode 6 of Kingmaker System: Breakout to Caerleon and the Crimson Lamia. Breach the river docks and descend into Caerleon's subterranean aqueducts.",
            bridge_tts="Your immersion enters Act 3 now in Volume 1, Episode 6 of Kingmaker System: Breakout to Care-lee-on and the Crimson Lamia. Breach the river docks and descend into Care-lee-on's subterranean aqueducts.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (104, 124),
                "fallback_color": (24, 14, 24),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, holding a glowing sapphire white ash staff inside a vaulted subterranean limestone aqueduct. "
                    "MID-GROUND (BEHIND HIS SHOULDER): Regal crimson-haired Lamia Seraphina coiling glistening crimson-and-obsidian serpent scales out of glowing canal water. "
                    "High-contrast crimson ruby, electric sapphire, and molten-bronze palette --ar 16:9"
                ),
            },
        ],
    },
    7: {
        "ep_num": 7,
        "ep_title": "Outnumbered 16-to-1, He Drowned An Army!",
        "chapters_label": "Chapters 31-35",
        "start_chapter": 125,
        "end_chapter": 144,
        "tag_code": "vol1_ep07_p125_144",
        "novel_slug": "kingmaker-system-vol1-ep07",
        "video_title": "Outnumbered 16-to-1, He Drowned An Army! | Kingmaker System Vol. 1 Ep. 7 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 8!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 7 (Chapters 31-35) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "With five thousand rebel spears surrounding Caerleon Citadel, Aedan refuses to wait behind granite walls! "
            "Rappelling down the western cliffs at midnight with Sir Kay, Briar, and Morwenna, he incinerates King Lot's enchanted siege towers "
            "and winter grain wagons, unlocks Crimson Lamia Seraphina's dwarven blood-collar with Master Thrain's star-mithril key, "
            "and unleashes Caerleon's mountain flood-sluices to liquefy Bedegraine Valley beneath Lot's charging heavy cavalry!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 7:\n"
            "- Chapter 31: Ultimatum at the Gate\n"
            "- Chapter 32: Night Raid on the Supply Train\n"
            "- Chapter 33: The Mud-Trap of Bedegraine\n"
            "- Chapters 34-35: Guerrilla Ravine Counter-Offensive\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Aedan",
            dialogue_gender="Male",
            dialogue_voice="en-US-GuyNeural",
            dialogue_pitch="+1Hz",
            dialogue_display='"Morgan le Fay thinks she can poison our mountain wells from uphill? How considerate of her to hand us extra water pressure—Seraphina, FLUSH THE SLUICES!"',
            dialogue_tts='"Morgan le Fay thinks she can poison our mountain wells from uphill? How considerate of her to hand us extra water pressure... Seraphina, FLUSH THE SLUICES!"',
            narration_display="Outnumbered sixteen-to-one at Caerleon Citadel, arcana engineer Aedan incinerates King Lot's enchanted siege towers in a midnight cliff raid, unchains Crimson Lamia Seraphina, and unleashes mountain floodgates to drown an entire armored cavalry charge in the mud-trap of Bedegraine!",
            narration_tts="Outnumbered sixteen-to-one at Care-lee-on Citadel, arcana engineer Ay-dan incinerates King Lot's enchanted siege towers in a midnight cliff raid, unchains Crimson Lamia Seraphina, and unleashes mountain floodgates to drown an entire armored cavalry charge in the mud-trap of Bed-eh-grain!",
            bridge_display="Your immersion continues now in Volume 1, Episode 7 of Kingmaker System: Outnumbered Sixteen-to-One, He Drowned an Army. Witness the midnight raid and the Battle of Bedegraine.",
            bridge_tts="Your immersion continues now in Volume 1, Episode 7 of Kingmaker System: Outnumbered Sixteen-to-One, He Drowned an Army. Witness the midnight raid and the Battle of Bed-eh-grain.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (125, 144),
                "fallback_color": (28, 16, 14),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, intense low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, slamming his glowing sapphire white ash staff downward as translucent cyan LitRPG tactical grids flare around his fist. "
                    "MID-GROUND ACTION (BEHIND HIS SHOULDER): Roaring torrents of diverted aqueduct water and blazing orange-gold siege tower explosions erupting across a flooded mountain valley beneath Caerleon Citadel. "
                    "High-contrast electric sapphire, inferno orange, and crimson-slate palette --ar 16:9"
                ),
            },
        ],
    },
    8: {
        "ep_num": 8,
        "ep_title": "Void-Hounds & The Northern Coalition",
        "chapters_label": "Chapters 36-40",
        "start_chapter": 145,
        "end_chapter": 164,
        "tag_code": "vol1_ep08_p145_164",
        "novel_slug": "kingmaker-system-vol1-ep08",
        "video_title": "Mutated Void-Hounds & Shadow War! | Kingmaker System Vol. 1 Ep. 8 | Full LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR EPISODE 9!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 8 (Chapters 36-40) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "With King Lot's heavy cavalry bogged and routed at Bedegraine, Witch-Queen Morgan le Fay unleashes her mutated Abyssal Void-Hounds "
            "and corrupted dark-elf strike teams across the mountain ravines! Fighting alongside King Arthur, Crimson Lamia Seraphina, "
            "Oak-Dryad Briar, and Tempest-Lynx Morwenna, Aedan dismantles the rebel coalition's supply lines and prepares for the final confrontation "
            "against Morgan's corrupted Codex kernel!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 8:\n"
            "- Chapters 36-40: Mountain Ravine Ambushes, Coalition Collapse & Act IV Prelude\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Morgan le Fay",
            dialogue_gender="Female",
            dialogue_voice="en-US-AriaNeural",
            dialogue_pitch="-1Hz",
            dialogue_display='"Lot\'s wolf-packs fight for land taxes and salted beef—boring medieval dirt! My pets don\'t fear iron pikes when black fog rolls down the ravine!"',
            dialogue_tts='"Lot\'s wolf-packs fight for land taxes and salted beef... boring medieval dirt! My pets don\'t fear iron pikes when black fog rolls down the ravine!"',
            narration_display="As Witch-Queen Morgan le Fay unleashes mutated Abyssal Void-Hounds across the mountain passes, arcana engineer Aedan, King Arthur, and Crimson Lamia Seraphina spring lethal guerrilla traps to shatter the northern rebel coalition and march toward the heart of Logres!",
            narration_tts="As Witch-Queen Morgan le Fay unleashes mutated Abyssal Void-Hounds across the mountain passes, arcana engineer Ay-dan, King Arthur, and Crimson Lamia Seraphina spring lethal guerrilla traps to shatter the northern rebel coalition and march toward the heart of Logres!",
            bridge_display="Your immersion continues now in Volume 1, Episode 8 of Kingmaker System: Void-Hounds and the Northern Coalition. Enter the snow-choked ravines where shadow beasts meet runic engineering.",
            bridge_tts="Your immersion continues now in Volume 1, Episode 8 of Kingmaker System: Void-Hounds and the Northern Coalition. Enter the snow-choked ravines where shadow beasts meet runic engineering.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (145, 164),
                "fallback_color": (20, 14, 28),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, projecting glowing cyan barrier runes from his silver stylus. "
                    "BACKGROUND: Snow-choked mountain ravine at night lit by violet lightning and crimson magic clashing against emerald-and-blue leyline wards. "
                    "High-contrast electric sapphire, violet-magenta, and crimson-ruby palette --ar 16:9"
                ),
            },
        ],
    },
    9: {
        "ep_num": 9,
        "ep_title": "The Omega Vault & Planetary Firewall",
        "chapters_label": "Chapters 41-45",
        "start_chapter": 165,
        "end_chapter": 184,
        "tag_code": "vol1_ep09_p165_184",
        "novel_slug": "kingmaker-system-vol1-ep09",
        "video_title": "Merlin's Secret Vault & The Planetary Firewall! | Kingmaker System Vol. 1 Ep. 9 | LitRPG Audiobook",
        "desc_header": (
            "PRESS PLAY & HIT FOLLOW ON RUMBLE FOR THE VOLUME 1 FINALE (EPISODE 10)!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 9 (Chapters 41-45) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "Returning to Broceliande with his Level 20 Vault Key unlocked, Aedan descends into the ancient subterranean Omega Observatory Vault "
            "to decrypt Arch-Druid Merlin's final astral echo-log—uncovering the staggering truth behind Aethelon's planetary firewall and the "
            "Triple Leyline Nexus! Backed by a formal alliance with Lady Nimue of Avalon's Mist-Lake, Aedan prepares the ultimate system patch "
            "to counter Morgan le Fay's outer-planar void engine!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Full-Cast Voice Acting & Spatial SFX.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 9:\n"
            "- Chapters 41-45: Return to Broceliande, The Omega Observatory Vault & Avalon's Alliance\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Aedan",
            dialogue_gender="Male",
            dialogue_voice="en-US-GuyNeural",
            dialogue_pitch="+1Hz",
            dialogue_display='"Even from beyond the grave, Merlin locked the root documentation behind a Level 20 gate—time to see what the Omega Observatory Vault is really hiding!"',
            dialogue_tts='"Even from beyond the grave, Merlin locked the root documentation behind a Level 20 gate... time to see what the Omega Observatory Vault is really hiding!"',
            narration_display="Unlocking Arch-Druid Merlin's subterranean Omega Observatory Vault beneath Broceliande, arcana engineer Aedan decrypts the final astral echo-log, uncovers the secret of Aethelon's planetary firewall, and forges an alliance with Lady Nimue of Avalon ahead of the final showdown!",
            narration_tts="Unlocking Arch-Druid Merlin's subterranean Omega Observatory Vault beneath Bro-seh-lee-ahnd, arcana engineer Ay-dan decrypts the final astral echo-log, uncovers the secret of Ay-the-lon's planetary firewall, and forges an alliance with Lady Nimue of Avalon ahead of the final showdown!",
            bridge_display="Your immersion continues now in Volume 1, Episode 9 of Kingmaker System: The Omega Vault and Planetary Firewall. Unlock Merlin's deepest secrets before the Volume 1 Finale.",
            bridge_tts="Your immersion continues now in Volume 1, Episode 9 of Kingmaker System: The Omega Vault and Planetary Firewall. Unlock Merlin's deepest secrets before the Volume 1 Finale.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (165, 184),
                "fallback_color": (16, 24, 36),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, dramatic low-angle hero close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of dark-haired arcana engineer Aedan wearing a star-embroidered midnight-blue cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, projecting a massive three-dimensional golden-and-cyan holographic planetary grid from his silver stylus. "
                    "BACKGROUND: Ancient subterranean crystal observatory vault filled with glowing memory pillars and dwarven-elven brass astrolabes. "
                    "High-contrast celestial gold, electric cyan, and void-indigo palette --ar 16:9"
                ),
            },
        ],
    },
    10: {
        "ep_num": 10,
        "ep_title": "System Architect Vs. Witch-Queen! [Vol. 1 Finale]",
        "chapters_label": "Chapters 46-End",
        "start_chapter": 185,
        "end_chapter": 207,
        "tag_code": "vol1_ep10_p185_207",
        "novel_slug": "kingmaker-system-vol1-ep10",
        "video_title": "System Architect Vs. Witch-Queen! | Kingmaker System Vol. 1 Finale (Ep. 10) | LitRPG Audiobook",
        "desc_header": (
            "VOLUME 1 FINALE — PRESS PLAY & HIT FOLLOW ON RUMBLE FOR VOLUME 2!\n"
            "Kingmaker System (The Kingmaker's Codex) — Volume 1, Episode 10 (Chapters 46-End) | "
            "Original Full-Cast LitRPG & Progression Fantasy Audiobook!\n\n"
            "One clean systems architect. One corrupted Witch-Queen running forbidden blood-code! "
            "In the explosive Volume 1 Finale of Kingmaker System (The Kingmaker's Codex), Aedan clashes spell-for-spell against "
            "Witch-Queen Morgan le Fay in a high-stakes Administrator duel, compiles the Triple Leyline Nexus alongside High King Arthur, "
            "Briar, Morwenna, Seraphina, Sir Kay, and King Pellinore, crowns Arthur before all of Logres, and raises the white marble foundations of Camelot!\n\n"
            "AUDIO MASTER: Broadcast Standard (-14 LUFS) | Complete Uninterrupted Volume 1 Finale.\n\n"
            "==============================================\nCHAPTERS IN EPISODE 10 (VOL. 1 FINALE):\n"
            "- Chapters 46-End: The Administrator Duel, Compiling the Triple Leyline Nexus, Arthur's Coronation & Founding Camelot\n"
        ),
        "intro_hook": build_intro_hook(
            dialogue_speaker="Aedan",
            dialogue_gender="Male",
            dialogue_voice="en-US-GuyNeural",
            dialogue_pitch="+1Hz",
            dialogue_display='"Morgan le Fay thinks she can hijack Logres\'s planetary firewall with blood-runes—time to compile the Triple Leyline Nexus and raise Camelot!"',
            dialogue_tts='"Morgan le Fay thinks she can hijack Logres\'s planetary firewall with blood-runes... time to compile the Triple Leyline Nexus and raise Camelot!"',
            narration_display="In the explosive Volume 1 Finale of Kingmaker System, arcana systems architect Aedan clashes spell-for-spell against Witch-Queen Morgan le Fay, compiles the Triple Leyline Nexus, crowns High King Arthur before all of Logres, and raises the shining white marble foundations of Camelot!",
            narration_tts="In the explosive Volume 1 Finale of Kingmaker System, arcana systems architect Ay-dan clashes spell-for-spell against Witch-Queen Morgan le Fay, compiles the Triple Leyline Nexus, crowns High King Arthur before all of Logres, and raises the shining white marble foundations of Camelot!",
            bridge_display="Your immersion reaches the Volume 1 Finale now in Episode 10 of Kingmaker System: System Architect versus Witch-Queen. Witness the shattering of Morgan's corrupted firewall and the birth of Camelot.",
            bridge_tts="Your immersion reaches the Volume 1 Finale now in Episode 10 of Kingmaker System: System Architect versus Witch-Queen. Witness the shattering of Morgan's corrupted firewall and the birth of Camelot.",
        ),
        "blocks": [
            {
                "index": 1,
                "range": (185, 207),
                "fallback_color": (30, 22, 14),
                "prompt": (
                    "High-CTR 2D/2.5D painted digital LitRPG audiobook cover illustration in top-ranking Royal Road webnovel art style, "
                    "crisp hand-painted brushwork, heroic upward-angle close-up composition, strictly zero 3D photorealism and no text or letters, 16:9 widescreen. "
                    "DOMINANT FOREGROUND HERO (CENTER-RIGHT): Large three-quarter hero portrait of Kingmaker Aedan wearing a royal star-embroidered cloak "
                    "and brass-rimmed monocle with a blazing electric-sapphire eye, thrusting a luminous silver runic stylus into a glowing Triple Leyline Nexus sphere "
                    "as golden-and-cyan LitRPG System Administrator crowns and holographic citadel blueprints orbit his shoulders. "
                    "UPPER-RIGHT BACKGROUND: Radiant white marble towers of rising Camelot shining in triumphant sunrise gold while violet lightning shatters in the storm clouds behind him. "
                    "High-contrast sunrise gold, electric sapphire, and emerald-cyan palette --ar 16:9"
                ),
            },
        ],
    },
}


def build_episode_config(ep_spec: dict) -> dict:
    cfg = copy.deepcopy(BASE_CONFIG)
    tag = ep_spec["tag_code"]
    build_dir = f"build_kingmaker_system_{tag}"

    cfg["novel_slug"] = ep_spec["novel_slug"]
    cfg["start_chapter"] = ep_spec["start_chapter"]
    cfg["end_chapter"] = ep_spec["end_chapter"]
    cfg["intro_hook"] = ep_spec["intro_hook"]

    cfg["build_dir"] = build_dir
    cfg["final_audio"] = f"output_kingmaker_system_{tag}.mp3"
    cfg["final_video"] = f"final_kingmaker_system_{tag}.mp4"
    cfg["cover_image"] = f"cover_kingmaker_system_{tag}.jpg"
    cfg["timestamps_file"] = f"youtube_timestamps_kingmaker_system_{tag}.txt"
    cfg["subtitles_file"] = f"subtitles_kingmaker_system_{tag}.srt"
    cfg["payload_file"] = f"youtube_upload_payload_kingmaker_system_{tag}.json"

    cfg["video_title"] = ep_spec["video_title"]
    cfg["desc_header"] = ep_spec["desc_header"]
    cfg["blocks"] = ep_spec["blocks"]
    return cfg


async def main():
    total_start = time.time()
    print(f"=== KINGMAKER SYSTEM 10-EPISODE SEQUENTIAL RUNNER | Queue: {EPISODES_TO_RUN} ===", flush=True)

    for ep_num in EPISODES_TO_RUN:
        ep_spec = EPISODE_DEFINITIONS[ep_num]
        cfg = build_episode_config(ep_spec)
        purge_corrupt_cache(cfg["build_dir"])

        print("\n" + "=" * 72, flush=True)
        print(
            f"[START] Episode {ep_num:02d}: {ep_spec['ep_title']} ({ep_spec['chapters_label']}, "
            f"Pages {cfg['start_chapter']}-{cfg['end_chapter']}) -> {cfg['final_video']}",
            flush=True,
        )
        print("=" * 72 + "\n", flush=True)

        ep_start = time.time()
        try:
            await run_audiobook_pipeline(cfg)
            elapsed_min = (time.time() - ep_start) / 60.0
            print(
                f"\n[DONE] Episode {ep_num:02d} completed in {elapsed_min:.1f} min -> {cfg['final_video']}",
                flush=True,
            )
        except Exception as e:
            elapsed_min = (time.time() - ep_start) / 60.0
            print(
                f"\n[ERROR] Episode {ep_num:02d} failed after {elapsed_min:.1f} min: {e}",
                flush=True,
            )
            raise

    total_min = (time.time() - total_start) / 60.0
    print(f"\n=== ALL REQUESTED EPISODES ({EPISODES_TO_RUN}) FINISHED IN {total_min:.1f} MIN ===", flush=True)


if __name__ == "__main__":
    asyncio.run(main())