"""Regresyon: 5 örnek sporcu — hesap, norm, rapor verisi ve raporların gelişim/konum dışındaki HTML'i."""
import sys, os, json, re, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
from yukle import yukle
uyg, cikti = sys.argv[1], sys.argv[2]
d = os.path.dirname(os.path.abspath(cikti)) + "/calis_" + os.path.basename(cikti).split('.')[0]
os.makedirs(d, exist_ok=True); os.chdir(d)
from reg_veri import ornek_veri
sp, ts = ornek_veri()
pd.DataFrame(sp).to_excel("sporcular.xlsx", index=False); pd.DataFrame(ts).to_excel("test_sonuclari.xlsx", index=False)
g = yukle(uyg)

def temiz(x):
    if isinstance(x, float):
        return None if x != x else round(x, 9)
    if isinstance(x, dict):
        return {str(k): temiz(v) for k, v in x.items() if k != "birim"}
    if isinstance(x, (list, tuple)):
        return [temiz(v) for v in x]
    if hasattr(x, "item"):
        return temiz(x.item())
    return x if isinstance(x, (int, str, bool, type(None))) else repr(x)

def html_kes(h):
    h = re.sub(r"<style.*?</style>", "", h, flags=re.S)
    h = re.sub(r"<h2>Kendi gelişimi</h2>.*?(?=<h2>Bu bilgiyi okurken</h2>)", "", h, flags=re.S)
    h = re.sub(r"<h2>Kendi gelişimi ve grup içi konum</h2>.*?(?=<h2>7\. )", "", h, flags=re.S)
    return h

sonuc = {}
for s in ["Ece K", "Mert T", "Ali Y", "Ayşe D", "Can B"]:
    v = g["rapor_verisi"](s)
    r = {k: temiz(v[k]) for k in ("zp", "esl", "bilesikler", "testler", "normsuz", "sinirlar", "kaynaklar", "puan")}
    r["gelisim"] = [temiz({k: x[k] for k in ("test", "degisken", "olcumler", "fark", "yuzde", "yon", "iyi_yonde", "ilk")}) for x in v["gelisim"]]
    r["konum"] = [temiz({k: x.get(k) for k in ("durum", "n", "deger", "ortalama", "degerler", "yuzdelik", "ceyrek", "p10", "p90", "bant", "yon")}) for x in v["konum"]]
    r["veli"] = html_kes(g["veli_raporu_html"](v)); r["antrenor"] = html_kes(g["antrenor_raporu_html"](v))
    sonuc[s] = r
df = pd.read_excel("test_sonuclari.xlsx")
spd = {f"{a['Ad']} {a['Soyad']}": a for a in sp}
nd = []
for _, row in df.iterrows():
    b = spd[row["Sporcu"]]
    vals = {k: row[k] for k in df.columns if k not in ("Sporcu", "Test", "Tarih", "Kategori", "Batarya", "Branş", "Notlar", "Oturum", "Yer", "Uygulayıcı", "Test Yaşı") and pd.notna(row[k])}
    nd.append(temiz([row["Test"], g["turetilmis_degerler"](row["Test"], {k: str(v) for k, v in vals.items()}, b, b.get("Kilo (kg)", 0) or 0),
                     {k: [g["normatif_degerlendir"](k, v, b["Cinsiyet"], b.get("Spor Dalı", "Genel/Yok"), row["Test"], yas=row["Test Yaşı"]),
                          g["yas_persentil_bul"](row["Test"], k, row["Test Yaşı"], b["Cinsiyet"], v)] for k, v in vals.items()}]))
sonuc["_hesap"] = nd
json.dump(sonuc, open(cikti, "w"), ensure_ascii=False, indent=0, sort_keys=True, default=str)
print("yazıldı", cikti, sum(len(json.dumps(v, default=str)) for v in sonuc.values()))
