from __future__ import annotations

import ast
import json
import re
import sys
import unittest
from pathlib import Path

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
DOCS = ROOT / "docs"

if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

import scene_manifest  # noqa: E402
import validate  # noqa: E402

SOURCE_PREFIX = "https://github.com/kochiuyu/video-factory/blob/main/"
SCENE_PATTERN = re.compile(
    r"""^\s*scene:\s*['"]?([a-z0-9_]+)['"]?""",
    re.MULTILINE,
)
CHAPTER_PAGES = {
    "index.html",
    "guide.html",
    "schema.html",
    "visuals.html",
    "audio-captions.html",
    "manim.html",
    "cli-ops.html",
    "qa-ci.html",
    "deck-import.html",
    "web-console.html",
}
SEARCH_KEYS = {"page", "chapter", "id", "title", "kind", "snippet", "text"}
GALLERY_HREF = 'href="https://kochiuyu.github.io/educational-videos/"'
TOP_LINKS_PATTERN = re.compile(
    r'<nav class="top-links">(.*?)</nav>',
    re.DOTALL,
)


def _read_doc(filename: str) -> str:
    return (DOCS / filename).read_text(encoding="utf-8")


class DocsSyncTests(unittest.TestCase):
    def _source_target(
        self,
        html: str,
        kind: str,
        name: str,
        directory: str,
    ) -> tuple[Path, int, str]:
        """Return the source file, one-based line number, and target line."""
        marker = f'<article class="{kind}" id="{kind}-{name}"'
        self.assertIn(marker, html)
        start = html.index(marker)
        end = html.find("</article>", start)
        self.assertNotEqual(end, -1, f"Unclosed {kind} card: {name}")
        card = html[start:end]
        self.assertNotIn("<article", card[len(marker) :])

        source_pattern = re.compile(
            r'<a\b[^>]*\bhref="'
            + re.escape(SOURCE_PREFIX)
            + rf'(factory/{re.escape(directory)}/[^#"]+)#L(\d+)"'
            + r"[^>]*>(?:(?!</a>).)*?View source(?:(?!</a>).)*?</a>",
            re.DOTALL,
        )
        match = source_pattern.search(card)
        if match is None:
            self.fail(f"Missing or invalid View source link for {kind} {name}")

        relative_path, line_text = match.groups()
        path = (ROOT / relative_path).resolve()
        self.assertTrue(
            path.is_relative_to(ROOT),
            f"Source path escapes repository: {relative_path}",
        )
        self.assertTrue(
            path.is_relative_to(FACTORY / directory),
            f"Source path escapes factory/{directory}: {relative_path}",
        )
        self.assertTrue(path.is_file(), f"Missing source file: {relative_path}")

        lines = path.read_text(encoding="utf-8").splitlines()
        lineno = int(line_text)
        self.assertGreaterEqual(lineno, 1, f"{relative_path}#L{lineno}")
        self.assertLessEqual(lineno, len(lines), f"{relative_path}#L{lineno}")
        return path, lineno, lines[lineno - 1]

    def test_manim_scenes_documented_with_valid_source_links(self) -> None:
        html = _read_doc("manim.html")
        names = set(scene_manifest.SCENE_NAMES)
        documented = re.findall(r'<article\s+class="scene"\s+id="scene-([^"]+)"', html)
        self.assertCountEqual(documented, sorted(names))

        for name in sorted(names):
            with self.subTest(scene=name):
                path, lineno, line = self._source_target(
                    html, "scene", name, "scene_registry"
                )
                location = f"{path.relative_to(ROOT)}#L{lineno}"
                self.assertTrue(line.startswith("class "), location)
                self.assertIn("(SceneKind):", line, location)

                tree = ast.parse(
                    path.read_text(encoding="utf-8"),
                    filename=str(path),
                )
                classes = [
                    node
                    for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.lineno == lineno
                ]
                self.assertEqual(len(classes), 1, location)
                scene_class = classes[0]
                self.assertTrue(
                    any(
                        isinstance(base, ast.Name) and base.id == "SceneKind"
                        for base in scene_class.bases
                    ),
                    location,
                )

                assigned_names: list[str] = []
                for statement in scene_class.body:
                    if isinstance(statement, ast.Assign):
                        targets = statement.targets
                        value = statement.value
                    elif isinstance(statement, ast.AnnAssign):
                        targets = [statement.target]
                        if statement.value is None:
                            continue
                        value = statement.value
                    else:
                        continue

                    if not any(
                        isinstance(target, ast.Name) and target.id == "name"
                        for target in targets
                    ):
                        continue
                    if isinstance(value, ast.Constant) and isinstance(
                        value.value, str
                    ):
                        assigned_names.append(value.value)

                self.assertEqual(assigned_names, [name], location)

    def test_static_visuals_documented_with_valid_source_links(self) -> None:
        html = _read_doc("visuals.html")
        for name in sorted(validate.ALLOWED_VISUALS - {"animated"}):
            with self.subTest(visual=name):
                path, lineno, line = self._source_target(
                    html, "visual", name, "slides"
                )
                location = f"{path.relative_to(ROOT)}#L{lineno}"
                if name.startswith("whatis_"):
                    self.assertIn(f'"{name}"', line, location)
                else:
                    self.assertTrue(line.startswith("def render_"), location)

    def test_manual_corpus_and_scene_counts_in_sync(self) -> None:
        lessons = ROOT / "lessons"
        lesson_files = sorted(
            path
            for path in lessons.rglob("*.yaml")
            if path.is_file() and path.name != "youtube_titles.yaml"
        )
        total_lessons = len(lesson_files)
        p3_lessons = sum(
            path.is_relative_to(lessons / "P3") for path in lesson_files
        )
        anim_lessons = 0
        used_scenes: set[str] = set()
        for path in lesson_files:
            matches = SCENE_PATTERN.findall(path.read_text(encoding="utf-8"))
            if matches:
                anim_lessons += 1
                used_scenes.update(matches)

        scene_count = len(scene_manifest.SCENE_NAMES)
        used_count = len(used_scenes)
        expected: dict[str, tuple[str, ...]] = {
            "index.html": (
                f'<div class="stat"><b>{total_lessons}</b>',
                f'<div class="stat"><b>{scene_count}</b>',
                f"<tr><td>P3</td><td>{p3_lessons}</td></tr>",
                "<tr><td><strong>Total</strong></td>"
                f"<td><strong>{total_lessons}</strong></td></tr>",
                f"{anim_lessons} lessons contain at least one "
                "<code>visual: animated</code> beat.",
                f"{used_count} of {scene_count} registered Manim scenes "
                "appear in lesson YAML.",
            ),
            "manim.html": (
                f"<h2>All {scene_count} registered scenes</h2>",
                f"{anim_lessons} lessons on <code>main</code> contain "
                "at least one animated beat.",
                f"{used_count} of {scene_count} scenes appear in lesson YAML.",
            ),
            "visuals.html": (
                f"{total_lessons}-lesson corpus",
                f"Used in {anim_lessons} lessons",
            ),
            "schema.html": (f"{total_lessons}-lesson corpus",),
            "cli-ops.html": (f"{total_lessons} lessons",),
            "qa-ci.html": (
                f"CORPUS_LESSON_COUNT = {total_lessons}",
                f"checked == {total_lessons} * 3 * 2",
            ),
        }
        for filename, fragments in expected.items():
            html = _read_doc(filename)
            for fragment in fragments:
                with self.subTest(page=filename, fragment=fragment):
                    self.assertIn(fragment, html)

    def test_search_index_covers_all_chapters(self) -> None:
        entries = json.loads(_read_doc("search-index.json"))
        self.assertIsInstance(entries, list)
        self.assertTrue(entries, "Search index must not be empty")

        pages: set[str] = set()
        html_by_page: dict[str, str] = {}
        for index, entry in enumerate(entries):
            with self.subTest(entry=index):
                self.assertIsInstance(entry, dict)
                self.assertTrue(
                    SEARCH_KEYS.issubset(entry),
                    f"Missing search keys: {sorted(SEARCH_KEYS - entry.keys())}",
                )
                page = entry["page"]
                anchor = entry["id"]
                self.assertIsInstance(page, str)
                self.assertIsInstance(anchor, str)
                self.assertTrue(page, "Search entry has an empty page")
                self.assertTrue(anchor, "Search entry has an empty id")

                path = (DOCS / page).resolve()
                self.assertTrue(
                    path.is_relative_to(DOCS),
                    f"Search page escapes docs directory: {page}",
                )
                self.assertTrue(path.is_file(), f"Missing search page: {page}")
                pages.add(page)
                if page not in html_by_page:
                    html_by_page[page] = path.read_text(encoding="utf-8")
                self.assertIn(
                    f'id="{anchor}"',
                    html_by_page[page],
                    f"Missing search anchor: {page}#{anchor}",
                )

        self.assertTrue(
            CHAPTER_PAGES.issubset(pages),
            f"Missing search chapters: {sorted(CHAPTER_PAGES - pages)}",
        )

    def test_authors_guide_is_linked_from_every_chapter(self) -> None:
        self.assertTrue((DOCS / "guide.html").is_file(), "Missing docs/guide.html")
        for filename in sorted(CHAPTER_PAGES):
            html = _read_doc(filename)
            with self.subTest(page=filename):
                self.assertIn('href="guide.html"', html)
                self.assertIn("Author's Guide", html)
        index = _read_doc("index.html")
        self.assertIn("Non-technical / Start Here: Author's Guide", index)
        self.assertIn('href="guide.html"', index)

    def test_video_gallery_is_linked_from_every_chapter_top_nav(self) -> None:
        for filename in sorted(CHAPTER_PAGES):
            html = _read_doc(filename)
            with self.subTest(page=filename):
                match = TOP_LINKS_PATTERN.search(html)
                self.assertIsNotNone(
                    match,
                    f"{filename} is missing nav.top-links",
                )
                assert match is not None
                nav = match.group(1)
                self.assertIn(GALLERY_HREF, nav)
                self.assertIn("Video Gallery", nav)


if __name__ == "__main__":
    unittest.main()
