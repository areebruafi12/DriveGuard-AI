"""Dark theme CSS + small HTML components shared by all pages."""
import streamlit as st

C = {"bg": "#0b1220", "card": "#111a2e", "border": "#1f2a44", "accent": "#22d3ee", "ok": "#22c55e",
     "warn": "#f59e0b", "danger": "#ef4444", "violet": "#a78bfa", "muted": "#94a3b8", "text": "#e5e7eb"}
STATUS = {"NORMAL": C["ok"], "WARNING": C["warn"], "DANGER": C["danger"], "CALIBRATING": "#3b82f6",
          "PAUSED": "#64748b", "STOPPED": "#64748b"}
TYPE_COLORS = {"DROWSINESS": C["danger"], "YAWNING": C["warn"], "DISTRACTION": C["violet"], "FACE_LOST": "#64748b"}

CSS = """
<style>
.stApp{background:radial-gradient(1100px 520px at 85% -8%,#12335055,transparent),#0b1220;}
section[data-testid="stSidebar"]{background:#0d1526;border-right:1px solid #1f2a44;}
#MainMenu{visibility:hidden;} footer{visibility:hidden;}
.block-container{padding-top:2.2rem;max-width:1500px;}
.dg-card{background:linear-gradient(180deg,#131d33,#0f1830);border:1px solid #1f2a44;border-radius:14px;padding:16px 18px;}
.dg-kpi .l{font-size:.72rem;letter-spacing:.09em;text-transform:uppercase;color:#94a3b8;}
.dg-kpi .v{font-size:1.85rem;font-weight:700;line-height:1.25;}
.dg-kpi .s{font-size:.78rem;color:#94a3b8;}
.dg-pill{display:inline-block;padding:3px 12px;border-radius:999px;font-size:.74rem;font-weight:700;letter-spacing:.04em;color:#fff;}
.dg-head{margin-bottom:.6rem;}
.dg-head h1{font-size:1.9rem;margin:0;padding:0;}
.dg-head p{color:#94a3b8;margin:.15rem 0 0 0;}
.dg-banner{border-radius:12px;padding:12px 16px;color:#fff;font-weight:700;font-size:1.05rem;}
.dg-banner span{font-weight:400;font-size:.9rem;opacity:.95;}
.dg-score{font-size:3.2rem;font-weight:800;line-height:1;}
.dg-note{border-left:3px solid #22d3ee;background:#0f1830;padding:8px 12px;border-radius:6px;margin-bottom:6px;font-size:.85rem;}
div[data-testid="stMetric"]{background:#111a2e;border:1px solid #1f2a44;border-radius:12px;padding:10px 14px;}
.stButton>button,.stDownloadButton>button{border-radius:10px;font-weight:600;}
button[data-baseweb="tab"]{font-weight:600;}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def header(title: str, subtitle: str = ""):
    st.markdown(f"<div class='dg-head'><h1>{title}</h1><p>{subtitle}</p></div>", unsafe_allow_html=True)


def pill(text: str, color: str) -> str:
    return f"<span class='dg-pill' style='background:{color}'>{text}</span>"


def kpi_html(label, value, sub="", color=None) -> str:
    col = f"color:{color};" if color else ""
    return (f"<div class='dg-card dg-kpi'><div class='l'>{label}</div>"
            f"<div class='v' style='{col}'>{value}</div><div class='s'>{sub}&nbsp;</div></div>")


def kpi_row(items):
    """items: list of (label, value, sub, color)"""
    for col, it in zip(st.columns(len(items)), items):
        col.markdown(kpi_html(*it), unsafe_allow_html=True)


def banner(status: str, message: str) -> str:
    return (f"<div class='dg-banner' style='background:{STATUS.get(status, '#444')}'>{status}"
            f"<br><span>{message}</span></div>")


def style_fig(fig, height=360, legend=True):
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#cbd5e1"), height=height, margin=dict(l=10, r=10, t=50, b=10),
                      showlegend=legend, legend=dict(orientation="h", y=-0.2))
    fig.update_xaxes(gridcolor="#1f2a44", zerolinecolor="#1f2a44")
    fig.update_yaxes(gridcolor="#1f2a44", zerolinecolor="#1f2a44")
    return fig


def fmt_duration(sec: float) -> str:
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"
