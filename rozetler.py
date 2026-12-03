"""
Rozetler ve antrenman serisi (Duolingo tarzı seviyeli başarımlar).

Her rozetin 3 seviyesi vardır; sayı bir sonraki eşiği geçince seviye atlar.
Sporcunun kayıtlı seanslarından hesaplanır, ayrı tablo tutulmaz: seans silinirse ilerleme de geri gider.
Seans kaydı: {"egzersiz", "saat" ("gg.aa.yyyy ss:dd"), "toplam_tekrar", "dogru_orani", ...}
Rozetler, hocanın programına göre her sporcu için ulaşılabilir olacak şekilde seçildi
(ör. tek seansta 30 tekrar gibi, programın hedefi izin vermeyen koşullar yok).
"""
from datetime import date, datetime, timedelta

GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
VARSAYILAN_HEDEF = 10  # programda hedef yoksa "hedefe ulaşmak" için gereken tekrar


def _tarih(kayit):
    return datetime.strptime(kayit["saat"], "%d.%m.%Y %H:%M")


def _dogru_tekrar(kayit):
    return round(kayit["toplam_tekrar"] * kayit["dogru_orani"] / 100)


def seriler(seanslar, bugun=None):
    """(şu anki seri, en uzun seri): art arda antrenman yapılan gün sayısı.
    Şu anki seri bugün ya da dün biten seridir; bugün henüz antrenman yoksa seri bozulmuş sayılmaz."""
    gunler = sorted({_tarih(k).date() for k in seanslar})
    if not gunler:
        return 0, 0
    en_uzun = uzunluk = 1
    for onceki, sonraki in zip(gunler, gunler[1:]):
        uzunluk = uzunluk + 1 if sonraki - onceki == timedelta(days=1) else 1
        en_uzun = max(en_uzun, uzunluk)
    bugun = bugun or date.today()
    if gunler[-1] < bugun - timedelta(days=1):
        return 0, en_uzun
    return uzunluk, en_uzun


def hafta_seridi(seanslar, bugun=None):
    """Bu haftanın 7 günü: [{"gun": "Pzt", "yapildi", "bugun", "gelecek"}, ...]"""
    bugun = bugun or date.today()
    pazartesi = bugun - timedelta(days=bugun.weekday())
    yapilan = {_tarih(k).date() for k in seanslar}
    return [{"gun": GUNLER[i], "yapildi": pazartesi + timedelta(days=i) in yapilan,
             "bugun": pazartesi + timedelta(days=i) == bugun, "gelecek": pazartesi + timedelta(days=i) > bugun}
            for i in range(7)]


def _hedefe_ulasti(kayit, program, surumler=None):
    """Seans, O GÜN geçerli olan plandaki tekrar hedefine ulaştı mı (plan sürümü yoksa şu anki program)."""
    if surumler and kayit["egzersiz"] in surumler:
        from plan import surum_bul
        s = surum_bul(surumler[kayit["egzersiz"]], _tarih(kayit).date())
        hedef = (s["hedef"] if s else 0) or VARSAYILAN_HEDEF
    else:
        hedef = (program or {}).get(kayit["egzersiz"], {}).get("hedef") or VARSAYILAN_HEDEF
    return kayit["toplam_tekrar"] >= hedef


# kod, ad, seviye eşikleri, açıklama kalıbı ({n}: sıradaki eşik)
TANIMLAR = [
    ("seri", "Alev", (3, 7, 30), "Planlı {n} antrenman gününü kaçırmadan tamamla"),
    ("sadik", "Sadık sporcu", (5, 20, 60), "Toplam {n} farklı günde antrenman yap"),
    ("hedef", "Hedef avcısı", (1, 10, 30), "Programdaki tekrar hedefine {n} seansta ulaş"),
    ("tekrar", "Tekrar makinesi", (50, 250, 1000), "Toplam {n} doğru tekrar yap"),
    ("form", "Form ustası", (3, 15, 50), "{n} seansı %90 ve üstü doğru formla bitir"),
    ("kusursuz", "Kusursuz", (1, 5, 20), "{n} seansı hiç hatasız bitir (en az 5 tekrar)"),
]


def seri_hesapla(seanslar, surumler=None, bugun=None):
    """(şu anki, en uzun) seri. Programı olan sporcuda plana göre (dinlenme günleri bozmaz),
    programı olmayanda art arda antrenman yapılan günlere göre."""
    bugun = bugun or date.today()
    if surumler:
        from plan import plan_serisi
        return plan_serisi(surumler, seanslar, bugun)
    return seriler(seanslar, bugun)


def _degerler(seanslar, program, bugun, surumler=None):
    _, en_uzun = seri_hesapla(seanslar, surumler, bugun)
    return {
        "seri": en_uzun,
        "sadik": len({_tarih(k).date() for k in seanslar}),
        "hedef": sum(_hedefe_ulasti(k, program, surumler) for k in seanslar),
        "tekrar": sum(_dogru_tekrar(k) for k in seanslar),
        "form": sum(k["toplam_tekrar"] >= 5 and k["dogru_orani"] >= 90 for k in seanslar),
        "kusursuz": sum(k["toplam_tekrar"] >= 5 and k["dogru_orani"] >= 100 for k in seanslar),
    }


def rozetler(seanslar, program=None, bugun=None, surumler=None):
    """[{"kod", "ad", "aciklama", "seviye" (0-3), "deger", "hedef", "tamam"}, ...]
    hedef: sıradaki seviyenin eşiği (son seviyedeyse son eşik); tamam: 3. seviye bitti."""
    degerler = _degerler(seanslar, program, bugun or date.today(), surumler)
    sonuc = []
    for kod, ad, esikler, kalip in TANIMLAR:
        deger = degerler[kod]
        seviye = sum(deger >= e for e in esikler)
        hedef = esikler[min(seviye, len(esikler) - 1)]
        tamam = seviye == len(esikler)
        sonuc.append({"kod": kod, "ad": ad, "seviye": seviye, "deger": deger, "hedef": hedef, "tamam": tamam,
                      "aciklama": "Bütün seviyeler tamamlandı!" if tamam else kalip.format(n=hedef)})
    return sonuc


def kazanilanlar(seanslar, program=None, bugun=None, surumler=None):
    """Kazanılmış rozet seviyeleri {(kod, seviye), ...} (yeni seviye bildirimini bulmak için)."""
    return {(r["kod"], s) for r in rozetler(seanslar, program, bugun, surumler) for s in range(1, r["seviye"] + 1)}
