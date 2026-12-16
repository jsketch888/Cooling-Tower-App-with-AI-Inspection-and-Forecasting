"""Design system for the platform: CSS, icons and small HTML helpers (no thermodynamics)."""
from __future__ import annotations

import streamlit as st

NAVY, BLUE, TEAL, GRAY = "#0B1F3A", "#2B6CB0", "#14B8A6", "#F8FAFC"

ICONS = {
    "home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
    "design": '<path d="M3 17 17 3l4 4L7 21z"/><path d="M7 13l2 2M10 10l2 2M13 7l2 2"/>',
    "performance": '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-7"/>',
    "anatomy": '<path d="M12 3 3 8l9 5 9-5z"/><path d="M3 13l9 5 9-5"/><path d="M3 17.5 12 22l9-4.5"/>',
    "missions": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
    "transient": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "validation": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    "ai": '<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
}


def icon(name: str, size: int = 22, color: str = "currentColor") -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Source+Serif+4:ital,wght@1,500&display=swap');
:root{--navy:#0B1F3A;--blue:#2B6CB0;--teal:#14B8A6;--gray:#F8FAFC;--line:#E2E8F0;--muted:#64748B}
html,body,[class*="css"],.stApp{font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.stApp{background:var(--gray)}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stStatusWidget"]{visibility:hidden;height:0}
header[data-testid="stHeader"]{background:transparent}
.block-container{padding-top:1.2rem;padding-bottom:3rem;max-width:1320px}
h1,h2,h3{color:var(--navy);letter-spacing:-.015em}
/* sidebar */
section[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--line)}
section[data-testid="stSidebar"] .block-container{padding-top:1rem}
.brand{display:flex;align-items:center;gap:10px;margin:2px 0 14px}
.brand .mark{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,var(--navy),var(--blue));display:grid;place-items:center;color:#fff;box-shadow:0 6px 14px -6px rgba(11,31,58,.6)}
.brand b{display:block;color:var(--navy);font-size:15px;line-height:1.1}.brand small{color:var(--muted);font-size:11px}
section[data-testid="stSidebar"] .stButton>button{justify-content:flex-start;text-align:left;border:1px solid transparent;background:transparent;color:#334155;font-weight:600;border-radius:10px;padding:.5rem .7rem;transition:all .16s ease}
section[data-testid="stSidebar"] .stButton>button>div{justify-content:flex-start;width:100%}
section[data-testid="stSidebar"] .stButton>button:hover{background:#EEF4FA;border-color:#D5E1EE;color:var(--navy);transform:translateX(2px)}
section[data-testid="stSidebar"] .stButton>button[kind="primary"],section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]{background:var(--navy);color:#fff;border-color:var(--navy);box-shadow:0 8px 18px -10px rgba(11,31,58,.7)}
section[data-testid="stSidebar"] [data-testid="stExpander"]{border:1px solid var(--line);border-radius:12px;background:#FBFDFF}
.navlabel{font:700 10.5px/1 Inter,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:14px 4px 6px}
/* breadcrumb and page header */
.crumbs{display:flex;align-items:center;gap:8px;font:600 12.5px Inter,sans-serif;color:var(--muted);padding:9px 0}
.crumbs b{color:var(--navy)}.crumbs i{font-style:normal;color:#CBD5E1}
.pagehead{margin:2px 0 14px}.pagehead .eyebrow{font:700 10.5px/1 Inter,sans-serif;letter-spacing:.16em;text-transform:uppercase;color:var(--teal)}
.pagehead h1{margin:.35rem 0 .15rem;font-size:2rem;line-height:1.1}.pagehead p{margin:0;color:#475569;max-width:70ch}
.stButton>button{border-radius:10px;font-weight:600}
.stButton>button[kind="primary"],button[data-testid="stBaseButton-primary"]{background:var(--navy);border-color:var(--navy);color:#fff}
/* hero */
.hero-eyebrow{display:inline-flex;align-items:center;gap:8px;padding:6px 12px;border-radius:999px;background:#ECFDFA;border:1px solid #B7F0E8;color:#0F766E;font:700 11px/1 Inter,sans-serif;letter-spacing:.12em;text-transform:uppercase}
.hero-eyebrow i{width:7px;height:7px;border-radius:50%;background:var(--teal);box-shadow:0 0 0 4px rgba(20,184,166,.18)}
.hero h1{font-size:3.1rem;line-height:1.02;margin:.9rem 0 .8rem;color:var(--navy);letter-spacing:-.03em}
.hero h1 em{font:italic 500 1em "Source Serif 4",Georgia,serif;color:var(--blue);letter-spacing:-.01em}
.hero p{font-size:1.05rem;color:#475569;max-width:46ch;margin:0 0 1.1rem}
.stats{display:flex;gap:12px;margin-top:1.1rem;flex-wrap:wrap}
.stat{background:rgba(255,255,255,.75);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:14px;padding:10px 16px;min-width:112px;box-shadow:0 10px 24px -16px rgba(11,31,58,.35)}
.stat b{display:block;font:700 1.55rem/1 Inter,sans-serif;color:var(--navy);letter-spacing:-.02em}.stat small{color:var(--muted);font-weight:600;font-size:11px;letter-spacing:.06em;text-transform:uppercase}
/* module cards (whole card is clickable: a transparent button covers it) */
div[class*="st-key-card_"]{position:relative}
div[class*="st-key-card_"] [data-testid="stButton"]{position:absolute;inset:0;z-index:3}
div[class*="st-key-card_"] div[class*="st-key-open_"]{position:absolute!important;inset:0 0 -1rem 0;z-index:3;width:auto!important;height:auto!important;margin:0}
div[class*="st-key-card_"] div[class*="st-key-open_"] [data-testid="stButton"],div[class*="st-key-card_"] div[class*="st-key-open_"] [data-testid="stTooltipHoverTarget"]{position:static;width:100%;height:100%}
div[class*="st-key-card_"] [data-testid="stButton"] button{width:100%;height:100%;opacity:0;cursor:pointer}
.mcard{background:rgba(255,255,255,.82);backdrop-filter:blur(10px);border:1px solid var(--line);border-radius:18px;padding:20px 20px 16px;min-height:190px;box-shadow:0 1px 2px rgba(11,31,58,.04),0 14px 30px -20px rgba(11,31,58,.3);transition:transform .22s cubic-bezier(.2,.7,.2,1),box-shadow .22s ease,border-color .22s ease;display:flex;flex-direction:column;gap:6px}
div[class*="st-key-card_"]:hover .mcard{transform:translateY(-5px);border-color:#9BC5E8;box-shadow:0 2px 4px rgba(11,31,58,.05),0 26px 44px -22px rgba(43,108,176,.55)}
.mic{width:44px;height:44px;border-radius:12px;display:grid;place-items:center;color:var(--blue);background:linear-gradient(135deg,#E8F1FA,#E6FBF8);border:1px solid #D8E8F5;transition:transform .22s ease,background .22s}
div[class*="st-key-card_"]:hover .mic{transform:scale(1.06) rotate(-3deg);color:#fff;background:linear-gradient(135deg,var(--blue),var(--teal))}
.mtitle{font:700 1.08rem/1.2 Inter,sans-serif;color:var(--navy);margin-top:6px}.mdesc{color:#475569;font-size:.9rem;flex:1}
.mgo{font:700 12px Inter,sans-serif;color:var(--blue);letter-spacing:.02em}.mgo span{display:inline-block;transition:transform .2s}
div[class*="st-key-card_"]:hover .mgo span{transform:translateX(5px)}
/* KPI cards */
.kgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:6px 0 14px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px 14px;box-shadow:0 10px 24px -20px rgba(11,31,58,.5)}
.kpi .kl{font:700 10.5px/1.1 Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.kpi .kv{margin-top:6px;font:700 1.55rem/1 Inter,sans-serif;color:var(--navy);letter-spacing:-.02em}.kpi .kv span{font-size:.8rem;color:var(--muted);margin-left:3px;font-weight:600}
.kpi.good{border-color:#B7F0E8;background:linear-gradient(180deg,#fff,#F3FDFB)}.kpi.warn{border-color:#FCD9A8;background:linear-gradient(180deg,#fff,#FFF9F0)}
.note{background:#fff;border:1px solid var(--line);border-left:4px solid var(--teal);border-radius:10px;padding:10px 14px;color:#334155;margin:6px 0}
.note.warn{border-left-color:#F59E0B}.note.bad{border-left-color:#E5484D}
.panel{background:#fff;border:1px solid var(--line);border-radius:16px;padding:6px 14px 14px;box-shadow:0 12px 28px -22px rgba(11,31,58,.4)}
/* embedded components and plots sit on cards */
iframe[title*="components"]{border:0;border-radius:18px}
[data-testid="stPlotlyChart"]{background:#fff;border:1px solid var(--line);border-radius:16px;padding:6px;box-shadow:0 12px 28px -22px rgba(11,31,58,.4)}
[data-testid="stDataFrame"],[data-testid="stTable"]{border-radius:12px;overflow:hidden}
.pager{display:flex;justify-content:space-between;gap:12px;margin-top:22px;padding-top:14px;border-top:1px solid var(--line)}
@media (max-width:900px){.hero h1{font-size:2.3rem}.kgrid{grid-template-columns:repeat(2,1fr)}}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.pagehead,.hero{animation:rise .45s cubic-bezier(.2,.7,.2,1) both}
@media (prefers-reduced-motion:reduce){.pagehead,.hero{animation:none}.mcard,.mic{transition:none}}
</style>"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def brand() -> str:
    return (f'<div class="brand"><div class="mark">{icon("transient", 20, "#fff")}</div>'
            '<div><b>Cooling Tower Lab</b><small>Engineering simulation platform</small></div></div>')


def crumbs(*parts: str) -> str:
    items = [f"<b>{p}</b>" if i == len(parts) - 1 else f"<span>{p}</span>" for i, p in enumerate(parts)]
    return '<div class="crumbs">' + "<i>/</i>".join(items) + "</div>"


def pagehead(eyebrow: str, title: str, sub: str) -> str:
    return f'<div class="pagehead"><div class="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{sub}</p></div>'


def card(ic: str, title: str, desc: str) -> str:
    return (f'<div class="mcard"><div class="mic">{icon(ic, 22)}</div><div class="mtitle">{title}</div>'
            f'<div class="mdesc">{desc}</div><div class="mgo">Open module <span>&rarr;</span></div></div>')


def kpi(label: str, value: str, unit: str = "", tone: str = "") -> str:
    return f'<div class="kpi {tone}"><div class="kl">{label}</div><div class="kv">{value}<span>{unit}</span></div></div>'


def kgrid(items: list[str]) -> str:
    return '<div class="kgrid">' + "".join(items) + "</div>"


def note(text: str, tone: str = "") -> str:
    return f'<div class="note {tone}">{text}</div>'
