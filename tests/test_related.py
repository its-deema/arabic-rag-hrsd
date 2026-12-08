from arabic_rag.related import pick_related

FAQS = [
    {"doc_id": "faq1", "source": "faq", "title": "كيف تحسب مكافأة نهاية الخدمة؟"},
    {"doc_id": "law1", "source": "law", "title": "نظام العمل - المادة 84"},
    {"doc_id": "faq2", "source": "faq", "title": "هل تستحق الموظفة المكافأة كاملة إذا استقالت بعد زواجها؟"},
    {"doc_id": "faq3", "source": "faq", "title": "ما هو الأجر الذي تحسب عليه المكافأة؟"},
    {"doc_id": "faq4", "source": "faq", "title": "ما هو الأجر الذي تحسب عليه المكافأة ؟"},
]


def test_only_faqs_not_cited_not_the_same_question():
    got = pick_related("كيف تحسب مكافأة نهاية الخدمة؟", FAQS, cited={"faq2"})
    assert got == ["ما هو الأجر الذي تحسب عليه المكافأة؟"]  # faq1 = same question, faq4 = duplicate


def test_limit():
    assert len(pick_related("سؤال آخر تماما", FAQS, k=2)) == 2
