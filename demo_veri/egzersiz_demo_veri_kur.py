"""Sunum için demo verisi: 1 spor hocası, 3 sporcu (+1 onay bekleyen), 3 haftalık plan ve seans geçmişi.
Kullanım: python demo_veri_kur.py <proje_klasoru> <demo_veri_klasoru>
Gerçek veri/ klasörüne dokunmaz; her şey verilen demo klasörüne yazılır."""
import math, os, random, shutil, sqlite3, sys
from collections import Counter
from datetime import datetime, timedelta

proje, hedef = sys.argv[1], sys.argv[2]
if os.path.exists(hedef):
    shutil.rmtree(hedef)
os.makedirs(hedef)
os.environ["EGZERSIZ_VERI"] = hedef
os.environ["FIZYOTERAPIST_KODU"] = "demo"
sys.path.insert(0, proje)
os.chdir(proje)
import pandas as pd
import veritabani as vt
from isleme import SeansSonucu

random.seed(7)
PAROLA = "demo1234"
ESIK = {"squat": (90, 160), "curl": (50, 150), "omuz": (100, 150), "sinav": (90, 160), "kopru": (20, 40)}
UYARI = {"squat": "Gövdeni fazla öne eğme", "curl": "Dirseğini gövdene yakın tut",
         "omuz": "Kolunu omuz hizasından fazla kaldırma", "sinav": "Vücudunu düz tut",
         "kopru": "Ayaklarını kalçana yaklaştır"}


def sonuc_uret(egz, tekrar, hatali_sayisi):
    """Gerçekçi bir açı eğrisi: her tekrar yukarıdan aşağı inip geri çıkan yumuşak bir dalga."""
    asagi, yukari = ESIK[egz]
    fps, kareler, tekrarlar = 15.0, [], []
    hatalilar = set(random.sample(range(tekrar), hatali_sayisi)) if tekrar else set()
    t, durum = 0.0, "yukari"
    for i in range(tekrar):
        sure = random.uniform(2.2, 3.0)
        ust, alt = yukari + random.uniform(4, 12), asagi - random.uniform(4, 14)
        n = int(sure * fps)
        acilar, uyarili = [], i in hatalilar
        for k in range(n):
            aci = ust - (ust - alt) * (1 - math.cos(2 * math.pi * k / n)) / 2 + random.uniform(-1.5, 1.5)
            if aci < asagi:
                durum = "asagi"
            elif aci > yukari:
                durum = "yukari"
            uy = UYARI[egz] if uyarili and 0.3 < k / n < 0.7 else ""
            kareler.append({"zaman_s": round(t + k / fps, 3), "aci": round(aci, 2), "durum": durum, "uyari": uy})
            acilar.append(aci)
        tekrarlar.append({"tekrar": i + 1, "baslangic_s": round(t, 2), "bitis_s": round(t + sure, 2),
                          "sure_s": round(sure, 2), "min_aci": round(min(acilar), 1), "max_aci": round(max(acilar), 1),
                          "hareket_araligi": round(max(acilar) - min(acilar), 1), "hatali": uyarili,
                          "uyarilar": UYARI[egz] if uyarili else ""})
        t += sure
    kdf, tdf = pd.DataFrame(kareler), pd.DataFrame(tekrarlar)
    if tdf.empty:
        tdf = pd.DataFrame(columns=["tekrar", "baslangic_s", "bitis_s", "sure_s", "min_aci", "max_aci",
                                    "hareket_araligi", "hatali", "uyarilar"])
    uyari_sayisi = Counter({UYARI[egz]: int((kdf["uyari"] != "").sum())}) if hatali_sayisi else Counter()
    s = SeansSonucu(egzersiz=egz, asagi_esik=asagi, yukari_esik=yukari, fps=fps, toplam_kare=len(kdf),
                    poz_bulunan_kare=len(kdf), kareler=kdf, tekrarlar=tdf, uyari_sayilari=uyari_sayisi)
    return s


hoca = vt.kullanici_olustur("sumeyra", "Sümeyra Tosun", PAROLA, vt.FIZYOTERAPIST, "demo")
sporcular = {
    "fatma": vt.kullanici_olustur("fatma", "Fatma Aydoğan", PAROLA),
    "zeynep": vt.kullanici_olustur("zeynep", "Zeynep Arslan", PAROLA),
    "emre": vt.kullanici_olustur("emre", "Emre Demir", PAROLA),
}
elif_ = vt.kullanici_olustur("elif", "Elif Şahin", PAROLA)
for ad in sporcular:
    vt.hoca_istegi_gonder(sporcular[ad]["id"], "sumeyra")
    vt.istek_yanitla(hoca["id"], sporcular[ad]["id"], True)
vt.hoca_istegi_gonder(elif_["id"], "sumeyra")  # onay bekleyen istek: hocanın Sporcu istekleri sayfasında görünür

