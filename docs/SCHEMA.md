# Lesson schema

A lesson is one YAML file under `lessons/<AREA>/`. The renderer looks up the file by id (`STAT-M01-DE` → `lessons/STAT/STAT-M01-DE.yaml`, `GAME-M03-BR` → `lessons/GAME/GAME-M03-BR.yaml`). A leftover flat `lessons/<ID>.yaml` still builds. Drafts live in `lessons/_inbox/`; retired files in `lessons/_attic/` — those two folders are skipped by the sidebar and by “build every lesson.”

## Required fields

| Field | Type | Rule |
|--------|------|------|
| `id` | string | Stable experiment/lesson ID. Must match the filename stem. See **IDs** below. |
| `title_en`, `title_zh`, `title_zh_hk` | string | Short base title. Used on the cover and as the start of the YouTube title. Name the topic so it stands alone. Do not depend on the example. Do not append `(English)`, `(普通话)`, or `(粵語)` here. |
| `duration_target_s` | number | Must equal the sum of beat `seconds`. A short module is often 60–240. A standalone teaching short may run longer when the beginner explanation needs it. `validate.py` currently errors only when the absolute gap exceeds 20 seconds. |
| `beats` | list | Ordered scenes. One claim or concept per beat. |

## Required fields on each beat

| Field | Type | Rule |
|--------|------|------|
| `id` | string | Unique within the lesson. Used as the audio filename. |
| `visual` | enum | `title_card`, `definition_card`, `two_column`, `formula`, `takeaway`, `example`, `three_column`, `big_number`, `steps`, `module_open`, `module_close`, `payoff_matrix`, `table_grid`, `series`, `rank_line`, `freq_bars`, `balance_line`, `box_line`, `dev_bars`, `ratio_bars`, `quad_scatter`, `schematic_chart`, `dag`, `pair`, `pair_chart`, `pair_box`, `pair_slope`, `redraw`, `turns`, `shrink`, `mix`, `coin`, `still_image`, `whatis_title`, `whatis_definition`, `whatis_example`, `whatis_contrast`, `whatis_takeaway`, `animated`. `still_image`, the five `whatis_*` names, and `animated` are opt-in. See **Still image**, **What-is layout**, and **Animated scene**. |
| speech | trio | **One source only.** Unstaged card: `en` / `zh` / `zh_hk`. Staged card: `s1_en` `s1_zh` `s1_zh_hk` … Do not keep both. |

Voice and captions join the stage lines in order. `validate.py` accepts either shape. Whole-card `en` on a staged beat is ignored when `s1_en` exists.

Guidance, not a build fail: around 70 English words or 140 简/繁 characters fits a 20s card. However, never compress or gut beginner explanations to hit an arbitrary word count: if an explanation needs more breathing room, expand `seconds` on that beat.

## Standalone Lesson Structure

For topic-based standalone micro-lessons:
1. **Self-Contained Hook**: Must open directly with a concrete business decision or operational question. Never use continuity phrases pointing to previous sessions (avoid "In the last sitting...", "Continuing from our last discussion...").
2. **Self-Contained Takeaway**: Must directly answer the business question raised in the hook. Never end with a cliffhanger or teaser for subsequent videos (avoid "In the next sitting we will see...", "Next unit asks..."). The final stage must leave the learner with a complete operational rule.
3. **Pacing**: Speech should provide thorough, natural spoken exposition for beginners. Keep on-slide text clean and concise, and let the voiceover do the teaching.
4. **Define before use**: Say the idea in plain language, then name it. A viewer who has not seen the other shorts in the mini-course must still follow this one. If the short uses the average, say that the average is the total divided by the number of days.
5. **No forward reference**: Do not mention a correction, a measure, or a symbol that belongs to a later short. Dividing by n−1 belongs to estimation. Range and IQR belong to their own shorts. Do not name them here.
6. **Name the symbols**: A `formula_tex` line may use Greek letters. The speech on that beat must say what each symbol is. Mu is the average. Each x is one day. n is the number of days. Sigma squared is the variance. Do not leave a symbol unexplained. Never put ASCII `x-bar` or a Unicode combining overbar (x̄) in plain on-screen text — use `\\bar{x}` / `\\bar{X}` in `formula_tex`. For zh / zh_hk, introduce the Chinese name in speech with a one-time English/symbol gloss; keep the symbol itself on the formula/ledger. Prefer **学生 t 分布** (not 学生氏) and Chinese tech names (误差容限, 标准误, 自由度, …) with English abbreviations only as first-time glosses.
7. **Own setting, neutral names**: Each short opens on its own business question. Never use Mong Kok, Wan Chai, Airport, or any other real place or branch name: use Shop A, Shop B, Shop C and days (A店 on a Chinese card, never 甲店). Do not require the shared Monday file. Do not repeat the same setting across shorts just to keep a ledger.
8. **Cost before the tool**: The hook asks the business question, not the statistical one. Open on the cost of being wrong (which shop wastes, which shop runs out). The measure is the tool that answers it. Do not open on "which side is long" and only later say why anyone cares.
9. **Spoken joins**: Each card opens by picking up the last sentence of the previous card. Inside a card, each stage picks up the last idea. Do not restart. The close returns to the hook's question by name.
10. **Label the file**: A constructed example is a suppose. Do not say "last week" or "the file shows" for numbers we invented. Say suppose, then give the days.
11. **Square units**: Variance is in square units. On first use, say "cups times cups" and say why: we multiplied. "Square cups" is the name, not the first explanation. A manager cannot staff in that unit.
12. **Sign is not a count**: A sign says which side is long. Counting the days says which outcome showed up more often. Do not let the formula do the count's job. Zero on a cubed formula means the cubed distances balance. It does not prove the two sides are perfect mirrors.
13. **Beginner math**: Split a dense calculation. Square, sum, divide, and root get their own cards. A tiny example comes first: 3 × 3 = 9 is all "squared" means. Say "a number times itself" before "squared," and "what number times itself is this?" before "square root." A minus times a minus is a plus, in one sentence.
14. **Name after the number**: The main names get a large card. After the number is known, a `title_card` fills the screen with the word: Variance, then Standard deviation. The name is not only in the speech.
15. **Formula is nicknames**: A formula names steps already done, one symbol at a time. Each day is an x. The average is mu. How far is x minus mu. Sigma means add. n is how many days. Do not drop five symbols on a card the viewer has not walked.
16. **Same average, different plan**: When the short is about spread, say the different plan out loud, on its own card, before the arithmetic.
17. **Cover order**: Mixed covers follow the slide. The speech language (first part of the slide key) is on top. The second language sits below. `en+zh` and `zh+en` do not both paint English first.
18. **Quiz transfer**: Q1 may check the short's own file. Q2 should use a new small file. The three languages must ask the same question and offer the same four options. Series number cells are plain `c11`–`c26`.

## Focus slide layout (opt-in)

`slide_style: focus` is opt-in. A lesson uses the focus layout only when that field is `focus`. Lessons that omit it stay on the default layout. `STAT-M01-T02-MEAN` and the rest of M01–M05 omit it. A later module, including STAT-M06, may set it for production.

When it is `focus`, headings are compact, the decorative corner and the bottom footer are omitted, and the teaching area stops 16 px above the largest caption chip (56 px type, three lines).

Optional beat fields, also off by default:

- `steps` with `layout: calculation` and exactly four steps reserves four rows and paints the third row, the result, as the strong panel. Any other step count keeps the normal steps card.
- `series` with `reveal: row_cells` shows one row-1 cell per spoken stage. Supply one stage per cell. The factory does not split a paragraph into shops: an automatic split puts the opening sentence on the first shop. This mode has no footer stage.
- `series` with `reveal: first_row` shows row 1 at stage 1, the footer at stage 2, and row 2 at stage 3. Use it only when the speech matches that order. `reveal: cells` is unchanged.

These switches do not change numbers or narration. A per-shop preview that cuts an existing sentence must be a lossless partition, checked by joining the slices back to the original line. Do not add a new teaching claim, such as planning each shop's stock from one Monday, in order to fill a new card.

## Still image (opt-in)

A beat uses this card only when `visual` is `still_image`. Other visuals are unchanged. One still. Speech is unstaged `en` / `zh` / `zh_hk`. Do not use `s1_*`.

The chrome stays the standard slide: theme background, blobs and corner, navy side bars, the kicker chip, and the lesson-title footer with beat dots. The picture and its caption end at the usual content bottom. A lesson with `slide_style: focus` keeps the focus chrome: no blobs, no corner, no footer, and the teaching area stays above the caption chip.

After the kicker, the beat title is a compact navy line on the cream field with a short gold underline. There is no full-width navy title band. The art is fitted with contain: one uniform scale, centered, not cropped and not stretched. A rounded frame hugs the image. Space beside it stays the theme background.

`image` is required. It is a `.jpg`, `.jpeg`, or `.png` path inside the repo. The factory looks beside the lesson YAML first, then from the repo root. A `..` segment, a URL, and an absolute path outside the repo are rejected. Commit the image with the YAML. The build reads that file. It does not download a URL. Record the picture's source and sha256 in the authoring or revision note (`docs/AUTHORING_PROMPT.md`, `docs/REVISE_PROMPT.md`). The beat title stem (`title_en` / `title_zh` / `title_zh_hk`) is required. `kicker_*` is optional. `caption_*` or `footer_*` is an optional single muted line under the image when it still fits above the content bottom. `caption_*` wins when both are set.

ACC-01 keeps the scene beside the lesson. `image: art/tarts-scene.jpg` resolves to `lessons/ACC/art/tarts-scene.jpg`.

```
lessons/ACC/ACC-01.yaml
lessons/ACC/art/tarts-scene.jpg
```

```yaml
# still_image shape. Do not paste this in as a short.
visual: still_image
image: art/tarts-scene.jpg
kicker_en: ACC-01
title_en: The last tray of egg tarts
```

## What-is layout (opt-in)

A lesson uses these cards only by setting the beat `visual` to a `whatis_*` name. `title_card`, `definition_card`, `example`, `takeaway`, `two_column`, and the STAT chart layouts are unchanged. One still per beat. Speech is `en` / `zh` / `zh_hk`, not `s1_*`.

| visual | On-screen fields | What it draws |
|--------|------------------|---------------|
| `whatis_title` | `title_*` | The question, centred, with the source line in the footer when `source_*` is set. |
| `whatis_definition` | `sentence_*` | One sentence in large navy type on the cream field. A small gold label. Not a formula box. |
| `whatis_example` | `body_*`, `stamp_*` | Large navy example text. `stamp_*` is required (a classroom example, not an operating claim) and sits as a short line, not a filled bar. |
| `whatis_contrast` | `what_*`, `not_*` | What it is, then What it is not, same navy type on the cream field. No VS badge and no second panel colour. |
| `whatis_takeaway` | `rule_*` | One rule in large navy type. Not two numbered review questions. |

An optional beat `kicker_*` replaces the small role label (Definition, Example, Takeaway). Contrast headings stay What it is / What it is not (它是什么 / 它不是什么, 佢係咩 / 佢唔係咩). A bilingual cell (`en+zh`, `en+hk`) keeps the English line at that size and paints the matching Chinese underneath it. `validate.py` does not require `whatis_*` fields on any other visual, and does not require `source_*`.

