#!/usr/bin/env python3
"""Generate a wallpaper with a daily inspirational quote and set it as the
macOS desktop background.

Usage:
    python3 wallpaper_quote.py               # generate today's wallpaper and set it
    python3 wallpaper_quote.py --no-set      # just generate the image, don't set it
    python3 wallpaper_quote.py --date 2026-01-01   # preview a different day's quote
"""

import argparse
import datetime
import json
import plistlib
import re
import subprocess
import sys
import textwrap
import time
import urllib.parse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_DIR = Path(__file__).resolve().parent
QUOTES_PATH = REPO_DIR / "quotes.json"
OUTPUT_DIR = Path.home() / "Library" / "Application Support" / "DynamicWallpaper"
KEEP_DAYS = 7  # how many past wallpaper images to retain

# macOS (Ventura+) stores a separate wallpaper choice per Space/display here,
# so a single AppleScript "set desktop picture" call only updates whichever
# Space happens to be active. We patch every stored reference directly.
WALLPAPER_STORE = Path.home() / "Library/Application Support/com.apple.wallpaper/Store/Index.plist"
WALLPAPER_REF_PATTERN = re.compile(r"^file://.*/DynamicWallpaper/wallpaper.*\.png$")

DEFAULT_SIZE = (3840, 2160)  # scaled to fit whatever display macOS renders it on

# A handful of curated gradient palettes (top color, bottom color).
PALETTES = [
    ((17, 24, 39), (55, 65, 81)),      # slate
    ((15, 32, 39), (32, 58, 67)),      # deep teal
    ((44, 62, 80), (52, 73, 94)),      # midnight blue
    ((74, 20, 140), (106, 27, 154)),   # violet
    ((0, 51, 63), (0, 96, 100)),       # ocean
    ((69, 39, 160), (94, 53, 177)),    # indigo
    ((33, 33, 33), (66, 66, 66)),      # charcoal
    ((27, 94, 32), (56, 142, 60)),     # forest
    ((69, 90, 100), (96, 125, 139)),   # steel
    ((62, 39, 35), (93, 64, 55)),      # espresso
]

FONT_CANDIDATES_QUOTE = [
    "/System/Library/Fonts/Supplemental/Georgia Bold Italic.ttf",
    "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]
FONT_CANDIDATES_AUTHOR = [
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def load_quotes(path: Path = QUOTES_PATH) -> list:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def pick_quote(quotes: list, date: datetime.date) -> dict:
    """Deterministic pick so the quote is stable for a given calendar day
    but keeps changing day over day (only repeats once the list wraps)."""
    index = date.toordinal() % len(quotes)
    return quotes[index]


def pick_palette(date: datetime.date):
    return PALETTES[date.toordinal() % len(PALETTES)]


def load_font(candidates: list, size: int) -> ImageFont.FreeTypeFont:
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def get_screen_resolution() -> tuple:
    """Best-effort screen resolution lookup; falls back to DEFAULT_SIZE."""
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPDisplaysDataType"], text=True, timeout=5
        )
        for line in out.splitlines():
            line = line.strip()
            if "Resolution:" in line:
                # e.g. "Resolution: 3024 x 1964 Retina"
                parts = line.replace("Resolution:", "").strip().split()
                width, height = int(parts[0]), int(parts[2])
                return (width, height)
    except Exception:
        pass
    return DEFAULT_SIZE


def make_gradient(size: tuple, top_color: tuple, bottom_color: tuple) -> Image.Image:
    width, height = size
    base = Image.new("RGB", (1, height), color=0)
    draw = ImageDraw.Draw(base)
    for y in range(height):
        t = y / max(height - 1, 1)
        r = int(top_color[0] + (bottom_color[0] - top_color[0]) * t)
        g = int(top_color[1] + (bottom_color[1] - top_color[1]) * t)
        b = int(top_color[2] + (bottom_color[2] - top_color[2]) * t)
        draw.point((0, y), fill=(r, g, b))
    return base.resize((width, height))


def wrap_text_to_width(text: str, font: ImageFont.FreeTypeFont, draw: ImageDraw.ImageDraw, max_width: int) -> list:
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_wallpaper(quote: dict, size: tuple, palette: tuple) -> Image.Image:
    width, height = size
    top_color, bottom_color = palette
    image = make_gradient(size, top_color, bottom_color)
    draw = ImageDraw.Draw(image, "RGBA")

    max_text_width = int(width * 0.6)
    quote_font_size = width // 32
    quote_font = load_font(FONT_CANDIDATES_QUOTE, quote_font_size)

    lines = wrap_text_to_width(f"“{quote['text']}”", quote_font, draw, max_text_width)
    # Shrink font until we're not using an absurd number of lines.
    while len(lines) > 6 and quote_font_size > 24:
        quote_font_size -= 4
        quote_font = load_font(FONT_CANDIDATES_QUOTE, quote_font_size)
        lines = wrap_text_to_width(f"“{quote['text']}”", quote_font, draw, max_text_width)

    line_height = int(quote_font_size * 1.35)
    author_font = load_font(FONT_CANDIDATES_AUTHOR, quote_font_size // 2)
    author_text = f"— {quote['author']}"

    block_height = line_height * len(lines) + int(quote_font_size * 1.5)
    start_y = (height - block_height) // 2

    # Soft translucent panel behind the text for legibility.
    panel_padding_x, panel_padding_y = 80, 60
    text_widths = [draw.textbbox((0, 0), line, font=quote_font)[2] for line in lines]
    author_bbox = draw.textbbox((0, 0), author_text, font=author_font)
    panel_width = max(max(text_widths, default=0), author_bbox[2]) + panel_padding_x * 2
    panel_height = block_height + panel_padding_y * 2
    panel_x0 = (width - panel_width) // 2
    panel_y0 = start_y - panel_padding_y
    draw.rounded_rectangle(
        [panel_x0, panel_y0, panel_x0 + panel_width, panel_y0 + panel_height],
        radius=32,
        fill=(0, 0, 0, 90),
    )

    y = start_y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=quote_font)
        x = (width - (bbox[2] - bbox[0])) // 2
        draw.text((x + 2, y + 2), line, font=quote_font, fill=(0, 0, 0, 120))
        draw.text((x, y), line, font=quote_font, fill=(255, 255, 255, 255))
        y += line_height

    y += int(quote_font_size * 0.3)
    bbox = draw.textbbox((0, 0), author_text, font=author_font)
    x = (width - (bbox[2] - bbox[0])) // 2
    draw.text((x, y), author_text, font=author_font, fill=(230, 230, 230, 230))

    return image.convert("RGB")


def cleanup_old_wallpapers(directory: Path, keep_days: int = KEEP_DAYS) -> None:
    cutoff = datetime.date.today().toordinal() - keep_days
    for path in directory.glob("wallpaper_*.png"):
        try:
            date_str = path.stem.removeprefix("wallpaper_")
            file_date = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
            if file_date.toordinal() < cutoff:
                path.unlink()
        except ValueError:
            continue


def patch_wallpaper_store(image_path: Path) -> int:
    """Rewrite every stored wallpaper reference (one per Space + per
    display) to point at image_path, preserving everything else in the
    store (background color, placement, etc.)."""
    if not WALLPAPER_STORE.exists():
        return 0

    with open(WALLPAPER_STORE, "rb") as f:
        fmt = plistlib.FMT_BINARY if f.read(8).startswith(b"bplist") else plistlib.FMT_XML

    with open(WALLPAPER_STORE, "rb") as f:
        data = plistlib.load(f)

    new_url = "file://" + urllib.parse.quote(str(image_path))
    count = 0

    def walk(obj):
        nonlocal count
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, str) and WALLPAPER_REF_PATTERN.match(value):
                    obj[key] = new_url
                    count += 1
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(data)

    if count:
        with open(WALLPAPER_STORE, "wb") as f:
            plistlib.dump(data, f, fmt=fmt)

    return count


