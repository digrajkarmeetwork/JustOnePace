#!/usr/bin/env python3
"""
make_reel.py — Build a vertical (9:16) Instagram Reel in "Style A":

    [ anime intro + hook text ]  ->  [ jump rope clip + DAY x/50 badge ]  ->  [ message card ]

Everything is rendered to 1080x1920, 30fps, with optional royalty-free music
mixed underneath. Designed for the "Just One Pace" 50-day jump rope challenge.

Examples
--------
# Real reel:
python3 tools/make_reel.py \
    --jump footage/jumprope/003_day3.mov \
    --anime footage/anime/onepiece_intro.mp4 \
    --day 3 --total 50 \
    --hook "CONSISTENCY > PERFECTION" \
    --message "Day 3 of 50. Fell off on day 9, started over. Not quitting." \
    --music assets/music/bg.mp3 \
    --out output/day03.mp4

# No footage yet? Prove the pipeline with synthetic placeholders:
python3 tools/make_reel.py --demo --day 3 --out output/demo.mp4
"""
import argparse
import os
import shlex
import subprocess
import sys
import tempfile

W, H, FPS = 1080, 1920, 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FILL = (
    f"scale={W}:{H}:force_original_aspect_ratio=increase,"
    f"crop={W}:{H},setsar=1,fps={FPS},format=yuv420p"
)


def run(cmd: list[str]):
    print("  $ " + " ".join(shlex.quote(c) for c in cmd[:6]) + " ...")
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0:
        print(res.stdout[-2500:])
        raise SystemExit(f"ffmpeg failed (exit {res.returncode})")


def drawtext(text_path: str, *, size: int, y: str, color="white",
             box=True, boxcolor="black@0.45", borderw=3, fade_in=None):
    """Build a single drawtext filter clause reading from a textfile."""
    parts = [
        f"drawtext=fontfile={FONT}",
        f"textfile={text_path}",
        "fontcolor=" + color,
        f"fontsize={size}",
        "x=(w-text_w)/2",
        f"y={y}",
        f"borderw={borderw}",
        "bordercolor=black@0.9",
        "line_spacing=12",
    ]
    if box:
        parts += ["box=1", f"boxcolor={boxcolor}", "boxborderw=28"]
    if fade_in is not None:
        # alpha ramps 0->1 over `fade_in` seconds
        parts.append(f"alpha='if(lt(t,{fade_in}),t/{fade_in},1)'")
    return ":".join(parts)


def write_textfile(tmp: str, name: str, text: str) -> str:
    path = os.path.join(tmp, name)
    with open(path, "w") as f:
        f.write(text)
    return path


def encode_args() -> list[str]:
    return [
        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart",
    ]


def make_segment(out: str, *, source: str | None, demo_label: str | None,
                 dur: float, start: float, vf_extra: list[str], tmp: str):
    """Render one normalized 9:16 segment (always with a stereo audio track)."""
    cmd = ["ffmpeg", "-y"]
    vf = FILL
    if source:
        cmd += ["-ss", str(start), "-t", str(dur), "-i", source]
        # ensure there is always an audio track
        cmd += ["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=44100:cl=stereo"]
        amap = ["-map", "0:v:0", "-map", "1:a:0?", "-shortest"]
        # prefer real audio if present
        amap = ["-filter_complex", "[0:a]apad[aa]", "-map", "0:v:0", "-map", "[aa]"] \
            if has_audio(source) else amap
    else:
        # synthetic placeholder background (demo / missing source)
        cmd += ["-f", "lavfi", "-t", str(dur),
                "-i", f"color=c=0x0b1e3d:s={W}x{H}:r={FPS}"]
        cmd += ["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=44100:cl=stereo"]
        amap = ["-map", "0:v:0", "-map", "1:a:0"]
        if demo_label:
            lbl = write_textfile(tmp, f"lbl_{os.path.basename(out)}.txt", demo_label)
            vf_extra = [drawtext(lbl, size=46, y="120", box=False, color="white@0.85")] + vf_extra

    full_vf = ",".join([vf] + [v for v in vf_extra if v])
    cmd += ["-vf", full_vf, "-t", str(dur)] + amap + encode_args() + [out]
    run(cmd)


def has_audio(path: str) -> bool:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
             "stream=index", "-of", "csv=p=0", path],
            stdout=subprocess.PIPE, text=True).stdout.strip()
        return bool(out)
    except Exception:
        return False