# (egzersiz, günler 0=Pzt, set, hedef tekrar)
BUGUN_NO = datetime.now().weekday()
PLANLAR = {
    # Fatma: biceps curl her gün planında bugün de olacak şekilde; squat diğer günler
    "fatma": [("curl", sorted({0, 2, 4, BUGUN_NO}), 3, 10), ("squat", [g for g in (1, 3) if g != BUGUN_NO], 2, 10)],
    "zeynep": [("omuz", [0, 2, 4], 3, 10), ("curl", [1, 3, 5], 2, 12)],  # omuz rehabilitasyonu
    "emre": [("sinav", [0, 2, 4], 3, 12), ("squat", [1, 3, 5], 3, 15)],  # genel kuvvet
}
# Her sporcunun karakteri: devam olasılığı, başlangıç ve son hafta doğru oranı
KARAKTER = {"fatma": (0.9, 0.62, 0.93), "zeynep": (0.95, 0.75, 0.97), "emre": (0.7, 0.55, 0.78)}

simdi = datetime.now().replace(second=0, microsecond=0)
bugun = simdi.date()
baslangic = datetime.combine(bugun - timedelta(days=bugun.weekday() + 14), datetime.min.time())  # 2 hafta önceki pazartesi

for ad, planlar in PLANLAR.items():
    sid = sporcular[ad]["id"]
    for egz, gunler, setler, tekrar in planlar:
        vt.program_kaydet(hoca["id"], sid, egz, *ESIK[egz], tekrar, 0, gunler=gunler, setler=setler)
# Hocanın kalıcı talimatları (sporcu her antrenmanda görür)
TALIMAT = {("fatma", "curl"): "Dirseğini gövdene yakın tut; kolunu aşağıda tam aç, yukarıda tam bük.",
           ("fatma", "squat"): "Dizlerin ayak uçlarını geçmesin, gövdeni dik tut."}
for (ad, egz), metin in TALIMAT.items():
    p = vt.program_getir(hoca["id"], sporcular[ad]["id"])[egz]
    vt.program_kaydet(hoca["id"], sporcular[ad]["id"], egz, p["asagi"], p["yukari"], p["hedef"], p["sure"],
                      p["gunler"], p["set"], p["dinlenme"], metin)
with sqlite3.connect(vt.VERITABANI) as c:
    c.execute("UPDATE esikler SET olusturma = ?", (baslangic.isoformat(),))
    c.execute("UPDATE program_surumleri SET baslangic = ?", (baslangic.isoformat(),))

son_seans = {}
for ad, planlar in PLANLAR.items():
    sid = sporcular[ad]["id"]
    devam, ilk, son = KARAKTER[ad]
    gun = baslangic.date()
    while gun <= bugun:
        ilerleme = (gun - baslangic.date()).days / 20
        son_hafta = (bugun - gun).days < 7
        if son_hafta or random.random() < devam:  # son hafta hiç kaçırılmasın: seri rozeti görünsün
            saat = datetime.combine(gun, datetime.min.time()) + timedelta(hours=random.choice([8, 9, 18, 19]),
                                                                        minutes=random.choice([0, 10, 25, 40]))
            for egz, gunler, setler, hedef_tekrar in planlar:
                if gun.weekday() not in gunler:
                    continue
                kac_set = setler
                if gun == bugun:
                    kac_set = 1 if ad == "fatma" else 0  # Fatma bugünkü 2 curl setini canlı gösterimde yapacak
                for s in range(kac_set):
                    if saat > simdi:
                        break
                    tekrar = hedef_tekrar if random.random() < 0.85 else hedef_tekrar - random.randint(2, 4)
                    oran = ilk + (son - ilk) * ilerleme + random.uniform(-0.08, 0.08)
                    hatali = max(0, min(tekrar, round(tekrar * (1 - oran))))
                    kayit = vt.seans_kaydet(sid, sid, sonuc_uret(egz, tekrar, hatali), "Canlı kamera", tarih=saat)
                    son_seans[ad] = kayit["no"]
                    if s == kac_set - 1 and random.random() < 0.5:
                        vt.geri_bildirim_kaydet(sid, kayit["no"], random.randint(4, 7), 0)
                    saat += timedelta(minutes=random.randint(4, 7))
                saat += timedelta(minutes=5)
        gun += timedelta(days=1)

# Hocanın okuyacağı birkaç anlamlı geri bildirim ve not
vt.geri_bildirim_kaydet(sporcular["fatma"]["id"], son_seans["fatma"], 6, 1, "Son tekrarlarda sağ dirseğimde hafif sızı oldu")
vt.seans_notu_kaydet(hoca["id"], son_seans["fatma"], "Dirseğini gövdene yakın tut; sızı artarsa ağırlığı azalt, dinlenmeyi uzun tut.")
vt.geri_bildirim_kaydet(sporcular["emre"]["id"], son_seans["emre"], 9, 0, "Şınavın son setinde zorlandım")
vt.seans_notu_kaydet(hoca["id"], son_seans["emre"], "Kalçanı düşürme, gerekirse dizlerin yerde yap.")
print("hazir")
