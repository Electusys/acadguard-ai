"""
Adli görünmez Unicode / gizli filigran tarayıcısı.

Metin katmanı + ham dosya (PDF/DOCX/TXT) katmanında sıfır genişlikli,
bi-di kontrol, ince boşluk ve steganografi amaçlı karakterleri arar.
pypdf extract_text çoğu zaman bu karakterleri düşürdüğü için PDF'de
içerik akışı / ham bayt taraması zorunludur.
"""

from __future__ import annotations

import re
import zlib
from typing import Any


# Yaygın LLM / steganografi / görünmez Unicode filigran karakterleri
WATERMARK_CHAR_SPECS: list[tuple[str, str, str]] = [
    ("\u200b", "U+200B", "Sıfır Genişlikli Boşluk (ZWSP)"),
    ("\u200c", "U+200C", "Sıfır Genişlikli Ayırıcı (ZWNJ)"),
    ("\u200d", "U+200D", "Sıfır Genişlikli Birleştirici (ZWJ)"),
    ("\u200e", "U+200E", "Soldan Sağa İşareti (LRM)"),
    ("\u200f", "U+200F", "Sağdan Sola İşareti (RLM)"),
    ("\u202a", "U+202A", "Soldan Sağa Gömme (LRE)"),
    ("\u202b", "U+202B", "Sağdan Sola Gömme (RLE)"),
    ("\u202c", "U+202C", "Yönlendirme Biçimlendirme Sonu (PDF)"),
    ("\u202d", "U+202D", "Soldan Sağa Geçersiz Kılma (LRO)"),
    ("\u202e", "U+202E", "Sağdan Sola Geçersiz Kılma (RLO)"),
    ("\u2060", "U+2060", "Kelime Birleştirici (Word Joiner)"),
    ("\u2061", "U+2061", "Fonksiyon Uygulama"),
    ("\u2062", "U+2062", "Görünmez Çarpma"),
    ("\u2063", "U+2063", "Görünmez Ayırıcı"),
    ("\u2064", "U+2064", "Görünmez Artı"),
    ("\u2066", "U+2066", "Soldan Sağa İzolasyon (LRI)"),
    ("\u2067", "U+2067", "Sağdan Sola İzolasyon (RLI)"),
    ("\u2068", "U+2068", "Birinci Güçlü İzolasyon (FSI)"),
    ("\u2069", "U+2069", "İzolasyon Sonu (PDI)"),
    ("\ufeff", "U+FEFF", "BOM / Sıfır Genişlikli Kesintisiz Boşluk"),
    ("\u00ad", "U+00AD", "Yumuşak Tire (Soft Hyphen)"),
    ("\u034f", "U+034F", "Birleştirici Grafem Birleştirici (CGJ)"),
    ("\u061c", "U+061C", "Arapça Harf İşareti (ALM)"),
    ("\u180e", "U+180E", "Moğolca Ünlü Ayırıcı"),
    ("\u17b4", "U+17B4", "Khmer Ünlü Kalıntısı AQAA"),
    ("\u17b5", "U+17B5", "Khmer Ünlü Kalıntısı AA"),
    ("\u115f", "U+115F", "Hangul Choseong Dolgu"),
    ("\u1160", "U+1160", "Hangul Jungseong Dolgu"),
    ("\u3164", "U+3164", "Hangul Dolgu Karakteri"),
    ("\uffa0", "U+FFA0", "Halfwidth Hangul Dolgu"),
    # İnce / özel boşluklar — yalnızca metin katmanında (PDF ham baytta E2 80 8x gürültüsü)
    ("\u2000", "U+2000", "En Quad Boşluk"),
    ("\u2001", "U+2001", "Em Quad Boşluk"),
    ("\u2002", "U+2002", "En Boşluk"),
    ("\u2003", "U+2003", "Em Boşluk"),
    ("\u2004", "U+2004", "1/3 Em Boşluk"),
    ("\u2005", "U+2005", "1/4 Em Boşluk"),
    ("\u2006", "U+2006", "1/6 Em Boşluk"),
    ("\u2007", "U+2007", "Rakam Boşluğu"),
    ("\u2008", "U+2008", "Noktalama Boşluğu"),
    ("\u2009", "U+2009", "İnce Boşluk"),
    ("\u200a", "U+200A", "Kılcal Boşluk"),
    ("\u202f", "U+202F", "Dar Bölünmez Boşluk"),
    ("\u205f", "U+205F", "Orta Matematiksel Boşluk"),
    ("\u3000", "U+3000", "Ideografik Boşluk"),
]

# Tek başına raporlanan varyasyon seçicileri (metin katmanı)
_VARIATION_SELECTORS = {chr(c) for c in range(0xFE00, 0xFE10)}
_VARIATION_SELECTORS |= {chr(c) for c in range(0xE0100, 0xE01F0)}

