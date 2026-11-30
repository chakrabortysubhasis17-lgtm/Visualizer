import os
import re
import sys
import time
import copy
import shutil
import asyncio
import importlib.util
import subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from media_utils import (
    synthesize_line_record,
    get_audio_duration,
    verify_ffmpeg_installation,
    prepare_sfx_assets,
)

# =====================================================================
# 1. PATHS & RUNNER CONFIG LOADER (Supports Both Runner Types)
# =====================================================================
# Type A (Single-CONFIG runner): r"D:\Projects\visualer\taming_my_monster_girl_harem_51_100.py"
# Type B (Multi-episode runner): r"D:\Projects\visualer\run_kingmaker_vol1_10_episodes.py"
RUNNER_PATH = r"D:\Projects\visualer\run_kingmaker_vol1_10_episodes.py"
EPISODE_NUM = 1

IMAGE_PATH = r"D:\Projects\visualer\thumbs.png"

# Only pull Beat 1a (dialogue hook) and Beat 1b (story teaser) from the runner config
HOOK_BEAT_IDS = ["intro_01a_dialogue", "intro_01b_narration"]

# Concise spoken + Zone C captioned Follow CTA appended right after Beat 1a & 1b
REEL_FOLLOW_CTA_BEAT = {
    "line_id": "reel_follow_beingabong_cta",
    "speaker": "Narrator",
    "gender": "Neutral",
    "line_type": "Narration",
    "pitch_tier": "engaged_alert",
    "lung_reset": False,
    "rate": "+2%",
    "pause_duration": 0.35,
    "display_text": "Follow Beingabong on Facebook now for full episodes of this saga and many more stories!",
    "tts_text": "Follow Beingabong on Facebook now for full episodes of this saga and many more stories!",
    "text": "Follow Beingabong on Facebook now for full episodes of this saga and many more stories!",
    "voice": "en-US-ChristopherNeural",
    "pitch": "-2Hz",
    "sfx": "interface",
    "bgm_mood": "wonder",
}

IMAGE_PATH = r"D:\Projects\visualer\thumbs.png"
OUT_DIR = r"D:\Projects\visualer\facebook_reels_custom"
OUT_REEL_NAME = "reel_beingabong_custom_cta.mp4"

REEL_W = 1080
REEL_H = 1920
REEL_FPS = 30
MAX_REEL_SEC = 59.0

# Top Header (y=130..335)
HOOK_LINE_1 = "Why Is He Hacking"
HOOK_LINE_2_PRE = "Ancient  "
HOOK_LINE_2_RED = "Magic"
HOOK_LINE_2_POST = " ?"
SUB_BRAND = "BEINGABONG • FULL AUDIOBOOK"

# Zone F (y=385..505 — between top header and center 16:9 image)
ZONE_F_PRE = "Follow  "
ZONE_F_RED = "Beingabong"
ZONE_F_POST = "  for Full Episodes"

# Zone T (y=1220..1335 — between center 16:9 image and Zone C black caption box)
ZONE_T_PRE = "Turn On  "
ZONE_T_RED = "The Volume"

# Bottom CTA Bar (y=1565..1657 — below Zone C captions)
BOTTOM_CTA_PRE = "FOLLOW  "
BOTTOM_CTA_RED = "BEINGABONG"
BOTTOM_CTA_POST = "  ON FACEBOOK"


