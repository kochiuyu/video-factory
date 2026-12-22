#!/usr/bin/env python3
"""Caption holds from TTS word times, with speech-weight fallback."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import digest_obj, write_mark
from ff import check_call
from mux import (
    ALIGN_BLANK_PAGE,
    ALIGN_EMPTY_WORDS,
    ALIGN_LEFTOVER_WORDS,
    ALIGN_NON_MONOTONIC,
    ALIGN_TOLERANCE_EXCEEDED,
    CAP_TIME_WEIGHT,
    CAP_TIME_WORDS,
    _caption_letters,
    align_word_times,
    holds_for_pages,
    holds_from_word_times,
    page_holds,
    pages_for_stages,
)
from tts import (
    _reuse_speech,
    _speech_payload,
    load_word_times,
    words_from_edge_ndjson,
    words_sidecar,
    words_sidecar_ok,
    write_words_sidecar,
    _commit_audio,
)


def _word(text: str, start: float, end: float) -> dict:
    return {"text": text, "start": start, "end": end}


class WordHoldMapping(unittest.TestCase):
    def test_keep_units_holds_cap_448g_and_a_closing_quote(self) -> None:
        from mux import caption_pages

        quote = 'When people talk about the low-altitude economy, they often say “drone.” That everyday word is useful, but it is not a name in the law.'
        kept = caption_pages(quote, keep_units=True)
        self.assertFalse(any(page.lstrip().startswith("”") or page.lstrip().startswith('"') for page in kept))
        self.assertTrue(any("“drone.”" in page for page in kept))
        plain = caption_pages(quote, keep_units=False)
        self.assertTrue(any(page.lstrip().startswith("”") for page in plain))

        cap = "It is not the legal name used in Cap. 448G. That law’s main name is small unmanned aircraft, or SUA."
        cards = caption_pages(cap, keep_units=True)
        self.assertTrue(any("Cap. 448G" in page for page in cards))
        self.assertFalse(any(page.rstrip().endswith("Cap.") for page in cards))
        self.assertFalse(any(page.lstrip().startswith("448G") for page in cards))
        # A sentence that ends, then a number, still breaks for other lessons.
        older = caption_pages("End. 2 times 2 is 4.")
        self.assertTrue(older[0].rstrip().endswith("End."))

    def test_english_pages_follow_word_starts_and_pad_the_last_card(self) -> None:
        pages = ["The mean", "is the total"]
        words = [
            _word("The", 0.20, 0.40),
            _word("mean", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total", 1.40, 1.90),
        ]
        holds, how = holds_for_pages(4.0, pages, words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 1.0)
        # Last card stays up through the silence after the last word.
        self.assertAlmostEqual(holds[-1], 3.0)
        self.assertGreater(holds[-1], 1.90 - 1.00)
        self.assertAlmostEqual(sum(holds), 4.0)

    def test_cjk_compound_men_dian_stays_one_token(self) -> None:
        from slides import _cjk_tokens
        from mux import _wrap_caption_line, _caption_font

        toks = _cjk_tokens("先从门店开始")
        self.assertIn("门店", toks)
        font = _caption_font("先从门店开始", 42)
        for mw in (84, 126, 168, 210, 252):
            lines = _wrap_caption_line("先从门店开始给每个杯数一个标签", font, mw)
            for a, b in zip(lines, lines[1:]):
                self.assertFalse(a.endswith("门") and b.startswith("店"), lines)

    def test_cjk_compound_topic_names_stay_one_token(self) -> None:
        from slides import _cjk_tokens, _CJK_COMPOUNDS

        samples = {
            "中位数": "中位数是正中间",
            "众数": "众数是出现最多",
            "协方差": "协方差看同向",
            "相关系数": "相关系数没有单位",
            "百分位数": "第八十百分位数",
            "四分位距": "四分位距是中间宽",
            "异常值": "异常值先标记",
            "标准差": "标准差回到杯",
        }
        for compound, phrase in samples.items():
            self.assertIn(compound, _CJK_COMPOUNDS)
            self.assertIn(compound, _cjk_tokens(phrase), phrase)

    def test_cjk_wrap_splits_inside_one_edge_word(self) -> None:

        pages = ["平均", "数"]
        words = [_word("平均数", 0.0, 0.9)]
        holds = holds_from_word_times(2.0, pages, words)
        self.assertIsNotNone(holds)
        assert holds is not None
        self.assertAlmostEqual(holds[0], 0.6)
        self.assertAlmostEqual(holds[1], 1.4)
        self.assertAlmostEqual(sum(holds), 2.0)

    def test_cjk_pages_match_character_words(self) -> None:
        pages = ["平均数", "是总和"]
        words = [
            _word("平均", 0.10, 0.40),
            _word("数", 0.40, 0.70),
            _word("是", 0.80, 1.00),
            _word("总", 1.00, 1.20),
            _word("和", 1.20, 1.40),
        ]
        holds, how = holds_for_pages(3.0, pages, words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 0.80)
        self.assertAlmostEqual(holds[1], 2.20)
        self.assertAlmostEqual(sum(holds), 3.0)

    def test_punctuation_and_spaces_still_match(self) -> None:
        pages = ["Hello,", "world"]
        words = [_word("Hello,", 0.10, 0.40), _word(" world", 0.50, 0.90)]
        holds, how = holds_for_pages(2.5, pages, words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 0.50)
        self.assertAlmostEqual(holds[1], 2.0)

    def test_script_punctuation_matches_words_without_it(self) -> None:
        """Edge WordBoundary text has no .,!? while the caption script does."""
        self.assertEqual(_caption_letters("Hello, world!? 平均数。"), "Helloworld平均数")
        pages = ["Hello, world.", "Next! Done?"]
        words = [
            _word("Hello", 0.20, 0.40),
            _word("world", 0.40, 0.80),
            _word("Next", 1.00, 1.30),
            _word("Done", 1.30, 1.60),
        ]
        holds, how = holds_for_pages(4.0, pages, words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 1.0)
        self.assertAlmostEqual(holds[-1], 3.0)
        self.assertAlmostEqual(sum(holds), 4.0)

        cjk_pages = ["平均数。", "是总和！"]
        cjk_words = [
            _word("平均", 0.10, 0.40),
            _word("数", 0.40, 0.70),
            _word("是", 0.80, 1.00),
            _word("总", 1.00, 1.20),
            _word("和", 1.20, 1.40),
        ]
        cjk_holds, cjk_how = holds_for_pages(3.0, cjk_pages, cjk_words)
        self.assertEqual(cjk_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(cjk_holds[0], 0.80)
        self.assertAlmostEqual(cjk_holds[1], 2.20)
        self.assertAlmostEqual(sum(cjk_holds), 3.0)

    def test_one_page_uses_the_full_beat_when_words_match(self) -> None:
        holds, how = holds_for_pages(3.5, ["Hello world"], [_word("Hello", 0.2, 0.5), _word("world", 0.5, 0.9)])
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertEqual(holds, [3.5])

    def test_mismatch_falls_back_to_speech_weight(self) -> None:
        pages = ["The mean", "is wrong"]
        words = [_word("The", 0.1, 0.2), _word("mean", 0.2, 0.4), _word("is", 0.5, 0.7), _word("right", 0.7, 1.0)]
        holds, how = holds_for_pages(4.0, pages, words)
        self.assertEqual(how, CAP_TIME_WEIGHT)
        self.assertEqual(holds, page_holds(4.0, pages))
        self.assertIsNone(holds_from_word_times(4.0, pages, words))

    def test_missing_or_blank_words_fall_back(self) -> None:
        pages = ["The mean", "is the total"]
        for words in (None, [], [{"text": " ", "start": 0.0, "end": 0.2}]):
            holds, how = holds_for_pages(4.0, pages, words)
            self.assertEqual(how, CAP_TIME_WEIGHT)
            self.assertEqual(holds, page_holds(4.0, pages))

    def test_blank_page_and_leftover_letters_fall_back(self) -> None:
        words = [_word("Hello", 0.1, 0.4), _word("world", 0.5, 0.9)]
        self.assertIsNone(holds_from_word_times(2.0, ["Hello", " "], words))
        self.assertIsNone(holds_from_word_times(2.0, ["Hello"], words))
        self.assertEqual(holds_for_pages(2.0, ["Hello"], words)[1], CAP_TIME_WEIGHT)

    def test_stage_pages_use_the_same_word_holds(self) -> None:
        text = "The mean is the total."
        words = [
            _word("The", 0.20, 0.40),
            _word("mean", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total.", 1.40, 1.90),
        ]
        pages, holds, stills, how = pages_for_stages(
            text, 4.0, 2, chunks=["The mean is", "the total."], words=words
        )
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertGreaterEqual(len(pages), 2)
        self.assertEqual(len(stills), len(pages))
        self.assertAlmostEqual(sum(holds), 4.0)
        again_holds, again_how = holds_for_pages(4.0, pages, words)
        self.assertEqual(again_how, how)
        self.assertEqual(again_holds, holds)
        fallback_pages, fallback_holds, _, fallback_how = pages_for_stages(
            text, 4.0, 2, chunks=["The mean is", "the total."], words=[_word("nope", 0.0, 1.0)]
        )
        self.assertEqual(fallback_how, CAP_TIME_WEIGHT)
        self.assertEqual(fallback_holds, page_holds(4.0, fallback_pages))

    def test_page_start_past_the_beat_falls_back(self) -> None:
        words = [_word("Hello", 0.1, 0.4), _word("world", 5.0, 5.4)]
        holds, how = holds_for_pages(2.0, ["Hello", "world"], words)
        self.assertEqual(how, CAP_TIME_WEIGHT)
        self.assertEqual(holds, page_holds(2.0, ["Hello", "world"]))


class TolerantWordAlignment(unittest.TestCase):
    def test_near_miss_english_recovers_substitution_skip_and_extra(self) -> None:
        pages = ["The mean", "is the total"]
        substituted = [
            _word("The", 0.20, 0.40),
            _word("meen", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total", 1.40, 1.90),
        ]
        holds, how = holds_for_pages(4.0, pages, substituted)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 1.0)
        self.assertAlmostEqual(sum(holds), 4.0)
        self.assertEqual(align_word_times(4.0, pages, substituted).edits, 1)

        skipped = [
            _word("The", 0.20, 0.40),
            _word("man", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total", 1.40, 1.90),
        ]
        skip_holds, skip_how = holds_for_pages(4.0, pages, skipped)
        self.assertEqual(skip_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(skip_holds[0], 1.0)

        extra = [
            _word("Um", 0.05, 0.15),
            _word("The", 0.20, 0.40),
            _word("mean", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total", 1.40, 1.90),
        ]
        extra_holds, extra_how = holds_for_pages(4.0, pages, extra)
        self.assertEqual(extra_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(extra_holds[0], 1.0)
        self.assertAlmostEqual(sum(extra_holds), 4.0)

        cased = [_word("hello", 0.10, 0.40), _word("WORLD", 0.50, 0.90)]
        case_holds, case_how = holds_for_pages(2.5, ["Hello,", "world"], cased)
        self.assertEqual(case_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(case_holds[0], 0.50)

    def test_near_miss_cjk_recovers_homophone_skip_and_extra(self) -> None:
        pages = ["平均数", "是总和"]
        variant = [
            _word("平均", 0.10, 0.40),
            _word("數", 0.40, 0.70),
            _word("是", 0.80, 1.00),
            _word("总", 1.00, 1.20),
            _word("和", 1.20, 1.40),
        ]
        holds, how = holds_for_pages(3.0, pages, variant)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 0.80)
        self.assertAlmostEqual(sum(holds), 3.0)

        skipped = [
            _word("平均", 0.10, 0.40),
            _word("是", 0.80, 1.00),
            _word("总", 1.00, 1.20),
            _word("和", 1.20, 1.40),
        ]
        skip_holds, skip_how = holds_for_pages(3.0, pages, skipped)
        self.assertEqual(skip_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(skip_holds[0], 0.80)

        extra = [
            _word("平均", 0.10, 0.40),
            _word("数", 0.40, 0.70),
            _word("啊", 0.70, 0.78),
            _word("是", 0.80, 1.00),
            _word("总", 1.00, 1.20),
            _word("和", 1.20, 1.40),
        ]
        extra_holds, extra_how = holds_for_pages(3.0, pages, extra)
        self.assertEqual(extra_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(extra_holds[0], 0.80)

        homo_pages = ["他跑得快", "所以赢了"]
        homo_words = [
            _word("他", 0.10, 0.20),
            _word("跑", 0.20, 0.30),
            _word("的", 0.30, 0.40),
            _word("快", 0.40, 0.50),
            _word("所", 0.70, 0.80),
            _word("以", 0.80, 0.90),
            _word("赢", 0.90, 1.00),
            _word("了", 1.00, 1.10),
        ]
        homo_holds, homo_how = holds_for_pages(2.0, homo_pages, homo_words)
        self.assertEqual(homo_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(homo_holds[0], 0.70)
        self.assertAlmostEqual(sum(homo_holds), 2.0)

    def test_mixed_bilingual_and_numeric_tokens_align(self) -> None:
        pages = ["Cap. 448G", "is the law"]
        words = [
            _word("Cap", 0.10, 0.30),
            _word("448G", 0.30, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("law", 1.40, 1.70),
        ]
        holds, how = holds_for_pages(3.0, pages, words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 1.0)
        self.assertAlmostEqual(sum(holds), 3.0)

        split_pages = ["Score 448G now", "then stop"]
        split_words = [
            _word("Score", 0.10, 0.30),
            _word("448", 0.30, 0.60),
            _word("G", 0.60, 0.70),
            _word("now", 0.70, 0.90),
            _word("then", 1.10, 1.30),
            _word("stop", 1.30, 1.50),
        ]
        split_holds, split_how = holds_for_pages(3.0, split_pages, split_words)
        self.assertEqual(split_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(split_holds[0], 1.10)

        bilingual_pages = ["Mean 平均", "is 是总和"]
        bilingual_words = [
            _word("Mean", 0.10, 0.40),
            _word("平均", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("是", 1.20, 1.40),
            _word("總", 1.40, 1.60),
            _word("和", 1.60, 1.80),
        ]
        bilingual_holds, bilingual_how = holds_for_pages(4.0, bilingual_pages, bilingual_words)
        self.assertEqual(bilingual_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(bilingual_holds[0], 1.0)
        self.assertAlmostEqual(sum(bilingual_holds), 4.0)

    def test_trailing_silence_stays_on_the_last_card_after_near_miss(self) -> None:
        pages = ["The mean", "is the total"]
        words = [
            _word("The", 0.20, 0.40),
            _word("meen", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total", 1.40, 1.90),
        ]
        holds, how = holds_for_pages(4.0, pages, words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(holds[0], 1.0)
        self.assertAlmostEqual(holds[-1], 3.0)
        self.assertGreater(holds[-1], 1.90 - 1.00)
        self.assertAlmostEqual(sum(holds), 4.0)

    def test_non_monotonic_timestamps_fall_back(self) -> None:
        pages = ["Hello", "world"]
        words = [_word("Hello", 1.00, 1.40), _word("world", 0.10, 0.40)]
        aligned = align_word_times(2.0, pages, words)
        self.assertIsNone(aligned.holds)
        self.assertEqual(aligned.reason, ALIGN_NON_MONOTONIC)
        holds, how = holds_for_pages(2.0, pages, words)
        self.assertEqual(how, CAP_TIME_WEIGHT)
        self.assertEqual(holds, page_holds(2.0, pages))
        self.assertIsNone(holds_from_word_times(2.0, pages, words))

    def test_false_slide_onto_the_next_sentence_is_rejected(self) -> None:
        pages = ["The shop is open now", "The shop is closed now"]
        only_second = [
            _word(token, i * 0.30, i * 0.30 + 0.25)
            for i, token in enumerate("The shop is closed now".split())
        ]
        aligned = align_word_times(6.0, pages, only_second)
        self.assertIsNone(aligned.holds)
        self.assertIn(aligned.reason, {ALIGN_TOLERANCE_EXCEEDED, ALIGN_LEFTOVER_WORDS, "letter_mismatch", "ambiguous"})
        holds, how = holds_for_pages(6.0, pages, only_second)
        self.assertEqual(how, CAP_TIME_WEIGHT)
        self.assertEqual(holds, page_holds(6.0, pages))

        cats = ["Cats sit on mats", "Cats sit on hats"]
        only_hats = [
            _word(token, i * 0.30, i * 0.30 + 0.25)
            for i, token in enumerate("Cats sit on hats".split())
        ]
        cat_aligned = align_word_times(5.0, cats, only_hats)
        self.assertIsNone(cat_aligned.holds)
        self.assertEqual(holds_for_pages(5.0, cats, only_hats)[1], CAP_TIME_WEIGHT)

        reversed_pages = ["Alpha one two", "Beta three four"]
        reversed_words = [
            _word(token, i * 0.30, i * 0.30 + 0.25)
            for i, token in enumerate("Beta three four Alpha one two".split())
        ]
        self.assertIsNone(align_word_times(6.0, reversed_pages, reversed_words).holds)
        self.assertEqual(holds_for_pages(6.0, reversed_pages, reversed_words)[1], CAP_TIME_WEIGHT)

        # Repeated openers still follow speech when both sentences are present.
        both = [
            _word(token, i * 0.30, i * 0.30 + 0.25)
            for i, token in enumerate("The shop is open now The shop is closed now".split())
        ]
        both_holds, both_how = holds_for_pages(6.0, pages, both)
        self.assertEqual(both_how, CAP_TIME_WORDS)
        self.assertAlmostEqual(both_holds[0], 1.50)
        self.assertAlmostEqual(sum(both_holds), 6.0)

    def test_large_drift_still_falls_back_with_a_reason(self) -> None:
        pages = ["The mean", "is wrong"]
        words = [_word("The", 0.1, 0.2), _word("mean", 0.2, 0.4), _word("is", 0.5, 0.7), _word("right", 0.7, 1.0)]
        aligned = align_word_times(4.0, pages, words)
        self.assertIsNone(aligned.holds)
        self.assertEqual(aligned.reason, ALIGN_TOLERANCE_EXCEEDED)
        self.assertEqual(holds_for_pages(4.0, pages, words)[1], CAP_TIME_WEIGHT)

        leftover = align_word_times(2.0, ["Hello"], [_word("Hello", 0.1, 0.4), _word("world", 0.5, 0.9)])
        self.assertIsNone(leftover.holds)
        self.assertEqual(leftover.reason, ALIGN_LEFTOVER_WORDS)

        blank = align_word_times(2.0, ["Hello", " "], [_word("Hello", 0.1, 0.4), _word("world", 0.5, 0.9)])
        self.assertEqual(blank.reason, ALIGN_BLANK_PAGE)

        empty = align_word_times(2.0, ["Hello"], [])
        self.assertEqual(empty.reason, ALIGN_EMPTY_WORDS)
        self.assertEqual(align_word_times(2.0, ["Hello"], None).reason, ALIGN_EMPTY_WORDS)

        different = align_word_times(
            4.0,
            ["The mean is the total"],
            [_word("Completely", 0.1, 0.4), _word("different", 0.4, 0.8), _word("speech", 0.8, 1.1)],
        )
        self.assertIsNone(different.holds)
        self.assertIsNotNone(different.reason)


class WordSidecar(unittest.TestCase):
    def test_edge_ndjson_ticks_become_seconds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "meta.ndjson"
            path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {"type": "WordBoundary", "offset": 2_000_000, "duration": 3_000_000, "text": "The"}
                        ),
                        json.dumps(
                            {"type": "SentenceBoundary", "offset": 0, "duration": 5_000_000, "text": "The"}
                        ),
                        json.dumps(
                            {"type": "WordBoundary", "offset": 5_000_000, "duration": 4_000_000, "text": "平均数"}
                        ),
                    ]
                ),
                encoding="utf-8",
            )
            words = words_from_edge_ndjson(path)
        self.assertEqual(
            words,
            [
                {"text": "The", "start": 0.2, "end": 0.5},
                {"text": "平均数", "start": 0.5, "end": 0.9},
            ],
        )

    def test_sidecar_roundtrip_and_spoken_language_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            en = root / "en" / "intro.mp3"
            zh = root / "zh" / "intro.mp3"
            en.parent.mkdir(parents=True)
            zh.parent.mkdir(parents=True)
            en.write_bytes(b"en")
            zh.write_bytes(b"zh")
            write_words_sidecar(en, [_word("Hello", 0.2, 0.5)])
            write_words_sidecar(zh, [_word("你好", 0.1, 0.4)])
            en_side = words_sidecar(en)
            self.assertEqual(en_side.name, "intro.mp3.words.json")
            payload = json.loads(en_side.read_text(encoding="utf-8"))
            self.assertEqual(payload["backend"], "edge")
            self.assertEqual(payload["words"], [{"text": "Hello", "start": 0.2, "end": 0.5}])
            self.assertEqual(load_word_times(zh), [{"text": "你好", "start": 0.1, "end": 0.4}])
            self.assertTrue(words_sidecar_ok(en))
            en_side.write_text("{", encoding="utf-8")
            self.assertFalse(words_sidecar_ok(en))
            self.assertIsNone(load_word_times(en))

    def test_google_sidecar_roundtrip_aligns_like_edge(self) -> None:
        pages = ["The mean", "is the total"]
        words = [
            _word("The", 0.20, 0.40),
            _word("mean", 0.40, 0.80),
            _word("is", 1.00, 1.20),
            _word("the", 1.20, 1.40),
            _word("total", 1.40, 1.90),
        ]
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "intro.mp3"
            dest.write_bytes(b"google-audio")
            write_words_sidecar(dest, words, backend="google")
            payload = json.loads(words_sidecar(dest).read_text(encoding="utf-8"))
            self.assertEqual(payload["backend"], "google")
            loaded = load_word_times(dest)
            self.assertEqual(loaded, words)
            holds, how = holds_for_pages(4.0, pages, loaded)
            self.assertEqual(how, CAP_TIME_WORDS)
            self.assertAlmostEqual(holds[0], 1.0)
            self.assertAlmostEqual(sum(holds), 4.0)
            staged_pages, staged_holds, _idx, staged_how = pages_for_stages(
                "The mean is the total", 4.0, 1, chunks=["The mean is the total"], words=loaded
            )
            self.assertEqual(staged_how, CAP_TIME_WORDS)
            self.assertAlmostEqual(sum(staged_holds), 4.0)
            self.assertGreaterEqual(len(staged_pages), 1)

    def test_unknown_sidecar_backend_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "intro.mp3"
            dest.write_bytes(b"x")
            words_sidecar(dest).write_text(
                json.dumps({"backend": "other", "words": [_word("Hello", 0.1, 0.4)]}),
                encoding="utf-8",
            )
            self.assertIsNone(load_word_times(dest))
            self.assertFalse(words_sidecar_ok(dest))

    def test_commit_keeps_sidecar_with_the_mp3_and_drops_a_stale_one(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "beat.mp3"
            dest.write_bytes(b"old-audio")
            write_words_sidecar(dest, [_word("Old", 0.0, 1.0)])
            tmp = root / "beat.part.mp3"
            tmp.write_bytes(b"new-audio")
            _commit_audio(tmp, dest)
            self.assertEqual(dest.read_bytes(), b"new-audio")
            self.assertFalse(words_sidecar(dest).exists())

            tmp = root / "beat.part.mp3"
            tmp.write_bytes(b"edge-audio")
            write_words_sidecar(tmp, [_word("New", 0.2, 0.6)])
            _commit_audio(tmp, dest)
            self.assertEqual(dest.read_bytes(), b"edge-audio")
            self.assertEqual(load_word_times(dest), [{"text": "New", "start": 0.2, "end": 0.6}])
            self.assertFalse(tmp.exists())
            self.assertFalse(words_sidecar(tmp).exists())


class SpeechAndClipCache(unittest.TestCase):
    def setUp(self) -> None:
        self._tts = os.environ.get("VF_TTS")

    def tearDown(self) -> None:
        if self._tts is None:
            os.environ.pop("VF_TTS", None)
        else:
            os.environ["VF_TTS"] = self._tts

    def test_edge_speech_key_changes_when_word_times_are_required(self) -> None:
        os.environ["VF_TTS"] = "edge"
        payload = _speech_payload("Hello there", "en")
        self.assertEqual(payload["timestamps"], "edge-words")
        bare = dict(payload)
        bare.pop("timestamps")
        self.assertNotEqual(digest_obj(payload), digest_obj(bare))
        os.environ["VF_TTS"] = "google"
        google = _speech_payload("Hello there", "en")
        self.assertNotIn("timestamps", google)

    def test_edge_cache_misses_when_sidecar_is_missing(self) -> None:
        os.environ["VF_TTS"] = "edge"
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "beat.mp3"
            check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=24000:cl=mono",
                    "-t",
                    "0.4",
                    "-q:a",
                    "9",
                    str(dest),
                ],
            )
            key = digest_obj(_speech_payload("Hello", "en"))
            write_mark(dest, key)
            self.assertFalse(_reuse_speech(dest, key))
            write_words_sidecar(dest, [_word("Hello", 0.0, 0.4)])
            self.assertTrue(_reuse_speech(dest, key))
            os.environ["VF_TTS"] = "google"
            google_key = digest_obj(_speech_payload("Hello", "en"))
            write_mark(dest, google_key)
            words_sidecar(dest).unlink()
            self.assertTrue(_reuse_speech(dest, google_key))

    def test_clip_key_distinguishes_word_timing_from_speech_weight(self) -> None:
        from build import _clip_key

        audio = Path("missing.mp3")
        holds = [1.0, 3.0]
        weight = _clip_key([], holds, audio, True, "on", cap_time=CAP_TIME_WEIGHT)
        words = _clip_key([], holds, audio, True, "on", cap_time=CAP_TIME_WORDS)
        self.assertNotEqual(weight, words)
        self.assertEqual(weight, _clip_key([], holds, audio, True, "on"))

    def test_landscape_clip_key_keeps_the_old_shape(self) -> None:
        from build import _clip_key
        from cache import file_fingerprint
        from mux import clip_fps

        audio = Path("missing.mp3")
        holds = [1.0, 3.0]
        stills: list[Path] = []
        legacy = {
            "stills": [file_fingerprint(p) for p in stills],
            "holds": [round(float(h), 3) for h in holds],
            "audio": file_fingerprint(audio),
            "bar": True,
            "cap": "on",
            "still_fade": os.environ.get("VF_STILL_FADE", "0.18"),
            "beat_fade": os.environ.get("VF_BEAT_FADE", "0"),
            "fps": clip_fps(),
            "join": "concat",
            "cap_time": CAP_TIME_WEIGHT,
        }
        self.assertNotIn("frame", legacy)
        landscape = _clip_key(stills, holds, audio, True, "on", size=(1920, 1080))
        self.assertEqual(landscape, digest_obj(legacy))
        self.assertEqual(landscape, _clip_key(stills, holds, audio, True, "on"))
        portrait = _clip_key(stills, holds, audio, True, "on", size=(1080, 1920))
        self.assertNotEqual(landscape, portrait)
        with_frame = dict(legacy)
        with_frame["frame"] = [1080, 1920]
        self.assertEqual(portrait, digest_obj(with_frame))


class BalancedCaptionCards(unittest.TestCase):
    """C5: sentence cards are balanced, never end on a 1-2 word / 1-3 char card."""

    EN = ("If you treat the quietest row as the whole chain, the busy shop runs out "
          "of stock before lunch on most weekdays.")
    ZH = "要是把最清闲的那一行当成整条连锁，忙店中午前就会断货，周末还会更早断货。"

    def _cards(self, text):
        from mux import _caption_font, _wrap_caption_line, CAPTION_PILL_MAX, CAPTION_PAD_X

        font = _caption_font(text, 42)
        return [c for c in _wrap_caption_line(text, font, CAPTION_PILL_MAX - 2 * CAPTION_PAD_X) if c.strip()]

    def test_letters_are_preserved(self) -> None:
        for text in (self.EN, self.ZH):
            cards = self._cards(text)
            self.assertEqual(_caption_letters("".join(cards)), _caption_letters(text))

    def test_no_orphan_last_card(self) -> None:
        from mux import caption_orphans

        en = self._cards(self.EN)
        zh = self._cards(self.ZH)
        if len(en) > 1:
            self.assertGreaterEqual(len(en[-1].split()), 3, en)
        if len(zh) > 1:
            self.assertGreaterEqual(sum(1 for ch in zh[-1] if "\u4e00" <= ch <= "\u9fff"), 4, zh)
        self.assertEqual(caption_orphans(self.EN), [])
        self.assertEqual(caption_orphans(self.ZH), [])

    def test_balanced_cards_minimises_raggedness(self) -> None:
        from mux import balanced_cards

        units = [w + " " for w in "one two three four five six seven eight nine ten".split()]
        cards = balanced_cards(units, lambda s: len(s.strip()), 30, cjk=False)
        self.assertEqual(len(cards), 2)
        self.assertLessEqual(abs(len(cards[0]) - len(cards[1])), 8)

    def test_greedy_fallback_env(self) -> None:
        from unittest import mock

        with mock.patch.dict(os.environ, {"VF_CAPTION_GREEDY": "1"}):
            cards = self._cards(self.EN)
        self.assertEqual(_caption_letters("".join(cards)), _caption_letters(self.EN))

    def test_word_times_still_align_after_balancing(self) -> None:
        words = [_word(w, i * 0.4, i * 0.4 + 0.35) for i, w in enumerate(self.EN.split())]
        pages, holds, idx, how = pages_for_stages(self.EN, 20.0, 1, chunks=[self.EN], words=words)
        self.assertEqual(how, CAP_TIME_WORDS)
        self.assertAlmostEqual(sum(holds), 20.0, places=2)

    def test_srt_break_is_balanced(self) -> None:
        from mux import _break_caption, caption_pages

        text = "二元结果、固定次数计数、到达时间和等待的分布形状"
        out = _break_caption(text, 22)
        pages = caption_pages(text)
        lines = out.split("\n")
        self.assertEqual(out, "\n".join(pages))
        self.assertEqual("".join(lines), text)
        self.assertTrue(all(len(ln) >= 4 for ln in lines), lines)


class DecimalPointIsNotSentenceEnd(unittest.TestCase):
    def test_decimal_kept_in_one_sentence(self):
        from mux import _sentences, _split_sentences
        for fn in (_sentences, _split_sentences):
            self.assertEqual(fn("A店是30除以300，等于0.10。杯除以杯。"),
                             ["A店是30除以300，等于0.10。", "杯除以杯。"])
            self.assertEqual(fn("It is 0.80. Then 5."), ["It is 0.80.", "Then 5."])
            self.assertEqual(
                fn("Before noon, write a.m. After noon, write p.m."),
                ["Before noon, write a.m.", "After noon, write p.m."],
            )
            self.assertEqual(fn("Say 8:05 a.m."), ["Say 8:05 a.m."])


class CaptionPreviewDiagnostics(unittest.TestCase):
    def _lesson(self) -> dict:
        return {
            "id": "PREVIEW-QA",
            "beats": [{
                "id": "hook",
                "visual": "title_card",
                "seconds": 25,
                "en": "Keep reading until the last sentence lands on its own page.",
                "zh": "平均数是平衡点。",
            }],
        }

    def test_preview_emits_the_same_orphan_warnings_as_mux(self) -> None:
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        import build

        lesson = self._lesson()
        cells = {"en": ("en", "en", "en")}
        durations = [25.0]
        lang_durations = {"en": [25.0]}

        def mux_pages(beat, dur, sub_lang, audio_lang=None, quiet=False):
            return build.preview_beat_pages_and_holds(
                lesson, beat, dur, sub_lang, audio_lang, quiet=quiet, stage_cards=False,
            )

        with patch.dict(os.environ, {"VF_CAPTION_GREEDY": "1"}):
            mux_log = StringIO()
            with redirect_stdout(mux_log):
                mux_msgs = build.check_holds_and_orphans(
                    lesson, cells, lang_durations, durations, mux_pages,
                )
            preview_log = StringIO()
            with redirect_stdout(preview_log):
                preview_msgs = build.check_preview_holds_and_orphans(
                    lesson, cells, stage_cards=False,
                )
        mux_orphans = [row for row in mux_msgs if row.startswith("orphan:")]
        preview_orphans = [row for row in preview_msgs if row.startswith("orphan:")]
        self.assertTrue(mux_orphans)
        self.assertEqual(preview_orphans, mux_orphans)
        for row in mux_orphans:
            self.assertIn(f"warn: {row}", mux_log.getvalue())
            self.assertIn(f"warn: {row}", preview_log.getvalue())
        self.assertTrue(any(row.startswith("hold:") for row in preview_msgs))

    def test_preview_reports_caption_coverage_miss_without_tts(self) -> None:
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        import build

        lesson = self._lesson()
        cells = {"en": ("en", "en", "en")}
        log = StringIO()
        with patch.object(build, "caption_pages", return_value=["Keep reading"]):
            with redirect_stdout(log):
                msgs = build.check_preview_holds_and_orphans(lesson, cells, stage_cards=False)
        self.assertTrue(any(row.startswith("caption coverage miss:") for row in msgs))
        self.assertIn("caption coverage miss:", log.getvalue())


if __name__ == "__main__":
    unittest.main()
