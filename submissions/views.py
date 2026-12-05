import json
from django.contrib import messages
from django.db.models import Avg
from django.shortcuts import get_object_or_404, redirect, render
from django.views.debug import SafeExceptionReporterFilter
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_POST
from analyzer.ai_detector import analyze_document_ai
from analyzer.dergipark import compare_with_dergipark
from analyzer.parser import parse_document
from analyzer.watermark import (
    merge_watermark_results,
    preserve_invisible_chars,
    scan_file_watermarks,
    scan_watermarks,
)
from .models import ParagraphResult, Submission


class UploadExceptionReporterFilter(SafeExceptionReporterFilter):
    def is_active(self, request):
        # The local development server also accepts API keys.
        return True


def dashboard(request):
    """Kurumsal kontrol paneli: özet metrikler ve analiz edilmiş taslaklar tablosu."""
    submissions = Submission.objects.all()
    total_submissions = submissions.count()
    avg_ai = submissions.aggregate(avg=Avg("overall_ai_score"))["avg"] or 0.0
    watermark_count = submissions.filter(has_watermark=True).count()

    context = {
        "submissions": submissions,
        "total_submissions": total_submissions,
        "avg_ai_score": round(avg_ai, 1),
        "watermark_count": watermark_count,
    }
    return render(request, "submissions/dashboard.html", context)