def load_intro_hook_from_runner(runner_path: str, ep_num: int = 1) -> tuple[list, dict]:
    """
    Loads Beat 1a and Beat 1b dynamically from either runner architecture:
      - Type 1: Single-episode runner exposing top-level `CONFIG = {"intro_hook": [...]}`
      - Type 2: Multi-episode runner exposing `EPISODE_DEFINITIONS[ep_num]["intro_hook"]`
    Then appends REEL_FOLLOW_CTA_BEAT ("Follow Beingabong for full episodes").
    """
    if not runner_path or not os.path.isfile(runner_path):
        raise FileNotFoundError(f"Runner script not found: {runner_path}")

    spec = importlib.util.spec_from_file_location("dynamic_episode_runner", runner_path)
    if not spec or not spec.loader:
        raise RuntimeError(f"Unable to load module spec from: {runner_path}")

    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    resolved_cfg = {}
    hook_rows = None

    if hasattr(mod, "CONFIG") and isinstance(mod.CONFIG, dict):
        resolved_cfg = copy.deepcopy(mod.CONFIG)
        hook_rows = resolved_cfg.get("intro_hook")
        print(f"[Runner Loader] Detected Type-1 single-CONFIG runner: {os.path.basename(runner_path)}", flush=True)

    elif hasattr(mod, "EPISODE_DEFINITIONS") and isinstance(mod.EPISODE_DEFINITIONS, dict):
        ep_defs = mod.EPISODE_DEFINITIONS
        if ep_num not in ep_defs:
            raise KeyError(f"Episode {ep_num} not found in EPISODE_DEFINITIONS (available: {list(ep_defs.keys())})")
        ep_spec = ep_defs[ep_num]
        if hasattr(mod, "build_episode_config") and callable(mod.build_episode_config):
            resolved_cfg = mod.build_episode_config(ep_spec)
        else:
            resolved_cfg = copy.deepcopy(ep_spec)
        hook_rows = resolved_cfg.get("intro_hook")
        print(
            f"[Runner Loader] Detected Type-2 multi-episode runner: {os.path.basename(runner_path)} (Ep {ep_num})",
            flush=True,
        )
    else:
        raise ValueError(
            f"Unsupported runner format in '{runner_path}': expected top-level 'CONFIG' or 'EPISODE_DEFINITIONS'."
        )

    if not hook_rows or not isinstance(hook_rows, list):
        raise ValueError(f"No valid 'intro_hook' list found in '{runner_path}' (Ep {ep_num}).")

    rows_out = []
    for raw_row in hook_rows:
        lid = str(raw_row.get("line_id", ""))
        if lid in HOOK_BEAT_IDS:
            rows_out.append(copy.deepcopy(raw_row))

    if not rows_out:
        raise ValueError(f"Beats {HOOK_BEAT_IDS} not found in intro_hook of '{runner_path}'.")

    rows_out.append(copy.deepcopy(REEL_FOLLOW_CTA_BEAT))
    return rows_out, resolved_cfg


def _find_font_path() -> str:
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\seguib.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return ""


def _escape_drawtext(text: str) -> str:
    s = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    s = s.replace("%", "\\%").replace("[", "\\[").replace("]", "\\]")
    return s


def _escape_subtitles_path(path: str) -> str:
    p = os.path.abspath(path).replace("\\", "/").replace(":", "\\:")
    return p.replace("'", "\\'")


