import threading
import time

import av
import cv2
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from streamlit_webrtc import VideoProcessorBase, webrtc_streamer

from config import Settings
from dashboard.theme import C, banner, header, style_fig, fmt_duration
from src.pipeline import DriveGuardPipeline


class DriveGuardVideoProcessor(VideoProcessorBase):
    """Processes webcam frames received from the user's browser."""

    def __init__(self):
        self.lock = threading.RLock()
        self.pipeline = DriveGuardPipeline(Settings.load())
        self.state = None
        self.history = []
        self.notifications = []
        self.error = None
        self.paused = False
        self.was_paused = False
        self.recalibrate_requested = False
        self.last_history_time = 0

    def recv(self, frame):
        image = frame.to_ndarray(format="bgr24")
        now = time.time()

        try:
            with self.lock:
                paused = self.paused
                recalibrate = self.recalibrate_requested
                self.recalibrate_requested = False

            if paused:
                if not self.was_paused:
                    self.pipeline.pause(now)
                    self.was_paused = True
                return av.VideoFrame.from_ndarray(image, format="bgr24")

            if self.was_paused:
                self.pipeline.resume(now)
                self.was_paused = False

            if recalibrate:
                self.pipeline.recalibrate(now)

            output, state = self.pipeline.process(image, now)

            with self.lock:
                self.state = state
                self.notifications.extend(state["notifications"])
                self.notifications = self.notifications[-30:]

                if now - self.last_history_time >= 0.2:
                    self.last_history_time = now
                    self.history.append({
                        "t": now,
                        "ear": state["ear"],
                        "mar": state["mar"],
                        "yaw": state["yaw"],
                        "pitch": state["pitch"],
                        "score": state["score"],
                        "ear_thr": state["ear_thr"],
                    })
                    self.history = self.history[-400:]

            return av.VideoFrame.from_ndarray(output, format="bgr24")

        except Exception as exc:
            with self.lock:
                self.error = str(exc)
            return av.VideoFrame.from_ndarray(image, format="bgr24")

    def get_snapshot(self):
        with self.lock:
            return (
                self.state,
                list(self.history),
                list(self.notifications),
                self.error,
                self.paused,
            )

    def toggle_pause(self):
        with self.lock:
            self.paused = not self.paused

    def request_recalibration(self):
        with self.lock:
            self.recalibrate_requested = True


