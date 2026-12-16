"""Highway sign design for the Streamlit app: palette, stylesheet and HTML pieces.

Each tab leads with its answer on a green guide sign (white lettering, white
inset border, an exit tab for the change). Metros carry an interstate style
shield with their state. Everything else stays quiet on map paper.
"""

from __future__ import annotations

from html import escape
from urllib.parse import quote

# Palette
GREEN = "#006B45"  # guide sign green
GREEN_DARK = "#004A30"
PAPER = "#F1F4EF"  # map paper
LAND = "#E3E9E2"
INK = "#1D2A24"
INK_2 = "#56645C"
RULE = "#C9D3CB"
IBLUE = "#1D4F91"  # interstate blue
RED = "#BF1E2E"  # route red
YELLOW = "#F2B705"  # warning signs only
GREENS = ["#DCEBE2", "#B4D6C3", "#86BDA0", "#56A07C", "#2A845C", "#006B45", "#004A30"]
DIVERGING = [[0.0, RED], [0.5, "#EEF0EC"], [1.0, IBLUE]]

# Interstate shield outline. Streamlit strips inline SVG from HTML, so the shield is drawn in CSS with this
# outline as a mask, which also lets its label use the page's own Overpass font.
SHIELD_PATH = "M6 9 C22 2 38 2 50 9 C62 2 78 2 94 9 C100 40 93 77 50 101 C7 77 0 40 6 9 Z"
SHIELD_MASK = "url(\"data:image/svg+xml," + quote(
    f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 104'><path d='{SHIELD_PATH}'/></svg>") + "\")"

HEADER_HEIGHT_REM = 3.75  # Streamlit's fixed top bar
TOP_CLEARANCE = "5rem"

CSS = f"""
<style>
html, body, [class*="st-"] {{ font-variant-numeric: tabular-nums; }}
/* Streamlit's top bar (Fork and GitHub on the hosted app) is 3.75rem tall and opaque: start below it */
.block-container {{ padding-top: {TOP_CLEARANCE}; max-width: 1180px; }}

/* masthead */
.wl-mast {{ display: flex; align-items: center; gap: 1rem; margin: 0 0 1.4rem; }}
.wl-mast .wl-shield {{ font-size: 21px; }}
.wl-mast h1 {{ font-size: clamp(2rem, 4.2vw, 2.9rem); font-weight: 800; line-height: 1; margin: 0; padding: 0;
  letter-spacing: -0.01em; color: {INK}; }}
.wl-mast p {{ margin: 0.35rem 0 0; color: {INK_2}; font-size: 1.05rem; }}
.wl-mast b {{ color: {INK}; font-weight: 700; }}

/* interstate shield: white outline, red band, blue body, white label */
.wl-shield {{ display: inline-block; position: relative; flex: none; width: 2.75em; height: 2.86em; background: #fff;
  -webkit-mask: {SHIELD_MASK} center / 100% 100% no-repeat; mask: {SHIELD_MASK} center / 100% 100% no-repeat; }}
.wl-shield-in {{ position: absolute; inset: 5.5% 6% 4.5% 6%;
  background: linear-gradient(to bottom, {RED} 0 25%, #fff 25% 29.5%, {IBLUE} 29.5%);
  -webkit-mask: {SHIELD_MASK} center / 100% 100% no-repeat; mask: {SHIELD_MASK} center / 100% 100% no-repeat; }}
.wl-shield-in b {{ position: absolute; left: 0; right: 0; top: 43%; text-align: center; color: #fff;
  font-weight: 800; font-size: 0.95em; line-height: 1; letter-spacing: 0.01em; }}

/* tabs read like a row of route choices */
[role="tablist"] {{ gap: 0.15rem 0.85rem; flex-wrap: wrap; }}
[data-testid="stTab"] p {{ font-size: 0.98rem; font-weight: 600; color: {INK_2}; white-space: nowrap; }}
[data-testid="stTab"][aria-selected="true"] p {{ color: {INK}; font-weight: 750; }}
[data-testid="stTab"] .react-aria-SelectionIndicator {{ height: 4px; background: {GREEN}; }}

/* the guide sign */
.wl-sign {{ position: relative; background: {GREEN}; color: #fff; border-radius: 16px; padding: 9px;
  margin: 2.4rem 0 1.4rem; max-width: 760px; }}
.wl-sign.small {{ margin-top: 2rem; max-width: 640px; }}
.wl-sign-face {{ border: 3px solid #fff; border-radius: 10px; padding: 1.05rem 1.7rem 1.25rem;
  display: grid; grid-template-columns: auto 1fr; column-gap: 1.3rem; align-items: center; }}
.wl-sign .wl-shield {{ font-size: 24px; grid-row: span 3; align-self: start; margin-top: 0.15rem; }}
.wl-sign.small .wl-shield {{ font-size: 18px; }}
.wl-dest {{ font-size: clamp(1.35rem, 2.8vw, 2rem); font-weight: 700; line-height: 1.15; }}
.wl-amount {{ font-size: clamp(2.6rem, 7vw, 4.4rem); font-weight: 800; line-height: 1.02; margin-top: 0.15rem; }}
.wl-sign.small .wl-amount {{ font-size: clamp(2rem, 5vw, 3rem); }}
.wl-note {{ font-size: 1.05rem; line-height: 1.4; margin-top: 0.35rem; color: #E8F2EC; max-width: 34em; }}
.wl-tab {{ position: absolute; top: -2.05rem; right: 2.4rem; background: {GREEN}; border-radius: 10px 10px 0 0;
  padding: 7px 7px 0; }}
.wl-tab span {{ display: block; border: 3px solid #fff; border-bottom: 0; border-radius: 6px 6px 0 0;
  padding: 0.2rem 0.85rem 0.3rem; font-weight: 750; font-size: 1.05rem; white-space: nowrap; }}

/* the route: two ends of a move, line by line */
.wl-route {{ width: 100%; max-width: 760px; border-collapse: collapse; margin: 0.4rem 0 1.6rem; font-size: 1.02rem; }}
.wl-route th {{ text-align: right; font-weight: 700; padding: 0 0 0.7rem 1rem; vertical-align: bottom; }}
.wl-route th .wl-end {{ display: inline-flex; align-items: center; gap: 0.5rem; }}
.wl-route .wl-shield {{ font-size: 11.5px; }}
.wl-route td {{ padding: 0.48rem 0 0.48rem 1rem; border-top: 1px solid {RULE}; text-align: right; }}
.wl-route th:first-child, .wl-route td:first-child {{ text-align: left; padding-left: 0; color: {INK_2}; }}
.wl-route td small {{ color: {INK_2}; font-size: 0.85rem; margin-left: 0.3rem; }}
.wl-route tr.wl-sum td {{ border-top: 3px solid {GREEN}; font-weight: 800; color: {GREEN_DARK}; }}
.wl-route tr.wl-sum td:first-child {{ color: {GREEN_DARK}; }}

/* notices read like a yellow warning sign */
.wl-warn {{ display: flex; gap: 0.9rem; align-items: center; background: #FBF3D9; border: 1px solid #E9D48E;
  padding: 0.75rem 1rem; border-radius: 8px; color: {INK}; margin: 0.8rem 0 1rem; max-width: 760px; }}
.wl-warn i {{ flex: none; width: 1.3rem; height: 1.3rem; background: {YELLOW}; border: 2px solid {INK};
  border-radius: 3px; transform: rotate(45deg); margin: 0 0.25rem; }}

[data-testid="stMetricValue"] {{ font-weight: 750; }}
[data-testid="stMetricLabel"] p {{ color: {INK_2}; }}

/* sidebar: the trip settings */
[data-testid="stSidebar"] h2 {{ font-weight: 800; letter-spacing: -0.01em; }}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{ font-weight: 700; color: {INK}; }}

/* inputs sit on the map paper as white panels */
div[data-baseweb="select"] > div, div[data-baseweb="input"], div[data-baseweb="base-input"],
[data-testid="stNumberInputContainer"] {{ background: #fff; }}
div[data-baseweb="select"] > div:focus-within, div[data-baseweb="input"]:focus-within {{ border-color: {GREEN}; }}
[data-testid="stExpander"] details {{ background: #fff; border-color: {RULE}; }}
[data-testid="stExpander"] summary p {{ font-weight: 700; }}

/* buttons echo the sign: green with a white inset line */
.stButton button, .stDownloadButton button {{ background: {GREEN}; border: 0; border-radius: 9px;
  box-shadow: inset 0 0 0 3px {GREEN}, inset 0 0 0 5px #fff; padding: 0.55rem 1.25rem; }}
.stButton button p, .stDownloadButton button p {{ color: #fff; font-weight: 750; }}
.stButton button:hover, .stDownloadButton button:hover {{ background: {GREEN_DARK};
  box-shadow: inset 0 0 0 3px {GREEN_DARK}, inset 0 0 0 5px #fff; }}
.stButton button:focus-visible, .stDownloadButton button:focus-visible {{ outline: 3px solid {YELLOW};
  outline-offset: 2px; }}

/* Ask Claude */
[data-testid="stChatMessage"] {{ background: #fff; border: 1px solid {RULE}; border-radius: 12px;
  padding: 0.9rem 1.1rem; margin-bottom: 0.7rem; }}
[data-testid="stChatInput"] > div {{ background: #fff; border: 2px solid {RULE}; border-radius: 12px; }}
[data-testid="stChatInput"] > div:focus-within {{ border-color: {GREEN}; }}

/* readable line length for prose */
[data-testid="stMarkdownContainer"] p {{ max-width: 78ch; }}

/* ranking tables: one row per metro, the ranked column in sign green */
.wl-table-wrap {{ overflow-x: auto; margin: 0.4rem 0 1.2rem; }}
.wl-table {{ border-collapse: collapse; width: 100%; font-size: 0.95rem; }}
.wl-table th {{ text-align: right; font-weight: 700; color: {INK_2}; font-size: 0.86rem; line-height: 1.2;
  padding: 0 0.65rem 0.55rem; border-bottom: 2px solid {INK}; vertical-align: bottom; }}
.wl-table td {{ text-align: right; padding: 0.35rem 0.65rem; border-bottom: 1px solid {RULE}; white-space: nowrap;
  vertical-align: middle; }}
.wl-table th.wl-hl {{ color: {GREEN_DARK}; border-bottom-color: {GREEN}; }}
.wl-table td.wl-hl {{ font-weight: 800; color: {GREEN_DARK}; }}
.wl-table td.wl-n {{ color: {INK_2}; font-size: 0.85rem; padding-left: 0; }}
.wl-table th.wl-left, .wl-table td.wl-place {{ text-align: left; }}
.wl-table td.wl-place {{ font-weight: 650; }}
.wl-table .wl-place span.wl-end {{ display: flex; align-items: center; gap: 0.55rem; line-height: 1.2; }}
.wl-table .wl-shield {{ font-size: 9.5px; }}
.wl-table tbody tr:hover {{ background: #fff; }}
.wl-table a.wl-link {{ color: {IBLUE}; font-weight: 700; text-decoration: none; margin-left: 0.6rem; }}
.wl-table a.wl-link:hover {{ text-decoration: underline; }}
.wl-table a.wl-link:first-child {{ margin-left: 0; }}

/* footer */
.wl-foot {{ margin-top: 3rem; padding: 1.2rem 0 0.4rem; border-top: 2px solid {INK}; color: {INK_2};
  font-size: 0.92rem; line-height: 1.55; display: flex; gap: 1rem; align-items: flex-start; }}
.wl-foot .wl-shield {{ font-size: 12px; }}
.wl-foot a {{ color: {IBLUE}; font-weight: 700; }}
@media (max-width: 640px) {{
  .block-container {{ padding-top: {TOP_CLEARANCE}; }}
  .wl-sign-face {{ padding: 0.9rem 1rem 1rem; column-gap: 0.8rem; }}
  .wl-sign .wl-shield {{ font-size: 16px; }}
  .wl-tab {{ right: 1rem; }}
  .wl-mast .wl-shield {{ font-size: 16px; }}
}}
</style>
"""


def city_name(metro: str) -> str:
    """The first principal city of a metro, for tight spaces: 'Chicago' for 'Chicago-Naperville-Elgin, IL-IN'."""
    first = metro.split(",")[0].split("/")[0]
    return "Winston-Salem" if first.startswith("Winston-Salem") else first.split("-")[0]


def shield(text: str, title: str | None = None) -> str:
    """An interstate style route shield with a short label, such as a state code."""
    label = escape(text[:3])
    return (f'<span class="wl-shield" role="img" aria-label="{escape(title or text)}">'
            f'<span class="wl-shield-in"><b>{label}</b></span></span>')


def masthead(occupation: str, metros: int) -> str:
    return (f'<div class="wl-mast">{shield("WL", "Where to live and work")}<div>'
            f"<h1>Where to live and work</h1>"
            f"<p>Pay, taxes and prices for <b>{escape(occupation)}</b> across {metros} U.S. metros.</p></div></div>")


def sign(destination: str, amount: str, note: str, state: str, tab: str | None = None, small: bool = False) -> str:
    """The answer on a green guide sign. note may hold simple inline HTML built by the caller."""
    tab_html = f'<div class="wl-tab"><span>{escape(tab)}</span></div>' if tab else ""
    return (f'<div class="wl-sign{" small" if small else ""}">{tab_html}<div class="wl-sign-face">'
            f"{shield(state)}<div class=\"wl-dest\">{escape(destination)}</div>"
            f'<div class="wl-amount">{escape(amount)}</div><div class="wl-note">{note}</div></div></div>')


def route_table(start: tuple[str, str], end: tuple[str, str], rows: list[tuple[str, str, str]],
                total: tuple[str, str, str] | None = None) -> str:
    """Two ends of a move, each with its shield, and the lines that differ between them.

    start and end are (short name, state). Each row is (label, start value, end value); values may carry a small
    note in parentheses, shown in lighter type.
    """
    def cell(v: str) -> str:
        if v.endswith(")") and " (" in v:
            main, _, rest = v.partition(" (")
            return f"{escape(main)}<small>{escape(rest[:-1])}</small>"
        return escape(v)

    def end_html(name: str, state: str) -> str:
        return f'<span class="wl-end">{shield(state)}{escape(name)}</span>'

    head = f"<tr><th></th><th>{end_html(*start)}</th><th>{end_html(*end)}</th></tr>"
    body = "".join(f"<tr><td>{escape(label)}</td><td>{cell(a)}</td><td>{cell(b)}</td></tr>" for label, a, b in rows)
    if total:
        body += f'<tr class="wl-sum"><td>{escape(total[0])}</td><td>{cell(total[1])}</td><td>{cell(total[2])}</td></tr>'
    return f'<table class="wl-route">{head}{body}</table>'


def notice(text: str) -> str:
    """A caveat or empty result, styled like a yellow warning sign."""
    return f'<div class="wl-warn" role="note"><i aria-hidden="true"></i><div>{escape(text)}</div></div>'


def ranking_table(table, names: list[str], states: list[str], highlight: str | None = None, start: int = 1,
                  html_columns: tuple[str, ...] = ()) -> str:
    """A ranking as an HTML table: rank, state shield and metro, then the formatted columns of table.

    table holds display strings; its "Metro" column is replaced by the state shield and the first principal city,
    with the full metro name kept as a tooltip. The column named highlight is the one the list is ranked by.
    Columns named in html_columns hold HTML built by the app (links) and are not escaped.
    """
    cols = [c for c in table.columns if c != "Metro"]
    hl = ' class="wl-hl"'
    head = '<th></th><th class="wl-left">Metro</th>' + "".join(
        f"<th{hl if c == highlight else ''}>{escape(c)}</th>" for c in cols)
    rows = []
    for i, (name, state, (_, r)) in enumerate(zip(names, states, table.iterrows(), strict=True)):
        place = (f'<span class="wl-end">{shield(state)}<span title="{escape(name)}">'
                 f'{escape(city_name(name))}</span></span>')
        cells = "".join(f"<td{hl if c == highlight else ''}>{r[c] if c in html_columns else escape(str(r[c]))}</td>"
                        for c in cols)
        rows.append(f'<tr><td class="wl-n">{start + i}</td><td class="wl-place">{place}</td>{cells}</tr>')
    return (f'<div class="wl-table-wrap"><table class="wl-table"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def footer(repo_url: str, author: str) -> str:
    return (f'<div class="wl-foot">{shield("WL")}<div>Built by {escape(author)}. Pay from the Bureau of Labor '
            "Statistics, prices from the Bureau of Economic Analysis, rents and home values from Zillow, moves from "
            "the IRS, property tax from the Census Bureau and mortgage rates from Freddie Mac. "
            f'<a href="{escape(repo_url)}">Code, method and tests on GitHub</a>.</div></div>')