Every lesson times each language on its own speech, then holds the card for a 0.4 s breath. It does not pad a shorter language up to the longest one, and it does not hold the card for the YAML `seconds` after the line has finished. Mixed cells follow the English speech. `clock: shared` opts into the old shared clock (pad each beat to the longest language; `VF_PAD_CAP` / `--pad-cap` can cap that pad). `clock: own` is an explicit alias for the default. Optional `caption_lines` (2 or 3) lets one lesson wrap a spoken sentence inside a single caption card. Omit it and the card stays one line. A `whatis_*` lesson uses this same default and can still opt out with `clock: shared`.

## Stage speech

These visuals paint progressive stills. Write one spoken chunk per still:

| visual | stages | Speech keys |
|--------|--------|-------------|
| `definition_card`, `formula` | 2 | `s1_*`, `s2_*` |
| `two_column`, `example`, `takeaway`, `three_column`, `steps` | 3 | `s1_*` … `s3_*` (a `steps` stack with `step4_*`/`step5_*` takes `s1_*` … `s4_*`/`s5_*`, one per row; `layout: rows` draws 1–3 steps as full-width rows, centred, the current row gold, instead of three columns — use it when the steps are equations) |
| `payoff_matrix` | up to 5 | `s1_*` … `s5_*` |
| `series` | 3 | `s1_*` … `s3_*`. Fields: `row1`/`row2`, `col1`–`col6`, `c11`–`c26`, optional `footer`, optional `tag_*` (the small gold label in the panel; no tag when unset, the kicker already names the card). Up to two rows across up to six days; when `row2` and every `c2*` are empty (or `rows: 1`), only one row is drawn. Bilingual column headers stack the second language under the first. Default: stage 2 fills row 1, stage 3 fills row 2 and the footer. With `reveal: cells`, row-1 cells still paint one at a time during **s1** only — the stage count stays 3 (not cols+2). Use that when speech names each day while its cell appears. |
| `rank_line` | 3 | `s1_*` … `s3_*`. Stage 1 shows the values as written. Stage 2 draws the ordered line and numbers the positions. Stage 3 turns the marked chips gold (the middle by default; the two ends with `mark: ends`), draws the `span` bracket and its text, and shows the footer. An odd count marks one middle cell. An even count marks the two middle cells. The bracket, labels and break are reserved from stage 1, so nothing jumps. |
| `freq_bars` | 3 | `s1_*` … `s3_*`. Stage 1 shows the category labels on the axis. Stage 2 grows the bars and writes the counts. Stage 3 golds the tallest bar(s) (or none) and shows the footer. |
| `balance_line` | 3 | `s1_*` … `s3_*`. Stage 1 places the values on a number line. Stage 2 marks the mean as the fulcrum. Stage 3 shows signed distances, the left vs right pull totals that balance, and the footer. |
| `box_line` | 3 | `s1_*` … `s3_*`. Stage 1 places the values as dots on a cup scale (numbers under them). Stage 2 golds Q1 and Q3 and labels them (`Q1 = 310`). Stage 3 draws the box from Q1 to Q3, the whiskers out to the lowest and highest value, the bracket with `span_*` under the box, and the footer. The scale, break and bands are pinned from stage 1, so nothing jumps. With `fences` the plan is an outlier screen: stage 1 the values, the box and whiskers (whiskers stop at the last value inside the fences) with `Q1 = …` / `Q3 = …`; stage 2 dashed fences with their numbers on top and a bracket from Q3 out to the upper fence carrying `span_*` (default `1.5 × IQR = …`); stage 3 the values outside a fence turn gold with a ring, plus the footer. |
| `dev_bars` | 3 | `s1_*` … `s3_*`. With `power: 1` (default), stage 1 places each value as a dot above or below the mean line (the raw value under its label), stage 2 grows signed bars from the line and writes each distance (`−65` … `+65`), and stage 3 golds the far bars (`mark`) and shows the footer. With `power: 2` (or 3, 4), stage 1 writes the products row (`−65 × −65`) under each label with the powered bars drawn muted and unlabelled, stage 2 draws the bars in full with each value (squares all point up; cubes keep the sign), and stage 3 golds the far bars and shows the footer. Even powers reserve no room below the mean line, so the squares fill the card. `signed_first: true` restores the older plan (stage 1 = the signed distance bars), which keeps a band below the line for them. The mean line, scale and bands are pinned from stage 1, so nothing jumps. With `values_b`, each bar number sits in its own half of the day slot and is painted after every bar, so the twin bar never covers it. |
| `ratio_bars` | 3 | `s1_*` … `s3_*`. Stage 1 draws each standard deviation as a bar on one shared scale (30 vs 150 cups: the big shop looks jumpier). Stage 2 turns every bar into that shop's own average at full height, with the standard deviation as the white slice on top and a bracket note (`30 cups`); `average 300` sits above the bar. Stage 3 writes the share large in each bar (`10%`, `5%`), adds the `30 / 300` note, golds the `mark` bar(s) and shows the footer. Slots, baseline and full height are pinned from stage 1. |
| `quad_scatter` | 3 | `s1_*` … `s3_*`. Stage 1 places the points on the axes. Stage 2 draws the mean cross-hairs and the + / − quadrant signs. Stage 3 golds the `mark` points, writes each paired product, and shows the footer. The plot box is pinned from stage 1. (`mode: ruler`: ruler → clouds → pin at `r`). |
| `table_grid`, `schematic_chart`, `dag`, `pair`, `pair_chart`, `pair_box`, `pair_slope`, `redraw`, `turns`, `shrink`, `mix`, `coin` | 3 | `s1_*` … `s3_*` |
| `title_card`, `big_number`, `module_open`, `module_close` | 1 | `en` / `zh` / `zh_hk` only |
| `still_image` | 1 | `en` / `zh` / `zh_hk` only. One still. Do not use `s1_*`. |
| `whatis_title`, `whatis_definition`, `whatis_example`, `whatis_contrast`, `whatis_takeaway` | 1 | `en` / `zh` / `zh_hk` only. One still per beat. Do not use `s1_*`. |
| `animated` | one per motion | `s1_*` … one line per step (`one_ten` has four; `lesson_hook` has one; `lesson_takeaway` has three, or four when `s4` is written; `ordinal_row` and the other scenes have three). Not a slide. See **Animated scene**. |

`s1` is on screen with `_s1.png`, `s2` with `_s2.png`, and so on. An `animated` beat has no stage PNG: `s1`, `s2`, and `s3` are the three motions, and the caption cards use those same holds. Do not put factory talk in the speech (“watch the gold bar”, “this card”, “in the left box”).

## Animated scene (opt-in)

`visual: animated` renders a moving scene with Manim instead of a slide still. It is a per-beat choice: a hook, a definition, a middle step, or a takeaway may be animated, and the beats around it may stay slides. Manim is optional (`requirements-manim.txt`). A lesson with no animated beat builds exactly as before, including on a machine where Manim is not installed. Asking for an animated scene without Manim stops with an error that names that file.

Authoring, the scenes, caption timing, and the cache live in [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md). The demo file is `examples/demo-ten-and-ones.yaml`. It is outside `lessons/`, so `build --all` does not pick it up.

`estimate_group` takes `count` (11–29, not a multiple of 10) and `part` (`pile`, `ten`, `guess`, `count`, or `close`). Each part is one spoken line. A `reference` of 50 or 100, with `times` from 2 to 6, opts into three spoken lines (`ref`, `compare`, `check`, or `spread`) for a larger collection. The 11–29 parts stay as they are. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`row_match` takes `a` and `b` (0–12) and `part` (`rows`, `match`, `gap`, `hold`, or `equal`). Each part is one spoken line. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`place_sum` takes `op` (`add` or `sub`), `a` and `b` (0–99), and optional `c` for an addition. Three spoken lines. A subtraction stays inside each column, and the answer stays within 99. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`equal_groups` takes `mode` (`groups`, `unequal`, `rearrange`, `sentence`, `array`, `facts`, `split`, `zero`, or `table`). `groups` uses `groups` (1–10) and `each` (1–10), at most 40 counters. A 1 is one tray, or one counter in a tray. Opt-in `kinds: two` also takes `round` and `square`, each at least 1, summing to `each`, and draws green rounds and gold squares. Omitting `kinds` keeps identical green counters. `unequal` and `rearrange` use `counts`. `rearrange` also uses `each`. `sentence` uses `groups` (2–6), `each` (1–10), and `action` (`write`, `contrast`, or `story`). `story` may set `left_*`, `right_*`, and `unit_*`. `array` uses `rows` (1–10), `cols` (1–10), at most 80 counters, and `action` (`count`, `turn`, `pair`, `parts`, `fact`, or `story`). `parts` also uses `k`. `fact` writes one product. `story` uses the same unit labels as a sentence story. `facts` uses `each` (1–10), `groups` (1–10), and `more` (0 or 1), within 10 groups and 100 counters. `action: neighbour` adds one group without skip-counting, and the added amount sits on its own line. `split` uses `a`, `b`, `k`, and `op` (`+` or `-`). `zero` uses `groups` and `each` from 0 to 10 with a factor of 0: empty trays when `each` is 0, and no trays when `groups` is 0, including 0 × 0. `action: contrast` shows empty trays with n × 0 = 0 and n + 0 = n. `table` uses `cells` (1 to 4 factor pairs, optional product or a sum such as `42+7`) and `action` (`track`, `blank`, or `pairs`). `blank` leaves the products empty. `methods: true` adds counted, derived, recalled, and looked up. A blank row is titled Blank products, a method track Known facts, and a pairs beat A small part. Three spoken lines. `number_blocks` mode `groups` is unchanged. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`share_groups` takes `mode` (`share` or `group`) and `part` (`fair` or `left`). `n` is 1 to 24 counters. `d` is 2 to 6 trays, or the size of one group. A leftover is set aside and is not named a remainder. Three spoken lines. `equal_groups` and `number_blocks` are unchanged. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`read` on `share_groups` is optional. Omit it and the scene keeps the drawing and the limits above. With `read`, `n` is 0 to 24, `d` is 1 to 8, and the divisor is never 0. `names` labels the dividend, divisor, quotient, and remainder. `open` finishes an unfinished remainder. `check` multiplies and adds the remainder. `array` shows both division facts from one rectangle. `pair` compares two questions through `also`. In 9:16 each question keeps its own picture, its own fact, and a divider. `story` is `stickers` or `packs`. `seats` answers how many tables, while the division stays quotient and remainder. The remainder fact is one equation. A narrow frame wraps before the quotient and the remainder. A remainder of 0 uses `part: fair`. A remainder above 0 uses `part: left`. `pair` omits `part`. `money_change`, `coin_row`, `column_calc`, `estimate_group`, `place_sum`, and the 9:16 slide mux do not read this field.

