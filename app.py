"""Receipts - Streamlit UI.  Run:  python -m streamlit run app.py"""

from __future__ import annotations

import html
from datetime import date

import pandas as pd
import streamlit as st

from receipts.config import bundled_meetings, make_receipts
from receipts.engine import Receipts, Report
from receipts.extract import Meeting
from receipts.models import LABELS, FlagState, Severity
from receipts.normalize import MONEY_METRICS, show

st.set_page_config(page_title="Receipts — founder claim memory", page_icon="🧾", layout="wide")

CSS = """
<style>
.block-container {padding-top: 1.6rem;}
.card {border-radius: 10px; padding: 14px 16px; margin: 0 0 6px 0; border: 1px solid #e5e7eb;
       border-left: 6px solid #9ca3af; background: #fff;}
.card.high {border-left-color: #dc2626; background: #fef2f2;}
.card.medium {border-left-color: #d97706; background: #fffbeb;}
.card.info {border-left-color: #2563eb; background: #eff6ff;}
.card.ok {border-left-color: #16a34a; background: #f0fdf4;}
.card.muted {border-left-color: #9ca3af; background: #f9fafb; opacity: .85;}
.card h4 {margin: 0 0 4px 0; font-size: 1.02rem;}
.badge {display:inline-block; font-size:.72rem; font-weight:700; letter-spacing:.04em; padding:2px 8px;
        border-radius:999px; margin-right:6px; text-transform:uppercase;}
.b-high{background:#dc2626;color:#fff}.b-medium{background:#d97706;color:#fff}.b-info{background:#2563eb;color:#fff}
.b-ok{background:#16a34a;color:#fff}.b-muted{background:#6b7280;color:#fff}
.receipt {font-size:.86rem; margin:6px 0 0 0; padding:6px 10px; background:rgba(255,255,255,.7);
          border:1px dashed #d1d5db; border-radius:6px;}
.receipt b {font-family: ui-monospace, monospace;}
.now {font-size:.9rem; margin-top:6px}
.ask {font-size:.86rem; margin-top:8px; color:#374151}
.memnote {font-size:.84rem; margin-top:8px; color:#6d28d9; font-weight:600}
.stateless {border:2px dashed #9ca3af; border-radius:10px; padding:14px; background:#f9fafb; font-size:1rem}
.trust {font-size:2.4rem; font-weight:800; line-height:1}
.hero {font-size:1.05rem; color:#4b5563; margin-top:-8px}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------- state
@st.cache_resource(show_spinner=False)
def get_receipts(prefer_cache: bool) -> Receipts:
    return make_receipts(prefer_cache=prefer_cache)


def S():
    ss = st.session_state
    ss.setdefault("reports", [])  # list[Report] in the order they were run
    ss.setdefault("processed", set())
    ss.setdefault("feedback_done", {})  # flag.id -> verdict
    ss.setdefault("learning_curve", [])
    return ss


ss = S()
MEETINGS = bundled_meetings()
BY_ID = {m.meeting_id: m for m in MEETINGS}

# ----------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("## 🧾 Receipts")
    st.caption("Remembers every claim a founder ever made — and notices when the story changes.")
    memory_on = st.toggle("Hindsight memory", value=True, help="Turn off to see a normal, memory-less assistant.")
    prefer_cache = st.toggle("Use reviewed extractions for bundled meetings", value=False,
                             help="On: skip the LLM for the 11 demo transcripts (fast, deterministic). "
                                  "Off: the LLM extracts claims live.")
    R = get_receipts(prefer_cache)
    llm_label = R.llm.label if R.llm else "none (rules fallback)"
    st.markdown(f"**Memory:** {R.ledger.memory.name}  \n**LLM:** {llm_label}")
    st.markdown(f"Banks: `{R.ledger.ledger_bank}` · `{R.ledger.brain_bank}`")

    st.divider()
    st.markdown("**Pipeline history**")
    dates = sorted({m.date for m in MEETINGS})
    until = st.select_slider("Remember all meetings before", options=dates + ["(all)"],
                             value="2026-04-08" if "2026-04-08" in dates else dates[len(dates) // 2])
    if st.button("⏩ Load history into memory", use_container_width=True):
        todo = [m for m in MEETINGS if (until == "(all)" or m.date < until) and m.meeting_id not in ss.processed]
        bar = st.progress(0.0, text="Retaining meetings into Hindsight…")
        for i, m in enumerate(todo, 1):
            rep = R.process(m, memory_on=True)
            ss.processed.add(m.meeting_id)
            ss.reports.append(rep)
            ss.learning_curve.append({"meeting": f"{m.date} {m.company}", "open": len(rep.open_flags),
                                      "suppressed": len(rep.suppressed)})
            bar.progress(i / len(todo), text=f"{m.date} · {m.company}")
        st.success(f"Remembered {len(todo)} meeting(s).")
    if st.button("🗑️ Reset memory", use_container_width=True):
        R.ledger.reset()
        for k in ["reports", "processed", "feedback_done", "learning_curve"]:
            del ss[k]
        st.rerun()

    st.divider()
    st.markdown("**Founder trust**")
    if memory_on:
        for company in sorted({m.company for m in MEETINGS}):
            if not any(r.meeting.company == company for r in ss.reports):
                continue
            t = R.trust(company)
            color = {"High": "🟢", "Medium": "🟠", "Low": "🔴"}[t.grade]
            st.markdown(f"{color} **{company}** — {t.score}/100")
    else:
        st.caption("Memory is off: nothing to score.")


# ----------------------------------------------------------------- render helpers
def esc(s: str) -> str:
    return html.escape(s or "")


def receipt_html(claims) -> str:
    return "".join(
        f'<div class="receipt">🧾 <b>{esc(c.said_on)}</b> · {esc(c.founder or c.company)}'
        f'{" (" + esc(c.company) + ")" if c.founder else ""}: “{esc(c.quote)}”</div>'
        for c in claims
    )


def flag_card(f, idx: str):
    if f.state == FlagState.SUPPRESSED:
        cls, badge = "muted", "remembered"
    elif f.state == FlagState.CONSISTENT:
        cls, badge = "ok", "consistent"
    else:
        cls, badge = f.severity.value, f.severity.value
    body = (
        f'<div class="card {cls}"><h4><span class="badge b-{cls}">{badge}</span>{esc(f.title)}</h4>'
        f'<div>{esc(f.detail)}</div>'
        f'<div class="now">🗣️ <b>Today ({esc(f.claim.said_on)}):</b> “{esc(f.claim.quote)}”</div>'
        f'{receipt_html(f.receipts)}'
        + (f'<div class="memnote">🧠 {esc(f.memory_note)}</div>' if f.memory_note else "")
        + (f'<div class="ask">❓ <b>Ask next:</b> {esc(f.question)}</div>' if f.question and f.state == FlagState.OPEN else "")
        + "</div>"
    )
    st.markdown(body, unsafe_allow_html=True)
    if f.state == FlagState.OPEN and f.severity != Severity.INFO and memory_on:
        done = ss.feedback_done.get(f.id)
        if done:
            st.caption(f"✔ Retained your verdict: **{done}** — Receipts will use it from now on.")
            return
        note = st.text_input("Founder's explanation", key=f"note-{idx}", label_visibility="collapsed",
                             placeholder="Founder's explanation, if any (e.g. support team was outsourced)")
        c1, c2, c3 = st.columns(3)
        if c1.button("🚩 Real", key=f"real-{idx}", use_container_width=True, help="Confirmed red flag"):
            R.give_feedback(f, "real", today=f.claim.said_on)
            ss.feedback_done[f.id] = "real red flag"
            st.rerun()
        if c2.button("💬 Explained", key=f"exp-{idx}", use_container_width=True,
                     help="The founder gave a good reason (type it above)"):
            R.give_feedback(f, "explained", note, today=f.claim.said_on)
            ss.feedback_done[f.id] = "explained"
            st.rerun()
        if c3.button("🔕 Noise", key=f"noise-{idx}", use_container_width=True, help="False alarm"):
            R.give_feedback(f, "noise", today=f.claim.said_on)
            ss.feedback_done[f.id] = "false alarm"
            st.rerun()


def memory_ops(report: Report):
    if not report.ops:
        st.caption("No memory calls — memory is off. This assistant only sees today's meeting.")
        return
    rec = [o for o in report.ops if o.op == "recall"]
    ret = [o for o in report.ops if o.op == "retain"]
    st.caption(f"🧠 {len(rec)} recall · {len(ret)} retain calls to {R.ledger.memory.name} "
               f"in {report.seconds:.1f}s · claims extracted by {report.extractor}")
    with st.expander("Show every memory call"):
        st.dataframe(pd.DataFrame([{"op": o.op, "bank": o.bank, "what": o.detail[:140], "hits": o.results,
                                    "ms": o.ms} for o in report.ops]), use_container_width=True, hide_index=True)


def show_report(report: Report, key: str):
    m = report.meeting
    st.markdown(f"### {m.company} · {m.title} · {m.date}")
    if not report.memory_on:
        st.markdown(f'<div class="stateless">🤖 <b>Memory-less assistant:</b> {esc(report.summary)}</div>',
                    unsafe_allow_html=True)
        st.write("")
        st.caption(f"It extracted {len(report.claims)} claims but has nothing to compare them with.")
        memory_ops(report)
        return
    n_open = len(report.open_flags)
    (st.error if n_open else st.success)(report.summary)
    for i, f in enumerate(report.flags):
        if f.state != FlagState.CONSISTENT:
            flag_card(f, f"{key}-{i}")
    ok = report.consistent
    if ok:
        with st.expander(f"✅ {len(ok)} claim(s) match earlier meetings"):
            for i, f in enumerate(ok):
                flag_card(f, f"{key}-ok-{i}")
    with st.expander(f"📋 All {len(report.claims)} claims extracted from this meeting"):
        st.dataframe(pd.DataFrame([{"metric": LABELS[c.metric], "said": c.value_text,
                                    "normalised": show(c.metric, c.value) if c.value is not None else c.status,
                                    "quote": c.quote} for c in report.claims]),
                     use_container_width=True, hide_index=True)
    memory_ops(report)


# ----------------------------------------------------------------- main
st.markdown("# 🧾 Receipts")
st.markdown('<div class="hero">Founders tell a slightly different story in every meeting. '
            'Receipts remembers all of them — with the quote and the date.</div>', unsafe_allow_html=True)
st.write("")

tab_meet, tab_lie, tab_time, tab_learn = st.tabs(
    ["🎙️ Analyse a meeting", "🕵️ Try to fool it", "📈 Founder timeline", "🧠 What it learned"])

with tab_meet:
    left, right = st.columns([1, 1.35], gap="large")
    with left:
        options = {f"{m.date} · {m.company} · {m.title}{'  ✓' if m.meeting_id in ss.processed else ''}": m.meeting_id
                   for m in MEETINGS}
        default = next((i for i, (_, mid) in enumerate(options.items()) if mid == "2026-04-08_kirana-cloud"), 0)
        choice = st.selectbox("Meeting transcript", list(options), index=default)
        meeting = BY_ID[options[choice]]
        with st.expander("Or paste a new transcript"):
            pasted = st.text_area("Transcript (optional header: company / founder / date / title)", height=160,
                                  placeholder="---\ncompany: Kirana Cloud\nfounder: Rohan Mehta\ndate: 2026-06-10\n"
                                              "title: Follow-up\n---\nROHAN: We're at ₹45 lakh MRR...")
            if pasted.strip():
                meeting = Meeting.parse(pasted)
        st.markdown(f"**{meeting.founder}** ({meeting.company}) · {meeting.date}")
        st.text_area("Transcript", meeting.transcript, height=420, disabled=True, label_visibility="collapsed")
        run = st.button(f"🔍 Analyse with memory {'ON' if memory_on else 'OFF'}", type="primary",
                        use_container_width=True)
    with right:
        if run:
            with st.spinner("Listening → recalling receipts → checking…"):
                rep = R.process(meeting, memory_on=memory_on)
            if memory_on:
                ss.processed.add(meeting.meeting_id)
                ss.reports.append(rep)
                ss.learning_curve.append({"meeting": f"{meeting.date} {meeting.company}",
                                          "open": len(rep.open_flags), "suppressed": len(rep.suppressed)})
            ss["current"] = rep
        if "current" in ss:
            show_report(ss["current"], "cur")
        else:
            st.info("Pick a meeting and press **Analyse**. Tip: load history first (sidebar), then analyse the "
                    "8 April Kirana Cloud call with memory OFF and then ON.")

with tab_lie:
    st.markdown("#### Pretend to be the founder. Say something. See if it catches you.")
    companies = sorted({m.company for m in MEETINGS})
    c1, c2 = st.columns([1, 1])
    company = c1.selectbox("You are the founder of", companies, index=companies.index("Kirana Cloud"))
    founder = next(m.founder for m in MEETINGS if m.company == company)
    when = c2.date_input("Date of this conversation", value=date(2026, 6, 1))
    examples = {
        "Kirana Cloud": "Honestly we've only raised about ₹2 crore so far, and we have 24 months of runway.",
        "MediLoop": "We've raised ₹5 crore so far. The BlinkMart pilot is going well.",
        "GreenGrid Energy": "We're at 140 factories and doing ₹33 lakh a month.",
    }
    statement = st.text_area("What the founder says", value=examples.get(company, ""), height=90)
    if st.button("🕵️ Check this statement", type="primary"):
        live = Meeting(meeting_id=f"live-{when.isoformat()}-{abs(hash(statement)) % 10_000}", company=company,
                       founder=founder, date=when.isoformat(), title="Live statement",
                       transcript=f"{founder.split()[0].upper()}: {statement}")
        with st.spinner("Checking against everything they've said before…"):
            rep = R.process(live, memory_on=memory_on)
        if memory_on:
            ss.reports.append(rep)
        if not rep.claims:
            st.warning("I couldn't find a checkable claim (numbers, customers, team, funding, runway, churn).")
        else:
            show_report(rep, "lie")

with tab_time:
    companies = sorted({r.meeting.company for r in ss.reports}) or sorted({m.company for m in MEETINGS})
    company = st.selectbox("Company", companies, key="tl-company")
    if memory_on:
        t = R.trust(company)
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(f'<div class="trust">{t.score}</div>Trust score / 100 · <b>{t.grade}</b>',
                    unsafe_allow_html=True)
        c2.metric("Unexplained high flags", t.open_high)
        c3.metric("Explained changes", t.explained)
        c4.metric("Confirmed red flags", t.confirmed)

    numeric = ["monthly_revenue", "active_customers", "team_size", "runway_months", "funding_raised_total",
               "churn_monthly_pct"]
    cols = st.columns(3)
    for i, metric in enumerate(numeric):
        history = [c for c in R.timeline(company, metric) if c.value is not None]
        if not history:
            continue
        with cols[i % 3]:
            st.markdown(f"**{LABELS[metric]}**")
            scale = 1e5 if metric in MONEY_METRICS else 1
            df = pd.DataFrame({"date": [pd.to_datetime(c.said_on) for c in history],
                               ("₹ lakh" if scale == 1e5 else LABELS[metric]): [c.value / scale for c in history]})
            st.line_chart(df.set_index("date"), height=180)
    for metric in ("named_customer", "cofounder"):
        subjects = {c.subject for r in ss.reports for c in r.claims if c.company == company and c.metric == metric}
        for subject in sorted(s for s in subjects if s):
            hist = R.timeline(company, metric, subject)
            if hist:
                st.markdown(f"**{LABELS[metric]} — {subject}:** " + " → ".join(
                    f"`{c.status}` ({c.said_on})" for c in hist))

    st.divider()
    st.markdown("#### Ask Receipts (Hindsight `reflect`)")
    q = st.selectbox("Question", [
        f"How has {company}'s story changed over time, and how reliable is the founder?",
        f"What has {company} said about its customers?",
        "Which startups in my pipeline mention BlinkMart, and do their stories agree?",
        "Which founders gave explanations I accepted, and what were they?",
    ])
    custom = st.text_input("…or ask your own")
    if st.button("Ask"):
        with st.spinner("Reflecting over everything in memory…"):
            st.markdown(R.ask(custom or q))

with tab_learn:
    st.markdown("#### What Receipts learned from you")
    fbs = R.ledger.all_feedback() if memory_on else []
    if not fbs:
        st.info("No verdicts yet. Mark a flag as real / explained / false alarm and it shows up here — and changes "
                "what Receipts flags next time.")
    else:
        st.dataframe(pd.DataFrame([{"date": f.given_on, "company": f.company, "metric": LABELS[f.metric],
                                    "verdict": f.verdict, "note": f.note} for f in fbs]),
                     use_container_width=True, hide_index=True)
        focus = R.ledger.analyst_focus()
        if focus:
            st.markdown("**You care most about:** " + ", ".join(
                f"{LABELS[m]} ({n} confirmed)" for m, n in focus.most_common()) +
                " — medium alerts on these are now raised to high.")
    if ss.learning_curve:
        st.markdown("#### Alerts per meeting")
        df = pd.DataFrame(ss.learning_curve)
        st.bar_chart(df.set_index("meeting")[["open", "suppressed"]], height=260)
        st.caption("`suppressed` = alerts Receipts did not raise again because you had already explained them.")
