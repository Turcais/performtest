# Performetre — sunucu gereksinimleri

Barındırma firmasına ya da bilgi işlem birimine olduğu gibi iletilebilir. Web sitesi, API, veritabanı ve ileride mobil
uygulama **aynı sunucuyu** kullanır: mobil uygulama ayrı bir sunucu istemez, aynı alan adındaki API'ye bağlanır.

Donanım değerleri başlangıç önerisidir; yük testiyle henüz ölçülmedi (Faz 6). Sunucu sonradan büyütülebilir olmalı.

## Sunucu

| | En az (deneme) | Önerilen (yayın) |
|---|---|---|
| Tür | Sanal sunucu (VPS/VDS), tam yönetici (root) yetkisi | aynı |
| İşletim sistemi | Ubuntu Server 24.04 LTS, 64 bit (x86_64) | aynı |
| İşlemci | 2 vCPU | 4 vCPU |
| Bellek | 4 GB | 8 GB |
| Disk | 40 GB SSD | 100 GB SSD/NVMe |
| Ağ | Sabit genel IPv4 | aynı, 100 Mbit/sn ve üstü |

Paylaşımlı (cPanel tipi) barındırma **uygun değildir**: sistem Docker ile çalışır. PostgreSQL, Python ya da Node'un
sunucuya ayrıca kurulması gerekmez, hepsi kapsayıcıların içindedir.

## Sunucuda kurulu olacaklar
- Docker Engine ve Docker Compose eklentisi
- Git (kurulum ve güncelleme için)

## Ağ ve güvenlik duvarı

| Yön | Kapı | Amaç |
|---|---|---|
| Gelen | 80/TCP | Sertifika alma, HTTPS'e yönlendirme |
| Gelen | 443/TCP ve 443/UDP | Site, API ve mobil uygulama |
| Gelen | 22/TCP | SSH; yalnız yöneticinin IP adresine açık, parola yerine anahtarla |
| Giden | 443/TCP | İmajlar, güncellemeler, Let's Encrypt |
| Giden | 587 ya da 465/TCP | E-posta (SMTP); bazı firmalar kapalı tutar, açtırılmalı |

Başka kapı açılmaz; veritabanı dışarıdan erişilebilir olmamalıdır.

## Alan adı ve sertifika
- Bir alan adı ya da alt alan adı (ör. `app.kurum.org`); DNS'te sunucunun IP'sine **A kaydı**.
- SSL sertifikası satın alınmaz: Let's Encrypt sertifikası kendiliğinden alınır ve yenilenir.

## E-posta
Davet e-postaları için bir SMTP hesabı: sunucu adı, kapı, kullanıcı adı, parola, gönderen adresi. TLS ya da STARTTLS
zorunludur. Gönderen alan adında SPF ve DKIM kayıtları olmalı (yoksa iletiler istenmeyene düşer).

## Yedek
- Sistem her gün veritabanı yedeği alır, ama dosyalar aynı sunucudadır ve şifresizdir. Sunucu dışında, erişimi sınırlı
  ve şifreli ayrı bir yedek alanı (başlangıçta 50 GB) gerekir. Dışarı kopyalama henüz otomatik değildir.
- Firma sunduğu takdirde haftalık sunucu görüntüsü (snapshot) de alınmalı.

## Verinin yeri
Sistem çocukların kişisel verilerini ve ölçümlerini tutar. Sunucunun ve yedeklerin Türkiye'de olması yurt dışına
aktarım konusunu ortadan kaldırır. KVKK yükümlülükleri (aydınlatma, açık rıza, firma ile veri işleme sözleşmesi) için
kurumun hukuk danışmanına başvurun.

## Kurulumdan önce istenecekler
1. Sunucunun IP adresi ve SSH erişimi (anahtarla)
2. Alan adı ve DNS'i düzenleyebilecek kişi
3. Sertifika bildirimleri için bir e-posta adresi
4. SMTP bilgileri
5. İlk sistem yöneticisinin adı ve e-postası
6. Yedeklerin kopyalanacağı yer

Parolalar e-posta ya da sohbetle gönderilmez; sunucudaki `.env` dosyasına doğrudan yazılır.
Kurulum adımları: `docs/YOL_HARITASI.md` §6.

## Mobil uygulama (sonraki aşama, ayrı bütçe)
Sunucuya ek bir şey gerekmez. Yayınlamak için kurum adına Apple Developer ve Google Play geliştirici hesapları açılır.