`column_calc` takes `op` (`add`, `sub`, `pair`, or `chain`). Addition takes two or three numbers from 0 to 999 and stays within 999. Subtraction takes `a` and `b` with `0 <= b <= a <= 999`. A pair takes three numbers and joins the friendly ten first. A chain takes `a`, `b`, `c`, and `signs` (`+-`, `-+`, `++`, or `--`) and keeps both results within 0 to 999. Spoken lines are the setup plus one line per column, three lines for a pair or a chain, or one line per hop when `pace: hops`. `heads: places` is the opt-in heading 十位. `hold: rest` adds one still line after an addition or a subtraction. `lead: columns` is a subtraction that does not exchange: the heading is Write the columns / 写成竖式 / 寫成直式 instead of Exchange first. Omitting `pace`, `heads`, `hold`, and `lead` keeps the earlier column drawing. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`column_mul` is opt-in. `a` is 10 to 999 and `b` is 1 to 9. `mode` is `split`, `column`, `swap`, or `ones`. `split` and `ones` need a two-digit `a`. `split`, `swap`, and `ones` are three spoken lines. `column` is the setup plus one line per place of `a`. A zero tens digit stays written. A leftover carry after the highest place of `a` starts the next place, including a four-digit product. Earlier steps highlight only the active place. The finishing step highlights every product digit, including a new leading digit, writes that leading digit before the product sentence, and does not keep the earlier place box inside that highlight. `column_calc` is unchanged. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`fraction_model` is opt-in. `mode` is `equal`, `mark`, `set`, `bounds`, `overlay`, `compare`, `join`, or `remove`. Three spoken lines. `equal` uses `widths` and optional `marked` and `also_widths`. `numerals: false` keeps fraction numerals off that picture. `ask: true` writes Yes or No under an equal-parts picture or a same-size pair. `mark` uses `parts` and `marked`. `set` uses `total` and `marked`, and may set `also_total` or `mix`. `bounds` uses `parts`, `marked` of 0 or all, and `kind` `bar` or `set`. `overlay` and `compare` use two same-size strips, and `overlay` may add a third. `join` and `remove` keep lettered or crossed shares ready for a later lesson. `part_whole` and `count_objects` are unchanged. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`shape_line` takes `part` (`marks`, `lines`, or `routes`). `marks` counts `n` places. Three spoken lines. Opt-in `part: links` draws three connections between P and Q. `straight` (0, 1, or 2) names the straight one A, B, or C. `turn` rotates that drawing. `story` is `join`, `short`, or `tilt`. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`shape_angle` is opt-in. `mode` is `one`, `hinge`, `pair`, or `kinds`. `a` (and `b` for a pair) is the opening as a drawing size, not a spoken degree. `len` or `lengths` sets the drawn sides. `turn` rotates the whole opening. `reference` draws a right-angle corner. `overlay` lines up two openings. Three spoken lines. A cue `kind: angle` uses the same `a`, `turn`, `len`, and `reference`. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`shape_perp` is opt-in. `mode` is `cross`, `on`, or `off`. `cross` is two perpendicular lines. `turn` rotates that pair and is not a spoken degree. `reference` draws the set-square corner. `on` and `off` show the set square through a point on the line or off it. A cue `kind: cross` uses `turn` and `reference`. A cue `kind: construct` uses `off`, or `both: true` to show the on-line and off-line drawings on one line. `shape_distance` is opt-in. `foot` is 0, 1, or 2. `part` is `compare`, `shortest`, or `spin`. `turn` rotates the drawing. `reference` marks the right angle at the foot. A cue `kind: distance` uses `foot`, `turn`, and `reference`. `shape_compass` is opt-in. `mode` is `rose`, `map`, or `route`. `turn` is a quarter-turn (0 keeps north at the top of the page, 1 points the N arrow to the right), not a degree. A rose `part` is `names`, `order`, `turn`, or `face`. A map `part` is `look`, `turn`, `model`, or `start`, and `direction` is 0 north, 1 east, 2 south, or 3 west. `start` may set `reverse`. `face` may set `facing`. A route `part` is `out` or `back`, and north stays at the top of the page. A cue `kind: rose` takes `turn`. A cue `kind: map` takes `direction` and `turn`, and may set `reverse`. `start: true` on that cue draws the same reference ring as map `part: start`. A cue `kind: face` takes `facing` and `turn`. A cue `kind: route` takes `part`. Omitting the new fields leaves the earlier rose and map, and leaves `shape_angle` and `shape_line` unchanged.

`triangle_check` is opt-in. `mode` is `check`, `strips`, or `collinear`. `check` takes a named `kind` or three feasible `lengths`, and may set `turn`, `reflect`, `ticks`, `right_angle`, `vertices`, `reveal`, `badges`, `verdict`, and `ask`. `strips` takes `lengths`. `collinear` lifts one of three points off a straight line, and sides AB and BC stay joined to that corner while it rises. Three spoken lines. `parallel_quad` and `flat_shape` are unchanged. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`flat_shape` takes `part` (`one`, `row`, or `turn`) and `kind` (`triangle`, `quad`, `pentagon`, `hexagon`, or `circle`). A row uses `items`. Three spoken lines. Opt-in parts `outline`, `sides`, `check`, and `model` draw a closed outline, labelled ABCD, right-angle checks, or a strip model. `w`, `h`, `a`, and `turn` are drawing sizes, not spoken degrees. A turn keeps corner letters upright. When `also` is the other neighbour of one highlighted side, the last line paints both neighbours one colour. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`shape_join` takes `result` (`quad`, `triangle`, `pentagon`, or `hexagon`). Three spoken lines. The last line counts the outside only. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`solid_shape` takes `items` (one or two of `prism`, `cylinder`, `pyramid`, `cone`, `sphere`) and `part` (`pair`, `turn`, or `stack`). Optional `turns` is one angle per item. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`solid_faces` is opt-in. One solid sets `family` (`prism`, `pyramid`, `cylinder`, `cone`, or `sphere`). A prism or a pyramid also sets `n` (3–6). Optional `turn` lays that solid on its side and keeps the same base label. `outline` draws the base trace on paper. `part` is `B`, `Bp`, `L`, or `C`. `view` names the trace as a view. `named` writes the solid’s base name. `items` is two solids instead of those beat-level fields. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`object_place` takes `layout` (`row`, `column`, or `depth`) and `items` (`ball`, `book`, or `cup`). A row may hold three items. Optional `focus` rings one item. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`measure_line` takes `mode` (`length`, `distance`, `units`, `scale`, `reference`, `tools`, or the opt-in `metre`, `kilometre`, or `millimetre`) and an `action` for every mode except `tools`. Lengths `a` and `b` are 1 to 10. `metre`, `kilometre`, and `millimetre` are left out of the cache key unless a lesson sets them. Kilometre actions are `sections`, `convert`, and `compare`. Millimetre actions are `zoom`, `strip`, `dots`, `compound`, and `units`. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`coin_row` takes `part` (`show`, `pair`, `price`, `total`, `swap`, or `cent`). Coin values are 10, 20, 50, 100, 200, 500, or 1000 cents. A price is whole cents. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`money_change` takes `part` (`change`, `count`, or `spend`). Amounts are `[dollars, cents]`. A renamed dollar is 100 cents, so 10 dollars 0 cents becomes 9 dollars 100 cents. English amount lines keep a word space (`Paid 10 dollars 0 cents`). Minus and equals stay the same weight as a column sign. Three spoken lines. `coin_row` is unchanged. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`note_value` is opt-in. `part` is `row`, `same`, or `tag`, or the further opt-in parts `tray`, `cents`, `record`, `exchange`, and `pay`. Tokens are labelled values, not drawings of real banknotes. Omitting the new parts leaves `row`, `same`, and `tag` unchanged. `coin_row` and `money_change` do not read these fields. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`capacity_jug` is opt-in. `mode` is `meaning`, `pour`, or `cups`. `meaning` `part` is `full` (`full_ml` 1 to 2000, `now_ml` below that) or `shape`. `pour` `outcome` is `space`, `equal`, `leftover`, or `unfair`. `cups` takes `a_cups` and `b_cups` from 1 to 8 and `same` true or false. Further opt-in modes are `litres` (`part` `symbol`, `portions`, or `convert` with `litres` 1 to 9), `scale` (`max_ml`, `step_ml`, `water_ml`, optional `part` `eye`, `read`, or `capacity`), and `records` (`part` `unit` or `mixed` with `litres` and `ml`). `parameters()` keeps only that mode's fields, so meaning, pour, and cups cache keys stay unchanged. A takeaway cue may use `kind: capacity`. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`bar_chart` is opt-in. `mode` is `parts`, `one`, `scales`, `compare`, `tally`, or `build`. `scale` is 1, 2, or 5. `orientation` is `v` or `h`. For `parts`, `one`, and `scales`, `values` is three multiples of the scale, from 0 to six intervals. Optional `focus` is 0, 1, or 2. `parts` `part` is `bridge`, `labels`, `rules`, `zero`, `feature`, or `pictures`. `one` uses scale 1 and `part` `find`, `intervals`, `grow`, or `read`. `scales` uses scale 2 or 5 and `part` `ticks`, `four`, `equal`, or `read`. `compare` `part` is `shared`, `equal`, `diff`, `total`, or `scope`, with optional `compare_to` 0, 1, or 2. `tally` `part` is `cards`, `fives`, `table`, `walk`, `bus`, or `check`, and `cards` is 1 to 24 indexes 0, 1, or 2. `build` `part` is `fit`, `endpoint`, `vertical`, `horizontal`, `both`, or `check`. `compare` and `build` may use non-multiples of the scale, and optional `ticks` is 1 to 6. `zero` needs one empty category. `four` needs one bar of four intervals. Bars begin at zero. A multiple of the scale ends on interval count times the scale; a non-multiple keeps the exact fraction of an interval. A takeaway cue may use `kind: bars`. `pictogram` stays the one-to-one picture chart. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`weight_scale` is opt-in. `mode` is `meaning`, `balance`, `units`, `grams`, `scales`, or `records`. `meaning` `part` is `hands`, `size`, `look`, or `compare` (`a_g` and `b_g` from 1 to 999). `balance` `part` is `empty`, `ready`, `tilt`, `equal`, `swap`, or `invalid`. `tilt`, `equal`, and `swap` take `a` and `b` from 1 to 999; `equal` needs `a` equal to `b`; `tilt` and `swap` need different values; `swap` needs `swapped: true`. `units` `part` is `choose`, `same`, `diff`, `range`, or `note`. `same` and `diff` take `a_units` and `b_units` from 1 to 8. `range` takes `low` from 1 to 8 and `high` one more than `low`. `grams` `part` is `symbol`, `equal`, `tens`, `examples`, `compare`, or `convert`. `compare` takes `a_kg` from 1 to 9 and `b_g` from 1 to 999. `convert` takes `kg` from 1 to 9. `scales` `part` is `choose`, `zero`, `ready`, `interval`, `read`, `units`, or `picture`. `interval` and `read` take `step`, `index` from 0 to 10, and `max` equal to ten times `step`. `records` `part` is `reference`, `estimate`, `unit`, or `mixed`. `mixed` takes `kg` from 0 to 9 and `g` from 0 to 999, and the weight must be greater than 0. `parameters()` keeps only that mode's fields, so meaning, balance, and units cache keys stay unchanged when later grams, scales, or records modes opt in. A takeaway cue may use `kind: weight`. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`day_time` takes `mode` (`clock`, `hops`, `week`, `months`, or `calendar`). A clock is an hour from 1 to 12 and minute 0 or 30, unless `ticks: true` opts into minute 0 to 59 and sixty minute ticks. `fives: true` needs those ticks. A calendar needs a real `year`, `month`, and `day`. Opt-in modes `digital`, `order`, `records`, `forward`, `halves`, `period`, `boundary`, `length`, `seconds`, and `timing` stay out of the cache key until a lesson sets them. `seconds` `part` is `zero`, `symbol`, or `minute`. `timing` `part` is `fair`, `estimate`, or `compare` (`a` and `b` only on compare). `meridiem` `am` or `pm` and optional `bridge: true` are further opt-ins on `forward` and stay out of the cache key when omitted. `ask: start` on `forward` needs `meridiem`; `hour` and `minute` are the finish. Opt-in mode `hours` takes whole-hour start and finish stamps (`period` / `end_period` `am`, `pm`, `noon`, or `midnight`) and `duration` 1 to 12, with `ask` `elapsed`, `start`, or `finish`. Opt-in mode `clock24` takes `part` `context`, `pairs`, `to24`, `to12`, or `dayends`. `parameters()` stores only `mode` and `part`, so Batch 18 `context`, `pairs`, and `to24` cache keys stay unchanged when `to12` or `dayends` opt in. Opt-in `stage` picks the picture for one teaching beat and stays out of the cache key when omitted. `halves` is the 24-hour day as two 12-hour spans. `period` adds a.m. or p.m. `boundary` is noon, midnight, or the cards across midnight. `length` reads a real month's last date, the twelve lengths, or 365 and 366. `blanks: true` on a length grid marks one empty cell and is left out of the cache key when omitted. A length-grid takeaway cue is the month and that length, unless the cue sets `marks`. `marks` on a length grid are consecutive event dates and stay out of the cache key when omitted. An event cue is the count or the date, not the month length. A length-grid cue with blanks and no marks draws the empty cell. English event headers on a marked grid are Mon through Sun. Three spoken lines. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