def render():
    header(
        "Live Monitoring",
        "Real-time drowsiness, yawning and distraction detection",
    )

    st.info(
        "Allow camera permission when your browser asks. "
        "Use the Start button below to begin monitoring."
    )

    ctx = webrtc_streamer(
        key="driveguard-browser-camera",
        video_processor_factory=DriveGuardVideoProcessor,
        media_stream_constraints={
            "video": True,
            "audio": False,
        },
        
        async_processing=True,
    )

    processor = ctx.video_processor

    if processor is None:
        st.markdown(
            "<div class='dg-card' style='min-height:180px'>"
            "<h3>Monitoring is stopped</h3>"
            "<p>1. Press Start above.</p>"
            "<p>2. Allow browser camera permission.</p>"
            "<p>3. Look straight ahead for about 8 seconds "
            "for calibration.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        return

    state, history, notifications, error, paused = processor.get_snapshot()

    if error:
        st.error(f"Monitoring error: {error}")

    c1, c2, c3 = st.columns(3)

    if c1.button(
        "▶ Resume" if paused else "⏸ Pause",
        width="stretch",
    ):
        processor.toggle_pause()
        st.rerun()

    if c2.button(
        "🎯 Recalibrate",
        disabled=paused,
        width="stretch",
    ):
        processor.request_recalibration()
        st.toast("Recalibration requested")

    if c3.button("🔄 Refresh", width="stretch"):
        st.rerun()

    _live_metrics(processor)


@st.fragment(run_every=1.0)
def _live_metrics(processor):
    state, history, notifications, error, paused = processor.get_snapshot()

    if error:
        st.error(f"Monitoring error: {error}")
        return

    if state is None:
        st.info("Starting camera and loading the face detection model…")
        return

    status = "PAUSED" if paused else state["status"]
    message = "Detection suspended" if paused else state["message"]

    left, right = st.columns([5, 3])

    with left:
        st.markdown(
            banner(status, message),
            unsafe_allow_html=True,
        )

        st.markdown("##### Live analytics")

        m = st.columns(2)
        m[0].metric(
            "EAR",
            f"{state['ear']:.2f}",
            f"Threshold {state['ear_thr']:.2f}",
            delta_color="off",
        )
        m[1].metric(
            "MAR",
            f"{state['mar']:.2f}",
            f"Threshold {state['mar_thr']:.2f}",
            delta_color="off",
        )

        m = st.columns(2)
        m[0].metric(
            "Yaw / Pitch",
            f"{state['yaw']:+.0f}° / {state['pitch']:+.0f}°",
        )
        m[1].metric(
            "PERCLOS",
            f"{state['perclos']:.0%}",
        )

        counts = state["counts"]
        m = st.columns(4)
        m[0].metric("😴 Drowsiness", counts["DROWSINESS"])
        m[1].metric("🥱 Yawning", counts["YAWNING"])
        m[2].metric("👀 Distraction", counts["DISTRACTION"])
        m[3].metric("🚫 Face lost", counts["FACE_LOST"])

        st.caption(
            f"FPS {state['fps']:.0f} · "
            f"Session {fmt_duration(state['elapsed'])} · "
            f"{state['session_id']}"
        )

    with right:
        st.markdown(
            "<div class='dg-card dg-kpi'>"
            "<div class='l'>Safety score · live</div>"
            f"<div class='dg-score' style='color:{state['grade_color']}'>"
            f"{state['score']:.0f}"
            "<span style='font-size:1rem;color:#94a3b8'>"
            f" / 100 · {state['grade']}</span></div></div>",
            unsafe_allow_html=True,
        )

        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=state["score"],
                number={"font": {"color": "#e5e7eb"}},
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar": {"color": state["grade_color"]},
                    "bgcolor": "#111a2e",
                    "steps": [
                        {"range": [0, 60], "color": "#3b1d1d"},
                        {"range": [60, 75], "color": "#3b311d"},
                        {"range": [75, 90], "color": "#2a3a1d"},
                        {"range": [90, 100], "color": "#14351f"},
                    ],
                },
            )
        )
        st.plotly_chart(
            style_fig(fig, 230, legend=False),
            width="stretch",
            key="driveguard_live_gauge",
        )

    if len(history) > 5:
        t0 = history[-1]["t"]
        x = [row["t"] - t0 for row in history]

        fig = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            vertical_spacing=0.08,
            subplot_titles=(
                "Eye (EAR) & mouth (MAR) ratios",
                "Head pose (° from baseline)",
            ),
        )

        fig.add_scatter(
            x=x,
            y=[row["ear"] for row in history],
            name="EAR",
            line=dict(color=C["accent"]),
            row=1,
            col=1,
        )
        fig.add_scatter(
            x=x,
            y=[row["mar"] for row in history],
            name="MAR",
            line=dict(color=C["warn"]),
            row=1,
            col=1,
        )
        fig.add_hline(
            y=history[-1]["ear_thr"],
            line_dash="dot",
            line_color=C["accent"],
            row=1,
            col=1,
        )
        fig.add_scatter(
            x=x,
            y=[row["yaw"] for row in history],
            name="Yaw",
            line=dict(color=C["violet"]),
            row=2,
            col=1,
        )
        fig.add_scatter(
            x=x,
            y=[row["pitch"] for row in history],
            name="Pitch",
            line=dict(color=C["ok"]),
            row=2,
            col=1,
        )

        fig.update_xaxes(title_text="Seconds ago", row=2, col=1)

        st.plotly_chart(
            style_fig(fig, 350),
            width="stretch",
            key="driveguard_live_history",
        )

    if notifications:
        st.markdown("##### 🔔 Notifications this session")

        for note in notifications[-5:][::-1]:
            color = (
                C["danger"]
                if note["severity"] == "DANGER"
                else C["warn"]
            )
            st.markdown(
                f"<div class='dg-note' style='border-color:{color}'>"
                f"<b>{note['rule']}</b> · {note['message']} "
                f"<span style='color:#94a3b8'>"
                f"[{', '.join(note['actions'])}]</span></div>",
                unsafe_allow_html=True,
            )
