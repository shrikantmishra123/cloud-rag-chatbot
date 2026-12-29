import os

import requests
import streamlit as st

from auth import active_id_token


API = os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/")
st.set_page_config(page_title="Document Intelligence", page_icon="📄", layout="wide")
st.title("Document Intelligence")
st.caption("A grounded workspace for your documents")

with st.sidebar:
    st.header("Your workspace")
    if not st.user.get("is_logged_in", False):
        if st.button("Sign in with Google", use_container_width=True):
            try:
                st.login()
            except Exception:
                st.error("Sign-in is not configured. Contact the administrator.")
        st.stop()
    token = active_id_token(st.user)
    if not token:
        st.warning("Your session has expired or sign-in is misconfigured. Sign out and sign in again.")
        if st.button("Sign out", use_container_width=True):
            st.logout()
        st.stop()
    st.caption(st.user.get("email", "Signed in"))
    if st.button("Sign out", use_container_width=True):
        st.logout()


def request(method, path, **kwargs):
    try:
        response = requests.request(method, f"{API}{path}", headers={"Authorization": f"Bearer {token}"}, timeout=180, **kwargs)
        if not response.ok:
            try:
                detail = response.json().get("detail", response.reason)
            except ValueError:
                detail = response.reason
            st.error(f"Request failed: {detail}")
            return None
        return response.json()
    except requests.RequestException:
        st.error("The backend could not be reached. Check the service and try again.")
        return None


with st.sidebar:
    uploaded = st.file_uploader("Add a document", type=["pdf", "docx", "txt", "md"])
    if uploaded and st.button("Upload document", use_container_width=True):
        with st.spinner("Extracting text and creating embeddings..."):
            result = request("POST", "/documents/upload", files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)})
        if result:
            st.success("Document indexed.")
    st.divider()
    st.subheader("Documents")
    documents = request("GET", "/documents") or []
    if not documents:
        st.caption("No documents yet.")
    for document in documents:
        with st.container(border=True):
            st.write(document["filename"])
            st.caption(document["processing_status"])
            if document.get("error_message"):
                st.error(document["error_message"])
            if st.button("Delete", key=f"delete-{document['document_id']}"):
                if request("DELETE", f"/documents/{document['document_id']}"):
                    st.rerun()
    st.divider()
    st.subheader("Usage today")
    usage = request("GET", "/usage")
    if usage:
        reserved = sum(item["reserved_tokens"] for item in usage["events"])
        st.metric("Reserved tokens", f"{reserved:,} / {usage['daily_token_limit']:,}")
        st.metric("Model-reported tokens", f"{sum(item['model_tokens'] for item in usage['events']):,}")
        st.caption("Estimated reservation, not cloud billing.")

sessions = request("GET", "/chat/sessions") or []
options = {"New conversation": None}
options.update({f"{session['created_at'][:16].replace('T', ' ')} · {session['session_id'][:8]}": session["session_id"] for session in sessions})
choice = st.selectbox("Conversation", list(options), key="conversation")
session_id = options[choice]
if session_id:
    messages = request("GET", "/chat/history", params={"session_id": session_id}) or []
    for message in messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            for citation in message["citations"]:
                page = f", page {citation['page_number']}" if citation["page_number"] else ""
                with st.expander(f"Source {citation['source_id']}: {citation['filename']}{page}"):
                    st.write(citation["passage"])

question = st.chat_input("Ask about your documents")
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        with st.spinner("Searching your documents..."):
            result = request("POST", "/chat", json={"question": question, "session_id": session_id})
        if result:
            st.write(result["answer"])
            for citation in result["citations"]:
                page = f", page {citation['page_number']}" if citation["page_number"] else ""
                with st.expander(f"Source {citation['source_id']}: {citation['filename']}{page}"):
                    st.write(citation["passage"])
            st.caption("Select this conversation above to continue it.")