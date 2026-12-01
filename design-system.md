# Tasarım Sistemi

Bu rehber, yeni bir ekran eklerken WFM’deki yerleşimi, renk anlamlarını ve veri gösterimini sürdürmek için kullanılır.

## Ekran ve gezinme

Ana menüdeki ekran adı ve simgesi sayfanın üst başlığıdır. Ekran içi bölümleri ortak `sections` bileşenine kaydet. Vardiya Planı gibi çok bölümlü ekranlarda seçenekler dar alanda ortalanarak ikinci satıra geçer. Bir bölümde önce tarih ve kapsam seçimi, sonra özet, ardından grafik veya ayrıntılı tablo gelsin. Aynı başlığı içerikte tekrar etme.

Tipografide uygulamanın mevcut yazı ailesini ve Streamlit başlık düzeylerini kullan. Bölüm başlığı, metrik adı, metrik değeri ve kısa açıklama ayrı birer hiyerarşik düzeydir. Bölümleri ortak vurgu çizgisi veya ayırıcıyla ayır.

## Tema ve renklerin anlamı

`ortak/tema.py` içindeki Okyanus, Mürdüm, Orman ve Gece paletleri ekranın genel görünümünü belirler. Başlık vurgusunda `--wfm-primary`, açık zeminde `--wfm-soft`, ana başlıkta `--wfm-dark`, ayırıcıda `--wfm-line` kullan. Palet değiştiğinde buton ve operasyon durumlarının anlam renklerini koru.

| Gösterilen bilgi | Görsel davranış |
| --- | --- |
| Onaylandı veya uygulandı | Açık yeşil zemin ve koyu yeşil durum metni |
| Reddedildi | Açık kırmızı zemin ve koyu kırmızı durum metni |
| Beklemede veya iletildi | Açık sarı zemin ve okunabilir koyu etiket |
| İhtiyaç farkı | Eksik kırmızı, sıfır nötr, fazla yeşil. Hücrede işaretli fark ve atanan/ihtiyaç birlikte görünür. |
| Vardiya ve izin | Takvimde mevcut vardiya rengini, saat aralığını veya izin adını birlikte göster. |

Talep durumu renklerini `ortak/durum_renkleri.py`, takvim ve vardiya stillerini `ortak/vardiya_gorunumu.py` üzerinden al. Renk tek başına karar vermek için yeterli bilgiyi taşımaz.

## Hangi bileşeni kullanmalı?

| İhtiyaç | Projedeki karşılığı | Uygulama kuralı |
| --- | --- | --- |
| Karşılaştırılabilir özet ölçüler | `ortak/modern_kartlar.py` içindeki `metric_cards` | Aynı satırda eşit yükseklik, kısa etiket, belirgin değer ve açık birim kullan. |
| Yemek, mola ve koçluk saatleri | `ortak/statu_kartlari.py` | Saat aralığı ve statüyü kompakt kartta birlikte göster. |
| Kapsama, açık ve fazlalık | `ortak/planlama_gorunumu.py` | Özet ve ayrıntıyı aynı dönemden üret. Donutta merkeze oranı veya adedi koy ve paydanın ne olduğunu belirt. |
| Günlük Erlang süre bütçesi | `ortak/erlang_gunluk.py` | Önce toplam süre ve parçaları, ardından kişi başı eşdeğer, en sonda doluluk ve servis senaryoları gelir. |
| Talep ve karar geçmişi | `ortak/talep_gorunumu.py` | Talep eden kişi, tarih, içerik, karar ve gerekçe birbirinden ayırt edilebilmeli. |

## Tablo ve grafik dili

Yarım saatlik hücrelerde saat aralığını yaz (örneğin **14.00–14.30**). Günlük tabloda gün adını tarihle birlikte göster. Kişi sayısında tam sayı, sürelerde saat ve dakika kullan. Ölçülemeyen değer için **—**, ölçülmüş sıfır için **0** göster. Günlük grafiğin eksenini gün, gün içi grafiğin eksenini saat aralığı olarak etiketle.

Örneğin ihtiyaç 12 ve atanan 15 ise hücrede **15/12 · +3** yer alır. Yönetici hem ihtiyacı hem farkı tek bakışta görür. Net ekip, planlanan ekip ve statü sonrasında hatta kalan ekip farklı ölçülerdir. Kart veya sütun başlığı hangi ölçünün gösterildiğini açıkça söylemelidir.

## Değişikliği kontrol etme

Yeni bir görünümü dar ve geniş pencerede, uzun bir personel adıyla ve boş bir dönemle aç. Kartların aynı hizada kaldığını, başlıkların kesilmediğini, palet değiştiğinde durumların okunabildiğini kontrol et. Bir tablodan üretilen özet kartın seçili tarih, dil ve kişi filtresini tabloyla birlikte değiştirdiğini doğrula.
