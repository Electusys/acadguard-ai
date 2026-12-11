import os
import re
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# Güçlü LLM kalıpları (insan akademik metinde daha seyrek)
LLM_STRONG_CONNECTORS: list[str] = [
    "sonuç olarak",
    "bununla birlikte",
    "öte yandan",
    "bu bağlamda",
    "özetlemek gerekirse",
    "dikkat çekici bir şekilde",
    "diğer bir deyişle",
    "bir başka deyişle",
    "bu doğrultuda",
    "göz ardı edilemez",
    "göz ardı edilmemelidir",
    "doğru kullanıldığında",
    "doğru yönetildiğinde",
    "en sağlıklı yaklaşım",
    "ne tek başına",
    "bunlara ek olarak",
    "in conclusion",
    "furthermore",
    "moreover",
    "additionally",
    "on the other hand",
    "in this context",
    "as a result",
]

# Zayıf / ortak akademik ifadeler (tek başına yüksek skor üretmez)
LLM_WEAK_CONNECTORS: list[str] = [
    "günümüzde",
    "bu nedenle",
    "bu yüzden",
    "aynı zamanda",
    "örneğin",
    "özellikle",
    "son olarak",
    "genel olarak",
    "kısaca",
    "söz konusu",
    "büyük ölçüde",
    "önemli ölçüde",
    "kaçınılmaz",
    "for example",
]

LLM_CONNECTORS: list[str] = LLM_STRONG_CONNECTORS + LLM_WEAK_CONNECTORS

# Üretken modellerin sık kullandığı formül cümle parçaları
LLM_FORMULA_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\byararları\b.*\bzararları\b", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bavantaj\w*\b.*\bdezavantaj\w*\b", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bfırsat\w*\b.*\brisk\w*\b", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bhem\b.{0,40}\bhem\b", re.IGNORECASE),
    re.compile(r"\bsadece\b.{0,50}\bde[ğg]il\b", re.IGNORECASE),
    re.compile(r"\bne\b.{0,30}\bne\b", re.IGNORECASE),
    re.compile(r"\bdoğru (?:kullanıldığ|yönetildiğ)\w*\b", re.IGNORECASE),
    re.compile(r"\binsan(?:ların|ın)? (?:iş|hayat|düşün)\w*", re.IGNORECASE),
    re.compile(r"\bgünümüz(?:de)?\b.{0,40}\b(?:alan|teknoloji|geliş)\w*", re.IGNORECASE),
]

# Türkçe LLM metinlerinde sık görülen resmi fiil/kalıp uçları
LLM_STYLE_MARKERS: list[str] = [
    "bulunmaktadır",
    "sağlamaktadır",
    "kullanılmaktadır",
    "görülmektedir",
    "yol açabilir",
    "hâle gelmesi",
    "hale gelmesi",
    "olumsuz etkileyebilir",
    "düşünülmemelidir",
    "faydalanabilir",
    "kolaylaştırması",
    "iş yükünü azaltması",
    "hayatımızı kolaylaştırırken",
    "beraberinde ciddi riskler",
    "bir diğer büyük tehlike",
    "derin sahte",
    "toplumsal güveni",
    "göz ardı edilemeyecek",
    "yol açabiliyor",
    "mahreiyeti",
    "önyargıları",
    "adaletsiz",
    "eleştirel düşünme",
    "insan denetimi",
    "etik kurallar",
    "aşırı bağımlılık",
    "gerçek öğrenme",
]

# Sohbet arayüzünden kopyalanan asistan/kullanıcı artıkları
CHAT_BOILERPLATE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*yazar\s*m[ıi]s[ıi]n", re.IGNORECASE),
    re.compile(r"\bistersen\b.{0,80}\b(?:uyarlayabilir|ekleyebilir|yazabilir|düzenleyebilir)", re.IGNORECASE),
    re.compile(r"\bbaşlık ekleyebilirim\b", re.IGNORECASE),
    re.compile(r"\bsize nasıl yardımcı\b", re.IGNORECASE),
    re.compile(r"\belbette[!.,]?\s*(?:işte|aşağıda)?\b", re.IGNORECASE),
    re.compile(r"\b(?:tabii|tabi) ki[!.,]?\b", re.IGNORECASE),
    re.compile(r"\basağıda (?:bir |örnek )?metin\b", re.IGNORECASE),
]


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+", text.lower())


