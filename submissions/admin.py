from django.contrib import admin
from .models import DergiParkCache, ParagraphResult, SimilarityMatch, Submission


class ParagraphResultInline(admin.TabularInline):
    model = ParagraphResult
    extra = 0


class SimilarityMatchInline(admin.TabularInline):
    model = SimilarityMatch
    extra = 0
    autocomplete_fields = ("cached_article",)


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "file_name",
        "overall_ai_score",
        "overall_similarity_score",
        "has_watermark",
        "hidden_char_count",
        "created_at",
    )
    inlines = [ParagraphResultInline, SimilarityMatchInline]


@admin.register(ParagraphResult)
class ParagraphResultAdmin(admin.ModelAdmin):
    list_display = (
        "submission",
        "order_no",
        "section_name",
        "ai_probability",
        "dergipark_similarity",
        "hidden_char_count",
        "is_reference",
    )
    list_filter = ("is_reference", "section_name", "is_style_outlier")


@admin.register(DergiParkCache)
class DergiParkCacheAdmin(admin.ModelAdmin):
    list_display = ("article_title", "journal_name", "pub_year", "created_at")
    search_fields = ("article_title", "journal_name")


@admin.register(SimilarityMatch)
class SimilarityMatchAdmin(admin.ModelAdmin):
    list_display = ("submission", "cached_article", "similarity_percent")
    list_filter = ("similarity_percent",)
