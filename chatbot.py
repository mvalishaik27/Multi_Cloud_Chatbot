"""
Enterprise Multi-Cloud Provisioning Chatbot.
Interactive, conversational assistant for AWS, Azure, and GCP cloud requests.

Run with:
    streamlit run chatbot.py
"""

import os
import json
import time
import streamlit as st
import pandas as pd

from database import (
    init_database,
    get_all_projects,
    get_project_by_code,
    get_all_aws_emails,
    get_available_aws_email,
    get_audit_logs,
)
from servicenow_client import ServiceNowClient
from approval_workflow import ApprovalWorkflow
from cloud_provisioner import CloudProvisioner
from notification_service import NotificationService
try:
    from chatbot_engine import ChatbotEngine, DATA_CLASSIFICATIONS, CLOUD_ROLES, DEFAULT_ROLES
except ImportError:
    from chatbot_engine import ChatbotEngine, DATA_CLASSIFICATIONS
    CLOUD_ROLES = {
        "AWS": ["SuperAdmin", "PowerUser", "ReadOnly", "SecurityAuditor", "BillingAdmin"],
        "Azure": ["Owner", "Contributor", "Reader", "User Access Administrator", "Billing Reader"],
        "GCP": ["Owner", "Editor", "Viewer", "Security Reviewer", "Billing Account User"],
    }
    DEFAULT_ROLES = {"AWS": "PowerUser", "Azure": "Contributor", "GCP": "Editor"}

# Initialize database
init_database()

st.set_page_config(
    page_title="Multi-Cloud Provisioning Chatbot",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling
st.markdown(
    """
<style>
    .main-header {
        font-size: 26px;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 2px;
    }
    .sub-header {
        font-size: 14px;
        color: #4B5563;
        margin-bottom: 18px;
    }
    .badge-aws {
        background-color: #FF9900;
        color: white;
        padding: 3px 8px;
        border-radius: 10px;
        font-size: 12px;
        font-weight: bold;
    }
    .badge-azure {
        background-color: #0078D4;
        color: white;
        padding: 3px 8px;
        border-radius: 10px;
        font-size: 12px;
        font-weight: bold;
    }
    .badge-gcp {
        background-color: #34A853;
        color: white;
        padding: 3px 8px;
        border-radius: 10px;
        font-size: 12px;
        font-weight: bold;
    }
</style>
""",
    unsafe_allow_html=True,
)

# Load Acceptable Use Agreement file content for download
AUA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "documents", "Acceptable_Use_Agreement.md")
with open(AUA_PATH, "r", encoding="utf-8") as f:
    AUA_TEXT = f.read()

# Sidebar: Live Request State & Governance Metrics
st.sidebar.image("https://img.icons8.com/clouds/200/cloud.png", width=80)
st.sidebar.markdown("### **Cloud Governance Assistant**")
st.sidebar.markdown("*Enterprise Provisioning Chatbot*")
st.sidebar.divider()

# Session State for Chatbot
if "chatbot_engine" not in st.session_state:
    st.session_state.chatbot_engine = ChatbotEngine()

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {"role": "assistant", "content": st.session_state.chatbot_engine.get_prompt_for_step()}
    ]

# Sidebar Live Captured Parameters
st.sidebar.markdown("### 📋 Captured Parameters")
p = st.session_state.chatbot_engine.params

prov = p.get("cloud_provider")
if prov == "AWS":
    st.sidebar.markdown('**Provider:** <span class="badge-aws">AWS</span>', unsafe_allow_html=True)
elif prov == "Azure":
    st.sidebar.markdown('**Provider:** <span class="badge-azure">Azure</span>', unsafe_allow_html=True)
elif prov == "GCP":
    st.sidebar.markdown('**Provider:** <span class="badge-gcp">GCP</span>', unsafe_allow_html=True)
else:
    st.sidebar.markdown("**Provider:** *Pending selection*")

st.sidebar.markdown(f"**Resource Name:** `{p.get('resource_name') or 'Pending'}`")

