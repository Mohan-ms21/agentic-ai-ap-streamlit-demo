
import streamlit as st
import pandas as pd
import json
from pathlib import Path
from datetime import datetime

st.set_page_config(page_title="Agentic AI AP — Demo", layout="wide")

DATA_PATH = Path(__file__).parent / "sample_invoices.json"

def load_invoices():
    with open(DATA_PATH, "r") as f:
        return json.load(f)

def to_df(items):
    rows = []
    for inv in items:
        rows.append({
            "Invoice ID": inv["invoice_id"],
            "Vendor": inv["vendor"],
            "Amount": inv["amount"],
            "Currency": inv["currency"],
            "PO": inv["po"] if inv["po"] else "-",
            "Status": inv["status"],
            "Risk": inv["risk"],
            "Has Exception": "Yes" if inv["exception"] else "No",
        })
    return pd.DataFrame(rows)

def get_invoice(items, invoice_id):
    for inv in items:
        if inv["invoice_id"] == invoice_id:
            return inv
    return None

if "chat" not in st.session_state:
    st.session_state.chat = {}
if "rules" not in st.session_state:
    st.session_state.rules = []

st.sidebar.title("Navigate")
page = st.sidebar.radio(
    "Screens", 
    ["Dashboard", "Invoice Detail", "Rules & Approvals", "Teams Panel"],
    index=0
)

st.sidebar.markdown("---")
st.session_state["agent_mode"] = st.sidebar.toggle("Agent Mode (auto-approve within policy)", value=True)
simulate_crewai = st.sidebar.toggle("Simulate CrewAI agent calls", value=True)
simulate_langgraph = st.sidebar.toggle("Simulate LangGraph orchestration", value=True)

def page_dashboard():
    st.title("📊 Invoice Dashboard")
    st.caption("Overview of invoices, risk, status, and touchless processing rate.")
    items = load_invoices()
    df = to_df(items)
    c1, c2, c3, c4 = st.columns(4)
    touchless = (df["Status"].isin(["Approved", "Paid"]) & (df["Has Exception"] == "No")).mean()
    c1.metric("Touchless %", f"{touchless*100:.0f}%")
    c2.metric("Invoices (Open)", int((~df["Status"].isin(["Paid"])).sum()))
    c3.metric("Avg Risk (Open)", f"{df.loc[df['Status']!='Paid','Risk'].mean():.2f}")
    c4.metric("Total Invoices", len(df))

    st.dataframe(df, use_container_width=True)

    st.markdown("### Run a demo flow")
    picked = st.selectbox("Pick an invoice to process", df["Invoice ID"].tolist())
    if st.button("Run Orchestration (Validation → Fraud → Matching → Approval)"):
        st.success(f"Simulated: Processed invoice {picked} through N3→N4→N5→N7")
        if simulate_langgraph:
            st.json({
                "graph": ["Validation", "Fraud Detection", "Matching", "Approval"],
                "result": {"approved": st.session_state['agent_mode'], "route": "ok" if st.session_state['agent_mode'] else "exception"}
            })

