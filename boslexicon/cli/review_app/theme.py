"""
The ``wyrdcraeft`` Textual theme for the review screen.

The palette is copied from wyrdcraeft's
``wyrdcraeft/services/dictionary/browse_theme.py`` (``WYRDCRAEFT_THEME``) at
wyrdcraeft commit 153ea58cfa52de9288ab1245408d489b164628b3. The part-of-speech
tag variables are left out: the review screen does not use them.
"""

from __future__ import annotations

from textual.theme import Theme

#: Name the review app registers and activates its theme under.
WYRDCRAEFT_THEME_NAME = "wyrdcraeft"

#: Ground ``#101319``, panel ``#151922``, selected row ``#232a38``, border
#: ``#2a3140``, text ``#dbe0ea``, label ``#8c95a8``, accent ``#e6b36a``
#: (Textual ``primary``) and Old English forms ``#8fd0c4`` (Textual
#: ``accent``). ``border`` is the focused-pane colour and ``border-blurred``
#: the unfocused one.
WYRDCRAEFT_THEME = Theme(
    name=WYRDCRAEFT_THEME_NAME,
    dark=True,
    background="#101319",
    surface="#151922",
    panel="#232a38",
    primary="#e6b36a",
    accent="#8fd0c4",
    foreground="#dbe0ea",
    variables={
        "block-cursor-background": "#232a38",
        "block-cursor-foreground": "#dbe0ea",
        "block-cursor-text-style": "none",
        "block-cursor-blurred-background": "#232a38",
        "block-cursor-blurred-foreground": "#dbe0ea",
        "block-cursor-blurred-text-style": "none",
        "border": "#e6b36a",
        "border-blurred": "#2a3140",
        "footer-background": "#151922",
        "text-muted": "#8c95a8",
        "foreground-muted": "#8c95a8",
        "wyrd-selected-row": "#232a38",
        "wyrd-label": "#8c95a8",
        "wyrd-form": "#8fd0c4",
    },
)
