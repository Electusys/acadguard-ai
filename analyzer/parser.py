import io
import re
from typing import Any

from docx import Document
from pypdf import PdfReader

from analyzer.watermark import preserve_invisible_chars


SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Özet", re.compile(r"^(?:\d+[\.\)]\s*)?(?:özet|abstract)\b", re.IGNORECASE)),
    ("Giriş", re.compile(r"^(?:\d+[\.\)]\s*)?(?:giriş|introduction)\b", re.IGNORECASE)),
    (
        "Literatür Taraması",
        re.compile(r"^(?:\d+[\.\)]\s*)?(?:literatür\s+taraması|alanyazın|kuramsal\s+çerçeve|literature\s+review|related\s+work)\b", re.IGNORECASE),
    ),
    (
        "Yöntem",
        re.compile(r"^(?:\d+[\.\)]\s*)?(?:yöntem|gereç\s+ve\s+yöntem|metodoloji|method|methodology|materials\s+and\s+methods)\b", re.IGNORECASE),
    ),
    (
        "Bulgular",
        re.compile(r"^(?:\d+[\.\)]\s*)?(?:bulgular|findings|results)\b", re.IGNORECASE),
    ),
    (
        "Sonuç",
        re.compile(r"^(?:\d+[\.\)]\s*)?(?:sonuç|sonuç\s+ve\s+tartışma|tartışma|conclusion|conclusions|discussion)\b", re.IGNORECASE),
    ),
    (
        "Kaynakça",
        re.compile(r"^(?:\d+[\.\)]\s*)?(?:kaynakça|kaynaklar|references|bibliography)\b", re.IGNORECASE),
    ),
]


def _detect_section(paragraph_text: str, current_section: str, in_references: bool) -> tuple[str, bool]:
    """Paragraf başlangıcına göre akademik bölüm adını ve kaynakça durumunu belirler."""
    if in_references:
        return "Kaynakça", True

    first_line = preserve_invisible_chars(paragraph_text.splitlines()[0]) if paragraph_text else ""
    # Yalnızca klasik boşluk / noktalama; NBSP ve sıfır genişlikli filigranları yeme
    clean_first = re.sub(r"[ \t:.\-]+$", "", first_line)

    for section_name, pattern in SECTION_PATTERNS:
        if pattern.match(clean_first):
            if section_name == "Kaynakça":
                return "Kaynakça", True
            return section_name, False

    return current_section, False


def repair_pdf_turkish_text(text: str) -> str:
    """
    Eski DergiPark / CID yazı tipli PDF'lerde sık görülen Türkçe karakter kırılmalarını onarır.
    Örnek: 'çalı şma' -> 'çalışma', 'bankacılı ğı' -> 'bankacılığı', 'Đ' -> 'İ'
    Gerçek kelime aralıklarını korur; yalnızca ğ/ş/İ öncesi yapay boşlukları birleştirir.
    """
    if not text:
        return text

    repaired = text.replace("Đ", "İ").replace("đ", "ı")
    for _ in range(12):
        nxt = re.sub(
            r"([A-Za-zÇĞİÖŞÜçğıöşü])[ \t]+([ğĞşŞİı])",
            r"\1\2",
            repaired,
        )
        if nxt == repaired:
            break
        repaired = nxt

    repaired = re.sub(r"[ \t]+", " ", repaired)
    repaired = re.sub(r" *\n *", "\n", repaired)
    # Görünmez Unicode filigranları silmeden yalnızca klasik boşlukları temizle
    return preserve_invisible_chars(repaired)


