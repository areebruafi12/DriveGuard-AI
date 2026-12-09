"""Session report as a PDF (reportlab + matplotlib)."""
import io
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import Settings
from src.analytics.scoring import LABELS, compute_score
from src.monitoring.safety_engine import EVENT_TYPES

NAVY, CYAN = colors.HexColor("#0b1220"), colors.HexColor("#22d3ee")
TYPE_COLORS = {"DROWSINESS": "#ef4444", "YAWNING": "#f59e0b", "DISTRACTION": "#8b5cf6", "FACE_LOST": "#64748b"}
STATUS_COLORS = {"NORMAL": "#22c55e", "WARNING": "#f59e0b", "DANGER": "#ef4444", "CALIBRATING": "#3b82f6"}


def _png(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", transparent=False, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


def _chart_counts(counts):
    fig, ax = plt.subplots(figsize=(3.6, 2.4))
    labels = [LABELS[t] for t in EVENT_TYPES]
    vals = [counts.get(t, 0) for t in EVENT_TYPES]
    bars = ax.bar(labels, vals, color=[TYPE_COLORS[t] for t in EVENT_TYPES])
    ax.bar_label(bars, padding=2, fontsize=8)
    ax.set_title("Events by type", fontsize=10, loc="left")
    ax.tick_params(labelsize=7); ax.spines[["top", "right"]].set_visible(False)
    plt.setp(ax.get_xticklabels(), rotation=15)
    return _png(fig)


def _chart_status(status_s):
    fig, ax = plt.subplots(figsize=(3.6, 2.4))
    items = [(k, v) for k, v in status_s.items() if v > 0 and k in ("NORMAL", "WARNING", "DANGER")]
    if items:
        tot = sum(v for _, v in items)
        wedges, _ = ax.pie([v for _, v in items], startangle=90, colors=[STATUS_COLORS[k] for k, _ in items],
                           wedgeprops=dict(width=0.42, edgecolor="white"))
        ax.legend(wedges, [f"{k}  {v / tot:.1%}  ({_fmt_dur(v)})" for k, v in items], loc="center left",
                  bbox_to_anchor=(1.0, 0.5), fontsize=7, frameon=False)
    else:
        ax.text(0.5, 0.5, "No data", ha="center"); ax.axis("off")
    ax.set_title("Time by status", fontsize=10, loc="left")
    return _png(fig)


def _chart_timeline(ev: pd.DataFrame, start: datetime, duration_s: float):
    fig, ax = plt.subplots(figsize=(7.4, 2.2))
    order = {t: i for i, t in enumerate(EVENT_TYPES)}
    if not ev.empty:
        x = (ev["timestamp"] - pd.Timestamp(start)).dt.total_seconds() / 60.0
        ax.scatter(x, ev["event_type"].map(order), s=(ev["duration_s"].clip(lower=0.5) * 25).clip(upper=400),
                   c=[TYPE_COLORS[t] for t in ev["event_type"]], alpha=0.8, edgecolors="white")
    ax.set_yticks(range(len(EVENT_TYPES))); ax.set_yticklabels([LABELS[t] for t in EVENT_TYPES], fontsize=8)
    ax.set_xlim(-0.2, max(duration_s / 60.0, 1.0) + 0.2); ax.set_xlabel("Minutes into session", fontsize=8)
    ax.set_title("Event timeline (bubble size = duration)", fontsize=10, loc="left")
    ax.tick_params(labelsize=7); ax.grid(axis="x", alpha=0.25); ax.spines[["top", "right"]].set_visible(False)
    return _png(fig)


def _img(buf, width_mm: float) -> Image:
    w, h = ImageReader(buf).getSize()
    buf.seek(0)
    return Image(buf, width=width_mm * mm, height=width_mm * mm * h / w)


def _fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m {s:02d}s" if h else f"{m}m {s:02d}s"


def build_session_pdf(summary: dict, events: pd.DataFrame, settings: Settings) -> bytes:
    sc = compute_score(settings, summary.get("counts", {}), summary.get("danger_counts", {}),
                       summary.get("status_seconds", {}), summary.get("duration_s", 0))
    start = datetime.fromisoformat(summary["started_at"])
    ev = events.copy() if events is not None else pd.DataFrame()
    if not ev.empty:
        ev["timestamp"] = pd.to_datetime(ev["timestamp"])
        ev = ev.sort_values("timestamp")

    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=20, leading=24, alignment=0, textColor=NAVY)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, textColor=NAVY, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=colors.HexColor("#64748b"))
    base_tbl = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]

    def chrome(canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(NAVY); canvas.rect(0, h - 16 * mm, w, 16 * mm, stroke=0, fill=1)
        canvas.setFillColor(CYAN); canvas.setFont("Helvetica-Bold", 12); canvas.drawString(15 * mm, h - 10.5 * mm, "DriveGuard AI")
        canvas.setFillColor(colors.white); canvas.setFont("Helvetica", 9)
        canvas.drawRightString(w - 15 * mm, h - 10.5 * mm, "Driver Safety Session Report")
        canvas.setFillColor(colors.HexColor("#64748b")); canvas.setFont("Helvetica", 7)
        canvas.drawString(15 * mm, 9 * mm, "Educational prototype - not a certified safety system; indicators are observational, not medical.")
        canvas.drawRightString(w - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=24 * mm, bottomMargin=16 * mm, title=f"DriveGuard report {summary['session_id']}")
    st = []
    st.append(Paragraph(f"Session {summary['session_id']}", h1))
    st.append(Paragraph(
        f"Driver: <b>{summary.get('driver') or settings.driver_name}</b> &nbsp;|&nbsp; Vehicle: <b>{summary.get('vehicle') or settings.vehicle_id}</b>"
        f" &nbsp;|&nbsp; {start:%d %b %Y, %H:%M} &ndash; {datetime.fromisoformat(summary['ended_at']):%H:%M}", body))
    st.append(Spacer(1, 6))

    # score block
    score_col = colors.HexColor(sc["color"])
    brk = [["Penalty source", "Points"]] + [[k, f"-{v:.1f}"] for k, v in sc["breakdown"].items()] + \
          [["Total penalty", f"-{sc['penalty']:.1f}"]]
    brk_tbl = Table(brk, colWidths=[48 * mm, 20 * mm])
    brk_tbl.setStyle(TableStyle(base_tbl + [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                                            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                                            ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
    score_tbl = Table([[Paragraph(f"<font size=40 color='{sc['color']}'><b>{sc['score']:.0f}</b></font><font size=12> / 100</font>", body),
                        Paragraph(f"<font size=14 color='{sc['color']}'><b>{sc['grade']}</b></font><br/>"
                                  f"<font size=8 color='#64748b'>Safety score (custom weights)</font>", body), brk_tbl]],
                      colWidths=[42 * mm, 42 * mm, 70 * mm])
    score_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), 1, score_col),
                                   ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#f8fafc"))]))
    st.append(score_tbl)

    # KPIs
    sec = summary.get("status_seconds", {})
    kpi = [["Duration", _fmt_dur(summary["duration_s"]), "Total events", str(summary["total_events"])],
           ["Events / hour", f"{summary['events_per_hour']:.1f}", "Avg FPS", f"{summary['avg_fps']:.1f}"],
           ["Time in WARNING", _fmt_dur(sec.get("WARNING", 0)), "Time in DANGER", _fmt_dur(sec.get("DANGER", 0))]]
    if summary.get("paused_s", 0) > 1:
        kpi.append(["Paused", _fmt_dur(summary["paused_s"]), "", ""])
    k = Table(kpi, colWidths=[38 * mm, 40 * mm, 38 * mm, 40 * mm])
    k.setStyle(TableStyle(base_tbl + [("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                                      ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
                                      ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold")]))
    st += [Paragraph("Overview", h2), k, Spacer(1, 6)]

    # charts
    row = Table([[_img(_chart_counts(summary.get("counts", {})), 80), _img(_chart_status(sec), 90)]],
                colWidths=[88 * mm, 92 * mm])
    st += [row, _img(_chart_timeline(ev, start, summary["duration_s"]), 176)]

    # events table
    st.append(Paragraph("Event log", h2))
    if ev.empty:
        st.append(Paragraph("No safety events were recorded in this session.", body))
    else:
        rows = [["ID", "Type", "Severity", "Time", "Duration (s)"]]
        for _, r in ev.head(40).iterrows():
            rows.append([str(r["event_id"]), LABELS.get(r["event_type"], r["event_type"]), r["severity"],
                         r["timestamp"].strftime("%H:%M:%S"), f"{r['duration_s']:.1f}"])
        t = Table(rows, repeatRows=1, colWidths=[16 * mm, 45 * mm, 30 * mm, 30 * mm, 30 * mm])
        sty = base_tbl + [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")])]
        for i, r in enumerate(rows[1:], start=1):
            if r[2] == "DANGER":
                sty.append(("TEXTCOLOR", (2, i), (2, i), colors.HexColor("#dc2626")))
        t.setStyle(TableStyle(sty)); st.append(t)
        if len(ev) > 40:
            st.append(Paragraph(f"Showing the first 40 of {len(ev)} events. Export the CSV for the full log.", small))

    # calibration + scoring config
    cal = summary.get("calibration")
    st.append(Paragraph("Calibration &amp; scoring configuration", h2))
    cal_rows = [["Parameter", "Value"]]
    if cal:
        cal_rows += [["Open-eye EAR", cal["open_ear"]], ["EAR threshold", cal["ear_threshold"]],
                     ["Resting MAR", cal["rest_mar"]], ["MAR threshold", cal["mar_threshold"]],
                     ["Yaw / pitch baseline (deg)", f"{cal['yaw_baseline']} / {cal['pitch_baseline']}"]]
    else:
        cal_rows.append(["Calibration", "not used (fixed thresholds)"])
    w = settings
    cal_rows += [["Score weights (drowsy / yawn / distract / face lost)",
                  f"{w.score_w_drowsiness:g} / {w.score_w_yawning:g} / {w.score_w_distraction:g} / {w.score_w_face_lost:g}"],
                 ["DANGER multiplier; per-second DANGER / WARNING", f"x{w.score_danger_mult:g}; {w.score_w_danger_sec:g} / {w.score_w_warning_sec:g}"],
                 ["Normalisation", f"per {w.score_ref_minutes:g} min" if w.score_normalize else "off"]]
    ct = Table([[str(a), str(b)] for a, b in cal_rows], colWidths=[95 * mm, 75 * mm], repeatRows=1)
    ct.setStyle(TableStyle(base_tbl + [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0"))]))
    st += [ct, Spacer(1, 6),
           Paragraph("Scores are recomputed with the scoring weights shown above, so reports reflect your current configuration.", small)]
    doc.build(st, onFirstPage=chrome, onLaterPages=chrome)
    return out.getvalue()
