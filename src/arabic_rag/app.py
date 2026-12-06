"""A small web page for asking the RAG system questions.

Run from the repo root:  streamlit run src/arabic_rag/app.py
Then open the link it prints (http://localhost:8501).

Streamlit re-runs this whole file on every click. That's why the RAG object
(which loads BGE-M3) sits behind @st.cache_resource: it's built once, then reused.
"""
import streamlit as st

from arabic_rag.generate import TOKENS
from arabic_rag.rag import RAG

MODELS = {
    "Sonnet 5.5 (chosen)": "claude-sonnet-5-5",
    "Haiku 5.5 (cheap, for testing)": "claude-haiku-5-5",
    "Opus 5.5 (strongest)": "claude-opus-5-5",
}

st.set_page_config(page_title="مساعد نظام العمل", page_icon="⚖️", layout="wide")
# Arabic reads right to left: flip the text areas, keep the sidebar as is.
st.markdown("""<style>
.stMarkdown, .stTextArea textarea, h1, h3, [data-testid="stCaptionContainer"],
[data-testid="stExpander"], [data-testid="stAlert"] { direction: rtl; text-align: right; }
[data-testid="stSidebar"] * { direction: ltr; text-align: left; }
</style>""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="تحميل نموذج البحث (BGE-M3)...")
def load_rag():
    return RAG()


with st.sidebar:
    model_name = st.radio("Model", list(MODELS))
    show_all = st.checkbox("Show retrieved sources that were not cited", value=True)
    st.caption(f"Tokens used this session: {TOKENS['input']:,} in / {TOKENS['output']:,} out")

st.title("مساعد نظام العمل السعودي")
st.caption("يجيب من نظام العمل ولوائحه وأسئلة الوزارة الشائعة فقط، مع ذكر المصدر.")

rag = load_rag()

with st.form("ask"):
    question = st.text_area("سؤالك", height=90, placeholder="مثال: كم مدة الإجازة السنوية؟")
    submitted = st.form_submit_button("اسأل")

if submitted and question.strip():
    with st.spinner("أبحث في المصادر وأكتب الإجابة..."):
        result = rag.ask(question.strip(), model=MODELS[model_name])
    st.session_state["result"] = result
    st.session_state["model"] = model_name

result = st.session_state.get("result")
if result:
    st.subheader("الإجابة")
    if result["abstained"]:
        st.warning(result["answer"])
    else:
        st.markdown(result["answer"])
    if result["bad_citations"]:
        st.error(f"Cited ids that were never given to the model: {result['bad_citations']}")
    st.caption(f"Model: {st.session_state['model']}")

    st.subheader("المصادر")
    for rank, c in enumerate(result["sources"], start=1):
        cited = c["doc_id"] in result["cited"]
        if not cited and not show_all:
            continue
        mark = "✅ مستشهد به" if cited else "⬜ لم يُستشهد به"
        with st.expander(f"{rank}. [{c['doc_id']}] {c['title']}  ·  {mark}", expanded=cited):
            st.markdown(c["text"])
            if c.get("url"):
                st.markdown(f"[الرابط الأصلي]({c['url']})")
