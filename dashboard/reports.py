import json
from pathlib import Path

import streamlit as st

from config import Settings, REPORT_DIR
from dashboard.theme import C, header, kpi_row, fmt_duration
from src.analytics.event_logger import load_events
from src.analytics.report_pdf import build_session_pdf
from src.analytics.scoring import LABELS
from src.analytics.session_report import load_summary_dicts, load_summaries, score_summary
import pandas as pd


@st.cache_data(show_spinner="Building PDF…")
def _pdf(summary_json: str, events_csv: str, settings_json: str) -> bytes:
    import io
    from dataclasses import fields
    s = Settings(**{k: v for k, v in json.loads(settings_json).items()})
    ev = pd.read_csv(io.StringIO(events_csv)) if events_csv.strip() else pd.DataFrame()
    return build_session_pdf(json.loads(summary_json), ev, s)


def render():
    header("Session Reports", "Review a session and export it as PDF or CSV")
    s = Settings.load()
    dicts = load_summary_dicts()
    if not dicts:
        st.info("No sessions recorded yet.")
        return
    dicts = sorted(dicts, key=lambda d: d["started_at"], reverse=True)
    ids = [d["session_id"] for d in dicts]
    sid = st.selectbox("Session", ids, format_func=lambda i: f"{i}  ·  {next(d for d in dicts if d['session_id'] == i)['started_at'][:16].replace('T', ' ')}")
    d = next(x for x in dicts if x["session_id"] == sid)
    sc = score_summary(d, s)
    events = load_events()
    ev = events[events["session_id"] == sid] if len(events) else events

    kpi_row([("Safety score", f"{sc['score']:.0f}", sc["grade"], sc["color"]),
             ("Duration", fmt_duration(d["duration_s"]), f"{d.get('driver', '') or s.driver_name} · {d.get('vehicle', '') or s.vehicle_id}", None),
             ("Events", d["total_events"], f"{d['events_per_hour']:.1f} / hour", None),
             ("Time in DANGER", fmt_duration(d["status_seconds"].get("DANGER", 0)), f"WARNING {fmt_duration(d['status_seconds'].get('WARNING', 0))}", C["danger"])])
    st.write("")
    c1, c2 = st.columns([2, 3])
    with c1:
        st.markdown("##### Score breakdown")
        st.dataframe(pd.DataFrame({"Penalty source": list(sc["breakdown"]), "Points": [-v for v in sc["breakdown"].values()]}),
                     hide_index=True, width="stretch")
        st.caption(f"Weights come from Settings → Scoring. Normalisation factor ×{sc['factor']}.")
    with c2:
        st.markdown("##### Events")
        if ev.empty:
            st.caption("No events in this session.")
        else:
            st.dataframe(ev[["event_id", "event_type", "severity", "timestamp", "duration_s"]], hide_index=True, width="stretch")

    st.markdown("##### Export")
    from dataclasses import asdict
    pdf = _pdf(json.dumps(d), ev.to_csv(index=False) if len(ev) else "", json.dumps(asdict(s)))
    one_row = load_summaries(settings=s)
    one_row = one_row[one_row["session_id"] == sid]
    b = st.columns(4)
    b[0].download_button("📄 PDF report", pdf, f"driveguard_{sid}.pdf", "application/pdf", type="primary", width="stretch")
    b[1].download_button("🧾 Session events CSV", ev.to_csv(index=False).encode(), f"events_{sid}.csv", "text/csv",
                         disabled=ev.empty, width="stretch")
    b[2].download_button("📊 Session summary CSV", one_row.to_csv(index=False).encode(), f"summary_{sid}.csv", "text/csv", width="stretch")
    b[3].download_button("🗂 All sessions CSV", load_summaries(settings=s).to_csv(index=False).encode(),
                         "driveguard_all_sessions.csv", "text/csv", width="stretch")
