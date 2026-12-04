"""
Regresyonun örnek verisi: 5 örnek sporcu (Ece K, Mert T, Ali Y, Ayşe D, Can B) ve 24 sporculuk havuz.

araclar/reg.py (eski yol) ve Performetre API'nin motor köprüsü testi (yeni yol) AYNI veriyi kullanır.
"""

ORNEK_SPORCULAR = ["Ece K", "Mert T", "Ali Y", "Ayşe D", "Can B"]


def ornek_veri():
    """(sporcular, test_sonuclari) — sporcular.xlsx ve test_sonuclari.xlsx satırları (sözlük listeleri)."""
    sp = [dict(Ad="Ece", Soyad="K", Yaş=10, Cinsiyet="Kadın", **{"Doğum Tarihi": "15.04.2016", "Boy (cm)": 140, "Kilo (kg)": 33, "Spor Dalı": "Genel/Yok"}),
          dict(Ad="Mert", Soyad="T", Yaş=9, Cinsiyet="Erkek", **{"Doğum Tarihi": "02.11.2016", "Boy (cm)": 135, "Kilo (kg)": 30, "Spor Dalı": "Futbol"}),
          dict(Ad="Ali", Soyad="Y", Yaş=24, Cinsiyet="Erkek", **{"Boy (cm)": 178, "Kilo (kg)": 80, "Spor Dalı": "Güreş (Serbest)"}),
          dict(Ad="Ayşe", Soyad="D", Yaş=22, Cinsiyet="Kadın", **{"Boy (cm)": 165, "Kilo (kg)": 58, "Spor Dalı": "Voleybol"}),
          dict(Ad="Can", Soyad="B", Yaş=13, Cinsiyet="Erkek", **{"Boy (cm)": 158, "Kilo (kg)": 47, "Spor Dalı": "Judo"})]
    o = dict(Kategori="-", Batarya="-", Branş="-", Notlar="", Oturum="", Yer="", Uygulayıcı="")
    ts = []
    for ad, yas, tarih, test, deg in [
        ("Ece K", 10, "01.03.2026", "20m Sürat (TSYT)", {"Süre (sn)": 4.6}), ("Ece K", 10, "01.09.2026", "20m Sürat (TSYT)", {"Süre (sn)": 4.4}),
        ("Ece K", 10, "01.09.2026", "Dikey Sıçrama (TSYT, kollar serbest)", {"Deneme 1 (cm)": 24, "Deneme 2 (cm)": 26, "En İyi Değer (cm)": 26}),
        ("Ece K", 10, "01.09.2026", "Boy ve Vücut Ağırlığı (TSYT)", {"Boy (cm)": 140, "Vücut Ağırlığı (kg)": 33}),
        ("Mert T", 9, "01.03.2026", "Flamingo Denge Testi", {"Düşme Sayısı (1 dk)": 6}), ("Mert T", 9, "01.09.2026", "Flamingo Denge Testi", {"Düşme Sayısı (1 dk)": 4}),
        ("Mert T", 9, "01.09.2026", "Esneklik (Uzan Eriş) — TSYT", {"Deneme 1 (cm)": 20, "Deneme 2 (cm)": 22, "En İyi Değer (cm)": 22}),
        ("Mert T", 9, "01.09.2026", "El Kavrama Kuvveti (TSYT)", {"Sağ El (kg)": 14, "Sol El (kg)": 13}),
        ("Ali Y", 24, "01.05.2026", "Sargent Dikey Sıçrama Testi (Duvar)", {"Ayakta Erişim (cm)": 225, "Sıçrama Erişimi — Deneme 1 (cm)": 270, "Sıçrama Yüksekliği — En İyi (cm)": 45}),
        ("Ali Y", 24, "01.09.2026", "Sargent Dikey Sıçrama Testi (Duvar)", {"Ayakta Erişim (cm)": 225, "Sıçrama Erişimi — Deneme 1 (cm)": 277, "Sıçrama Yüksekliği — En İyi (cm)": 52}),
        ("Ali Y", 24, "01.09.2026", "1RM Squat (Arka Çömelme)", {"1RM Squat (kg)": 150, "Rölatif Squat (kg/kg)": 1.875}),
        ("Ali Y", 24, "01.09.2026", "Barfiks (Pull-Up) — Maksimum Tekrar (Genel)", {"Barfiks (tekrar)": 14}),
        ("Ayşe D", 22, "01.09.2026", "Sargent Dikey Sıçrama Testi (Duvar)", {"Ayakta Erişim (cm)": 210, "Sıçrama Erişimi — Deneme 1 (cm)": 248, "Sıçrama Yüksekliği — En İyi (cm)": 38}),
        ("Ayşe D", 22, "01.09.2026", "Yo-Yo IR1 (Genel)", {"Son Seviye": 15, "Son Tekrar": 4}),
        ("Can B", 13, "01.02.2026", "30m Sprint", {"Deneme 1 (sn)": 5.1, "En İyi Süre (sn)": 5.1, "Hız (m/s)": 5.88}),
        ("Can B", 13, "01.08.2026", "30m Sprint", {"Deneme 1 (sn)": 4.9, "En İyi Süre (sn)": 4.9, "Hız (m/s)": 6.12}),
        ("Can B", 13, "01.08.2026", "Mekik (Sit-Up) — 1 Dakika (Genel)", {"Mekik (tekrar)": 38})]:
        ts.append({**o, "Sporcu": ad, "Test Yaşı": yas, "Tarih": tarih, "Test": test, **deg})
    for i in range(24):                                     # havuz: 12-13 yaş erkek 30m sprint (Can için n ≥ 20)
        sp.append(dict(Ad=f"H{i}", Soyad="Z", Yaş=13, Cinsiyet="Erkek")); ts.append({**o, "Sporcu": f"H{i} Z", "Test Yaşı": 13, "Tarih": "01.08.2026", "Test": "30m Sprint", "En İyi Süre (sn)": 4.6 + i * 0.04})
    return sp, ts
