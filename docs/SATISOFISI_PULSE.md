# Satisofisi Pulse v0.2 — yeni alıcı keşfi

## Amaç ve kapsam
Yalnızca satisofisi.com'a henüz ulaşmamış potansiyel yeni konut alıcılarının kamuya açık konuşmalarını araştır. Mevcut ziyaretçileri yeniden hedefleme. Kimlik, telefon, e-posta toplama veya izinsiz kişisel iletişim yok. Bireylerin dili milliyet kanıtı değildir. Pazarlar: Türkiye, Kuzey Kıbrıs, Dubai (BAE), Yunanistan. Kaynak: https://satisofisi.com/ (5 Aralık 2026 tarihinde web üzerinden incelendi). 7 dil seçimi ticari araştırma tercihidir; web sitesinin 9 dil beyanıyla karıştırma. 140 sorgu editoryal başlangıç hipotezidir, kullanıcıların gerçek sözleri veya ölçülmüş arama hacimleri değildir.

## Ajana bağlayıcı emir
1. Yirmi sorguluk tam batch için RU 6, FA 5, AR 5, TR 1, UK 1, EN 1, DE 1 araştır. Batch numarasını artırarak sorguları döndür. TR-GR Golden Visa sorgularına başlangıçta öncelik ver. Kota, planlanan sorgu sayısına uygulanır; yarım batch ve başarısız çağrılar kota gerçekleşmesi değildir.
2. Her sorgu için eşit uzunlukta iki çakışmayan tamamlanmış UTC dönemini aynı kaynaklar ve derinlikle tara. API erişimi olmayan kaynakları yok sayma veya sıfır sayma; durumu kaydet. İki dönemde farklı arama sağlayıcısı, kapsama ve sıralama yanlılığı olabilir. Çıkan sayılar tüm internet hacmi değil, dönen sıralanmış örneklerdir. Her kaynağın etkileşimini kendi doğal biriminde tut.
3. Gerçek post URL, tarih, kaynak ve başlıkları sakla. Özetleri doğrudan kullanıcı alıntısı olarak sunma. Alaka, pazar ve dil eşleşmesini insan/ajan kontrolünden geçir. Aynı URL'yi aynı sorguda bir kez say; farklı sorguların örtüşen sonuçlarını toplayıp pazar büyüklüğü uydurma. Almanca dahil yedi dilde satın alma sözcükleri yalnızca gösterge, gerçek alım niyeti garantisi değildir.
4. Her sorguyu 35 konuşulma + 20 değişim + 25 alım sinyali + 10 aktif stok uyumu + 10 içerik açığı üzerinden sırala. Konuşulma = 35*min(1,ln(1+n)/ln(31)); n tekil gözlenen URL. Değişim: karşılaştırılabilir örnek artış yüzdesi / 5, [0,20] aralığı; 3+ yeni örnek ve temiz sıfır başlangıcında 20; belirsiz/küçük örnekte null. Alım = 25*alım ifadesi içeren satır oranı. Stok var=10 yok=0; CMS açığı var=10 yok=0. Ölçülmemiş bileşeni null tut, puan bir alt sınır/sezgisel sıralamadır; olasılık veya tahmini gelir değildir.
5. Sıfır gözlemde iş üretme, 1–2 gözlemde keşif hipotezi, 3+ gözlemde CMS kontrolü sonrası teklif. Aktif uygun stok yoksa satış görevi verme. İçerik zaten varsa yeni URL açma; mevcut içeriğin yeni alıcıya erişim fırsatını değerlendir. Sadece birinci el projeler. Türkiye ilanlarında fiyat yayımlama; güncel fiyat talebi CTA. Diğer pazarlarda yalnız doğrulanmış, tarihli başlangıç fiyatı varsa kullan. Sosyal medyada proje ve firma adıyla tanıtım yok; soru ve ihtiyaç temelli içerik.
6. İşin türünü seç: satın alma → landing/filtre; fiyat → ödeme planı rehberi; itiraz → kontrol listesi; karşılaştırma → bölge/pazar tablosu; süreç → uygulamalı rehber. Her görevde kanıt bağlantısı, teslimat, sorumlu, kabul koşulu, KPI. Hukuk ve fiyat bilgilerini yayımlamadan önce birincil kaynakla kontrol et; araştırmada neyin konuşulduğu belirleyicidir, doğruluk filtresiyle gündemi bastırma.
7. Yayın, reklam harcaması, kişisel temas veya CMS mutasyonu otomatik yapılmaz. SEO/GEO/AEO uyumlu içerikte açık yanıt, özgün fayda, kaynaklar, dil bazlı canonical/hreflang denetimi, uygun bağlantı, doğru CTA ve ölçüm bulunmalı. İnce/tekrar sayfa üretme. Yeni organik kullanıcı, nitelikli yeni lead ve dönüşüm ölç; tekrar ziyaretçi/lead ayrı tutulur. Search Console ve GA4 mevcut olsa da bu paket onlara bağlanmaz.
8. Yalnız gerçekten gerçekleşen çalışmayı bildir. Test fixture'ı canlı veri değildir; kota, hacim, dönüşüm, gelir ve entegrasyon başarısı uydurma. Başarısız sorguyu kaydet ve batch'i hata koduyla bitir. Gerçek kaynak erişimlerini önce upstream doctor/setup ile kontrol et.

## Kurulum
ZIP'i last30days-skill checkout köküne aç (önceki Pulse dosyaları da dahil). Orijinal araştırma motoru dahil değildir; upstream kurulumu gerekir. Önce testleri çalıştır:

```sh
python3 -m unittest discover -s tests -p 'test_*pulse*.py' -v
python3 skills/last30days/scripts/satisofisi_pulse.py plan --batch 0 --output batch0.json
python3 skills/last30days/scripts/satisofisi_pulse.py run --batch 0 --limit 1 --days 30 --depth default --sources reddit,x,youtube --output-dir runs/batch0-pilot
```

`plan` ağ çağrısı yapmaz. `run` gerçek upstream CLI'ı çalıştırır, mock kullanmaz; varsayılan bir sorgu = iki upstream çağrısı. Tam batch `--limit 20` = en fazla 40 upstream çalıştırması, upstream iç API istekleri daha fazla olabilir. Her çalıştırmada yeni output dizini kullan. API ücretleri/erişimleri mevcut upstream ayarlarına bağlıdır. 30 günün son günü varsayılan olarak dün UTC'dir. Batch'leri otomatik zamanlama kurulmamıştır; planlı harici yürütücü kullanılabilir. Upstream bulunmazsa run hata verir. Sorgu bazlı iki orijinal JSON ve opportunity.json, toplu report.json kaydedilir. Başarısızlıklar ayrı listelenir; program 2 döndürür.

## CMS envanteri (isteğe bağlı, gerçek CMS incelemesinden sonra)
`--inventory reviewed-cms.json` parametresi kullan. Format: sorgu kimliği -> `active_matching_projects` (negatif olmayan tamsayı) ve `content_gap` (boolean). Örnek aşağıda sadece biçimi gösterir, veri değildir:

```json
{"tr-gr-buy":{"active_matching_projects":null,"content_gap":null}}
```

Alanlar bilinmiyorsa null bırak, otomatik sıfırlama yok. Bu paket mevcut CMS içeriğini taramaz ve gerçek stok eşlemesini yapmaz. Sorguların gerçek talep hacmi doğrulanmamış, canlı upstream API testi gerçekleştirilmemiştir. Önceki Pulse motorunun örnekleme ve dil sınırlamaları devam eder.
