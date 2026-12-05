"""
DergiPark / açık erişim yayın havuzu benzerlik motoru.

TF-IDF anahtar kavram çıkarımı, güvenli dış indeks sorgusu (OpenAlex / Crossref),
yerel DergiParkCache önbelleği ve kosinüs benzerliği hesaplaması.
Ağ kesintisinde hata yükseltmeden mevcut önbellek ile çalışmaya devam eder.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from analyzer.parser import repair_pdf_turkish_text

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 15.0
HTTP_TIMEOUT = 8
MIN_PARAGRAPH_WORDS = 12
USER_AGENT = (
    "AcadGuardAI/1.0 (Kurumsal Akademik Ozgunluk Denetim Sistemi; "
    "+https://localhost; research-similarity-check)"
)

_TR_STOP_WORDS: set[str] = {
    "bir", "bu", "şu", "ve", "veya", "ile", "için", "icin", "gibi", "daha",
    "çok", "cok", "en", "de", "da", "ki", "mi", "mı", "mu", "mü", "ne",
    "her", "olan", "olarak", "üzere", "uzere", "kadar", "sonra", "önce",
    "once", "ancak", "fakat", "çünkü", "cunku", "ise", "ya", "hem",
    "the", "and", "of", "to", "in", "on", "for", "a", "an", "is", "are",
    "that", "this", "with", "from", "by", "as", "at", "be", "or", "not",
    "etmek", "edilmek", "yapmak", "olmak", "bulunmak", "görülmek", "gorulmek",
    "üzerinde", "uzerinde", "açısından", "acisindan", "bakımından", "bakimindan",
    "şekilde", "sekilde", "biçimde", "bicimde", "kapsamında", "kapsaminda",
    "çalışma", "calisma", "çalışmada", "calismada", "araştırma", "arastirma",
    "makale", "çalışmanın", "calismanin", "sonuç", "sonuc", "giriş", "giris",
}


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+", text.lower())


def _normalize_text(text: str) -> str:
    """PDF kırılmalarını onarıp karşılaştırma için sadeleştirir."""
    return repair_pdf_turkish_text(text or "")


def _clean_title_query(title: str) -> str:
    """Dosya adından / başlıktan arama sorgusu üretir."""
    cleaned = _normalize_text(title or "")
    cleaned = re.sub(r"\[#?\d+\].*$", " ", cleaned)
    cleaned = re.sub(r"\.pdf$", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[_\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:180]


def extract_key_concepts(paragraphs: list[Any], top_n: int = 5) -> list[str]:
    """Gövde paragraflarından TF-IDF ile en ayırt edici anahtar kavramları çıkarır."""
    body_texts = [
        _normalize_text(p.text)
        for p in paragraphs
        if not getattr(p, "is_reference", False)
        and len(_tokenize_words(_normalize_text(getattr(p, "text", "")))) >= 8
    ]
    if not body_texts:
        return []

    corpus = " ".join(body_texts)
    words = [w for w in _tokenize_words(corpus) if len(w) > 3 and w not in _TR_STOP_WORDS]
    if len(words) < 4:
        return words[:top_n]

    try:
        vectorizer = TfidfVectorizer(
            max_features=120,
            ngram_range=(1, 2),
            stop_words=list(_TR_STOP_WORDS),
            token_pattern=r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{3,}",
        )
        matrix = vectorizer.fit_transform([" ".join(words)])
        feature_names = vectorizer.get_feature_names_out()
        scores = np.asarray(matrix.sum(axis=0)).ravel()
        ranked_idx = scores.argsort()[::-1]
        concepts: list[str] = []
        for idx in ranked_idx:
            term = feature_names[idx]
            if term not in concepts:
                concepts.append(term)
            if len(concepts) >= top_n:
                break
        return concepts
    except ValueError:
        freq: dict[str, int] = {}
        for w in words:
            freq[w] = freq.get(w, 0) + 1
        return [w for w, _ in sorted(freq.items(), key=lambda x: x[1], reverse=True)[:top_n]]


def _http_get_json(url: str) -> dict | list | None:
    try:
        import requests
    except ImportError:
        logger.warning("requests kütüphanesi yüklü değil; dış indeks sorgusu atlandı.")
        return None

    try:
        response = requests.get(
            url,
            timeout=HTTP_TIMEOUT,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        if response.status_code != 200:
            return None
        return response.json()
    except Exception as exc:
        logger.info("Dış indeks sorgusu başarısız (%s): %s", url[:80], exc)
        return None


def _upsert_cache(
    article_title: str,
    journal_name: str,
    pub_year: str,
    abstract_text: str,
    dergipark_url: str = "",
) -> Any | None:
    from submissions.models import DergiParkCache

    title = _normalize_text(article_title or "")[:500]
    abstract = _normalize_text(abstract_text or "")
    if not title or len(abstract) < 40:
        return None

    existing = DergiParkCache.objects.filter(article_title=title).first()
    if existing:
        changed = False
        if abstract and abstract != existing.abstract_text:
            existing.abstract_text = abstract
            changed = True
        if journal_name and journal_name != existing.journal_name:
            existing.journal_name = journal_name[:255]
            changed = True
        if pub_year and pub_year != existing.pub_year:
            existing.pub_year = pub_year[:10]
            changed = True
        if dergipark_url and dergipark_url != existing.dergipark_url:
            existing.dergipark_url = dergipark_url
            changed = True
        if changed:
            existing.save()
        return existing

    return DergiParkCache.objects.create(
        article_title=title,
        journal_name=(journal_name or "Açık Erişim Akademik İndeks")[:255],
        pub_year=(pub_year or "")[:10],
        abstract_text=abstract,
        dergipark_url=dergipark_url or "",
    )


def _rebuild_openalex_abstract(inverted_index: dict | None) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        for i in idxs:
            positions.append((i, word))
    if not positions:
        return ""
    positions.sort(key=lambda x: x[0])
    return " ".join(w for _, w in positions)


def _fetch_openalex(query: str, limit: int = 8) -> int:
    if not query or len(query.strip()) < 4:
        return 0

    url = (
        "https://api.openalex.org/works"
        f"?search={quote(query.strip())}"
        "&per_page=10"
        "&select=id,display_name,publication_year,abstract_inverted_index,"
        "primary_location,doi"
    )
    payload = _http_get_json(url)
    if not isinstance(payload, dict):
        return 0

    added = 0
    for work in payload.get("results", [])[:limit]:
        title = work.get("display_name") or ""
        year = str(work.get("publication_year") or "")
        abstract = _rebuild_openalex_abstract(work.get("abstract_inverted_index"))
        if not abstract:
            # Özet yoksa başlığı kısa bir metin olarak kullanma; atla
            continue

        primary = work.get("primary_location") or {}
        source = primary.get("source") or {}
        journal = source.get("display_name") or "OpenAlex Açık Erişim"
        landing = primary.get("landing_page_url") or ""
        doi = work.get("doi") or ""
        link = landing or doi or (work.get("id") or "")

        if _upsert_cache(title, journal, year, abstract, link):
            added += 1
    return added


def _fetch_crossref(query: str, limit: int = 6) -> int:
    if not query or len(query.strip()) < 4:
        return 0

    url = (
        "https://api.crossref.org/works"
        f"?query={quote(query.strip())}"
        "&rows=10"
        "&select=title,abstract,container-title,published-print,published-online,DOI,URL"
    )
    payload = _http_get_json(url)
    if not isinstance(payload, dict):
        return 0

    items = ((payload.get("message") or {}).get("items")) or []
    added = 0
    for item in items[:limit]:
        titles = item.get("title") or []
        title = titles[0] if titles else ""
        abstract_raw = item.get("abstract") or ""
        abstract = re.sub(r"<[^>]+>", " ", abstract_raw)
        abstract = re.sub(r"\s+", " ", abstract).strip()
        if not abstract:
            continue

        containers = item.get("container-title") or []
        journal = containers[0] if containers else "Crossref Akademik İndeks"

        year = ""
        for date_key in ("published-print", "published-online"):
            parts = ((item.get(date_key) or {}).get("date-parts") or [[]])
            if parts and parts[0]:
                year = str(parts[0][0])
                break

        doi = item.get("DOI") or ""
        link = item.get("URL") or (f"https://doi.org/{doi}" if doi else "")

        if _upsert_cache(title, journal, year, abstract, link):
            added += 1
    return added


def _query_external_indexes(queries: list[str]) -> int:
    """Birden fazla sorgu ile OpenAlex / Crossref tarar; hatalarda sessizce devam eder."""
    added = 0
    seen: set[str] = set()
    for raw in queries:
        q = (raw or "").strip()
        if len(q) < 4:
            continue
        key = q.lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            added += _fetch_openalex(q)
        except Exception as exc:
            logger.info("OpenAlex sorgusu atlandı: %s", exc)
        try:
            added += _fetch_crossref(q)
        except Exception as exc:
            logger.info("Crossref sorgusu atlandı: %s", exc)
    return added


def _compute_cosine_matrix(texts_a: list[str], texts_b: list[str]) -> np.ndarray:
    """Kelime + karakter n-gram hibrit TF-IDF kosinüs matrisi."""
    if not texts_a or not texts_b:
        return np.zeros((len(texts_a), len(texts_b)))

    corpus = texts_a + texts_b
    matrices = []

    try:
        word_vec = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 2),
            stop_words=list(_TR_STOP_WORDS),
            token_pattern=r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{2,}",
            sublinear_tf=True,
        )
        matrices.append(word_vec.fit_transform(corpus))
    except ValueError:
        pass

    try:
        char_vec = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(4, 5),
            max_features=4000,
            sublinear_tf=True,
        )
        matrices.append(char_vec.fit_transform(corpus))
    except ValueError:
        pass

    if not matrices:
        return np.zeros((len(texts_a), len(texts_b)))

    # Ortalama kosinüs (kelime + karakter)
    sims = []
    for matrix in matrices:
        a_matrix = matrix[: len(texts_a)]
        b_matrix = matrix[len(texts_a) :]
        sims.append(cosine_similarity(a_matrix, b_matrix))
    return sum(sims) / len(sims)


def _build_document_fingerprint(paragraphs: list[Any]) -> str:
    """Özet / Abstract ve ilk anlamlı gövde paragraflarından belge parmak izi üretir."""
    preferred: list[str] = []
    fallback: list[str] = []

    for p in paragraphs:
        if getattr(p, "is_reference", False):
            continue
        text = _normalize_text(getattr(p, "text", ""))
        words = _tokenize_words(text)
        if len(words) < MIN_PARAGRAPH_WORDS:
            continue
        section = (getattr(p, "section_name", "") or "").lower()
        if "özet" in section or "abstract" in section or "ozet" in section:
            preferred.append(text)
        else:
            fallback.append(text)

    chunks = preferred[:4] if preferred else fallback[:5]
    if not chunks and fallback:
        chunks = fallback[:3]
    return " ".join(chunks)


def _title_overlap_boost(submission_title: str, cache_title: str) -> float:
    """Başlık sözcük örtüşmesine göre 0–12 puanlık editoryal destek skoru."""
    a = set(w for w in _tokenize_words(_normalize_text(submission_title)) if len(w) > 3 and w not in _TR_STOP_WORDS)
    b = set(w for w in _tokenize_words(_normalize_text(cache_title)) if len(w) > 3 and w not in _TR_STOP_WORDS)
    if not a or not b:
        return 0.0
    ratio = len(a & b) / max(1, min(len(a), len(b)))
    if ratio >= 0.55:
        return 12.0
    if ratio >= 0.35:
        return 7.0
    if ratio >= 0.22:
        return 3.0
    return 0.0


def compare_with_dergipark(submission: Any, paragraphs: list[Any]) -> dict[str, Any]:
    """
    Taslak makaleyi DergiPark / açık erişim önbellek havuzuyla karşılaştırır.
    """
    from submissions.models import DergiParkCache, SimilarityMatch

    # Karşılaştırma öncesi PDF karakter kırılmalarını paragraflarda da onar
    for p in paragraphs:
        repaired = _normalize_text(getattr(p, "text", ""))
        if repaired and repaired != p.text:
            p.text = repaired
            p.save(update_fields=["text"])

    body_paragraphs = [
        p for p in paragraphs
        if not getattr(p, "is_reference", False)
        and len(_tokenize_words(_normalize_text(getattr(p, "text", "")))) >= MIN_PARAGRAPH_WORDS
    ]

    concepts = extract_key_concepts(paragraphs, top_n=6)
    title_query = _clean_title_query(getattr(submission, "title", "") or "")
    file_query = _clean_title_query(getattr(submission, "file_name", "") or "")

    search_queries = []
    if title_query:
        search_queries.append(title_query)
    if file_query and file_query.lower() != title_query.lower():
        search_queries.append(file_query)
    if concepts:
        search_queries.append(" ".join(concepts[:5]))
        # Alan odaklı ikinci sorgu: en ayırt edici 3 kavram
        search_queries.append(" ".join(concepts[:3]))

    external_added = _query_external_indexes(search_queries)

    cache_qs = list(DergiParkCache.objects.all())
    if not cache_qs or not body_paragraphs:
        submission.overall_similarity_score = 0.0
        submission.save(update_fields=["overall_similarity_score"])
        SimilarityMatch.objects.filter(submission=submission).delete()
        return {
            "concepts": concepts,
            "external_added": external_added,
            "match_count": 0,
            "overall_similarity": 0.0,
        }

    para_texts = [_normalize_text(p.text) for p in body_paragraphs]
    cache_texts = [_normalize_text(c.abstract_text) for c in cache_qs]
    sim_matrix = _compute_cosine_matrix(para_texts, cache_texts)

    # Belge düzeyi parmak izi (özet ağırlıklı)
    fingerprint = _build_document_fingerprint(paragraphs)
    doc_best_pct = 0.0
    doc_best_article = None
    if fingerprint and len(_tokenize_words(fingerprint)) >= 20:
        doc_row = _compute_cosine_matrix([fingerprint], cache_texts)[0]
        doc_best_j = int(np.argmax(doc_row)) if doc_row.size else -1
        if doc_best_j >= 0:
            doc_best_pct = round(float(doc_row[doc_best_j]) * 100, 1)
            doc_best_article = cache_qs[doc_best_j]
            boost = _title_overlap_boost(title_query or submission.title, doc_best_article.article_title)
            doc_best_pct = round(min(99.5, doc_best_pct + boost), 1)

    SimilarityMatch.objects.filter(submission=submission).delete()

    article_best: dict[int, dict[str, Any]] = {}
    weighted_sum = 0.0
    weight_total = 0.0

    for p_idx, para in enumerate(body_paragraphs):
        row = sim_matrix[p_idx]
        best_j = int(np.argmax(row)) if row.size else -1
        best_pct = round(float(row[best_j]) * 100, 1) if best_j >= 0 else 0.0

        if best_j >= 0:
            boost = _title_overlap_boost(title_query or submission.title, cache_qs[best_j].article_title)
            if boost and best_pct >= 8.0:
                best_pct = round(min(99.5, best_pct + boost * 0.5), 1)

        words = len(_tokenize_words(para_texts[p_idx]))
        weighted_sum += best_pct * words
        weight_total += words

        if best_pct >= SIMILARITY_THRESHOLD and best_j >= 0:
            matched = cache_qs[best_j]
            para.dergipark_similarity = best_pct
            para.matched_source_title = matched.article_title[:350]
            para.save(update_fields=["dergipark_similarity", "matched_source_title"])

            excerpt = para_texts[p_idx][:280] + ("…" if len(para_texts[p_idx]) > 280 else "")
            prev = article_best.get(matched.id)
            if not prev or best_pct > prev["similarity_percent"]:
                article_best[matched.id] = {
                    "cached_article": matched,
                    "similarity_percent": best_pct,
                    "matched_excerpt": excerpt,
                }
        else:
            para.dergipark_similarity = best_pct if best_pct > 0 else 0.0
            para.matched_source_title = ""
            para.save(update_fields=["dergipark_similarity", "matched_source_title"])

    # Belge düzeyi güçlü eşleşmeyi makale listesine ekle
    if doc_best_article is not None and doc_best_pct >= SIMILARITY_THRESHOLD:
        prev = article_best.get(doc_best_article.id)
        excerpt = fingerprint[:280] + ("…" if len(fingerprint) > 280 else "")
        if not prev or doc_best_pct > prev["similarity_percent"]:
            article_best[doc_best_article.id] = {
                "cached_article": doc_best_article,
                "similarity_percent": doc_best_pct,
                "matched_excerpt": excerpt,
            }

    for p in paragraphs:
        if getattr(p, "is_reference", False):
            if p.dergipark_similarity or p.matched_source_title:
                p.dergipark_similarity = 0.0
                p.matched_source_title = ""
                p.save(update_fields=["dergipark_similarity", "matched_source_title"])

    match_objects = [
        SimilarityMatch(
            submission=submission,
            cached_article=data["cached_article"],
            similarity_percent=data["similarity_percent"],
            matched_excerpt=data["matched_excerpt"],
        )
        for data in sorted(
            article_best.values(),
            key=lambda d: d["similarity_percent"],
            reverse=True,
        )
        if data["similarity_percent"] >= SIMILARITY_THRESHOLD
    ][:12]
    if match_objects:
        SimilarityMatch.objects.bulk_create(match_objects)

    weighted_avg = round(weighted_sum / weight_total, 1) if weight_total else 0.0
    # Genel skor: kelime ağırlıklı ortalama ile belge düzeyi eşleşmesinin güçlisini al
    overall = max(weighted_avg, doc_best_pct if doc_best_pct >= SIMILARITY_THRESHOLD else 0.0)
    if match_objects:
        top_match = max(m.similarity_percent for m in match_objects)
        # Tek bir çok güçlü özet eşleşmesi genel skoru tamamen belirlemesin; dengeli birleşim
        overall = round(max(overall, 0.55 * weighted_avg + 0.45 * top_match), 1)
    elif overall < SIMILARITY_THRESHOLD:
        overall = round(overall, 1) if overall >= 5.0 else 0.0

    submission.overall_similarity_score = overall
    submission.save(update_fields=["overall_similarity_score"])

    return {
        "concepts": concepts,
        "external_added": external_added,
        "match_count": len(match_objects),
        "overall_similarity": overall,
        "doc_level_similarity": doc_best_pct,
    }
