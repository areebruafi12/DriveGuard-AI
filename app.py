"""DriveGuard AI dashboard.   streamlit run app.py   (local: needs webcam + speakers)"""
import streamlit as st

from config import ASSETS_DIR

st.set_page_config(page_title="DriveGuard AI", page_icon="🛡️", layout="wide", initial_sidebar_state="expanded")

from dashboard import analytics, history, home, live_monitor, reports, settings_page, workflows_page
from dashboard.theme import C, STATUS, inject_css, pill
from src.monitor_worker import get_monitor_singleton

inject_css()
logo = ASSETS_DIR / "images" / "logo.svg"
if logo.exists():
    st.logo(str(logo), size="large")

nav = st.navigation({
    "Monitor": [
        st.Page(home.render, title="Overview", icon=":material/dashboard:", url_path="overview", default=True),
        st.Page(live_monitor.render, title="Live Monitoring", icon=":material/videocam:", url_path="live"),
    ],
    "Insights": [
        st.Page(analytics.render, title="Analytics", icon=":material/monitoring:", url_path="analytics"),
        st.Page(reports.render, title="Reports", icon=":material/description:", url_path="reports"),
        st.Page(history.render, title="Event History", icon=":material/history:", url_path="history"),
    ],
    "Configure": [
        st.Page(workflows_page.render, title="Alert Workflows", icon=":material/notifications_active:", url_path="workflows"),
        st.Page(settings_page.render, title="Settings", icon=":material/tune:", url_path="settings"),
    ],
})

snap = get_monitor_singleton().snapshot()
label, color = ("PAUSED", STATUS["PAUSED"]) if snap.paused else (("LIVE", C["ok"]) if snap.running else ("IDLE", STATUS["STOPPED"]))
st.sidebar.markdown(f"<div style='margin-top:1rem'>{pill('● ' + label, color)}</div>"
                    f"<p style='color:#64748b;font-size:.72rem;margin-top:.8rem'>Educational prototype — not a certified safety system.</p>",
                    unsafe_allow_html=True)
nav.run()
