# Performetre terim sözlüğü

Yeni metin eklerken ya da çeviri düzeltirken bu tabloya uyun. Kaynak dil Türkçedir (`messages/tr.json`);
bütün diller aynı anahtarları ve aynı ICU yer tutucularını taşır (`pnpm --filter @performetre/i18n test`).

## Kurallar

- **Hitap:** resmî (TR "siz", DE "Sie", FR "vous", ES "usted", RU "Вы"). Arapçada tekil eril hitap standarttır.
- **Veli dili** (CLAUDE.md): aralık dili, sınıf etiketi yok, yargılayıcı cümle yok. Çeviride de "zayıf/kötü/başarısız sporcu"
  gibi karşılıklar kullanılmaz.
- **Çoğul:** ICU `plural`. `other` her dilde zorunlu; Rusça (one/few/many/other) ve Arapça (zero/one/two/few/many/other)
  için bütün kategoriler yazılır — test denetler. `=0` ayrı cümle ister ("arşivde yok").
- **Rakamlar:** Arapçada Latin rakamları (`ar-u-nu-latn`): ölçüm verisi tablolarda karışmasın.
- **Kod, e-posta, kulüp kısa kodu, istek kimliği:** çevrilmez; RTL sayfada `dir="ltr"` ile gösterilir.
- **Marka:** "Performetre" hiçbir dilde çevrilmez veya harf çevirisi yapılmaz.

## Terimler

| TR | EN | DE | FR | ES | RU | AR |
|---|---|---|---|---|---|---|
| Sporcu | Athlete | Athlet/in | Athlète | Deportista | Спортсмен | رياضي |
| Kulüp | Club | Verein | Club | Club | Клуб | نادٍ |
| Sistem yöneticisi | System administrator | Systemadministrator | Administrateur système | Administrador del sistema | Системный администратор | مدير النظام |
| Kulüp yöneticisi | Club administrator | Vereinsadministrator | Administrateur du club | Administrador del club | Администратор клуба | مدير النادي |
| Antrenör | Coach | Trainer | Entraîneur | Entrenador | Тренер | مدرب |
| Veli | Parent | Elternteil | Parent | Padre, madre o tutor | Родитель | ولي الأمر |
| Ölçüm oturumu (test günü) | Testing session | Testtermin | Séance de tests | Sesión de evaluación | Сессия тестирования | جلسة القياس |
| Oturum (giriş) | Session | Sitzung | Session | Sesión | Сеанс | جلسة |
| Oturum açmak | Sign in | Anmelden | Se connecter | Iniciar sesión | Войти | تسجيل الدخول |
| Test kataloğu | Test catalogue | Testkatalog | Catalogue de tests | Catálogo de pruebas | Каталог тестов | دليل الاختبارات |
| Norm | Norm | Normwert | Norme | Norma | Норма | معيار |
| Persentil | Percentile | Perzentil | Centile | Percentil | Перцентиль | المئين |
| Denetim kaydı | Audit log | Prüfprotokoll | Journal d'audit | Registro de auditoría | Журнал аудита | سجل التدقيق |
| Kulüpler arası karşılaştırma | Cross-club comparison | Vereinsübergreifender Vergleich | Comparaison entre clubs | Comparación entre clubes | Сравнение между клубами | المقارنة بين الأندية |
| Arşivle | Archive | Archivieren | Archiver | Archivar | В архив | أرشفة |
| Geçici parola | Temporary password | Vorläufiges Passwort | Mot de passe temporaire | Contraseña temporal | Временный пароль | كلمة مرور مؤقتة |
| Faz | Phase | Phase | Phase | Fase | Этап | المرحلة |

Not: "Oturum" Türkçede hem giriş oturumu hem ölçüm oturumu için kullanılıyor; diğer dillerde bu ikisi **ayrı** terimlerdir
(ör. EN *session* ≠ *testing session*, RU *сеанс* ≠ *сессия тестирования*). Yeni metinde hangisinin kastedildiğini anahtar adında belirtin.
