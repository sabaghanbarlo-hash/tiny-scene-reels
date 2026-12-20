# Prompt for writing card scripts (paste into any Claude chat)

Write scripts for Tiny Japanese (or Tiny French) card Reels in this exact format, one file per script, no commentary.

Common header:
```
title: <hook shown on screen, max ~60 characters>
format: card
type: compound | quiz | thisis | twist | glue
```
Bodies (word lines are `text | reading | romaji | meaning`):
- compound: 2-3 `part:` lines, one `result:` line, optional `tip:` (a one-line memory story)
- quiz: for each question `q: <English> | <emoji>`, two wrong `choice:` lines, one `answer:` line
- thisis: one `prompt:` line, then 3-10 `item: <emoji> | <word fields>` lines
- twist: `guess:`, `real:`, `why:`, up to 4 `also:` lines
- glue (a two-character dialogue, English with foreign words): ordered `ask:` / `say:` / `shock:` lines (English) and `word:` / `guess:` / `real:` lines (word fields). Pattern: ask for word A, ask for word B, the learner joins them in a `guess:`, the teacher says no, then `real:` gives the real word (e.g. Christmas + tree = kurisumasu tsurii, not "kurisumasu ki"), then a `shock:` line. In French put foreign words in «guillemets» inside `ask:`/`say:` lines. See cards/glue/

Rules: beginner level, one idea per script, real everyday words, double-check every reading, no characters or
titles from real anime. For a carousel use `format: post`, `theme:` (adventure sports school ninja cooking magic
detective mecha bakery fairytale seaside daily), `heading:` and 4-16 `word: text | reading | romaji | meaning | emoji` lines.
Also write a one-line caption per script with 5 hashtags.
