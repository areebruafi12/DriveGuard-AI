import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import smtplib

from src.alerts.workflows import (Incident, Rule, Channels, WorkflowConfig, WorkflowEngine,
                                  load_notifications)


def engine(tmp_path, rules, channels=None):
    return WorkflowEngine(WorkflowConfig(channels or Channels(), rules), tmp_path / "n.csv", async_delivery=False)


def test_severity_and_trigger_filter(tmp_path):
    e = engine(tmp_path, [Rule("r", "DROWSINESS", "DANGER")])
    assert e.handle(Incident("YAWNING", "WARNING", "x", 0)) == []
    assert e.handle(Incident("DROWSINESS", "WARNING", "x", 0)) == []
    assert len(e.handle(Incident("DROWSINESS", "DANGER", "x", 0))) == 1


def test_count_window_and_cooldown(tmp_path):
    e = engine(tmp_path, [Rule("yawns", "YAWNING", "WARNING", count=3, window_s=100, cooldown_s=50)])
    fire = lambda t: len(e.handle(Incident("YAWNING", "WARNING", "y", t)))
    assert [fire(0), fire(10), fire(20)] == [0, 0, 1]          # third yawn fires
    assert [fire(30), fire(40), fire(45)] == [0, 0, 0]         # cooldown blocks
    # incidents during cooldown still count: yawns at 30/40/45 are inside the window at t=100
    assert [fire(100), fire(110), fire(120)] == [1, 0, 0]
    e2 = engine(tmp_path, [Rule("w", "YAWNING", count=3, window_s=30)])
    assert [len(e2.handle(Incident("YAWNING", "WARNING", "y", t))) for t in (0, 20, 40, 60)] == [0, 0, 0, 0]


def test_disabled_rule(tmp_path):
    e = engine(tmp_path, [Rule("r", "ANY", enabled=False)])
    assert e.handle(Incident("DROWSINESS", "DANGER", "x", 0)) == []


def test_webhook_delivery_and_log(tmp_path):
    got = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200); self.end_headers()
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ch = Channels(webhook_enabled=True, webhook_url=f"http://127.0.0.1:{srv.server_port}/hook")
    e = engine(tmp_path, [Rule("crit", "STATUS_DANGER", "DANGER", actions=["toast", "webhook"])], ch)
    notes = e.handle(Incident("STATUS_DANGER", "DANGER", "DROWSINESS: eyes closed", 1_700_000_000, "S1"),
                     {"driver_name": "Asha", "vehicle_id": "V7"})
    srv.shutdown()
    assert got and got[0]["severity"] == "DANGER" and "Asha" in got[0]["text"]
    assert "webhook:ok(200)" in notes[0]["delivery"]
    df = load_notifications(tmp_path / "n.csv")
    assert len(df) == 1 and df.iloc[0]["rule"] == "crit"


def test_unconfigured_channels_are_skipped(tmp_path):
    e = engine(tmp_path, [Rule("r", "ANY", actions=["webhook", "email"])])
    n = e.handle(Incident("DROWSINESS", "DANGER", "x", 0))[0]
    assert "skipped" in n["delivery"]


def test_email_uses_smtp(tmp_path, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, u, p): sent.append(("login", u))
        def send_message(self, m): sent.append(("msg", m["To"], m["Subject"]))

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    ch = Channels(email_enabled=True, smtp_host="smtp.test", smtp_user="u", email_to="a@x.com, b@x.com")
    e = engine(tmp_path, [Rule("r", "ANY", actions=["email"])], ch)
    n = e.handle(Incident("DROWSINESS", "DANGER", "x", 0))[0]
    assert n["delivery"] == "email:ok" and ("msg", "a@x.com, b@x.com", "[DriveGuard] DANGER: DROWSINESS") in sent


def test_config_roundtrip(tmp_path):
    p = tmp_path / "wf.json"
    cfg = WorkflowConfig(); cfg.channels.webhook_url = "http://x"; cfg.rules[0].cooldown_s = 99
    cfg.save(p)
    back = WorkflowConfig.load(p)
    assert back.channels.webhook_url == "http://x" and back.rules[0].cooldown_s == 99