def _split_sentences(text: str) -> list[str]:
    raw_sentences = re.split(r"[.!?]+", text)
    return [s.strip() for s in raw_sentences if len(_tokenize_words(s)) >= 2]


def _strip_page_markers(text: str) -> str:
    """PDF altlıklarındaki 'Page X of Y' satırlarını temizler."""
    cleaned = re.sub(r"(?im)^\s*page\s+\d+\s+of\s+\d+\s*$", " ", text or "")
    cleaned = re.sub(r"(?i)\bpage\s+\d+\s+of\s+\d+\b", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _is_fragment(text: str, word_count: int) -> bool:
    """Başlık kırıntısı veya analiz dışı kısa parçaları ayıklar."""
    cleaned = _strip_page_markers(text)
    cleaned_words = len(_tokenize_words(cleaned))
    if cleaned_words < 15 and word_count < 20:
        return True
    if re.fullmatch(r"[\d\s./\-–—]+", (cleaned or "").lower()):
        return True
    # Neredeyse yalnızca sayfa numarası kalan parçalar
    if cleaned_words < 8:
        return True
    return False


def is_chat_boilerplate(text: str) -> bool:
    """ChatGPT/Claude sohbetinden kopyalanan komut veya asistan teklif satırlarını tanır."""
    if not text or not text.strip():
        return False
    sample = text.strip()
    if len(_tokenize_words(sample)) <= 12 and sample.endswith("?"):
        return True
    return any(pat.search(sample) for pat in CHAT_BOILERPLATE_PATTERNS)


def _compute_stylometry(text: str) -> tuple[float, float, list[str], int, float, int]:
    """
    Burstiness, TTR, kalıp bağlaçlar, ortalama cümle uzunluğu ve formül örüntüsü sayısı.
    """
    words = _tokenize_words(text)
    word_count = len(words)
    if word_count == 0:
        return 0.0, 0.0, [], 0, 0.0, 0

    ttr = round(len(set(words)) / word_count, 3)

    sentences = _split_sentences(text)
    mean_len = 0.0
    if len(sentences) >= 2:
        lengths = np.array([len(_tokenize_words(s)) for s in sentences], dtype=float)
        mean_len = float(np.mean(lengths))
        std_len = float(np.std(lengths))
        burstiness = round(std_len / mean_len, 3) if mean_len > 0 else 0.0
    elif len(sentences) == 1:
        mean_len = float(len(_tokenize_words(sentences[0])))
        burstiness = 0.0
    else:
        burstiness = 0.0

    lower_text = text.lower()
    matched_connectors = [conn for conn in LLM_CONNECTORS if conn in lower_text]
    style_markers = [m for m in LLM_STYLE_MARKERS if m in lower_text]

    formula_hits = sum(1 for pat in LLM_FORMULA_PATTERNS if pat.search(text))
    return (
        burstiness,
        ttr,
        matched_connectors,
        word_count,
        round(mean_len, 2),
        formula_hits,
        style_markers,
    )


def _score_llm_probability(
    burstiness: float,
    ttr: float,
    connectors: list[str],
    word_count: int,
    mean_sentence_len: float,
    formula_hits: int,
    hidden_count: int,
    style_markers: list[str] | None = None,
) -> float:
    """Yerel stilometri sinyallerinden LLM olasılık skoru üretir."""
    if word_count < 8:
        return 0.0

    style_markers = style_markers or []
    strong = [c for c in connectors if c in LLM_STRONG_CONNECTORS]
    weak = [c for c in connectors if c in LLM_WEAK_CONNECTORS]
    signal_count = (
        len(strong)
        + min(2, len(weak))
        + (1 if formula_hits else 0)
        + min(2, len(style_markers))
    )

    score = 14.0
    style_rich = len(style_markers) >= 2

    # Cümle ritmi: tek başına yeterli değil; LLM üslup işaretleri varken yüksek burstiness'i aşırı cezalandırma
    if burstiness == 0.0 and word_count >= 30:
        score += 14.0 if signal_count >= 2 else 6.0
    elif burstiness < 0.18:
        score += 18.0 if signal_count >= 1 else 10.0
    elif burstiness < 0.28:
        score += 14.0
    elif burstiness < 0.38:
        score += 9.0
    elif burstiness < 0.50:
        score += 4.0
    else:
        score -= 3.0 if style_rich else 10.0

    if 12.0 <= mean_sentence_len <= 26.0:
        score += 6.0
    elif mean_sentence_len > 35.0:
        score -= 3.0

    if word_count >= 90:
        if ttr < 0.55:
            score += 12.0
        elif ttr < 0.68:
            score += 7.0
        elif ttr < 0.78:
            score += 3.0
    elif word_count >= 40 and ttr < 0.68:
        score += 5.0

    # Güçlü kalıplar daha ağır; zayıf ortak ifadeler sınırlı
    if strong:
        score += min(26.0, 7.0 + len(strong) * 5.5)
    if weak:
        score += min(8.0, len(weak) * 2.0)

    if formula_hits:
        score += min(16.0, 5.0 + formula_hits * 4.0)

    if style_markers:
        score += min(18.0, 4.0 + len(style_markers) * 3.5)

    if hidden_count > 0:
        score += min(28.0, hidden_count * 5.0)

    # Çoklu sinyal birleşince polisajlı / sohbet-LLM metinleri için ek yükseltme
    if word_count >= 35 and signal_count >= 3 and (burstiness < 0.40 or style_rich):
        score += 12.0
    elif word_count >= 35 and signal_count >= 2 and (burstiness < 0.36 or style_rich):
        score += 7.0

    # Tek cümlelik kısa paragraflarda aşırı şişirmeyi engelle
    if word_count < 25 and signal_count <= 1:
        score = min(score, 42.0)

    return round(max(5.0, min(96.0, score)), 1)


def _build_local_editorial_note(
    ai_prob: float,
    burstiness: float,
    ttr: float,
    connectors: list[str],
    hidden_char_count: int,
    is_outlier: bool,
    word_count: int,
    formula_hits: int,
) -> str:
    """Dış API kullanmadan yerel metriklerden resmi Türkçe editoryal gerekçe üretir."""
    if word_count < 8:
        return "Kısa başlık veya geçiş satırı olduğu için istatistiksel stilometri değerlendirmesi sınırlıdır."

    reasons: list[str] = []

    if ai_prob >= 70:
        reasons.append(
            f"Yüksek İstatistiksel LLM Örüntüsü (%{ai_prob}) gözlemlendi; cümle uzunluğu dalgalanması "
            f"düşük/orta (Burstiness: {burstiness}) ve kelime çeşitliliği {ttr} düzeyindedir."
        )
    elif ai_prob >= 45:
        reasons.append(
            f"Orta düzey istatistiksel tekdüzelik (%{ai_prob}) saptandı (Burstiness: {burstiness}, TTR: {ttr}); "
            "editoryal inceleme önerilir."
        )
    else:
        reasons.append(
            f"Doğal cümle ritmi ve sözcük çeşitliliği tespit edildi (Burstiness: {burstiness}, TTR: {ttr}); "
            "düşük LLM örüntüsü."
        )

    extras: list[str] = []
    if connectors:
        extras.append(f"kalıp geçiş ifadeleri ({', '.join(connectors[:4])})")
    if formula_hits:
        extras.append("dengeli yarar/zarar veya formül cümle yapısı")
    if hidden_char_count > 0:
        extras.append(f"{hidden_char_count} adet gizli Unicode filigran karakteri")
    if is_outlier:
        extras.append("makale geneline kıyasla belirgin üslup sapması (Outlier)")

    if extras:
        reasons.append("Ek bulgular: " + ", ".join(extras) + ".")

    return " ".join(reasons)


def _generate_gemini_note(
    paragraph_text: str,
    ai_prob: float,
    burstiness: float,
    ttr: float,
    is_outlier: bool,
    hidden_char_count: int,
    *,
    api_key: str,
) -> str | None:
    """Opsiyonel Gemini API ile 2 cümlelik resmi Türkçe editoryal gerekçe üretir."""
    try:
        from google import genai

        prompt = (
            "Sen akademik dergi editörlerine destek veren bir metin denetim uzmanısın. "
            "Aşağıdaki akademik metin için kesin yargı ('Kesin AI' gibi) kullanmadan, "
            "'Yüksek İstatistiksel LLM Örüntüsü' veya 'İnceleme Önerilir' dilinde en fazla 2 cümlelik "
            "resmi Türkçe teknik gerekçe yaz.\n\n"
            f"Metrikler: AI Skoru=%{ai_prob}, Burstiness={burstiness}, TTR={ttr}, "
            f"Üslup Sapması (Outlier)={is_outlier}, Gizli Unicode={hidden_char_count}.\n"
            f"Metinden kesit:\n{paragraph_text[:1200]}"
        )
        with genai.Client(api_key=api_key, vertexai=False) as client:
            interaction = client.interactions.create(
                model="gemini-3.5-flash-lite",
                input=prompt,
                store=False,
            )
        return (interaction.output_text or "").strip() or None
    except Exception:
        return None


def analyze_document_ai(
    paragraphs: list[dict[str, Any]],
    local_only: bool = True,
    *,
    gemini_api_key: str = "",
) -> list[dict[str, Any]]:
    """
    Üç katmanlı yapay zeka ve stilometri analizi:
    - Katman 3A: Yerel İstatistiksel Stilometri (Burstiness, TTR, Kalıp Bağlaçlar, Formül Yapı)
    - Katman 3C: Denetimsiz Öğrenme ile Makale İçi Üslup Tutarsızlığı (TF-IDF + Kosinüs Uzaklığı)
    - Katman 3B: Opsiyonel Hibrit Editoryal Gerekçe (Gemini API veya Yerel Deterministik Not)
    """
    if not local_only:
        gemini_api_key = gemini_api_key.strip() or os.environ.get("GEMINI_API_KEY", "").strip()

    results: list[dict[str, Any]] = []
    body_indices: list[int] = []
    body_texts: list[str] = []
    scored_body_indices: list[int] = []

    for idx, p in enumerate(paragraphs):
        text = p.get("text", "")
        is_ref = bool(p.get("is_reference", False))
        hidden_count = int(p.get("hidden_char_count", 0))

        if is_ref:
            results.append(
                {
                    "ai_probability": 0.0,
                    "burstiness_score": 0.0,
                    "ttr_score": 0.0,
                    "is_style_outlier": False,
                    "ai_editorial_note": "Kaynakça bölümü istatistiksel yapay zeka ve üslup analizinden hariç tutuldu.",
                    "exclude_from_overall": True,
                }
            )
            continue

        if len(text.split()) <= 40 and is_chat_boilerplate(text):
            results.append(
                {
                    "ai_probability": 0.0,
                    "burstiness_score": 0.0,
                    "ttr_score": 0.0,
                    "is_style_outlier": False,
                    "ai_editorial_note": (
                        "Sohbet arayüzünden kopyalanmış komut/asistan teklif satırı olduğu için "
                        "genel yapay zeka izi ortalamasına dahil edilmedi."
                    ),
                    "exclude_from_overall": True,
                }
            )
            continue

        analysis_text = _strip_page_markers(text) or text
        (
            burstiness,
            ttr,
            connectors,
            word_count,
            mean_len,
            formula_hits,
            style_markers,
        ) = _compute_stylometry(analysis_text)
        is_fragment = _is_fragment(text, word_count)

        if is_fragment:
            raw = _score_llm_probability(
                burstiness,
                ttr,
                connectors,
                word_count,
                mean_len,
                formula_hits,
                hidden_count,
                style_markers,
            )
            base_score = 0.0 if word_count < 8 else round(min(40.0, raw * 0.5), 1)
        else:
            base_score = _score_llm_probability(
                burstiness,
                ttr,
                connectors,
                word_count,
                mean_len,
                formula_hits,
                hidden_count,
                style_markers,
            )
            body_indices.append(idx)
            body_texts.append(analysis_text)
            scored_body_indices.append(idx)

        results.append(
            {
                "ai_probability": base_score,
                "burstiness_score": burstiness,
                "ttr_score": ttr,
                "is_style_outlier": False,
                "ai_editorial_note": "",
                "exclude_from_overall": is_fragment,
                "_connectors": connectors,
                "_word_count": word_count,
                "_hidden_count": hidden_count,
                "_text": text,
                "_formula_hits": formula_hits,
                "_is_fragment": is_fragment,
            }
        )

    # Belge düzeyinde yarar/zarar, fırsat/risk veya avantaj/dezavantaj formül yapısı
    joined_body = " ".join(body_texts).lower()
    doc_formula = bool(
        re.search(r"yarar\w*.{0,1600}zarar\w*", joined_body, re.IGNORECASE | re.DOTALL)
        or re.search(r"avantaj\w*.{0,1600}dezavantaj\w*", joined_body, re.IGNORECASE | re.DOTALL)
        or re.search(r"fırsat\w*.{0,1600}risk\w*", joined_body, re.IGNORECASE | re.DOTALL)
        or re.search(r"kolaylaştır\w*.{0,1600}(?:risk|tehlike|zarar)\w*", joined_body, re.IGNORECASE | re.DOTALL)
    )
    if doc_formula and scored_body_indices:
        for i in scored_body_indices:
            results[i]["ai_probability"] = round(
                min(96.0, results[i]["ai_probability"] + 8.0),
                1,
            )
            results[i]["_formula_hits"] = max(1, int(results[i].get("_formula_hits", 0)))

    # Belge geneli tutarlılık: anlamlı paragraflar birlikte yüksek LLM örüntüsü gösteriyorsa hafif yükselt
    if len(scored_body_indices) >= 2:
        body_scores = [results[i]["ai_probability"] for i in scored_body_indices]
        mean_body = float(np.mean(body_scores))
        std_body = float(np.std(body_scores))
        if mean_body >= 58.0 and std_body <= 12.0:
            for i in scored_body_indices:
                results[i]["ai_probability"] = round(
                    min(96.0, results[i]["ai_probability"] + 5.0),
                    1,
                )
        elif mean_body >= 48.0 and std_body <= 16.0:
            for i in scored_body_indices:
                results[i]["ai_probability"] = round(
                    min(96.0, results[i]["ai_probability"] + 4.0),
                    1,
                )

    # Katman 3C: Outlier tespiti
    if len(body_indices) >= 4:
        try:
            vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
            tfidf_matrix = vectorizer.fit_transform(body_texts)
            centroid = np.asarray(tfidf_matrix.mean(axis=0))
            similarities = cosine_similarity(tfidf_matrix, centroid).flatten()
            distances = 1.0 - similarities

            mean_dist = float(np.mean(distances))
            std_dist = float(np.std(distances))
            threshold = mean_dist + (0.65 * std_dist)

            for pos, orig_idx in enumerate(body_indices):
                dist = float(distances[pos])
                if std_dist > 0.005 and dist > threshold and dist >= 0.50:
                    results[orig_idx]["is_style_outlier"] = True
                    boosted = min(98.0, round(results[orig_idx]["ai_probability"] + 8.5, 1))
                    results[orig_idx]["ai_probability"] = boosted
        except Exception:
            pass

    # Katman 3B: Editoryal Gerekçe Üretimi
    for item in results:
        if "_word_count" not in item:
            item.setdefault("exclude_from_overall", True)
            continue

        ai_prob = item["ai_probability"]
        burstiness = item["burstiness_score"]
        ttr = item["ttr_score"]
        is_outlier = item["is_style_outlier"]
        hidden_count = item["_hidden_count"]
        connectors = item["_connectors"]
        word_count = item["_word_count"]
        text = item["_text"]
        formula_hits = item["_formula_hits"]

        note = None
        item["gemini_status"] = "skipped"
        if not local_only and not gemini_api_key:
            item["gemini_status"] = "missing_key"
        if not local_only and gemini_api_key and ai_prob >= 60.0:
            note = _generate_gemini_note(
                paragraph_text=text,
                ai_prob=ai_prob,
                burstiness=burstiness,
                ttr=ttr,
                is_outlier=is_outlier,
                hidden_char_count=hidden_count,
                api_key=gemini_api_key,
            )
            item["gemini_status"] = "used" if note else "failed"

        if not note:
            note = _build_local_editorial_note(
                ai_prob=ai_prob,
                burstiness=burstiness,
                ttr=ttr,
                connectors=connectors,
                hidden_char_count=hidden_count,
                is_outlier=is_outlier,
                word_count=word_count,
                formula_hits=formula_hits,
            )

        source = "Gemini" if item["gemini_status"] == "used" else "Yerel analiz"
        item["ai_editorial_note"] = f"{source} — {note}"
        item.setdefault("exclude_from_overall", bool(item.get("_is_fragment")))
        for tmp_key in (
            "_connectors",
            "_word_count",
            "_hidden_count",
            "_text",
            "_formula_hits",
            "_is_fragment",
        ):
            item.pop(tmp_key, None)

    return results
