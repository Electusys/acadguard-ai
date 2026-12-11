from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from django.urls import reverse
from analyzer.unicode_guide import CHARACTER_NOTES
from analyzer.watermark import WATERMARK_CHAR_SPECS
from .models import DergiParkCache, Submission


class EditAnalysisTests(TestCase):
    def setUp(self):
        self.original = "Öğrencilerin okuma alışkanlıkları ve araştırma yöntemleri incelendi."
        self.client.post(reverse("submissions:upload"), {
            "title": "İlk taslak", "raw_text": self.original, "local_only_mode": "on",
        })
        self.submission = Submission.objects.get()
        self.edit_url = reverse("submissions:edit", args=[self.submission.pk])
        self.report_url = reverse("submissions:report", args=[self.submission.pk])

    def test_edit_replaces_results_in_same_report(self):
        article = DergiParkCache.objects.create(article_title="Önceki eşleşme")
        self.submission.similarity_matches.create(cached_article=article, similarity_percent=80)
        self.assertContains(self.client.get(self.edit_url), self.original)
        corrected = "Düzeltilmiş araştırma metni ve bulgular."
        response = self.client.post(self.edit_url, {
            "title": "Düzeltilmiş başlık", "raw_text": corrected, "local_only_mode": "on",
        })
        self.assertRedirects(response, self.report_url)
        self.submission.refresh_from_db()
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(self.submission.title, "Düzeltilmiş başlık")
        self.assertEqual(self.submission.word_count, len(corrected.split()))
        self.assertEqual(self.submission.paragraphs.get().text, corrected)
        self.assertFalse(self.submission.similarity_matches.exists())
        self.assertContains(self.client.get(self.report_url), "Eşleşen belgeler")

    @patch("analyzer.dergipark._query_external_indexes")
    def test_whole_document_can_match_multiple_sources(self, query_indexes):
        text = ("Bilimsel yayınların değerlendirilmesi araştırma yöntemleri ve akademik "
                "etik konularında yapılan çalışmaların ayrıntılı incelemesini gerektirir.\n\n"
                "Analiz sonuçları farklı kaynaklar üzerinden karşılaştırmalı olarak değerlendirilir.")
        for title in ("Birinci kaynak", "İkinci kaynak"):
            DergiParkCache.objects.create(article_title=title, abstract_text=text)
        self.assertRedirects(self.client.post(self.edit_url, {
            "raw_text": text, "local_only_mode": "on", "compare_dergipark": "on",
        }), self.report_url)
        self.assertEqual(self.submission.similarity_matches.count(), 2)
        self.assertEqual(self.submission.paragraphs.get().text, text)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.overall_similarity_score,
                         self.submission.paragraphs.get().dergipark_similarity)

    def test_empty_edit_preserves_saved_analysis(self):
        response = self.client.post(self.edit_url, {"title": "Başlık", "raw_text": ""})
        self.assertContains(response, "Lütfen analiz edilecek metni girin")
        self.assertEqual(self.submission.paragraphs.get().text, self.original)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.title, "İlk taslak")

    def test_unicode_notes_on_saved_report(self):
        codes = {code for _, code, _ in WATERMARK_CHAR_SPECS} | {"U+FE00..", "U+00A0"}
        self.assertEqual(codes, set(CHARACTER_NOTES))
        self.assertNotContains(self.client.get(self.report_url), "Ne işe yarar?")
        self.submission.paragraphs.update(watermark_details=[
            {"code": "U+00AD", "label": "Yumuşak Tire", "count": 7},
            {"code": "U+FEFF", "label": "BOM", "count": 1},
        ])
        report = self.client.get(self.report_url)
        for code in ("U+00AD", "U+FEFF"):
            self.assertContains(report, CHARACTER_NOTES[code])
        self.assertContains(report, "7 adet")
        self.assertNotContains(report, CHARACTER_NOTES["U+200B"])

    def test_analyzes_one_body_and_retains_references_for_editing(self):
        source = "Birinci bölüm.\n\nİkinci bölüm.\n\nKaynakça\n\nKünye."
        from analyzer.ai_detector import analyze_document_ai
        with patch("submissions.views.analyze_document_ai", wraps=analyze_document_ai) as detector:
            self.client.post(self.edit_url, {
                "raw_text": source, "local_only_mode": "on", "exclude_references": "on",
            })
        units, = detector.call_args.args
        self.assertEqual(len(units), 1)
        self.assertIn("Birinci", units[0]["text"])
        self.assertIn("İkinci", units[0]["text"])
        self.assertNotIn("Künye", units[0]["text"])
        self.assertEqual(self.submission.paragraphs.get().text, source)
        self.assertContains(self.client.get(self.edit_url), "Künye.")


def pdf_upload(name, pages):
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 10 220 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return SimpleUploadedFile(name, output.getvalue(), content_type="application/pdf")


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class FileAnalysisTests(TestCase):
    def test_pdf_edit_reuses_or_replaces_file(self):
        self.client.post(reverse("submissions:upload"), {
            "document_file": pdf_upload("ilk.pdf", ["First page text.", "Second page text."]),
            "local_only_mode": "on",
        })
        submission = Submission.objects.get()
        first_path = submission.raw_file.name
        self.assertIn("First page text.", submission.paragraphs.get().text)
        self.assertIn("Second page text.", submission.paragraphs.get().text)
        edit = reverse("submissions:edit", args=[submission.pk])
        form = self.client.get(edit)
        self.assertContains(form, "ilk.pdf")
        self.assertNotContains(form, "<textarea")
        self.assertNotContains(form, "First page text.")
        report = reverse("submissions:report", args=[submission.pk])
        self.assertRedirects(self.client.post(edit, {"title": "Yeni", "local_only_mode": "on"}), report)
        submission.refresh_from_db()
        self.assertEqual(submission.raw_file.name, first_path)
        self.assertIn("Second page text.", submission.paragraphs.get().text)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(edit, {
                "document_file": pdf_upload("yeni.pdf", ["Replacement text."]), "local_only_mode": "on",
            }), report)
        submission.refresh_from_db()
        self.assertEqual(submission.file_name, "yeni.pdf")
        self.assertIn("Replacement text.", submission.paragraphs.get().text)
        self.assertFalse(submission.raw_file.storage.exists(first_path))
