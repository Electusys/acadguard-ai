# AcadGuard AI

AcadGuard AI, Türkçe akademik taslakları incelemek için geliştirilmiş bir Django uygulamasıdır. PDF, DOCX ve TXT dosyalarını veya doğrudan yapıştırılan metni paragraf bazında inceler. Raporda yazım örüntülerini, görünmez Unicode karakterlerini ve DergiPark yayın havuzundaki benzerlikleri gösterir.

## Windows’ta kurulum

Python kurulu bir bilgisayarda proje klasörünü PowerShell ile açın ve aşağıdaki komutları çalıştırın.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
```

Kurulumdan sonra `AcadGuard_Baslat.bat` dosyasına çift tıklayın. Kontrol paneli [yerel uygulama adresinde](http://127.0.0.1:8000/) açılır.

## Belge analizi

1. **Yeni Taslak Analiz Et** ekranını açın ve belgeye bir başlık verin.
2. Dosyayı seçin veya metni yapıştırın. Kaynakçayı hariç tutma ve DergiPark karşılaştırması seçeneklerini belirleyin.
3. **Analizi Başlat ve Raporu Oluştur** düğmesine basın. Raporda bir paragrafa tıklayarak o paragrafın bulgularını inceleyin.

## Gemini ve yerel analiz

Varsayılan Gizlilik Modu açıkken Gemini çağrısı yapılmaz. AI izi skoru cümle uzunluğu, sözcük çeşitliliği ve diğer yerel sinyallerden hesaplanır. Bu skor tek başına metnin kim tarafından yazıldığını göstermez.

İsteğe bağlı Gemini açıklamaları için **Gemini API Anahtarı** bölümünü açın, Gizlilik Modu’nu kapatın ve anahtarınızı girin. Formdaki anahtar yalnızca o analizde kullanılır. Sunucuda tanımlı `GEMINI_API_KEY` ortam değişkeni de kullanılabilir.

Yerel skoru 60 veya üzeri olan uygun paragrafların ilk 1.200 karakteri ve ölçümleri, kısa bir açıklama üretmesi için Gemini’ye gönderilir. Raporun **Gemini Kullanımı** alanı, kaç paragrafta yanıt alındığını veya neden yerel açıklama kullanıldığını gösterir.
