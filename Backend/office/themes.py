"""
The house styles every rendered file is drawn in.

A model picks a theme by name and nothing else: fonts, sizes, colours and
margins are decided here, once, the way `ChartArtifact.tsx` owns every visual
decision about a chart. That is the only reason two decks made a week apart
look like they came from the same product.

The series colours are the chart palette from `ChartArtifact.tsx` in the same
fixed order — validated there for separation under colour-vision deficiency —
so a chart in a deck and the same chart in the conversation match. `dark` uses
that component's dark-surface variants for the same reason.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

LIGHT_PALETTE = ('2A78D6', 'EB6834', '1BAF7A', 'EDA100', 'E87BA4', '008300', '4A3AA7', 'E34948')
DARK_PALETTE = ('3987E5', 'D95926', '199E70', 'C98500', 'D55181', '008300', '9085E9', 'E66767')


@dataclass(frozen=True)
class Theme:
    name: str
    #: Slide / page background.
    background: str
    #: Panels on the background: table stripes, stat cards, quote blocks.
    surface: str
    text: str
    muted: str
    #: Rules, bullets, headings' accent, title-slide band.
    accent: str
    #: Text drawn on `accent`.
    on_accent: str
    #: Title slides are full-bleed accent in `bold`; plain in the others.
    accent_title: bool
    heading_font: str
    body_font: str
    palette: tuple[str, ...]
    #: Gridlines and table borders.
    rule: str


#: Fonts are limited to ones that ship with PowerPoint on Windows and macOS, so
#: a deck opened on someone else's machine is drawn in the face it was built
#: in rather than substituted.
THEMES: dict[str, Theme] = {
    'clean': Theme(
        name='clean', background='FFFFFF', surface='F3F5F8', text='1A1A1A',
        muted='5F6368', accent='2A78D6', on_accent='FFFFFF', accent_title=False,
        heading_font='Calibri', body_font='Calibri', palette=LIGHT_PALETTE,
        rule='D9DDE3',
    ),
    'bold': Theme(
        name='bold', background='FFFFFF', surface='F1EFFA', text='17142B',
        muted='5B5870', accent='4A3AA7', on_accent='FFFFFF', accent_title=True,
        heading_font='Arial', body_font='Arial', palette=LIGHT_PALETTE,
        rule='DCD8EE',
    ),
    'dark': Theme(
        name='dark', background='141414', surface='232323', text='F2F2F2',
        muted='A6A6A6', accent='3987E5', on_accent='FFFFFF', accent_title=False,
        heading_font='Calibri', body_font='Calibri', palette=DARK_PALETTE,
        rule='3A3A3A',
    ),
    # Before 2026-11-27 the three above were the only choices and `clean` the
    # default the tool advertised, so nearly every deck came out white, blue and
    # Calibri. These widen the range in typography and mood, not in layout:
    # geometry stays in `deck.py` so every deck still reads as one product.
    'executive': Theme(
        name='executive', background='FFFFFF', surface='F2F4F7', text='0B1F33',
        muted='52606D', accent='0B3D6B', on_accent='FFFFFF', accent_title=True,
        heading_font='Georgia', body_font='Calibri', palette=LIGHT_PALETTE,
        rule='D5DBE3',
    ),
    'midnight': Theme(
        name='midnight', background='0F1B2D', surface='1A2A42', text='EEF2F7',
        muted='9AA8BC', accent='F2A93B', on_accent='0F1B2D', accent_title=False,
        heading_font='Segoe UI', body_font='Segoe UI', palette=DARK_PALETTE,
        rule='2C3D57',
    ),
    'warm': Theme(
        name='warm', background='FBF7F1', surface='F1E8DC', text='2B211A',
        muted='6E5F52', accent='A9461F', on_accent='FFFFFF', accent_title=False,
        heading_font='Georgia', body_font='Georgia', palette=LIGHT_PALETTE,
        rule='E2D6C6',
    ),
    'forest': Theme(
        name='forest', background='FFFFFF', surface='EEF5F0', text='15261C',
        muted='4F6357', accent='1F6B45', on_accent='FFFFFF', accent_title=True,
        heading_font='Trebuchet MS', body_font='Calibri', palette=LIGHT_PALETTE,
        rule='D3E3D8',
    ),
    'mono': Theme(
        name='mono', background='FFFFFF', surface='F2F2F2', text='111111',
        muted='5C5C5C', accent='111111', on_accent='FFFFFF', accent_title=False,
        heading_font='Arial Black', body_font='Arial', palette=LIGHT_PALETTE,
        rule='DADADA',
    ),
    'vivid': Theme(
        name='vivid', background='FFFFFF', surface='FFF0EB', text='1F1A24',
        muted='5E5766', accent='C7401C', on_accent='FFFFFF', accent_title=True,
        heading_font='Segoe UI Semibold', body_font='Segoe UI', palette=LIGHT_PALETTE,
        rule='F0D9D0',
    ),
}

THEME_NAMES = tuple(THEMES)
#: Only for specs saved without a theme (imports, edits of old files); the
#: deck tool requires one, so this is never a choice made for the model.
DEFAULT_THEME = 'clean'

#: The tokens a caller may override per file (`render_deck`'s `style`), so a
#: user who asks for their brand colours or a particular font gets them instead
#: of the nearest preset. Unset tokens come from the named theme.
STYLE_COLOURS = ('background', 'surface', 'text', 'muted', 'accent', 'on_accent', 'rule')
STYLE_FONTS = ('heading_font', 'body_font')


def describe(name: str) -> str:
    """What a theme looks like, stated as its values, with no advice on when to use it.

    The tool schema lists this for every theme. It used to carry a "when to use
    it" line per theme (2026-11-27, H-188); that steered the model towards our
    taste, so it states facts and leaves the choice to the model and the user
    (H-191).
    """
    t = THEMES[name]
    title = 'accent-filled title slide' if t.accent_title else 'plain title slide'
    return (f'background #{t.background}, text #{t.text}, accent #{t.accent}, '
            f'{t.heading_font} headings, {t.body_font} body, {title}')


def _luminance(hex_color: str) -> float:
    def channel(i: int) -> float:
        c = int(hex_color[i:i + 2], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4)


def styled(name: str, style: dict | None) -> Theme:
    """The named theme with a caller's overrides applied.

    Text on the accent is the one value derived rather than inherited: a
    caller who changes only the accent would otherwise get the preset's
    `on_accent`, which may vanish on the new colour. That is legibility, not
    taste, so it is decided here.
    """
    base = THEMES[name]
    if not style:
        return base
    changes = {k: v for k, v in style.items() if k in STYLE_COLOURS + STYLE_FONTS}
    if 'accent_title' in style:
        changes['accent_title'] = bool(style['accent_title'])
    if style.get('palette'):
        changes['palette'] = tuple(style['palette'])
    if 'accent' in changes and 'on_accent' not in changes:
        changes['on_accent'] = 'FFFFFF' if _luminance(changes['accent']) < 0.179 else '111111'
    return replace(base, **changes)
