import pandas as pd
from config import Settings
from src.analytics.demo_data import seed_demo, clear_demo
from src.analytics.event_logger import load_events
from src.analytics.report_pdf import build_session_pdf
from src.analytics.session_report import load_summary_dicts, load_summaries


def test_demo_seed_pdf_and_scores(tmp_path):
    log, rep = tmp_path / "events.csv", tmp_path / "reports"
    seed_demo(6, log_path=log, report_dir=rep)
    dicts = load_summary_dicts(rep)
    assert len(dicts) == 6
    ev = load_events(log)
    s = Settings()
    sid = dicts[-1]["session_id"]
    pdf = build_session_pdf(dicts[-1], ev[ev.session_id == sid], s)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 10_000
    # no-event session also renders
    d0 = dict(dicts[0]); d0["counts"] = {}; d0["total_events"] = 0
    assert build_session_pdf(d0, pd.DataFrame(), s)[:5] == b"%PDF-"
    df = load_summaries(rep, s)
    assert df["score"].between(0, 100).all() and len(df) == 6
    s2 = Settings(); s2.score_w_drowsiness = 40                       # custom weights change scores
    assert load_summaries(rep, s2)["score"].mean() < df["score"].mean()
    assert clear_demo(log, rep) == 6 and len(load_events(log)) == 0
