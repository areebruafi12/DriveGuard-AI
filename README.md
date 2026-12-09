# DriveGuard AI

Real-time **driver drowsiness, yawning and distraction** monitoring (MediaPipe + OpenCV) with a dark-themed Streamlit dashboard, custom safety scoring, analytics, PDF/CSV session reports and configurable emergency-alert workflows.

## Features
| Area | What you get |
|---|---|
| Detection | EAR (eyes), MAR (yawns), head pose via `solvePnP`, PERCLOS, face-lost; per-driver **calibration** |
| Safety engine | NORMAL / WARNING / DANGER with duration validation, blink grace, cooldowns, "3 yawns in 10 min" rule |
| Dashboard | Premium dark theme, sidebar navigation (Overview · Live · Analytics · Reports · History · Alert Workflows · Settings) |
| Live monitoring | **Start / Pause / Resume / Stop**, camera picker + scan, one-click **recalibrate**, live score gauge, rolling EAR/MAR and head-pose charts. Capture runs in a background thread, so buttons never interrupt it |
| Safety score | 0-100 per session, **custom weights** per event type, DANGER multiplier, per-second WARNING/DANGER penalties, optional length normalisation. Past sessions are re-scored when you change the weights |
| Analytics | Score trend vs grade bands, events/hour, time-by-status, hour-of-day heatmap, daily events, duration box plots, moving average, **session A vs B comparison** |
| Reports | **PDF** (score, breakdown, charts, timeline, event log, calibration, scoring config) and **CSV** (session events, session summary, all sessions) |
| Emergency notifications | Rule engine: trigger + min severity + count/window + cooldown -> actions **toast / sound / webhook / email**. Notification log in `data/logs/notifications.csv` |

## Setup (Python 3.9 - 3.12)
```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py              # dashboard
python main.py                    # lightweight OpenCV window (q quit, c recalibrate, m mute)
python main.py --video clip.mp4 --no-sound   # run on a recorded video
python -m pytest                  # 31 tests
```
The Face Landmarker model downloads on first run (or save it manually as `models/face_landmarker.task`, URL in `config.py`).

**No camera yet?** `python tools/seed_demo_data.py` adds 14 synthetic `DEMO-*` sessions so Analytics and Reports are explorable (`--clear` removes them), or press *Load demo data* on the Overview page.

## Using it
1. **Live Monitoring** -> pick camera -> **Start**. Look straight ahead, eyes open, mouth closed for ~8 s (calibration).
2. **Pause** keeps the camera open but suspends detection; paused time is excluded from the session and the score.
3. **Stop** saves the session (events CSV + JSON report). Open **Reports** to download the PDF.
4. **Alert Workflows**: enable a webhook (Slack/Discord/Teams/custom URL) and/or SMTP email, edit rules, press *Send test*, *Save workflows*.
5. **Settings -> Scoring**: tune weights; every report and chart re-scores instantly.

## Notifications & privacy
- Everything runs locally; video is never stored or transmitted.
- Webhook/email are **off by default** and only used when you enable and configure them. The SMTP password is read from an environment variable (default `DRIVEGUARD_SMTP_PASSWORD`), never saved to disk.
- Webhook payload: JSON with `text`/`content`, rule, event, severity, driver, vehicle, timestamp.
- Notifications are not a replacement for emergency services.

## Safety score
`score = 100 - penalty`, where penalty = sum over events of `weight` (x `DANGER multiplier` for events that reached DANGER) + seconds in DANGER x w + seconds in WARNING x w; for sessions longer than the reference window the penalty is scaled by `reference / duration`. Grades: >=90 Excellent, >=75 Good, >=60 Fair, else At risk.

## Architecture
```
camera -> MonitorWorker (thread) -> DriveGuardPipeline
   FaceDetector -> EAR/MAR/head pose -> Calibrator -> SafetyEngine (SustainedEvent x4 + PERCLOS)
   -> AlertManager (audio) | WorkflowEngine (toast/sound/webhook/email) | EventLogger (CSV) | SessionReport (JSON)
Streamlit pages (dashboard/) poll the worker snapshot (st.fragment) and read CSV/JSON for analytics & reports.
```

## Limitations
- Educational prototype, **not** a certified safety system; indicators are observational, not medical.
- Head pose is not gaze; glasses, low light, occlusion and extreme camera angles reduce accuracy; talking can resemble yawning.
- Webcam/audio need a local machine (Streamlit Community Cloud cannot access a server-side camera).
- Thresholds were validated with synthetic landmarks and unit tests; validate on real labelled video (YawDD, NTHU-DDD) before drawing accuracy conclusions.
