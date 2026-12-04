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

- **Sunucu tarafı oturum**: 256-bit rastgele opak token; veritabanında yalnız SHA-256 özeti. Web'de `HttpOnly; Secure; SameSite=Lax` çerez, mobilde `Authorization: Bearer`. Kayan süre (12 saat hareketsizlik) + mutlak süre (30 gün; super_admin 12 saat). Çıkış = oturum satırı silinir. Parola değişince diğer bütün oturumlar kapanır.
- **CSRF**: çerezle gelen durum değiştiren her istekte çift gönderimli token (`pf_csrf` çerezi ↔ `X-CSRF-Token` başlığı), sabit zamanlı karşılaştırma. Bearer isteklerinde gerekmez.
- **Parola**: argon2id; en az 10 karakter; e-posta/ad içeremez.
- **Giriş sınırlama**: hesap başına (15 dk'da 5 hatalı → 15 dk kilit) **ve** IP başına; yanıt metni hesap varlığını sızdırmaz.
- **Yetki modeli**: `is_superadmin` (genel) + **kulüp üyeliği** (`memberships`: kullanıcı × kulüp × rol: `club_admin`, `coach`, `parent`). Kulüp kimliği istekten değil, üyelikten doğrulanır. Kapalı varsayılan: kural yoksa 403.
- **Veli ↔ sporcu**: `guardianships` tablosu (Faz 1); veli yalnız bağlı olduğu sporcuyu görür.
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

### Faz 1 — Veri modeli ve motor köprüsü
- Tablolar: `athletes` (UUID, kulüp, ad, doğum tarihi, cinsiyet, el/ayak tercihi, grup), `guardianships`, `sessions` (ölçüm oturumu), `measurements` (sayısal sütunlar + birim; silme = `deleted_at`), `studies` (tez deseni), `interest_surveys`, `change_log`.
- PostgreSQL **Row Level Security** ile kulüp yalıtımı (uygulama katmanı hatasında bile veri sızmaz).
- Göç aracı: `kulupler/<kod>/*.xlsx` ve eski SQLite → PostgreSQL (kuru çalıştırma + rapor).
- Motor köprüsü: `olcut` fonksiyonlarını saf girdi/çıktıyla saran servis; norm, Z, persentil, türetilen değerler, aykırı uyarı, branş eşleştirme uçları.
- Regresyon: 5 örnek sporcuda eski ve yeni yolun çıktıları birebir aynı.

### Faz 2 — Çekirdek iş akışları
- Sporcu yönetimi (liste, filtre, profil, toplu Excel içe aktarma sihirbazı: sütun eşleme → önizleme → doğrulama → aktarım).
- **Saha modu** Test Oturumu: Testler → Sporcular → Oturum → Değerler; "Sıradaki" kipi, büyük dokunma hedefleri, kronometre, otomatik taslak (sunucu + çevrimdışı yedek), aykırı değerde uyarı (engel değil), ölçüm sırasında karşılaştırma yok.
- Test kataloğu: arama, nitelik süzgeci, görsel sahneler (SVG güvenli biçimde, temizlenerek), protokol.
- Kayıt düzelt: değer düzelt, sporcuya taşı, sil/geri al, değişiklik kaydı.

### Faz 3 — Analiz ve raporlar
- Sonuçlar: dört kart (gelişim, yaşıt konumu, güçlü yönler, branş), ayrıntılı analiz sekmeleri.
- Karşılaştırma: Genel, Oturumlar arası (Wilcoxon), Kulüpler arası (onay + n ≥ 10 kuralları).
- Raporlar: veli (Branş Keşif), antrenör, kulüp — **velinin dilinde**; sunucu tarafında PDF (Chromium başsız), A4.
- Grafikler: erişilebilir (simge + sözcük, desen), açık/koyu temada aynı anlam.

### Faz 4 — Admin: tam yönetim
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

### Faz 7 — Mobil (React Native / Expo)
- `apps/mobile`: saha modu öncelikli; `packages/i18n`, `packages/tokens`, `packages/api-client` aynen kullanılır; bearer oturum, güvenli depolama (Keychain/Keystore), çevrimdışı kuyruk.

---

## 5. Eski kodun akıbeti

| Klasör | Durum | Ne zaman kalkar |
|---|---|---|
| `uygulama.py`, Streamlit sayfaları (`olcut/sayfalar`, `olcut/bilesenler.py`) | Referans; çalışmaya devam eder | Faz 3 sonunda (eşdeğerlik denetimi) |
| `olcut/` çekirdek, `veri/` | **Korunur** — yeni API'nin bilimsel motoru | — |
| `api/` (Flask) | Güvensiz; yeni sistemde kullanılmaz | Faz 2 sonunda |
| `frontend/` (Next.js 14) | Yerini `apps/web` alır | Faz 2 sonunda |
| `mobile/` iskelet | Yerini `apps/mobile` alır | Faz 7 |

> **Not:** Eski Flask API canlıda (Railway/Render) çalışıyorsa K1–K5 bulguları **şu an** istismar edilebilir. Yeni sistem yayına girene kadar eski yayının kapatılması ya da erişimin ağ düzeyinde kısıtlanması önerilir.

---

## 6. Kurulum (Docker)

Sunucuda Docker Engine + Compose eklentisi ve alan adının bu sunucuya yönlenmiş DNS kaydı gerekir.

```bash
cd deploy
cp .env.example .env          # PERFORMETRE_DOMAIN, ACME_EMAIL ve iki rastgele sır
docker compose up -d --build  # ilk açılışta göçler kendiliğinden uygulanır
docker compose run --rm api python -m performetre_api.cli create-superadmin --email admin@kurum.org --name "Ad Soyad"
```

- Dışarıya yalnız Caddy açılır (80/443); Let's Encrypt sertifikasını kendisi alır. API ve web iç ağdadır; veritabanı ağı (`backend`) internete kapalıdır.
- Sırlar `.env` dosyasında verilmezse yığın **başlamaz** (eski sistemdeki gömülü varsayılan parolalar bilinçli olarak yok). API de üretimde zayıf anahtar, `*` köken ya da güvensiz çerezle açılmayı reddeder.
- API kilit dosyası (`apps/api/requirements.lock.txt`) yenilenirken temiz bir sanal ortamda `pip install apps/api` → `pip freeze --exclude performetre-api`; sonra `pip install --no-deps -r ...` + `pip check` ile denetleyin.
- Yedek: `docker compose exec db pg_dump -U performetre performetre > yedek.sql` (Faz 4'te arayüzden, Faz 6'da geri yükleme tatbikatı).
