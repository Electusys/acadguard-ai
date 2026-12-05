from django.db import models


class Submission(models.Model):
    """Akademik taslak makale gönderimi ve genel analiz özeti."""

    title = models.CharField(max_length=300, verbose_name="Makale Başlığı")
    file_name = models.CharField(max_length=255, verbose_name="Dosya Adı")
    word_count = models.IntegerField(default=0, verbose_name="Kelime Sayısı")
    overall_ai_score = models.FloatField(default=0.0, verbose_name="Genel Yapay Zeka İzi (%)")
    overall_similarity_score = models.FloatField(default=0.0, verbose_name="DergiPark Benzerlik (%)")
    has_watermark = models.BooleanField(default=False, verbose_name="Gizli Filigran Durumu")
    hidden_char_count = models.IntegerField(default=0, verbose_name="Tespit Edilen Gizli Karakter")
    exclude_references = models.BooleanField(default=True, verbose_name="Kaynakçayı Hariç Tut")
    local_only_mode = models.BooleanField(
        default=True,
        verbose_name="Yalnızca Yerel Analiz (Gizlilik Modu)",
    )
    metadata_info = models.JSONField(default=dict, blank=True, verbose_name="Dosya Üstverisi (Metadata)")
    raw_file = models.FileField(
        upload_to="submissions/",
        blank=True,
        null=True,
        verbose_name="Yüklenen Ham Dosya",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Analiz Tarihi")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Taslak Makale"
        verbose_name_plural = "Taslak Makaleler"

    def __str__(self) -> str:
        return self.title


class ParagraphResult(models.Model):
    """Bir makalenin paragraf bazlı yapay zeka, gizli filigran ve benzerlik sonucu."""

    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name="paragraphs",
        verbose_name="Makale",
    )
    order_no = models.IntegerField(verbose_name="Sıra No")
    section_name = models.CharField(max_length=120, verbose_name="Bölüm Adı")
    text = models.TextField(verbose_name="Paragraf Metni")
    is_reference = models.BooleanField(default=False, verbose_name="Kaynakça Bölümü mü?")
    ai_probability = models.FloatField(default=0.0, verbose_name="Yapay Zeka Olasılığı (%)")
    burstiness_score = models.FloatField(default=0.0, verbose_name="Burstiness (Cümle Varyansı)")
    ttr_score = models.FloatField(default=0.0, verbose_name="Kelime Çeşitliliği (TTR)")
    is_style_outlier = models.BooleanField(default=False, verbose_name="Üslup Sapması (Outlier)")
    ai_editorial_note = models.TextField(blank=True, verbose_name="Editoryal Teknik Gerekçe")
    hidden_char_count = models.IntegerField(default=0, verbose_name="Gizli Unicode Karakter Sayısı")
    watermark_details = models.JSONField(default=list, blank=True, verbose_name="Filigran Karakter Detayları")
    dergipark_similarity = models.FloatField(default=0.0, verbose_name="DergiPark Benzerlik (%)")
    matched_source_title = models.CharField(
        max_length=350,
        blank=True,
        verbose_name="Eşleşen DergiPark Kaynağı",
    )
    flag_reason = models.CharField(
        max_length=350,
        blank=True,
        verbose_name="İşaretleme Nedeni",
    )

    class Meta:
        ordering = ["order_no"]
        verbose_name = "Paragraf Analiz Sonucu"
        verbose_name_plural = "Paragraf Analiz Sonuçları"

    def __str__(self) -> str:
        return f"{self.submission.title} - #{self.order_no} ({self.section_name})"


class DergiParkCache(models.Model):
    """DergiPark açık erişim ve akademik indeks önbellek makale kayıtları."""

    article_title = models.CharField(max_length=500, verbose_name="Makale Başlığı")
    journal_name = models.CharField(max_length=255, verbose_name="Dergi Adı")
    pub_year = models.CharField(max_length=10, blank=True, verbose_name="Yayın Yılı")
    abstract_text = models.TextField(verbose_name="Özet / Metin")
    dergipark_url = models.URLField(blank=True, verbose_name="DergiPark Bağlantısı")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Önbellek Tarihi")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "DergiPark Önbellek Makalesi"
        verbose_name_plural = "DergiPark Önbellek Makaleleri"

    def __str__(self) -> str:
        return f"{self.article_title} ({self.journal_name})"


class SimilarityMatch(models.Model):
    """Bir gönderim ile DergiPark önbellek makalesi arasındaki benzerlik eşleşmesi."""

    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name="similarity_matches",
        verbose_name="Makale",
    )
    cached_article = models.ForeignKey(
        DergiParkCache,
        on_delete=models.CASCADE,
        verbose_name="Eşleşen DergiPark Makalesi",
    )
    similarity_percent = models.FloatField(verbose_name="Benzerlik Oranı (%)")
    matched_excerpt = models.TextField(blank=True, verbose_name="Eşleşen Metin Kesiti")

    class Meta:
        ordering = ["-similarity_percent"]
        verbose_name = "DergiPark Benzerlik Eşleşmesi"
        verbose_name_plural = "DergiPark Benzerlik Eşleşmeleri"

    def __str__(self) -> str:
        return f"{self.submission.title} <-> {self.cached_article.article_title} (%{self.similarity_percent})"
