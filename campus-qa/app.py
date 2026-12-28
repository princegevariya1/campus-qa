import streamlit as st
from rag import Index, ask

st.set_page_config(page_title="VIT AI & Data Science Assistant")
st.title("Ask the VIT AI & Data Science syllabus")
st.caption("Runs on this laptop. Your questions are not sent to any outside server.")


@st.cache_resource(show_spinner="Reading the document. This happens once.")
def get_index():
    return Index()


index = get_index()
question = st.text_input("Your question", placeholder="How many total credits does the programme have?")
if question:
    with st.spinner("Searching and answering"):
        answer, hits, seconds = ask(index, question)
    st.markdown(answer)
    st.caption(f"Answered in {seconds:.1f} seconds")
    st.subheader("Passages the assistant read")
    for h in hits:
        with st.expander(f"PDF page {h['page']}"):
            st.write(h["text"])
