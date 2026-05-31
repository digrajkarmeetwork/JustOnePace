# Just One Pace — 50-Day Jump Rope Reel Maker 🪢

Turn your raw daily jump rope clips into vertical (9:16) Instagram Reels in
**Style A**: anime intro + hook → your jump rope footage with a `DAY x/50`
badge → a message card. No paid tools, no Apple password required.

## How it works

```
iCloud Shared Album ──► tools/fetch_icloud_album.py ──► footage/jumprope/*.mov
your anime clips ───────────────────────────────────► footage/anime/*.mp4
                                                              │
                                            tools/make_reel.py ▼
                                                       output/dayNN.mp4  ──► Instagram
```

## 1. Get your jump rope videos out of iCloud (safe, no login)

The fetcher uses Apple's **public Shared Album** API. It never sees your Apple
ID, password, or 2FA code.

On your iPhone:
1. **Photos** → select your jump rope videos → **Share** → **Add to Shared Album**
   → **New Shared Album** → name it `JumpRope` → **Post**.
2. **Albums** tab → open `JumpRope` → tap the **people icon** → turn on
   **Public Website**.
3. Tap **Share Link** and copy it (looks like
   `https://www.icloud.com/sharedalbum/#B0Abc...`).

Then:
```bash
pip install requests
python3 tools/fetch_icloud_album.py "https://www.icloud.com/sharedalbum/#B0Abc..." \
    --out footage/jumprope --videos-only
```

> On a Mac you can instead auto-export straight from the Photos library with
> [`osxphotos`](https://github.com/RhetTbull/osxphotos) — also no credentials.

## 2. Add anime clips (you supply these)

Drop your own One Piece / Solo Leveling clips into `footage/anime/`. Use clips
you have the right to use; for music, prefer royalty-free tracks (e.g. YouTube
Audio Library, Pixabay) so Instagram doesn't mute the reel.

## 3. Build the reel

```bash
python3 tools/make_reel.py \
    --jump   footage/jumprope/003_*.mov \
    --anime  footage/anime/onepiece.mp4 \
    --day 3 --total 50 \
    --hook    "CONSISTENCY > PERFECTION" \
    --message "Day 3 of 50. Fell off on day 9, started over. Not quitting." \
    --music   assets/music/bg.mp3 \
    --handle  "@yourhandle" \
    --out output/day03.mp4
```

No footage yet? Render a placeholder preview:
```bash
python3 tools/make_reel.py --demo --day 3 --out output/demo.mp4
```

### Useful options
| flag | meaning |
|------|---------|
| `--jump-max` | trim jump clip to N seconds (default 20) |
| `--jump-start` | skip the first N seconds of the jump clip |
| `--intro-dur` / `--outro-dur` | section lengths |
| `--music-vol` | background music volume (0–1) |

## Requirements
- `ffmpeg` + `ffprobe`
- Python 3.10+ with `requests`
- DejaVu fonts (`fonts-dejavu-core`) or edit `FONT` in `make_reel.py`

Output is 1080×1920, H.264 + AAC, `+faststart` — ready to upload to Instagram.