if p.get("project_code"):
    st.sidebar.success(
        f"**Project:** {p.get('project_code')} - {p.get('project_name')}\n\n"
        f"- **PM:** {p.get('pm_name')} (`{p.get('pm_email')}`)\n"
        f"- **BFM:** {p.get('bfm_name')} (`{p.get('bfm_email')}`)\n"
        f"- **BISO:** {p.get('biso_name')} (`{p.get('biso_email')}`)"
    )
else:
    st.sidebar.info("**Project Code:** *Pending entry*")

if prov == "AWS":
    if p.get("aws_account_email"):
        st.sidebar.warning(f"🔑 **AWS Pool Email:** `{p.get('aws_account_email')}`")
    else:
        avail = get_available_aws_email()
        st.sidebar.caption(f"Next available root email: `{avail or 'None'}`")

curr = p.get("cost_currency", "$")
cost_str = f"{curr}{p.get('estimated_cost')}" if p.get("estimated_cost") else "Pending"
st.sidebar.markdown(f"**Budget / Month:** `{cost_str}`")
st.sidebar.markdown(f"**Duration:** `{p.get('project_duration') or 'Pending'}`")
st.sidebar.markdown(f"**Data Tier:** `{p.get('data_classification') or 'Pending'}`")
st.sidebar.markdown(f"**Owners:** `{p.get('primary_owner') or 'Pending'}` / `{p.get('secondary_owner') or 'Pending'}`")

user_roles = p.get("user_access_roles") or []
if user_roles:
    st.sidebar.markdown(f"**Authorized Users ({len(user_roles)}):**")
    for u in user_roles:
        st.sidebar.caption(f"• `{u['email']}` ➔ **{u['role']}**")
elif p.get("user_access_emails"):
    st.sidebar.markdown(f"**Authorized Users:** `{p.get('user_access_emails')}`")
else:
    st.sidebar.markdown("**Authorized Users:** *Pending entry*")

if p.get("acceptable_use_agreed"):
    st.sidebar.markdown("**AUA Agreement:** <span style='color:#16a34a;font-weight:600;'>✅ Read & Agreed</span>", unsafe_allow_html=True)
elif p.get("aua_read_and_downloaded"):
    st.sidebar.markdown("**AUA Agreement:** <span style='color:#ea580c;font-weight:600;'>⚠️ Opened / Agreement Pending</span>", unsafe_allow_html=True)
else:
    st.sidebar.markdown("**AUA Agreement:** <span style='color:#dc2626;font-weight:600;'>⛔ Not Read (Blocked)</span>", unsafe_allow_html=True)

st.sidebar.divider()
st.sidebar.download_button(
    label="📄 Download Acceptable Use Agreement",
    data=AUA_TEXT,
    file_name="Enterprise_Cloud_Acceptable_Use_Agreement.md",
    mime="text/markdown",
    use_container_width=True,
)

if st.sidebar.button("🔄 Restart Chat", use_container_width=True):
    st.session_state.chatbot_engine = ChatbotEngine()
    st.session_state.chat_messages = [
        {"role": "assistant", "content": st.session_state.chatbot_engine.get_prompt_for_step()}
    ]
    st.rerun()

# Main Chat Interface
st.markdown('<div class="main-header">💬 Enterprise Cloud Provisioning Chatbot</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Self-service intake for AWS Accounts, Azure Subscriptions, and GCP Projects with automated database verification, ServiceNow ticketing, 4-stage governance approvals, and automated provisioning.</div>',
    unsafe_allow_html=True,
)

# Render Chat History
for msg in st.session_state.chat_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

current_step = st.session_state.chatbot_engine.get_current_step()

