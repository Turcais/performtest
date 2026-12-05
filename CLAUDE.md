# Ölçüt — devralma notu

Streamlit uygulaması, sporcu performans takibi: test oturumu girişi, yaşa/cinsiyete göre norm karşılaştırma, gelişim takibi, sporcu/oturum karşılaştırması, antrenör ve veli raporu. Şu an **Paket 38t** (son etiket `v107-38h`; sürüm sabiti `olcut/ortak.py` `SURUM`).
Kullanıcı: Ertuğrul (spor bilimleri doktora öğrencisi, Gazi Üniversitesi). **Türkçe yazın, adım adım açıklayın.**
Veri dosyaları çalışma klasöründen okunur, git'e girmez (`.gitignore`): `sporcular.xlsx`, `test_sonuclari.xlsx`, `ilgi_anketi.xlsx`, `ayarlar.json`, `oturum_taslagi.json`; uygulamanın ürettiği `.streamlit/config.toml` da girmez. Kulüpler (38n): `kulupler/<kod>/` altında aynı adlı dosyalar + `kulup.json` (aşağıda).

## Performetre — yeni platform (Aralık 2026, Faz 0, 1 ve 2 tamam)
Demo müşteri incelemesinden geçti; ürün **Performetre** adıyla React tabanlı, 7 dilli, yönetilebilir bir platforma taşınıyor. Plan, denetim bulguları (K1–K5 kritik) ve fazlar: `docs/YOL_HARITASI.md` — bir iş önermeden önce oraya bakın. Aşağıdaki Streamlit (Ölçüt) bölümleri, taşıma bitene kadar **bilimsel referanstır**; `olcut/` çekirdek ve `veri/` korunur ve Faz 1'de API'nin motoru olur.
- Monorepo (pnpm, Node 22): `apps/api` (FastAPI + SQLAlchemy + Alembic + PostgreSQL), `apps/web` (Next.js 16 App Router, React 19, Tailwind 4, next-intl), `packages/tokens` (renk/tipografi token'ları, kontrast testi, `generated/tokens.css`), `packages/i18n` (tr kaynak + en, de, fr, es, ru, ar; `glossary.md`), `packages/api-client` (OpenAPI'den üretilen tipler + istemci). Eski `api/` (Flask), `frontend/`, `mobile/` güvensiz/eski: yeni işte kullanılmaz.
- Veri (Faz 1): `athletes`, `guardianships`, `test_sessions`, `test_results` (`measures` JSON; silme `deleted_at`), `studies`, `interest_surveys`, `change_log` (yalnız ekleme). İki DB rolü: `performetre` sahip (göç `PERFORMETRE_MIGRATION_DATABASE_URL`, içe aktarma) ve `performetre_app` (API; RLS'e tabi). RLS bağlamı her işlemde `db.set_rls_context` / `RlsContext`; bağlamsız sorgu satır görmez. Testlerde yönetim işi `tests/conftest.owner_session()`.
- Göç aracı: `python -m performetre_api.cli import-xlsx --path <klasör> --club <kod>` / `import-sqlite --path <db>` (varsayılan kuru çalıştırma, `--apply`, `--report`). Motor köprüsü `apps/api/performetre_api/engine/` (`olcut`'u dosya okumadan çağırır: `rapor_verisi(veri=)`, `bilgi=` parametreleri; kök `PERFORMETRE_ENGINE_ROOT`). `olcut`'ta değişiklikte eski 233 test + `reg.py` ve API'deki `test_engine_bridge.py` (eski yol == yeni yol) birlikte yeşil kalmalı.
- Kimlik: sunucu tarafı opak oturum (DB'de SHA-256), web HttpOnly çerez + CSRF (HMAC) + köken denetimi (giriş dahil), mobil Bearer; argon2id; hesap/IP kilidi; değiştirilemez denetim kaydı (DB tetikleyicisi). Roller: sistem yöneticisi + kulüp başına `club_admin`/`coach`/`parent`. Üretimde güvensiz yapılandırmayla API başlamaz.
- Web ekranları (Faz 2; `apps/web/src/components/`): `athletes/` (liste, profil, form, içe aktarma sihirbazı), `sessions/` (saha modu: `queue.ts` sıra/hücre mantığı = eski `ot_kuyrugu`, `draft-sync.ts` taslak eşitleme + bu cihazdaki yedek + çakışma, `values-step.tsx` Sıradaki/Tablo), `catalog/`, `corrections/`, ortak `work/common.tsx` (`WithClub`, olağandışı değer metni). Çalışma alanı (kulüp) `shell/club-context.tsx`; veli iş ekranlarını menüde görmez (`nav.ts` `staff`). Katalog içeriği ve motor metinleri Türkçe kalır; arayüz 7 dilde.
- Renkler yalnız `packages/tokens`'ta (Tailwind varsayılan paleti kapalı); bileşenlerde ham renk yok. Mantıksal CSS (`ms/me/start/end`) — Arapça RTL. Yeni metin önce `tr.json`, sonra 6 dil aynı anahtarla.
- Komutlar: `pnpm install` · `pnpm dev:web` · `pnpm typecheck` · `pnpm test` (tokens + i18n) · API: `cd apps/api && ../../.venv/bin/python -m pytest -q` (149 test; yerel PostgreSQL + `performetre_app` rolü, `.env` için `.env.example`) · `alembic upgrade head` · `python -m performetre_api.cli seed-dev` (yalnız geliştirme) · API tipleri: `pnpm --filter @performetre/api-client generate`.
- Yayın: `deploy/compose.yaml` (+ `Caddyfile`, `.env.example`, `db-init/`; tek seferlik `migrate` hizmeti, API yalnız uygulama rolüyle; imaj depo kökünden derlenir); adımlar yol haritası §6.

## Yapı (Bölme Aşama 1–2 tamam; davranış bölmeden önceki v101-38f ile aynı)
- `uygulama.py` (~120 satır): sayfa yapılandırması, tema, yan menü, sayfa yönlendirme (yalnızca giriş noktası ve yönlendirme içe aktarmalarını barındırır; test ve regresyon yükleyicisi `araclar/yukle.py` modülleri katman sırasına göre yükler).
- `tests/` — modüler test paketi (233 test, 7 alan dosyası + `conftest.py`); kök dizindeki `test_uygulama.py` geriye dönük uyumlu cephedir (`pytest` ve `pytest test_uygulama.py -q` aynı 233 testi çalıştırır).
- `olcut/` — katmanlı modüller; her modül yalnız kendinden AŞAĞIDAKİLERİ içe aktarır (test_45a, `_OLCUT_KATMAN`). Sıra:
  `ortak` → `disa_aktarma` (PDF / CSV / Excel baytı) → `tema` → `esik` (HFZ) → `katalog_islemleri` (son TEST_KATALOGU burada) → `gorseller/cizim` → `gorseller/hareketler` → `gorseller/sahneler` → `norm` (son NORMATIF ve NORMATIF_YAS burada) → `analiz` → `kayit` → `duzeltme` (38s) → `kulup` (kulüp yönetimi) → `raporlar` → `oneri` → `karsilastirma` → `kulup_raporu` → `bilesenler` → `sayfalar/*` (sayfalar birbirini içe aktarmaz).
  Yeni modül önce `_OLCUT_KATMAN`'a yazılır. Hiçbir modül `uygulama`'yı içe aktarmaz.
- `veri/` — yalnız sabit değer (test_44a): `katalog`, `normlar_yas`, `normlar_tsyt`, `normlar_kategorik` (Kademe 2 örneklemleri + künyeler), `metinler`, `brans_profilleri`. Kaynak/künye sabitleri normlarla aynı dosyada.
- `araclar/` — `reg.py` (regresyon, 5 örnek sporcu), `yukle.py` (yükleyici), `esitlik.py` (sürüm ↔ çalışma kopyası derin eşitlik + modül tutarlılığı + akış sonrası yerinde değişiklik), `sayfa_goruntusu.py` (her sayfanın ekran öğelerini döker; sürümler arası karşılaştırma).

## Uygulamada olanlar (her paketin sonunda güncellenir)
Bir iş önermeden önce buraya ve koda bakın.
- Sporcu kaydı (profil, doğum tarihi, antrenman süresi, grup) ve ilgi anketi — `olcut/sayfalar/sporcu_girisi.py`, `bilesenler.ilgi_anketi_formu`
- Tek sporcu tek test girişi (görsel, protokol, SWFT özel ekranı) — `olcut/sayfalar/test_uygula.py`
- Toplu giriş: Test Oturumu (Testler → Sporcular → Oturum bilgisi → Değerler, Sıradaki kipi, diskte taslak) — `olcut/sayfalar/test_oturumu.py`
- Çalışmalar (tez deseni: gruplar, ölçüm zamanları ön/ara/son, sıralı testler; oturum adı "çalışma · zaman") — `bilesenler.py` (kur/düzenle), `kayit.py` (`calisma_*`)
- Türetilen değerler (en iyi deneme, sağ-sol asimetri %, H:K oranı, KTK toplamları, VO2max, SWFT indeksi) — `norm.turetilmis_degerler`, `norm.swft_turetilmis`
- Aykırı değer uyarısı (normlu ≈P1–P99; normsuz dünya rekoru, önceki ×3/÷3) — `kayit.makullukte_uyarilar`
- Test sırası uyarısı (ExRx bileşen sırası) ve test arama — `katalog_islemleri.sira_uyarilari`, `test_ara`
- Yaş/cinsiyet normları, Z, persentil, bileşik Z, HFZ eşikleri — `olcut/norm.py`, `olcut/esik.py`, `veri/normlar_*`
- Sonuçlar: tek sporcu dört kart (gelişim, yaşıt konumu, güçlü yönler, branş) — `olcut/sayfalar/sonuclar.py`
- Ayrıntılı analiz (7 sekme) ve grup içi konum penceresi — `olcut/sayfalar/sonuclar_genel.py`, `bilesenler.grup_konum_penceresi`
- Karşılaştırma: Genel, Oturumlar arası (Önce/Sonra/Fark, Wilcoxon), Kulüpler arası; Excel/CSV — `olcut/karsilastirma.py`, `olcut/sayfalar/karsilastirma.py`
- Kayıt düzelt: değer düzeltme, başka sporcuya taşıma, silme/geri alma, değişiklik kaydı, yedek (38s) — `olcut/duzeltme.py`, `olcut/sayfalar/kayit_duzelt.py`
- Branş eşleştirmesi (Opstoel grupları, ayırt edilemez eşiği) ve ilgi × fiziksel pencere — `analiz.brans_grubu_eslestir`, `analiz.ilgi_fiziksel_pencereler`
- Veli raporu ("Branş Keşif Raporu"), antrenör raporu — `olcut/raporlar.py`; kulüp raporu — `olcut/kulup_raporu.py`; sekmeler `olcut/sayfalar/raporlar.py`
- PDF (Edge/Chrome → WeasyPrint → xhtml2pdf), Excel/CSV baytı — `olcut/disa_aktarma.py`
- Ana sayfa yönlendirme ve test önerileri — `olcut/sayfalar/ana_sayfa.py`, `olcut/oneri.py`; niteliğe göre test bul — `olcut/sayfalar/nitelik.py`
- Test görselleri (hareketli/durağan sahneler) — `olcut/gorseller/`
- Kulüpler ve çalışma alanı, Bugün kartı, üst/sol menü, alt bilgi — `olcut/kulup.py`, `olcut/sayfalar/kulupler.py`, `olcut/bilesenler.py`
- Kaynakça, Hakkında — `olcut/sayfalar/raporlar.py` (`kaynakca_sayfasi`), `olcut/sayfalar/hakkinda.py`
- Açık/koyu tema, grafik renkleri, config.toml — `olcut/tema.py`
- Tek tıkla tam yedek (çalışma alanının bütün veri dosyaları tek zip, Kulüpler sayfasının üstünde; 38t) — `kulup.calisma_alani_yedegi`, `olcut/sayfalar/kulupler.py`

## Kayıt düzelt (Paket 38s)
- Sonuçlar'ın üstündeki segmentte üçüncü bölüm **Kayıt düzelt** (`SONUC_BOLUMLERI`): Oturum (ya da "Oturumsuz kayıtlar") → Sporcu → Kayıt; işlem: Değer düzelt · Başka sporcuya taşı · Sil · Geri al. Her işlem "Önizle ve onayla" → onay penceresi (eski/yeni tablo, aykırı değer uyarısı engel değil) → Onayla.
- Satır kimliği = test dosyasındaki satır sırası (dosyadan satır hiç çıkmaz); yazmadan önce sporcu/test/tarih yeniden denetlenir. Değişiklik kaydındaki "Satır" Excel satırıdır (+2).
- Düzeltmede yalnız GİRİLEN değişken (katalogdaki `degiskenler`; katalogda yoksa dolu sütunlar − türetilenler) değişir; türetilenler `turetilmis_degerler` (+ SWFT) ile yeniden hesaplanır; test yaşı doğum tarihinden (yoksa eskisi). Taşımada test yaşı yeni sporcunun doğum tarihinden (yoksa profil yaşı), kiloya bağlı türetilenler yeni kiloyla. Aykırı uyarıda düzeltilen kaydın kendisi "önceki ölçüm" sayılmaz (`onceki_olcumler(haric_satir=)`).
- Silme: `Silindi` sütununa zaman; `katalog_islemleri.test_tablosu_duzelt` (→ `silinmemis`) her okumada bu satırları ve sütunu çıkarır — sonuç tablosunu okuyan yeni kod bu fonksiyondan geçmeli (ham okuma yalnız `duzeltme.ham_tablo`). Kapsam: tek kayıt, sporcunun oturumdaki kayıtları, bütün oturum.
- Her işlemden önce `yedekler/test_sonuclari_<zaman>.xlsx`; değişiklik kaydı `degisiklik_kaydi.xlsx` (Zaman, İşlem, Satır, Sporcu, Test, Tarih, Oturum, Alan, Eski değer, Yeni değer, Açıklama). İkisi de `veri_yolu` ile (kulüpte kulübün klasöründe); git'e girmez.
- Diskte çalışmalı bir taslak varsa ("çalışma · zaman") o oturum seçilemez ve işlemler hata verir; serbest seçim taslağı (kimliği kayıtta oluşur) kilitlemez.
- Veli raporunda "Yüzme" grubunun ör. satırı "yüzme, su topu" (`veri/metinler.BRANS_ORNEK_METNI`; Opstoel dökümü değişmedi).

## Komutlar
- Kurulum: `python -m pip install -r requirements.txt` (Streamlit 1.58.0 sabit, Paket 38q; yükseltmeden önce tam test takımını yeni sürümle çalıştırın).
- Çalıştırma: `python -m streamlit run uygulama.py` (veri dosyalarının olduğu klasörden; başka klasörden tam yolla da çalışır). Kısa `streamlit` komutu bu bilgisayarda PATH'te değil.
- Testler: `python -m pytest test_uygulama.py -q` (~6–8 dk; 233 test). Windows'ta Türkçe çıktı için `PYTHONUTF8=1`.
- Regresyon: `python araclar/reg.py <TAM YOL>\uygulama.py cikti.json` (araç çalışma klasörünü değiştirdiği için tam yol). Taban: `v101-38f` çıktısı. Raporda "Rapor tarihi" bugünün tarihidir: tabanı karşılaştırmayla AYNI GÜN alın (başka gün alınmış tabanla rapor HTML'i ve sayfa görüntüsündeki tarih alanları yalnız tarih yüzünden farklı çıkar).
- Derin eşitlik: `python araclar/esitlik.py <git sürümü> [--akis]` · Sayfa görüntüsü: `python araclar/sayfa_goruntusu.py uygulama.py cikti.json`.

## Etiketler
`v100-testler-yesil` (17 kırmızı → yeşil, Paket 38e) · `v101-38f` (veli raporu: en iyi deneme, yetişkin dili, sapma derecesi; regresyon tabanı) · `v102-temel`, `v103-gorseller`, `v104-cekirdek`, `v105-sayfalar` (Bölme Aşama 2 grupları) · `v106-38g` (karşılaştırma ekranı, dil, normsuz olağandışı değer) · `v107-38h` (grafik renkleri Streamlit sürümüne göre; açılış uyarısı yok).

## Çalışma kuralları
- **Bir iş önermeden önce kodda ilgili kelimeyi arayın** (Grep); özellik varsa önermeyin, var olanı (dosyasıyla) bildirin. Her paketin sonunda aşağıdaki "Uygulamada olanlar" bölümünü ve plan belgesini (bellekteki kalan iş planı) güncelleyin.
- Her paket kullanıcının verdiği istemle başlar; istem dışında yeni paket (ör. 38o) açılmaz, önce kullanıcıya sorulur.
- Her değişiklikten önce git commit, sonra değişiklik. Sonra: söz dizimi, testler, regresyon (yalnız paketin dokunduğu yer değişmeli; fark varsa açıkla). Paket adlandırması sürüyor (38g'den sonra 38h…); her paket tek commit.
- Renkler yalnızca `olcut/tema.py`'de; grafik rengi `grafik_renk()` ile (Streamlit tema yuvaları `#00000N`); 8 haneli hex veya rgba grafik rengine verilmez (kaynak-tarama testi 17d/41f).
- Grafik tema yuvaları (38h): Streamlit 1.58 `chartCategoricalColors`/`chartSequentialColors`'ı yalnız `[theme]`'de tanır; `tema_toml()` kurulu sürüme bakıp ya tema başına ya `[theme]`'e iki temanın karışımını yazar. Yazı/çizgi Streamlit'in kendi tema grileri (`#000037`, `#000035`). Streamlit betik klasöründeki `.streamlit/config.toml`'u da okur; kod değişince açık eski sunucu dosyayı eski içerikle yeniden yazar → sunucuyu yeniden başlatın.
- Norm kaynağı: yalnızca açık yayımlanmış/resmî kaynaklar; kaynağı kayda yaz. Yeniden kullanım izni belirsiz üçüncü taraf materyali kullanıcı karar vermeden ekleme.
- 11 yaş altında grup içi sıralama ve "daha iyi/kötü" etiketi yok. Hiçbir raporda başka çocuğun adı geçmez. Grupta n < 20 ise yüzdelik yok.
- Veli dili: aralık dili ("çoğu A–B arasında, aralığın içinde / biraz / belirgin şekilde / çok üstünde-altında"; çok uzaksa "Değer doğru mu?"), sınıf etiketi yok, yargılayıcı cümle yok. Yetişkinde "Çocuğunuz…" yerine "Sporcu…", çocuk/büyüme dili yok.
- Erişilebilirlik: yazı ≥14 px, dokunma hedefi ≥44 px, kontrast ≥4.5:1, renk tek başına anlam taşımaz (simge + sözcük), varsayılan açık tema.
- Test Oturumu / Test Uygula: ölçüm sırasında karşılaştırma gösterilmez; aykırı değerde engelleme değil uyarı (normlu: ≈P1–P99; normsuz: dünya rekoru ötesi ya da önceki ölçümün ×3 / ÷3'ü).

## Branş eşleştirmesi: "belirgin fark yok" (Paket 38p)
- `analiz.brans_grubu_eslestir` sonucunda `yayilim` = en uzak − en yakın grup uzaklığı (yuvarlanmamış; `grup_uzakliklari` tek formül), `ayirt_edilemez` = yayılım < `ESLESTIRME_AYIRT_ESIGI` (0,10; tam 0,10 ayırt edilebilir), `pencere` = ilk 3 + 3. grupla iki ondalıkta eşit uzaklıktakiler. Pencere her yerde `fiziksel_pencere(esl)` (ayırt edilemezse []); `siralama[:3]` yazmayın.
- Ayırt edilemezse: `ilgi_fiziksel_pencereler` fiziksel = kesisim = [], `fiziksel_ayirt_edilemez` True; veli raporu fiziksel pencerede grup adı yerine `VELI_FIZIKSEL_AYIRT_EDILEMEZ`, özet `VELI_OZET_AYIRT_EDILEMEZ(_SEVIYOR)` (metinler Ertuğrul'un, aynen; `raporlar.py`); antrenör raporu uzaklık tablosu + "Yayılım … Eşik 0,10." (her durumda) + ayırt edilemiyor notu, yöntem ve simülasyon tablosu; grup katmanı çizilmez (not yazılır). Sonuçlar kartı ve "İki pencere" aynı kural ve dille.
- Dayanak: `araclar/esik_simulasyonu.py` (her gruptan 6000 sanal çocuk, tohum 1, 11 değişken, aynı formül ve pencere kuralı) → `veri/brans_profilleri.py` `ESLESTIRME_YAYILIM_SIMULASYONU`; test 53a uyumu denetler. Doğru grup pencerede: 0–0,05 %64,4 · 0,05–0,10 %65,6 · 0,10–0,15 %70,4 · 0,15–0,20 %74,2 · 0,20–0,30 %76,8; şans %53,8; çocukların %35,2'si eşiğin altında. (Kesin ilk 3 ile %57/%61/%68/%72/%75, şans %50 — Ertuğrul'un çalıştırmasıyla uyumlu; uygulama eşitleri de katar, karar 38p.)
- Demo: Mert, Zeynep, Kaan, Defne ayırt edilemez; Elif (0,11), Emre (0,15), Ali, Ece, Can, Nisa, Burak ayırt edilebilir.

## Ölçüm yaşı ve birim (Paket 38p)
- Karşılaştırmada yaş = değerin ölçüldüğü günkü yaş (`karsilastirma.olcum_yasi`): kayıttaki "Test Yaşı"; yoksa doğum tarihinden o günkü tam yaş; o da yoksa profil yaşı (profil "Yaş" kayıtta yazılır, güncellenmez — tek başına kullanmayın). Genel: Yaş sütunu, Z (`yas_z_skoru`'na doğum ve ölçüm tarihi de geçer), 11 yaş ve karışıklık denetimi bu yaşla; Oturumlar arası: "Sonra" ölçümünün günündeki yaş; Kulüpler arası: yaş bandı ölçüm yaşıyla. Kulüp raporu yaş tablosu ve eki: bugünkü yaş (doğum tarihinden; yoksa profil).
- Birim: önce NORMATIF_YAS; yoksa parantez içi yalnız bilinen bir birimse (`kayit.DEGISKEN_BIRIMLERI` = `BILINEN_BIRIMLER` + puan, adım, sıçrama); "(30 sn)", "(2 deneme)", "(doğru sektirme, maks 10)" birim değildir.
- Wilcoxon yapılmadığında dil: "değişen sporcu {k} < 6: yalnız tanımlayıcı" (k = sıfırdan farklı fark sayısı); p < 0,001 ise "p < 0,001" (`p_metni`, ondalık virgül).

## Sonuçlar ve Karşılaştırma (Paket 38g, 38o)
Sonuçlar sayfasının üstünde segment: **Sonuçlar | Karşılaştırma | Kayıt düzelt** (38s) (`olcut/sayfalar/karsilastirma.py`, hesap `olcut/karsilastirma.py`). Sekmeler (38o): **Genel · Oturumlar arası · Kulüpler arası**.
- *Genel* (eski adı Sporcular arası): iki "Sporcu seç" sütunu (Grup A / B; onay kutusu, arama, Tümünü seç / Temizle; B boşsa yalnız A içinde), oturum süzgeci (varsayılan Tüm oturumlar), ortak testler, "Karşılaştır" (basılana kadar sonuç pasif; seçim değişince "sonuç eski"). Tablo (tarih, değer, birim) + grafik + grup ortalaması/aralığı; karışık yaş/cinsiyette uyarı ve isteğe bağlı Z.
- *Oturumlar arası*: iki "Oturum seç" sütunu (ad + tarih + sporcu sayısı); aynı sporcu için Önce / Sonra / Fark, yön testin yönünden (simge + sözcük); "İstatistik göster": n ≥ 6 Wilcoxon işaretli sıra + eşleştirilmiş sıra-iki serili r, n < 6 yalnız tanımlayıcı.
- *Kulüpler arası* (38o): yalnız `karsilastirma_onayi` true ve arşivde olmayan kulüpler, en az iki; seçili kulüp onaysızsa kilitli (karşılıklılık). Seçili kulüp adıyla, ötekiler kod sırasıyla "Kulüp 1, 2…"; Genel çalışma alanında hepsi kodlu. Her kulüpte sporcu başına son ölçüm (`kayit.oturum_degerleri`), yaş bandı (6–8, 9–11, 12–14, 15–17, 18+) × cinsiyet hücresi, `grup_ozeti`: n ve ortalama yalnız n ≥ 10 (`KULUPLER_ARASI_EN_AZ_N`), çeyrekler yalnız n ≥ 20; en küçük/en büyük HİÇ yok (tek sporcunun değeri); sıra bant → cinsiyet → kulüp (başarıya göre değil); sporcu adı yok. 38p: n ≥ 10 hücrede "Ort. yaş" (ölçüm yaşı); normlu değişkende isteğe bağlı "Z-skoru ile göster" (ölçüm yaşına göre Z'lerin hücre ortalaması, Z'si olan ≥ 10); ekranda "Bant içinde yaş dağılımı kulüpten kulübe değişir; ham ortalamaları ortalama yaşla birlikte okuyun." Başka kulübün verisi yalnız `kulup.kulup_verisi(kod)` ile okunur (yalıtımın bilinçli tek istisnası).
- Eski "Kapsam" radio'su kalktı; mantığı (`kayit.oturum_degerleri`, `oturumlar_arasi_fark`) yeni ekranın altında kullanılır.

## Gezinme, Hakkında, alt bilgi (Paket 38k)
- Gezinme: `SAYFALAR` bütün sayfalar (sayfa_goruntusu okur). **Üst menü** (`UST_MENU`: ⌂ Ana Sayfa · Raporlar · Kaynakça · Hakkında) site menüsü gibi ana alanın en üstünde, her sayfada (`bilesenler.ust_menu`; bulunulan sayfa `ust-menu-<kod>-aktif`, kalın + altı çizili); telefonda yan menü kapalıyken de görünür, tek satır. **Sol menü** (`YAN_MENU`; 38l: `bilesenler.yan_menu`) yalnız iş sayfaları, alt alta simge + sözcük, tek tık (açılır kutu yok); etkin satır `yan-menu-<kod>-aktif` (kalın + sol çizgi); üst menü sayfasındayken hiçbiri etkin değil. Altında **"Bugün" kartı** (`bilesenler.bugun_karti`): kayıtlı sporcu sayısı, son oturum (ad · tarih · sporcu sayısı), diskte taslak varsa "Yarım kalan oturum: N değer" + "Devam et" (→ Test Oturumu, `ots::otomatik`); sporcu adı yok; dosya değişme zamanına göre önbellek. `st.session_state["sayfa"]` yönlendirme durumudur, artık bir seçicinin anahtarı değil.
- Hakkında: `olcut/sayfalar/hakkinda.py`; metinler `veri/metinler.py` `HAKKINDA_*`, Ertuğrul'un verdiği gibi (değiştirmeden önce sorun). Test Oturumu'ndan üst menüyle çıkışta taslak diskte kalır.
- Her sayfanın en altında alt bilgi (`bilesenler.alt_bilgi`): "© 2026 Ölçüt · Tüm hakları saklıdır." + "Hakkında" düğmesi (Hakkında sayfasında düğme yok). Raporlara girmez. Test Oturumu Sıradaki kipinde alt çubuğun altında kalır. Sayfa kodunda `st.stop()` kullanmayın (alt bilgi çizilmez); `return`.
- Veri gizliliği (38k denetimi): uygulama kodunda ağ çağrısı yok (test 48d). Streamlit'in kullanım istatistiği varsayılanı AÇIK idi; `tema_toml()` artık `[browser] gatherUsageStats = false` yazar (sunucu yeniden başlatılınca etkin). Streamlit'in kendisi: başsız (`--server.headless`) çalıştırmada dış IP için checkip.amazonaws.com'a sorar (normal çalıştırmada sormaz); ilk kurulumda isteğe bağlı e-posta sorusu (bu bilgisayarda boş). Sunucu 0.0.0.0'da dinler: aynı ağdaki cihazlar (tablet) uygulamayı açabilir.

## Kulüpler ve çalışma alanı (Paket 38n)
- Veri düzeni: isteğe bağlı `kulupler/<kod>/` (kod Türkçe harfsiz, tireli: `arslan-sk`); içinde `sporcular.xlsx`, `test_sonuclari.xlsx`, `ilgi_anketi.xlsx`, `oturum_taslagi.json`, `ayarlar.json` (kayıtlı çalışmalar sporcu adı içerebildiği için o da kulübe ait) ve `kulup.json` (ad, şehir, branşlar, iletişim kişisi, sözleşme başlangıç/bitiş, `karsilastirma_onayi` = false, `arsiv`). `kulupler` yoksa ya da kulüp seçilmemişse **Genel**: çalışma klasöründeki bugünkü dosyalar (geriye uyum).
- Dosya yolu: **her okuma/yazma `ortak.veri_yolu(AD)`** (`SPORCU_DOSYA` vb. yalnız addır). Seçili kulüp `st.session_state["calisma_alani"]` (kod; "" = Genel); Streamlit dışında (test, araç) ve geçersiz kodda Genel. **`os.chdir` YASAK** (süreç geneli; oturumlar birbirinin klasörünü değiştirir). Yeni bir veri dosyası okuyan kod da `veri_yolu` kullanmalı; dosyaya bağlı önbellek anahtarına tam yol (ya da çalışma alanı) girmeli.
- Seçici: üst menünün solunda "Çalışma alanı: <ad>" (`bilesenler.calisma_alani_secici`; yalnız en az bir kulüp varsa); yanında her zaman "+ Kulüp" (Kulüpler sayfası, "Yeni kulüp" formu açık). Üst satır Streamlit üst şeridinin (60 px) altında başlar (`.st-key-ust-menu` üst boşluğu). Değişince `calisma_alanina_gec`: oturumdaki bütün seçimler silinir, Ana Sayfa, `st.cache_data.clear()`. `calisma_alani_dogrula()` her çalıştırmada veri okumadan önce: silinmiş/arşivlenmiş kulüpte kalınmaz.
- Kulüpler sayfası (`olcut/sayfalar/kulupler.py`, alt bilgide Hakkında'nın yanında; menüde değil): liste, yeni kulüp (kod otomatik; klasör + başlık satırlı boş xlsx), düzenle, arşivle/arşivden çıkar (silmez), bu kulübe geç. Kulüp yönetimi `olcut/kulup.py` (katman: `kayit`tan sonra). Silme ve Genel veriyi kulübe taşıma yok.
- **Kulüp raporu** (38n-2; `olcut/kulup_raporu.py`, katman `karsilastirma`dan sonra): Raporlar'da üçüncü sekme, yalnız kulüp seçiliyken; PDF bugünkü yolla (A4), dosya `Kulup_raporu_<Kulüp adı aynen>_<GGAAYYYY>.pdf`. İçerik: kulüp adı, tarih, sporcu sayısı; yaş bandı × cinsiyet; oturumlar (ad, tarih, sporcu sayısı); test başına ölçülen sporcu ve konum dağılımı (aralığın altında / içinde / üstünde KAÇ sporcu — sporcu başına `sporcu_z_profili` → `veli_test_ozeti` → `veli_aralik_konumu`, veli raporuyla aynı yol); ilk ↔ son oturum değişimi (`oturumlar_arasi` + Wilcoxon, değişen ≥ 6). 38p: değişken = testin ANA SONUCU (`kulup_raporu.ana_sonuc`: KTK toplamı → "En İyi" → en iyi deneme → tek değişken; çok bileşenliyse test tablodan çıkar ve "Çok bileşenli testler (ör. …) bu özete girmez"); vücut ölçüsünde (`test_niteligi` antropometri) istatistik testi yok, yalnız ortalama fark; ondalık virgül. "Norm kıyası yok" = hiçbir sporcuda norm satırı oluşmadı (antrenör raporundaki normsuz tanımı); dayanıklılık ve vücut ölçüsü veli raporundaki gibi konuma girmez. Sporcu adı yok; "Sporcu listesini ek olarak ekle" (varsayılan kapalı): ad, yaş, cinsiyet, ölçüldüğü oturumlar — değer/sıra yok. Örnek: `Olcut_Demo\Kulup_raporu_Demo_Kulup_A_<tarih>.pdf`.
- **Tam yedek** (38t): Kulüpler sayfasının en üstünde "Veri yedeği · <çalışma alanı>" + "Tüm veriyi yedekle (.zip)". Zip: `YEDEK_DOSYALARI` içinden çalışma alanında olanlar (sporcular, sonuçlar, ilgi anketi, ayarlar, taslak, değişiklik kaydı, kulup.json) + `yedek_bilgisi.txt` (alan, tarih, sürüm, geri yükleme talimatı); yalnız `veri_yolu` ile, `yedekler/` girmez. Dosya `Olcut_yedek_<ad>_<GGAAYYYY>.zip`. Geri yükleme düğmesi yok (elle kopyalama).
- Yalıtım testi 50c/50d; demo (`Olcut_Demo`) bölünerek de denetlendi: A seçiliyken B'nin ve Genel'in sporcusu hiçbir ekranda yok.

## PDF ve dışa aktarma (Paket 38i)
- Raporlar: "PDF olarak indir" (`olcut/sayfalar/raporlar.py` `rapor_indirme`). Ekrandaki rapor HTML'i aynen çevrilir (`disa_aktarma.pdf_cevir`); sıra: kurulu Edge/Chrome başsız yazdırma → WeasyPrint → xhtml2pdf; hiçbiri yoksa yazdırmaya hazır HTML + talimat. Tarayıcı yolunda süreç + dosya bekleme toplamı en çok `PDF_SURE_SN` = 20 sn. A4 ve kart bölünmemesi `RAPOR_CSS`'teki `@page` / `@media print`'te. Dosya adı `Veli_raporu_<Ad_Soyad>_<GGAAYYYY>.pdf` (`guvenli_dosya_adi`).
- Karşılaştırma: "Tabloyu Excel olarak indir" + "CSV olarak indir" (UTF-8 BOM, `;`, ondalık virgül; 38j: metin hücresi `= + - @` ya da sekmeyle başlarsa başına `'`). Oturum sütunlarında oturumun adı (etiket değil). Tablolar `karsilastirma.sporcular_arasi_disa` / `oturumlar_arasi_disa` / `grup_ozeti_disa` / `istatistik_disa`: ekrandaki sonuçtan yazılır, hesap yok; sıra/yüzdelik sütunu yok, çeyrekler yalnız her grupta n ≥ 20.

## Elle deneme: örnek veri
`Desktop\Olcut_Demo\` — hayali 17 sporcu (soyadı "Demo"). Çocuklar 9–11 yaş: Elif, Mert, Zeynep, Kaan, Defne, Emre ve yeni beş çocuk Ali, Ece, Can, Nisa, Burak; yetişkin/genç 16–28 yaş: Barış, Selin, Onur, Ceren, Tolga, Aylin. İki oturum: "Demo · Ön Test" (15.09.2026) ve "Demo · Son Test" (25.10.2026), her biri 17 sporcu / 201 kayıt (toplam 402; dosyadan sayıldı). İlgi anketi 11 çocukta dolu.
- Yeni beş çocuğun fiziksel profili ayrı bir branş grubuna yakın (1. sıra, 38j hesabı): Ali → Top sporları, Ece → Raket sporları, Can → Yüzme, Nisa → Jimnastik, Burak → Dövüş sporları. İlgi ile fiziksel profil Ali ve Can'da uyumlu; Ece ve Nisa'da bilerek uyumsuz; Burak'ta ilgi fiziksel sıralamada 3. sırada (kısmi).
- Eski 12 sporculuk veri: `Olcut_Demo\yedek_12sporcu\`.

Gerçek veriye dokunmadan denemek için uygulamayı bu klasörden başlatın:
`cd ..\Olcut_Demo` → `python -m streamlit run ..\Olcut\uygulama.py`

## Şimdi yapılacaklar (sırayla)
1. **Elle deneme** (demo verisiyle): Sonuçlar → Karşılaştırma (iki sekme, pasif/eski durumu, 11 yaş altı ve karışık uyarıları, Wilcoxon), Test Oturumu'nda normsuz testte ×3 uyarısı, yaşıt kartı ve veli raporunda "Değer doğru mu?" (sabit not yok). Telefon genişliğinde iki sütunun alt alta dizildiğine bak.
2. **v100/38d'nin kalan doğrulaması**: oturum adı alanı, Sonuçlar'da oturum süzgeci, odak çerçevesi tek çerçeve (dış kutuda).
3. (Tamamlandı) Temizlik (davranışa dokunmadan): `uygulama.py`'deki uzun içe aktarma listeleri temizlendi; `test_uygulama.py` `tests/` altına 7 modüler dosyaya bölündü ve `pyproject.toml` eklendi.

## Tasarım referansı
Arayüz taslağı (Adım 1–4, Sıradaki kipi, Sonuçlar, Veli kartı): https://claude.ai/artifact/GX76RBE4t77hFPoFrDYuaZ

## Bekleyen işler
Yeni test paketleri (FMS, antropometri, kendi hokey/ragbi protokolleri, kaleci testleri), pozisyon ve amaç alanı, norm genişletme (bacak presi, barfiks, şınav, mekik), kuvvet platformu içe aktarma (RFD/GRF). SQLite'a geçiş yok (xlsx yeterli).
- Genel veriyi bir kulübe taşıma. Kulüp silme (önce dışa aktarma).
- (karar bekliyor) Karşılaştırma dışa aktarımında sporcu adı yerine kod seçeneği.
- Yapay zeka katmanı (en son): (A) test önerici: kullanıcı amacını yazar, yapay zeka yalnızca katalogdaki testlerden seçer, ekipman/süre/yaş uygunluğunu gösterir, sporcu verisi servise gitmez; (B) sonuç yorumlayıcı: yalnız hesaplanmış, anonim değerlerle (yaş, cinsiyet, değer; ad ve doğum tarihi yok), sabit kurallarla (sıralama yok, yargılayıcı dil yok, sayı üretmez). API anahtarı ayar dosyasında, çıktıda "yönlendirici bilgi, karar değil" notu. İnternet yoksa düğme pasif, uygulama normal çalışır. Başlamadan önce kullanıcıyla karar ver.
- Ağ erişimi (en son yapılacak): Varsayılan yalnız bu bilgisayar (--server.address localhost, --browser.gatherUsageStats false). Masaüstüne iki kısayol: 'Ölçüt (yalnız bu bilgisayar)' ve 'Ölçüt (saha – tablet)'. Saha modu için ileride basit şifre. Gerekçe: uygulama aynı Wi-Fi'deki herkese şifresiz açık (38k denetimi).
