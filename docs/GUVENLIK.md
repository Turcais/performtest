# Performetre — güvenlik testleri ve sonuçları (Faz 6)

Tarih: 23 Aralık 2026. Çerçeve: OWASP ASVS 4.0 Düzey 2 başlıkları. Bu belge geliştirici tarafının kendi denetimidir;
bağımsız bir sızma testinin yerine geçmez.

## Denetlenenler

| Konu | Nasıl | Sonuç |
|---|---|---|
| Yetki matrisi | Kulüp verisine dokunan bütün uçlar × oturumsuz / başka çocuğun velisi / başka kulübün yöneticisi / yetkisi yetmeyen antrenör; gerçek kayıtlarla (`tests/test_security.py`), yönetim uçları `test_admin.py` | Açık yok; reddedilen hiçbir istek veri göstermedi ya da değiştirmedi |
| Yabancı kimlik (IDOR) | Kendi kulübünün ucuna başka kulübün sporcu, oturum, davet, üye kimliği | Açık yok |
| Toplu atama | Beklenmeyen alanlar (`is_superadmin`, `club_id`…) | Reddediliyor |
| CSRF | Durum değiştiren bütün uçlar: belirteçsiz, yanlış belirteç, yabancı köken | Hepsi 403 |
| Oturum | Sabitleme, adresteki belirteç, veritabanında belirteç, süre | Açık yok |
| Kaba kuvvet | Ardışık ve eşzamanlı parola denemeleri | **İki açık bulundu, düzeltildi** (aşağıda) |
| Enjeksiyon | SQL, HTML, formül, yol, NUL; bütün GET sorguları, yollar ve gövdelerdeki metin alanları | SQL/HTML açığı yok; **NUL 500 veriyordu, düzeltildi** |
| Dosya yükleme | Zip bombası, XML varlık genişletme, dış varlık, makro; sahte logo | Reddediliyor |
| İçerik güvenliği (CSP) | Bütün sayfalar gerçek tarayıcıda | `unsafe-inline` betik izni **kaldırıldı**; istek başına nonce |
| Bağımlılıklar | `pip-audit` (kilit dosyası), `pnpm audit` | Bilinen açık yok |
| Gizli anahtar | Git geçmişi ve kaynak: özel anahtar, bilinen API anahtarı biçimleri, gömülü parola | Bulunmadı |

## Bulunan ve düzeltilenler
1. **Parola değiştirme deneme sınırına girmiyordu**: açık kalmış bir oturumu ele geçiren, şimdiki parolayı sınırsız
   deneyebilirdi. Artık girişle aynı hesap kilidine sayılır.
2. **Eşzamanlı girişler kilidi aşıyordu**: aynı anda gönderilen denemeler, hiçbiri kaydedilmeden sayılıyordu. Aynı hesaba
   denemeler sıraya konur; 24 eşzamanlı denemeden yalnız 5'i parolaya ulaşır.
3. **Giriş yağmuru belleği tüketebilirdi**: her parola denetimi 64 MB kullanır; aynı anda en çok dördü çalışır (süreç başına).
4. **Yaygın parolalar kabul ediliyordu** ("1234567890"): en sık kullanılan yaklaşık 9.000 parola reddedilir (SecLists/NCSC, MIT).
5. **NUL karakteri 500 hatası veriyordu**: artık 422.
6. **Satır içi betiğe izin** (CSP) kaldırıldı.
7. **Eski giriş denemeleri** (e-posta, IP) süresiz duruyordu: 30 günden eskileri ve süresi dolmuş oturumlar silinir.
8. **Kapsayıcı günlükleri** sınırsız büyüyordu: hizmet başına en çok 50 MB.
9. **Erişilebilirlik**: giriş ekranında parola alanının etiketi ekran okuyucuya bağlı değildi.

## Yük ve erişilebilirlik
- `araclar/yuk_testi.py`: 50 antrenör aynı anda saha modunda (4 çekirdek, 2 API süreci, yük üreten de aynı makinede):
  1.376 istek, 0 hata. Değer kaydı p50 32 ms, p95 158 ms; oturumu kaydetme p95 2,3 sn; 50 kişinin aynı saniyede girişi p95 3,7 sn.
- axe (WCAG 2.2 AA kuralları): antrenör, kulüp yöneticisi, sistem yöneticisi ve veli ekranları; tr/ar/ru/de, açık/koyu
  tema, 390 ve 1366 px örnekleri. Kalan ihlal yok, yatay taşma yok. Otomatik araç sorunların bir bölümünü bulur;
  gerçek ekran okuyucuyla elle deneme yapılmadı.
- Lighthouse (giriş ekranı, mobil benzetim, tr ve ar): erişilebilirlik 100, en iyi uygulamalar 100, performans 77–78 (en büyük öğe 4,2 sn;
  test makinesi aynı anda başka işler yaparken ölçüldü, sunucuda yinelenecek). Arama motorlarına kapalı olması bilinçlidir.

