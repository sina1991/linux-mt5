"""Packaged V39 presentation assets; no executable prototype or broker calls."""
from importlib.resources import files

_ASSETS = files(__package__).joinpath('assets')
HTML = _ASSETS.joinpath('index.html').read_text(encoding='utf-8')
CSS = _ASSETS.joinpath('app.css').read_text(encoding='utf-8')
JS = _ASSETS.joinpath('app.js').read_text(encoding='utf-8')
LIGHT = _ASSETS.joinpath('light.css').read_text(encoding='utf-8')
THEMES = _ASSETS.joinpath('themes.css').read_text(encoding='utf-8')

# Explicitly allowlisted 27-15 candidate assets; existing routes remain unchanged.
CANDIDATE = {name: _ASSETS.joinpath(name).read_text(encoding="utf-8") for name in (
    "2715-blue.html", "2715-yellow.html", "2715-blue-mobile.html", "2715-yellow-mobile.html",
    "2715-dark.css", "2715-light.css", "2715-design.css", "2715-mobile.css")}

# Owner-approved 013 design: independently staged account review.
ACCOUNT_REVIEW = {name: _ASSETS.joinpath(name).read_text(encoding="utf-8") for name in (
    "013.html", "013-base.css", "013-light.css", "013-skins.css", "013-inline.css",
    "013-app.js", "013-theme.js")}