def _reflow_soft_wrapped_lines(lines: list[str]) -> list[str]:
    """
    PDF extract_text çıktısındaki görsel satır kaymalarını mantıksal paragraflara birleştirir.
    Kısa başlık satırlarını (ör. 'Yapay Zekanın Zararları') ayrı tutar.
    """
    paragraphs: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if buffer:
            paragraphs.append(" ".join(buffer))
            buffer = []

    sentence_end = re.compile(r"[.!?…][\"')\]]*$")

    for idx, line in enumerate(lines):
        line = preserve_invisible_chars(line)
        words = line.split()
        word_count = len(words)
        ends_sentence = bool(sentence_end.search(line))
        prev_ends_sentence = bool(buffer and sentence_end.search(buffer[-1]))
        looks_like_heading = (
            word_count <= 6
            and not ends_sentence
            and not line.endswith(",")
            and not line.endswith(";")
            and (idx == 0 or prev_ends_sentence)
        )

        if looks_like_heading and word_count <= 5:
            flush()
            paragraphs.append(line)
            continue

        buffer.append(line)

        # Paragraf sonu ipucu: cümle bitiren ve satır kaydırma ortalamasından kısa satır
        if ends_sentence and len(buffer) >= 3 and idx + 1 < len(lines):
            lengths = [len(x.split()) for x in buffer]
            median = sorted(lengths)[len(lengths) // 2]
            if word_count <= max(7, median - 2):
                flush()

    flush()
    return paragraphs


def _split_text_into_paragraphs(text: str) -> list[str]:
    """
    Ham metni anlamlı paragraflara ayırır.
    PDF'lerde sık görülen tek satırlık soft-wrap kırılımlarını birleştirir;
    böylece her görsel satır ayrı 'paragraf' sayılıp stilometri bozulmaz.

    Önemli: varsayılan str.strip() / \\s NBSP ve ince Unicode boşluklarını siler;
    filigran kaybını önlemek için yalnızca klasik boşluklar temizlenir.
    """
    normalized = preserve_invisible_chars(text.replace("\r\n", "\n").replace("\r", "\n"))
    if not normalized:
        return []

    # \\s kullanma: NBSP (U+00A0) ve U+2000–200A boşlukları yutulmasın
    blocks = [
        preserve_invisible_chars(b)
        for b in re.split(r"\n[ \t]*\n+", normalized)
        if preserve_invisible_chars(b)
    ]
    paragraphs: list[str] = []

    for block in blocks:
        lines = [
            preserve_invisible_chars(ln)
            for ln in block.split("\n")
            if preserve_invisible_chars(ln)
        ]
        if not lines:
            continue
        if len(lines) == 1:
            paragraphs.append(lines[0])
            continue

        avg_words = sum(len(ln.split()) for ln in lines) / len(lines)
        # Ortalama satır kısa ise PDF/metin soft-wrap kabul edilip reflow edilir
        if avg_words <= 16:
            paragraphs.extend(_reflow_soft_wrapped_lines(lines))
        else:
            paragraphs.extend(lines)

    return paragraphs


def _extract_from_pdf(file_bytes: bytes) -> tuple[list[str], dict[str, Any]]:
    """PDF dosyasından paragrafları ve üstveri (metadata) alanlarını ayıklar."""
    reader = PdfReader(io.BytesIO(file_bytes))
    raw_meta = reader.metadata or {}

    metadata: dict[str, Any] = {
        "Dosya Türü": "PDF",
        "Sayfa Sayısı": len(reader.pages),
        "Author": str(raw_meta.get("/Author", "") or "").strip() or "Belirtilmemiş",
        "Creator": str(raw_meta.get("/Creator", "") or "").strip() or "Belirtilmemiş",
        "Producer": str(raw_meta.get("/Producer", "") or "").strip() or "Belirtilmemiş",
        "CreationDate": str(raw_meta.get("/CreationDate", "") or "").strip() or "Belirtilmemiş",
    }
    if raw_meta.get("/ModDate"):
        metadata["ModDate"] = str(raw_meta.get("/ModDate")).strip()
    if raw_meta.get("/Title"):
        metadata["Title"] = repair_pdf_turkish_text(str(raw_meta.get("/Title")).strip())

    page_texts: list[str] = []
    for page in reader.pages:
        # extract_text görünmez karakterleri düşürebilir; yine de metni al
        extracted = page.extract_text() or ""
        if preserve_invisible_chars(extracted):
            page_texts.append(repair_pdf_turkish_text(extracted))

    full_text = "\n\n".join(page_texts)
    paragraphs = [
        repair_pdf_turkish_text(p)
        for p in _split_text_into_paragraphs(full_text)
        if preserve_invisible_chars(p)
    ]
    return paragraphs, metadata


def _extract_from_docx(file_bytes: bytes) -> tuple[list[str], dict[str, Any]]:
    """DOCX dosyasından paragrafları ve üstveri (metadata) alanlarını ayıklar."""
    doc = Document(io.BytesIO(file_bytes))
    props = doc.core_properties

    metadata: dict[str, Any] = {
        "Dosya Türü": "DOCX (Word)",
        "Author": (props.author or "").strip() or "Belirtilmemiş",
        "Creator": (props.last_modified_by or props.author or "").strip() or "Belirtilmemiş",
        "Producer": "Microsoft Office / OpenXML",
        "CreationDate": props.created.strftime("%d.%m.%Y %H:%M") if props.created else "Belirtilmemiş",
    }
    if props.modified:
        metadata["ModDate"] = props.modified.strftime("%d.%m.%Y %H:%M")
    if props.title:
        metadata["Title"] = props.title.strip()

    paragraphs = [
        p.text for p in doc.paragraphs if p.text and preserve_invisible_chars(p.text)
    ]
    return paragraphs, metadata


def parse_document(file_obj=None, raw_text: str = "") -> dict[str, Any]:
    """
    Yüklenen .pdf, .docx, .txt dosyasından veya ham metinden gerçek paragrafları,
    bölüm eşleşmelerini, kaynakça işaretlerini ve dosya üstverilerini çıkarır.
    """
    raw_paragraphs: list[str] = []
    metadata: dict[str, Any] = {}
    safe_raw = preserve_invisible_chars(raw_text or "")

    if file_obj is not None:
        file_name = getattr(file_obj, "name", "") or ""
        lower_name = file_name.lower()
        file_obj.seek(0)
        file_bytes = file_obj.read()
        file_obj.seek(0)

        if lower_name.endswith(".pdf"):
            raw_paragraphs, metadata = _extract_from_pdf(file_bytes)
        elif lower_name.endswith(".docx"):
            raw_paragraphs, metadata = _extract_from_docx(file_bytes)
        else:
            decoded = file_bytes.decode("utf-8", errors="ignore")
            raw_paragraphs = _split_text_into_paragraphs(decoded)
            metadata = {
                "Dosya Türü": "Düz Metin (TXT)",
                "Author": "Belirtilmemiş",
                "Creator": "Metin Dosyası",
                "Producer": "UTF-8 Metin",
                "CreationDate": "Belirtilmemiş",
            }
    elif safe_raw:
        raw_paragraphs = _split_text_into_paragraphs(safe_raw)
        metadata = {
            "Dosya Türü": "Doğrudan Metin Girişi",
            "Author": "Belirtilmemiş",
            "Creator": "Web Formu",
            "Producer": "AcadGuard Metin Editörü",
            "CreationDate": "Belirtilmemiş",
        }

    # Eğer dosya yüklendi ama metin çıkarılamadıysa ve raw_text varsa onu yedek olarak kullan
    if not raw_paragraphs and safe_raw:
        raw_paragraphs = _split_text_into_paragraphs(safe_raw)

    parsed_paragraphs: list[dict[str, Any]] = []
    current_section = "Genel Metin"
    in_references = False
    total_words = 0

    for idx, p_text in enumerate(raw_paragraphs, start=1):
        detected_section, is_ref = _detect_section(p_text, current_section, in_references)
        current_section = detected_section
        if is_ref:
            in_references = True

        total_words += len(p_text.split())
        parsed_paragraphs.append(
            {
                "order_no": idx,
                "section_name": detected_section,
                "text": p_text,
                "is_reference": is_ref,
            }
        )

    return {
        "paragraphs": parsed_paragraphs,
        "metadata": metadata,
        "word_count": total_words,
    }
