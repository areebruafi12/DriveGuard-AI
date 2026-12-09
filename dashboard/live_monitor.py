import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from config import Settings
from dashboard.theme import C, STATUS, banner, header, pill, style_fig, fmt_duration
from src.monitor_worker import get_monitor_singleton, scan_cameras


def render():
    header("Live Monitoring", "Real-time drowsiness, yawning and distraction detection")
    mon = get_monitor_singleton()
    snap = mon.snapshot()
    st.session_state.setdefault("_was_running", snap.running)
    st.session_state.setdefault("cams", [0, 1, 2])

    # ------------- control bar -------------
    c = st.columns([1.1, 1.1, 1, 1.3, 1.4, 0.9])
    if c[0].button("▶ Start", type="primary", disabled=snap.running, width="stretch"):
        s = Settings.load()
        s.camera_index = int(st.session_state.get("cam_pick", s.camera_index))
        mon.start(s)
        st.rerun()
    if c[1].button("▶ Resume" if snap.paused else "⏸ Pause", disabled=not snap.running, width="stretch"):
        mon.toggle_pause()
        st.rerun()
    if c[2].button("⏹ Stop", disabled=not snap.running, width="stretch"):
        mon.stop()
        st.rerun()
    if c[3].button("🎯 Recalibrate", disabled=not snap.running or snap.paused, width="stretch"):
        mon.recalibrate()
    cams = st.session_state["cams"]
    default = Settings.load().camera_index
    c[4].selectbox("Camera", cams, index=cams.index(default) if default in cams else 0, key="cam_pick",
                   disabled=snap.running, label_visibility="collapsed", format_func=lambda i: f"Camera {i}")
    if c[5].button("🔍 Scan", disabled=snap.running, width="stretch", help="Detect available cameras"):
        with st.spinner("Scanning cameras…"):
            st.session_state["cams"] = scan_cameras() or [0]
        st.rerun()

    if snap.error:
        st.error(f"Monitoring stopped: {snap.error}")

    run_every = 0.12 if snap.running else None
    st.fragment(run_every=run_every)(_video)()
    if snap.running or snap.history:
        st.fragment(run_every=1.0 if snap.running else None)(_insights)()
    if not snap.running and snap.summary:
        _summary_card(snap.summary)


def _video():
    snap = get_monitor_singleton().snapshot()
    if st.session_state.get("_was_running") != snap.running:       # started / stopped elsewhere -> refresh controls
        st.session_state["_was_running"] = snap.running
        st.rerun()
    left, right = st.columns([5, 3])
    state = snap.state
    with left:
        if snap.frame is not None and snap.running:
            st.image(snap.frame, channels="RGB")
            if snap.paused:
                st.caption("⏸ Paused — detection is suspended, paused time is excluded from the session.")
        elif not snap.running:
            st.markdown("<div class='dg-card' style='min-height:340px'><h3>Monitoring is stopped</h3>"
                        "<ol><li>Pick a camera and press <b>Start</b></li>"
                        "<li>For ~8 s look straight ahead, eyes open, mouth closed (calibration)</li>"
                        "<li>Watch the status banner; events are logged and scored automatically</li></ol>"
                        "<p style='color:#94a3b8'>Pause keeps the camera open but suspends detection. "
                        "Recalibrate re-learns your normal eye/mouth/head baseline.</p></div>", unsafe_allow_html=True)
        else:
            st.info("Starting camera and loading the face model…")
    with right:
        if state and snap.running:
            status = "PAUSED" if snap.paused else state["status"]
            st.markdown(banner(status, "Detection suspended" if snap.paused else state["message"]), unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='dg-card dg-kpi'><div class='l'>Safety score · live</div>"
                        f"<div class='dg-score' style='color:{state['grade_color']}'>{state['score']:.0f}"
                        f"<span style='font-size:1rem;color:#94a3b8'> / 100 · {state['grade']}</span></div></div>",
                        unsafe_allow_html=True)
            st.write("")
            m = st.columns(2)
            m[0].metric("EAR", f"{state['ear']:.2f}", f"thr {state['ear_thr']:.2f}", delta_color="off")
            m[1].metric("MAR", f"{state['mar']:.2f}", f"thr {state['mar_thr']:.2f}", delta_color="off")
            m = st.columns(2)
            m[0].metric("Yaw / Pitch", f"{state['yaw']:+.0f}° / {state['pitch']:+.0f}°")
            m[1].metric("PERCLOS", f"{state['perclos']:.0%}")
            cnt = state["counts"]
            m = st.columns(4)
            m[0].metric("😴", cnt["DROWSINESS"], help="Drowsiness events")
            m[1].metric("🥱", cnt["YAWNING"], help="Yawns")
            m[2].metric("👀", cnt["DISTRACTION"], help="Distractions")
            m[3].metric("🚫", cnt["FACE_LOST"], help="Face lost")
            st.caption(f"FPS {state['fps']:.0f} · session {fmt_duration(state['elapsed'])} · {state['session_id']}")
        elif snap.running:
            st.markdown(banner("CALIBRATING", "Initialising…"), unsafe_allow_html=True)


