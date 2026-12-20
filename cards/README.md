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
- `glue`: a two-character dialogue in English with the foreign words dropped in. The learner asks for two words, joins them (Christmas + tree = "kurisumasu ki"?), the teacher says "No!" and gives the real word (kurisumasu tsurii). Scripts: `cards/glue/`, one sample per language in `cards/samples/`

See `cards/samples/` for one finished script of each type. Word lines are `text | reading | romaji | meaning`
(romaji is filled in automatically for Japanese when left out).

## Glue scripts (type: glue)
One line per beat, played in file order:
```
ask:   <English>        the learner says it (foreign words inside are spoken by the character: Japanese script as is, French in «guillemets»)
say:   <English>        the teacher says it
shock: <English>        the learner reacts (surprise marks)
word:  text | reading | romaji | meaning     the teacher says a word, a card appears
guess: text | reading | romaji | meaning     the learner's joined guess, crossed out at the next beat
real:  text | reading | romaji | meaning     the real word (green card, confetti)
```
`asker: <name>` is optional (default: the second character asks, the first answers). Needs at least one `real:` line.

## Which renderer runs? (nothing to configure)
- Tiny Japanese repos: the `format:` header (`format: card` runs `cards/card_reel.py`, `format: scene` runs `scene_reel.py`).
- Tiny French repos: the file name ending (`...-card.txt` runs `cards/card_reel.py`, `...-scene.txt` runs `scene_reel.py`).
- Inside `card_reel.py` the `type:` header picks the card style (`compound`, `quiz`, `thisis`, `twist`, `glue`), so a glue script can never be rendered as another type.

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
