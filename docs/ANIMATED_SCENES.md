# Animated scenes

`visual: animated` is an opt-in moving scene. Counters, a ten-frame, and a number sentence are drawn with [Manim Community](https://www.manim.community/). Slide lessons do not import this path and do not need Manim installed.

Install it only when a lesson asks for it:

```bash
python -m pip install -r requirements-manim.txt
```

On Debian or Ubuntu, a source build of the Cairo binding also needs `pkg-config`, `libcairo2-dev`, `libpango1.0-dev`, and `python3-dev`. `fonts-noto-cjk` supplies the on-screen Chinese. The factory file `fonts/CJKFallback.ttf` is the fallback.

## Authoring

Any beat may set `visual: animated`. A hook, a definition, a middle step, or a takeaway can be a moving scene, and the beats around it can stay on the slide cards they already use. The factory does not assign a role to slides or to Manim. `visual: animated` is a choice on that beat alone.

```yaml
- id: thirteen
  visual: animated
  scene: ten_and_ones
  count: 13
  seconds: 14
  s1_en: "Thirteen counters. They fill a frame of ten."
  s1_zh: "十三个圆片。它们填满一个十格框。"
  s1_zh_hk: "十三個圓片。佢哋填滿一個十格框。"
  s2_en: "The full frame stays together. That is one ten, and three ones are left."
  s2_zh: "满框留在一起，就是一个十，还剩三个一。"
  s2_zh_hk: "滿框留喺一齊，就係一個十，仲剩三個一。"
  s3_en: "Thirteen equals ten plus three."
  s3_zh: "十三等于十加三。"
  s3_zh_hk: "十三等於十加三。"
```

`scene` names a registered scene. The registry is `factory/scene_registry.py`. Each scene has a step count, a parameter check, and a per-language label table. `title_card` and `takeaway` are slide visuals, not registry scenes. A beat uses one or the other.

The scenes are `one_ten`, `ten_and_ones`, `make_ten`, `count_objects`, `number_track`, `ordinal_row`, `pair_counters`, `part_whole`, `number_blocks`, `estimate_group`, `row_match`, `place_sum`, `column_calc`, `equal_groups`, `shape_line`, `flat_shape`, `shape_join`, `solid_shape`, `object_place`, `measure_line`, `coin_row`, `day_time`, `lesson_hook`, and `lesson_takeaway`.

- `one_ten` takes `count` from 10 to 20 and four spoken lines. Ten counters start as single ones, gather into one frame, and the frame is labelled "one ten". The ones that do not fit then sit beside it, the child is asked how many, and the last line answers. The demo uses 13, so the answer is three.
- `ten_and_ones` takes `count` from 10 to 20. The demo uses 13: ten counters fill the frame, three sit beside it, and the sentence is `13 = 10 + 3`. `count: 20` fills two frames and the sentence is `20 = 10 + 10`. In a 9:16 frame the two frames stack; in 16:9 they stay side by side. One frame is unchanged.
- `make_ten` takes `a` (1–9) and `b`. `b` must be large enough to fill the empty cells and `a + b` must stay within 20. The demo uses 9 and 8. One of the eight moves into the empty cell: `9 + 1 = 10`, then `10 + 7 = 17`.
- `count_objects` takes `mode` and `count`. `mode: count` lights counters one by one and writes the number on each (touch each once). `count` is 1 to 20. `mode: rearrange` moves that same set into a circle and keeps the total. `mode: zero` needs `count: 0`: an empty tray, then 0. Three spoken lines.
- `number_track` takes `low`, `high`, `start`, and `end`. The track runs from `low` to `high`. Use `0` and `20` for the classroom track. In 16:9 that track is one row, so a hop across 10 is a sideways move. In 9:16 it wraps onto the next row only when a cell would be too small to read. Every row reads left to right, and the next row starts at the left. A 0–20 track is six cells wide: 0–5, then 6–11, then 12–17, then 18–20. The marker lands on each spoken number, including the number it starts on: "Nine. Ten. Eleven. Twelve." lands on 9, then 10, then 11, then 12. Word starts come from the TTS sidecar. Without them the hops share the step evenly. A hop that passes 10 is marked "cross ten". The result number stands on its own line. "One more" (or "One less") and "Cross ten" stack under the track, one short label per line, at the same size, so they do not sit beside the number. `0 <= low < high <= 30`, the track is at most 20 steps long, and `start` and `end` sit on the track and differ. Three spoken lines.
- `ordinal_row` takes `n`, `mark`, `direction`, and `mode`. `n` is 1 to 20 tokens. `mark` is the marked token, counted from the left, so the star stays put when the question names the other end. `direction` is `left` or `right`. `mode: ordinal` pops `1st`, `2nd`, `3rd` (第一、第二、第三) one by one up to that token, and the highlight box moves with each spoken place. `mode: total` counts every token and shows how many. Place labels (`1st`, `2nd`, 第一) and count labels (`1`, `2`, 一) sit centred above each token, at least 48px at 1080p and 56px on a 1920-tall 9:16 frame, and the token row is about twice the old cap where the frame has the room. In 9:16 the six tokens use the safe width, and the centre spacing is at least the label plus 16px (the label may shrink, but not below 44px). The count lands on the spoken words from the TTS sidecar; without them the steps share the line evenly. In 9:16 a long ordinal row snakes, so the next token sits beside the one before it. `one_row: true` keeps every token on one line in the hook, the row, and the takeaway, scaling the tokens to fit, with each place label above its own token. A later place lesson can reuse the scene by changing `n`, `mark`, and `direction`. Three spoken lines.
- `count_objects` in `mode: count` lights each counter as that number is spoken, using the same word starts. `ten_and_ones` moves one counter into place per spoken number on its first line when the sidecar has one word per counter (the 1-to-13 count). A line that is not a count, such as two full frames, keeps one shared motion.
- `pair_counters` takes `n` from 0 to 20. The counters start slightly apart and slide into `n // 2` pairs. A leftover counter (`n % 2`) stays alone and gets a gold ring on the last line. Pair labels (`1`, `2`, or 一, 二) land on the spoken count, and the highlight box moves with them. Labels are at least 48px at 1080p and 56px on a 1920-tall 9:16 frame, and a row keeps at least 16px between labels (the label may shrink, but not below 44px). In 9:16 a long set uses three pairs across so the row fills the safe width. The count uses TTS word starts; without them the pairs share the line evenly. Three spoken lines.
- `part_whole` takes `a` and `b`, each an integer from 0 to 9, not both 0, with `a + b` from 1 to 18. A part of 0 is an empty mat, a place with nothing on it. Empty circles are only counters that move away. The counters start as two coloured parts. Part labels (digits, or 三 and 四) land on the two spoken number words, and the highlight box moves from one label to the other. On the last line the parts slide together, a bracket joins them, and the bond reads `whole = a + b`. Optional `also` is another left-hand part of the same whole (not equal to `a`): the counters move to that split, the labels land on the new parts, and the parts then slide together while the whole stays put. Optional `cover` is `a` or `b`: that part is covered and the bond is read as `whole − covered = kept`, drawn with a minus sign as wide as `=` and `+`. Optional `leave` is `a` or `b`, and is not used with `also` or `cover`: on the last line those counters move away, landing on the spoken word for the part that leaves, then the difference lands on the spoken word for the part that stays. An empty circle remains in each spot, and the bond is the same subtraction. Taking away a part of 0 moves no counters, so no empty circle appears, and the bond is `whole − 0 = whole`. Taking every counter away leaves an empty circle in each spot and `whole − whole = 0`. Without those word timings the two motions share the line evenly. A part of five counters or fewer stays on one row in both aspects. A longer part may wrap in 9:16. `also` and `cover` are not used together. An optional `whole` must equal `a + b`. Labels share one reference-glyph centre, at least 48px at 1080p and 56px on a 1920-tall 9:16 frame, with at least 16px between the two labels. The count uses TTS word starts; without them the two labels share the line evenly. Three spoken lines.
- `number_blocks` takes `mode` (`tens`, `compare`, `order`, `hop`, or `groups`) and three spoken lines. `tens` takes `count` from 0 to 999. From 0 to 100 it draws that many bundles of ten, then the leftover ones. Zero ones are an empty mat with 0, the same empty-mat idea as a part of 0. `rods_only: true` skips that mat and the tens-and-ones title, and shows the rods and the number. The bundles land on the spoken tens when the first line ends in one word per bundle ("Ten, twenty."); otherwise they share that line. The ones, or the empty mat, appear on the second line, and the number on the third. `pair_ones: true` puts those ones into pairs and rings one leftover. The cubes, the pair box, and the ring stay at least the label floor (48px at 1080p, 56px on a 1920-tall 9:16 frame); the rods shrink if the frame is short. Above 100 the same mode draws hundred-squares, then the tens and ones, then the number. An empty tens or ones place is a 0 mat. `rows: true` is only for `count: 100`: ten rows of ten squares, the first row on the first line and the other nine on the second, instead of ten rods. A count of 100 without `rows` stays ten rods. `compare` takes `a` and `b` from 0 to 999, shows one and then the other, and rings the larger number. Numbers up to 100 stay ten-rods and ones. A number above 100 uses hundred-squares. `symbol: true` writes `<`, `>`, or `=` between them and may set `a` equal to `b`. Without `symbol`, the two numbers still have to differ. `order` takes `a` and `b`, and may add `n` and `mark`: two to four values from 0 to 999, drawn left to right in that order. In 9:16, four values sit in two rows. `hop` takes `start` and `end` from 0 to 999. They differ, and they are at most five steps apart, so the row is one left-to-right line in both 16:9 and 9:16. The marker lands on each spoken number, including the number it starts on. A hop that ends below its start is titled Count back; a hop that ends higher keeps Count on. `groups` takes `a` (how many in a box, 2–5), `n` (how many boxes, 1–6), and optional `b` (loose counters, fewer than one box). The total stays within 20. `a` may instead be 20, 25, 50, or 100, with `n` from 1 to 6 and no loose counters: each tray is a grid of that many dots, and the running totals under the trays land on the spoken count. In 9:16, boxes of five use two columns so those totals stay at least 48px. A loose counter is ringed on the last line. This scene is for numbers the 0–20 scenes cannot show. A lesson that fits `one_ten`, `ten_and_ones`, `number_track`, `pair_counters`, or `part_whole` should keep using those. Four-digit numbers extend the same scene. `tens` accepts `count` from 1000 to 9999 and draws thousands, hundreds, tens, and ones. An empty place is a 0 mat. Place headings are `1000`, `100`, `10`, and `1` in English, and 千, 百, 十位, 个 or 個 in Chinese. Chinese headings are mounted after the blocks are fitted and stay at the label floor. The tens heading is 十位, because a lone 十 reads as a plus. `exchange: true` is only `count: 1000`: one hundred-grid, then ten hundred-grids, then `=` and one thousand. `focus` is `thousands`, `hundreds`, `tens`, or `ones` and rings that column. `also` draws a second four-digit number beside `count`; the zero note sits on its own line. `mode: numeral` takes `n` from 1000 to 9999 and an optional different `also`. It writes the digits with the same place headings. `compare` and `order` accept 0 to 9999. When both compared numbers are at least 1000 and they differ, a second ring marks the first place that differs. The `<`, `>`, and `=` glyphs stay the font’s own and scale with the pair. `hop` still uses step 1 within five steps. Omitting `step` keeps that ones hop, including every existing 0–999 hop on one row. `step: 100` is one to seven hundreds, so eight values fit, and a hop that ends below its start is still titled Count back. A hop with a four-digit end, or with `step: 100`, wraps onto extra rows so the numerals stay near the label floor. `groups` may use `a` of 200, 250, 500, or 1000, with `n` from 1 to 6 and no loose extra. Each tray is hundred-grids (250 adds a fifty), or one thousand, and the running total under each tray lands on the spoken count. The 2–5 boxes and the 20, 25, 50, and 100 trays keep their old drawing path. A takeaway cue `kind: tens` above 999 is a four-place picture, except `count: 1000`, which draws ten hundred-squares, `=`, one thousand, and the digits 1000. `kind: compare` and `kind: tiles` accept 0 to 9999. `kind: groups` accepts 200, 250, 500, and 1000.
- `estimate_group` takes `count` from 11 to 29, and the count must leave some ones (23, not 20), plus `part`: `pile`, `ten`, `guess`, `count`, or `close`. One spoken line each, so each step is its own beat. `pile` is only the messy counters. `ten` starts with that pile beside an empty ten-frame and moves ten counters out of the pile into the frame. `guess` keeps that picture and shows the guess (that many tens, so 20 for 23). `count` groups the remaining counters into the second ten and the ones, landing on "Ten. Twenty. Twenty-one. Twenty-two. Twenty-three." `close` holds the two tens, the ones, the guess, and the count. The frame never sits on top of the pile. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. Without word timings the five landings share the line evenly. A `reference` of 50 or 100 opts into P2 reference estimation and does not change that 11–29 path. `count` is then the other collection: greater than the reference, at most 999, and at most six groups. `times` is 2 to 6. The recorded estimate is that many times the reference, so three times 50 is about 150. `part` is `ref`, `compare`, `check`, or `spread`, and each part is three spoken lines. `ref` shows one counted tray, then its number, then a ring. `compare` keeps that tray, then shows that many copies, then writes the estimate. The true count stays hidden. `check` keeps the estimate on screen and counts full trays plus a remainder. The running totals land on the second line. `spread: true` on `check`, or `part: spread`, eases those groups apart while the number stays. In 9:16, three trays of 100 stack. The same label floor applies.
- `row_match` takes `a` and `b` from 0 to 12, and `part`: `rows`, `match`, `gap`, `hold`, or `equal`. One spoken line each, so each step is its own beat. `rows` shows the two rows. `match` draws a line from each counter to its partner. `gap` rings the counters with no partner, one ring per spoken number, and shows how many. `hold` keeps that picture. `equal` needs the same count on both rows and shows 0. The counters and the number stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in. A lesson that only rings the larger of two numbers should keep `number_blocks` `compare`.
- `place_sum` takes `op` (`add` or `sub`), `a` and `b` from 0 to 99, and optional `c` for an addition. Three spoken lines: the numbers, the ones, then the tens. Ones sit under ones. A number below 10 leaves the tens cell empty, so 6 in 58 − 6 is six ones. Ten ones become a new ten, drawn full size above the tens. A subtraction stays inside each column. The answer stays within 99. The minus sign is the take-away sign, not a negative number. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in.
- `equal_groups` is the P2 multiplication picture. `number_blocks` mode `groups` is unchanged (group size 2–5, or trays of 20, 25, 50, and 100). `equal_groups` takes `mode` and three spoken lines. `groups` takes `groups` (1–10) and `each` (1–10), at most 40 counters. A 1 is one tray, or one in a tray; 2–10 draws the same picture as before. It shows: the trays, then a label for the number of groups, then a label for the number in one tray. `unequal` takes `counts` (2–5 trays, 1–10 each, not all the same, total at most 20) and shows the total, then that the groups are not equal. `rearrange` takes those counts and `each`. `each` must divide the total and the new grouping must differ. One counter moves only when its group cannot keep it. The total stays on screen. `sentence` takes `groups` (2–6), `each` (1–10), and `action` `write`, `contrast`, or `story`. `write` shows one addend per tray (`4 + 4 + 4 = 12`), then `3 × 4 = 12` with the × sign named, then the product. `contrast` shows `3 + 4 = 7`, then `3 × 4 = 12`, then `4 × 3 = 12`. It does not use 2 × 2, because 2 + 2 equals that product. `story` shows the trays, what each factor counts, both factor orders, and the total with its unit. Optional `left_en`, `left_zh`, `left_zh_hk`, `right_en`, `right_zh`, `right_zh_hk`, `unit_en`, `unit_zh`, and `unit_zh_hk` are those words. Omit them and the labels stay "4 groups" and "5 in each". `array` takes `rows` (1–10), `cols` (1–10), at most 80 counters, and `action` `count`, `turn`, `pair`, `parts`, `fact`, or `story`. A row or a column of 1 is legal. Turning a one-row array ends as a one-column array, and the frame already holds both layouts so the labels stay above the caption. `fact` writes one product and does not show the swapped order. `story` shows what each factor counts, both orders, and the unit (`left_*`, `right_*`, `unit_*`). `count` shows the array, then counts the rows, then counts the columns. The running totals land on the spoken numbers. `turn` rotates the whole array 90 degrees. One counter keeps a dark ring, and no counter is added or removed, so `3 × 4 = 4 × 3`. `pair` names the number of rows and the number in each row, then writes both orders. `parts` also takes `k` (1 to one less than the rows). It splits the rows into `k` and the rest, writes both part totals with a gap between them, then turns the array and writes both orders. `facts` takes `each` (1–10), `groups` (1–10), and `more` (0 or 1). The finished set stays within 10 groups and 100 counters. Without `action`, the first line skip-counts the starting groups, the second line writes that fact, and the third line adds one group when `more` is 1. `action: neighbour` needs `more: 1`. It shows the starting groups and their fact, then one extra tray, the amount added on its own line, and the bridge sum (`24 + 4 = 28`), then the next fact. It does not skip-count. `split` takes `a`, `b`, `k`, and `op` (`+` or `-`). `b` (2–10) is the number that stays in each group. `+` needs `a` from 2 to 10 and `k` from 1 to `a - 1`: the first part is `k` rows of `b`, the second is `a - k` rows, a dashed line sits between them, both part totals appear with a gap, then the sum and the product. A double is a `+` split whose parts are equal (`k` is half of `a`). `-` starts from `k` groups, with `k` from `a + 1` to 10 and `a` from 2 to 9, then crosses out `k - a` whole groups. Its title is the take-away, not "two parts". `9 × 7` is `a: 9`, `b: 7`, `k: 10`, `op: "-"`, so ten groups of seven become `70 − 7 = 63`. A split stays within 100 counters. In 9:16 a long tray row uses two columns, and a tall array scales to the frame. × and = stay the font's own glyphs. A fit scales a whole equation together, so those signs are not stretched into bars. Part totals and skip-counts keep a gap wider than a digit. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. `zero` takes `groups` and `each` from 0 to 10, and one of them is 0. `each: 0` draws that many empty trays, each labelled Empty (空), then the groups label, then `n × 0 = 0`. `groups: 0` draws no trays: the label is "No trays taken" (没有取盘 / 沒有取盤), then what each tray would have held, then `0 × n = 0`. `0 × 0` uses that same empty stage. `action: contrast` needs `each: 0` and at least one tray. It shows the empty trays, then `n × 0 = 0`, then `n + 0 = n`. `table` takes `cells`, one to four factor pairs, and `action` `track`, `blank`, or `pairs`. A third value is the product, or a sum such as `42+7`. `blank` leaves every product box empty. `track` reveals up to three filled cells. `pairs` reveals four cells, two at a time. `methods: true` adds counted, derived, recalled, and looked up on the last line. A blank row is titled Blank products. A method track is titled Known facts. A pairs beat is titled A small part. A contrast callout sits on its own line under the plus equation. × and = stay the font's own glyphs. This scene is opt-in.
- `column_calc` takes `op` (`add`, `sub`, or `pair`). `add` takes `a` and `b`, and optional `c`, each from 0 to 999, with the total within 999. `sub` takes `a` and `b` with `0 <= b <= a <= 999`. `pair` takes three numbers in that same range whose total stays within 999, and two of them must make a ten (10, 20, 100, 200, …). The friendliest pair is the roundest ten; a tie prefers the larger sum, then the pair that starts further left. Columns are H / T / O when any number or the result is at least 100, and T / O otherwise. Headers are H T O, 百 十 个, or 百 十 個. A leading zero stays blank, so 2 in 235 + 2 is two ones. Spoken lines are the setup, then one line per column from the ones. A pair is three lines. Addition writes the column digit and slides a small carried digit (1 or 2) into the next column. Subtraction exchanges before it writes: a short column borrows from the next non-zero column, a skipped 0 becomes 9, and the short column gains 10. 52 − 27 crosses out 5 tens, writes 4 tens, and turns 2 ones into 12 ones, with a label that the amount is still 52. 80 − 46 turns 8 tens into 7 and 0 ones into 10. The minus sign is the take-away sign, not a negative number. A pair highlights those two numbers, joins them (`198 + 2 = 200`), then adds the number that is left (`200 + 37 = 237`). Every addend stays on screen. Digits and headers stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. A carry is smaller, and still at least 36px at 1080p and 42px on that 9:16 frame. This scene is opt-in. `place_sum` is unchanged.
- `shape_line` takes `part`: `marks`, `lines`, or `routes`. Three spoken lines. `marks` counts `n` places (1 to 4) on the second line. `lines` shows a straight line, then a curve. `routes` shows two places, then one straight line, then a curve through the same places. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in.
- `flat_shape` takes `part`: `one`, `row`, or `turn`, and `kind` (`triangle`, `quad`, `pentagon`, `hexagon`, or `circle`). Three spoken lines. `one` draws the shape, counts its straight sides on the second line, then shows the name. A circle has no straight sides. `row` takes `items`, one to three kinds, one shape per line. `turn` rotates one shape. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in.
- `shape_join` takes `result`: `quad`, `triangle`, `pentagon`, or `hexagon`. Three spoken lines. Two pieces start apart, slide together, and the last line traces only the outside. The line where they meet stays inside. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in.
- `solid_shape` takes `items`, one or two of `prism`, `cylinder`, `pyramid`, `cone`, or `sphere`, and `part` `pair`, `turn`, or `stack`. Three spoken lines. A pair shows the first solid, then the second. Optional `turns` is one angle per item, applied before that solid appears, so a can can stand and then lie on its side. `turn` rotates one solid during the second line. `stack` sets the second solid down onto the first. The drawing shows the whole model, not only an outline. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in. A solid takeaway cue may set `turn` on one shape, or `items` with `layout: stack`.
- `object_place` takes `layout` (`row`, `column`, or `depth`) and `items` (`ball`, `book`, or `cup`). Three spoken lines. `row` is left to right and may hold two or three objects, so the middle one can sit between the others. `column` puts the first object over the second. `depth` puts the first object nearer an arrow; the arrow is the child, looking along the floor, and nearer is in front. `focus` is the item that receives a ring on the second line (the first item when it is omitted). Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in. A takeaway cue may use `kind: place` with the same `layout` and `items`.
- `measure_line` takes `mode` (`length`, `distance`, `units`, `scale`, `reference`, or `tools`). Three spoken lines. `length` compares two strips (`a` and `b`, 1 to 10) with `action` `look`, `align`, `match`, `width`, or `ends`. `align` slides the second strip so the left ends meet. `distance` draws two straight gaps from one start, with `action` `straight`, `nearer`, or `route`. `units` covers a strip with equal tiles (`cover`, `more`, or `size`). `scale` is a centimetre line: `one` marks the first space, `place` reads an end, and `spaces` counts spaces rather than marks. `reference` shows a span, repeated copies, or the copies and then the scale. `tools` shows a 15 cm ruler and a 60 cm tape. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in. A takeaway cue may use `kind: measure` with `mode` `length`, `distance`, `units`, or `ruler`.
- `coin_row` takes `part` (`show`, `pair`, `price`, `total`, `swap`, or `cent`). Three spoken lines. Coins are labelled tokens for 10¢, 20¢, 50¢, $1, $2, $5, and $10, all the same size, not drawings of real coins. `show` and `pair` ring `focus` on the second line. `price` takes one or two `prices` in cents. `total` adds the coins and shows the sum. `swap` replaces `coins` with `into`. `cent` writes how many cents that one coin is. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in. A takeaway cue may use `kind: coin` with `coin`, `price`, `coins`, or `coins` and `into`.
- `day_time` takes `mode` (`clock`, `hops`, `week`, `months`, or `calendar`). Three spoken lines. `clock` takes `hour` 1 to 12, `minute` 0 or 30, and `hand` `hour` or `minute`. The short hand moves halfway toward the next hour at half past. `hops` counts 1 to 4 hours from `start`, and the hour after 12 is 1. `week` is the seven days, Monday through Sunday. `months` is 1 through 12. `calendar` draws one month (`year`, `month`, `day`) with Monday in the first column and marks that day. Labels stay at least 48px at 1080p and 56px on a 1920-tall 9:16 frame. This scene is opt-in. A takeaway cue may use `kind: time` with `mode` `clock`, `hops`, `week`, `months`, or `day`.
- `lesson_hook` takes `motif` (`counters`, `ten_frame`, `track`, `ordinal`, `pairs`, `parts`, `shapes`, `measure`, `money`, or `time`) and one spoken line (`s1`). A shapes hook sets `kind` to a flat shape, a solid, or `line`. The grade tag and the `title_*` fade in, then the motif. `shown: true` puts the grade, the title, and the motif on screen at the start of the line, so the caption is not read over a blank frame. The grade tag is `P1` in English and `小一` in Chinese, drawn large enough that the two characters stay separate. `grade: P2` uses `P2` and `小二` instead. Omitting `grade` keeps `P1` / `小一`. An ordinal hook may set `n` and `mark` (six tokens, the third one marked, when they are omitted). Those tokens are about twice the previous size. A pairs hook may set `n` (eight counters when it is omitted). A parts hook may set `a` and `b` (3 and 4 when they are omitted, and either part may be 0). In 9:16 the title and the picture each fill the safe width. A long parts title wraps onto two centred lines so each line stays at least 52px on a 1920-tall frame, and the grade tag keeps its own size. A counters, ten-frame, or track title that does not fit the 9:16 frame on one line wraps onto two centred lines as well, so the picture stays the size a short title would leave. 16:9 stays one line.
- `lesson_takeaway` takes the same `motif` and three spoken lines, or four when `s4` is written. Each line fades in, in order, with its own cue. The words on screen are the spoken lines. Every takeaway, including a three-line one, is the same grid: the frame minus 8% on each side, a heading band, and the caption band, split into one equal cell per line. The gap between pictures is a quarter of the row. In 16:9 the picture column is 40% of that width and the sentence column is 60%, with at least 40px at 1080p between the picture (labels included) and the sentence. The body face is one size for every row and every language, at least 44px at 1080p and 52px on a 1920-tall 9:16 frame. A line that is wider than its column breaks at a sentence or a word, and Chinese breaks only at punctuation. In 9:16 each wrapped line is centred, and the rows are centred in the band between the heading and the caption. The heading is the same size in every language. In 9:16 a heading that would touch the gold progress bar is lowered so its top clears that bar. A heading that already clears the bar stays put. A circle of counters keeps its total clearly to the right of the dots. A counters recap with `count` lights that many counters on the first line, one per spoken number, then shows the total, moves the counters into a circle beside that same total, and ends on an empty tray with 0. A ten-frame recap shows one full frame, a frame plus three ones with 13, two full frames with 20, then highlights the ten and counts the three ones. An ordinal recap with `n` and `mark` shows the total, the place from the left, the place from the right, and the same row with the total still beside the marked token. In 9:16 those four token rows share one size, about 80% of the safe width. A pairs recap with `n` shows that count paired, the next count with one left over, and a pair of two. `also` adds a fourth cue: that many counters in rows of five pairs, at the same counter size, with a leftover ringed. In 9:16 those rows share one size, about 80% of the safe width. A parts recap sets `bonds`, one to four cues. Each cue is `[left, right]` (two colours) or `[whole]` (one green row). A part of 0 is an empty mat beside the other part. A one-number cue stays one green row. A negative right part, such as `[3, -2]`, keeps the left counters and draws that many empty circles beside them, the part that was taken away. A kept part of 0, such as `[0, -4]`, draws only those empty circles. In 9:16 those rows share one size, about 80% of the safe width. A takeaway may also set `cues`, one picture per spoken line. Those pictures replace the motif, including the track motif's fixed rows (9–12, 17–20, and 12 down to 9). `kind: tens` draws that many ten-rods and one-cubes (`count` 0–100). Above 100 the same cue draws hundred-squares, ten-rods, and ones, with a 0 for an empty place (`count` up to 999). `rows: true` on `count: 100` draws the ten-by-ten square. Every tens row in one takeaway uses the same rod and the same cube, so a cube stays much smaller than a rod and ten rods are that same rod in two rows of five. Six rods stay one row, with the ones under them. `kind: compare` draws `a` and `b` (0–999) with every ten-rod and every one-cube when both are at most 100, the ones beside the rods, leaves at least 40px at 1080p between the two numbers, and rings the larger number together with its blocks. Above 100 it draws hundred-squares. The same number twice is the equal pair, with no ring. `kind: tens_mark` with `a` and `b` draws both numbers and outlines their ten-rods. With `rods` alone it draws that many ten-rods (four when omitted). `kind: tiles` draws `values` left to right, each from 0 to 999. `kind: pairs` draws `n` boxes of two, plus `extra: 1` for one loose counter. `kind: groups` draws `n` boxes of `a` counters (`a` is 2–5, `n` is 1–6), plus optional `extra` loose counters fewer than one box, with the total at most 20. `a` may instead be 20, 25, 50, or 100, with no loose counters. `kind: counters` draws `n` counters. `kind: measure`, `kind: coin`, and `kind: time` draw the everyday-maths pictures from `measure_line`, `coin_row`, and `day_time`. An unknown kind is an error. It is not drawn as the track placeholder.

Counters stay inside the safe margin for the whole motion, including the group they start in. That group is a grid with a gap, not a pile. In 9:16 the "one ten" label sits between the frame and the ones outside it.

To add a scene: subclass `SceneKind` in `factory/scene_registry.py`, `register` it, draw it under the same name in `factory/anim.py`, and add its YAML here.

Speech is the factory's staged lines, one line per motion: `s1`, `s2`, and `s3` in English and 简体. `one_ten` also has `s4`, the short answer. If any `zh_hk` field is set, every Cantonese line for that scene is required, so a Cantonese voice is not handed Mandarin. Write the Cantonese the way it is spoken (`係`, `喺`, `仲`). On-screen labels come from the per-language table in `factory/scene_registry.py`: 简体 for `zh` (`凑成十`), 繁體 for `zh_hk` (`湊成十`).

Number sentences are plain text, not LaTeX, so a TeX install is not required.

`count_objects` and `number_track`, and two full frames:

```yaml
- id: count
  visual: animated
  scene: count_objects
  mode: count
  count: 5
  seconds: 14
  s1_en: "Point to each counter once."
  s1_zh: "每个圆片，只点一次。"
  s1_zh_hk: "每個圓片，只指一次。"
  s2_en: "One. Two. Three. Four. Five."
  s2_zh: "一，二，三，四，五。"
  s2_zh_hk: "一，二，三，四，五。"
  s3_en: "Five. The last number tells how many."
  s3_zh: "五个。最后说的这个数，就是有多少个。"
  s3_zh_hk: "五個。最後講嘅呢個數，就係有幾多個。"

- id: empty
  visual: animated
  scene: count_objects
  mode: zero
  count: 0
  seconds: 12
  s1_en: "This tray is empty."
  s1_zh: "这个盘子是空的。"
  s1_zh_hk: "呢個盤係空嘅。"
  s2_en: "How many counters are there?"
  s2_zh: "有几个圆片？"
  s2_zh_hk: "有幾多個圓片呀？"
  s3_en: "Zero. Nothing to count. We write 0."
  s3_zh: "零个。没有可以数的。我们写0。"
  s3_zh_hk: "零個。冇嘢可以數。我哋寫0。"

- id: twenty
  visual: animated
  scene: ten_and_ones
  count: 20
  seconds: 12
  s1_en: "Two full frames. Each frame is one ten."
  s1_zh: "两个满框。每个框是一个十。"
  s1_zh_hk: "兩個滿框。每個框係一個十。"
  s2_en: "How many counters now?"
  s2_zh: "现在一共有多少个？"
  s2_zh_hk: "而家一共有幾多個呀？"
  s3_en: "Twenty. Ten plus ten is twenty."
  s3_zh: "二十。十加十就是二十。"
  s3_zh_hk: "二十。十加十就係二十。"

- id: across-ten
  visual: animated
  scene: number_track
  low: 0
  high: 20
  start: 12
  end: 9
  seconds: 12
  s1_en: "Can we count back across ten?"
  s1_zh: "往回数，能跨过十吗？"
  s1_zh_hk: "倒轉數，可唔可以跨過十呀？"
  s2_en: "Twelve. Eleven. Ten. Nine."
  s2_zh: "十二，十一，十，九。"
  s2_zh_hk: "十二，十一，十，九。"
  s3_en: "Yes. We land on nine."
  s3_zh: "可以。我们数到九。"
  s3_zh_hk: "可以。我哋數到九。"

- id: from-left
  visual: animated
  scene: ordinal_row
  mode: ordinal
  direction: left
  n: 6
  mark: 3
  seconds: 14
  s1_en: "Start at the left."
  s1_zh: "现在从左边数。"
  s1_zh_hk: "而家由左邊數。"
  s2_en: "First. Second. Third."
  s2_zh: "第一，第二，第三。"
  s2_zh_hk: "第一，第二，第三。"
  s3_en: "The star is third. Third is its place."
  s3_zh: "星星是第三。第三是它的位置。"
  s3_zh_hk: "星星係第三。第三就係佢嘅位置。"
```

## Timing

Each beat is still one MP3. After the voices are generated, the step lengths are the caption holds from `pages_for_stages` for those lines. The motion plays, then holds, for that many seconds. The 0.4s breath at the end of the beat stays on the last step. A longer Cantonese line makes the counters travel more slowly and rest longer. The MP3 is not trimmed.

Caption cards are drawn on top of the moving picture for those same holds. The SRT writer is unchanged. English, Mandarin, and Cantonese are separate renders, because the labels and the audio lengths both differ.

If the word-time match fails, the holds fall back to speech-weight. The animation uses whichever holds the captions used.

## Frame size and cache

The default frame is 1920×1080. A lesson with `format: "9:16"` renders the animation at 1080×1920. Phone slide layout is a separate change and is not part of this path.

The silent movie is cached under `anim/` (`9x16/anim/` for a 9:16 lesson). The key is the scene spec, the step durations, the language, the frame size, and the Manim version. Slide caches and `LAYOUT_VERSION` are left alone.

## Demo

`examples/demo-ten-and-ones.yaml` is the P1 demo. It sits outside `lessons/`, so `build --all` does not render it. The hook is a `title_card` and the takeaway is a `takeaway` card. The definition is `one_ten`, then `ten_and_ones` shows `13 = 10 + 3` and `make_ten` shows `9 + 8`. That mix is one example of choosing a slide or an animated scene per beat. It is not a required order.

```bash
python factory/build.py examples/demo-ten-and-ones.yaml --cells en,zh,hk --match-titles --out /path/to/out
```

`--slides-only` and `--caption-preview` paint slide stills. A lesson that is only animated scenes has none, and those flags say so. A full build writes the video.

The P1 lessons `lessons/P1/P1-NUM-01.yaml`, `P1-NUM-02.yaml`, `P1-NUM-03.yaml`, and `P1-NUM-04.yaml` use these scenes. `build --all` does render them. The P2 hundreds lessons `lessons/P2/P2-NUM-01.yaml` through `P2-NUM-05.yaml` use the same scenes, with `grade: P2` on the hook. A 9:16 render sets `format: "9:16"` on the lesson. The YAML files themselves stay on the 16:9 frame.

```bash
python factory/build.py lessons/P1/P1-NUM-02.yaml --cells en,zh,hk --match-titles --out /path/to/out
```

## Limits

A bilingual slide cell shows the primary language on the counters and the sentence. The second language stays in the captions and the other cell. A speaker should still hear the Cantonese before a classroom cut: the lines are written to be spoken, and Edge reads exactly the text in the YAML.
