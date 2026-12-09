"""Configurable alert workflows: rules (trigger + threshold + cooldown) -> actions.

Actions: toast (dashboard), sound (local alarm), webhook (JSON POST, Slack/Discord/Teams-style), email (SMTP).
External channels are OFF by default and only used when explicitly enabled and configured.
Every fired notification is appended to data/logs/notifications.csv.
"""
import csv
import json
import os
import smtplib
import threading
import urllib.request
from collections import deque
from dataclasses import dataclass, field, asdict
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

from config import WORKFLOW_PATH, NOTIF_LOG_PATH
from src.monitoring.safety_engine import EVENT_TYPES

SEV_RANK = {"WARNING": 1, "DANGER": 2}
TRIGGERS = EVENT_TYPES + ["STATUS_DANGER", "ANY"]
ACTIONS = ["toast", "sound", "webhook", "email"]
LOG_COLUMNS = ["timestamp", "session_id", "rule", "kind", "severity", "message", "actions", "delivery"]


@dataclass
class Incident:
    kind: str            # event type, or STATUS_DANGER
    severity: str        # WARNING | DANGER
    message: str
    ts: float
    session_id: str = ""


@dataclass
class Rule:
    name: str
    trigger: str = "DROWSINESS"
    min_severity: str = "WARNING"
    count: int = 1                  # fire when >= count matching incidents ...
    window_s: float = 600.0         # ... inside this window
    cooldown_s: float = 60.0        # min seconds between firings
    actions: List[str] = field(default_factory=lambda: ["toast"])
    enabled: bool = True


@dataclass
class Channels:
    webhook_enabled: bool = False
    webhook_url: str = ""
    email_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_ssl: bool = False
    smtp_user: str = ""
    smtp_password_env: str = "DRIVEGUARD_SMTP_PASSWORD"   # password is read from this env var, never stored
    email_from: str = ""
    email_to: str = ""              # comma separated


def default_rules() -> List[Rule]:
    return [
        Rule("Drowsiness alarm", "DROWSINESS", "DANGER", 1, 600, 30, ["toast", "sound"]),
        Rule("Repeated yawning", "YAWNING", "WARNING", 3, 600, 300, ["toast"]),
        Rule("Critical status", "STATUS_DANGER", "DANGER", 1, 600, 120, ["toast", "sound", "webhook", "email"]),
        Rule("Face lost", "FACE_LOST", "WARNING", 1, 600, 60, ["toast"]),
    ]


@dataclass
class WorkflowConfig:
    channels: Channels = field(default_factory=Channels)
    rules: List[Rule] = field(default_factory=default_rules)

    @classmethod
    def load(cls, path: Path = WORKFLOW_PATH) -> "WorkflowConfig":
        cfg = cls()
        path = Path(path)
        if path.exists():
            try:
                d = json.loads(path.read_text())
                ch = {k: v for k, v in d.get("channels", {}).items() if k in Channels.__dataclass_fields__}
                cfg.channels = Channels(**ch)
                cfg.rules = [Rule(**{k: v for k, v in r.items() if k in Rule.__dataclass_fields__})
                             for r in d.get("rules", [])]
            except Exception:
                pass
        return cfg

    def save(self, path: Path = WORKFLOW_PATH) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"channels": asdict(self.channels),
                                    "rules": [asdict(r) for r in self.rules]}, indent=2))


