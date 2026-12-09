import streamlit as st

from dashboard.theme import header
from src.alerts.workflows import load_notifications
from src.analytics.event_logger import load_events
from src.monitoring.safety_engine import EVENT_TYPES


def render():
    header("Event History", "Every validated safety event and every notification that was fired")
    t_ev, t_nt = st.tabs(["Safety events", "Notifications"])
    with t_ev:
        ev = load_events()
        if ev.empty:
            st.info("No events logged yet.")
        else:
            c = st.columns(3)
            types = c[0].multiselect("Type", EVENT_TYPES, default=EVENT_TYPES)
            sev = c[1].multiselect("Severity", ["WARNING", "DANGER"], default=["WARNING", "DANGER"])
            sess = c[2].multiselect("Session", sorted(ev["session_id"].unique()))
            v = ev[ev["event_type"].isin(types) & ev["severity"].isin(sev)]
            if sess:
                v = v[v["session_id"].isin(sess)]
            v = v.sort_values("timestamp", ascending=False)
            st.dataframe(v, hide_index=True, width="stretch")
            st.download_button("⬇ Export CSV", v.to_csv(index=False).encode(), "driveguard_events.csv", "text/csv")
    with t_nt:
        n = load_notifications()
        if n.empty:
            st.info("No notifications have fired yet. Configure rules under Alert Workflows.")
        else:
            n = n.sort_values("timestamp", ascending=False)
            st.dataframe(n, hide_index=True, width="stretch")
            st.download_button("⬇ Export CSV", n.to_csv(index=False).encode(), "driveguard_notifications.csv", "text/csv")
