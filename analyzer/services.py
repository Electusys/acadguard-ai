import hashlib
import re
from typing import Any


MOCK_ACADEMIC_SECTIONS = [
    (
        "Özet",
        "Bu çalışma, yükseköğretim kurumlarında üretken yapay zeka araçlarının akademik yazım süreçlerine entegrasyonunu ve bu süreçte ortaya çıkan özgünlük, etik ve denetim sorunlarını incelemektedir. Araştırma kapsamında ulusal akademik dergilerde yayımlanan güncel politikalar ile taslak metinlerdeki dilsel örüntüler karşılaştırmalı olarak değerlendirilmiştir.",
        False,
    ),
    (
        "Giriş",
        "Son yıllarda büyük dil modellerinin hızla yaygınlaşması, bilimsel yayın üretim süreçlerinde köklü dönüşümlere yol açmıştır. Araştırmacıların literatür taraması, taslak oluşturma ve dil düzenleme aşamalarında yapay zeka destekli sistemlerden yararlanması, geleneksel intihal tespit yöntemlerinin ötesinde yeni doğrulama mekanizmalarının geliştirilmesini zorunlu kılmaktadır.",
        False,
    ),
    (
        "Literatür Taraması",
        "Uluslararası dizinlerde yer alan akademik çalışmalar, yapay zeka tarafından üretilen metinlerin yüksek tutarlılık ve düşük sözdizimsel çeşitlilik sergilediğini ortaya koymaktadır. Bununla birlikte, metin içerisine yerleştirilen sıfır genişlikli boşluk ve görünmez Unicode karakterleri aracılığıyla dijital filigranlama tekniklerinin de tartışıldığı görülmektedir.",
        False,
    ),
    (
        "Yöntem",
        "Çalışmada nitel içerik analizi ve betimsel tarama modeli birlikte kullanılmıştır. Örneklem grubunu oluşturan taslak metinler; cümle uzunluğu dağılımı, sözcük dağarcığı zenginliği, sıfır genişlikli karakter yoğunluğu ve DergiPark açık erişim arşiviyle anlamsal örtüşme ölçütleri çerçevesinde incelenmiştir.",
        False,
    ),
    (
        "Sonuç",
        "Elde edilen bulgular, akademik dergi editörlüklerinin yalnızca klasik kelime eşleşmesine dayalı benzerlik raporlarıyla yetinmemesi gerektiğini göstermektedir. Yapay zeka izi analizi ile görünmez karakter denetiminin eş zamanlı yürütülmesi, bilimsel yayın etiğinin korunmasında kritik bir güvence sağlamaktadır.",
        False,
    ),
    (
        "Kaynakça",
        "Aksoy, M., & Demir, K. (2024). Akademik Yayıncılıkta Yapay Zeka Etiği ve Editoryal Politikalar. Türk Kütüphaneciliği Dergisi, 38(2), 114-132.\nYılmaz, S. (2023). Büyük Dil Modelleri ve Bilimsel Özgünlük Tartışmaları. Yükseköğretim ve Bilim Dergisi, 13(3), 401-415.",
        True,
    ),
]

MOCK_DERGIPARK_SOURCES = [
    "Türk Kütüphaneciliği Dergisi - Akademik Yayıncılıkta Yapay Zeka Etiği (2024)",
    "Yükseköğretim ve Bilim Dergisi - Dijital Çağda Bilimsel Özgünlük Denetimi (2023)",
    "Bilişim Teknolojileri Dergisi - Doğal Dil İşleme Tabanlı Metin Sınıflandırma (2024)",
    "Ankara Üniversitesi Eğitim Bilimleri Fakültesi Dergisi - Araştırma Etiği İlkeleri (2022)",
]


