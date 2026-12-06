from arabic_rag.highlight import highlight, sentences, words

SOURCE = {
    "doc_id": "law090",
    "text": "إذا انتهت خدمة العامل وجب على صاحب العمل دفع أجره خلال أسبوع. "
            "وللعامل الحق في شهادة خدمة.",
}


def test_words_drop_article_and_stopwords():
    assert words("والعامل في المنشأة") == {"منشاة"}  # "العامل" is a stopword here


def test_sentences_are_spans_of_the_original_text():
    a, b = sentences(SOURCE["text"])[1]
    assert SOURCE["text"][a:b] == "وللعامل الحق في شهادة خدمة."


def test_marks_the_supporting_sentence_only():
    answer = "يدفع صاحب العمل الأجر خلال أسبوع من انتهاء الخدمة [law090]."
    marks = highlight(answer, [SOURCE])
    [m] = marks["law090"]
    assert SOURCE["text"][m["start"]:m["end"]].startswith("إذا انتهت خدمة")
    assert m["line"] == 0


def test_uncited_or_unrelated_lines_mark_nothing():
    assert highlight("الإجازة السنوية 21 يوماً.", [SOURCE]) == {}
    assert highlight("الإجازة السنوية 21 يوماً [law090].", [SOURCE]) == {}