_WATERMARK_CHAR_SET = {ch for ch, _, _ in WATERMARK_CHAR_SPECS}

# Tipografik olarak meşru da olabilen zayıf sinyaller (ham PDF gürültüsüne karşı)
_WEAK_CODES = {"U+00AD", "U+00A0"}
_STRONG_CODES = {
    code for _ch, code, _label in WATERMARK_CHAR_SPECS if code not in _WEAK_CODES
}

# PDF ham bayt taramasında güvenli olanlar (sık steganografi; düşük rastgele çakışma)
_BINARY_SAFE_CODES = {
    "U+200B",  # E2 80 8B
    "U+200C",  # E2 80 8C
    "U+200D",  # E2 80 8D
    "U+200E",
    "U+200F",
    "U+202A",
    "U+202B",
    "U+202C",
    "U+202D",
    "U+202E",
    "U+2060",  # E2 81 A0
    "U+FEFF",  # EF BB BF
    "U+00AD",  # C2 AD — tek bayt 0xAD sayılmaz
    "U+00A0",  # C2 A0
}


def _empty_result() -> dict[str, Any]:
    return {
        "total_count": 0,
        "zero_width_count": 0,
        "nbsp_count": 0,
        "nbsp_density_percent": 0.0,
        "details": [],
        "source": "text",
    }


def _merge_counts(base: dict[str, int], extra: dict[str, int]) -> dict[str, int]:
    """Aynı kod noktası için çift sayımı önlemek üzere maksimumu alır."""
    merged = dict(base)
    for code, count in extra.items():
        merged[code] = max(merged.get(code, 0), count)
    return merged


