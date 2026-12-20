"""The text of a Word file (.docx). Such a file is a zip folder with XML files inside, so no extra package is needed.

Read: paragraphs, tables (one line per row), text boxes, footnotes, headers and footers (last, because the first line is the
title). Not read: pictures, comments, deleted text, and the numbers that Word puts in front of list items.
"""

import io
import re
import zipfile
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# settings of a paragraph, text moved to another place, and the second copy of a text box for old versions of Word
SKIP = {W + "pPr", W + "moveFrom", "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"}
SIGNS = {W + "tab": "\t", W + "br": "\n", W + "cr": "\n", W + "noBreakHyphen": "-"}
MAX_UNPACKED = 100_000_000  # bytes; a small zip file can unpack to a huge one


def words(node: ElementTree.Element) -> str:
    if node.tag in SKIP:
        return ""
    if node.tag == W + "t":
        return node.text or ""
    if node.tag == W + "tr":
        cells = [" ".join(words(cell).split()) for cell in node if cell.tag in (W + "tc", W + "sdt")]
        return " | ".join(cells) + "\n"
    end = "\n\n" if node.tag == W + "p" else "\n" if node.tag == W + "tbl" else ""
    return SIGNS.get(node.tag, "") + "".join(map(words, node)) + end


def text_of(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as file:
        if sum(part.file_size for part in file.infolist()) > MAX_UNPACKED:
            raise ValueError("too large after unpacking")
        more = [n for n in sorted(file.namelist()) if re.fullmatch(r"word/(footnotes|endnotes|header\d*|footer\d*)\.xml", n)]
        texts = [words(ElementTree.fromstring(file.read(name))).strip() for name in ["word/document.xml", *more]]
    return "\n\n".join(dict.fromkeys(filter(None, texts)))  # first and other pages often have the same header