def probe_dur(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], stdout=subprocess.PIPE, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def main():
    ap = argparse.ArgumentParser(description="Build a Style-A jump rope reel.")
    ap.add_argument("--jump", help="jump rope video file")
    ap.add_argument("--anime", help="anime intro video file")
    ap.add_argument("--day", type=int, required=True)
    ap.add_argument("--total", type=int, default=50)
    ap.add_argument("--hook", default="CONSISTENCY > PERFECTION")
    ap.add_argument("--message",
                    default="Fell off on day 9. Started over. Not quitting.")
    ap.add_argument("--handle", default="", help="optional @handle shown on outro")
    ap.add_argument("--intro-dur", type=float, default=2.5)
    ap.add_argument("--outro-dur", type=float, default=3.0)
    ap.add_argument("--jump-max", type=float, default=20.0,
                    help="trim jump clip to at most this many seconds")
    ap.add_argument("--jump-start", type=float, default=0.0)
    ap.add_argument("--music", help="background music file (royalty-free)")
    ap.add_argument("--music-vol", type=float, default=0.25)
    ap.add_argument("--demo", action="store_true",
                    help="render with synthetic placeholders (no footage needed)")
    ap.add_argument("--out", default="output/reel.mp4")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="reel_")

    badge = f"DAY {args.day}/{args.total}"
    hook_f = write_textfile(tmp, "hook.txt", args.hook)
    badge_f = write_textfile(tmp, "badge.txt", badge)
    msg_f = write_textfile(tmp, "msg.txt", args.message)
    handle_f = write_textfile(tmp, "handle.txt", args.handle) if args.handle else None

    seg_paths = []

    # 1) Anime intro + hook
    intro = os.path.join(tmp, "1_intro.mp4")
    make_segment(
        intro,
        source=None if args.demo else args.anime,
        demo_label="ANIME INTRO\n(your One Piece / Solo Leveling clip)",
        dur=args.intro_dur, start=0.0,
        vf_extra=[drawtext(hook_f, size=92, y="(h-text_h)/2", fade_in=0.6,
                           boxcolor="black@0.35")],
        tmp=tmp)
    seg_paths.append(intro)

    # 2) Jump rope main + persistent DAY badge
    main_dur = args.jump_max
    if not args.demo and args.jump:
        main_dur = min(args.jump_max, max(1.0, probe_dur(args.jump) - args.jump_start))
    main = os.path.join(tmp, "2_main.mp4")
    make_segment(
        main,
        source=None if args.demo else args.jump,
        demo_label="JUMP ROPE FOOTAGE\n(pulled from your iCloud album)",
        dur=main_dur if args.demo else main_dur, start=args.jump_start,
        vf_extra=[drawtext(badge_f, size=64, y="90", boxcolor="0xff5a00@0.85")],
        tmp=tmp)
    seg_paths.append(main)

    # 3) Message outro card
    outro = os.path.join(tmp, "3_outro.mp4")
    extras = [
        drawtext(badge_f, size=70, y="h*0.30", boxcolor="0xff5a00@0.9"),
        drawtext(msg_f, size=58, y="h*0.45", box=False, fade_in=0.5),
    ]
    if handle_f:
        extras.append(drawtext(handle_f, size=44, y="h*0.85", box=False,
                               color="white@0.8"))
    make_segment(outro, source=None, demo_label=None,
                 dur=args.outro_dur, start=0.0, vf_extra=extras, tmp=tmp)
    seg_paths.append(outro)

    # Concatenate segments
    listfile = os.path.join(tmp, "list.txt")
    with open(listfile, "w") as f:
        for p in seg_paths:
            f.write(f"file '{p}'\n")
    concat = os.path.join(tmp, "concat.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
         "-c", "copy", concat])

    # Optional music bed
    if args.music and os.path.exists(args.music):
        total = sum(probe_dur(p) for p in seg_paths)
        run(["ffmpeg", "-y", "-i", concat,
             "-stream_loop", "-1", "-i", args.music,
             "-filter_complex",
             f"[1:a]volume={args.music_vol}[m];"
             f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
             "-map", "0:v", "-map", "[a]", "-t", str(total),
             *encode_args(), args.out])
    else:
        run(["ffmpeg", "-y", "-i", concat, "-c", "copy", args.out])

    dur = probe_dur(args.out)
    print(f"\n[✓] Reel ready: {args.out}  ({dur:.1f}s, {W}x{H})")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
