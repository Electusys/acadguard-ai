from django.core.management.base import BaseCommand
from submissions.models import DergiParkCache


SEED_ARTICLES = [
    {
        "article_title": (
            "Türkiye'deki Kurumsal Banka Müşterilerinin Internet Bankacılığı Kullanım "
            "Eğilimlerini Belirleyen Başlıca Faktörler Üzerine Ampirik Bir Çalışma"
        ),
        "journal_name": "Marmara Üniversitesi İ.İ.B.F. Dergisi",
        "pub_year": "2012",
        "abstract_text": (
            "Bu çalışmanın amacı, Internet bankacılığının gelişimini incelemek ve ülkemizde yüksek "
            "olduğu savunulan kurumsal müşterilerin Internet bankacılığı kullanım eğilimlerini; "
            "güven, zaman ve maliyet, hizmet çeşitliliği ve kullanım kolaylığı parametreleri "
            "çerçevesinde ampirik olarak değerlendirmektir. Araştırma kapsamında alternatif dağıtım "
            "kanalları, e-imza, açık anahtar altyapısı ve bilgi güvenliği unsurları da ele "
            "alınmıştır. This study has mainly scrutinized the development process of Internet "
            "banking, analyzed and assessed the emprical findings under four core parameters, "
            "which are entitled trust, time and cost, service diversity and ease of use for "
            "corporate bank customers in Turkey."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/search?q=kurumsal+banka+internet+bankaciligi",
    },
    {
        "article_title": "Derin Öğrenme Tabanlı Doğal Dil İşleme Modellerinin Akademik Metin Sınıflandırmasındaki Performansı",
        "journal_name": "Bilişim Teknolojileri Dergisi",
        "pub_year": "2024",
        "abstract_text": (
            "Bu çalışma, derin öğrenme mimarilerinin Türkçe akademik metin sınıflandırma görevlerindeki "
            "başarımını karşılaştırmalı olarak incelemektedir. BERT, RoBERTa ve yerelleştirilmiş "
            "transformer modelleri; özet, giriş ve yöntem bölümlerinden oluşan bir derlem üzerinde "
            "eğitilmiştir. Bulgular, bağlamsal gömme vektörlerinin TF-IDF tabanlı geleneksel "
            "yöntemlere kıyasla daha yüksek F1 skoru sağladığını göstermektedir. Özellikle alan "
            "terminolojisinin yoğun olduğu yazılım mühendisliği makalelerinde transfer öğrenmenin "
            "katkısı belirginleşmiştir. Çalışma, akademik özgünlük denetiminde otomatik bölüm "
            "etiketleme için uygulanabilir bir çerçeve sunmaktadır."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/bilisim-dil-isleme-2024",
    },
    {
        "article_title": "Yükseköğretimde Üretken Yapay Zeka Kullanımına Yönelik Etik İlkeler ve Editoryal Politikalar",
        "journal_name": "Yükseköğretim ve Bilim Dergisi",
        "pub_year": "2023",
        "abstract_text": (
            "Üretken yapay zeka araçlarının akademik yazım süreçlerine entegrasyonu, bilimsel dürüstlük "
            "ve özgünlük tartışmalarını yeniden şekillendirmektedir. Bu makalede ulusal ve uluslararası "
            "dergi politikaları içerik analizi yöntemiyle incelenmiş; şeffaflık bildirimi, yazarlık "
            "sorumluluğu ve veri gizliliği ölçütleri karşılaştırılmıştır. Sonuçlar, kurumsal yönergelerin "
            "teknolojik dönüşüm hızına paralel güncellenmesi gerektiğini ortaya koymaktadır. Ayrıca "
            "görünmez dijital filigran ve stilometri tabanlı denetim yaklaşımlarının editoryal süreçlere "
            "entegre edilebileceği önerilmektedir."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/yapay-zeka-etik-2023",
    },
    {
        "article_title": "Mikroservis Mimarilerinde Gözlemlenebilirlik ve Dağıtık İzleme Stratejileri",
        "journal_name": "Yazılım Mühendisliği Dergisi",
        "pub_year": "2024",
        "abstract_text": (
            "Modern bulut tabanlı uygulamalarda mikroservis mimarisi, ölçeklenebilirlik avantajı "
            "sağlarken hata ayıklama karmaşıklığını artırmaktadır. Bu çalışmada dağıtık izleme, "
            "metrik toplama ve yapılandırılmış günlükleme bileşenlerinden oluşan bir gözlemlenebilirlik "
            "çerçevesi önerilmektedir. Örnek olay incelemeleri, OpenTelemetry standartlarının "
            "uçtan uca gecikme analizinde tutarlı sonuçlar verdiğini göstermektedir. Yazılım ekiplerinin "
            "süreç olgunluğu ile olay müdahale süreleri arasında anlamlı bir ilişki saptanmıştır."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/mikroservis-gozlemlenebilirlik-2024",
    },
    {
        "article_title": "Uzaktan Eğitimde Öğrenme Analitiği ve Erken Uyarı Sistemlerinin Etkililiği",
        "journal_name": "Eğitim Bilimleri Araştırmaları Dergisi",
        "pub_year": "2022",
        "abstract_text": (
            "Bu araştırma, öğrenme yönetim sistemlerinden elde edilen etkileşim verilerinin erken "
            "uyarı modellerinde kullanımını değerlendirmektedir. Lojistik regresyon ve rastgele "
            "orman algoritmalarıyla oluşturulan modeller, akademik risk altındaki öğrencilerin "
            "dönem ortasında yüksek doğrulukla belirlenmesini sağlamıştır. Bulgular, düzenli "
            "geri bildirim döngülerinin öğrenci bağlılığını artırdığını desteklemektedir. Eğitim "
            "yöneticilerine veriye dayalı müdahale protokolleri önerilmektedir."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/ogrenme-analitigi-2022",
    },
    {
        "article_title": "Siber Güvenlikte Anomali Tespiti için Graf Sinir Ağları Tabanlı Yaklaşım",
        "journal_name": "Bilgi Güvenliği Dergisi",
        "pub_year": "2025",
        "abstract_text": (
            "Ağ trafiğindeki karmaşık ilişkileri modellemek amacıyla graf sinir ağları kullanan bir "
            "anomali tespit yöntemi geliştirilmiştir. Deneysel değerlendirme, sentetik ve gerçek "
            "saldırı veri kümeleri üzerinde gerçekleştirilmiştir. Önerilen model, geleneksel "
            "otoenkoder yaklaşımlarına göre daha düşük yanlış alarm oranı üretmiştir. Çalışma, "
            "kurumsal güvenlik operasyon merkezlerinde gerçek zamanlı tehdit skorlaması için "
            "uygulanabilir bir mimari sunmaktadır."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/graf-sinir-agi-guvenlik-2025",
    },
    {
        "article_title": "Türkçe Metinlerde İntihal Tespiti için Anlamsal Benzerlik ve TF-IDF Hibrit Modeli",
        "journal_name": "Türk Kütüphaneciliği Dergisi",
        "pub_year": "2024",
        "abstract_text": (
            "Akademik özgünlük denetiminde yalnızca kelime örtüşmesine dayalı yöntemler, parafraz "
            "edilmiş metinlerde yetersiz kalmaktadır. Bu çalışmada TF-IDF vektörleri ile kosinüs "
            "benzerliği, cümle gömme modelleriyle birleştirilerek hibrit bir benzerlik skoru "
            "üretilmiştir. DergiPark açık erişim korpusu üzerinde yapılan testler, eşik değeri "
            "yüzde on beş üzerinde tutulduğunda editoryal inceleme için dengeli bir duyarlılık "
            "sağlandığını göstermiştir. Sistem, kaynakça bölümlerinin skor şişirmesini önlemek "
            "üzere bölüm izolasyonu desteklemektedir."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/intihal-tfidf-2024",
    },
    {
        "article_title": "Yazılım Projelerinde Teknik Borç Ölçümü ve Süreç İyileştirme Metrikleri",
        "journal_name": "Bilişim Sistemleri Mühendisliği Dergisi",
        "pub_year": "2023",
        "abstract_text": (
            "Teknik borç, yazılım ekiplerinin kısa vadeli teslimat baskısı altında biriktirdiği "
            "bakım maliyetlerini ifade eder. Bu makalede statik kod analizi, kod inceleme "
            "kayıtları ve sprint hızı verileri birleştirilerek çok boyutlu bir teknik borç "
            "endeksi önerilmiştir. Endüstriyel vaka çalışması, endeksin azaltılmasına yönelik "
            "yeniden düzenleme çalışmalarının hata oranını düşürdüğünü ortaya koymuştur. "
            "Yönetim panellerinde görünür kılınan metriklerin ekip farkındalığını artırdığı "
            "gözlemlenmiştir."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/teknik-borc-2023",
    },
    {
        "article_title": "Öğretmen Adaylarının Yapay Zeka Okuryazarlığı ve Pedagojik Yeterlik Algıları",
        "journal_name": "Ankara Üniversitesi Eğitim Bilimleri Fakültesi Dergisi",
        "pub_year": "2024",
        "abstract_text": (
            "Bu çalışma, öğretmen adaylarının yapay zeka okuryazarlığı düzeyleri ile pedagojik "
            "yeterlik algıları arasındaki ilişkiyi incelemektedir. Karma yöntem deseniyle "
            "yürütülen araştırmada anket ve yarı yapılandırılmış görüşme verileri toplanmıştır. "
            "Bulgular, teknolojiye yönelik öz yeterlik inancının yapay zeka araçlarını sınıf "
            "ortamına entegre etme niyetini anlamlı biçimde yordadığını göstermektedir. Eğitim "
            "fakültelerinde etik ve eleştirel kullanım modüllerinin müfredata eklenmesi "
            "önerilmektedir."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/yapay-zeka-okuryazarligi-2024",
    },
    {
        "article_title": "Bulut Bilişim Ortamlarında Konteyner Güvenliği ve Politika Tabanlı Erişim Denetimi",
        "journal_name": "Ulusal Yazılım Mühendisliği Sempozyumu Bildiriler Kitabı",
        "pub_year": "2025",
        "abstract_text": (
            "Konteynerleştirilmiş uygulamaların yaygınlaşması, imaj tarama ve çalışma zamanı "
            "güvenliği konularını öne çıkarmıştır. Bu çalışmada Kubernetes kümelerinde politika "
            "tabanlı erişim denetimi ile güvenlik bağlamı zorunluluklarının birlikte kullanımı "
            "değerlendirilmiştir. Deney sonuçları, yanlış yapılandırılmış yetki rollerinin "
            "otomatik denetimle erken yakalanabildiğini göstermektedir. DevSecOps süreçlerine "
            "entegre edilen kontroller, dağıtım hızını anlamlı ölçüde düşürmeden risk yüzeyini "
            "daraltmıştır."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/konteyner-guvenligi-2025",
    },
    {
        "article_title": "Açık Erişim Yayıncılıkta Metaveri Kalitesi ve OAI-PMH Uyumluluğunun Değerlendirilmesi",
        "journal_name": "Bilgi Dünyası",
        "pub_year": "2022",
        "abstract_text": (
            "Açık erişim dergilerinde metaveri tutarlılığı, keşfedilebilirlik ve atıf görünürlüğü "
            "açısından kritik öneme sahiptir. Bu araştırma, OAI-PMH uç noktalarından toplanan "
            "kayıtların başlık, özet, yazar ve yıl alanlarındaki eksiklik oranlarını "
            "incelemektedir. Sonuçlar, standartlaştırılmış Dublin Core eşlemelerinin indeksleme "
            "başarısını artırdığını doğrulamaktadır. DergiPark ekosistemindeki yayıncıların "
            "metaveri denetim kontrol listelerinden yararlanması önerilmektedir."
        ),
        "dergipark_url": "https://dergipark.org.tr/tr/pub/example/oai-pmh-metaveri-2022",
    },
]


class Command(BaseCommand):
    help = (
        "DergiPark önbellek havuzuna bilişim, yapay zeka, yazılım mühendisliği "
        "ve eğitim alanlarından 10 adet gerçekçi Türkçe akademik makale özeti ekler."
    )

    def handle(self, *args, **options):
        created_count = 0
        skipped_count = 0

        for item in SEED_ARTICLES:
            obj, created = DergiParkCache.objects.get_or_create(
                article_title=item["article_title"],
                defaults={
                    "journal_name": item["journal_name"],
                    "pub_year": item["pub_year"],
                    "abstract_text": item["abstract_text"],
                    "dergipark_url": item["dergipark_url"],
                },
            )
            if created:
                created_count += 1
            else:
                skipped_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"DergiPark önbelleği güncellendi: {created_count} yeni kayıt eklendi, "
                f"{skipped_count} mevcut kayıt atlandı. "
                f"Toplam havuz: {DergiParkCache.objects.count()} makale."
            )
        )