def _split_raw_text(raw_text: str) -> list[tuple[str, str, bool]]:
    """Ham metni paragraflara ayırır ve bölüm başlıklarını tahmin eder."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", raw_text.strip()) if b.strip()]
    if len(blocks) < 2:
        return []

    section_labels = ["Özet", "Giriş", "Literatür Taraması", "Yöntem", "Bulgular", "Sonuç"]
    parsed: list[tuple[str, str, bool]] = []
    for idx, block in enumerate(blocks):
        lower = block.lower()
        is_ref = lower.startswith("kaynakça") or lower.startswith("references") or (
            idx == len(blocks) - 1 and ("(20" in block or "doi:" in lower)
        )
        if is_ref:
            section_name = "Kaynakça"
        elif idx < len(section_labels):
            section_name = section_labels[idx]
        else:
            section_name = f"Bölüm {idx + 1}"
        parsed.append((section_name, block, is_ref))
    return parsed


def mock_analyze(
    title: str,
    file_name: str,
    raw_text: str = "",
    exclude_references: bool = True,
    compare_dergipark: bool = True,
) -> dict[str, Any]:
    """
    Faz 1 için gerçekçi paragraf bazlı yapay zeka, gizli filigran ve DergiPark benzerlik
    analiz verisi üretir. İleride gerçek NLP ve dosya ayrıştırıcı modüllerle değiştirilecektir.
    """
    paragraphs_input = _split_raw_text(raw_text) if raw_text and raw_text.strip() else MOCK_ACADEMIC_SECTIONS

    seed_int = int(hashlib.sha256(f"{title}:{file_name}".encode("utf-8")).hexdigest()[:8], 16)
    paragraph_results: list[dict[str, Any]] = []

    total_words = 0
    ai_scores: list[float] = []
    sim_scores: list[float] = []
    total_hidden_chars = 0

    for idx, (section_name, text, is_ref) in enumerate(paragraphs_input, start=1):
        words = len(text.split())
        total_words += words

        if is_ref and exclude_references:
            paragraph_results.append(
                {
                    "order_no": idx,
                    "section_name": section_name,
                    "text": text,
                    "is_reference": True,
                    "ai_probability": 0.0,
                    "hidden_char_count": 0,
                    "dergipark_similarity": 0.0,
                    "matched_source_title": "",
                    "flag_reason": "Kaynakça bölümü tercih doğrultusunda analiz kapsamı dışında bırakıldı.",
                }
            )
            continue

        variant = (seed_int + idx * 17) % 100

        if variant >= 62:
            ai_prob = round(74.0 + (variant % 21), 1)
            hidden_count = 6 + (variant % 9) if idx in (2, 3, 4) else 0
            sim_score = round(14.0 + (variant % 19), 1) if compare_dergipark else 0.0
            reason_parts = [
                "Yüksek sözdizimsel tekdüzelik ve düşük cümle içi varyans (LLM örüntüsü)."
            ]
            if hidden_count > 0:
                reason_parts.append(
                    f"Metin içinde {hidden_count} adet sıfır genişlikli görünmez Unicode karakteri (U+200B / U+FEFF) saptandı."
                )
            matched_source = (
                MOCK_DERGIPARK_SOURCES[idx % len(MOCK_DERGIPARK_SOURCES)]
                if compare_dergipark and sim_score >= 18.0
                else ""
            )
            flag_reason = " ".join(reason_parts)
        elif variant >= 32:
            ai_prob = round(38.0 + (variant % 24), 1)
            hidden_count = 3 + (variant % 5) if idx == 3 else 0
            sim_score = round(21.0 + (variant % 16), 1) if compare_dergipark else 0.0
            matched_source = (
                MOCK_DERGIPARK_SOURCES[(idx + 1) % len(MOCK_DERGIPARK_SOURCES)]
                if compare_dergipark
                else ""
            )
            if hidden_count > 0:
                flag_reason = (
                    f"Orta düzey yapay zeka olasılığı; ayrıca {hidden_count} adet görünmez Unicode karakteri tespit edildi."
                )
            elif matched_source:
                flag_reason = "DergiPark açık erişim havuzundaki yayınla kavramsal ve ifadesel örtüşme saptandı."
            else:
                flag_reason = "Kısmi şablon cümle yapısı nedeniyle inceleme önerilir."
        else:
            ai_prob = round(6.5 + (variant % 16), 1)
            hidden_count = 0
            sim_score = round(4.0 + (variant % 9), 1) if compare_dergipark else 0.0
            matched_source = ""
            flag_reason = "Özgün akademik ifade yapısı; anlamlı yapay zeka izi veya gizli karakter saptanmadı."

        ai_scores.append(ai_prob)
        sim_scores.append(sim_score)
        total_hidden_chars += hidden_count

        paragraph_results.append(
            {
                "order_no": idx,
                "section_name": section_name,
                "text": text,
                "is_reference": is_ref,
                "ai_probability": ai_prob,
                "hidden_char_count": hidden_count,
                "dergipark_similarity": sim_score,
                "matched_source_title": matched_source,
                "flag_reason": flag_reason,
            }
        )

    overall_ai = round(sum(ai_scores) / len(ai_scores), 1) if ai_scores else 0.0
    overall_sim = round(sum(sim_scores) / len(sim_scores), 1) if sim_scores else 0.0

    return {
        "word_count": total_words,
        "overall_ai_score": overall_ai,
        "overall_similarity_score": overall_sim,
        "has_watermark": total_hidden_chars > 0,
        "hidden_char_count": total_hidden_chars,
        "paragraphs": paragraph_results,
    }
