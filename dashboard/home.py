import streamlit as st

from config import Settings
from dashboard.theme import C, header, kpi_row, fmt_duration, pill
from src.alerts.workflows import load_notifications
from src.analytics.demo_data import seed_demo
from src.analytics.event_logger import load_events
from src.analytics.session_report import load_summaries
from src.analytics.scoring import grade_for
from src.monitor_worker import get_monitor_singleton


def render():
    header("Overview", "Driver safety at a glance — live status, scores and recent alerts")
    s = Settings.load()
    sess, ev = load_summaries(settings=s), load_events()
    snap = get_monitor_singleton().snapshot()

    if snap.running:
        st.markdown(pill("● MONITORING LIVE" if not snap.paused else "⏸ PAUSED", C["ok"] if not snap.paused else "#64748b"),
                    unsafe_allow_html=True)
        st.write("")

    if sess.empty:
        st.markdown("<div class='dg-card'><h3>Welcome to DriveGuard AI</h3>"
                    "<p>No sessions yet. Open <b>Live Monitoring</b> and press <b>Start</b>, or load demo data to explore "
                    "analytics and reports without a camera.</p></div>", unsafe_allow_html=True)
        if st.button("Load demo data", type="primary"):
            seed_demo()
            st.rerun()
        return

    avg = sess["score"].mean()
    last = sess.iloc[-1]
    g, gc = grade_for(avg)
    _, lc = grade_for(last["score"])
    kpi_row([
        ("Average safety score", f"{avg:.0f}", g, gc),
        ("Last session score", f"{last['score']:.0f}", f"{last['grade']} · {last['session_id'][-15:]}", lc),
        ("Sessions", len(sess), f"{fmt_duration(sess['duration_s'].sum())} monitored", None),
        ("Total events", len(ev), f"{sess['events_per_hour'].mean():.1f} per hour avg", None),
        ("Danger events", int((ev['severity'] == 'DANGER').sum()) if len(ev) else 0, "severity DANGER", C["danger"]),
    ])
    st.write("")
    c1, c2 = st.columns([3, 2])
    with c1:
        import plotly.express as px
        from dashboard.theme import style_fig
        fig = px.area(sess, x="started_at", y="score", markers=True, title="Safety score trend", range_y=[0, 100])
        fig.update_traces(line_color=C["accent"], fillcolor="rgba(34,211,238,0.15)")
        st.plotly_chart(style_fig(fig, 320, legend=False), width="stretch")
    with c2:
        st.markdown("##### Recent alerts")
        notes = load_notifications()
        if notes.empty:
            st.caption("No notifications fired yet.")
        for _, r in notes.sort_values("timestamp", ascending=False).head(5).iterrows():
            color = C["danger"] if r["severity"] == "DANGER" else C["warn"]
            st.markdown(f"<div class='dg-note' style='border-color:{color}'><b>{r['rule']}</b> · {r['message']}"
                        f"<br><span style='color:#94a3b8'>{r['timestamp']:%d %b %H:%M}</span></div>", unsafe_allow_html=True)
    st.caption("Educational prototype — not a certified safety system. Reliability depends on lighting, camera position, glasses and individual differences.")