@sensitive_post_parameters("gemini_api_key")
@sensitive_variables("gemini_api_key", "api_key", "kwargs")
def upload(request):
    """Gerçek PDF/DOCX/metin ayrıştırıcı, adli filigran, stilometri ve DergiPark benzerlik analizi."""
    if request.method == "POST":
        request.exception_reporter_filter = UploadExceptionReporterFilter()
        title = request.POST.get("title", "").strip()
        # Görünmez Unicode filigranları silmemek için klasik strip kullanma
        raw_text = preserve_invisible_chars(request.POST.get("raw_text", "") or "")
        uploaded_file = request.FILES.get("document_file")
        exclude_references = request.POST.get("exclude_references") == "on"
        local_only_mode = request.POST.get("local_only_mode") == "on"
        gemini_api_key = "" if local_only_mode else request.POST.get("gemini_api_key", "")
        compare_dergipark = request.POST.get("compare_dergipark") == "on"

        if not uploaded_file and not raw_text:
            return render(
                request,
                "submissions/upload.html",
                {
                    "error_message": "Lütfen analiz edilecek bir PDF/DOCX/TXT dosyası seçin veya metin alanını doldurun."
                },
            )

        file_bytes: bytes | None = None
        if uploaded_file:
            file_name = uploaded_file.name
            uploaded_file.seek(0)
            file_bytes = uploaded_file.read()
            uploaded_file.seek(0)
            if not title:
                title = file_name.rsplit(".", 1)[0].replace("_", " ").title()
        else:
            file_name = "dogrudan_metin_taslagi.txt"
            file_bytes = raw_text.encode("utf-8")
            if not title:
                title = "Adsız Akademik Taslak Makale"

        try:
            parsed = parse_document(file_obj=uploaded_file, raw_text=raw_text)
        except Exception as exc:
            return render(
                request,
                "submissions/upload.html",
                {
                    "error_message": f"Belge ayrıştırılırken bir hata oluştu: {exc}"
                },
            )

        if not parsed["paragraphs"]:
            return render(
                request,
                "submissions/upload.html",
                {
                    "error_message": "Belgeden okunabilir metin paragrafı çıkarılamadı. Lütfen metin içeren bir dosya yükleyin."
                },
            )

        # Faz 2: Metin + ham dosya (PDF içerik akışı) çift katmanlı filigran taraması
        # Ham POST metni, ayrıştırılmış paragraflar ve dosya baytları birlikte taranır;
        # extract_text / strip kaynaklı kayıplar böyle telafi edilir.
        file_wm = scan_file_watermarks(file_bytes, file_name)
        parsed_full_text = "\n\n".join(p["text"] for p in parsed["paragraphs"])
        layer_scans = [file_wm, scan_watermarks(parsed_full_text)]
        if raw_text:
            layer_scans.append(scan_watermarks(raw_text))
        file_wm = merge_watermark_results(*layer_scans)

        metadata = dict(parsed["metadata"] or {})
        if file_wm.get("total_count", 0) > 0:
            metadata["Filigran Tarama Kaynağı"] = file_wm.get("source", "binary")
            metadata["Ham Dosya Gizli Karakter"] = file_wm.get("total_count", 0)

        # Tarayıcı canlı ön taraması (yapıştırma sırasında ZWSP kaybını teşhis için)
        try:
            client_wm_count = int(request.POST.get("client_wm_count") or 0)
        except (TypeError, ValueError):
            client_wm_count = 0
        if client_wm_count:
            metadata["İstemci Filigran Ön Tarama"] = client_wm_count
            metadata["İstemci Filigran Detay"] = request.POST.get("client_wm_details") or ""

        submission = Submission.objects.create(
            title=title,
            file_name=file_name,
            word_count=parsed["word_count"],
            overall_ai_score=0.0,
            has_watermark=False,
            hidden_char_count=0,
            exclude_references=exclude_references,
            local_only_mode=local_only_mode,
            metadata_info=metadata,
            raw_file=uploaded_file if uploaded_file else None,
        )

        prepared_paragraphs: list[dict] = []
        paragraph_text_total = 0

        for p in parsed["paragraphs"]:
            is_ref_excluded = p["is_reference"] and exclude_references
            if is_ref_excluded:
                wm_result = {"total_count": 0, "details": [], "source": "skipped-reference"}
            else:
                wm_result = scan_watermarks(p["text"])
                paragraph_text_total += wm_result["total_count"]

            prepared_paragraphs.append(
                {
                    "order_no": p["order_no"],
                    "section_name": p["section_name"],
                    "text": p["text"],
                    "is_reference": is_ref_excluded,
                    "hidden_char_count": wm_result["total_count"],
                    "watermark_details": wm_result["details"],
                }
            )

        # extract_text gizli karakterleri düşürdüyse ham dosya bulgularını ilk gövde paragrafına işle
        file_total = int(file_wm.get("total_count") or 0)
        if file_total > paragraph_text_total:
            remainder_details = []
            text_codes = {}
            for item in prepared_paragraphs:
                for d in item.get("watermark_details") or []:
                    text_codes[d["code"]] = text_codes.get(d["code"], 0) + int(d.get("count") or 0)

            for d in file_wm.get("details") or []:
                code = d.get("code") or ""
                file_count = int(d.get("count") or 0)
                already = text_codes.get(code, 0)
                extra = max(0, file_count - already)
                if extra > 0:
                    remainder_details.append(
                        {
                            "code": code,
                            "label": f"{d.get('label', code)} [ham dosya taraması]",
                            "count": extra,
                        }
                    )

            extra_total = sum(int(d["count"]) for d in remainder_details)
            if extra_total > 0:
                target = next(
                    (item for item in prepared_paragraphs if not item["is_reference"] and len(item["text"].split()) >= 8),
                    next((item for item in prepared_paragraphs if not item["is_reference"]), None),
                )
                if target is not None:
                    target["hidden_char_count"] = int(target["hidden_char_count"]) + extra_total
                    target["watermark_details"] = list(target.get("watermark_details") or []) + remainder_details

        total_hidden_chars = sum(int(item["hidden_char_count"]) for item in prepared_paragraphs)
        if file_total > total_hidden_chars:
            total_hidden_chars = file_total

        # Faz 3: İstatistiksel Stilometri, Outlier Tespiti ve Hibrit Editoryal Gerekçe
        ai_results = analyze_document_ai(
            prepared_paragraphs,
            local_only=local_only_mode,
            gemini_api_key=gemini_api_key,
        )

        paragraph_objects: list[ParagraphResult] = []
        weighted_ai_sum = 0.0
        weighted_ai_words = 0

        for p_data, ai_data in zip(prepared_paragraphs, ai_results):
            hidden_count = p_data["hidden_char_count"]
            word_count = len(p_data["text"].split())
            if p_data["is_reference"]:
                flag_reason = "Kaynakça bölümü tercih doğrultusunda analiz kapsamı dışında bırakıldı."
            elif hidden_count > 0:
                detail_str = ", ".join(
                    f"{d['code']} ({d['count']} adet)" for d in p_data["watermark_details"]
                )
                flag_reason = f"Görünmez Unicode karakterleri tespit edildi: {detail_str}."
            elif ai_data["is_style_outlier"]:
                flag_reason = "Makale içi üslup sapması (Outlier) ve istatistiksel tekdüzelik gözlendi; inceleme önerilir."
            elif ai_data["ai_probability"] >= 70.0:
                flag_reason = "Yüksek İstatistiksel LLM Örüntüsü saptandı; editoryal inceleme önerilir."
            elif ai_data["ai_probability"] >= 45.0:
                flag_reason = "Orta düzey istatistiksel LLM örüntüsü saptandı; inceleme önerilir."
            else:
                flag_reason = "Doğal akademik ifade örüntüsü; anlamlı anomali saptanmadı."

            # Genel AI skoru: sohbet artığı / kısa kırpıntı hariç, kelime ağırlıklı ortalama
            cleaned_wc = len(
                [
                    w
                    for w in p_data["text"].replace("Page", " ").replace("page", " ").split()
                    if w.lower() not in {"of"} and not w.isdigit()
                ]
            )
            exclude_overall = bool(ai_data.get("exclude_from_overall"))
            if (
                not p_data["is_reference"]
                and not exclude_overall
                and cleaned_wc >= 15
                and ai_data["ai_probability"] > 0
            ):
                weighted_ai_sum += ai_data["ai_probability"] * cleaned_wc
                weighted_ai_words += cleaned_wc

            paragraph_objects.append(
                ParagraphResult(
                    submission=submission,
                    order_no=p_data["order_no"],
                    section_name=p_data["section_name"],
                    text=p_data["text"],
                    is_reference=p_data["is_reference"],
                    ai_probability=ai_data["ai_probability"],
                    burstiness_score=ai_data["burstiness_score"],
                    ttr_score=ai_data["ttr_score"],
                    is_style_outlier=ai_data["is_style_outlier"],
                    ai_editorial_note=ai_data["ai_editorial_note"],
                    hidden_char_count=hidden_count,
                    watermark_details=p_data["watermark_details"],
                    flag_reason=flag_reason,
                )
            )

        ParagraphResult.objects.bulk_create(paragraph_objects)

        overall_ai = (
            round(weighted_ai_sum / weighted_ai_words, 1) if weighted_ai_words else 0.0
        )
        # PDF satır kırılımı gibi durumlarda tüm paragraflar kırıntı sayılırsa yedek ortalama
        if overall_ai == 0.0:
            fallback_vals = [
                ai["ai_probability"]
                for pdata, ai in zip(prepared_paragraphs, ai_results)
                if (
                    not pdata["is_reference"]
                    and not ai.get("exclude_from_overall")
                    and len(pdata["text"].split()) >= 8
                    and ai["ai_probability"] > 0
                )
            ]
            if not fallback_vals:
                fallback_vals = [
                    ai["ai_probability"]
                    for pdata, ai in zip(prepared_paragraphs, ai_results)
                    if (
                        not pdata["is_reference"]
                        and len(pdata["text"].split()) >= 8
                        and ai["ai_probability"] > 0
                    )
                ]
            if fallback_vals:
                overall_ai = round(sum(fallback_vals) / len(fallback_vals), 1)
        submission.overall_ai_score = overall_ai
        submission.has_watermark = total_hidden_chars > 0
        submission.hidden_char_count = total_hidden_chars
        outcomes = [item.get("gemini_status") for item in ai_results]
        used = outcomes.count("used")
        failed = outcomes.count("failed")
        if used:
            gemini_status = f"Gemini kullanıldı · {used} paragraf için açıklama alındı."
            if failed:
                gemini_status += f" {failed} paragrafta yanıt alınamadı."
        elif failed:
            gemini_status = f"Gemini’den açıklama alınamadı · {failed} paragraf için yerel açıklama kullanıldı."
        elif local_only_mode:
            gemini_status = "Gemini kullanılmadı · Gizlilik Modu açık."
        elif "missing_key" in outcomes:
            gemini_status = "Gemini kullanılmadı · API anahtarı girilmedi."
        else:
            gemini_status = "Gemini kullanılmadı · Skoru 60 ve üzeri olan uygun paragraf yok."
        submission.metadata_info["gemini_status"] = gemini_status
        submission.save(update_fields=["overall_ai_score", "has_watermark", "hidden_char_count", "metadata_info"])

        # Faz 4: DergiPark / açık erişim yayın havuzu benzerlik karşılaştırması
        if compare_dergipark:
            saved_paragraphs = list(submission.paragraphs.all())
            compare_with_dergipark(submission, saved_paragraphs)

        return redirect("submissions:report", submission_id=submission.id)

    return render(request, "submissions/upload.html")