def set_desktop_wallpaper(image_path: Path) -> None:
    script = f'''
    tell application "System Events"
        set thePath to POSIX file "{image_path}"
        repeat with d in desktops
            set picture of d to thePath
        end repeat
    end tell
    '''
    subprocess.run(["osascript", "-e", script], check=True)

    # On macOS 13+ (Ventura and later), each Space/display stores its own
    # wallpaper choice in a private plist and is rendered by WallpaperAgent,
    # which caches the image in memory. AppleScript alone only ever updates
    # whichever Space is currently active, leaving the rest stale (and if
    # the previously referenced file no longer exists, those Spaces fall
    # back to a default stock wallpaper). So: stop the agent, patch every
    # stored reference directly, then restart it to force a full reload.
    subprocess.run(["killall", "WallpaperAgent"], check=False)
    time.sleep(1)
    patch_wallpaper_store(image_path)
    time.sleep(1)
    subprocess.run(["killall", "WallpaperAgent"], check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=str, default=None, help="YYYY-MM-DD, defaults to today")
    parser.add_argument("--output", type=str, default=None, help="Where to save the generated image (defaults to a date-stamped file, so macOS reliably picks up the change)")
    parser.add_argument("--no-set", action="store_true", help="Generate the image but don't set it as wallpaper")
    args = parser.parse_args()

    date = datetime.date.today()
    if args.date:
        date = datetime.datetime.strptime(args.date, "%Y-%m-%d").date()

    quotes = load_quotes()
    quote = pick_quote(quotes, date)
    palette = pick_palette(date)
    size = get_screen_resolution()

    image = render_wallpaper(quote, size, palette)

    if args.output:
        output_path = Path(args.output)
    else:
        output_path = OUTPUT_DIR / f"wallpaper_{date.isoformat()}.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, "PNG")
    print(f"Saved wallpaper for {date.isoformat()} -> {output_path}")
    print(f"  “{quote['text']}” — {quote['author']}")

    if not args.no_set:
        set_desktop_wallpaper(output_path)
        print("Desktop wallpaper updated.")
        cleanup_old_wallpapers(OUTPUT_DIR)


if __name__ == "__main__":
    sys.exit(main())
