# Performetre — sürüm notları

## Mobil 0.1 (deneme sürümü, Aralık 2026 — Android)
- İnternet olmadan ölçüm: değerler telefonda saklanır, bağlantı gelince gönderilir
- Büyük tuş takımı, kronometre, SWFT sayaçları, not, sıradaki ve tablo görünümü, olağandışı değer uyarısı
- Sporcu listesi ve kaydı, sonuç kartları, test kataloğu, veli/antrenör/kulüp raporu; veli yalnız kendi çocuğunun raporunu görür
- 7 dil, açık ve koyu tema
- Mağazada değil; ayrıntı ve kalan işler `MOBIL.md`
- Mobil oturum artık 7 gün kullanılmazsa kapanır
- Web ve mobilde alt bilgiye 2187labs imzası eklendi (raporlara girmez)

## 1.0 (teslim adayı, Aralık 2026 — web)
**Antrenör**
- Sporcu kaydı ve Excel/CSV'den toplu aktarma
- Saha modu: test oturumu, sıradaki/tablo görünümü, taslak, bağlantı kopunca cihazda yedek, olağandışı değer uyarısı
- Çalışmalar (ön/ara/son test tasarımı), ilgi anketi, SWFT girişi
- Sonuçlar, ayrıntılı analiz, karşılaştırma (Excel/CSV), kayıt düzeltme ve geri alma
- Veli, antrenör ve kulüp raporu; PDF

**Veli**: yalnız kendi çocuğunun raporu.

**Kulüp yöneticisi**: ekip, davetler, veli–sporcu bağı, KVKK dışa aktarma ve kişisel veriyi silme.

**Sistem yöneticisi**: kulüpler, kullanıcılar, test kataloğu ve norm editörü, metin/çeviri editörü, marka, e-posta, özellik
anahtarları, sağlık, yedekler, denetim kaydı, iki adımlı doğrulama.

**Tanıtım sayfası**: oturumu olmayan ziyaretçi ana adreste Performetre'nin ne olduğunu, kime yaradığını ve örnek ekranları görür; buradan oturum açar.

**Diller**: Türkçe, İngilizce, Almanca, Fransızca, İspanyolca, Rusça, Arapça (sağdan sola). Açık ve koyu tema.

### Bu sürümde olmayanlar
- Mobil uygulama: ayrı pakettir, aşağıda
- "Parolamı unuttum" e-postası: parolayı yönetici sıfırlar
- Yedeğin sunucu dışına kendiliğinden kopyalanması ve şifrelenmesi

### Bilinen açık konu
- SWFT indeksinin ölçeği ile normunun ölçeği uyuşmuyor; bilimsel karar bekliyor (`YOL_HARITASI.md` 4f).