class WorkflowEngine:
    def __init__(self, config: Optional[WorkflowConfig] = None, log_path: Path = NOTIF_LOG_PATH,
                 async_delivery: bool = True):
        self.cfg = config or WorkflowConfig()
        self.log_path = Path(log_path)
        self.async_delivery = async_delivery
        self._hist = {}
        self._last_fired = {}
        self._log_lock = threading.Lock()

    @classmethod
    def from_file(cls, **kw) -> "WorkflowEngine":
        return cls(WorkflowConfig.load(), **kw)

    # ---------- rule matching ----------
    @staticmethod
    def _matches(rule: Rule, inc: Incident) -> bool:
        return (rule.enabled and rule.trigger in (inc.kind, "ANY")
                and SEV_RANK.get(inc.severity, 1) >= SEV_RANK.get(rule.min_severity, 1))

    def handle(self, inc: Incident, ctx: Optional[dict] = None) -> List[dict]:
        fired = []
        for rule in self.cfg.rules:
            if not self._matches(rule, inc):
                continue
            h = self._hist.setdefault(rule.name, deque())
            h.append(inc.ts)
            while h and inc.ts - h[0] > rule.window_s:
                h.popleft()
            if len(h) < max(rule.count, 1):
                continue
            if inc.ts - self._last_fired.get(rule.name, -1e18) < rule.cooldown_s:
                continue
            self._last_fired[rule.name] = inc.ts
            h.clear()
            note = {"ts": inc.ts, "rule": rule.name, "kind": inc.kind, "severity": inc.severity,
                    "message": inc.message, "actions": list(rule.actions), "session_id": inc.session_id,
                    "delivery": ""}
            self._dispatch(note, ctx or {})
            fired.append(note)
        return fired

    # ---------- delivery ----------
    def _dispatch(self, note: dict, ctx: dict):
        if self.async_delivery:
            threading.Thread(target=self._deliver, args=(note, ctx), daemon=True).start()
        else:
            self._deliver(note, ctx)

    @staticmethod
    def format_text(note: dict, ctx: dict) -> str:
        when = datetime.fromtimestamp(note["ts"]).strftime("%Y-%m-%d %H:%M:%S")
        return (f"[DriveGuard AI] {note['severity']}: {note['message']} "
                f"| driver: {ctx.get('driver_name', '-')} | vehicle: {ctx.get('vehicle_id', '-')} | {when}")

    def _deliver(self, note: dict, ctx: dict):
        results = []
        text = self.format_text(note, ctx)
        for action in note["actions"]:
            if action == "webhook":
                results.append("webhook:" + self._send_webhook(note, text, ctx))
            elif action == "email":
                results.append("email:" + self._send_email(note, text, ctx))
            else:
                results.append(f"{action}:ok")
        note["delivery"] = "; ".join(results)
        self._log(note)

    def _send_webhook(self, note, text, ctx) -> str:
        ch = self.cfg.channels
        if not (ch.webhook_enabled and ch.webhook_url):
            return "skipped(not configured)"
        if urlparse(ch.webhook_url).scheme not in ("http", "https"):
            return "failed(url must be http/https)"
        body = json.dumps({"text": text, "content": text, "rule": note["rule"], "event": note["kind"],
                           "severity": note["severity"], "message": note["message"],
                           "session_id": note.get("session_id", ""),
                           "driver": ctx.get("driver_name", ""), "vehicle": ctx.get("vehicle_id", ""),
                           "timestamp": datetime.fromtimestamp(note["ts"]).isoformat(timespec="seconds")}).encode()
        try:
            req = urllib.request.Request(ch.webhook_url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as r:
                return f"ok({r.status})"
        except Exception as e:
            return f"failed({type(e).__name__})"

    
    def _send_email(self, note, text, ctx) -> str:
        ch = self.cfg.channels
        recipients = [x.strip() for x in ch.email_to.split(",") if x.strip()]

        if not (ch.email_enabled and ch.smtp_host and recipients):
            return "skipped(not configured)"

        kind = note.get("kind", "UNKNOWN")
        severity = note.get("severity", "WARNING")
        driver = ctx.get("driver_name", "-")
        vehicle = ctx.get("vehicle_id", "-")
        when = datetime.fromtimestamp(note["ts"]).strftime("%d-%b-%Y %I:%M:%S %p")

        alerts = {
            "DROWSINESS": (
                "DRIVER DROWSINESS DETECTED",
                "The driver appears to be sleeping or showing signs of drowsiness.",
                "Please alert the driver and ensure the vehicle is stopped safely."
            ),
            "YAWNING": (
                "DRIVER FATIGUE WARNING",
                "Repeated yawning has been detected. This may indicate driver fatigue.",
                "Please advise the driver to take a break."
            ),
            "DISTRACTION": (
                "DRIVER DISTRACTION DETECTED",
                "The driver appears to be distracted or looking away from the road.",
                "Please remind the driver to focus on the road."
            ),
            "FACE_LOST": (
                "DRIVER FACE NOT DETECTED",
                "The driver's face is not visible to the monitoring system.",
                "Please check the camera position and driver visibility."
            ),
            "STATUS_DANGER": (
                "CRITICAL DRIVER SAFETY ALERT",
                note.get("message", "A critical safety condition was detected."),
                "Immediate attention is required."
            ),
            "TEST": (
                "TEST NOTIFICATION",
                "This is a test email from DriveGuard AI.",
                "No real safety incident has been detected."
            )
        }

        title, description, action = alerts.get(
            kind,
            ("DRIVER SAFETY ALERT", note.get("message", "Safety event detected."),
             "Please check the driver.")
        )

        msg = EmailMessage()
        msg["Subject"] = f"[DriveGuard] {severity}: {title}"
        msg["From"] = ch.email_from or ch.smtp_user
        msg["To"] = ", ".join(recipients)

        body = f"""
🚨 DRIVEGUARD AI - DRIVER SAFETY ALERT

Alert: {title}
Severity: {severity}

Driver Details
--------------
Driver: {driver}
Vehicle: {vehicle}
Event: {kind}
Time: {when}

What happened?
--------------
{description}

Recommended Action
------------------
{action}

This notification was automatically generated
by the DriveGuard AI Monitoring System.

Drive safely.
"""

        msg.set_content(body)

        try:
            smtp = smtplib.SMTP_SSL(ch.smtp_host, ch.smtp_port, timeout=10) if ch.smtp_ssl \
                else smtplib.SMTP(ch.smtp_host, ch.smtp_port, timeout=10)

            with smtp:
                if not ch.smtp_ssl:
                    smtp.starttls()
                if ch.smtp_user:
                    smtp.login(ch.smtp_user, os.environ.get(ch.smtp_password_env, ""))
                smtp.send_message(msg)

            return "ok"
        except Exception as e:
            return f"failed({type(e).__name__})"


    def send_test(self, ctx: Optional[dict] = None) -> dict:
        """Synchronously push a test incident through the enabled channels."""
        import time
        note = {"ts": time.time(), "rule": "TEST", "kind": "TEST", "severity": "WARNING",
                "message": "Test notification from DriveGuard AI", "actions": ["webhook", "email"],
                "session_id": "", "delivery": ""}
        self._deliver(note, ctx or {})
        return note

    def _log(self, note: dict):
        with self._log_lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.log_path.exists()
            with open(self.log_path, "a", newline="") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(LOG_COLUMNS)
                w.writerow([datetime.fromtimestamp(note["ts"]).strftime("%Y-%m-%d %H:%M:%S"),
                            note.get("session_id", ""), note["rule"], note["kind"], note["severity"],
                            note["message"], "+".join(note["actions"]), note["delivery"]])


def load_notifications(path: Path = NOTIF_LOG_PATH):
    import pandas as pd
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=LOG_COLUMNS)
    df = pd.read_csv(path)
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df
