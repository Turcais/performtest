# Performetre — kurulum ve işletim

Sunucu özellikleri: `SUNUCU_GEREKSINIMLERI.md`. Aşağıdaki adımlar Ubuntu 24.04 içindir. Docker yığını deneme
ortamında (Caddy ve sertifika dışında) kurulup denendi; gerçek sunucuda ilk kurulumda bu belge sırayla izlenip düzeltilecek.

## 1. Sunucuyu hazırlama
1. DNS'te alan adının A kaydını sunucunun IP'sine yöneltin (sertifika bundan sonra alınır).
2. Güvenlik güncellemeleri kendiliğinden kurulsun:
   ```bash
   sudo apt update && sudo apt -y upgrade && sudo apt -y install unattended-upgrades git
   ```
3. Docker Engine ve Compose eklentisini Docker'ın resmî Ubuntu belgesindeki adımlarla kurun.
4. SSH anahtarınızla girebildiğinizi **ikinci bir pencerede** doğruladıktan sonra `/etc/ssh/sshd_config.d/` altında
   `PasswordAuthentication no` ayarlayın.
5. Güvenlik duvarını barındırma firmasının panelinden kurun: 80/TCP, 443/TCP, 443/UDP herkese; 22/TCP yalnız kendi IP'nize.
   (Docker, sunucudaki `ufw` kurallarını atlayabilir; bu yüzden firma panelindeki duvar esas alınır.)

## 2. İlk kurulum
Depoyu sunucuya alın, `deploy/.env.example` dosyasını `deploy/.env` olarak kopyalayıp doldurun:

```bash
cd deploy && cp .env.example .env && chmod 600 .env
```

- `PERFORMETRE_SECRET_KEY`: `openssl rand -base64 48`
- Dört veritabanı parolası, her biri ayrı: `openssl rand -hex 32`
- `.env`'in bir kopyasını parola yöneticisinde saklayın: anahtar kaybolursa iki adımlı doğrulama ve SMTP parolası çözülemez.

```bash
docker compose up -d --build
```
```bash
docker compose ps
```
`migrate` ve `backup-init` "exited (0)", ötekiler "healthy"/"running" olmalı. Sonra ilk yönetici:

```bash
docker compose run --rm api python -m performetre_api.cli create-superadmin --email admin@kurum.org --name "Ad Soyad"
```

## 3. Yayından önce denetim listesi
- [ ] `https://alan-adı` açılıyor, `http://` HTTPS'e geçiyor, sertifika geçerli
- [ ] Yönetici girişi ve iki adımlı doğrulama; kurtarma kodları saklandı
- [ ] *Sistem → Sağlık* bütün satırlar iyi
- [ ] *Sistem → E-posta* → "Deneme gönder" gelen kutusuna düştü (istenmeyen klasörüne değil)
- [ ] Denetim kaydında IP adresi kendi adresiniz (`172.…` gibi iç adres görünüyorsa vekil ayarı yanlıştır)
- [ ] Veli raporu PDF olarak iniyor; Arapça rapor düzgün
- [ ] *Sistem → Yedekler* → "Şimdi yedek al" başarılı; geri yükleme denemesi yapıldı (madde 5, `--swap` olmadan)
- [ ] Dışarıdan yalnız 80 ve 443 açık; 5432, 8000, 3000 kapalı
- [ ] Eski Flask yayını kapatıldı
- [ ] KVKK: aydınlatma metni, açık rıza, barındırma firmasıyla veri işleme sözleşmesi hazır

## 4. Güncelleme
Önce ekrandan yedek alın, sonra:

```bash
git pull && cd deploy && docker compose up -d --build
```
Veritabanı göçleri kendiliğinden uygulanır. Bir şey ters giderse yedekten dönün (madde 5) ve önceki sürüme geçin.

## 5. Yedek ve geri yükleme
Günlük yedek kendiliğinden alınır. **Sunucu dışına kopyalama sizin sorumluluğunuzdadır.** Yedekleri sunucudaki bir klasöre çıkarma:

```bash
docker compose cp backup:/backups ./yedek-kopya
```
Klasörü şifreli bir ortama taşıyın ve sunucudaki kopyayı silin. Geri yükleme:

```bash
docker compose stop web api backup
```
```bash
docker compose run --rm restore
```
```bash
docker compose run --rm restore <dosya adı>
```
Son komut yalnız dener, canlı veriye dokunmaz. Yerine koymak için sonuna `--swap` ekleyin, ardından:

```bash
docker compose up -d
```

## 6. Düzenli bakım
| Sıklık | İş |
|---|---|
| Her gün | *Sistem → Sağlık* (yedek, disk) |
| Her hafta | Yedeği sunucu dışına kopyalama; denetim kaydında olağandışı giriş |
| Her ay | `docker compose build --pull` ve `docker compose up -d` (işletim sistemi yamaları); `docs/GUVENLIK.md` taramaları |
| Üç ayda bir | Geri yükleme denemesi; ayrılan kullanıcıların hesapları |

## 7. Sorun giderme
```bash
docker compose logs --tail=100 api
```
- **Site açılmıyor**: `docker compose ps`; `caddy` günlüğünde sertifika hatası varsa DNS ve 80. kapı.
- **API başlamıyor**: günlükte "Güvensiz üretim yapılandırması" ya da "Güvensiz veritabanı rolü" yazar; `.env`'i düzeltin.
- **Yöneticinin telefonu kayboldu**: `docker compose run --rm api python -m performetre_api.cli reset-mfa --email ...`
- **Hesap kilitlendi**: 15 dakika bekleyin.

## 8. Güvenlik olayı
1. Hesap ele geçirildiyse: *Kullanıcılar* → pasifleştir (oturumları kapanır), sonra parola sıfırla.
2. Sunucudan kuşku varsa: `docker compose stop caddy` (site kapanır, veri ve günlükler durur).
3. Denetim kaydını dışa aktarın, günlükleri saklayın; hiçbir şeyi silmeyin.
4. Kişisel veri sızdıysa KVKK bildirimi gerekir (Kurul'a 72 saat içinde); hukuk danışmanına hemen haber verin.
