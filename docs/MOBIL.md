# Mobil uygulama (`apps/mobile`)

Expo SDK 58 / React Native; Android ve iOS aynı koddan. İlk hedef Android. Metinler, renkler, API istemcisi ve saha modu
mantığı web ile ortaktır (`packages/i18n`, `tokens`, `api-client`, `field`).

## Ne yapar
- **Antrenör / kulüp yöneticisi:** ölçüm oturumu (saha modu: tuş takımı, kronometre, SWFT, not, Tablo), sporcu listesi ve kaydı,
  sonuç kartları, ölçüm geçmişi, test kataloğu ve görselleri, veli/antrenör/kulüp raporu.
- **Test görseli:** üç boyutlu sporcu sunucudaki `/<dil>/figure` sayfasıyla çizilir (`ui/figure-view.tsx`); hazır olana dek ve bağlantı yokken düz çizim görünür.
- **Kamerayla ölçüm:** ölçüm ekranındaki "Kamerayla ölç" düğmesi sunucudaki `/<dil>/camera` sayfasını uygulama içinde açar (`features/field/camera-sheet.tsx`,
  `ui/camera-view.tsx`); web ile aynı ekran. Sayfaya sporcu bilgisi ve oturum verilmez, geriye yalnız onaylanan sayı döner. **Bağlantı ister**
  (ilk açılışta ~20 MB iner). Kamera izni ilk kullanımda sorulur.
- **Veli:** yalnız kendi çocuğunun veli raporu.
- **Yalnız web'de:** ayrıntılı analiz, karşılaştırma, dosyadan aktarma, kayıt düzeltme, çalışma ve ilgi anketi düzenleme, ekip,
  gizlilik, yönetim, iki adımlı doğrulamanın kurulumu.

## Çevrimdışı çalışma
- İlk giriş internet ister. Sonra sporcu listesi, katalog, oturum listesi ve taslaklar telefonda durur; ölçüm bağlantısız başlar ve sürer.
- Her değişiklik önce telefona yazılır, bağlantı gelince gönderilir (`packages/field/src/draft-engine.ts`). Aynı taslak iki kez
  oluşmaz (`client_id`); başka cihazda değiştiyse kullanıcı seçer.
- Kaydı bitirme (denetim + gönderim), sonuçlar ve raporlar bağlantı ister; rapor telefonda saklanmaz.
- Çıkışta telefondaki veri silinir; gönderilmemiş ölçüm varsa önce sorulur. Oturum 7 gün kullanılmazsa kapanır.

## Komutlar (`apps/mobile` içinde)
- Denetim: `pnpm typecheck` · `pnpm check:keys` (koddaki her metin anahtarı `tr.json`'da var mı)
- Tarayıcıda önizleme: `PERFORMETRE_API_URL=http://localhost:3000 pnpm export:web` → `dist-web/` (API ile aynı kökten sunulur)
- Simgeler: `node scripts/icons.mjs` (Playwright gerekir)
- Android paketi: aşağıda. `android/` klasörü üretilir, git'e girmez.

## Android paketi (APK)
Gerekenler: Node 22, JDK 21 ve 17, Android SDK (platform 36 ve 37.0, build-tools 36.0.0 ve 37.0.0, NDK 27.1.12297006, CMake 3.22.1),
`ANDROID_HOME`. Sunucu adresi derleme anında yazılır; verilmezse demo.

```bash
PERFORMETRE_API_URL=https://ALAN-ADI npx expo prebuild --platform android --no-install
```

```bash
cd android && PERFORMETRE_API_URL=https://ALAN-ADI NODE_ENV=production ./gradlew assembleRelease -PreactNativeArchitectures=arm64-v8a,armeabi-v7a
```

`react-native-worklets` ve `react-native-reanimated` sürümleri Expo SDK'nın beklediği sürüme sabittir (`expo/bundledNativeModules.json`); daha
yenisi Android'de derlenmez. İkisi yalnız SDK ile birlikte yükseltilir.

Çıktı: `android/app/build/outputs/apk/release/app-release.apk`. Bu paket **deneme anahtarıyla** imzalanır: elle kurulur, mağazaya
yüklenemez. Mağaza sürümü ayrı anahtar ister; anahtar depoya girmez ve kaybedilmemelidir. Mağaza sürümüne geçerken deneme sürümü
telefondan kaldırılır.

## Mağazaya çıkmadan önce
- Uygulama kimliği `com.performetre.app`: ilk yüklemeden sonra değiştirilemez, müşteri onaylamalı.
- Google Play hesabı (tercihen kurum adına; yeni kişisel hesapta 12 kişiyle 14 gün kapalı deneme şartı var), gizlilik politikası adresi,
  veri güvenliği formu, ekran görüntüleri.
- iOS: Apple Developer hesabı ve derleme için Mac ya da bulut derleme.
- Gerçek telefonda deneme: `docs/MOBIL.md` sonundaki liste.

## Gerçek telefonda denenecekler
1. Giriş, uygulamayı kapatıp açma, 7 dil; Arapçada yönün dönmesi.
2. Uçak kipinde yeni ölçüm, uygulamayı zorla kapatma, geri açma, bağlantıyı açma: değerler tam gitmeli.
3. Kronometre ve titreşim; ekranın ölçümde kapanmaması.
4. PDF paylaşma (sunucuda PDF açıkken), tarih seçici, TalkBack ile giriş ve değer yazma.
5. Küçük telefon, tablet (yatay), koyu tema.
6. Kamerayla ölçüm: izin sorusu; şınav/mekik/barfiks sayımı (elle sayımla karşılaştırarak, saniyede kaç kare işlediği); telefonun kendi ağır çekim
   videosuyla sıçrama (120 ve 240 kare/sn; çekim hızı doğru bulunuyor mu); ölçüm sırasında ekranın kapanmaması; ses.
