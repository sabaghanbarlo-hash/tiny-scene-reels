# Tiny Scene Reels

Vertical (9:16) animated **scene** videos for Instagram Reels and YouTube Shorts, for **Tiny French** (Adrien & Marinette) and **Tiny Japanese** (Mika & Alex).

This is a *new, additional* format. It does not replace the existing Reels/Shorts generators and does not touch their repos: `fr/` and `jp/` are copies of the story engines (rigged characters, props, eating/drinking, walking, weather) from `tiny-french-youtube` and `tiny-japanese-youtube`.

## Layout of a video
Brand pill and hook title on top, the animated scene as a wide strip in the middle, a big caption card under it (target language, pronunciation or romaji, English), then a short recap of the key phrases and a call to action.

## Make a video
1. Add a directed script in `scenes/fr/` or `scenes/jp/` (same format as the story scripts, see `fr/story/DIRECTING.md` / `jp/story/DIRECTING.md`; only `[story]` and `[vocab]` are used, the first 4 vocab lines become the recap).
2. Actions -> **Render scene reel** -> Run workflow, with `engine` (`fr` or `jp`) and the script path (for example `fr/01-ice-cream.txt`).
3. Download the `scene-reel` artifact (MP4 + cover). `preview-frames` has a few quick still frames.

Locally: `pip install -r fr/requirements.txt`, ffmpeg, then `python scene_reel.py fr scenes/fr/01-ice-cream.txt -o output`.
