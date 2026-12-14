"""Page text exists in all 16 languages, with the same keys (static/i18n.js). Offline."""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "static" / "i18n.js").read_text(encoding="utf-8")
HTML = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")


def blocks():
    start = SRC.index("const I18N = {")
    parts = re.split(r"^  (\w+): \{$", SRC[start:], flags=re.M)
    return {parts[i]: set(re.findall(r"^    (\w+):", parts[i + 1], flags=re.M)) for i in range(1, len(parts), 2)}


def test_sixteen_languages_each_with_every_key():
    langs = blocks()
    assert len(langs) == 16
    english = langs["en"]
    for code, keys in langs.items():
        assert keys == english, f"{code}: missing {english - keys}, extra {keys - english}"


def test_language_picker_lists_the_same_languages():
    listed = set(re.findall(r'\["(\w+)", "', SRC))
    assert listed == set(blocks())


def test_placeholders_survive_translation():
    for key, token in (("rProgress", ("{n}", "{total}")), ("unsure", ("{what}",))):
        for line in re.findall(rf"^    {key}: (.*)$", SRC, flags=re.M):
            for t in token:
                assert t in line, f"{key} lost {t}: {line}"


def test_every_marked_element_has_a_key():
    keys = blocks()["en"]
    for used in re.findall(r'data-i18n(?:-placeholder|-alt)?="(\w+)"', HTML):
        assert used in keys, used