def _insights():
    snap = get_monitor_singleton().snapshot()
    h = snap.history
    c1, c2 = st.columns([1, 3])
    if snap.state:
        score = snap.state["score"]
        fig = go.Figure(go.Indicator(mode="gauge+number", value=score, number={"font": {"color": "#e5e7eb"}},
                                     gauge={"axis": {"range": [0, 100]}, "bar": {"color": snap.state["grade_color"]},
                                            "bgcolor": "#111a2e",
                                            "steps": [{"range": [0, 60], "color": "#3b1d1d"},
                                                      {"range": [60, 75], "color": "#3b311d"},
                                                      {"range": [75, 90], "color": "#2a3a1d"},
                                                      {"range": [90, 100], "color": "#14351f"}]}))
        c1.plotly_chart(style_fig(fig, 250, legend=False), width="stretch")
    if len(h) > 5:
        t0 = h[-1]["t"]
        x = [r["t"] - t0 for r in h]
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                            subplot_titles=("Eye (EAR) & mouth (MAR) ratios", "Head pose (° from baseline)"))
        fig.add_scatter(x=x, y=[r["ear"] for r in h], name="EAR", line=dict(color=C["accent"]), row=1, col=1)
        fig.add_scatter(x=x, y=[r["mar"] for r in h], name="MAR", line=dict(color=C["warn"]), row=1, col=1)
        fig.add_hline(y=h[-1]["ear_thr"], line_dash="dot", line_color=C["accent"], row=1, col=1)
        fig.add_scatter(x=x, y=[r["yaw"] for r in h], name="Yaw", line=dict(color=C["violet"]), row=2, col=1)
        fig.add_scatter(x=x, y=[r["pitch"] for r in h], name="Pitch", line=dict(color=C["ok"]), row=2, col=1)
        fig.update_xaxes(title_text="seconds ago", row=2, col=1)
        c2.plotly_chart(style_fig(fig, 250), width="stretch")
    if snap.notifications:
        st.markdown("##### 🔔 Notifications this session")
        for n in list(snap.notifications)[-5:][::-1]:
            color = C["danger"] if n["severity"] == "DANGER" else C["warn"]
            st.markdown(f"<div class='dg-note' style='border-color:{color}'><b>{n['rule']}</b> · {n['message']} "
                        f"<span style='color:#94a3b8'>[{', '.join(n['actions'])}]</span></div>", unsafe_allow_html=True)


def _summary_card(summary):
    from src.analytics.session_report import score_summary
    sc = score_summary(summary, Settings.load())
    st.markdown("##### Last session")
    st.markdown(f"<div class='dg-card'><b>{summary['session_id']}</b> · {fmt_duration(summary['duration_s'])} · "
                f"{summary['total_events']} events · score <b style='color:{sc['color']}'>{sc['score']:.0f} ({sc['grade']})</b>"
                f"<br><span style='color:#94a3b8'>Open <b>Reports</b> for the PDF/CSV export.</span></div>", unsafe_allow_html=True)