# Interactive Action Buttons per Step
if current_step == "cloud_provider":
    c1, c2, c3 = st.columns(3)
    if c1.button("🟠 AWS (Amazon Web Services)", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("AWS")
        st.session_state.chat_messages.append({"role": "user", "content": "AWS"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()
    if c2.button("🔵 Azure (Microsoft Azure)", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("Azure")
        st.session_state.chat_messages.append({"role": "user", "content": "Azure"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()
    if c3.button("🟢 GCP (Google Cloud Platform)", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("GCP")
        st.session_state.chat_messages.append({"role": "user", "content": "GCP"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()

elif current_step == "project_code":
    projs = get_all_projects()
    st.caption("Quick select active Project Code from SQLite database:")
    cols = st.columns(len(projs))
    for i, prj in enumerate(projs):
        if cols[i].button(prj["project_code"], key=f"btn_prj_{prj['project_code']}", use_container_width=True):
            ok, reply = st.session_state.chatbot_engine.process_input(prj["project_code"])
            st.session_state.chat_messages.append({"role": "user", "content": prj["project_code"]})
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})
            st.rerun()

elif current_step == "data_classification":
    st.caption("Select Data Classification Tier:")
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("Public", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("Public")
        st.session_state.chat_messages.append({"role": "user", "content": "Public"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()
    if c2.button("Internal", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("Internal")
        st.session_state.chat_messages.append({"role": "user", "content": "Internal"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()
    if c3.button("Confidential", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("Confidential")
        st.session_state.chat_messages.append({"role": "user", "content": "Confidential"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()
    if c4.button("Restricted", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("Restricted")
        st.session_state.chat_messages.append({"role": "user", "content": "Restricted"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()

elif current_step == "user_access_emails":
    prov_key = p.get("cloud_provider") or "AWS"
    valid_roles = CLOUD_ROLES.get(prov_key, CLOUD_ROLES["AWS"])
    default_role = DEFAULT_ROLES.get(prov_key, "PowerUser")

    st.markdown(f"#### 👥 Add Virtusa Users & Assign {prov_key} Roles")
    st.caption("All user emails must end with `@virtusa.com`. You can use the form below or simply type into the chat input.")

    if "pending_user_roles" not in st.session_state:
        st.session_state.pending_user_roles = []

    c_email, c_role, c_add = st.columns([3, 2, 1])
    with c_email:
        new_email = st.text_input("User Corporate Email (@virtusa.com)", placeholder="user@virtusa.com", key="input_user_email")
    with c_role:
        new_role = st.selectbox(f"{prov_key} Role", options=valid_roles, index=valid_roles.index(default_role) if default_role in valid_roles else 0, key="select_user_role")
    with c_add:
        st.write("")
        st.write("")
        if st.button("➕ Add", use_container_width=True):
            if not new_email:
                st.warning("Please enter an email.")
            elif not new_email.strip().lower().endswith("@virtusa.com"):
                st.error("Email must belong to @virtusa.com")
            else:
                st.session_state.pending_user_roles.append({"email": new_email.strip(), "role": new_role})
                st.rerun()

    if st.session_state.pending_user_roles:
        st.write("##### Queued Users for Access:")
        for idx, item in enumerate(st.session_state.pending_user_roles):
            col_u, col_del = st.columns([5, 1])
            with col_u:
                st.markdown(f"- 👤 `{item['email']}` ➔ **{item['role']}**")
            with col_del:
                if st.button("🗑️", key=f"del_user_{idx}"):
                    st.session_state.pending_user_roles.pop(idx)
                    st.rerun()

        if st.button("✅ Submit All Users", type="primary", use_container_width=True):
            user_string = ", ".join([f"{item['email']} ({item['role']})" for item in st.session_state.pending_user_roles])
            ok, reply = st.session_state.chatbot_engine.process_input(user_string)
            st.session_state.chat_messages.append({"role": "user", "content": user_string})
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})
            st.session_state.pending_user_roles = []
            st.rerun()

elif current_step == "acceptable_use_agreed":
    st.markdown("### 📜 Step 11: Enterprise Cloud Acceptable Use Agreement (AUA)")
    st.info(
        "🔒 **Mandatory Governance Gate:** You must open, read, and download the Acceptable Use Agreement before you can proceed. "
        "The system will not allow you to move to the next step without reviewing the policy."
    )

    if "aua_opened" not in st.session_state:
        st.session_state.aua_opened = False
    if "aua_downloaded" not in st.session_state:
        st.session_state.aua_downloaded = False

    # 1. Expandable Agreement Document Viewer
    with st.expander("📖 Click to Open & Read the Cloud Acceptable Use Agreement", expanded=not st.session_state.aua_opened):
        st.markdown(
            f"""
            <div style="background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 16px; max-height: 360px; overflow-y: auto; font-size: 13px; line-height: 1.6; color: #1e293b;">
                {AUA_TEXT}
            </div>
            """,
            unsafe_allow_html=True,
        )
        col_mark_read, _ = st.columns([2, 3])
        with col_mark_read:
            if st.button("👁️ Mark as Read & Understood", key="btn_read_aua", use_container_width=True):
                st.session_state.aua_opened = True
                st.session_state.chatbot_engine.params["aua_read_and_downloaded"] = True
                st.rerun()

    # 2. Download and Verification Action Area
    col_dl, col_stat = st.columns([1, 1])
    with col_dl:
        if st.download_button(
            label="📥 Download Acceptable Use Agreement (.md)",
            data=AUA_TEXT,
            file_name="Enterprise_Cloud_Acceptable_Use_Agreement.md",
            mime="text/markdown",
            use_container_width=True,
            key="btn_download_aua_main",
        ):
            st.session_state.aua_downloaded = True
            st.session_state.chatbot_engine.params["aua_read_and_downloaded"] = True

    with col_stat:
        has_read_flag = st.session_state.aua_opened or st.session_state.chatbot_engine.params.get("aua_read_and_downloaded")
        read_badge = "✅ Read & Understood" if has_read_flag else "⛔ Not Read (Must open above)"
        dl_badge = "✅ Downloaded" if st.session_state.aua_downloaded else "📥 Download Copy"
        st.markdown(f"**Policy Gate:** `{read_badge}` | `{dl_badge}`")

    # 3. Certification Checkbox & Proceed Button
    has_read_doc = st.session_state.aua_opened or st.session_state.chatbot_engine.params.get("aua_read_and_downloaded", False)

    cert_checked = st.checkbox(
        "I certify that I have opened, read, and downloaded the Enterprise Cloud Acceptable Use Agreement and agree to all terms.",
        key="cert_aua_checkbox",
    )

    if not has_read_doc:
        st.warning("⚠️ **Step Blocked:** You must click **'📖 Click to Open & Read...'** and read the agreement above before you can proceed.")

    can_proceed = cert_checked and has_read_doc
    if st.button(
        "✅ I Agree & Move to Final Review ➔",
        type="primary",
        disabled=not can_proceed,
        use_container_width=True,
        key="btn_proceed_after_aua",
    ):
        st.session_state.chatbot_engine.params["aua_read_and_downloaded"] = True
        ok, reply = st.session_state.chatbot_engine.process_input("I have read, downloaded, and agree")
        st.session_state.chat_messages.append({"role": "user", "content": "I have read, downloaded, and agree to the Acceptable Use Agreement"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()

elif current_step == "confirmation":
    if st.button("🚀 Confirm & Submit to ServiceNow", type="primary", use_container_width=True):
        ok, reply = st.session_state.chatbot_engine.process_input("Confirm")
        st.session_state.chat_messages.append({"role": "user", "content": "Confirm"})
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()

# Chat Input Box
if current_step != "completed":
    user_input = st.chat_input("Reply to assistant or type commands ('projects', 'emails', 'reset')...")
    if user_input:
        st.session_state.chat_messages.append({"role": "user", "content": user_input})
        ok, reply = st.session_state.chatbot_engine.process_input(user_input)
        st.session_state.chat_messages.append({"role": "assistant", "content": reply})
        st.rerun()

else:
    # Post-Ticket Creation Workflow Stepper & Execution
    ticket_num = st.session_state.chatbot_engine.created_ticket_number
    ticket = ServiceNowClient.get_ticket(ticket_num)

    st.divider()
    st.markdown(f"### 📋 Governance & Provisioning Pipeline for `{ticket_num}`")

    if ticket and ticket["status"] != "CLOSED_COMPLETE" and ticket["status"] != "ASSIGNED_TO_CLOUD_TEAM_MANUAL":
        st.info(
            f"**Current Ticket Status:** `{ticket['status']}` ({ticket['current_stage']})\n\n"
            f"You can execute and inspect each approval step live below:"
        )

        col_flow1, col_flow2 = st.columns([1.5, 1])

        with col_flow1:
            st.markdown("#### ⚖️ Stage-by-Stage Approvals")

            # Stage 1: PM
            if ticket["status"] == "PENDING_PM_APPROVAL":
                st.markdown(f"**👤 Stage 1: Project Manager Approval** (`{ticket['pm_email']}`)")
                c_a, c_r = st.columns(2)
                if c_a.button("✅ PM Approve", key="btn_pm_a", type="primary", use_container_width=True):
                    ApprovalWorkflow.process_pm_decision(ticket_num, "APPROVE", ticket["pm_email"], "PM Scope Approved.")
                    st.rerun()
                if c_r.button("❌ PM Reject (Route to Manual)", key="btn_pm_r", use_container_width=True):
                    ApprovalWorkflow.process_pm_decision(ticket_num, "REJECT", ticket["pm_email"], "Rejected by PM.")
                    st.rerun()

            # Stage 2: BFM
            elif ticket["status"] == "PENDING_BFM_APPROVAL":
                st.markdown(f"**💼 Stage 2: Business Financial Manager Approval** (`{ticket['bfm_email']}`)")
                st.caption(f"Monthly Budget: {ticket['cost_currency']}{ticket['estimated_cost']}")
                c_a, c_r = st.columns(2)
                if c_a.button("✅ BFM Approve", key="btn_bfm_a", type="primary", use_container_width=True):
                    ApprovalWorkflow.process_bfm_decision(ticket_num, "APPROVE", ticket["bfm_email"], "Budget Approved.")
                    st.rerun()
                if c_r.button("❌ BFM Reject (Route to Manual)", key="btn_bfm_r", use_container_width=True):
                    ApprovalWorkflow.process_bfm_decision(ticket_num, "REJECT", ticket["bfm_email"], "Budget Exceeded.")
                    st.rerun()

            # Stage 3: BISO
            elif ticket["status"] == "PENDING_BISO_APPROVAL":
                st.markdown(f"**🛡️ Stage 3: BISO Security Approval** (`{ticket['biso_email']}`)")
                st.caption(f"Data Tier: {ticket['data_classification']}")
                c_a, c_r = st.columns(2)
                if c_a.button("✅ BISO Approve", key="btn_biso_a", type="primary", use_container_width=True):
                    ApprovalWorkflow.process_biso_decision(ticket_num, "APPROVE", ticket["biso_email"], "Security Approved.")
                    st.rerun()
                if c_r.button("❌ BISO Reject (Route to Manual)", key="btn_biso_r", use_container_width=True):
                    ApprovalWorkflow.process_biso_decision(ticket_num, "REJECT", ticket["biso_email"], "Security Concerns.")
                    st.rerun()

            # Stage 4: Cloud Team
            elif ticket["status"] == "PENDING_CLOUD_TEAM_APPROVAL":
                st.markdown("**☁️ Stage 4: Cloud Engineering Review & Technical Inputs**")
                ou_input = st.text_input("Target OU / Mgmt Group / Folder:", value="ou-workloads", key="ct_ou")
                vpc_input = st.text_input("Allocated Landing Zone VPC CIDR:", value="10.140.0.0/20", key="ct_vpc")
                c_a, c_r = st.columns(2)
                if c_a.button("🚀 Approve & Trigger Provisioning", key="btn_ct_a", type="primary", use_container_width=True):
                    ApprovalWorkflow.process_cloud_team_decision(
                        ticket_num, "APPROVE", "cloud-leads@enterprise.corp", "Landing zone verified.",
                        {"target_ou": ou_input, "vpc_cidr": vpc_input}
                    )
                    st.rerun()
                if c_r.button("❌ Reject (Route to Manual)", key="btn_ct_r", use_container_width=True):
                    ApprovalWorkflow.process_cloud_team_decision(
                        ticket_num, "REJECT", "cloud-leads@enterprise.corp", "Custom manual build required."
                    )
                    st.rerun()

            # Provisioning
            elif ticket["status"] in ["PROVISIONING_TRIGGERED", "PROVISIONING_IN_PROGRESS"]:
                st.markdown("#### ⚡ Waiting for Account Creation...")
                progress_bar = st.progress(0)
                status_box = st.empty()

                for step_data in CloudProvisioner.provision_resource(ticket_num, simulated_delay=0.4):
                    progress_bar.progress(step_data["percent"])
                    status_box.markdown(f"**Status:** {step_data['status']}")

                NotificationService.send_notification_and_close_ticket(ticket_num)
                st.success("✅ Account created, welcome notification dispatched, and ServiceNow ticket closed!")
                time.sleep(1)
                st.rerun()

        with col_flow2:
            st.markdown("#### ⚡ Quick Pipeline Simulation")
            st.caption("Run all remaining approvals and provisioning automatically in sequence:")
            if st.button("🚀 Fast-Track Full Pipeline", type="primary", use_container_width=True):
                with st.status("Executing End-to-End Governance...", expanded=True) as s:
                    st.write("1. PM Approval...")
                    ApprovalWorkflow.process_pm_decision(ticket_num, "APPROVE", ticket["pm_email"], "Scope OK")
                    st.write("2. BFM Approval...")
                    ApprovalWorkflow.process_bfm_decision(ticket_num, "APPROVE", ticket["bfm_email"], "Budget OK")
                    st.write("3. BISO Approval...")
                    ApprovalWorkflow.process_biso_decision(ticket_num, "APPROVE", ticket["biso_email"], "Security OK")
                    st.write("4. Cloud Team Approval...")
                    ApprovalWorkflow.process_cloud_team_decision(
                        ticket_num, "APPROVE", "cloud-leads@enterprise.corp", "Landing zone OK",
                        {"target_ou": "ou-core-workloads", "vpc_cidr": "10.140.0.0/20"}
                    )
                    st.write("5. Automated Cloud Creation...")
                    pbar = st.progress(0)
                    for step_data in CloudProvisioner.provision_resource(ticket_num, simulated_delay=0.3):
                        pbar.progress(step_data["percent"])
                        st.write(f"&nbsp;&nbsp;&nbsp;&nbsp;↳ {step_data['status']}")
                    st.write("6. Sending Notification & Best Practices FAQ...")
                    notif = NotificationService.send_notification_and_close_ticket(ticket_num)
                    s.update(label="Complete! Provisioned & Closed.", state="complete")

                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": (
                        f"🎉 **Cloud Resource Successfully Provisioned & Closed!**\n\n"
                        f"- **Ticket:** `{ticket_num}` (`CLOSED_COMPLETE`)\n"
                        f"- **Provisioned ID:** `{ServiceNowClient.get_ticket(ticket_num)['provisioned_account_id']}`\n"
                        f"- **Welcome Notification & FAQ Sent to:** {', '.join(notif['recipients'])}\n"
                    )
                })
                st.rerun()

    elif ticket and ticket["status"] == "ASSIGNED_TO_CLOUD_TEAM_MANUAL":
        st.warning(
            f"⚠️ **Ticket Assigned to Cloud Team for Manual Implementation!**\n\n"
            f"- **Status:** `{ticket['status']}`\n"
            f"- **Assignment Group:** `{ticket['assignment_group']}`\n"
            f"- **Rejection Stage:** `{ticket['rejection_stage']}`\n"
            f"- **Reason:** {ticket['rejection_reason']}"
        )

    elif ticket and ticket["status"] == "CLOSED_COMPLETE":
        st.success(
            f"🎉 **ServiceNow Ticket `{ticket_num}` is CLOSED_COMPLETE!**\n\n"
            f"- **Cloud Provider:** `{ticket['cloud_provider']}`\n"
            f"- **Provisioned Account / Subscription / Project ID:** `{ticket['provisioned_account_id']}`\n"
            f"- **Resolution Notes:** {ticket['resolution_notes']}\n"
            f"- **Closed At:** `{ticket['closed_at']}`"
        )
        notif_data = NotificationService.generate_welcome_notification(ticket_num)
        with st.expander("📧 Preview Dispatched Welcome Notification & Best Practices FAQ"):
            st.html(notif_data["html_content"])
            st.markdown(notif_data["faq_markdown"])
