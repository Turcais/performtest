# Müşteri demosu (ücretsiz)

Yalnız **hayali sporcular** içerir. Gerçek sporcu verisi girilmemelidir: burada yedek yoktur ve sunucular sizin değildir.

- **Veritabanı**: Supabase ücretsiz plan, proje `performetre-demo` (Frankfurt). Supabase'in kendi genel veri adresi kapalıdır
  (`anon`/`authenticated` rollerinin `public` şemasına erişimi yok); API iki ayrı rolle bağlanır.
- **Site ve API**: Vercel, tek proje; yapı `vercel.json` (`web` = Next.js, `api` = üretimdeki Docker imajının aynısı).
- İlk açılışta `cli demo-setup` göçleri uygular ve boş veritabanına iki hayali kulüp, 23 sporcu ve hesapları yazar;
  var olan veriye dokunmaz.

| Hesap | Rol |
|---|---|
| `yonetici@performetre.dev` | Sistem yöneticisi (ilk girişte iki adımlı doğrulama kurar) |
| `kulup@performetre.dev` | Kulüp yöneticisi |
| `antrenor@performetre.dev` | Antrenör (iki kulüp) |
| `veli@performetre.dev` | Veli (Elif ve Ali) |

Parolalar depoda **yoktur** (depo herkese açık); Vercel ortam değişkenlerindedir.

## Ortam değişkenleri (Vercel)
`PERFORMETRE_DEMO=1`, `PERFORMETRE_DEMO_PASSWORD`, `PERFORMETRE_DEMO_OWNER_PASSWORD`, `PERFORMETRE_SECRET_KEY`,
`PERFORMETRE_DATABASE_URL`, `PERFORMETRE_MIGRATION_DATABASE_URL`, `PERFORMETRE_CORS_ORIGINS`, `PERFORMETRE_TRUST_PROXY_HEADERS=true`,
`PERFORMETRE_WORKERS=1`, `PERFORMETRE_DB_POOL_SIZE=3`, `PERFORMETRE_DB_MAX_OVERFLOW=2`, `PORT=8000`.

## Demoda çalışmayanlar
- E-posta gönderimi (SMTP yok) ve yedek hizmeti. İkisi de gerçek sunucuda çalışır.

## Kapatma
Vercel ve Supabase'deki iki projeyi silmek yeterlidir.
