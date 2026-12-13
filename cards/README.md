# Cards: new Reel / Short / carousel formats

Two renderers that reuse the channel's own story engine (Mika & Alex, their voices, fonts and colours):

| Script header | Renderer | Output |
|---|---|---|
| `format: card` | `cards/card_reel.py` | 9:16 mp4 + jpg cover (Reels and Shorts) |
| `format: post` | `cards/card_post.py` | 1080x1350 JPEG carousel (Instagram image post) + caption |

## Reel types (`type:` line)
- `compound`: parts that join into a new word (kanji 山 + 石 = 岩, French gratte + ciel = gratte-ciel)
- `quiz`: "How do you say ...?" with 3 choices and the answer
- `thisis`: "What's this?" with a picture, then the word
- `twist`: the logical guess vs the real reading, then more words with the same trick

See `cards/samples/` for one finished script of each type. Word lines are `text | reading | romaji | meaning`
(romaji is filled in automatically for Japanese when left out).

## Carousel posts
See `cards/posts/jp/adventure-words.txt`. Themes: adventure, sports, school, ninja, cooking, magic, detective, mecha,
bakery, fairytale, seaside, daily. The look is anime-inspired, but only the channel's own characters appear:
no characters, titles or logos from real anime or cartoons.

## Try it
```
python cards/card_reel.py jp cards/samples/jp/kanji-iwa.txt --check          # validate a script, no audio
python cards/card_reel.py jp cards/samples/jp/kanji-iwa.txt -o output        # real voices, needs the jp requirements
python cards/card_post.py jp cards/posts/jp/adventure-words.txt -o post-out
add --youtube to also write NAME.description.txt and NAME.thumbnail.png (what the YouTube repos upload)
add --mock to use stand-in characters and test tones (layout checks without edge-tts)
```
Needs ffmpeg, fonts-noto-cjk and fonts-noto-color-emoji.

## Japanese is AI-written
Scripts written with AI help are not native-checked. Have a Japanese speaker look at new kanji/reading lines before posting.
