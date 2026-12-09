import streamlit as st

from config import Settings, SETTINGS_PATH
from dashboard.theme import header


def render():
    header("Settings", "Detection thresholds, scoring weights and identity")
    s = Settings.load()
    with st.form("settings"):
        t_gen, t_det, t_fat, t_score, t_audio = st.tabs(["General", "Detection", "Fatigue rules", "Scoring", "Audio"])
        with t_gen:
            a, b = st.columns(2)
            s.driver_name = a.text_input("Driver name", s.driver_name)
            s.vehicle_id = b.text_input("Vehicle ID", s.vehicle_id)
            s.camera_index = int(a.number_input("Default camera index", 0, 10, s.camera_index))
            s.use_calibration = b.checkbox("Calibrate personal thresholds at session start", s.use_calibration)
            s.calibration_seconds = st.slider("Calibration duration (s)", 3.0, 20.0, s.calibration_seconds, 1.0)
        with t_det:
            st.caption("Fallback values used when calibration is off; durations apply always.")
            a, b = st.columns(2)
            s.ear_threshold = a.slider("EAR threshold (eyes closed below)", 0.10, 0.35, s.ear_threshold, 0.01)
            s.mar_threshold = b.slider("MAR threshold (yawn above)", 0.30, 1.00, s.mar_threshold, 0.05)
            s.yaw_threshold = a.slider("Yaw threshold (°)", 10.0, 60.0, s.yaw_threshold, 1.0)
            s.pitch_threshold = b.slider("Pitch threshold (°)", 10.0, 50.0, s.pitch_threshold, 1.0)
            s.eye_closure_seconds = a.slider("Eye closure duration (s)", 0.5, 4.0, s.eye_closure_seconds, 0.1)
            s.yawn_seconds = b.slider("Yawn duration (s)", 0.5, 4.0, s.yawn_seconds, 0.1)
            s.distraction_seconds = a.slider("Distraction warning (s)", 0.5, 6.0, s.distraction_seconds, 0.1)
            s.distraction_danger_seconds = b.slider("Distraction danger (s)", 1.0, 10.0, s.distraction_danger_seconds, 0.5)
            s.no_face_seconds = a.slider("Face lost (s)", 1.0, 10.0, s.no_face_seconds, 0.5)
            s.event_cooldown = b.slider("Event cooldown (s)", 0.0, 10.0, s.event_cooldown, 0.5)
        with t_fat:
            a, b = st.columns(2)
            s.perclos_threshold = a.slider("PERCLOS warning level", 0.05, 0.50, s.perclos_threshold, 0.01)
            s.perclos_window = b.slider("PERCLOS window (s)", 30.0, 180.0, s.perclos_window, 10.0)
            s.yawn_fatigue_count = int(a.slider("Yawns that trigger DANGER", 2, 8, s.yawn_fatigue_count))
            s.yawn_fatigue_window_min = b.slider("…within (minutes)", 2.0, 30.0, s.yawn_fatigue_window_min, 1.0)
        with t_score:
            st.caption("score = 100 − penalty. Each event costs its weight; events that reached DANGER cost extra; "
                       "time in WARNING/DANGER adds a per-second penalty. Past sessions are re-scored with these values.")
            a, b = st.columns(2)
            s.score_w_drowsiness = a.number_input("Drowsiness event", 0.0, 50.0, s.score_w_drowsiness, 0.5)
            s.score_w_yawning = b.number_input("Yawning event", 0.0, 50.0, s.score_w_yawning, 0.5)
            s.score_w_distraction = a.number_input("Distraction event", 0.0, 50.0, s.score_w_distraction, 0.5)
            s.score_w_face_lost = b.number_input("Face-lost event", 0.0, 50.0, s.score_w_face_lost, 0.5)
            s.score_danger_mult = a.slider("DANGER multiplier", 1.0, 3.0, s.score_danger_mult, 0.1)
            s.score_w_danger_sec = b.number_input("Penalty / second in DANGER", 0.0, 2.0, s.score_w_danger_sec, 0.01)
            s.score_w_warning_sec = a.number_input("Penalty / second in WARNING", 0.0, 2.0, s.score_w_warning_sec, 0.01)
            s.score_normalize = b.checkbox("Normalise long sessions", s.score_normalize,
                                           help="Penalties are scaled by reference/duration for sessions longer than the reference window.")
            s.score_ref_minutes = st.slider("Reference window (min)", 5.0, 120.0, s.score_ref_minutes, 5.0)
        with t_audio:
            a, b = st.columns(2)
            s.sound_enabled = a.checkbox("Sound alerts", s.sound_enabled)
            s.alert_cooldown = b.slider("Alert cooldown (s)", 1.0, 30.0, s.alert_cooldown, 1.0)
        saved = st.form_submit_button("💾 Save settings", type="primary")
    if saved:
        s.save()
        st.success("Saved. Detection settings apply the next time you start monitoring; scores update immediately.")
    if st.button("Reset to defaults"):
        SETTINGS_PATH.unlink(missing_ok=True)
        st.rerun()
