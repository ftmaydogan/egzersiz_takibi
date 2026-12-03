"""
Haftalık antrenman planı: spor hocasının programından (gün + set × tekrar) ve sporcunun seanslarından
hangi gün ne yapılacağını, ne kadarının yapıldığını, plan serisini ve lig puanını hesaplar.
Arayüzden bağımsızdır.

Plan sürümleri (veritabani.program_surumleri): {egz: [{"baslangic" (datetime), "gunler" [0..6], "set", "hedef"}]}
Hoca planı değiştirdiğinde yeni sürüm açılır; geçmiş bir gün, o gün geçerli olan sürüme göre değerlendirilir.
gunler boşsa egzersiz o andan itibaren programda değildir.

Bir set = programdaki tekrar hedefine ulaşan bir seans (hedef 0 ise en az 1 tekrarlı her seans).
Hedefe ulaşmayan seans "yarım set" sayılır: plana eklenmez ama gösterilir.
"""
from datetime import datetime, timedelta

GUN_KISA = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
GUN_UZUN = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
SET_PUANI, FORM_BONUSU = 10, 5   # lig: plandaki her tamamlanan set ve %90+ doğru formla yapılan set
PROGRAMSIZ_GUNLUK_SET = 3        # programı olmayan sporcuda egzersiz başına günde en fazla sayılan set


def gun_metni(gunler):
    """[0, 2, 4] -> "Pzt, Çar, Cum"; bilinen kalıplar adıyla yazılır."""
    gunler = sorted(gunler)
    if gunler == list(range(7)):
        return "Her gün"
    if gunler == list(range(5)):
        return "Hafta içi"
    if gunler == [5, 6]:
        return "Hafta sonu"
    return ", ".join(GUN_KISA[g] for g in gunler)


def set_metni(p):
    """"3 × 10 tekrar", "3 set" ya da "10 tekrar"."""
    if p["hedef"]:
        return f"{p['set']} × {p['hedef']} tekrar" if p["set"] > 1 else f"{p['hedef']} tekrar"
    return f"{p['set']} set"


def _tarih(kayit):
    return datetime.strptime(kayit["saat"], "%d.%m.%Y %H:%M")


def surum_bul(surumler_egz, gun):
    """O günün sonunda geçerli olan sürüm (planda yoksa None)."""
    gecerli = None
    for s in surumler_egz:
        if s["baslangic"].date() <= gun:
            gecerli = s
    return gecerli if gecerli and gecerli["gunler"] else None


def _gunun_seanslari(seanslar, egz, gun):
    return [k for k in seanslar if k["egzersiz"] == egz and _tarih(k).date() == gun]


def gun_plani(surumler, seanslar, gun):
    """Bir günün planı: [{"egz", "set", "hedef", "yapilan", "yarim"}, ...] (planlı egzersiz yoksa boş).
    yapilan: hedefe ulaşan set (en fazla planlanan kadar); yarim: hedefe ulaşmayan seans sayısı."""
    plan = []
    for egz, liste in surumler.items():
        s = surum_bul(liste, gun)
        if not s or gun.weekday() not in s["gunler"]:
            continue
        o_gun = _gunun_seanslari(seanslar, egz, gun)
        tam = sum(1 for k in o_gun if k["toplam_tekrar"] >= max(s["hedef"], 1))
        yarim = sum(1 for k in o_gun if 0 < k["toplam_tekrar"] < max(s["hedef"], 1))
        plan.append({"egz": egz, "set": s["set"], "hedef": s["hedef"], "yapilan": min(tam, s["set"]), "yarim": yarim})
    return plan


def hafta_plani(surumler, seanslar, bugun):
    """Bu haftanın 7 günü: [{"tarih", "gecmis", "bugun", "plan": gun_plani(...)}, ...]"""
    pazartesi = bugun - timedelta(days=bugun.weekday())
    return [{"tarih": g, "gecmis": g < bugun, "bugun": g == bugun, "plan": gun_plani(surumler, seanslar, g)}
            for g in (pazartesi + timedelta(days=i) for i in range(7))]


def sonraki_antrenman(surumler, bugun):
    """Bugünden sonraki ilk planlı gün (date) ya da None (şu anki sürümlere göre)."""
    for i in range(1, 8):
        gun = bugun + timedelta(days=i)
        if any((s := surum_bul(l, bugun)) and gun.weekday() in s["gunler"] for l in surumler.values()):
            return gun
    return None


def gun_durumu(surumler, seanslar, gun, bugun):
    """Takvim için: "tamam" (bütün setler), "eksik" (bir kısmı), "kacti" (geçmiş, hiç set yok),
    "plan" (bugün/gelecek, planlı) ya da None (plan yok)."""
    plan = gun_plani(surumler, seanslar, gun)
    if not plan:
        return None
    yapilan, toplam = sum(p["yapilan"] for p in plan), sum(p["set"] for p in plan)
    if yapilan >= toplam:
        return "tamam"
    if gun < bugun:
        return "eksik" if yapilan else "kacti"
    return "eksik" if yapilan else "plan"