def _counts_from_text(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    if not text:
        return counts
    for char, code, _label in WATERMARK_CHAR_SPECS:
        n = text.count(char)
        if n:
            counts[code] = counts.get(code, 0) + n

    vs_count = sum(1 for ch in text if ch in _VARIATION_SELECTORS)
    if vs_count >= 1:
        counts["U+FE00.."] = counts.get("U+FE00..", 0) + vs_count
    return counts


def _counts_from_bytes(data: bytes, *, pdf_mode: bool = False) -> dict[str, int]:
    """
    Ham dosyada ayırt edici UTF-8 dizileri ve PDF hex string (<200B>, <FEFF200B>)
    biçiminde gömülü görünmez karakterleri arar.

    PDF modunda U+2000–200A gibi ince boşluklar taranmaz; sıkıştırılmış font
    verisinde E2 80 80… rastgele dizileri sahte pozitif üretir.
    """
    counts: dict[str, int] = {}
    if not data:
        return counts

    for char, code, _label in WATERMARK_CHAR_SPECS:
        if pdf_mode and code not in _BINARY_SAFE_CODES:
            continue

        cp = ord(char)
        utf8 = char.encode("utf-8")
        n = 0

        # Çok baytlı UTF-8 (ZWSP=E2 80 8B, soft hyphen=C2 AD) güvenli ve ayırt edicidir
        if len(utf8) >= 2:
            n += data.count(utf8)

        # PDF Unicode hex string: <FEFF200B> veya <200B>
        hex_cp = f"{cp:04X}".encode("ascii")
        hex_cp_l = f"{cp:04x}".encode("ascii")
        for pat in (hex_cp, hex_cp_l):
            n += len(re.findall(rb"<\s*(?:FEFF|feff|FFFE|fffe)?" + re.escape(pat) + rb"\s*>", data))
            n += len(
                re.findall(
                    rb"<\s*(?:FEFF|feff)(?:[0-9A-Fa-f]{4})*"
                    + re.escape(pat)
                    + rb"(?:[0-9A-Fa-f]{4})*\s*>",
                    data,
                )
            )

        if n:
            counts[code] = counts.get(code, 0) + n

    return counts


def _printable_ratio(text: str) -> float:
    if not text:
        return 0.0
    ok = sum(1 for ch in text if ch.isprintable() or ch in "\n\r\t" or ch in _WATERMARK_CHAR_SET)
    return ok / max(len(text), 1)


def _looks_like_pdf_text_stream(data: bytes) -> bool:
    """Font/image akışlarını elemek için PDF metin operatörlerine bakır."""
    if not data or len(data) < 8:
        return False
    # Tipik content stream ipuçları
    markers = (b" BT", b"BT\n", b"BT\r", b"ET", b"Tj", b"TJ", b"T*", b" Td", b" TD", b"'", b"\"")
    hits = sum(1 for m in markers if m in data)
    return hits >= 2


def _safe_decode_stream(data: bytes) -> str:
    """
    İkili PDF akışını latin-1 / sahte UTF-16 ile zehirlemeden metne çevirir.

    BOM'suz UTF-16BE tahmini bilerek kullanılmaz: font baytlarındaki
    ``20 0B`` gibi diziler U+200B sahte pozitifleri üretir.
    """
    if not data:
        return ""
    if data.startswith(b"\xfe\xff"):
        decoded = data.decode("utf-16-be", errors="ignore")
        return decoded if _printable_ratio(decoded) >= 0.85 else ""
    if data.startswith(b"\xff\xfe"):
        decoded = data.decode("utf-16-le", errors="ignore")
        return decoded if _printable_ratio(decoded) >= 0.85 else ""

    decoded = data.decode("utf-8", errors="ignore")
    if _printable_ratio(decoded) >= 0.85 and len(decoded) >= 12:
        return decoded
    return ""


def _decode_pdf_streams(file_bytes: bytes) -> str:
    """PDF içerik akışlarını mümkün olduğunca metne çözer (FlateDecode dahil)."""
    chunks: list[str] = []

    # Birçok PDF'de endstream'ten önce satır sonu yoktur; \n zorunlu tutulmamalı
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", file_bytes, re.DOTALL):
        raw = match.group(1)
        if raw.startswith(b"\r\n"):
            raw = raw[2:]
        elif raw.startswith(b"\n") or raw.startswith(b"\r"):
            raw = raw[1:]

        candidates: list[bytes] = []
        try:
            candidates.append(zlib.decompress(raw))
        except Exception:
            try:
                candidates.append(zlib.decompress(raw, -15))
            except Exception:
                candidates.append(raw)

        for cand in candidates:
            if not _looks_like_pdf_text_stream(cand):
                # Operatör yoksa yine de yüksek kaliteli UTF-8 metin olabilir
                decoded = _safe_decode_stream(cand)
                if decoded and _printable_ratio(decoded) >= 0.92:
                    # Yalnızca güçlü sıfır genişlikli karakterleri almak için
                    # ham metni değil, güvenli alt kümeyi sayacağız — yine de ekle
                    chunks.append(decoded)
                continue
            decoded = _safe_decode_stream(cand)
            if decoded:
                chunks.append(decoded)

    return "\n".join(chunks)


def _label_for_code(code: str) -> str:
    for _ch, c, label in WATERMARK_CHAR_SPECS:
        if c == code:
            return label
    if code == "U+FE00..":
        return "Varyasyon Seçicileri (Steganografi)"
    if code == "U+00A0":
        return "Bölünmez Boşluk (NBSP)"
    return code


def _result_from_counts(
    counts: dict[str, int],
    text_for_nbsp: str = "",
    source: str = "text",
) -> dict[str, Any]:
    details: list[dict[str, Any]] = []
    zero_width_count = 0
    strong_count = sum(c for code, c in counts.items() if code in _STRONG_CODES)
    is_text_like = source in {"text", "text-binary", "docx-binary", "merged"} or source.startswith(
        "text"
    )

    for code, count in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        if code == "U+00A0":
            continue

        # Yumuşak tire:
        # - Metin katmanında Phase 3 gibi 1+ yeterli (LLM/Word çıktısında gerçek sinyal)
        # - Ham PDF'de latin-1 gürültüsüne karşı: yalnızca güçlü filigran varken veya yüksek sayıda
        if code == "U+00AD":
            if is_text_like and count >= 1:
                pass
            elif strong_count > 0 and count >= 1:
                pass
            elif count >= 8:
                pass
            else:
                continue

        zero_width_count += count
        details.append(
            {
                "code": code,
                "label": _label_for_code(code),
                "count": count,
            }
        )

    nbsp_count = text_for_nbsp.count("\u00a0") if text_for_nbsp else counts.get("U+00A0", 0)
    total_chars = max(len(text_for_nbsp), 1) if text_for_nbsp else 1
    nbsp_density = round((nbsp_count / total_chars) * 100, 2) if text_for_nbsp else 0.0

    # NBSP: metin katmanında Phase 3 gibi düşük eşik; ham PDF'de daha temkinli
    if source.endswith("binary") and "pdf" in source and strong_count == 0:
        nbsp_flagged = nbsp_count if (nbsp_density >= 2.0 and nbsp_count >= 3) else 0
    elif is_text_like:
        nbsp_flagged = nbsp_count if nbsp_count >= 1 else 0
    else:
        nbsp_flagged = nbsp_count if (nbsp_count >= 2 or nbsp_density >= 1.0) else 0

    if nbsp_flagged > 0:
        details.append(
            {
                "code": "U+00A0",
                "label": f"Bölünmez Boşluk Yoğunluğu (%{nbsp_density})",
                "count": nbsp_flagged,
            }
        )

    return {
        "total_count": zero_width_count + nbsp_flagged,
        "zero_width_count": zero_width_count,
        "nbsp_count": nbsp_count,
        "nbsp_density_percent": nbsp_density,
        "details": details,
        "source": source,
    }


def scan_watermarks(text: str) -> dict[str, Any]:
    """Metin içindeki görünmez / sıfır genişlikli Unicode karakterlerini tarar."""
    if not text:
        return _empty_result()
    counts = _counts_from_text(text)
    return _result_from_counts(counts, text_for_nbsp=text, source="text")


def scan_file_watermarks(file_bytes: bytes | None, file_name: str = "") -> dict[str, Any]:
    """
    Ham dosya baytlarında ve PDF içerik akışlarında gizli Unicode arar.
    extract_text ile kaybolan filigranları yakalamak için kullanılır.
    """
    if not file_bytes:
        return _empty_result()

    lower_name = (file_name or "").lower()
    is_pdf = lower_name.endswith(".pdf") or file_bytes[:4] == b"%PDF"
    counts = _counts_from_bytes(file_bytes, pdf_mode=is_pdf)

    decoded_text = ""
    source = "binary"

    if is_pdf:
        source = "pdf-binary"
        decoded_text = _decode_pdf_streams(file_bytes)
        # Çözülmüş PDF akışı font/binary kalıntısı içerebilir; yalnızca
        # ayırt edici sıfır genişlikli / BOM / soft-hyphen kodlarını al
        text_counts = {
            code: n
            for code, n in _counts_from_text(decoded_text).items()
            if code in _BINARY_SAFE_CODES
        }
        counts = _merge_counts(counts, text_counts)
    elif lower_name.endswith(".docx"):
        source = "docx-binary"
        try:
            import zipfile
            from io import BytesIO

            with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
                for name in zf.namelist():
                    if not name.endswith(".xml"):
                        continue
                    try:
                        xml_bytes = zf.read(name)
                    except Exception:
                        continue
                    counts = _merge_counts(counts, _counts_from_bytes(xml_bytes, pdf_mode=False))
                    try:
                        xml_text = xml_bytes.decode("utf-8", errors="ignore")
                    except Exception:
                        continue
                    counts = _merge_counts(counts, _counts_from_text(xml_text))
                    decoded_text += xml_text
        except Exception:
            pass
    else:
        source = "text-binary"
        try:
            decoded_text = file_bytes.decode("utf-8", errors="ignore")
        except Exception:
            decoded_text = ""
        # latin-1'e düşme: tek bayt 0xAD/0xA0 sahte filigran üretir
        if decoded_text:
            counts = _merge_counts(counts, _counts_from_text(decoded_text))

    return _result_from_counts(counts, text_for_nbsp=decoded_text, source=source)


def merge_watermark_results(*results: dict[str, Any]) -> dict[str, Any]:
    """Birden fazla tarama sonucunu kod bazında birleştirir."""
    counts: dict[str, int] = {}
    nbsp_count = 0
    sources: list[str] = []

    for result in results:
        if not result:
            continue
        sources.append(str(result.get("source", "")))
        for detail in result.get("details") or []:
            code = detail.get("code") or ""
            count = int(detail.get("count") or 0)
            if not code or count <= 0:
                continue
            if code == "U+00A0":
                nbsp_count = max(nbsp_count, count)
                continue
            counts[code] = max(counts.get(code, 0), count)

    # merged kaynak: metin hassasiyeti (Phase 3) korunur
    merged = _result_from_counts(counts, text_for_nbsp="", source="merged")
    if nbsp_count > 0:
        # Zaten details'ta yoksa ekle
        if not any(d.get("code") == "U+00A0" for d in merged["details"]):
            merged["details"].append(
                {
                    "code": "U+00A0",
                    "label": "Bölünmez Boşluk (NBSP)",
                    "count": nbsp_count,
                }
            )
            merged["total_count"] += nbsp_count
        merged["nbsp_count"] = max(merged.get("nbsp_count", 0), nbsp_count)

    merged["source"] = "+".join(s for s in sources if s) or "merged"
    return merged


def preserve_invisible_chars(text: str) -> str:
    """Görünmez karakterleri koruyarak yalnızca uçtaki klasik boşlukları temizler."""
    if not text:
        return text
    return text.strip(" \t\r\n\f\v")


def highlight_invisible_for_debug(text: str) -> str:
    """Test/debug: görünmez karakterleri kod noktalarıyla görünür yapar."""
    out = []
    for ch in text:
        if ch in _WATERMARK_CHAR_SET or ch in _VARIATION_SELECTORS or ch == "\u00a0":
            out.append(f"[U+{ord(ch):04X}]")
        else:
            out.append(ch)
    return "".join(out)
