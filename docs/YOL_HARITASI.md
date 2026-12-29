# Performetre — Yayına Hazırlık Yol Haritası

> 2187labs · Hazırlanma: 04.12.2026 · Durum: **Faz 0 tamamlandı** (bu belgeyle birlikte)
>
> Bu belge projenin tek yol haritasıdır. Her faz sonunda güncellenir.

---

## 1. Alınan kararlar

| Konu | Karar | Gerekçe |
|---|---|---|
| Marka | **Performetre** | En son seçilen ad; kodda "Ölçüt / PerformTest" geçen yerler fazlar boyunca temizlenir. |
| Backend | **Python bilimsel motor (`olcut/`, `veri/`) + FastAPI + PostgreSQL** | ~25.000 satırlık doğrulanmış norm/LMS/branş motoru yeniden yazılmaz; FastAPI otomatik OpenAPI şeması üretir → web ve mobil için tipli istemci. |
| Frontend | **pnpm monorepo + Next.js 16 (App Router)** | `apps/web` bugün, `apps/mobile` (Expo / React Native) yarın; çeviriler, tasarım token'ları, API istemcisi ve doğrulama ortak paketlerde. |
| Tasarım | **Bilimsel-premium** | Sade, güçlü tipografi, veriyi öne çıkaran grafikler; açık (varsayılan) + koyu tema. |
| Diller | **TR, EN, RU, ES, FR, DE, AR** (Arapça sağdan sola) | Çeviriler 2187labs tarafından hazırlanır; her anahtar "gözden geçirilmedi" işaretiyle gelir, admin panelinden düzeltilip onaylanır. |
| Yayın | **Docker (her yerde)** | Tek `docker-compose` ile on-premise veya VPS/Railway; veriler müşterinin seçtiği ülkede kalır (KVKK, çocuk verisi). |
| Admin | **Her şeyi yönetir** | Kullanıcı/kulüp/sporcu, test kataloğu ve normlar, içerik ve çeviriler, sistem/denetim/KVKK/yedek, marka ayarları. |

---

## 2. Mevcut sistem denetimi (müşterinin bildirmediği hatalar dahil)

Denetim 04.12.2026'da `main` dalındaki kod üzerinde yapıldı. **Yeni sistem bu hataların hiçbirini devralmaz**; eski Flask API (`api/`) ve eski Next.js (`frontend/`) yeni sistem eşdeğerliğe ulaşınca kaldırılır.

### 2.1 Kritik (canlıda varsa hemen kapatılmalı)

| # | Bulgu | Yer | Etki |
|---|---|---|---|
| K1 | **Oturumsuz istek tam veri indirebiliyor.** `kulup_excel_disa_aktar` yalnız `if kullanici and ...` ile kısıtlıyor; anonim istek kontrolü atlıyor. | `api/routers/admin.py` `/admin/disa-aktar/<kulup_kodu>` | Herhangi biri, herhangi bir kulübün bütün sporcu (çocuk) verisini ZIP olarak indirebilir. KVKK ihlali. |
| K2 | **Sporcu listesi, analiz, veli raporu, kulüp raporu, karşılaştırma ve mobil paket uç noktaları girişsiz çalışıyor.** `_kulup_coz` oturum yoksa istenen kulübü aynen kabul ediyor. | `api/routers/sporcular.py`, `api/routers/mobil.py` `/mobil/paket` | Tüm kulüplerin sporcu adı, yaşı, cinsiyeti, ölçümleri anonim okunabilir. |
| K3 | **JWT gizli anahtarının koda gömülü varsayılanı var.** Ortam değişkeni unutulursa bilinen anahtarla imzalanır. | `api/core/config.py` | Saldırgan istediği rolde (super_admin) token üretebilir. |
| K4 | **Demo hesapları ve parolaları herkese açık** (README) ve boş veritabanında **üretimde de** otomatik oluşturuluyor. | `README.md`, `api/main.py` `demo_yukle_otomatik` | `admin@…` / `Admin123!` ile tam yetki. |
| K5 | **Veli rolü kendi çocuğunu değil, adı `'Ali Demo'` olan ya da kulübün ilk sporcusunu görüyor.** Veli ↔ sporcu ilişkisi veri modelinde yok. | `api/routers/sporcular.py` | Veli başka bir çocuğun verisini görür. |

### 2.2 Yüksek

| # | Bulgu | Yer |
|---|---|---|
| Y1 | CORS `Access-Control-Allow-Origin: *` her yanıtta. | `api/main.py` |
| Y2 | Token `localStorage`'da; herhangi bir XSS token'ı çalar. Refresh token iptal edilemiyor (durumsuz JWT, çıkış = yalnız istemci silmesi). | `frontend/src/app/page.tsx`, `api/routers/auth.py` |
| Y3 | Sunucudan gelen SVG/HTML `dangerouslySetInnerHTML` ile temizlenmeden basılıyor (5 yer); admin'in eklediği özel test SVG'si kalıcı XSS'e dönüşebilir. | `frontend/src/components/features/*` |
| Y4 | Kulüp yöneticisi `/admin/ozet` ile **bütün kulüplerin** sporcu/ölçüm sayılarını görüyor (kiracı yalıtımı yok). | `api/routers/admin.py` |
| Y5 | Giriş denemesine sınır yok (kaba kuvvet / parola deneme). | `api/routers/auth.py` |
| Y6 | Rol değişikliği/hesap pasifleştirme, token süresi bitene kadar (60 dk / 14 gün) etkisiz. | `api/core/security.py` |
| Y7 | Kulüp kodu istek gövdesinden alınıp (`veri.get("kulup_kodu")`) ölçüm yazılıyor; super_admin dışında token'a zorlanıyor ama mobil senkronda zorlanmıyor. | `api/routers/mobil.py` |

### 2.3 Orta / veri bütünlüğü

| # | Bulgu |
|---|---|
| O1 | Sporcu kimliği **ad-soyad** (`tam_ad`) üzerinden; aynı adlı iki çocuk çakışır, ad değişince ölçümler kopar. Yeni modelde değişmez UUID. |
| O2 | Tarihler metin (`"15.09.2026"`), sayısal ölçümler JSON metni; sorgulama, sıralama ve doğrulama zayıf. |
| O3 | SQLite tek dosya; eşzamanlı saha girişinde kilitlenme; şema göçü (migration) yok. |
| O4 | Hata yanıtlarında iç ayrıntı sızabiliyor (`/health` istisna metni). |
| O5 | Güvenlik başlıkları yok (CSP, HSTS, X-Frame-Options, Referrer-Policy). |
| O6 | Marka üç adla geçiyor (Ölçüt / Performetre / PerformTest); README Windows `py -3.14`, Docker 3.12. |
| O7 | Ön yüzde rol varsayılanı `super_admin`; yetki arayüzde istemci durumundan okunuyor. |
| O8 | Ön yüz bileşenleri 400–840 satırlık tek dosyalar; yönlendirme (URL) yok — sayfa yenilenince yer kayboluyor, paylaşılabilir bağlantı yok. |
| O9 | Erişilebilirlik: odak halkaları, klavye gezinmesi, ekran okuyucu etiketleri tutarsız; CLAUDE.md'deki ≥14 px / ≥44 px / 4.5:1 kuralları yeni ön yüzde uygulanmamış. |
| O10 | Yaş hesabı bazı uçlarda kayıttaki sabit "Yaş" alanından (`sp["yas"]`), ölçüm günündeki yaştan değil — CLAUDE.md 38p kuralına aykırı. |

---

## 3. Hedef mimari

