"""Spike: can a TextArea subclass take Old English input the way wyrdcraeft's Input does?"""
import asyncio
import unicodedata

from textual import events
from textual.app import App, ComposeResult
from textual.widgets import TextArea

ALIASES = {
    "alt+apostrophe": "æ", "alt+shift+apostrophe": "Æ",
    "alt+d": "ð", "alt+shift+d": "Ð",
    "alt+t": "þ", "alt+shift+t": "Þ",
    "alt+a": "̄", "alt+w": "̇",
    "combining_macron": "̄", "combining_dot_above": "̇",
}


class SnippetField(TextArea):
    """One-line, NFC, OE-aware TextArea."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text, soft_wrap=True, tab_behavior="focus", show_line_numbers=False)
        self._pending: str | None = None

    def _put(self, text: str) -> None:
        """Insert `text`, composing a leading combining mark onto the char before the cursor."""
        row, col = self.cursor_location
        if text and unicodedata.combining(text[0]) and col > 0:
            line = self.document.get_line(row)
            composed = unicodedata.normalize("NFC", line[col - 1] + text)
            self.replace(composed, (row, col - 1), (row, col))
        else:
            self.insert(unicodedata.normalize("NFC", text))

    async def _on_key(self, event: events.Key) -> None:
        if event.key == "enter":  # one-line field
            event.stop(); event.prevent_default(); return
        alias = ALIASES.get(event.key) if event.character is None else None
        target = event.character or alias
        if self._pending and target:
            self._put(unicodedata.normalize("NFC", target + self._pending))
            self._pending = None
            event.stop(); event.prevent_default(); return
        if alias and event.key in {"alt+a", "alt+w"}:
            self._pending = alias
            event.stop(); event.prevent_default(); return
        if alias:
            self._put(alias)
            event.stop(); event.prevent_default(); return
        if event.character and unicodedata.combining(event.character):
            self._put(event.character)
            event.stop(); event.prevent_default(); return
        await super()._on_key(event)

    def _on_paste(self, event: events.Paste) -> None:
        flat = " ".join(event.text.split())
        self._put(flat)
        event.stop(); event.prevent_default()


class Spike(App):
    def compose(self) -> ComposeResult:
        yield SnippetField()
        yield TextArea("other", id="other")


async def run() -> None:
    results = []
    def check(name, got, want):
        ok = got == want
        results.append(ok)
        print(("PASS" if ok else "FAIL"), name, "" if ok else f"got {got!r} want {want!r}")

    async def fresh(pilot):
        f = pilot.app.query_one(SnippetField)
        f.text = ""; f.focus(); await pilot.pause()
        return f

    app = Spike()
    async with app.run_test(size=(100, 20)) as pilot:
        f = await fresh(pilot)
        await pilot.press("þ", "ð", "æ", "ā", "ǣ", "α", "ω")
        check("literal þ ð æ ā ǣ α ω", f.text, "þðæāǣαω")

        f = await fresh(pilot)
        await pilot.press("a", "̄")
        check("a + U+0304 composes to NFC ā", f.text, "ā")

        f = await fresh(pilot)
        await pilot.press("alt+t", "alt+d", "alt+apostrophe")
        check("alt+t / alt+d / alt+' aliases", f.text, "þðæ")

        f = await fresh(pilot)
        await pilot.press("alt+a", "e")
        check("alt+a then e -> ē", f.text, "ē")

        f = await fresh(pilot)
        f.post_message(events.Paste("bāx\ny  z"))
        await pilot.pause()
        check("paste NFD + newline -> NFC, flat", f.text, "bāx y z")

        f = await fresh(pilot)
        await pilot.press("x", "enter", "y")
        check("enter inserts nothing", f.text, "xy")

        f = await fresh(pilot)
        await pilot.press("x", "tab")
        check("tab does not insert; focus moves", (f.text, app.focused.id), ("x", "other"))

        f = await fresh(pilot)
        await pilot.press("b", "a")
        before = f.text
        await pilot.press("ctrl+e")  # TextArea: cursor_line_end, must not raise or insert
        check("ctrl+e leaves text alone", f.text, before)

        f = await fresh(pilot)
        await pilot.press("a", "alt+a", "i")  # note: alt+a then i composes a NEW macron i
        check("alt+a after a letter composes onto next key only", f.text, "aī")

    print(f"\n{sum(results)}/{len(results)} passed")


import sys

if "--manual" in sys.argv:
    # Type into the field by hand; Ctrl+Q quits and prints what was stored.
    app = Spike()
    app.run()
    print(repr(app.query_one(SnippetField).text))
else:
    asyncio.run(run())
