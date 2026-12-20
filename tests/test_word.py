import io
import zipfile

import pytest

from mittelrag import ROOT, word

START = ('<w:{} xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
         'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">')


def docx(body: str, **more: str) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        z.writestr("word/document.xml", START.format("document") + f"<w:body>{body}</w:body></w:document>")
        for name, text in more.items():
            z.writestr(f"word/{name}.xml", START.format("hdr") + text + "</w:hdr>")
    return file.getvalue()


def p(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def test_paragraphs_tables_and_header():
    row = "<w:tr>{}</w:tr>".format
    cell = "<w:tc>{}</w:tc>".format
    table = f"<w:tbl>{row(cell(p('Role')) + cell(p('Salary')))}{row(cell(p('Trainee')) + cell(p('1,200') + p('euros')))}</w:tbl>"
    raw = docx(p("Title") + p("First.") + table + p("Last."), header1=p("CONFIDENTIAL"), header2=p("CONFIDENTIAL"), comments=p("No"))
    assert word.text_of(raw) == "Title\n\nFirst.\n\nRole | Salary\nTrainee | 1,200 euros\n\nLast.\n\nCONFIDENTIAL"


def test_words_in_several_pieces_and_changes():
    """Word cuts words into pieces. With "track changes", new text counts and deleted text does not."""
    raw = docx('<w:p><w:pPr><w:tabs><w:tab/></w:tabs></w:pPr><w:r><w:t>Sal</w:t></w:r><w:r><w:t xml:space="preserve">ary: </w:t></w:r>'
               "<w:del><w:r><w:delText>100</w:delText></w:r></w:del><w:ins><w:r><w:t>200</w:t></w:r></w:ins></w:p>")
    assert word.text_of(raw) == "Salary: 200"


def test_text_box_only_once():
    box = f"<w:txbxContent>{p('In a box')}</w:txbxContent>"
    raw = docx(f"<w:p><mc:AlternateContent><mc:Choice>{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback></mc:AlternateContent></w:p>")
    assert word.text_of(raw) == "In a box"


def test_huge_file_is_refused(monkeypatch):
    monkeypatch.setattr(word, "MAX_UNPACKED", 1000)
    with pytest.raises(ValueError):
        word.text_of(docx(p("x" * 2000)))


def test_example_from_a_real_program():
    text = word.text_of((ROOT / "examples" / "parking_rules.docx").read_bytes())
    assert text.startswith("Parking at the office in Passau\n") and "P21 to P24 | charging of electric cars, at most 4 hours | 5 euros" in text