```
performtest/
├── apps/
│   ├── api/          FastAPI (Python 3.12+) — performetre_api paketi
│   │                 SQLAlchemy 2 · Alembic · PostgreSQL 16 · argon2id
│   ├── web/          Next.js 16 · React 19 · Tailwind 4 · next-intl · Radix
│   └── mobile/       (Faz 7) Expo / React Native
├── packages/
│   ├── tokens/       Tasarım token'ları (renk, tipografi, boşluk) → CSS değişkeni + RN
│   ├── i18n/         7 dilin mesajları (ICU), dil meta verisi (RTL), terim sözlüğü
│   └── api-client/   Tipli API istemcisi (web: cookie+CSRF, mobil: bearer)
├── olcut/, veri/     Bilimsel motor (dokunulmaz; regresyon testleriyle korunur)
├── infra/            docker-compose, nginx/caddy
└── docs/             Yol haritası, mimari kararlar, güvenlik raporu
```

### 3.1 Kimlik doğrulama ve yetki (Faz 0'da kuruldu)

- **Sunucu tarafı oturum**: 256-bit rastgele opak token; veritabanında yalnız SHA-256 özeti. Web'de `HttpOnly; Secure; SameSite=Lax` çerez, mobilde `Authorization: Bearer`. Kayan süre (web 12 saat, mobil 7 gün hareketsizlik) + mutlak süre (30 gün; super_admin 12 saat). Çıkış = oturum satırı silinir. Parola değişince diğer bütün oturumlar kapanır.
- **CSRF**: çerezle gelen durum değiştiren her istekte çift gönderimli token (`pf_csrf` çerezi ↔ `X-CSRF-Token` başlığı), sabit zamanlı karşılaştırma. Bearer isteklerinde gerekmez.
- **Parola**: argon2id; en az 10 karakter; e-posta/ad içeremez.
- **Giriş sınırlama**: hesap başına (15 dk'da 5 hatalı → 15 dk kilit) **ve** IP başına; yanıt metni hesap varlığını sızdırmaz.
- **Yetki modeli**: `is_superadmin` (genel) + **kulüp üyeliği** (`memberships`: kullanıcı × kulüp × rol: `club_admin`, `coach`, `parent`). Kulüp kimliği istekten değil, üyelikten doğrulanır. Kapalı varsayılan: kural yoksa 403.
- **Veli ↔ sporcu**: `guardianships` tablosu (Faz 1); veli yalnız bağlı olduğu sporcuyu görür.
- **Veritabanı katmanı (Faz 1)**: iki rol — `performetre` tabloların sahibi (yalnız göç ve içe aktarma), `performetre_app` API'nin rolü (yalnız veri işlemleri; süper kullanıcı değil, `NOBYPASSRLS`). Kulüp tablolarında RLS (`ENABLE` + `FORCE`); kimlik her işlemde `set_config(..., true)` ile (`app.user_id`, `app.staff_club_ids`, `app.parent_club_ids`, `app.superadmin`). Bağlam yoksa hiçbir satır görünmez. Arşivlenmiş kulübün üyeliği rol vermez. `change_log` ve `audit_events` uygulama rolüne yalnız SELECT/INSERT. Üretimde API, rolü süper kullanıcı / RLS'i aşabilen / tablo sahibi ise başlamaz.
- **Denetim kaydı**: her giriş/çıkış, başarısız giriş, yetki reddi ve yönetim işlemi — kim, ne, hangi kulüp, IP, iz kimliği.
- **Güvenlik başlıkları**: CSP, HSTS (üretim), `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`.
- **Üretimde zorunlu yapılandırma**: gizli anahtar, veritabanı adresi ve izinli kökenler verilmezse uygulama **başlamaz** (sessizce varsayılana düşmez).

### 3.2 Çok dillilik

- Mesajlar `packages/i18n/messages/<dil>.json`, ICU biçimi (çoğul, cinsiyet). Web'de `next-intl`, mobilde aynı JSON `use-intl` ile.
- URL'de dil öneki: `/tr/...`, `/ar/...`. `<html lang dir>` dile göre; Arapçada `dir="rtl"`, yerleşim mantıksal özelliklerle (`ms-`/`me-`, `start`/`end`) — ayrı RTL CSS yok.
- Sayılar, tarihler, birimler `Intl` ile dile göre biçimlenir (ondalık virgül TR/DE/FR/ES/RU; Arapçada Latin rakam tercihi ayarlanabilir).
- Terim sözlüğü (`packages/i18n/glossary.md`): persentil, Z-skoru, norm, oturum, ölçüm… her dilde tek karşılık.
- Faz 4'te: test kataloğu (196 test adı, protokol, talimat) ve rapor metinleri veritabanında çok dilli alan; admin çeviri editörü (eksik / gözden geçirilmedi / onaylı).

---

## 4. Fazlar

> **Öncelik (Aralık 2026):** teslim 7 Ocak 2027, kapsam **web**. Sıra: Faz 4 → Faz 6 (güvenlik testleri, gerçek sunucuya kurulum, gerçek e-posta denemesi). Faz 5 teslim sonrasına kaldı. **27 Aralık 2026:** mobil uygulama, kamerayla ölçüm ve müşterinin kendi geliştirmeleri de kapsama girdi; sıra: web yayını → müşteri sürümü (6b) → Faz 7 → Faz 8. Mobilin teslim tarihi henüz belirlenmedi. Mobil aynı sunucuyu kullanır. Sunucu gereksinimleri: `docs/SUNUCU_GEREKSINIMLERI.md`.

Her faz: ayrı commit(ler), testler yeşil, bilimsel regresyon (`araclar/reg.py`) değişmez, bu belge güncellenir.

### Faz 0 — Temel ✅ (bu oturum)
- Yol haritası + denetim raporu (bu belge).
- pnpm monorepo; `packages/tokens`, `packages/i18n` (7 dil, RTL), `packages/api-client`.
- `apps/api`: yapılandırma, veritabanı modelleri (kullanıcı, kulüp, üyelik, oturum, giriş denemesi, denetim kaydı), Alembic göçü, oturum tabanlı kimlik doğrulama, CSRF, giriş sınırlama, güvenlik başlıkları, admin kullanıcı/kulüp uçları, ilk super_admin oluşturma komutu, testler.
- `apps/web`: tasarım sistemi (token'lar, temel bileşenler), dil önekli yönlendirme, RTL, açık/koyu tema, giriş sayfası, uygulama kabuğu (yan menü, üst çubuk, dil seçici, kullanıcı menüsü), pano, admin → kullanıcılar ve kulüpler.
- Çeviriler: 7 dilin tamamı (`packages/i18n/messages/*.json`) + terim sözlüğü (`packages/i18n/glossary.md`). Test: anahtar kümesi, ICU yer tutucuları, Rusça/Arapça çoğul kategorileri.
- Dağıtım: `deploy/compose.yaml` (PostgreSQL + API + web + Caddy/otomatik HTTPS), `apps/api/Dockerfile`, `apps/web/Dockerfile`; kurulum adımları aşağıda (§6).
- Faz 0 sırasında yakalanıp düzeltilenler: girişte köken denetimi yoktu (giriş CSRF'i); güvenlik sayacı kısa ömürlü kilit tablosundan sayıyordu (denetim kaydına geçti); API kilit dosyası eksikti (imaj açılışta çökerdi); telefonda tablo sayfayı yatayda taşırıyordu.
- Doğrulama: API 83 test, i18n 8 test, tokens 46 test, `next build` + standalone çalıştırma, temiz ortamda kilit dosyasıyla üretim açılışı. **Docker imajları bu oturumda derlenmedi** (ortamda Docker daemon'ı yok); derleme adımları temiz klasörde birebir taklit edildi. Caddyfile henüz `caddy validate` ile denetlenmedi.

### Faz 1 — Veri modeli ve motor köprüsü ✅
- Tablolar (göç `0002`): `athletes` (UUID, kulüp, ad, doğum tarihi, cinsiyet, boy/kilo, branş, grup, eski addaki ek sütunlar `extra`, arşiv), `guardianships` (veli ↔ sporcu, aynı kulüpte: bileşik dış anahtar), `test_sessions` (ölçüm oturumu; çalışma + ölçüm zamanı), `test_results` (ölçüm değerleri `measures` — eski sütun sırası korunsun diye JSON, JSONB değil; silme = `deleted_at`/`deleted_by`, satır hiç çıkmaz; kaynak + kaynak satırı), `studies` (tez deseni), `interest_surveys`, `change_log` (düzeltme/taşıma/silme/geri alma/içe aktarma; yalnız ekleme — tetikleyici). Kayıt sırası `clock_timestamp()` ile korunur (motor kayıt sırasına duyarlı).
- PostgreSQL **RLS** ile kulüp yalıtımı (§3.1). Testler: başka kulüp, veli (yalnız kendi çocuğu), bağlamsız bağlantı, arşiv, değişiklik kaydının değiştirilemezliği; politika bozulunca testler düşüyor (denendi).
- Göç aracı (`python -m performetre_api.cli`): `import-xlsx --path <klasör> --club <kod> [--club-name ...]` (Genel ya da `kulupler/<kod>/`; sporcular, sonuçlar — `Silindi` satırları silinmiş olarak —, ilgi anketi, `ayarlar.json` çalışmaları, değişiklik kaydı) ve `import-sqlite --path <eski.db>` (eski Flask veritabanı; kullanıcılar yalnız raporlanır, parolalar taşınmaz). Varsayılan **kuru çalıştırma** (yazar, sayar, geri alır); `--apply` yazar, `--report dosya.json`. Dolu kulübe ikinci kez yazmaz. Demo: Genel 17 sporcu / 2 oturum / 402 sonuç / 11 anket.
- Motor köprüsü (`apps/api/performetre_api/engine/`): veritabanı satırları → eski tablo biçimi (boş metin NaN, tarih gg.aa.yyyy, "Ad Soyad" anahtarı, aynı ad için " (2)"); `olcut` dosya okumadan çağrılır (`rapor_verisi(..., veri=)`, `sporcu_z_profili(..., bilgi=)` vb. — eski uygulamanın davranışı değişmedi: 233 eski test + `reg.py` çıktısı bayt bayt aynı). Motor `PERFORMETRE_ENGINE_ROOT`'tan (imajda `/app/engine`) yüklenir; Streamlit/Plotly gerekmez.
- Uçlar: `GET /api/v1/clubs/{id}/athletes` (arama, sayfalama; veli yalnız kendi çocuğunu), `GET /athletes/{id}`, `/results`, `/profile` (antrenör+; Z profili, branş eşleştirmesi, iki pencere, gelişim, grup içi konum), `POST /athletes/{id}/evaluate` (kaydetmeden türetilen değer + ölçüm yaşı + olağandışı değer uyarısı), `GET /norms/lookup`. Görülemeyen sporcu: 404 (varlığı sızmaz).
- Regresyon: 5 örnek sporcu (+24 sporculuk havuz, `araclar/reg_veri.py`) ve 17 sporculuk demo için eski yol (xlsx) == yeni yol (içe aktarma → PostgreSQL → köprü), bütün rapor alanlarında. pandas/numpy/openpyxl sürümleri eski uygulamayla aynı sabitlendi.
- Dağıtım: veritabanında üç rol (`deploy/db-init/10-roles.sh`), tek seferlik `migrate` hizmeti (sahip rol), API yalnız uygulama rolüyle; imaj depo kökünden derlenir (`olcut/` + `veri/` → `/app/engine`).
- Doğrulama: API 113 test; uçtan uca yerel deneme (boş veritabanı → rol betiği → göç → içe aktarma → API sağlık ve motor; sahip rolle üretim açılışı reddedildi). Docker imajı yine derlenmedi (daemon yok).
- Faz 3'e not: veli profil görünümü motoru sistem bağlamında çalıştırıp çıktıyı süzerek gelecek (`/profile` şimdilik yalnız personel); motor çıktısındaki Türkçe anahtar/mesajlar için çeviri sözleşmesi gerekecek.

### Faz 2 — Çekirdek iş akışları ✅
- **Sporcu yönetimi** (`/athletes`): liste (arama, arşivdekiler, sayfalama), profil + ham ölçümler, ekle/düzenle (doğum tarihi girilince yaş kilitlenir; alan hataları ve uyarılar — yaş/doğum uyuşmazlığı, boy = kilo, olağandışı boy/kilo, aynı ad — onayla kaydedilir), arşivle. Branş/düzey/antrenman seçenekleri kodla gelir, 7 dilde gösterilir; saklanan değer eski Türkçe metindir (motor onunla çalışır). Sporcu silme yok (KVKK kararıyla birlikte Faz 4).
- **Toplu içe aktarma sihirbazı** (`/athletes/import`): dosya (xlsx/CSV, ≤ 2 MB, ≤ 2000 satır, ≤ 60 sütun; sunucuda saklanmaz) → sütun eşleştirme (önerili; tek sütun "Ad soyad" ya da ayrı; tarih sırası gg.aa / aa/gg) → önizleme (hatalı satırlar otomatik atlanır, satır satır seçim, uyarılı satırlar onayla) → aktarım. Aktarım değişiklik kaydına `import` olarak yazılır.
- **Saha modu** (`/sessions`, `/sessions/draft/{id}`): eski Test Oturumu'nun dört adımı (Testler → Sporcular → Oturum bilgisi → Değerler). Test sırası oklarla; ExRx bileşen sırası uyarısı. "Sıradaki" kipi (telefonda varsayılan; test bazlı sıra, büyük alanlar, seçenekli değişkenlerde düğmeler, otomatik türetilen değerler, kronometre → değere aktar, not çipleri, Atla = gelmedi, Geri al) ve "Tablo" kipi (bilgisayarda varsayılan). Olağandışı değer **engellemez**: "Düzelt / Evet, kaydet". Ölçüm sırasında karşılaştırma yok.
- **Taslak**: her değişiklik önce bu cihaza (localStorage; ad yok, yalnız kimlik + değer), ~0,7 sn sonra sunucuya sürümle yazılır. Ağ yoksa "Çevrimdışı — bu cihazda saklanıyor", bağlantı dönünce kendiliğinden gönderilir. Aynı taslak iki cihazda değişirse 409 → kullanıcı hangisinin kalacağını seçer (sessiz üzerine yazma yok). Açılışta bu cihazda gönderilmemiş değişiklik varsa sorulur. "Denetle ve kaydet": özet + düzeltilmesi gereken hücreler (kaydı engeller) + olağandışı değerler (engellemez) + türetme notları → oturum oluşur.
- **Test kataloğu** (`/catalog`, `/catalog/test?name=`): arama, kategori, nitelik çipleri, norm rozetleri; protokol (güvenli biçimlendirici, HTML yok), uygulama adımları, kaynak, batarya künyesi, kaydedilen değişkenler; hareketli/durağan SVG (sunucuda temizlenir; "hareketi azalt" tercihinde ve durdurulunca durağan); 30 Aralık 2026'dan beri üç boyutlu sporcuyla, SVG yedek. Katalog içeriği 4d+ ile 7 dilde (kaynakça özgün dilinde).
- **Kayıt düzelt** (`/corrections`): oturum (ya da oturumsuz kayıtlar) → sporcu → kayıt; değer düzelt (yalnız girilen değişken; türetilenler motorla yeniden), başka sporcuya taşı (test yaşı ve kiloya bağlı değerler yeniden), sil / geri al (tek kayıt, sporcunun kayıtları, bütün oturum). Her işlem önizle → onayla; eşzamanlı değişiklikte `corrections.stale`. Değişiklik kaydı: zaman, işlem, sporcu + test, alan, eski → yeni, yapan, açıklama.
- Erişim: bu ekranlar antrenör, kulüp yöneticisi ve sistem yöneticisi içindir; veli menüde görmez (API zaten 403/404). Çalışma alanı seçici (üst çubuk) kulüp değiştirir; seçim bu cihazda hatırlanır.
- Çeviriler: yeni 460 anahtar (55 sporcu seçeneği dahil) 7 dilde; Rusça ve Arapça bütün çoğul kategorileriyle.
- Uçtan uca deneme (Playwright, yerel PostgreSQL + API + `next start`): sporcu ekleme, içe aktarma, telefonda saha modu (iki test × 6 sporcu, bir gelmedi, olağandışı uyarı), çevrimdışı → çevrimiçi, iki sekmede çakışma, kaydetme, kayıt düzelt (düzelt/sil/geri al/değişiklik kaydı), katalog, Arapça ve Rusça, veli/kulüp yöneticisi/sistem yöneticisi. Bu denemede bulunup düzeltilenler: telefonda ızgara kartları sayfayı yatayda taşırıyordu; telefonda sporcu listesi giriş alanını ekranın altına itiyordu (artık açılır "Ölçüm sırası"); uyarıdaki norm aralığı 4 ondalıkla yazılıyordu (eski `_sayi_kisa` gibi 1 ondalık); "son kaydedilme" göreli zamanı `now` olmadan hesaplanıyordu; alt çubuk yan menüyü örtüyordu; içe aktarma önizlemesinde hatalı satır sayısı 0 görünüyordu, tarih ham ISO idi; değişiklik kaydında sporcu/test yoktu (API'ye `athlete_name`, `test_name` eklendi) ve silme zamanı ham yazılıyordu; "eski → yeni" oku Arapçada ters gösteriyordu.
- Doğrulama: API 149 test, tokens 48, i18n 8, `tsc` + `next build` temiz. Eski `olcut/` bu fazda değişmedi.
- Faz 2'ye alınmayıp sonraya kalanlar: taslakta çalışma (tez deseni: grup + ön/ara/son) — Faz 3 ile; ilgi anketi formu — Faz 3 (branş raporu); sporcu silme / KVKK — Faz 4; SWFT özel ekranı (toplu girişte yok, eskisi gibi) — Faz 3.

### Faz 3 — Analiz ve raporlar ✅
- **Sonuçlar** (`/results`, `GET /athletes/{id}/results-overview`, personel): sporcu ve oturum seçimi adreste; dört kart (gelişim, yaşıt konumu — yalnız yaş ≥ 11 ve n ≥ 20, havuz değerleri yanıta girmez —, güçlü yönler, branş — ayırt edilemezse grup adı yok —) ve 5 sekmeli ayrıntılı analiz (norm tablosu, Z profili, bileşik puanlar, gelişim, ilgi × fiziksel). Hesap eski sayfa fonksiyonlarıyla; 17 demo + regresyon kulübünde eski sayfayla eşitlik testi.
- **Karşılaştırma** (`/comparison`, `/clubs/{id}/comparison/*`): Genel (Grup A/B, oturum süzgeci, ortak testler, karışık yaş/cinsiyette isteğe bağlı Z), Oturumlar arası (Önce/Sonra/Fark, yön simge + sözcük, değişen ≥ 6 ise Wilcoxon + r), Kulüpler arası (yalnız onaylı ve arşivde olmayan kulüpler; seçili kulüp onaysızsa kilitli; ayrı salt okunur oturumda yalnız bu kulüplere RLS kapsamı; yanıtta yalnız toplu değer, öbür kulüpler "Kulüp 1, 2…", n < 10 hücrede değer yok, en küçük/en büyük yok; denetim kaydı). Eski `sporcular_arasi` / `oturumlar_arasi` sporcu tablosunu dosyadan okuduğu için köprüde tablo parametreli yazıldı (eşitlik testli; yama yok). Excel/CSV: Türkçede eski çıktıyla bayt bayt aynı, öbür dillerde başlık ve sözcükler çevrili.
- **Raporlar** (`/reports`): veli raporu (Branş Keşif) **7 dilde** (ICU MessageFormat yorumlayıcısı, CLDR çoğulları; Arapçada sağdan sola; Türkçe çıktı eski raporla bayt bayt aynı, marka satırı hariç), antrenör ve kulüp raporu (eski motorun aynısı, şimdilik Türkçe; başlıktaki "Ölçüt" kimliği Performetre ile değiştirilir). Önizleme betiksiz, yalıtılmış iframe'de (`sandbox`, `srcdoc`; yanıtta ayrıca sandbox'lı CSP). **Sunucuda PDF** (Chromium başsız, A4; belgede ağ ve betik kapalı, eşzamanlılık ve süre sınırı; yazdırıcı yoksa/meşgulse 503 `pdf.unavailable` / `pdf.busy`, ekranda anlaşılır ileti).
- **Veli görünümü**: veli menüde Genel bakış, Test kataloğu ve Raporlar'ı görür; Raporlar'da yalnız bağlı olduğu sporcunun veli raporu, arayüz dilinde (değiştirilebilir). Yaşıt konumu için hesap yalnız o istek için kulüp kapsamlı ayrı oturumda yapılır; rapora başka çocuğun adı ya da değeri girmez.
- **Grafikler**: HTML/SVG, değer yazılı; renk tek başına anlam taşımaz (simge + sözcük, kesikli/noktalı çizgi, desenli şerit); ekran okuyucu tablosu; sayı ekseni her dilde soldan sağa; açık/koyu temada aynı anlam.
- Doğrulama: API 190 test (Faz 3'te +41), tokens 48, api-client 6, i18n 15, `tsc` temiz; uçtan uca (Playwright): tr/ar/ru/de, 1366 ve 390 px, personel ve veli; yatay taşma yok, konsol hatası yok, PDF ve Excel indirme. Eski `olcut/` bu fazda değişmedi.
- Faz 3'e alınıp sonraya kalanlar (4f'de tamamlandı): taslakta çalışma (tez deseni: grup + ön/ara/son), ilgi anketi formu (şimdilik içe aktarma ile gelir), SWFT özel ekranı, antrenör ve kulüp raporunun çevirisi. Öneri: Faz 4'ün başında, katalog/içerik editörüyle birlikte.

### Faz 4 — Admin: tam yönetim ✅ (4a–4f ve katalog çevirisi)

**4a ✅ Hesaplar ve erişim**
- **İki adımlı doğrulama** (TOTP): `security/totp.py`, `mfa.py`; anahtar AES-GCM ile şifreli, her kod bir kez geçer, 10 tek kullanımlık kurtarma kodu (yalnız özet). Yanlış kod hesap/IP kilidine sayılır. Sistem yöneticisinde zorunlu: kurmadan bütün uçlar 403 (`auth.mfa_setup_required`), web `/two-factor`; üretimde kapatılamaz (`PERFORMETRE_SUPERADMIN_MFA_REQUIRED`). Öbür roller isteğe bağlı (Hesap ayarları). Telefon + kod kaybı: başka sistem yöneticisi sıfırlar; tek yönetici ise sunucuda `cli reset-mfa --email …`.
- **Davet bağlantısı** (`routers/team.py`, web `/invite#<token>`): 7 gün, tek kullanımlık, yalnız özeti saklanır; token adresin `#` bölümünde (sunucu günlüğüne düşmez). Davetli kendi parolasını belirler; hesabı varsa oturum açıp kabul eder. E-posta gönderimi yok (SMTP 4e'de): bağlantıyı davet eden iletir.
- **Ekip ve veliler** (`/team`; kulüp yöneticisi ve sistem yöneticisi): rol, veli ↔ sporcu bağı (önceden arayüzü yoktu), kulüpten çıkarma. Rol/üyelik bitince sporcu bağları ve kişinin verdiği bekleyen davetler düşer. Hesabın kendisi (parola, pasifleştirme) sistem yöneticisindedir.

**4b ✅ KVKK, sporcu birleştirme/taşıma, denetim kaydı dışa aktarma** (`privacy_service.py`, `routers/privacy.py`, göç 0005; web `privacy/`)
- **Karar (Ertuğrul): silme talebinde ölçümler kimliksiz kalır.** Silinen: ad, doğum tarihi, grup, notlar, tanınmayan sütunlar, veli bağları, değişiklik kaydı ve çalışma tasarımındaki ad. Kalan: ölçümler, anket yanıtları, yaş (yıl), cinsiyet, boy/kilo, branş; küçük grupta kişi yine tahmin edilebilir (ekranda yazar). Geri alınamaz; ad elle yazılarak onaylanır. Test yaşı boş ölçümlere önce o günkü tam yaş yazılır. Bilinen etki: TSYT testlerinde doğum çeyreği artık bilinmediğinden dört çeyreğin ortalaması kullanılır (motorun kendi kuralı ve notu).
- **Hesap silme** (sistem yöneticisi): kullanıcı satırı takma adla kalır; e-posta, ad, üyelik, bağ, oturum, giriş denemesi silinir; denetim kaydındaki e-posta/IP temizlenir. `change_log` ve `audit_events` yalnız eklenir kalır: tek istisna, kişinin anonimleştirildiğini kendisi denetleyen iki veritabanı işlevi (`privacy_scrub_*`).
- **Kişisel veri dökümü**: zip (JSON + Excel; Excel başlıkları Türkçe). **Saklama süresi**: kulüp yöneticisi yıl seçer, süresi dolanlar listelenir; kendiliğinden silinmez.
- **Birleştirme** (aynı kişinin iki kaydı): ölçümler "başka sporcuya taşı" kuralıyla geçer, boş profil alanları tamamlanır; cinsiyet farklıysa olmaz, doğum tarihi farklıysa ayrı onay. **Kulübe taşıma** yalnız sistem yöneticisi; veli bağları düşer, aynı ad ve tarihli oturum varsa ona bağlanır.
- Gönderilmemiş oturumdaki sporcuda bu işlemler kapalıdır (409).
- Kapsam dışı: **yedeklerde** silinen kişi yedek ömrü boyunca durur (4e/Faz 6'da yedek saklama süresi); oturumdaki "uygulayıcı" adı serbest metindir, hesap silinince temizlenmez.

**4c ✅ Katalog ve norm editörü, sürüm geçmişi** (`catalog_service.py`, `engine/overlay.py`, `routers/catalog_admin.py`, göç 0006; web `admin/catalog/`)
- **Taslak → yayın → sürüm**: sistem yöneticisinin değişiklikleri tek taslakta birikir, kimseyi etkilemez; yayınlanınca numaralı, değiştirilemez bir sürüm olur (`catalog_releases`, veritabanı tetikleyicisi) ve bütün kulüplerde geçerlidir. Geri dönüş = eski sürümü taslağa alıp yeniden yayınlamak; geçmiş silinmez. İki yönetici çakışırsa 409.
- **Yerleşik içerik değişmez**: sürüm yalnız farkları taşır; `overlay.build` yerleşik + fark → içerik, motora yerinde uygulanır (hesap sürerken değil). Her işçi süreci son sürüme kendisi bakar.
- **Testler**: ekleme (batarya, protokol, kaynak, değişken, yön, nitelik), yerleşik testte metin/nitelik değiştirme ve değişken ekleme, kullanıma kapatma (yeni oturumda seçilemez; eski ölçüm, rapor ve yarım kalan oturum etkilenmez). Ölçümü ya da açık taslağı olan test/değişken kaldırılamaz; geri dönüşte de korunur.
- **Yaş normları**: künye, yön, birim, örneklem; tablo CSV/Excel ile yüklenir, değişen hücreler eski değerle gösterilir, kaç ölçümün etkileneceği yazar. Denetim: kaynak zorunlu, iki cinsiyet, artan yüzdelikler, bilinen yüzdelik kümesi. Norm kaldırılabilir.
- **Rapor sürümü**: üç raporun da altında "Norm ve katalog sürümü: 38t.3" (motor paketi . sürüm); PDF indirmesi denetim kaydına sürümle yazılır (`report.pdf`, ad yok). HTML görüntüleme denetim kaydına yazılmaz.
- `olcut/norm.py` `degisken_yonu`: teste özgü yön anahtarı ("Test › Değişken"); varsayılan davranış aynı (eski testler + `reg.py` ile denetlendi).
- Kapsam dışı (açık): yetişkin sınıflandırma normları (`NORMATIF`) ve HFZ eşikleri ekrandan düzenlenmez; 14 TSYT normunun üç aylık tabloları salt okunur (künyesi değişir); eklenen testin görseli ve kendine özgü türetilmiş değeri yoktur (yalnız "en iyi deneme" kuralı işler); norm değişince eski raporlar yeniden üretilirse yeni sürümle hesaplanır (saklanan PDF değişmez); katalog içeriği tek dildedir (açık karar).
- Doğrulama: API 343 test (+92, 64'ü yetki matrisi), eski 233 test ve `reg.py` aynı; uçtan uca 7 dil, 1366 ve 390 px, iki işçi süreciyle.

**4d ✅ Metin ve çeviri editörü** (`text_service.py`, `routers/texts.py`, göç 0007; web `admin/texts/`, `src/i18n/overrides.ts`)
- **Yerleşik metin depoda kalır** (`packages/i18n/{messages,reports}/<dil>.json`); yöneticinin düzeltmesi veritabanındadır (`text_overrides`), kaydedince hemen yayındadır, her metin yerleşik hâline döndürülebilir. Geçmiş yalnız eklenir (`text_revisions`).
- **Durum**: eksik · gözden geçirilmedi · yeniden bakılmalı (gözden geçirildikten sonra Türkçesi ya da çevirisi değişti) · gözden geçirildi. 6 dilin mevcut çevirileri "gözden geçirilmedi" ile başlar; tek tek ya da sayfa sayfa onaylanır.
- **Denetim** (kayıtta, içe aktarmada ve okurken): ICU söz dizimi, yer tutucular, çoğul biçimler (ru, ar), biçim işaretleri, başka HTML yok, Excel sayfa/sütun adı kuralları. Uygulama güncellenince uymayan düzeltme gösterilmez, yerleşik metin kullanılır (editörde yazar).
- **Dosya**: XLIFF 1.2 ve JSON; içe aktarma önce önizlenir, sorunlu satırlar alınmaz. Türkçe kaynak yalnız JSON.
- API yanıt vermezse web son bilinen düzeltmeyi, o da yoksa yerleşik metni kullanır (en çok 1,5 sn bekler).
- Kapsam dışı (açık): antrenör ve kulüp raporu Türkçedir, buradan çevrilmez (katalog: aşağıda); makine çevirisi hizmeti bağlı değildir. Bilinen (4e'de giderildi): API tamamen kapalıyken giriş sayfası 500 verirdi (oturum denetimi) — 4e sağlık işinde.
- Doğrulama: API 423 test (+80); uçtan uca giriş ekranı, menü, veli raporu (iki işçi süreci), çakışma, XLIFF gidiş-dönüş, 7 dil, 390 px.

**4d+ ✅ Katalog çevirisi** (`engine/catalog_text.py`, göç 0008, `packages/i18n/catalog/<dil>.json`; web `work/catalog-text.ts`)
- 2417 metin × 6 dil: test ve değişken adları, kategori/batarya, protokol, saha adımları, görsellerin üstündeki yazılar, batarya künyesi. Çeviriler otomatik hazırlandı, hepsi "gözden geçirilmedi" ile başlar; **alan uzmanı bakmalı** (metin editöründe "Test kataloğu" alanı; XLIFF/JSON ile de).
- **Türkçe ad kimliktir**: kayıt, istek ve karşılaştırma hep Türkçe adla; çeviri yalnız gösterirken ve dosyaya yazarken. Anahtar Türkçe metnin özetidir: katalog editöründe değişen satırın eski çevirisi gösterilmez, satır "eksik" olur ve Türkçesi görünür.
- Katalog, sonuçlar, karşılaştırma (Excel/CSV dahil), kayıt düzelt, oturum/saha modu, sporcu profili ve veli raporu; arama kullanıcının dilinde ve Türkçe. Birimler de çevrilir ("sn" → "s").
- Türkçe kalan: kaynakça (özgün dil), antrenör ve kulüp raporu, motorun açıklama notları (norm notu, sınır notu, hesap uyarısı), katalog editörü.
- Düzeltilen 4d hatası: XLIFF indirildikten sonra test görselleri süreç yeniden başlayana kadar bozuluyordu (süreç geneli XML ad alanı).
- Doğrulama: API 462 test (+39); 6 dilde ekranlarda Türkçe ad taraması, 147 görselde taşma/üst üste binme ölçümü (7 dil), Arapça RTL, 390 px.

**Kalan**
**4e — Sistem (✅)** — göç `0009`; web *Yönetim → Sistem* (`/admin/system`), yalnız sistem yöneticisi:
- **Sağlık**: veritabanı, şema sürümü, yedekleme, yedek alanı, e-posta, PDF, katalog sürümü, oturum/hatalı giriş sayıları; dakikada bir yenilenir.
- **Yedekler**: ayrı `backup` hizmeti (`deploy/backup/worker.sh`, yalnız okuyan `performetre_backup` rolü) her gün ve istenince `pg_dump` alır, dosyayı denetler, SHA-256 yazar, süresi dolanı siler (son geçerli yedek her zaman kalır). İndirme parola (varsa iki adımlı kod) ister ve denetim kaydına yazılır. Geri yükleme arayüzde bilerek yok: `restore.sh` (§6).
- **E-posta (SMTP)**: yalnız TLS/STARTTLS; parola AES-256-GCM ile şifreli, bir daha gösterilmez, sunucu değişince yeniden istenir. Davetler davetlinin dilinde gönderilir; gönderilemezse bağlantı elle iletilir. Deneme yalnız yöneticinin kendi adresine.
- **Marka**: kurum adı, logo (PNG/JPEG), kontrastı testli beş vurgu rengi (`packages/tokens` `accents`); giriş, menü, rapor ve e-postada.
- **Özellikler**: veli rapor erişimi, kulüpler arası karşılaştırma, dosyadan aktarma, sunucuda PDF — kapatma API'de uygulanır, arayüz de gizler.
- **Bu kullanıcı gibi gör**: gerekçe zorunlu, en çok 30 dakika, **salt okunur** (veritabanı işlemi `READ ONLY`); her sayfada şerit; denetim kaydında gerçek yönetici. Sistem yöneticisi ve pasif hesap hedef olamaz; hesap ayarları açılmaz.
- API kapalıyken giriş ve uygulama 500 yerine "Sunucuya şu an ulaşılamıyor" gösterir.
- Kapsam dışı (açık): "parolamı unuttum" e-postası (artık mümkün); yedeğin sunucu dışına otomatik kopyası ve dosya şifrelemesi; gerçek Docker yığınında tatbikat (Faz 6).

**4f ✅ Faz 3'ten kalanlar**
- **Çalışmalar (tez deseni)**: *Ölçüm oturumları* sayfasında kart, `/sessions/studies/new` ve `/[id]` düzenleyici; `studies_service.py`, `routers/studies.py`. Her ölçüm zamanı "çalışma · zaman" oturumu olur; ölçüm karttan başlar (testler ve atanmış sporcular hazır). Aynı zaman ikinci kez ölçülürse (gelmeyenler) kayıtlar aynı oturuma eklenir, daha önce ölçülmüş sporcu × test sayısı onayda söylenir. Ad değişince oturum adları da değişir; ölçümü ya da taslağı olan zaman çıkarılamaz; çalışma silinince ölçümler kalır. Dosyadan gelen eski biçim okunur, ilk düzenlemede yeni biçime geçer.
- **İlgi anketi**: sporcu profilinde kart, `/athletes/[id]/interest` formu; `routers/interest.py`. 24 madde ve 4 tercih eski formun sırasıyla, 7 dilde; yanıt eski dosya biçiminde saklanır (raporlar aynen okur). Eski formdan farkı: hazır işaretli yanıt yok, hepsi yanıtlanmalı ("kalanları bilmiyorum yap" düğmesi var).
- **SWFT**: saha modunda özel panel (atış sayaçları, 30/20 sn ve 1. dakika zamanlayıcısı, kiloya göre manken önerisi). `engine/derive.py`: girdisi eksik indeks hesaplanmaz.
- **Antrenör ve kulüp raporu 7 dilde** (`reports/coach.py`, `club.py`); Türkçe çıktı eski raporla bayt bayt aynı (testli).
- **Karar bekliyor (Ertuğrul)**: SWFT indeksi katalogda ve motorda ×100 ile hesaplanıyor (ör. 2200), norm sınırları ise 8–14 ölçeğinde (`veri/normlar_kategorik.py`); bu yüzden SWFT indeksi hiçbir norm sınıfına düşmüyor ("Bilinmiyor"). Formül ya da norm, kaynağa bakılarak düzeltilmeli; motor değiştirilmedi.

Kapsamın tamamı:
- Kullanıcı/kulüp/sporcu: davet bağlantısı (e-posta), rol atama, askıya alma, oturumları kapatma, kulüp arşivleme, sporcu taşıma/birleştirme.
- **Test kataloğu ve norm editörü**: test ekle/düzenle/kapat, değişkenler, birim, yön (yüksek iyi/düşük iyi), protokol; norm tablosu yükleme (CSV) + önizleme + **sürüm geçmişi** (hangi rapor hangi norm sürümüyle üretildi kaydedilir); kaynakça.
- **İçerik ve çeviri editörü**: bütün arayüz/rapor metinleri 7 dilde, durum (eksik / makine / gözden geçirildi), toplu dışa/içe aktarma (XLIFF/JSON).
- **Sistem**: denetim kaydı (filtre, dışa aktarma), yedekleme/geri yükleme, KVKK talepleri (kişisel veri dışa aktarma, silme/anonimleştirme, saklama süresi politikası), marka (logo, renk vurgusu, kurum adı), SMTP, özellik bayrakları, sistem sağlığı.
- **Denetimli kimliğe bürünme** ("bu kullanıcı gibi gör"): süreli, gerekçe zorunlu, her işlem gerçek admin adıyla kaydedilir, ekranda sürekli şerit.
- super_admin için **iki adımlı doğrulama (TOTP) zorunlu**.

### Faz 5 — Kullanıcıyı kolaylaştıran yenilikler
- **Komut paleti (Ctrl/⌘ K)**: sporcu, test, sayfa, işlem arama; klavye kısayolları.
- **QR sporcu kartı**: sahada kartı okut → sporcu seçilir; yanlış sporcuya ölçüm girme hatasını azaltır.
- **Veli portalı**: davet bağlantısıyla giriş, yalnız kendi çocuğu, kendi dilinde rapor; süreli/imzalı rapor paylaşım bağlantısı.
- **Akıllı hatırlatmalar**: çalışmada sıradaki ölçüm zamanı, uzun süredir ölçülmeyen sporcular, onay bekleyen aykırı değerler.
- **PWA / çevrimdışı saha**: internet kesilince ölçüm cihazda kuyruğa alınır, bağlantı gelince çakışma denetimli senkron.
- Kişisel tercih: dil, tema, birim sistemi (metrik/imperial), sayı biçimi.

### Faz 6 — Güvenlik, kalite, yayın
- **Güvenlik testleri**: OWASP ASVS 4.0 Düzey 2 kontrol listesi; otomatik testler (yetki matrisi × uç nokta, IDOR, CSRF, oturum sabitleme, kaba kuvvet, XSS/SVG enjeksiyonu, toplu atama, dosya yükleme); OWASP ZAP taraması; bağımlılık taraması (`pip-audit`, `pnpm audit`); gizli anahtar taraması; konteyner taraması.
- Yük testi (saha oturumu eşzamanlı 50 antrenör), Lighthouse ≥ 95 erişilebilirlik, WCAG 2.2 AA denetimi, Arapça RTL görsel denetimi.
- Yedekten geri yükleme tatbikatı, kurulum ve işletim belgesi, sürüm notları.
- **Durum (23 Aralık 2026): sunucusuz yapılabilen bölüm tamam** (586 API testi). Bulgular, düzeltmeler ve kabul edilen riskler `docs/GUVENLIK.md`; kurulum ve işletim `docs/KURULUM_VE_ISLETIM.md`; sürüm notları `docs/SURUM_NOTLARI.md`; yük testi `araclar/yuk_testi.py`.
- **Kalan (sunucu, alan adı ve SMTP bilgisi gelince)**: gerçek kurulum + Caddy/HTTPS denetimi, gerçek e-posta denemesi, ZAP ve imaj taraması, kapı taraması. Karar bekleyen: SWFT indeksinin ölçeği (4f).

**Demo ve tanıtım ✅ (Aralık 2026):** müşteri demosu yayında (`docs/DEMO.md`). Oturumsuz ziyaretçi ana adreste tanıtım sayfasını görür (`/welcome`, 7 dil): yaşa göre değişen örnek ölçüm (yayımlanmış normla), üç kullanıcının ekranları, dört adım, kurallar.

### Faz 6b — Müşterinin geliştirdiği eski sürüm (dosyalar bekleniyor)
Müşteri eski sürümü yapay zekâ yardımıyla geliştirmiş: yeni metrikler, SVG değişiklikleri. Dosyalar olduğu gibi üzerine kopyalanmaz.
1. Hangi sürümden ayrıldığı bulunur, o sürümle fark çıkarılır; fark listesi (metrik / norm / görsel / kod) onaya sunulur.
2. Yeni metrik: birim, geçerli aralık, protokol ve **yayımlanmış kaynak** denetlenir; kaynağı doğrulanamayan norm alınmaz, metrik normsuz girer.
3. SVG: güvenlik süzgeci (betik, dış bağlantı), açık/koyu tema, telefon genişliği.
4. 7 dil (`cli catalog-texts`), `reg.py` ve motor köprüsü testleri: var olan sonuçlar değişmemeli, değişen her değer açıklanır.

### Faz 7 — Mobil (React Native / Expo)
> **Durum (28 Aralık 2026):** Android deneme sürümü hazır (`apps/mobile`, `docs/MOBIL.md`). Kalan: gerçek telefonda deneme, mağaza hesapları ve imza anahtarı, iOS derlemesi.

- Tek kod tabanı Android ve iOS'u birlikte üretir. İlk yayın Android; iOS aynı koddan, Apple hesabı ve gerçek cihaz denemesi hazır olunca.
- `apps/mobile`: saha modu öncelikli; `packages/i18n`, `packages/tokens`, `packages/api-client` aynen kullanılır; bearer oturum, güvenli depolama (Keychain/Keystore), çevrimdışı kuyruk.
- Dışarıdan gereken: müşteri adına Google Play (tercihen kurum) ve Apple Developer hesabı, gizlilik politikası adresi, deneme telefonları.

### Faz 8 — Kamerayla ölçüm (1. dalga yapıldı, 30 Aralık 2026: DENEME AŞAMASINDA, doğrulama çalışması yapılmadı)
- **Yapılan:** tekrar sayımı (şınav, mekik, barfiks; canlı kamera) ve uçuş süresinden dikey sıçrama (CMJ/SJ/TSYT; ağır çekim video). Web ve mobil aynı ekranı kullanır. Hangi testte açık olduğu: `packages/field/src/camera/tests.ts`.
- **Sıçrama neden canlı kamerayla değil:** olağan 30 kare/sn'de bir karelik kayma 0,5 sn uçuşta ±4 cm'dir; 240 kare/sn'de ±0,5 cm. 50 kare/sn altı reddedilir, 100 altı uyarılır.
- **Denenen:** uçuş süresi bilinen yapay videolar (60/120/240 kare/sn, 8 kat ağır çekim): kendiliğinden bulunan sonuç gerçek değerden en çok 1 cm saptı. Tekrar: üç gerçek video elle sayımla aynı (şınav 4, mekik 3, barfiks 21); aynı videolar canlı kamera yerine oynatılarak ekranda da denendi. Bunlar çalışırlık denemesidir, geçerlik kanıtı DEĞİLDİR.
- **Kalan:** gerçek telefonda gerçek sıçrama; sıçrama matı/kuvvet platformu ve elle sayımla karşılaştırma (ICC, Bland–Altman), kabul sınırı Ertuğrul'dan. Bitene kadar ekranda "Deneme aşamasında" yazısı kalır.
- Görüntü **telefonda işlenir**, sunucuya yalnız sayı gider; video varsayılan olarak saklanmaz (çocuk verisi, KVKK açık rıza metni gerekir).
- Kamera değeri öneridir: antrenör görür, onaylar ya da düzeltir. Kayıtta ölçüm yöntemi (elle / kamera) ve uygulama sürümü tutulur.
- **Yöntem uyumu**: uçuş süresinden bulunan sıçrama yüksekliği, uzanma farkıyla (Sargent) ölçülenle aynı şey değildir; norm yalnız aynı yöntemle üretilmişse uygulanır. TSYT dikey sıçraması sıçrama matıyla ölçüldüğü için uyumludur; Sargent, su içi ve düşerek sıçramada kamera kapalıdır.
- 1. dalga: uçuş süresinden dikey sıçrama (CMJ/SJ; yüksek kare hızı), tekrar sayımı (şınav, mekik). 2. dalga: eklem açısı, sprint süresi, işaretli zeminde durarak uzun atlama. Kapsam dışı: kuvvet, tork, güç, VO2max, laktat, vücut kompozisyonu.
- Her ölçüm yayına girmeden önce altın standartla (kuvvet platformu / fotosel / elle sayım) karşılaştırılır; ICC ve Bland–Altman sonucu yazılır. Kabul sınırını Ertuğrul belirler.

### Öneri havuzu — rakiplerden ayrışma (28 Aralık 2026, KARAR BEKLİYOR)
Kodda arandı; aşağıdakilerin hiçbiri şu an yok. Seçilmeden yapılmaz. Bilimsel olanlarda formül, kaynak ve eşik Ertuğrul'un kararıdır.

| # | Özellik | Neden ayırır | Dayandığı / gereken |
|---|---|---|---|
| 1 | **Gerçek gelişim mi?** Değişim ölçüm hatasından büyük mü, küçük mü | Çoğu araç yalnız farkı gösterir | Test başına yayımlanmış ölçüm hatası; kaynağı olmayan testte gösterilmez |
| 2 | **Büyüme evresi** (en hızlı uzama dönemine göre konum) | Erken gelişen çocuğu "yetenekli", geç gelişeni "zayıf" sanma hatasını azaltır | Boy, oturma yüksekliği ve ağırlık katalogda var. Tahmin denklemleri erken/geç gelişenlerde yanılır: kesin yaş değil, hata payıyla aralık |
| 3 | **Gelişim eğrisi (yapıldı, 29 Aralık 2026)**: bütün ölçümler yaş normu bandının üstünde, zamana yayılmış | Tanıtım sayfasındaki grafiğin gerçek veriyle çalışanı; ekranda, raporda ve velide | Var olan normlar; normlu testlerde |
| 4 | **İstasyon düzeni**: birkaç antrenör aynı oturuma aynı anda girer, sporcu QR koduyla bulunur | Kalabalık test gününü kısaltır | Taslak bugün tek yazarlı; istasyon başına birleştirme gerekir |
| 5 | **Kamerayla ölçüm** | 1. dalga yapıldı, doğrulama bekliyor | Faz 8 |
| 6 | **Hedef ve sonraki ölçüm**: sporcuya hedef, kulübe yeniden ölçüm zamanı hatırlatması | Kulübü uygulamaya geri getirir | E-posta (SMTP) ya da telefon bildirimi |

Görsel iyileştirme: sonuç ekranında gelişim eğrisini öne almak, oturum bitince özet ekranı, veli için telefonda zaman çizgisi, sunum kipi (toplantıda büyük ekran).

---

## 5. Eski kodun akıbeti

| Klasör | Durum | Ne zaman kalkar |
|---|---|---|
| `uygulama.py`, Streamlit sayfaları (`olcut/sayfalar`, `olcut/bilesenler.py`) | Referans; çalışmaya devam eder | Faz 3 sonunda (eşdeğerlik denetimi) |
| `olcut/` çekirdek, `veri/` | **Korunur** — yeni API'nin bilimsel motoru | — |
| `api/` (Flask) | Güvensiz; yeni sistemde kullanılmaz | Faz 2 tamam; kaldırma, eski yayının durumu netleşince (kullanıcı kararı) |
| `frontend/` (Next.js 14) | Yerini `apps/web` aldı | Faz 2 tamam; `api/` ile birlikte |
| `mobile/` iskelet | Yerini `apps/mobile` alır | Faz 7 |

> **Not:** Eski Flask API canlıda (Railway/Render) çalışıyorsa K1–K5 bulguları **şu an** istismar edilebilir. Yeni sistem yayına girene kadar eski yayının kapatılması ya da erişimin ağ düzeyinde kısıtlanması önerilir.

---

## 6. Kurulum (Docker)

Sunucuda Docker Engine + Compose eklentisi ve alan adının bu sunucuya yönlenmiş DNS kaydı gerekir.

```bash
cd deploy
cp .env.example .env          # PERFORMETRE_DOMAIN, ACME_EMAIL, gizli anahtar ve üç veritabanı parolası
docker compose up -d --build  # db → migrate (göçler, bir kez) → api → web → caddy
docker compose run --rm api python -m performetre_api.cli create-superadmin --email admin@kurum.org --name "Ad Soyad"
```

İlk girişte sistem yöneticisi iki adımlı doğrulamayı kurar (telefonda bir doğrulama uygulaması gerekir) ve kurtarma kodlarını saklar.

- Veritabanı rolleri: `postgres` (yalnız ilk kurulum), `performetre` (tablo sahibi; göç ve içe aktarma), `performetre_app` (API). Roller boş veri hacminin ilk açılışında `db-init/10-roles.sh` ile kurulur. API kapsayıcısında sahip rolün parolası yoktur.
- Eski veriyi aktarma (sahip rolle; önce kuru çalıştırma, raporu okuyun, sonra `--apply`). Dosyaları kapsayıcıya bağlayın:
  `docker compose run --rm -v /yol/Olcut:/veri:ro -e PERFORMETRE_MIGRATION_DATABASE_URL=postgresql+psycopg://performetre:<parola>@db:5432/performetre api python -m performetre_api.cli import-xlsx --path /veri --club <kod> --club-name "<Kulüp adı>"`
  Kulüp klasörleri için `--path /veri/kulupler/<kod>`; eski SQLite için `import-sqlite --path /veri/eski.db`.
- **Faz 0 kurulumundan yükseltme**: Faz 0'da veritabanı tek roldü (`performetre`, süper kullanıcı). Yeni düzen için veri hacmini sıfırdan kurun (Faz 0'da gerçek veri yoktu): `docker compose down -v` → `.env`'e iki yeni parola → `up -d --build`.
- Geliştirme ortamında (yerel PostgreSQL) uygulama rolü bir kez elle kurulur: `apps/api/.env.example` içindeki komutlar.

- Dışarıya yalnız Caddy açılır (80/443); Let's Encrypt sertifikasını kendisi alır. API ve web iç ağdadır; veritabanı ağı (`backend`) internete kapalıdır.
- Sırlar `.env` dosyasında verilmezse yığın **başlamaz** (eski sistemdeki gömülü varsayılan parolalar bilinçli olarak yok). API de üretimde zayıf anahtar, `*` köken ya da güvensiz çerezle açılmayı reddeder.
- API kilit dosyası (`apps/api/requirements.lock.txt`) yenilenirken temiz bir sanal ortamda `pip install apps/api` → `pip freeze --exclude performetre-api`; sonra `pip install --no-deps -r ...` + `pip check` ile denetleyin.
- **Yedek**: `backup` hizmeti yığınla birlikte başlar; durum ve takvim *Sistem → Yedekler*'de. Dosyalar `backups` hacmindedir ve şifresizdir: düzenli olarak sunucu dışına, şifreli bir yere kopyalayın. `.env`'i (özellikle `PERFORMETRE_SECRET_KEY`) ayrıca saklayın; o olmadan iki adımlı doğrulama ve SMTP parolası çözülemez.
- **Geri yükleme** (önce denetler ve yan veritabanına yükler; `--swap` ile yerine koyar, eski veritabanı `performetre_eski_<zaman>` adıyla durur):
  ```bash
  docker compose stop web api backup
  docker compose run --rm restore                      # yedekleri listeler
  docker compose run --rm restore <dosya adı>          # dener, canlıya dokunmaz
  docker compose run --rm restore <dosya adı> --swap
  docker compose up -d
  ```
  Betik, yedekten sonra kişisel verisi silinmiş kişileri "DİKKAT" ile listeler: bunları yeniden silin. Docker yığınında denendi (Faz 6); üç ayda bir yineleyin.
- **4e'den önceki kurulumu yükseltme**: `.env`'e `PERFORMETRE_DB_BACKUP_PASSWORD` ekleyin → `docker compose up -d db` → `docker compose exec db sh /docker-entrypoint-initdb.d/10-roles.sh` → `docker compose up -d --build`.
- **E-posta**: *Sistem → E-posta*'ya sağlayıcınızın SMTP bilgilerini girin, kaydedin, "Deneme gönder". Gönderen alan adının SPF/DKIM kaydı yoksa davetler istenmeyen klasörüne düşebilir.
