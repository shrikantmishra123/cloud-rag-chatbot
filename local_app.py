import json
import os
import uuid
from pathlib import Path

import streamlit as st

from local_rag import store
from local_rag.answer import answer_question


st.set_page_config(page_title="Document Intelligence | Local", page_icon="📄", layout="wide")
database = Path(os.getenv("LOCAL_RAG_DB", "~/.local/share/cloud-rag-chatbot/local.sqlite3")).expanduser()
try:
    store.initialize(database)
except OSError:
    st.error("The local workspace could not be opened. Check your disk permissions.")
    st.stop()

st.title("Document Intelligence")
st.caption("Local workspace")

with st.sidebar:
    st.header("Documents")
    upload = st.file_uploader("Add a document", type=["pdf", "docx", "txt", "md"])
    if upload and st.button("Upload document", use_container_width=True):
        try:
            with st.spinner("Processing document..."):
                store.add_document(database, upload.name, upload.getvalue())
            st.success("Document ready.")
        except ValueError as error:
            st.error(str(error))
        except Exception:
            st.error("The document could not be processed. Check its format and try again.")
    documents = store.documents(database)
    if not documents:
        st.caption("No documents yet.")
    for document in documents:
        with st.container(border=True):
            st.write(document["filename"])
            st.caption(f"Ready · {document['file_size'] / 1024:.1f} KB")
            if st.button("Delete", key=f"delete-{document['document_id']}", use_container_width=True):
                store.delete_document(database, document["document_id"])
                st.rerun()
    st.divider()
    st.metric("Documents", len(documents))

if "pending_session" in st.session_state:
    st.session_state["selected_session"] = st.session_state.pop("pending_session")
sessions = store.sessions(database)
labels = {session["session_id"]: f"{session['created_at']} · {session['session_id'][:8]}" for session in sessions}
options = ["new", *labels]
if st.session_state.get("selected_session", "new") not in options:
    st.session_state["selected_session"] = "new"
selected = st.selectbox("Conversation", options, format_func=lambda value: "New conversation" if value == "new" else labels[value], key="selected_session")
if selected != "new" and st.button("Delete conversation"):
    store.delete_session(database, selected)
    st.session_state["pending_session"] = "new"
    st.rerun()


def show_citations(citations):
    for index, citation in enumerate(citations, 1):
        page = f", page {citation['page_number']}" if citation.get("page_number") else ""
        with st.expander(f"Source {index}: {citation['filename']}{page}"):
            st.text(citation["text"])


if selected != "new":
    for message in store.history(database, selected):
        with st.chat_message(message["role"]):
            st.text(message["content"])
            show_citations(json.loads(message["citations"]))

question = st.chat_input("Ask about your documents", max_chars=4000)
if question:
    try:
        with st.spinner("Searching your documents..."):
            result = answer_question(question, store.all_chunks(database))
        session_id = str(uuid.uuid4()) if selected == "new" else selected
        content = result["answer"]
        if result["mode"] == "extractive" and result["citations"]:
            content = f"{content}\n\n[Extractive answer]"
        store.save_exchange(database, session_id, question, content, json.dumps(result["citations"]))
        st.session_state["pending_session"] = session_id
        st.rerun()
    except ValueError as error:
        st.error(str(error))
    except Exception:
        st.error("The question could not be processed. Please try again.")