def page_invoice_detail():
    st.title("🧾 Invoice Detail")
    items = load_invoices()
    ids = [inv["invoice_id"] for inv in items]
    inv_id = st.selectbox("Choose invoice", ids, index=0)
    inv = get_invoice(items, inv_id)

    if inv is None:
        st.warning("Invoice not found")
        return

    st.subheader(f"{inv['invoice_id']}  —  {inv['vendor']}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Amount", f"{inv['amount']:.2f} {inv['currency']}")
    c2.metric("PO", inv['po'] if inv['po'] else "-")
    c3.metric("Status", inv['status'])
    c4.metric("Risk", f"{inv['risk']:.2f}")

    st.markdown("#### Lines")
    st.dataframe(pd.DataFrame(inv["lines"]), use_container_width=True)

    st.markdown("#### 🤖 Exception Chat (Agent + Human)")
    chat_key = f"chat_{inv_id}"
    if chat_key not in st.session_state.chat:
        st.session_state.chat[chat_key] = []

    if inv.get("exception"):
        st.info(f"Detected Exception: **{inv['exception']['type']}** — Suggested: {inv['exception']['suggested_fix']}")
    else:
        st.success("No exceptions on this invoice.")

    with st.container():
        for msg in st.session_state.chat[chat_key]:
            role = "🧑 You" if msg["role"] == "user" else "🤖 Agent"
            st.markdown(f"**{role}**: {msg['text']}")

    user_msg = st.text_input("Chat with the Exception Agent", placeholder="e.g., Yes, fix it.", key=f"in_{inv_id}")
    cfix, csend = st.columns([1,2])
    if csend.button("Send", key=f"send_{inv_id}") and user_msg.strip():
        st.session_state.chat[chat_key].append({"role": "user", "text": user_msg.strip()})
        if "yes" in user_msg.lower() and inv.get("exception"):
            fix_text = f"Applied fix for {inv['exception']['type']}. Re-validating... ✅"
            st.session_state.chat[chat_key].append({"role": "agent", "text": fix_text})
            inv["status"] = "Processing"
            inv["exception"] = None
            st.experimental_rerun()
        else:
            st.session_state.chat[chat_key].append({"role": "agent", "text": "Acknowledged. I will proceed per policy."})

    st.markdown("#### 🧠 Agent Trace & Audit")
    st.json({
        "DecisionCards": [
            {"at": datetime.now().isoformat(), "actor": "Validation Pod", "action": "validated"},
            {"at": datetime.now().isoformat(), "actor": "Fraud Pod", "action": "low risk"},
            {"at": datetime.now().isoformat(), "actor": "Matching Pod", "action": "variance ok"},
            {"at": datetime.now().isoformat(), "actor": "Approval Pod", "action": "agent-mode approved" if st.session_state.get("agent_mode", True) else "awaiting human"}
        ]
    })

def page_rules_approvals():
    st.title("⚙️ Rules & Approvals Setup")
    st.caption("Create rule conditions, upload approval matrix, and add policy/contract files to RAG.")

    st.markdown("#### Add a Business Rule")
    colA, colB, colC, colD = st.columns(4)
    vendor = colA.text_input("Vendor contains", value="Acme")
    cc = colB.text_input("Cost Center (optional)", value="IT-OPS")
    max_amt = colC.number_input("Auto-approve if amount ≤", min_value=0.0, value=1000.0, step=50.0)
    action = colD.selectbox("Action", ["Auto-Approve", "Route to Approver", "Escalate"])

    if st.button("Add Rule"):
        st.session_state.rules.append({"vendor": vendor, "cost_center": cc, "max_amount": max_amt, "action": action})
        st.success("Rule added.")
    if st.session_state.rules:
        st.markdown("**Current Rules**")
        st.table(pd.DataFrame(st.session_state.rules))

    st.markdown("#### Upload Approval Matrix (CSV/XLSX)")
    am = st.file_uploader("Choose file", type=["csv", "xlsx"])
    if am is not None:
        st.success(f"Received {am.name}. I will validate headers and ingest to rule engine.")
        st.markdown("- Expected columns: role, min_amount, max_amount, cost_center, approver_id")

    st.markdown("#### Upload Policies / Contracts (PDF/DOCX)")
    pols = st.file_uploader("Upload one or more files", type=["pdf", "docx"], accept_multiple_files=True)
    if pols:
        st.success(f"Uploaded {len(pols)} file(s). I will index them into RAG and cite them in decisions.")

def page_teams_panel():
    st.title("🔔 Teams / Notifications Panel")
    st.caption("Simulate MS Teams Adaptive Cards for approvals.")
    st.markdown("**Preview Adaptive Card**")
    st.json({
        "type": "AdaptiveCard",
        "body": [
            {"type": "TextBlock", "text": "Invoice INV-1001 needs approval", "weight": "Bolder", "size": "Medium"},
            {"type": "FactSet", "facts": [
                {"title": "Vendor", "value": "Acme Supplies"},
                {"title": "Amount", "value": "$842.25 USD"},
                {"title": "PO", "value": "PO-7781"}
            ]}
        ],
        "actions": [
            {"type": "Action.Submit", "title": "Approve"},
            {"type": "Action.Submit", "title": "Reject"}
        ],
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "version": "1.4"
    })
    st.markdown("Click a simulated action:")
    c1, c2 = st.columns(2)
    if c1.button("Approve"):
        st.success("Approved via Teams ✅ — Updating Approval Pod and Audit.")
    if c2.button("Reject"):
        st.error("Rejected via Teams ❌ — Routing back to Exceptions.")

if page == "Dashboard":
    page_dashboard()
elif page == "Invoice Detail":
    page_invoice_detail()
elif page == "Rules & Approvals":
    page_rules_approvals()
else:
    page_teams_panel()
