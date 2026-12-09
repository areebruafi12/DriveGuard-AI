import pandas as pd
import plotly.express as px
import streamlit as st

from config import Settings
from dashboard.theme import C, TYPE_COLORS, header, kpi_row, style_fig, fmt_duration
from src.analytics.event_logger import load_events
from src.analytics.scoring import grade_for
from src.analytics.session_report import load_summaries
from src.monitoring.safety_engine import EVENT_TYPES


def render():
    header("Analytics", "Trends, comparisons and distributions across sessions")
    s = Settings.load()
    sess, ev = load_summaries(settings=s), load_events()
    if sess.empty:
        st.info("No sessions yet. Run a monitoring session or load demo data from the Overview page.")
        return
    t_over, t_trend, t_cmp = st.tabs(["Overview", "Trends", "Compare sessions"])

    with t_over:
        g, gc = grade_for(sess["score"].mean())
        kpi_row([("Avg score", f"{sess['score'].mean():.0f}", g, gc),
                 ("Best / worst", f"{sess['score'].max():.0f} / {sess['score'].min():.0f}", "session scores", None),
                 ("Monitored", fmt_duration(sess["duration_s"].sum()), f"{len(sess)} sessions", None),
                 ("Avg events/hour", f"{sess['events_per_hour'].mean():.1f}", "lower is better", None)])
        st.write("")
        fig = px.line(sess, x="started_at", y="score", markers=True, title="Safety score per session",
                      hover_data=["session_id", "grade"])
        fig.update_traces(line_color=C["accent"])
        for lo, hi, col in [(90, 100, "#22c55e"), (75, 90, "#84cc16"), (60, 75, "#f59e0b"), (0, 60, "#ef4444")]:
            fig.add_hrect(y0=lo, y1=hi, fillcolor=col, opacity=0.07, line_width=0)
        fig.update_yaxes(range=[0, 100])
        st.plotly_chart(style_fig(fig, 340, legend=False), width="stretch")
        c1, c2 = st.columns(2)
        counts = pd.DataFrame({"event_type": EVENT_TYPES, "count": [int(sess[t].sum()) for t in EVENT_TYPES]})
        c1.plotly_chart(style_fig(px.pie(counts, names="event_type", values="count", hole=0.5, color="event_type",
                                         color_discrete_map=TYPE_COLORS, title="Event distribution")), width="stretch")
        stat = sess.melt(id_vars="started_at", value_vars=["NORMAL_s", "WARNING_s", "DANGER_s"],
                         var_name="status", value_name="sec")
        stat["min"] = stat["sec"] / 60
        stat["status"] = stat["status"].str.replace("_s", "")
        c2.plotly_chart(style_fig(px.bar(stat, x="started_at", y="min", color="status", title="Minutes by status",
                                         color_discrete_map={"NORMAL": C["ok"], "WARNING": C["warn"], "DANGER": C["danger"]})),
                        width="stretch")

    with t_trend:
        if ev.empty:
            st.info("No events logged yet.")
        else:
            lo, hi = ev["timestamp"].min().date(), ev["timestamp"].max().date()
            rng = st.date_input("Date range", (lo, hi), min_value=lo, max_value=hi)
            if isinstance(rng, tuple) and len(rng) == 2:
                ev = ev[(ev["timestamp"].dt.date >= rng[0]) & (ev["timestamp"].dt.date <= rng[1])]
            if ev.empty:
                st.info("No events in this range.")
            else:
                ev = ev.assign(hour=ev["timestamp"].dt.hour, day=ev["timestamp"].dt.date.astype(str))
                c1, c2 = st.columns(2)
                heat = ev.groupby(["event_type", "hour"]).size().reset_index(name="n")
                piv = heat.pivot(index="event_type", columns="hour", values="n").reindex(columns=range(24)).fillna(0)
                c1.plotly_chart(style_fig(px.imshow(piv, aspect="auto", color_continuous_scale="Turbo",
                                                    labels=dict(x="Hour of day", y="", color="Events"),
                                                    title="When do events happen? (hour of day)"), 320, legend=False),
                                width="stretch")
                daily = ev.groupby(["day", "event_type"]).size().reset_index(name="n")
                c2.plotly_chart(style_fig(px.bar(daily, x="day", y="n", color="event_type", color_discrete_map=TYPE_COLORS,
                                                 title="Daily events"), 320), width="stretch")
                c3, c4 = st.columns(2)
                c3.plotly_chart(style_fig(px.box(ev, x="event_type", y="duration_s", color="event_type",
                                                 color_discrete_map=TYPE_COLORS, title="Event duration by type (s)"), 320,
                                          legend=False), width="stretch")
                sm = sess.assign(rolling=sess["score"].rolling(3, min_periods=1).mean())
                f = px.line(sm, x="started_at", y=["score", "rolling"], title="Score vs 3-session moving average",
                            color_discrete_sequence=["#64748b", C["accent"]])
                c4.plotly_chart(style_fig(f, 320), width="stretch")

    with t_cmp:
        if len(sess) < 2:
            st.info("Need at least two sessions to compare.")
        else:
            ids = sess["session_id"].tolist()
            a, b = st.columns(2)
            sa = a.selectbox("Session A", ids, index=len(ids) - 2)
            sb = b.selectbox("Session B", ids, index=len(ids) - 1)
            ra, rb = sess[sess.session_id == sa].iloc[0], sess[sess.session_id == sb].iloc[0]
            m = st.columns(4)
            m[0].metric("Score A → B", f"{rb['score']:.0f}", f"{rb['score'] - ra['score']:+.1f} vs A")
            m[1].metric("Events/hour", f"{rb['events_per_hour']:.1f}", f"{rb['events_per_hour'] - ra['events_per_hour']:+.1f}", delta_color="inverse")
            m[2].metric("Danger time (s)", f"{rb['DANGER_s']:.0f}", f"{rb['DANGER_s'] - ra['DANGER_s']:+.0f}", delta_color="inverse")
            m[3].metric("Duration", fmt_duration(rb["duration_s"]), f"{(rb['duration_s'] - ra['duration_s']) / 60:+.0f} min", delta_color="off")
            rows = [{"session": "A: " + sa[-15:], "type": t, "count": ra[t]} for t in EVENT_TYPES] + \
                   [{"session": "B: " + sb[-15:], "type": t, "count": rb[t]} for t in EVENT_TYPES]
            st.plotly_chart(style_fig(px.bar(pd.DataFrame(rows), x="type", y="count", color="session", barmode="group",
                                             title="Events by type", color_discrete_sequence=["#64748b", C["accent"]])),
                            width="stretch")
