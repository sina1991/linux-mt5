"""Packaged V39 presentation assets; no executable prototype or broker calls."""
from importlib.resources import files

_ASSETS = files(__package__).joinpath('assets')
HTML = _ASSETS.joinpath('index.html').read_text(encoding='utf-8')
CSS = _ASSETS.joinpath('app.css').read_text(encoding='utf-8')
JS = _ASSETS.joinpath('app.js').read_text(encoding='utf-8')
LIGHT = _ASSETS.joinpath('light.css').read_text(encoding='utf-8')
THEMES = _ASSETS.joinpath('themes.css').read_text(encoding='utf-8')