def plan_serisi(surumler, seanslar, bugun):
    """(şu anki seri, en uzun seri): art arda kaçırılmadan antrenman yapılan PLANLI gün sayısı.
    Planlı bir günde en az bir set yapılması yeter; plansız (dinlenme) günler seriyi bozmaz.
    Bugün planlıysa ve henüz yapılmadıysa seri bozulmuş sayılmaz (gün bitmedi)."""
    baslangiclar = [s["baslangic"].date() for l in surumler.values() for s in l]
    if not baslangiclar:
        return 0, 0
    gun, simdiki, en_uzun = min(baslangiclar), 0, 0
    while gun <= bugun:
        plan = gun_plani(surumler, seanslar, gun)
        if plan:
            if any(p["yapilan"] for p in plan):
                simdiki += 1
                en_uzun = max(en_uzun, simdiki)
            elif gun < bugun:
                simdiki = 0
        gun += timedelta(days=1)
    return simdiki, en_uzun


def uyum(surumler, seanslar, baslangic, bitis):
    """[baslangic, bitis] günlerinde plana uyum: (tamamlanan set, planlanan set, kaçırılan gün)."""
    yapilan = planli = kacti = 0
    gun = baslangic
    while gun <= bitis:
        plan = gun_plani(surumler, seanslar, gun)
        yapilan += sum(p["yapilan"] for p in plan)
        planli += sum(p["set"] for p in plan)
        kacti += bool(plan) and not any(p["yapilan"] for p in plan) and gun < bitis
        gun += timedelta(days=1)
    return yapilan, planli, kacti


def ilerleme_verisi(surumler, seanslar, bugun, hafta_sayisi=8):
    """Son hafta_sayisi haftanın her biri için: hafta etiketi, plana uyum yüzdesi (plan yoksa None)
    ve tekrar ağırlıklı doğru form yüzdesi (seans yoksa None)."""
    pazartesi = bugun - timedelta(days=bugun.weekday())
    satirlar = []
    for i in range(hafta_sayisi - 1, -1, -1):
        bas = pazartesi - timedelta(weeks=i)
        son = min(bas + timedelta(days=6), bugun)
        yapilan, planli, _ = uyum(surumler, seanslar, bas, son) if surumler else (0, 0, 0)
        haftaki = [k for k in seanslar if bas <= _tarih(k).date() <= son]
        tekrar = sum(k["toplam_tekrar"] for k in haftaki)
        form = sum(k["toplam_tekrar"] * k["dogru_orani"] for k in haftaki) / tekrar if tekrar else None
        satirlar.append({"hafta": f"{bas.day}.{bas.month:02d}", "uyum": 100 * yapilan / planli if planli else None,
                         "form": form, "seans": len(haftaki)})
    # Program ve seans başlamadan önceki boş haftalar grafikte "0" gibi görünmesin: baştan at
    while len(satirlar) > 1 and satirlar[0]["uyum"] is None and not satirlar[0]["seans"]:
        satirlar.pop(0)
    return satirlar


def lig_puani(surumler, seanslar, bugun):
    """Bu haftanın lig puanı ve sayılan set: plandaki her tamamlanan set SET_PUANI, %90+ doğru formla yapılmışsa
    +FORM_BONUSU. Plan dışı fazladan seanslar puan getirmez (aşırı yüklenmeyi teşvik etmemek için).
    Programı olmayan sporcuda egzersiz başına günde en fazla PROGRAMSIZ_GUNLUK_SET seans sayılır."""
    pazartesi = bugun - timedelta(days=bugun.weekday())
    puan = setler = 0
    for i in range(bugun.weekday() + 1):
        gun = pazartesi + timedelta(days=i)
        if surumler:
            hedefler = {p["egz"]: (p["set"], p["hedef"]) for p in gun_plani(surumler, seanslar, gun)}
        else:
            hedefler = {k["egzersiz"]: (PROGRAMSIZ_GUNLUK_SET, 0) for k in seanslar if _tarih(k).date() == gun}
        for egz, (set_sayisi, hedef) in hedefler.items():
            sayilan = [k for k in sorted(_gunun_seanslari(seanslar, egz, gun), key=_tarih)
                       if k["toplam_tekrar"] >= max(hedef, 1)][:set_sayisi]
            setler += len(sayilan)
            puan += sum(SET_PUANI + (FORM_BONUSU if k["dogru_orani"] >= 90 else 0) for k in sayilan)
    return puan, setler
