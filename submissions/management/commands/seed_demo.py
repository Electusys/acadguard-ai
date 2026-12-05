from django.core.management.base import BaseCommand
from submissions.models import ParagraphResult, Submission


class Command(BaseCommand):
    help = "AcadGuard AI veritabanına 2 adet gerçekçi Türkçe akademik taslak makale örneği ekler."

    def handle(self, *args, **options):
        if Submission.objects.exists():
            self.stdout.write("Örnek veriler zaten mevcut; işlem atlandı.")
            return

        # 1. Örnek: Yüksek AI izi + Görünmez Filigran
        sub_ai = Submission.objects.create(
            title="Yükseköğretimde Üretken Yapay Zeka Kullanımının Akademik Dürüstlük Politikalarına Etkisi",
            file_name="yapay_zeka_etik_taslak.pdf",
            word_count=312,
            overall_ai_score=74.8,
            has_watermark=True,
            hidden_char_count=19,
            exclude_references=True,
        )

        ai_paragraphs = [
            (
                1,
                "Özet",
                "Bu çalışma, yükseköğretim kurumlarında üretken yapay zeka sistemlerinin akademik yazım süreçlerine entegrasyonunu ve ortaya çıkan etik denetim gereksinimlerini kapsamlı biçimde değerlendirmektedir. Elde edilen veriler, kurumsal yönergelerin teknolojik dönüşüm hızına paralel olarak güncellenmesi gerektiğini göstermektedir.",
                False,
                81.5,
                0,
                "Yüksek cümle içi öngörülebilirlik ve tipik üretken dil modeli kapanış kalıpları tespit edildi.",
            ),
            (
                2,
                "Giriş",
                "Günümüzde büyük dil modellerinin erişilebilir hale gelmesiyle birlikte bilimsel metin üretiminde köklü bir paradigma değişimi yaşanmaktadır. Akademik dergiler ve üniversite senatoları, özgünlük standartlarını korumak amacıyla hem yapay zeka izi tespiti hem de gizli dijital filigran denetimi konularına odaklanmaktadır.",
                False,
                88.2,
                11,
                "Yüksek AI olasılığı (%88.2) ve metin içinde 11 adet sıfır genişlikli Unicode karakteri (U+200B) saptandı.",
            ),
            (
                3,
                "Literatür Taraması",
                "Alanyazındaki güncel araştırmalar, sentetik olarak üretilen akademik metinlerin yüksek yüzeysel akıcılığa karşın düşük kavramsal derinlik taşıdığını vurgulamaktadır. Ayrıca bazı kapalı kaynaklı sistemlerin çıktılara görünmez karakter dizileri yerleştirdiği bilinmektedir.",
                False,
                76.4,
                8,
                "Yüksek istatistiksel LLM örüntüsü ve 8 adet gizli Unicode filigran karakteri bulundu.",
            ),
            (
                4,
                "Yöntem",
                "Araştırmada 2023-2025 yılları arasında ulusal hakemli dergilere gönderilen 45 taslak makale doküman incelemesi yöntemiyle analiz edilmiştir. Her paragraf sözdizimsel çeşitlilik ve karakter düzeyi anomali ölçütlerine göre puanlanmıştır.",
                False,
                53.0,
                0,
                "Orta düzey yapay zeka olasılığı nedeniyle editoryal inceleme önerilir.",
            ),
            (
                5,
                "Kaynakça",
                "Aksoy, M., & Demir, K. (2024). Akademik Yayıncılıkta Yapay Zeka Etiği ve Editoryal Politikalar. Türk Kütüphaneciliği Dergisi, 38(2), 114-132.\nKaya, H. (2023). Dijital Çağda Bilimsel Özgünlük Denetimi. Yükseköğretim ve Bilim Dergisi, 13(3), 401-415.",
                True,
                0.0,
                0,
                "Kaynakça bölümü analiz kapsamı dışında bırakıldı.",
            ),
        ]

        for order_no, sec, text, is_ref, ai_p, hidden_c, reason in ai_paragraphs:
            ParagraphResult.objects.create(
                submission=sub_ai,
                order_no=order_no,
                section_name=sec,
                text=text,
                is_reference=is_ref,
                ai_probability=ai_p,
                hidden_char_count=hidden_c,
                flag_reason=reason,
            )

        # 2. Örnek: Özgün İnsan Yazımı
        sub_human = Submission.objects.create(
            title="Anadolu Selçuklu Dönemi Medrese Mimarisinde Taş İşçiliği ve Geometrik Süsleme Programı",
            file_name="selcuklu_medrese_mimari_taslak.docx",
            word_count=264,
            overall_ai_score=9.4,
            has_watermark=False,
            hidden_char_count=0,
            exclude_references=True,
        )

        human_paragraphs = [
            (
                1,
                "Özet",
                "Bu makalede 13. yüzyıl Anadolu Selçuklu medreselerinin taçkapı ve eyvan kemerlerinde gözlemlenen geometrik geçme düzenleri yerinde rölöve ve taş analizleri ışığında incelenmektedir. Sivas Gök Medrese ile Konya Karatay Medresesi arasındaki işçilik farkları, gezici usta gruplarının teknik tercihleriyle ilişkilendirilmiştir.",
                False,
                7.2,
                0,
                "Özgün alan terminolojisi ve doğal cümle çeşitliliği; yapay zeka izi veya gizli karakter saptanmadı.",
            ),
            (
                2,
                "Giriş",
                "Anadolu Selçuklu taş bezeme geleneği, yalnızca estetik bir yüzey kaplaması değil, aynı zamanda dönemin matematiksel oran anlayışını yansıtan yapısal bir dildir. Çift kademeli yıldız geçmelerin köşe pahlarıyla birleşim noktalarında görülen küçük ölçekli asimetriler, el işçiliğinin doğrudan izlerini taşır.",
                False,
                11.8,
                0,
                "Özgün akademik anlatım; insan yazımı örüntüsü ile uyumlu.",
            ),
            (
                3,
                "Yöntem",
                "Saha çalışması süresince yüksek çözünürlüklü fotogrametrik belgeleme yapılmış, her bir taçkapı modülü 1:10 ölçeğinde çizilerek düğüm noktaları numaralandırılmıştır. Elde edilen geometrik şemalar, vakfiye kayıtlarındaki onarım tarihleriyle karşılaştırılmıştır.",
                False,
                8.5,
                0,
                "Özgün metodolojik aktarım; anomali saptanmadı.",
            ),
            (
                4,
                "Sonuç",
                "Karşılaştırmalı inceleme, 1270 sonrası inşa edilen yapılarda kireçtaşı sertliğine bağlı olarak derin oyma tekniğinin yerini daha yüzeysel kabartmalara bıraktığını ortaya koymaktadır. Bu bulgu, bölgesel taş ocaklarının değişen malzeme kalitesiyle doğrudan bağlantılıdır.",
                False,
                10.1,
                0,
                "Özgün çıkarım yapısı; anlamlı LLM izi saptanmadı.",
            ),
            (
                5,
                "Kaynakça",
                "Bakırer, Ö. (1981). Selçuklu Öncesi ve Selçuklu Dönemi Anadolu Mimarisinde Tuğla Kullanımı. ODTÜ Mimarlık Fakültesi Yayınları.\nÖgel, S. (1987). Anadolu Selçukluları'nın Taş Tezyinatı. Türk Tarih Kurumu Basımevi.",
                True,
                0.0,
                0,
                "Kaynakça bölümü analiz kapsamı dışında bırakıldı.",
            ),
        ]

        for order_no, sec, text, is_ref, ai_p, hidden_c, reason in human_paragraphs:
            ParagraphResult.objects.create(
                submission=sub_human,
                order_no=order_no,
                section_name=sec,
                text=text,
                is_reference=is_ref,
                ai_probability=ai_p,
                hidden_char_count=hidden_c,
                flag_reason=reason,
            )

        self.stdout.write(self.style.SUCCESS("2 adet Türkçe akademik taslak makale başarıyla eklendi."))
