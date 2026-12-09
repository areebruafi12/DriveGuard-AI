import streamlit as st

from config import Settings
from dashboard.theme import header
from src.alerts.workflows import ACTIONS, TRIGGERS, SEV_RANK, Rule, WorkflowConfig, WorkflowEngine

HELP = {
    "STATUS_DANGER": "fires when overall status becomes DANGER (any cause)",
    "ANY": "any incident",
}


def render():
    header("Alert Workflows", "Decide who gets notified, when and how — emergency escalation rules")
    if "wf_cfg" not in st.session_state:
        st.session_state["wf_cfg"] = WorkflowConfig.load()
    cfg: WorkflowConfig = st.session_state["wf_cfg"]
    ch = cfg.channels

    st.markdown("### Channels")
    st.caption("External channels are **off by default**. Nothing leaves this computer unless you enable and configure one. "
               "The SMTP password is read from an environment variable and never written to disk.")
    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown("**Webhook** (Slack / Discord / Teams / custom)")
            ch.webhook_enabled = st.toggle("Enable webhook", ch.webhook_enabled)
            ch.webhook_url = st.text_input("Webhook URL", ch.webhook_url, placeholder="https://hooks.slack.com/services/…",
                                           type="password")
    with c2:
        with st.container(border=True):
            st.markdown("**Email (SMTP)**")
            ch.email_enabled = st.toggle("Enable email", ch.email_enabled)
            a, b = st.columns([3, 1])
            ch.smtp_host = a.text_input("SMTP host", ch.smtp_host, placeholder="smtp.gmail.com")
            ch.smtp_port = int(b.number_input("Port", 1, 65535, ch.smtp_port))
            a, b = st.columns(2)
            ch.smtp_user = a.text_input("SMTP user", ch.smtp_user)
            ch.smtp_password_env = b.text_input("Password env var", ch.smtp_password_env)
            ch.smtp_ssl = st.checkbox("Use SSL (port 465)", ch.smtp_ssl)
            ch.email_from = st.text_input("From", ch.email_from)
            ch.email_to = st.text_input(
               "To (comma-separated)",
              ch.email_to,
              placeholder="family@example.com, fleet@example.com"
            )
    st.markdown("### Rules")
    st.caption("A rule fires when **count** matching incidents happen within **window**; **cooldown** prevents repeat notifications.")
    for i, r in enumerate(list(cfg.rules)):
        with st.expander(f"{'🟢' if r.enabled else '⚪'}  {r.name}  ·  {r.trigger}  ·  {', '.join(r.actions) or 'no actions'}"):
            a, b, c = st.columns([2, 2, 1])
            r.name = a.text_input("Name", r.name, key=f"n{i}")
            r.trigger = b.selectbox("Trigger", TRIGGERS, TRIGGERS.index(r.trigger) if r.trigger in TRIGGERS else 0,
                                    key=f"t{i}", help=HELP.get(r.trigger, "fires when this event starts"))
            r.enabled = c.toggle("Enabled", r.enabled, key=f"e{i}")
            a, b, c, d = st.columns(4)
            r.min_severity = a.selectbox("Min severity", list(SEV_RANK), list(SEV_RANK).index(r.min_severity), key=f"s{i}")
            r.count = int(b.number_input("Count", 1, 20, r.count, key=f"c{i}"))
            r.window_s = float(c.number_input("Window (s)", 10.0, 7200.0, float(r.window_s), 10.0, key=f"w{i}"))
            r.cooldown_s = float(d.number_input("Cooldown (s)", 0.0, 7200.0, float(r.cooldown_s), 10.0, key=f"d{i}"))
            r.actions = st.multiselect("Actions", ACTIONS, [a for a in r.actions if a in ACTIONS], key=f"a{i}")
            if st.button("🗑 Delete rule", key=f"del{i}"):
                cfg.rules.pop(i)
                st.rerun()

    b = st.columns([1, 1, 1, 3])
    if b[0].button("➕ Add rule"):
        cfg.rules.append(Rule(f"Rule {len(cfg.rules) + 1}"))
        st.rerun()
    if b[1].button("💾 Save workflows", type="primary"):
        cfg.save()
        st.success("Saved. Applies to the next monitoring session.")
    if b[2].button("🧪 Send test"):
        s = Settings.load()
        res = WorkflowEngine(cfg, async_delivery=False).send_test({"driver_name": s.driver_name, "vehicle_id": s.vehicle_id})
        st.code(res["delivery"])
    if st.button("↺ Reload from disk"):
        st.session_state.pop("wf_cfg")
        st.rerun()
