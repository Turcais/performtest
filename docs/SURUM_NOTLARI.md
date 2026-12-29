# Performetre — sürüm notları

## Üç boyutlu sporcu (30 Aralık 2026 — web ve mobil)
- Test görsellerindeki çizim figürün yerini gerçek oranlı, giyimli, üç boyutlu bir sporcu aldı (yüz, saç, el parmakları, gölge); 167 testin hepsinde
- Çömelme, koşu, sıçrama, tekme, şınav, halter, kürek, bisiklet ve güreş/judo aynı ölçüm anlarını gösterir; eller barı kavrar, şınavda avuç yerde, yumruk testlerinde el kapalı
- Yüzücüler mayo, bone ve çıplak ayakla; suyun altı suyun içinden görünür
- Judo ve güreşte atılan sporcunun eli artık minderin altına girmez
- CMJ görsellerinde eller bütün hareket boyunca kalçada (protokoldeki gibi)
- Kulaç uzunluğunda ölçü oku gerçek parmak uçları arasında
- Hareket bitince düğme "Hareketi oynat"a döner ve baştan başlatır
- Eski tarayıcıda, çok yavaş bağlantıda ya da telefonda internet yokken düz çizim gösterilir

## Kamerayla ölçüm (30 Aralık 2026 — web ve mobil, deneme aşamasında)
- **Tekrar sayımı:** şınav, mekik ve barfiks canlı kamerayla sayılır; süreli testte 3-2-1 geri sayımından sonra süre kendiliğinden başlar ve biter. Yarım hareket sayılmaz, kaç tane olduğu yazılır
- **Dikey sıçrama:** telefonun ağır çekim videosundan havada kalma süresi bulunur; kalkış ve iniş kareleri önerilir, antrenör kare kare denetleyip onaylar
- Görüntü yalnız cihazda işlenir; kaydedilmez, sunucuya gönderilmez. Sayı antrenör onaylamadan kayda geçmez, gerekirse düzeltilir
- Kamerayla ölçülen değerin yanında "Kamera" işareti durur; değer sonradan elle değişirse işaret kalkar
- Yönetici özelliği Sistem → Özellikler'den kapatabilir

## Gerçekçi hareket görselleri (30 Aralık 2026 — web ve mobil)
- Test kataloğundaki bütün hareketli görsellerde çöp adam yerine insan figürü: ten, saç, giysi, ayakkabı; doğru oranlı gövde, kol ve bacak
- Hareketler eklemlerden döner: koşuda basan ayak yerinde kalır, topuk kalkar, kollar bacaklarla ters salınır; diz ve dirsek ters bükülmez
- Yüzme ve su testlerinde bone ve çıplak ayak; omuz esneklik testinde figür arkadan görünür; güreş ve judoda eller rakibin üstünde
- Halterde bar artık gövdenin önünden yükselir, omuz rotasyonunda sopa elden ayrılmaz, mekikte eller ensede kalır
- Açık ve koyu temaya uygun; "hareketi azalt" tercihinde durağan çizim

## Gelişim eğrisi (29 Aralık 2026 — web, mobil ve raporlar)
- Sonuçlar ekranında sporcunun bütün ölçümleri, yaşına ve cinsiyetine göre yayımlanmış normun P10–P90 aralığı üstünde tek grafikte; ölçüm seçilince o günkü yaş, değer ve aralıktaki yeri cümleyle okunur, norm kaynağı yazılır
- Veli ve antrenör raporundaki gelişim grafikleri de aynı aralığın üstünde (7 dil, PDF dahil)
- Aralık her yaşta o yaşın kendi normudur; norm yoksa aralık çizilmez. Doğum tarihi gerekir, normu olmayan testlerde eğri çizilmez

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