A `lesson_hook` may use `motif: shapes` and `kind` (a flat shape, a solid, `line`, `angle`, or `rose`). It may also use `motif: measure` (`kind` `length`, `distance`, `units`, `ruler`, or the opt-in `ribbon`, a straight metre scale), `motif: money` (`kind` `coin`, `price`, `swap`, or the opt-in `note` or `tag`), or `motif: time` (`kind` `clock`, `hops`, or `week`). A takeaway cue may use `kind: line` (`mode` `marks`, `straight`, `curve`, or `routes`), `kind: flat` (one `shape` with optional `turn`, or `items` for two or three shapes in a row), `kind: solid` (one `shape` with optional `turn`, `items` for a pair, or `items` with `layout: stack`), `kind: join` (`result`), `kind: place` (`layout` and `items`, the same objects as `object_place`), `kind: measure` (`mode` `length`, `distance`, `units`, `ruler` with optional `unit: true` to write cm, or the opt-in `strips`, `joins`, `metres`, `parts`, `records`, `metretools`, `choices`, `readings`, `copies`, `targets`, `kmsections`, `kmconvert`, `kmcompare`, `mmzoom`, `mmstrip`, `mmdots`, `mmcompound`, `mmunits`), `kind: coin` (`coin`, `price`, `coins`, or `coins` with `into`), `kind: time` (`mode` `clock`, `hops`, `week`, `months`, or `day`; a clock cue may set `ticks: true` for minute 0 to 59, and optional `clear: true` only to drop a portrait cue below a two-line title; or the opt-in `digital`, `order`, `records`, `forward`, `halves`, `period`, `boundary`, `length`, `seconds`, `timing`, `hours`, or `clock24`; a forward cue may set `meridiem` or `ask: start`), `kind: angle` (`a`, optional `turn`, `len`, and `reference`), `kind: cross` (`turn`, `reference`), `kind: construct` (`off`, or `both` for the on-line and off-line drawings together), `kind: distance` (`foot`, `turn`, `reference`), `kind: rose` (`turn`), or `kind: map` (`direction`, `turn`).

`number_blocks` fields depend on `mode`. `tens` uses `count` (0–99999). Up to 100 it is ten-rods and ones. From 101 to 999 it is hundred-squares, ten-rods, and ones. From 1000 it is thousands, hundreds, tens, and ones. From 10000 it is ten-thousands, thousands, hundreds, tens, and ones. `rows: true` with `count: 100` draws ten rows of ten squares. `exchange: true` is `count: 1000` (ten hundreds make one thousand) or `count: 10000` (ten thousand-cards make one ten-thousand). `focus` (`ten_thousands`, `thousands`, `hundreds`, `tens`, or `ones`) rings that column. `ten_thousands` needs a five-digit count. `also` is a second four-digit number beside a four-digit `count`, or a four-digit or five-digit number beside a five-digit `count`. `numeral` uses `n` (1000–99999) and an optional different `also`. `compare` uses `a` and `b` (0–99999). `symbol: true` may set them equal and writes `<`, `>`, or `=`. Opt-in `heading: near` titles the picture Nearby numbers / 接近的数 / 接近嘅數. Omitting `heading` keeps Which is larger?. `order` uses `a` and `b`, plus optional `n` and `mark` (2–4 values, 0–99999, drawn left to right). `hop` uses `start` and `end` (0–99999, different). Step 1 is at most five apart. `step: 100` is at most seven hundreds. `step: 1000` is at most seven thousands. A hop that ends below its start is titled Count back. `groups` uses `a` (2–5), `n` (1–6), and optional `b` (loose counters, fewer than `a`), with the total at most 20. `a` may instead be 20, 25, 50, or 100, or 200, 250, 500, or 1000, with no loose extra. Three spoken lines. A `lesson_hook` may set `grade: P2` (`P2` / `小二`) or `grade: P3` (`P3` / `小三`). Omitting `grade` keeps `P1` / `小一`. Counts up to 9999 keep the four-digit path. See [docs/ANIMATED_SCENES.md](ANIMATED_SCENES.md).

`ordinal_row` fields are `n` (1–20 tokens), `mark` (the marked token, 1-based from the left), `direction` (`left` or `right`), and `mode` (`ordinal` or `total`). A `lesson_hook` or `lesson_takeaway` with `motif: ordinal` may set the same `n` and `mark`. Omit them and the picture is six tokens with the third one marked. `pair_counters` takes `n` (0–20 counters): `n // 2` pairs slide together and a leftover one is marked. A `lesson_hook` or `lesson_takeaway` with `motif: pairs` may set `n` (default 8). A pairs takeaway may also set `also` (0–20), drawn as rows of five pairs at the same counter size, with a leftover ringed. `part_whole` takes `a` and `b` (each 1–9, sum 2–18). Optional `also` is another left-hand part of the same whole. Optional `cover` is `a` or `b`. A `lesson_hook` with `motif: parts` may set `a` and `b` (default 3 and 4). A parts takeaway sets `bonds`: 1 to 4 cues, each `[left, right]` or `[whole]`. A takeaway may set `cues`, one picture per spoken line (`tens`, `compare`, `tens_mark`, `tiles`, `pairs`, `groups`, or `counters`). A `groups` picture uses `a` (2–5) and `n` (1–6), plus optional `extra` loose counters fewer than one box, with the total at most 20. Tens rows share one rod and cube size. A compare picture keeps every block, with the ones beside the rods, separates the two numbers by at least 40px at 1080p, and rings the larger number and its blocks. `tens_mark` with `a` and `b` outlines the ten-rods of both numbers. Those pictures replace the motif. An unknown cue is an error and is not drawn as the track placeholder. A `tens` cue above 9999 is a five-place picture, except `count: 10000`, which draws ten 1,000 cards and one 10,000 card. `compare` and `tiles` cues accept 0 to 99999. A `tiles` cue of six values may set `split: true` to draw two rows of three chips at the same chip size as the other rows. Omit `split` and the six chips stay on one row.

## Optional fields

Lesson-level optional keys (none of these are required by `validate.py`):

| Field | Used by | Notes |
|--------|---------|--------|
| `course_en`, `course_zh`, `course_zh_hk` | Covers (`cover.course_lines`), console, Excel Lesson sheet | **Keep.** Covers read these (fallback: "Business Statistics" / Chinese defaults). |
| bare `course` (e.g. `course: statistics`) | Console/Excel fallback only (`course_en` or `course`) | **Deprecated for authoring.** Not used by covers, slides, YouTube, validate, or build. Do not add on new shorts; leave existing until a cleanup PR. Course packs use the lesson id prefix via `bundle.course_of`, not this field. |
| `audience`, `audience_en`, `audience_zh`, `audience_zh_hk` | Console inspect/edit and Excel Lesson sheet only | **Deprecated for authoring.** Not on slides, covers, YouTube, validate, or build. Same policy as `objective_*`. |
| `objective_en`, `objective_zh`, `objective_zh_hk` | Console and Excel Lesson sheet only | **Deprecated for authoring.** Do not require on new shorts. Prefer `youtube.description_*` for upload copy and the spoken objective beat for teaching. Validate/build still accept the fields if present; console still shows them. A later cleanup may delete them from YAML. |
| `youtube` | Build writes per-cell `.youtube.txt` paste files; validate length | Optional until you upload. See **YouTube upload text**. |
| `glossary` | Console, Excel Glossary sheet, authoring locks | Keep for term consistency. `lock: true` must not be paraphrased. Not painted on slides/covers and not uploaded to YouTube. |
| `quiz` | Quiz export / pack | Keep when the short has review items. |
| `slide_style` | Slides | Optional. `focus` uses compact headings and keeps the teaching area above the caption chip. Omit the field for the default layout. Any other value is not a focus layout. |
| `clock` | Build timing | Optional. Omit it, or set `own`, for the default: each language's beat is that language's speech plus a 0.4 s breath. `shared` pads each beat to the longest language. `validate.py` accepts only `own` or `shared`. |
| `source`, `source_en`, `source_zh`, `source_zh_hk` | What-is footer | Optional. A citation line (companion page, and issuers such as LegCo CB(3)933/2024). Drawn on `whatis_*` slides only. A beat-level `source_*` overrides the lesson line. Lessons that omit it keep the usual title footer. |
**Not a lesson field:** bare `duration_target` (without `_s`) is unused and must not be added. Timing uses required `duration_target_s` only (validate compares it to the sum of beat `seconds`).

Beat: `kicker` (or `kicker_en` / `kicker_zh` / `kicker_zh_hk`), `title_en`, `title_zh`, `title_zh_hk`, `formula`, `gloss_*`, `left_*`, `right_*`, `setup_*`, `result_*`, `q1_*`, `q2_*`, `col1_*`, `col2_*`, `col3_*`, `step1_*`, `step2_*`, `step3_*`, `s1_*` … `s5_*`, `number`, `unit_*`, `caption_*`, `seconds`. Common English kickers (Concept, Definition, Example, Takeaway, …) are translated when labels are Chinese.

