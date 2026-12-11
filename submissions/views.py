import json
from django.contrib import messages
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Avg
from django.shortcuts import get_object_or_404, redirect, render
from django.views.debug import SafeExceptionReporterFilter
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_POST
from analyzer.ai_detector import analyze_document_ai
from analyzer.dergipark import compare_with_dergipark
from analyzer.parser import parse_document
from analyzer.unicode_guide import CHARACTER_NOTES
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
def upload(request, submission_id=None):
    """Gerçek PDF/DOCX/metin ayrıştırıcı, adli filigran, stilometri ve DergiPark benzerlik analizi."""
    editing = get_object_or_404(Submission, pk=submission_id) if submission_id else None
    file_edit = bool(editing and editing.raw_file and editing.metadata_info.get("Dosya Türü") != "Doğrudan Metin Girişi")
    form = {
        "file_edit": file_edit,
        "editing": editing,
        "title": editing.title if editing else "",
        "exclude_references": editing.exclude_references if editing else True,
        "local_only_mode": editing.local_only_mode if editing else True,
        "compare_dergipark": not editing or editing.metadata_info.get("Belge karşılaştırması") != "Kapalı",
    }
    if request.method == "POST":
        request.exception_reporter_filter = UploadExceptionReporterFilter()
        title = request.POST.get("title", "").strip()
        # Görünmez Unicode filigranları silmemek için klasik strip kullanma
        raw_text = preserve_invisible_chars(request.POST.get("raw_text", "") or "")
        replacement = request.FILES.get("document_file")
        uploaded_file = replacement
        if file_edit:
            raw_text = ""
            if not replacement:
                try:
                    with editing.raw_file.open("rb") as original:
                        uploaded_file = ContentFile(original.read(), name=editing.file_name)
                except OSError:
                    return render(request, "submissions/upload.html", {
                        **form, "error_message": "Kayıtlı dosya açılamadı. Lütfen dosyayı yeniden seçin.",
                    })
        exclude_references = request.POST.get("exclude_references") == "on"
        local_only_mode = request.POST.get("local_only_mode") == "on"
        gemini_api_key = "" if local_only_mode else request.POST.get("gemini_api_key", "")
        compare_dergipark = request.POST.get("compare_dergipark") == "on"
        form.update(title=title, raw_text=raw_text, exclude_references=exclude_references,
                    local_only_mode=local_only_mode, compare_dergipark=compare_dergipark)

        if not uploaded_file and not raw_text:
            return render(
                request,
                "submissions/upload.html",
                {
                    **form, "error_message": "Lütfen analiz edilecek metni girin veya bir belge seçin."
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
                    **form, "error_message": f"Belge ayrıştırılırken bir hata oluştu: {exc}"
                },
            )

        if not parsed["paragraphs"]:
            return render(
                request,
                "submissions/upload.html",
                {
                    **form, "error_message": "Belgeden okunabilir metin paragrafı çıkarılamadı."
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

        metadata["Belge karşılaştırması"] = "Açık" if compare_dergipark else "Kapalı"
        submission = editing or Submission()
        submission.title = title
        submission.file_name = file_name
        submission.word_count = parsed["word_count"]
        submission.overall_similarity_score = 0.0
        submission.exclude_references = exclude_references
        submission.local_only_mode = local_only_mode
        submission.metadata_info = metadata
        if replacement:
            submission.raw_file = replacement

        body_text = "\n\n".join(
            p["text"] for p in parsed["paragraphs"]
            if not (exclude_references and p["is_reference"])
        )
        result = ParagraphResult(
            submission=submission, order_no=1, section_name="Belge geneli",
            text=body_text, is_reference=not bool(body_text),
            hidden_char_count=file_wm["total_count"], watermark_details=file_wm["details"],
        )
        score, = analyze_document_ai(
            [{"text": body_text, "is_reference": result.is_reference,
              "hidden_char_count": result.hidden_char_count}],
            local_only=local_only_mode, gemini_api_key=gemini_api_key,
        )
        result.ai_probability = score["ai_probability"]
        result.burstiness_score = score["burstiness_score"]
        result.ttr_score = score["ttr_score"]
        result.ai_editorial_note = score["ai_editorial_note"]
        if result.is_reference:
            result.flag_reason = "Metnin tamamı kaynakça kapsamında."
        elif result.hidden_char_count:
            result.flag_reason = "Belgede görünmez Unicode karakterleri tespit edildi."
        elif result.ai_probability >= 45:
            result.flag_reason = "İstatistiksel dil örüntüleri için editoryal inceleme önerilir."
        else:
            result.flag_reason = "Belge genelinde anlamlı anomali saptanmadı."

        submission.overall_ai_score = result.ai_probability
        submission.has_watermark = result.hidden_char_count > 0
        submission.hidden_char_count = result.hidden_char_count
        status = score.get("gemini_status")
        if status == "used":
            gemini_status = "Gemini belge için açıklama üretti."
        elif status == "failed":
            gemini_status = "Gemini’den yanıt alınamadı. Yerel açıklama kullanıldı."
        elif local_only_mode:
            gemini_status = "Gemini kullanılmadı · Gizlilik Modu açık."
        elif status == "missing_key":
            gemini_status = "Gemini kullanılmadı · API anahtarı girilmedi."
        else:
            gemini_status = "Gemini açıklaması için uygun metin bulunamadı."
        submission.metadata_info["gemini_status"] = gemini_status
        with transaction.atomic():
            old_file = None
            if editing and replacement:
                old_file = Submission.objects.select_for_update().get(pk=editing.pk).raw_file
            submission.save(force_update=bool(editing))
            if editing:
                submission.paragraphs.all().delete()
                submission.similarity_matches.all().delete()
            result.save()
            if compare_dergipark:
                compare_with_dergipark(submission, result)
            # Preserve all source text, including references, for display and future edits.
            result.text = parsed_full_text if uploaded_file else raw_text
            result.save(update_fields=["text"])
            if old_file and old_file.name != submission.raw_file.name:
                def remove_replaced_file():
                    if not Submission.objects.filter(raw_file=old_file.name).exists():
                        old_file.storage.delete(old_file.name)
                transaction.on_commit(remove_replaced_file, robust=True)

        return redirect("submissions:report", submission_id=submission.id)

    if editing and not file_edit:
        form["raw_text"] = "\n\n".join(editing.paragraphs.values_list("text", flat=True))
    return render(request, "submissions/upload.html", form)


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
                    "explanation": CHARACTER_NOTES.get(code),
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