## Bilinçli kabul edilen riskler
- Beş yanlış parola hesabı 15 dakika kilitler; kötü niyetli biri bir kullanıcının girişini geciktirebilir. Tahmine karşı koruma öncelikli tutuldu.
- Saha modunun cihazdaki yedeği (sporcu kimliği + ölçüm, ad yok) çıkışta silinmez: gönderilmemiş ölçüm kaybolmasın.
- Yedek dosyaları sunucuda şifresizdir (bkz. `KURULUM_VE_ISLETIM.md`).
- `style-src 'unsafe-inline'`: grafiklerin ölçüsü için; betik çalıştıramaz.

### Kamerayla ölçüm
- Görüntü tarayıcının (telefonda uygulama içi sayfanın) içinde işlenir; görüntü alan bir uç yoktur. Model ve çalıştırma dosyası kendi sunucumuzdan gelir.
  Sunucuya yalnız onaylanan sayı ve ölçüm bilgisi (sürüm, kare hızı, hata, düzeltildi mi) gider.
- Kullanılan kitaplık (MediaPipe) Google'a kullanım kaydı göndermeyi dener; sayfanın içerik politikası (`connect-src 'self'`) engeller. Tarayıcı
  konsolunda bu engellemenin iletisi görülür, hata değildir. **Bu kural gevşetilirse kayıt gitmeye başlar.**
- İçerik politikasına `'wasm-unsafe-eval'` (derlenmiş modül; metinden betik çalıştırmaz) ve `media-src blob:` (cihazdan seçilen video) eklendi.
- `/<dil>/camera` oturumsuz açılır: veri göstermez, almaz, göndermez.
- `/<dil>/figure` (telefondaki üç boyutlu test görseli) de oturumsuzdur: sahneyi uygulama cihaz içinde verir. Sayfa `message` olayını bilerek
  dinlemez; dinlerse başka bir site açtığı pencereye işaretleme yollayabilir. Sahne metni API'de izin listesinden geçer.
- Uygulama kaydı elle değiştiren bir istemci "kamera" bilgisi uydurabilir; bu yalnız kendi kulübündeki kayda yazma yetkisi olan personel için mümkündür.

### Mobil uygulama
- Oturum anahtarı Android Keystore / iOS Keychain'de (`expo-secure-store`). Sporcu listesi, oturum listesi ve gönderilmemiş ölçümler
  uygulamanın kendi alanında, ayrıca şifrelenmeden durur: telefonun kilit ekranı açık olmalı. Telefon yedeğine girmez (`allowBackup: false`),
  çıkışta ve başka kullanıcı girince silinir. Sonuç ve rapor saklanmaz.
- Kaybolan telefon: web'de Hesap ayarları → Açık oturumlar'dan mobil oturum kapatılır (telefonda duran liste uzaktan silinemez).
- `pnpm audit`: 11 kayıt, hepsi `apps/mobile`'ın dolaylı bağımlılığı (`react-native-svg` → `css-select`; `expo` → `minimatch`). İlki yalnız
  CSS'li SVG metni okununca, ikincisi yalnız derlemede çalışır; uygulama ikisini de kullanmaz. Web'de açık kayıt yok.

## Docker yığınında deneme (deneme ortamı, Caddy hariç)
Gerçek imajlar ve `compose.yaml` ile: roller → göç → API → web → yedek hizmeti. Yönetici oluşturma, örnek kulüp aktarma, giriş,
iki adımlı doğrulama, Arapça rapor, PDF üretimi (tr/ar/ru yazı), denetim kaydında gerçek istemci IP'si doğrulandı. Kapsayıcı
kök kullanıcıyla çalışmıyor, dosya sistemi salt okunur; API kapsayıcısında sahip rolün parolası yok; veritabanı dışarı kapalı.
**Yedekten dönme tatbikatı**: yedek alındı, bütün sporcu adları bilerek bozuldu, `restore --swap` ile hepsi geri geldi.

## Gerçek sunucu gerektiren, HENÜZ YAPILMAYANLAR
- Gerçek sunucuda kurulum; Caddy, sertifika ve HTTPS başlıklarının dışarıdan denetimi
- Dışarıdan kapı taraması ve OWASP ZAP taraması; imaj taraması (`docker scout` / `trivy`)
- Gerçek SMTP hesabıyla davet e-postası
- **Eski sistem**: `api/` (Flask) hâlâ yayındaysa K1–K5 açıkları sömürülebilir; kapatılmalı (`YOL_HARITASI.md`).

## Yeniden çalıştırma
```bash
cd apps/api && ../../.venv/bin/python -m pytest tests/test_security.py tests/test_admin.py tests/test_auth.py -q
```
```bash
pip-audit --no-deps --disable-pip -r apps/api/requirements.lock.txt
```
```bash
pnpm audit
```
