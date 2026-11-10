from arabic_rag.web import extract_page, section_of

HTML = """<html lang="ar" dir="rtl"><head><title>الإجازات في نظام العمل</title></head>
<body>
<nav><a href="/">الرئيسية</a> <a href="/ministry-services">خدمات الوزارة</a> <a href="/contact-us/faq">الأسئلة الشائعة</a></nav>
<main><article>
<h1>الإجازات في نظام العمل</h1>
<p>يستحق العامل عن كل عام إجازة سنوية لا تقل مدتها عن واحد وعشرين يوما، تزاد إلى مدة لا تقل عن ثلاثين يوما إذا أمضى العامل في خدمة صاحب العمل خمس سنوات متصلة.</p>
<p>يجب أن يتمتع العامل بإجازته في سنة استحقاقها، ولا يجوز النزول عنها أو أن يتقاضى بدلا نقديا عوضا عن الحصول عليها أثناء خدمته.</p>
<p>لصاحب العمل أن يحدد مواعيد هذه الإجازات وفقا لمقتضيات العمل أو يمنحها بالتناوب.</p>
</article></main>
<footer>جميع الحقوق محفوظة لوزارة الموارد البشرية والتنمية الاجتماعية</footer>
</body></html>"""


def test_main_text_kept_and_boilerplate_dropped():
    page = extract_page(HTML, "https://www.hrsd.gov.sa/knowledge-centre/labour-education-articles/1")
    assert "خمس سنوات" in page.text
    assert "جميع الحقوق محفوظة" not in page.text  # footer gone
    assert page.section == "knowledge-centre"


def test_section_of():
    assert section_of("https://www.hrsd.gov.sa/contact-us/faq") == "contact-us"
    assert section_of("https://www.hrsd.gov.sa/en/ministry") == "ministry"
    assert section_of("https://www.hrsd.gov.sa/") == "home"


def test_section_of_decodes_arabic_paths():
    url = "https://www.hrsd.gov.sa/%D9%86%D8%B8%D8%A7%D9%85-%D8%A7%D9%84%D8%B9%D9%85%D9%84/x"
    assert section_of(url) == "نظام-العمل"
