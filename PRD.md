# Kullanım Kılavuzu

WFM’de günlük çağrı tahmini, yarım saatlik personel ihtiyacına dönüşür. Planlama bu ihtiyacı vardiyalarla karşılar. Yayından sonra temsilci kendi çalışma ve mola saatlerini görür, yönetim ise gerçekleşen sonuçları tahminle karşılaştırır.

## Rolüne göre nereden başlamalısın?

| Yapmak istediğin işlem | Başlangıç noktası |
| --- | --- |
| Temsilci olarak bugünkü yemek ve molanı görmek, uygun koçluk saati istemek | İzleme |
| Kendi vardiyanı, ders programını veya talebinin sonucunu görmek | Takip |
| Takım lideri olarak çalışma saatini girmek ve personeline koçluk atamak | Ajanda |
| Personel listesini ve personel taleplerini incelemek | Personel Takip |
| İhtiyaç hesaplamak ve vardiya hazırlamak | Mesai Planı ve Vardiya Planı |
| Karar bekleyen işlemleri incelemek | Onay Merkezi |
| Geçmiş kayıtları bulmak | Veri ve Kayıt Merkezi |

Menü ve işlem yetkileri giriş yaptığın role göre belirlenir. Planlama, rol izinlerini **Ayarlar → Yetkilendirme** altında yönetir.

## 1. Günlük tahmini hazırla

**Çağrı Tahmini → Veri Kaynağı** ekranında tarih ve çağrı adedi alanlarını seç. **Veri Kalitesi** ekranında eksik günleri kontrol et. **Feature Engineering** altında geçmiş gün etkilerini, ekstre kesimi ve son ödeme gibi özel günleri değerlendir. **Model Kur** ile aday modelleri çalıştır, **Model Raporu** ile geçmiş başarısını incele. **Tahmin** ekranında kullanacağın dönemi seçip sonucu kaydet.

## 2. Gün toplamını yarım saatlere dağıt

**Mesai Planı → Tahmin Kaynağı** altında model sonucunu veya kayıtlı tahmini seç. Günlük adedi kendin belirlediğinde elle giriş seçeneğini kullan. **İnterval** ekranında haftanın yedi günü için 48’er yarım saatlik ağırlığı incele. Sistem önceki haftaların aynı günlerini ve geçmiş dağılımların başarısını kullanır. Profili kaydet, **Kayıt Seçim** ekranında planlamada kullanılacak profili aktif yap.

Örnek olarak pazartesi tahmini 10.000 çağrıysa, 10.00–10.30 ağırlığı %4 olan bir dilime 400 çağrı düşer. Dağılımı değiştirirken günün toplamını kontrol et.

## 3. Personel ihtiyacını hesapla

**Mesai Planı → Personel Hesap** ekranında dönemi, ortalama görüşme süresini (AHT), hedef servis seviyesini, hedef yanıt süresini, doluluk sınırını ve shrinkage oranını seç. Geçmiş statü kullanımı önerisini inceleyebilir veya yarım saatlik kuralları kullanabilirsin. Hesaplanan dilimleri kaydet.

| Sonuç | Nasıl okunur? |
| --- | --- |
| Net Agent | Dilimde hedefi karşılamak için hatta bulunması gereken kişi sayısı |
| Planlanan Agent | Yemek, mola ve diğer kayıplar hesaba katıldığında vardiyaya yazılması gereken kişi sayısı |
| Beklenen servis seviyesi | Tahmini çağrı ve AHT ile net ekibin hedef süre içinde karşılaması beklenen çağrı yüzdesi |

Örneğin net ihtiyaç 8 ve shrinkage %20 ise planlanan ihtiyaç 10 kişidir. O yarım saatte iki kişi statüdeyken sekiz kişi hatta kalabilir.

## 4. Vardiyayı oluştur ve kontrol et

1. **Vardiya Planı → Plan Dönem Seçimi** altında başlangıç ve bitişi onayla. **Vardiya Kuralları** altında grup sürelerini, dinlenmeyi, gece kotalarını ve statü haklarını kontrol et.
2. **Talepler** ekranında dönemi etkileyen bekleyen kayıtları değerlendir. Gerekçeyle es geçtiğin talepleri ve taslakta simüle ettiğin talepleri ayırt et. **Vardiya Saatleri** altında kesin kayıtları ve elle yerleştirmeleri incele.
3. **Yabancı Dil Planı** kullanıyorsan İngilizce ve Arapça ihtiyaçlarını kendi ekranlarında gir. Türkçe ihtiyaca katkı verecek kişileri seçip sayılarını aktar. Dil planlarını ayrı ayrı onaya gönderebilirsin.
4. **Oluştur & Kontrol & Yayınla** altında grup önceliğini seçip otomatik taslağı oluştur. Örneğin bir hücrede **5/10 · −5**, on kişilik ihtiyaca beş kişinin yazıldığını gösterir.
5. **Taslak Aksiyonları** altında açıkları, kural uyarılarını ve uygun vardiyaları incele. Düzeltme sonrası aynı gün ve yarım saati yeniden kontrol edip taslağı yayın onayına gönder.

## 5. Onayla, yayımla ve izle

**Yayın Onayları** ve **Onay Merkezi** içinde önce planın dilini ve tarihini doğrula. Günlük Erlang kartlarında toplam planlanan sürenin çağrı, hazır bekleme ve yan statülere dağılımını incele. Bir veya iki kişi eksik senaryosu, aynı çağrı hacminde doluluk ile servis seviyesinin nasıl değişeceğini gösterir. Yemek ve mola sırasında hatta kaç kişinin kaldığını yarım saatlik tabloda kontrol et.

Yayın onayı etkin olduğunda iki farklı planlamacı onayı gerekir. Açık %5’i aşarsa Planlama Yöneticisi onayı da gerekir. Yayınlanan vardiyalar **Tüm Vardiyalar** ve **Takip → Benim Vardiyam** üzerinden görülebilir. Gün içinde **Güncel Takip Analizi** ekranından tahmin, gerçekleşen çağrı, servis seviyesi ve statü dağılımını izle.

## Diğer işler

- **Similasyon** ile çağrı, AHT, shrinkage ve servis hedefi değiştiğinde gereken kapasiteyi karşılaştır.
- **Fatura Mutabakat** ile şirket ve kaynak için ücret parametrelerini belirle, ödeme tutarını ve statü günlerini incele.
- **Raporlar** ile yetkin kapsamındaki yönetim göstergelerine bak. **Ayarlar** altında görünümü, bildirimleri ve uygulamaya ilettiğin görüşleri yönet.
- Demo gerçekleşme verileri 1 Ocak–15 Kasım 2026 dönemini kapsar. Geçmiş shrinkage örneğini incelerken bu aralıktan tarih seç. İleri tarihe ait tahminler de kayıtlarda bulunabilir.
