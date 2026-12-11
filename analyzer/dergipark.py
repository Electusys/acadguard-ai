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


def compare_with_dergipark(submission: Any, document: Any) -> None:
    """Belgenin analiz kapsamındaki metnini her kaynakla bir kez karşılaştırır."""
    from submissions.models import DergiParkCache, SimilarityMatch

    text = _normalize_text(document.text)
    if document.is_reference or len(_tokenize_words(text)) < MIN_PARAGRAPH_WORDS:
        return

    concepts = extract_key_concepts([document], top_n=6)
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

    _query_external_indexes(search_queries)

    articles = list(DergiParkCache.objects.all())
    if not articles:
        return

    similarities = _compute_cosine_matrix([text], [a.abstract_text for a in articles])[0]
    ranked = []
    for article, similarity in zip(articles, similarities):
        percent = float(similarity) * 100
        if percent >= 8:
            percent += _title_overlap_boost(title_query or submission.title, article.article_title)
        ranked.append((round(min(99.5, percent), 1), article))
    ranked.sort(key=lambda item: item[0], reverse=True)
    best, closest = ranked[0]
    document.dergipark_similarity = best
    document.matched_source_title = closest.article_title[:350] if best >= SIMILARITY_THRESHOLD else ""
    document.save(update_fields=["dergipark_similarity", "matched_source_title"])
    submission.overall_similarity_score = best
    submission.save(update_fields=["overall_similarity_score"])
    excerpt = text[:280] + ("…" if len(text) > 280 else "")
    SimilarityMatch.objects.bulk_create([
        SimilarityMatch(submission=submission, cached_article=article,
                        similarity_percent=percent, matched_excerpt=excerpt)
        for percent, article in ranked[:12] if percent >= SIMILARITY_THRESHOLD
    ])
