from arabic_rag.articles import split_articles

LAW = """الباب الأول: التعريفات والأحكام العامة
المادة الأولى
يسمى هذا النظام نظام العمل.

المادة (2):
يقصد بالألفاظ والعبارات الآتية المعاني المبينة أمامها.

المادة ٧٧
إذا أنهي العقد لسبب غير مشروع كان للطرف الذي أصابه ضرر تعويض.
وفي المادة السابقة تفصيل لا يعد عنوانا.
"""


def test_one_chunk_per_article():
    arts = split_articles(LAW)
    assert [a.label for a in arts] == ["المادة الأولى", "المادة (2)", "المادة ٧٧"]
    assert arts[0].text == "يسمى هذا النظام نظام العمل."
    assert "تعويض" in arts[2].text


def test_mention_inside_sentence_is_not_a_heading():
    arts = split_articles(LAW)
    assert "وفي المادة السابقة" in arts[2].text
    assert len(arts) == 3


def test_text_before_first_article_dropped():
    assert all("الباب الأول" not in a.text for a in split_articles(LAW))