On-slide fields by visual:

| visual | On-screen fields |
|--------|------------------|
| `title_card` | Centered title and kicker |
| `still_image` | `image` (repo-local `.jpg` / `.jpeg` / `.png`, beside the lesson YAML, then the repo root), `title_*`, optional `kicker_*`, optional `caption_*` or `footer_*` as one muted line under the picture. Compact navy title and a short gold underline on the cream field. No navy title band. Unstaged `en` / `zh` / `zh_hk`. |
| `definition_card` | `formula` or `formula_tex`, optional `gloss_*` |
| `two_column` | `left_*`, `right_*` |
| `formula` | `formula` or `formula_tex`, optional `gloss_*` |

`formula_tex` is matplotlib mathtext (LaTeX math subset), e.g. `"A = L + E"` or `"\\frac{Q_d}{P}"`. Optional `formula_tex_zh` / `formula_tex_zh_hk`. Only `formula_tex*` is sent to the math renderer. A plain `formula` / `formula_en` / `formula_zh` line is the ASCII fallback and is painted as text when TeX fails. Do not put a spoken sentence in `formula_tex`. An underscore in `S_i` inside `formula_en` is ordinary text, not LaTeX. **Two equations on one card:** put both in a single `formula_tex` joined by `\\qquad`; keep plain `formula` as one line (no `;` / newline split). If plain `formula` has two or more equation lines, the renderer clears `formula_tex` and paints ASCII. Matplotlib mathtext does not support `\\begin{aligned}` / `\\begin{array}` — those fail silently and fall back to ASCII. Prefer `\\frac`, `\\left`/`\\right`, `\\bar{X}`, `\\widehat{p}`, `\\qquad`. `steps` cards do not paint TeX.
| `example` | `setup_*` and `result_*` (falls back to `left_*` / `right_*`) |
| `takeaway` | `q1_*` and `q2_*` **required** in EN / 简 / 繁. Check and `validate.py` fail if either is missing. There is no default incentive pair. |
| `module_open` | Unit title plus `item1_*` … `item4_*` agenda. Used on `{MODULE}-IN` hook. A beat `kicker_*` replaces the default OPEN stamp. |
| `module_close` | Claim panel plus `next_*`. Used on `{MODULE}-OUT`. A beat `kicker_*` replaces CLOSE. `next_label_*` replaces the NEXT stamp when the line is a rule, not a handoff. |
| `three_column` | `col1_*`, `col2_*`, `col3_*` |
| `big_number` | `number` (or `formula`), `unit_*`, `caption_*` |
| `steps` | `step1_*` … `step3_*` stay three columns. `step4_*` and `step5_*` switch the card to a numbered stack with one still per row, so a 4-row stack needs `s1`…`s4` and a 5-row stack `s1`…`s5` (`validate.py` fails a mismatch; a 3-column card takes at most `s1`…`s3`). Stack text scales to the row height. Optional `ex1_*` … `ex5_*` is the coffee example under that step. |
| `rank_line` | Three to six values on one line. `values: 80;200;120` (or `values_en` / `values_zh` / `values_zh_hk` when the chips are words). A YAML list is also read. `v1_*` … `v6_*` is the other shape, one chip per stem; `values` wins when both are set. `order: sorted` (default) rearranges numbers from low to high on stage 2. `order: as_given` keeps the written order, for a line that is already ranked. `mark: middle` (default) golds the middle; `mark: none` leaves the chips plain. `mark: ends` golds the first and last chips (range); `mark: 2;4` golds 1-based places. Optional chip labels via `labels: Shop A;Shop B` (or `labels_en` / `labels_zh` / `labels_zh_hk`, or `l1_*` … `l6_*`) sit small above each value and travel with it when sorted; keep them chip-short (A店 / Shop A). Optional `span: ends` (or `all`, or a 1-based range such as `2-4`) draws a bracket under the ordered line on stage 3, with `span_*` as its gold text (write it as a math line, `420 − 310 = 110 cups` / `420 − 310 = 110 杯`, so it prints once). Optional `break: last` (or a place such as `5`) puts an axis break (`//` and a gap) before that place on the ordered line, for one far value. Optional `footer_*` is the gold line on stage 3. Commas stay inside a value (`1,200;80;40`), so do not comma-separate the list. Use for median, an ordered Likert line, or range (ends + span). Speech only in `s1_*`/`s2_*`/`s3_*` (written → ordered → middle, or ends + span). |
| `freq_bars` | Two to six category bars. `counts: 40;280;100` (semicolon or YAML list). Labels are `labels: Small;Medium;Large` (or `labels_en` / `labels_zh` / `labels_zh_hk`) or `l1_*` … `l6_*`. `mark: tallest` (default) golds every bar tied for the maximum count; `mark: none` leaves them plain; `mark: all` golds every bar; `mark: 2;3` picks 1-based indices. Optional `footer_*` is the gold line on stage 3. Use for mode, frequency, or categorical counts when the lesson is which category wins by count — not for a Monday cell sheet (`table_grid`) or a spoken arithmetic list (`steps`). Speech only in `s1_*`/`s2_*`/`s3_*`. |
| `balance_line` | Three to six numeric values on a seesaw line. `values: 250;300;350;500` (semicolon or YAML list; `values_en` / `values_zh` / `values_zh_hk` also work). `v1_*` … `v6_*` is the other shape; `values` wins when both are set. `mean: 350` (aliases `center`, `fulcrum`) is the fulcrum. Optional shop labels via `labels` / `labels_*` or `l1_*` … `l6_*`. Optional `left_*` / `right_*` override the stage-3 pull captions (default: “N below” / “N above”, auto-computed from the signed distances). Optional `footer_*` is the gold line on stage 3. Use for the mean as a balance point — not for a median order (`rank_line`) or a spoken deviation list (`steps`). Speech only in `s1_*`/`s2_*`/`s3_*` (values → mean fulcrum → left=right pulls + footer). |
| `box_line` | One horizontal box on a number line. `values: 360;420;280;390;310` (3–8 numbers, semicolon or YAML list; commas stay inside a value, `4,200`). The line sorts them. Q1 and Q3 default to the nearest-rank method (place = 0.25 × n and 0.75 × n, rounded up); `q1:` / `q3:` override them. Optional `span_*` is the gold text under the box bracket (default `Q3 − Q1 = …`; write it as a math line, `390 − 310 = 80 cups` / `390 − 310 = 80 杯`, so it prints once). Optional `break: last` puts an axis break before one far value above Q3 (`4,200`). Optional `median:` draws a line inside the box. Optional `fences: on` adds the 1.5 × IQR fences (Q1 − 1.5 × IQR and Q3 + 1.5 × IQR), or `fences: 190;510` gives them directly; the scale widens to show both fences, crowded numbers drop onto two staggered rows, and the tag reads FENCES / 围栏 / 圍欄 (`tag_*` overrides any box_line tag). Use it for an outlier screen; with `break: last` the far value must sit above the upper fence. Optional `footer_*` is the gold line on stage 3. The box carries no chip labels; Q labels are language-neutral, so bilingual cells only stack the span and footer. Use for the IQR, a box-plot picture, or showing that one far value stretches the whiskers but barely moves the box — not for a median walk (`rank_line`). Speech only in `s1_*`/`s2_*`/`s3_*` (values → Q1 and Q3 → box + span + footer). |
| `dev_bars` | Signed deviation bars around a mean line. `values: 300;330;365;400;430` (3–6 numbers, semicolon or YAML list), `mean: 365` (required), optional bar labels via `labels` / `labels_*` or `l1_*`…`l6_*` (`Day 1`), optional `power: 1|2|3|4` (default 1), optional `mark: far` (default, the largest distance(s)) / `none` / `all` / 1-based places such as `1;5`, optional `values_b` (a second shop drawn beside each bar on the same scale, with `name_a_*` / `name_b_*` for the legend; `mark` lights the first shop only), optional `signed_first: true` (power 2–4: stage 1 shows the signed bars first), optional `standardize: true` (power 2–4: each powered distance is divided by σ to the same power, σ from that shop's own days with divide by n, so the bars read as small plain numbers such as `6.25`; their average is the kurtosis at power 4), optional `tag_*` (default from the power: DISTANCE FROM THE MEAN / TIMES ITSELF / CUBED / FOURTH POWER), optional `footer_*`. The bar numbers are computed and language-neutral (U+2212 minus), so a bilingual cell only stacks the bar labels, the legend and the footer. Use it for deviations (power 1), squares before the variance (power 2), Shop A beside Shop B, and cubes or fourth powers (skewness, kurtosis). Not for the mean seesaw (`balance_line`). Speech only in `s1_*`/`s2_*`/`s3_*`. |
| `ratio_bars` | Coefficient of variation as a slice of each shop's own average. `means: 300;3000` and `sds: 30;150` (2–4 shops, numbers, every mean above zero, each sd at most its mean), optional bar labels via `labels` / `labels_*` or `l1_*`…`l4_*` (`Shop A`), optional `unit_*` (`cups` / `杯`, written after the sd numbers), optional `mark: highest` (default, the largest CV) / `lowest` / `none` / `all` / 1-based places, optional `tag_*` or per-stage `tag1_*`…`tag3_*` (defaults SWING IN CUPS / AGAINST ITS OWN AVERAGE / SWING AS A SHARE), optional `footer_*`. The CV percents (`10%`, `5%`) and the `30 / 300` notes are computed; do not type them. Use it when a bigger standard deviation belongs to a bigger shop (CV), or to compare swings across product lines. Not for a single shop (`dev_bars`). Speech only in `s1_*`/`s2_*`/`s3_*`. |
| `quad_scatter` | Scatter with mean cross-hairs and quadrant signs. `xs: 10000;12000;13000;16000;19000` and `ys: 300;330;360;400;460` (3–8 points). Optional `mean_x` / `mean_y` (default: averages of `xs` / `ys`). Optional labels via `labels` / `labels_*` or `l1_*`…. Optional `x_axis_*` / `y_axis_*`. Optional `mark: same` (default) / `opposite` / `none` / `all` / places. Optional `tag_*` / `footer_*`. Mode is `scatter`. Products use U+2212.  Set `mode: ruler` for a −1…+1 scale: no `xs`/`ys`; required `r` (e.g. `0.996`); optional `left_*`/`mid_*`/`right_*` cloud captions; `s1` ruler → `s2` three mini clouds → `s3` gold pin at `r` + footer. Speech only in `s1_*`/`s2_*`/`s3_*`. |
| `payoff_matrix` | `row_player_*`, `col_player_*`, `row1_*` `row2_*`, `col1_*` `col2_*`, `c11` `c12` `c21` `c22`, optional `note_*`, `highlight: c12` |
| `table_grid` | `rows` 2–4, `cols` 2 or 3, `row1_*`…, `col1_*`…, `c11`…. Optional `footer_*` and `stamp_*` (a gold line under the grid, used for “50 against 20. Extra 30.”). `highlight: c12` or `row1` / `col2` / `all`. A moving reading uses `highlight_s1`… and `caption_s1_*`. Cell format is `c21_fmt: blank` or `fmts: c21=blank, c13=mark`. `blank` is a missing cell, `mark` is a gold outline, `quiet` is a muted value. Optional `reveal: cols`. A six-cell grid reserves a caption band; do not put the caption inside a cell. |
| `schematic_chart` | `chart:` `histogram` `scatter` `boxplot` `two_line` `residual` `guesses`. Scatter reads `points`, optional `flag`, `bins`, `fit: "9400,310; 18600,390"`, `curve`, `kink`. A band reads `band` (or `band_lo` / `band_hi`) and optional `wide`. A guesses strip reads `guesses`, `mark`, optional `claim`, and optional `line`. Dots at or past the line turn gold. `two_line` reads `event_*` and optional `dash_*` (the missing path, “if the rent had stayed”). Axes are `x_*` / `y_*`. |
| `pair` | Two small tables. `left_*` and `right_*` are the titles. Left cells are `lrow1_*`, `lcol1_*`, `lc11`…; right cells are `rrow1_*`, `rcol1_*`, `rc11`…. Up to 3 rows and 2 columns each. Optional `footer_*`, `highlight: left` or `lc21` or `right`. Cell format uses the same `fmts` as a table: `lc31=blank, rc31=blank, lc11=quiet`. Stages: left table, right table, mark. |
| `pair_chart` | Two schematic histograms. `left_*` and `right_*` are the titles. `left_bars` and `right_bars` are comma-separated heights from 0 to 1. Optional `left_note_*`, `right_note_*`, `footer_*`. Stages: left, right, notes. |
| `pair_box` | Two boxplots on one shared scale. `left_*` and `right_*` are the names. Each side reads `left_lo`, `left_q1`, `left_med`, `left_q3`, `left_hi`, `left_flag` (and the `right_` twins). Ticks are `tick_lo`, `tick_mid`, `tick_hi`. A value at or above `flag_from` sits above the axis break. Shop names sit under the boxes. The footer is its own band. |
| `pair_slope` | Two Mondays, two clouds, two lines. `left_*` and `right_*` are the panel titles. `left_points` and `right_points` are `x,y; x,y`. `left_fit` and `right_fit` are the two green lines. Optional `footer_*`. Stages: left Monday, right Monday, the tilt. |
| `redraw` | Two handfuls. `left_*` and `right_*` are the titles. Chips are `l1_*`…`l3_*` and `r1_*`…`r3_*`. The second right chip turns gold on the last still, the row put back. |
| `turns` | A row of days. `days: Mon;Tue;Wed` (or `days_en` / `days_zh` / `days_zh_hk`). `hold` is the grey day, 1-based. Optional `footer_*`. Stages: the row, the held day, the note. |
| `shrink` | A copied step pulled toward zero. `full` and `pulled` are the bar lengths. Optional `unit_*` (“Step, not cups”). Optional `footer_*`. Stages: the copy, the pull, the note. |
| `mix` | One gap, two unnamed parts. `gap_*` is the bar label (`420 − 310`). `left_*` and `right_*` are the two blank parts. Do not name the shares. Optional `footer_*`. Stages: the gap, the split, the note. |
| `coin` | Two faces. `left_*` is the chosen face, `right_*` is the drawn face. Optional `footer_*`. Stages: chosen, drawn, the note. |
| `dag` | Nodes `n1_id` + `n1_*` … `n5_*` (or `nodes`). Edges `e1: X->T` … or `edges:` list. `highlight: X->Y`. Optional `role_*`. Stages: nodes, edges, highlight+role. |

`validate.py` fails the section when the required stems above are empty. A `still_image` beat also fails when `image` is missing, is a URL, leaves the repo (`..` or an absolute path outside it), is not a `.jpg`, `.jpeg`, or `.png` file, or when the beat uses staged `s1_*` speech. It also fails a `steps` beat whose speech stages do not match its rows (4–5 rows need one stage per row; 3 columns take at most 3). A `rank_line` with fewer than 3 or more than 6 values fails, as does a `mark`, `span` or `break` outside the line, or chip labels whose count differs from the values. Value lists that differ in length across languages fail. A `freq_bars` with fewer than 2 or more than 6 bars, or without `counts`, fails. A `balance_line` with fewer than 3 or more than 6 values, non-numeric values, or without `mean`, fails. A `box_line` with fewer than 3 or more than 8 values, non-numeric values, a non-numeric `q1`/`q3`/`median`, Q1 above Q3, quartiles outside the values, or a `break` that is not `last` (with the far value above Q3), fails, as do `fences` that are not `on` or two numbers, fences inside the box, or `fences` with `break: last` whose far value is not above the upper fence. A `dev_bars` with fewer than 3 or more than 6 values, non-numeric values, no `mean`, a `values_b` of a different length, a `power` outside 1–4, a `mark` outside the bars, or labels whose count differs from the values, fails. A `ratio_bars` with fewer than 2 or more than 4 means, non-numeric means or sds, a mean at or below zero, an sd above its mean, a `mark` outside the bars, or labels whose count differs from the means, fails. A `quad_scatter` with fewer than 3 or more than 8 points, non-numeric `xs`/`ys`, mismatched lengths, a bad `mark`, or labels whose count differs from the points, fails.

Shape only, not a lesson. Odd count, one middle. Even count, the two middles:

```yaml
# rank_line shape. Do not paste this in as a short.
visual: rank_line
values: 80;200;120
order: sorted
mark: middle
footer_en: Middle = 120
footer_zh: 中间 = 120
footer_zh_hk: 中間 = 120
# even: values 200;300;100;400, footer Share 200 and 300
# words already in order: order as_given, and v1_en … v3_en instead of values
```

Range shape: gold ends, labelled chips, a bracket, and an axis break for one far value.

```yaml
# rank_line range shape. Do not paste this in as a short.
visual: rank_line
values: 380;310;420;370;4,200
labels_en: Shop A;Shop B;Shop C;Shop D;Shop E
labels_zh: A店;B店;C店;D店;E店
labels_zh_hk: A店;B店;C店;D店;E店
order: sorted
mark: ends
span: ends
break: last
span_en: 4,200 − 310 = 3,890 cups
span_zh: 4,200 − 310 = 3,890 杯
span_zh_hk: 4,200 − 310 = 3,890 杯
```


```yaml
# freq_bars shape. Do not paste this in as a short.
visual: freq_bars
labels: Small;Medium;Large
counts: 40;280;100
mark: tallest
footer_en: Mode = Medium
footer_zh: 众数 = 中杯
footer_zh_hk: 眾數 = 中杯
# tie: counts 40;150;150, footer Medium and Large
# none: counts 1;1;1, mark none
```

```yaml
# balance_line shape. Do not paste this in as a short.
visual: balance_line
values: 250;300;350;500
mean: 350
labels: A;B;C;D
left_en: 150 cups below
right_en: 150 cups above
footer_en: "−100 − 50 + 0 + 150 = 0"
footer_zh: "−100 − 50 + 0 + 150 = 0"
footer_zh_hk: "−100 − 50 + 0 + 150 = 0"
# mean aliases: center, fulcrum
```

```yaml
# box_line shape. Do not paste this in as a short.
visual: box_line
values: 280;310;360;390;420;4,200
break: last
span_en: 420 − 310 = 110 cups
span_zh: 420 − 310 = 110 杯
span_zh_hk: 420 − 310 = 110 杯
footer_en: 'End to end: 140 → 3,920 cups'
# Q1/Q3 default to nearest rank (0.25 × 6 = 1.5 → place 2; 0.75 × 6 = 4.5 → place 5)
# optional: q1: 310, q3: 420, median: 375
# outlier screen: fences: on   (or fences: 190;510); span_* then sits on the Q3 → upper-fence bracket, e.g. 1.5 × 80 = 120 cups
```

```yaml
# dev_bars shape. Do not paste this in as a short.
visual: dev_bars
values: 300;330;365;400;430
mean: 365
power: 2            # 1 = signed distances (default); 2 = times itself; 3, 4 for skew / kurtosis
labels_en: Day 1;Day 2;Day 3;Day 4;Day 5
labels_zh: 第1天;第2天;第3天;第4天;第5天
mark: far           # far (default) | none | all | 1;5
footer_en: Sum of squares = 10,900
footer_zh: 平方之和 = 10,900
# optional second shop on the same scale:
# values_b: 350;360;365;370;380
# name_a_en: Shop A / name_b_en: Shop B
```

```yaml
# ratio_bars shape. Do not paste this in as a short.
visual: ratio_bars
means: 300;3000     # each shop's average
sds: 30;150         # each shop's standard deviation, same unit
unit_en: cups
unit_zh: 杯
labels_en: Shop A;Shop B
labels_zh: A店;B店
mark: highest       # highest (default) | lowest | none | all | 1;2
footer_en: 'A: 10% of its day. B: 5%.'
footer_zh: A店：一天的10%；B店：5%
# quad_scatter shape. Do not paste this in as a short.
visual: quad_scatter
xs: 10000;12000;13000;16000;19000
ys: 300;330;360;400;460
mean_x: 14000
mean_y: 370
labels_en: Shop A;Shop B;Shop C;Shop D;Shop E
x_axis_en: Rent ($)
y_axis_en: Cups
mark: same
footer_en: "Products 880,000 / 5 = 176,000"

# quad_scatter ruler (correlation scale). Do not paste this in as a short.
visual: quad_scatter
mode: ruler
r: 0.996
left_en: Near −1
mid_en: Near 0
right_en: Near +1
footer_en: "Five shops: r ≈ +1.00"

```

Glossary item: `en`, `zh`, `zh_hk` (optional), `lock` (boolean). If `lock: true`, neither the bot nor an RA may paraphrase that pair.

## YouTube upload text

Optional. v1 writes a paste file only. There is no YouTube API upload, no JSON sidecar, and no copy from `objective_*` (objectives are deprecated authoring metadata; upload copy lives only here).

```yaml
youtube:
  description_en: |
    ...
  description_zh: |
    ...
  description_zh_hk: |
    ...
```

Each requested cell gets one file beside its MP4:

```
out/lessons/<ID>/cells/<ID>_<cell>.youtube.txt
```

Line 1 is the YouTube title. A blank line follows. The description body is the rest. A missing description still writes the file: the title, a blank line, and an empty body.

The factory builds the title from the short base title plus a language tag. The description follows the **speech** language, so `en+zh` uses `description_en`.

| Cell | Title |
|------|--------|
| `en` | `title_en` + ` (English)` |
| `zh` | `title_zh` + ` (普通话)` |
| `hk` | `title_zh_hk` + ` (粵語)` |
| `en+zh` | `title_en` + ` (English narration · bilingual slides 中英)` |
| `en+hk` | `title_en` + ` (English narration · bilingual slides 中英)` |
| `zh+en` | `title_zh` + `（普通话讲解 · 中英双语画面）` |
| `zh+hk` | `title_zh` + `（旁白：普通话 · 画面：繁體）` |
| `hk+en` | `title_zh_hk` + `（粵語講解 · 中英雙語畫面）` |
| `hk+zh` | `title_zh_hk` + `（旁白：粵語 · 畫面：简体）` |

One function, `langs.language_label(voice, second, kind)`, gives this wording to the title tag, the cover chip (bilingual covers read `语言 / 語言 / LANGUAGE` + the same phrase), and suggested playlist names (`langs.playlist_name("STAT M01", "zh", "en")` → `STAT M01 · 普通话讲解 · 中英双语画面`; printed only, nothing is renamed on YouTube). Set `VF_LEGACY_LANG_TAG=1` to get the old `Speech: … · Slides: …` / `旁白：… · 画面：…` tags back, e.g. to match titles already published.

English tags use a leading space and halfwidth parentheses. Chinese tags sit against the title and use fullwidth parentheses. Putonghua tags stay in 简体 (`画面`). Cantonese tags stay in 繁體 (`畫面`). The dot is `·`.

Limits, counted after trimming the description and on the full YouTube title including the tag:

- A description must be strictly less than 2500 characters. 2500 or more is an error.
- A mono YouTube title over 100 characters is an error when the base title itself is still within 100.
- A mono title over 100 is only a warning when the base title is already over 100, so an existing long cover title does not fail the lesson.
- A mixed-cell title over 100 is a warning. The speech/slides tag is longer, and some existing English titles plus that tag already pass 100. The sidecar is still written. Shorten the base title before upload.

`validate.py` prints title warnings and still exits 0. A description error exits 1.

### Series numbering and links

For ids shaped `<COURSE>-M<mm>-T<tt>-…` (e.g. `STAT-M01-T09-CV`) the factory adds, for new builds:

- **Title prefix** in the speech language in front of the title above (`youtube.series_prefix`, one function; course words in `youtube.COURSE_WORDS`): English speech `STAT 1.09 · `, Putonghua `统计 1.09 · `, Cantonese `統計 1.09 · `. Mixed cells follow the speech. An unknown course uses its code. The cover chip stays `1.09 · LESSON-ID`. Odd ids get no prefix. If only the prefix pushes a mono title over 100, it is a warning, not an error.
- **Description first line** in the speech language, then a blank line, then the body:
  - `Series: STAT M01 · Descriptive measures for a coffee chain · English · Lesson 09/15`
  - The module title comes from `minicourses/<COURSE>-M<mm>.yaml` (`title_en` / `title_zh` / `title_zh_hk` by speech; `VF_MINICOURSES=dir` overrides). It is left out when the file or title is missing.
  - `系列：STAT M01 · 咖啡连锁的描述性指标 · 普通话 · 第 09/15 课` / `系列：STAT M01 · 咖啡連鎖嘅描述性指標 · 粵語 · 第 09/15 課`
  - mixed cells use the same `language_label` phrase as the title tag.
  The total comes from `youtube.series.total`, the links file, or the count of `<COURSE>-M<mm>-T*.yaml` in the lesson folder; otherwise it is omitted (`Lesson 09`).
- **Previous / Next / Playlist lines** (`上一课/下一课/播放列表`, `上一課/下一課/播放清單`), same mix only, and only when the URL is known. No empty placeholders.
- **Cover**: the top-right id reads `1.09 · STAT-M01-T09-CV` (same corner and size).

Links, either in the lesson:

```yaml
youtube:
  series:
    total: 15
    prev_url_zh+en: https://youtu.be/XXXX
    next_url_zh+en: https://youtu.be/YYYY
    playlist_url_zh+en: https://www.youtube.com/playlist?list=PL...
```

or in `series_links.json` beside the lessons (or `VF_SERIES_LINKS=path`), generated from an upload results TSV:

```
python factory/series_links.py rollout.tsv --module STAT-M03 --lessons-dir lessons/STAT \
    --playlist zh=PL... --playlist hk+en=PL... -o lessons/STAT/series_links.json
```

Lesson fields win over the file. The built description (header + links + body) over 2300 characters is a warning; 2500 stays the hard limit on the body. `VF_LEGACY_YT_SERIES=1` turns off the prefix, header, links and cover number.

## Layout QA warnings (build and validate)

All of these are warnings; none fails a lesson unless a strict switch is set.

| Check | Where | Rule | Fix |
|-------|-------|------|-----|
| Max hold | `build.py` (real audio) | One stage still on screen > 20 s (`VF_HOLD_WARN`). With `VF_STRICT_HOLD=1` or `--strict-hold`, > 30 s (`VF_HOLD_FAIL`) fails the build, naming lesson, beat and stage. | Split that stage's `s<n>_*` script into two chunks / add a stage. |
| Hold estimate | `validate.py` | An `s<n>_*` line reads > 20 s at ~2.3 EN words/s or ~4.2 CJK chars/s. | Same. |
| Still count | `build.py` | Captions reach fewer stills than the stage plan. | Give every stage its own `s<n>_*` text. |
| Caption orphans | `build.py` | A sentence would end on a 1–2 word (EN) or ≤3 character (CJK) caption card. The wrapper now balances cards, so this should read 0. | Shorten or rephrase the sentence. |
| Blank panels | renderer | Reveal beats (`two_column`, `takeaway`, `example`) no longer show an empty panel: the panel that is not spoken yet is drawn dimmed, the spoken one gets a gold outline. `VF_LEGACY_REVEAL=1` restores the old reveal. | — |
| Numbered step text | `validate.py` | `step<n>_*` starts with `1.` / `2、` / `3)`; the row badge already numbers it (the renderer strips the prefix). | Drop the typed number. |
| Numbers in two_column | `validate.py` | Both `left_*` and `right_*` contain digits. | Prefer `rank_line`, `freq_bars` or `ratio_bars`. |

Steps rows (`layout: rows`) are left-aligned unless every row is an equation (contains `=`, `÷`, `×`, `≤`, … or TeX markup), which stay centred.

## Quiz schema

Quizzes support both open comprehension/transfer items and multiple-choice questions.

### Multiple choice format (Preferred for interactive shorts)

```yaml
quiz:
- id: Q1
  type: multiple_choice
  question_en: Question stem in English
  question_zh: 简体中文题干
  question_zh_hk: 繁體中文題幹
  options_en:
  - "A: First option"
  - "B: Second option"
  - "C: Third option"
  - "D: Fourth option"
  options_zh:
  - "A: 第一选项"
  - "B: 第二选项"
  - "C: 第三选项"
  - "D: 第四选项"
  options_zh_hk:
  - "A: 第一選項"
  - "B: 第二選項"
  - "C: 第三選項"
  - "D: 第四選項"
  answer: B
  explanation_en: Pedagogical rationale for correct answer.
  explanation_zh: 简明解析。
  explanation_zh_hk: 簡明解析。

## Normative validation contract
The structural rules in this section are mandatory. Examples elsewhere in this document are illustrative and do not override them.

### Validation profile
Before delivery, validate all of the following:

1. The YAML parses successfully as exactly one document.
2. `id` exactly matches the exported filename stem.
3. `course`, module, and lesson numbering are consistent with the requested lesson.
4. `duration_target_s` equals the sum of all beat `seconds`. A short module is often 60–240. A standalone teaching short may run longer when the beginner explanation needs it. `validate.py` currently errors only when the absolute gap exceeds 20 seconds.
5. Beat IDs are unique within the lesson.
6. Every `visual` is included in the visual enum in this schema.
7. Every beat contains the required on-screen fields for its visual.
8. Every unstaged beat contains exactly one complete speech trio: `en`, `zh`, and `zh_hk`.
9. Every staged beat contains the exact required stage count, with English, Simplified Chinese, and Hong Kong Traditional Chinese present at every stage.
10. A staged beat must not also contain whole-beat `en`, `zh`, or `zh_hk` speech.
11. Every `takeaway` contains `q1_en`, `q1_zh`, `q1_zh_hk`, `q2_en`, `q2_zh`, and `q2_zh_hk`.
12. Every multiple-choice question contains exactly four options in each language, a valid answer key, and an explanation in each language.
13. Locked glossary strings are unchanged.
14. The exported file contains no citation markers, Markdown fences, commentary, obsolete IDs, or invalid YAML escapes.
15. Re-open and parse the saved export. Validation of only an in-memory draft is insufficient.

### Machine-readable stage profile

```yaml
validation_profile:
  id_matches_filename: true
  duration_equals_beat_sum: true
  takeaway_questions:
    - q1_en
    - q1_zh
    - q1_zh_hk
    - q2_en
    - q2_zh
    - q2_zh_hk
  staged_speech:
    definition_card: 2
    formula: 2
    two_column: 3
    example: 3
    takeaway: 3
    three_column: 3
    steps: 3   # 4 or 5 for a numbered stack: one stage per row
    rank_line: 3
    freq_bars: 3
    balance_line: 3
    box_line: 3
    dev_bars: 3
    ratio_bars: 3
    quad_scatter: 3
    table_grid: 3
    schematic_chart: 3
    dag: 3
    pair: 3
    pair_chart: 3
    pair_box: 3
    pair_slope: 3
    redraw: 3
    turns: 3
    shrink: 3
    mix: 3
    coin: 3
  unstaged_visuals:
    - title_card
    - big_number
    - module_open
    - module_close
```

The profile documents validation expectations. It is not part of an individual lesson YAML unless an implementation explicitly requires it.

## Lesson-type profiles
A lesson does not need a fixed number of beats or a fixed duration, provided it stays within the supported duration range and its timing metadata is consistent.

### Topic lesson
A topic lesson normally contains:
1. a self-contained hook;
2. a definition or concept beat;
3. an explanation or comparison beat;
4. one worked example;
5. a takeaway that resolves the hook.

This five-beat pattern is guidance, not a schema requirement.

### Recap lesson
A recap lesson may contain four or more beats and may use `module_open`. It must still end with a `takeaway` that provides a complete decision rule. Its `duration_target_s` is the sum of its actual beats; it does not inherit a fixed duration from topic lessons.

## YAML scalar and escaping policy
Use one consistent scalar policy:

- Use plain scalars only for simple identifiers, booleans, enums, and numbers.
- Prefer single-quoted strings for ordinary text containing colons, comparison operators, brackets, backslashes, or Markdown-sensitive punctuation.
- Escape an apostrophe inside a single-quoted scalar by doubling it.
- Use `>-` for long spoken paragraphs when that improves readability.
- Use double quotes only when YAML escape processing is intentionally required.
- Never write invalid YAML escapes such as `\>`, `\<`, or `\=`.
- In ordinary text, write `>`, `<`, `>=`, and `<=` without a backslash.
- Reserve LaTeX-style backslashes for `formula_tex` fields.

## Numerical language contract

- In M01 descriptive lessons, variance / SD / covariance that describe the file divide by **n**. Do not document n−1 as the default inside these shorts.
- Each topic short stands alone: the hook must not depend on “last short” or “the covariance short.” Restate the file and any reused total in one sentence.
- Use `=` for exact identities under the stated model.
- Use `≈` or the word “approximately” for rounded results.
- Use “model probability” when parameters are supplied as assumptions.
- Use “estimated probability” only when parameters are estimated from data.
- Use “coverage” for probabilities of the form `P(X <= threshold)`.
- Use “guarantee” only for a genuine deterministic guarantee.
- Do not describe a mean as an exact expected observation, a percentile as a contractual promise, an approximation as exact, or a probability threshold as a complete operating policy.


## Visual contract

### Visual index (when to use)

| Visual | Use when | Stages (typical) |
|---|---|---|
| `rank_line` | Ordered chips: median, percentile place, range ends, quartile marks | written → ordered → mark/span/footer |
| `freq_bars` | Category counts / mode / modal class | labels → bars+counts → tallest/none |
| `balance_line` | Mean as seesaw (left pull = right pull) | values → fulcrum → pulls + footer |
| `box_line` | IQR box; add `fences` for outlier screen | values → Q1/Q3 → box[/fences] |
| `dev_bars` | Deviations, squares, cubes, fourth powers (`power`, optional `standardize`, `values_b`) | dots or products → bars → far + footer |
| `ratio_bars` | CV: SD vs own mean | raw SDs → own average → CV shares |
| `quad_scatter` | Covariance cloud; `mode: ruler` + `r` for correlation scale | points → means → products / pin |
| `steps` + `layout: rows` | Equation stack that must stay one line each | one speech stage per row |
| `series` / `table_grid` / `two_column` / `definition_card` / `title_card` / `takeaway` / `dag` | Data sheet, dials, compare, define, name, close, confounder | per SCHEMA stage table |

Prefer the dedicated visual over packing the same idea into `two_column` prose. Keep bilingual fields inside the budgets below.


The picture is language-neutral in structure. `--labels en` or `--labels zh` only swaps titles and column labels. Do not put full spoken sentences on the slide. Do not add a new visual type without changing `factory/slides.py` and this document in the same commit.

Digits and operators stay ASCII in every language (no full-width １２３ in Chinese lines). A combining mark (x̄, X̄) is painted with its base letter.

Mixed Chinese + digit lines match the Chinese. In any line with CJK, Latin letters and digits sit on the CJK baseline (they no longer float up). Inside a Chinese phrase (`六家里有四家不高于 390`, `A店`, a title with `24`), digits and letters are drawn in the CJK face itself when it has them (YaHei on Windows, Noto CJK on the box), so their height and weight match the characters; when the CJK face lacks them, the Latin face is scaled to the CJK digit height. An equation with a unit word (`1,400 / 4 = 350 杯`) keeps the Latin face, so it matches the pure-math line above it. The English half of a one-line pair (`比较哪些店  The Group`) keeps its own face. Rewording Chinese titles to avoid digits is no longer needed.

Short equations stay on one line. A line (or one language of a pair) with exactly one `=` or `≈`, at most 40 characters and 6 CJK characters, and a number on the right (`10,900 / 5 = 2,180`, `平方之和 = 10,900`, `第 4 位 = 390 杯`) is one unbreakable unit: the card shrinks it by up to 30% before it may wrap. Longer lines or two equations in one step (`48 × 48 = 2,304. 36 × 36 = 1,296.`) wrap as before, so give each equation its own step.

### Bilingual on-screen budgets

A bilingual cell (`en+zh`, `en+hk`, `zh+en`, `hk+en`) stacks both languages on one card. Keep each on-screen field within these limits (Latin characters for `_en`, CJK characters for `_zh` / `_zh_hk`). `validate.py` prints `WARN` lines past them; it does not fail the lesson.

| field | Latin | CJK |
|---|---:|---:|
| `title_*` | 32 | 14 |
| `left_*` / `right_*` | 28 | 12 |
| `step*_*` in a 4–5 row stack | 30 | 14 |
| `step*_*` in 3 columns, `col1_*`…`col3_*` | 40 | 18 |
| chips and bar labels (`values`, `labels`, `v*`, `l*`, `days`; `dev_bars` and `ratio_bars` bar labels; `quad_scatter` point labels) | 10 | 4 |
| `footer_*`, `rank_line` / `box_line` `span_*` | 36 | 16 |
| `formula_*` (per line), `gloss_*`, `setup_*`, `result_*` | 40 | 18 |
| `q1_*` / `q2_*`, `claim_*`, `next_*` | 45 | 20 |
| `module_open` `item*_*` | 30 | 14 |

Math lines print once: when the two languages of a field differ only by a unit word (at most 8 letters or CJK characters, same digits and operators, an `=` present), the bilingual card shows the primary line only. Write "1,400 / 4 = 350 cups" / "1,400 / 4 = 350 杯", not two different sentences. A multi-line field (a `definition_card` formula) prints once when every line is identical or the same equation up to a unit word (`CV = σ / μ × 100%` + `A: 30 / 300 × 100% = 10%` / `A店：…`).

Bilingual hierarchy: speech-language labels are primary (larger); the secondary language is smaller. On a `definition_card` / `formula`, show the numeric calc once (primary keeps words + calc; secondary is word-formula only when the arithmetic would otherwise duplicate).

Do not mid-wrap numbers or short equations in `table_grid`, `three_column`, or dense steps (`7200`, `48×48=2304`). Prefer `layout: rows`, denser footers, or a break before the figure.

CJK speech captions keep common compounds as one token (`门店`, `标准差`); wrap prefers punctuation. Authors should not rely on a mid-compound frame split.

## IDs

Teaching shorts use `MODULE-TOPIC`:

| Piece | What it is | Example |
|-------|------------|---------|
| `MODULE` | The module id, which already starts with the course | `STAT-M01`, `ECON-CH`, `GAME-M03` |
| `TOPIC` | **2–4 letters**, unique inside that module | `DE` data is not evidence, `SET` dataset, `OC` opportunity cost |

A short is `STAT-M01-DE`. Bookends stay `STAT-M01-IN` and `STAT-M01-OUT`. The old `01` variant slot is not used. A later retake of the same short can add `-02`, but the tree does not ship one. The factory only requires that `id` equals the filename and never collides.

A published micro-case may keep its approved id. `ACC-01` is `lessons/ACC/ACC-01.yaml`, one case video. It is not a topic inside `ACC-M01` or `ACC-M02`, and those module lessons stay as they are.

Two topic codes were lengthened so they would not collide with a bookend: auditor independence is `AUD-M01-IND`, the innovation cluster is `GBA-M02-INN`.

Faculty edit sheet: Author tab, Download Excel. Yellow cells are the speech and labels. Import Excel merges them back into the YAML, keeps a `.bak`, and refuses the write if `validate.py` fails. CLI: `python3 factory/xlsx_lesson.py export lessons/STAT/STAT-M01-DE.yaml`. The RA review zip includes one workbook per short under `xlsx/`. Needs `openpyxl` (`requirements.txt`).

Module files are `AREA-M##` (`ECON-M01`). Bookend shorts are `{MODULE}-IN` and `{MODULE}-OUT` (`ACC-M01-IN`). Those ids have no variant slot.

Beat `id` is a different namespace: `hook`, `define`, `takeaway` inside one lesson. It is the audio filename, not part of the lesson id.

## File naming

```
lessons/<AREA>/<ID>.yaml
modules/<AREA-M##>.yaml
out/lessons/<ID>/slides/<lang or zh+en>/<nn>_<beat_id>[_sN].png
out/lessons/<ID>/preview/<lang>/…
out/lessons/<ID>/audio/{en,zh_cn,zh_hk}/<beat_id>.mp3
out/lessons/<ID>/cells/<ID>_{en,zh,hk,en+zh,…}.mp4
out/lessons/<ID>/cells/<ID>_{en,zh,hk,en+zh,…}.youtube.txt
```

The `.youtube.txt` file is the paste title and description for that cell. See **YouTube upload text**.

`out/` in these paths is the lesson output root. The default is `<Downloads>/video-factory-out`. Set `VF_OUT` or pass `--out` only to override it. If Downloads cannot be used, the root falls back to `<repo>/out`. Lesson YAML stays in `lessons/`. See `docs/SETUP.md`.

Primary language sets voice, captions, and primary slide labels: `en`, `zh` (Putonghua / 简), `hk` (Cantonese / 繁). A name with `+second` adds that language on the slides, for example `en+zh` is English speech and captions with bilingual English + 简 slides. Voice and captions stay the same language.

Faculty do not start from `briefs/`. Use the console Check tab and `docs/SOP-faculty.html`. Course zips: `out/_packs/CUHK-VF-{ECON,ACC,GBA}.zip`.

Draft a new short with `docs/AUTHORING_PROMPT.md`. Revise an existing YAML with `docs/REVISE_PROMPT.md`. Before delivery, run `docs/QA_CHECKLIST.md`.

## Mini-courses

A mini-course is a collection of standalone shorts on one larger topic. It is not a module. Building the index file paints each short and does not concatenate them. It is not bound by the six-lesson or 5–10 minute module cap.

Index files live in `minicourses/<id>.yaml` with `kind: minicourse` and a `lessons:` list. The live collections are `STAT-M01` (syllabus `docs/courses/STAT-M01.md`), `STAT-M02` (syllabus `docs/courses/STAT-M02.md`), `STAT-M03` (syllabus `docs/courses/STAT-M03.md`: fifteen distribution shorts, `STAT-M03-T01-INTRO` through `STAT-M03-T15-RECAP`), `STAT-M05` (syllabus `docs/courses/STAT-M05.md`: fifteen hypothesis-testing shorts, `STAT-M05-T01-FRAME` through `STAT-M05-T15-RECAP`), and `STAT-M06` (syllabus `docs/courses/STAT-M06.md`: fifteen simple-regression shorts, `STAT-M06-T01-SCATT` through `STAT-M06-T15-RECAP`), and `STAT-M07` (syllabus `docs/courses/STAT-M07.md`: fifteen multiple-regression and store-experiment shorts, `STAT-M07-T01-TWOVR` through `STAT-M07-T15-RECAP`). `STAT-M08` (syllabus `docs/courses/STAT-M08.md`: fifteen logistic-regression and customer-choice shorts, `STAT-M08-T01-BINRY` through `STAT-M08-T15-RECAP`). `STAT-M09` (syllabus `docs/courses/STAT-M09.md`: fifteen time-series and demand-forecasting shorts, `STAT-M09-T01-TIMED` through `STAT-M09-T15-RECAP`). `STAT-M10` (syllabus `docs/courses/STAT-M10.md`: fifteen applied A/B-testing shorts, `STAT-M10-T01-COUNT` through `STAT-M10-T15-RECAP`). `STAT-M04` (syllabus `docs/courses/STAT-M04.md`: fifteen sampling and interval shorts, `STAT-M04-T01-INTRO` through `STAT-M04-T15-RECAP`) An earlier hybrid draft is archived at `lessons/_attic/STAT-M04-hybrid/`. Build each short on its own. The factory does not concatenate a mini-course. The earlier chapter modules `STAT-M01` through `STAT-M40` are archived under `modules/_attic/chapter-series/`; their shorts are under `lessons/_attic/STAT-chapter/`. Do not restore those module files while the mini-courses use the same ids.