def report(request, submission_id: int):
    """Etkileşimli Özgünlük, Stilometri, DergiPark Benzerlik ve Adli Filigran Rapor Ekranı."""
    submission = get_object_or_404(Submission, id=submission_id)
    paragraphs = list(submission.paragraphs.all())
    similarity_matches = list(
        submission.similarity_matches.select_related("cached_article").all()
    )

    aggregated_watermarks: dict[str, dict] = {}
    for p in paragraphs:
        for d in (p.watermark_details or []):
            code = d.get("code", "")
            if not code:
                continue
            if code not in aggregated_watermarks:
                aggregated_watermarks[code] = {
                    "code": code,
                    "label": d.get("label", code),
                    "count": 0,
                }
            aggregated_watermarks[code]["count"] += int(d.get("count", 0))

    flagged_paragraphs = [
        p for p in paragraphs
        if (not p.is_reference) and (
            p.ai_probability >= 45
            or p.hidden_char_count > 0
            or p.is_style_outlier
            or p.dergipark_similarity >= 15
        )
    ]

    paragraphs_payload = [
        {
            "id": p.id,
            "order_no": p.order_no,
            "section_name": p.section_name,
            "is_reference": p.is_reference,
            "ai_probability": p.ai_probability,
            "burstiness_score": p.burstiness_score,
            "ttr_score": p.ttr_score,
            "is_style_outlier": p.is_style_outlier,
            "ai_editorial_note": p.ai_editorial_note,
            "hidden_char_count": p.hidden_char_count,
            "watermark_details": p.watermark_details or [],
            "dergipark_similarity": p.dergipark_similarity,
            "matched_source_title": p.matched_source_title,
            "flag_reason": p.flag_reason,
        }
        for p in paragraphs
    ]

    context = {
        "submission": submission,
        "paragraphs": paragraphs,
        "paragraphs_json": json.dumps(paragraphs_payload, ensure_ascii=False),
        "watermark_summary": list(aggregated_watermarks.values()),
        "similarity_matches": similarity_matches,
        "flagged_paragraphs": flagged_paragraphs,
    }
    return render(request, "submissions/report.html", context)


@require_POST
def delete_submission(request, pk: int):
    """Taslak makaleyi, analiz kayıtlarını ve varsa ham dosyayı kalıcı olarak siler."""
    submission = get_object_or_404(Submission, pk=pk)
    title = submission.title

    if submission.raw_file:
        submission.raw_file.delete(save=False)

    submission.delete()
    messages.success(
        request,
        f'"{title}" belgesi ve bağlı analiz kayıtları kalıcı olarak silindi.',
    )
    return redirect("submissions:dashboard")
