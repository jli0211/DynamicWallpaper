# DynamicWallpaper

Changes your macOS desktop wallpaper every day to a new inspirational quote,
rendered on a soft gradient background.

## Quick start

```bash
./install.sh
```

This creates a virtual environment, installs Pillow, generates today's
wallpaper immediately, and registers a `launchd` agent that regenerates it
every day at 9:00 AM (and again each time you log in).

## Manual usage

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python3 wallpaper_quote.py            # generate and set today's wallpaper
python3 wallpaper_quote.py --no-set   # just generate the image, don't set it
python3 wallpaper_quote.py --date 2026-01-01   # preview a different day's quote
```

Generated images are saved to
`~/Library/Application Support/DynamicWallpaper/wallpaper.png`.

## How it works

- `quotes.json` holds the quote/author pairs. The quote for a given day is
  picked deterministically from the calendar date, so it's stable throughout
  the day but changes every day.
- `wallpaper_quote.py` renders the quote onto a gradient background sized to
  your display resolution and sets it via `osascript`/System Events.
- `install.sh` + `scripts/*.plist.template` wire it up to run automatically
  via `launchd`.

## Customizing

- Add or edit quotes in [quotes.json](quotes.json).
- Add/adjust gradient color pairs in `PALETTES` in
  [wallpaper_quote.py](wallpaper_quote.py).
- Change the daily run time by editing `StartCalendarInterval` in
  [scripts/com.jacquelineli.dynamicwallpaper.plist.template](scripts/com.jacquelineli.dynamicwallpaper.plist.template)
  and re-running `./install.sh`.

## Uninstall

```bash
launchctl unload ~/Library/LaunchAgents/com.jacquelineli.dynamicwallpaper.plist
rm ~/Library/LaunchAgents/com.jacquelineli.dynamicwallpaper.plist
```