def _fmt_ass_ts(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = min(int(round((sec - int(sec)) * 100)), 99)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _wrap_ass_lines(text: str, max_chars: int = 36) -> list:
    words = re.sub(r"\s+", " ", (text or "")).strip().split()
    if not words:
        return []
    out, cur, cur_len = [], [], 0
    for w in words:
        add = len(w) + (1 if cur else 0)
        if cur_len + add > max_chars and cur:
            out.append(" ".join(cur))
            cur, cur_len = [w], len(w)
        else:
            cur.append(w)
            cur_len += add
    if cur:
        out.append(" ".join(cur))
    return [r"\N".join(out[i : i + 2]) for i in range(0, len(out), 2)]


def _build_zone_c_ass(hook_items: list, final_dur: float, out_ass: str) -> str:
    """
    Builds non-overlapping 1080x1920 .ass white captions for Beat 1a + 1b + Follow CTA
    anchored inside Zone C (y=1395..1555).
    """
    raw_cues = []
    cursor = 0.0
    for txt, dur in hook_items:
        if cursor >= final_dur:
            break
        clean = (txt or "").strip()
        if not clean:
            cursor += dur
            continue
        avail = min(dur, final_dur - cursor)
        blocks = _wrap_ass_lines(clean, max_chars=36)
        if not blocks:
            cursor += dur
            continue
        total_chars = sum(len(b.replace(r"\N", "")) for b in blocks) or 1
        sub_cur = cursor
        for idx, blk in enumerate(blocks):
            ratio = len(blk.replace(r"\N", "")) / total_chars
            seg_d = avail * ratio if idx < len(blocks) - 1 else (cursor + avail - sub_cur)
            seg_d = max(0.4, seg_d)
            raw_cues.append((sub_cur, min(sub_cur + seg_d, final_dur), blk))
            sub_cur += seg_d
        cursor += dur

    # Strictly clamp timestamps so two cues never overlap
    cues = []
    prev_end = 0.0
    for st, en, body in raw_cues:
        st = max(st, prev_end + 0.02)
        en = min(en, final_dur)
        if en - st < 0.25:
            continue
        cues.append((st, en, body))
        prev_end = en

    ass_header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {REEL_W}\n"
        f"PlayResY: {REEL_H}\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: ZoneC,Arial,44,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        "1,0,0,0,100,100,0,0,1,2,0,5,40,40,0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    print("\n--- ZONE C WHITE SUBTITLES TO BURN ---", flush=True)
    events = []
    for idx, (st, en, body) in enumerate(cues, 1):
        print(f"  [{idx:02d}] {st:05.2f}s - {en:05.2f}s | {body.replace(r'\\N', ' / ')}", flush=True)
        events.append(f"Dialogue: 0,{_fmt_ass_ts(st)},{_fmt_ass_ts(en)},ZoneC,,0,0,0,,{{\\pos(540,1475)}}{body}")
    print("--------------------------------------\n", flush=True)

    with open(out_ass, "w", encoding="utf-8") as f:
        f.write(ass_header + "\n".join(events) + "\n")
    return out_ass


def _centered_accent_drawtext(
    pre: str,
    red: str,
    post: str,
    fontsize: int,
    y_pos: int,
    font_opt: str,
    adv_ratio: float = 0.58,
) -> str:
    adv = fontsize * adv_ratio
    w_pre = len(pre) * adv
    w_red = len(red) * adv
    w_post = len(post) * adv
    total_w = int(w_pre + w_red + w_post)

    x_start = f"(w-{total_w})/2"
    parts = []
    if pre:
        parts.append(
            f"drawtext=text='{_escape_drawtext(pre)}'{font_opt}:fontsize={fontsize}:fontcolor=0xFFFFFF:"
            f"x={x_start}:y={y_pos}"
        )
    if red:
        parts.append(
            f"drawtext=text='{_escape_drawtext(red)}'{font_opt}:fontsize={fontsize}:fontcolor=0xEF4444:"
            f"x=({x_start}+{int(w_pre)}):y={y_pos}"
        )
    if post:
        parts.append(
            f"drawtext=text='{_escape_drawtext(post)}'{font_opt}:fontsize={fontsize}:fontcolor=0xFFFFFF:"
            f"x=({x_start}+{int(w_pre + w_red)}):y={y_pos}"
        )
    return ",".join(parts)


def _build_layout_filters(font_opt: str, ass_path_esc: str) -> str:
    top_l2 = _centered_accent_drawtext(HOOK_LINE_2_PRE, HOOK_LINE_2_RED, HOOK_LINE_2_POST, 54, 248, font_opt, 0.58)
    zone_f = _centered_accent_drawtext(ZONE_F_PRE, ZONE_F_RED, ZONE_F_POST, 40, 425, font_opt, 0.56)
    zone_t = _centered_accent_drawtext(ZONE_T_PRE, ZONE_T_RED, "", 42, 1260, font_opt, 0.56)
    bot_cta = _centered_accent_drawtext(BOTTOM_CTA_PRE, BOTTOM_CTA_RED, BOTTOM_CTA_POST, 34, 1590, font_opt, 0.62)

    return (
        f"drawbox=x=0:y=130:w=iw:h=205:color=0x000000@1.0:t=fill,"
        f"drawtext=text='{_escape_drawtext(SUB_BRAND)}'{font_opt}:fontsize=22:fontcolor=0xA1A1AA:"
        f"x=(w-text_w)/2:y=142,"
        f"drawtext=text='{_escape_drawtext(HOOK_LINE_1)}'{font_opt}:fontsize=54:fontcolor=0xFFFFFF:"
        f"x=(w-text_w)/2:y=178,"
        f"{top_l2},"
        f"drawbox=x=40:y=385:w=iw-80:h=120:color=0x000000@0.88:t=fill,"
        f"{zone_f},"
        f"drawbox=x=140:y=1220:w=iw-280:h=115:color=0x000000@0.88:t=fill,"
        f"{zone_t},"
        f"drawbox=x=0:y=1395:w=iw:h=160:color=0x000000@1.0:t=fill,"
        f"ass='{ass_path_esc}',"
        f"drawbox=x=0:y=1565:w=iw:h=92:color=0x000000@1.0:t=fill,"
        f"{bot_cta}"
    )


async def main():
    t_start = time.time()

    if not verify_ffmpeg_installation():
        raise RuntimeError("ffmpeg and ffprobe must be installed and on PATH.")

    intro_hook_rows, _runner_cfg = load_intro_hook_from_runner(RUNNER_PATH, EPISODE_NUM)

    if not os.path.isfile(IMAGE_PATH):
        raise FileNotFoundError(f"Missing IMAGE_PATH: {IMAGE_PATH}")

    work_dir = os.path.join(OUT_DIR, "_work")
    os.makedirs(work_dir, exist_ok=True)
    sfx_dir = await asyncio.to_thread(prepare_sfx_assets, work_dir)
    sem = asyncio.Semaphore(4)
    print(
        f"[Step 1/5 DONE] Loaded Beat 1a + 1b + Follow Beingabong CTA ({len(intro_hook_rows)} lines) & verified image.",
        flush=True,
    )

    # 1. Synthesize Beat 1a, Beat 1b, and the Follow Beingabong CTA
    hook_segs, hook_subs = [], []
    tasks = []
    for idx, r in enumerate(intro_hook_rows):
        lid = r.get("line_id") or f"hook_{idx:02d}"
        sp = os.path.join(work_dir, f"{lid}.mp3")
        hook_segs.append(sp)
        tasks.append(synthesize_line_record(r, sp, sem, sfx_dir=sfx_dir))
    await asyncio.gather(*tasks)

    valid_hook_segs = []
    for sp, r in zip(hook_segs, intro_hook_rows):
        if os.path.isfile(sp) and os.path.getsize(sp) > 300:
            d = await get_audio_duration(sp)
            valid_hook_segs.append(sp)
            disp = r.get("display_text") or r.get("text") or ""
            hook_subs.append((disp, d))

    hook_list = os.path.join(work_dir, "hook_concat.txt")
    with open(hook_list, "w", encoding="utf-8") as f:
        for sp in valid_hook_segs:
            f.write(f"file '{os.path.abspath(sp).replace(os.sep, '/')}'\n")

    raw_audio = os.path.join(work_dir, "hook_raw.mp3")
    await asyncio.to_thread(
        subprocess.run,
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", hook_list,
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            raw_audio,
        ],
        check=True,
    )

    raw_dur = await get_audio_duration(raw_audio)
    final_dur = min(MAX_REEL_SEC, max(5.0, raw_dur))
    final_audio = os.path.join(work_dir, "final_audio.mp3")
    await asyncio.to_thread(
        subprocess.run,
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", raw_audio,
            "-t", f"{final_dur:.3f}",
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=7",
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            final_audio,
        ],
        check=True,
    )
    total_frames = max(30, int(round(final_dur * REEL_FPS)))
    print(f"[Step 2/5 DONE] Synthesized & mastered hook-only audio ({final_dur:.2f}s).", flush=True)

    # 2. Build smooth zoompan foreground visual from IMAGE_PATH across the full Reel
    fg_video = os.path.join(work_dir, "fg_video.mp4")
    await asyncio.to_thread(
        subprocess.run,
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-t", f"{final_dur + 0.3:.3f}", "-i", IMAGE_PATH,
            "-vf", (
                f"scale=2400:-1:flags=lanczos,"
                f"zoompan=z='min(zoom+0.0005,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={total_frames}:s=1080x608:fps={REEL_FPS},format=yuv420p"
            ),
            "-t", f"{final_dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-r", str(REEL_FPS),
            "-pix_fmt", "yuv420p", "-an",
            fg_video,
        ],
        check=True,
    )
    print("[Step 3/5 DONE] Built smooth zoompan cover visual.", flush=True)

    # 3. Build & print non-overlapping Zone C white ASS subtitles
    merged_ass = os.path.join(work_dir, "zone_c_captions.ass")
    _build_zone_c_ass(hook_subs, final_dur, merged_ass)
    print("[Step 4/5 DONE] Built and printed Zone C white ASS captions.", flush=True)

    # 4. Composite final 9:16 Reel
    font_opt = ""
    font_path = _find_font_path()
    if font_path:
        font_opt = f":fontfile='{_escape_subtitles_path(font_path)}'"

    out_path = os.path.join(OUT_DIR, OUT_REEL_NAME)
    layout_chain = _build_layout_filters(font_opt, _escape_subtitles_path(merged_ass))

    vf_final = (
        f"[0:v]scale={REEL_W}:{REEL_H}:force_original_aspect_ratio=increase,"
        f"crop={REEL_W}:{REEL_H},boxblur=24:4,eq=brightness=-0.18[bg];"
        f"[bg][1:v]overlay=(W-w)/2:(H-h)/2-90:shortest=1,"
        f"{layout_chain},"
        f"format=yuv420p[outv]"
    )

    await asyncio.to_thread(
        subprocess.run,
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-t", f"{final_dur + 0.5:.3f}", "-i", IMAGE_PATH,
            "-i", fg_video,
            "-i", final_audio,
            "-filter_complex", vf_final,
            "-map", "[outv]", "-map", "2:a:0",
            "-t", f"{final_dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-r", str(REEL_FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-movflags", "+faststart",
            out_path,
        ],
        check=True,
    )

    shutil.rmtree(work_dir, ignore_errors=True)
    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"[Step 5/5 DONE] Final Reel rendered in {time.time() - t_start:.1f}s ({size_mb:.1f} MB): {out_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
