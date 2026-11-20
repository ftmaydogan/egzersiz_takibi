"""
Egzersiz Takibi - Streamlit arayüzü

Çalıştırma:
    pip install -r requirements.txt
    python -m streamlit run app.py
Tarayıcıda http://localhost:8501 açılır.
"""
import base64
import hashlib
import io
import os
import tempfile
import time
import wave
from datetime import datetime, timedelta

import cv2
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import veritabani as vt
from egzersiz import EGZERSIZLER, MODEL_DOSYASI, MODEL_URL
from isleme import EGZERSIZ_ADLARI, IZLENEN_ACI, Seans, uyari_ses_dosyasi, video_cekim_tarihi, videoyu_isle
from rapor import csv_raporu, degerlendirme_metni, kare_csv, pdf_raporu
from html import escape

from plan import FORM_BONUSU, ilerleme_verisi, uyum, GUN_KISA, GUN_UZUN, SET_PUANI, gun_durumu, gun_plani, lig_puani, gun_metni, hafta_plani, set_metni, sonraki_antrenman
from rozetler import TANIMLAR, hafta_seridi, kazanilanlar, rozetler, seri_hesapla
from stil import (PALET, avatar_css, bos_durum, ilerleme_grafigi, kutlama_karti, dinlenme_halkasi, hafta_plani_html, marka, ay_ozeti, bas_harfler, sayfa_basligi, plan_satiri, takvim_hucresi, takvim_lejant, KART_BILGI, aci_grafigi, canli_panel, css, kart_simgesi, kurulum_adimlari, nasil_durmali,
                  ayar_kutucuklari, lig_tablosu, ozet_kartlari, rozet_paneli, ust_bant)

st.set_page_config(page_title="Egzersiz Takibi", page_icon="🦵", layout="wide")
st.markdown(css(st.context.theme.type), unsafe_allow_html=True)

durum = st.session_state

# Fizyoterapist davet kodu: .streamlit/secrets.toml -> fizyoterapist_kodu = "..."
try:
    vt.DAVET_KODU = str(st.secrets.get("fizyoterapist_kodu", vt.DAVET_KODU))
except Exception:  # secrets.toml yoksa ortam değişkeni (FIZYOTERAPIST_KODU) kullanılır
    pass


# ---------------- Üye girişi ----------------
CEREZ = "egzersiz_oturum"  # "Beni hatırla" çerezinin adı


def cerez_betigi(deger, gun):
    """Ana sayfanın çerezini yazar/siler. Streamlit'te çerez yazma API'si olmadığı için küçük bir
    betik kullanılır; okuma st.context.cookies ile yapılır (sayfa açılışındaki çerezler)."""
    components.html(f"""<script>
        const guvenli = window.parent.location.protocol === "https:" ? "; Secure" : "";
        window.parent.document.cookie = "{CEREZ}={deger}; path=/; max-age={gun * 86400}; SameSite=Strict" + guvenli;
    </script>""", height=0)


def hasta_sec(hasta):
    """Ekranda çalışılan hastayı değiştirir: seansları ve hastaya özel eşikleri yükler.
    Hasta hesabında bu her zaman kişinin kendisidir; fizyoterapist listeden seçer."""
    ben = durum.kullanici["id"]
    durum.hasta = hasta
    durum.seanslar = vt.seanslari_getir(ben, hasta["id"]) if hasta else []
    durum.program = vt.program_getir(ben, hasta["id"]) if hasta else {}
    durum.surumler = vt.program_surumleri(ben, hasta["id"]) if hasta else {}
    durum.secili = None
    durum.egzersiz = None
    durum.sayfa = "ana"


def oturum_ac(kullanici, hatirla=False):
    """Giriş başarılı. Hasta kendi seanslarıyla açılır; fizyoterapist hasta seçerek başlar.
    hatirla: tarayıcıya 30 günlük oturum çerezi yazılır."""
    durum.kullanici = kullanici
    if kullanici["rol"] == vt.FIZYOTERAPIST:
        hastalar = vt.hastalari_getir(kullanici["id"])
        hasta_sec(hastalar[0] if len(hastalar) == 1 else None)
        durum.sayfa = "sporcular"  # hoca önce bütün sporcularının özetini görür
    else:
        hasta_sec(kullanici)
    if hatirla:
        durum.belirtec = vt.oturum_belirteci_olustur(kullanici["id"])
        durum.cerez_yaz = True


def oturumu_kapat():
    kamera = durum.get("kamera")
    if kamera is not None:
        kamera.release()
    vt.oturum_belirteci_sil(durum.get("belirtec"))
    for anahtar in list(durum.keys()):
        del durum[anahtar]
    durum.cerez_sil = True
    durum.cerez_denendi = True  # açılıştaki (artık geçersiz) çerezle yeniden giriş deneme


def giris_ekrani():
    if durum.pop("cerez_sil", False):
        cerez_betigi("", 0)
    st.markdown(ust_bant(), unsafe_allow_html=True)
    _, orta, _ = st.columns([1, 2, 1])
    with orta:
        st.subheader("Hoş geldiniz")
        st.caption("Seanslarınız hesabınıza kaydedilir; daha sonra giriş yaptığınızda eski raporlarınıza "
                   "buradan ulaşabilirsiniz.")
        giris, uyelik = st.tabs(["Giriş yap", "Üye ol"])
        with giris, st.form("giris_formu"):
            ad = st.text_input("Kullanıcı adı", autocomplete="username")
            parola = st.text_input("Parola", type="password", autocomplete="current-password")
            hatirla = st.checkbox("Beni hatırla", value=True,
                                  help=f"Bu tarayıcıda {vt.HATIRLA_GUN} gün boyunca yeniden giriş istenmez. "
                                       "Ortak kullanılan bilgisayarlarda işareti kaldırın.")
            if st.form_submit_button("Giriş yap", type="primary", icon=":material/login:", width="stretch"):
                kullanici = vt.giris_dogrula(ad, parola)
                if kullanici:
                    oturum_ac(kullanici, hatirla)
                    st.rerun()
                st.error("Kullanıcı adı ya da parola hatalı.")
        with uyelik, st.form("uyelik_formu"):
            rol = st.radio("Hesap türü", [vt.HASTA, vt.FIZYOTERAPIST], horizontal=True,
                           format_func={vt.HASTA: "Sporcu", vt.FIZYOTERAPIST: "Spor hocası"}.get)
            ad_soyad = st.text_input("Ad soyad", placeholder="Ör. Ayşe Yılmaz")
            yeni_ad = st.text_input("Kullanıcı adı", placeholder="Ör. ayse.yilmaz", autocomplete="username",
                                    help="Küçük harf, rakam, nokta ve alt çizgi; 3-30 karakter.")
            yeni_parola = st.text_input("Parola", type="password", autocomplete="new-password",
                                        help="En az 6 karakter.")
            tekrar = st.text_input("Parola (tekrar)", type="password", autocomplete="new-password")
            davet = st.text_input("Davet kodu (yalnızca spor hocası)", type="password",
                                  help="Spor hocası hesabı yalnızca davet koduyla açılır. Sporcuların "
                                       "bu alanı doldurması gerekmez.")
            if st.form_submit_button("Üye ol", type="primary", icon=":material/person_add:", width="stretch"):
                if yeni_parola != tekrar:
                    st.error("Parolalar aynı değil.")
                else:
                    try:
                        oturum_ac(vt.kullanici_olustur(yeni_ad, ad_soyad, yeni_parola, rol, davet), hatirla=True)
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))


if "kullanici" not in durum and not durum.get("cerez_denendi"):
    durum.cerez_denendi = True  # her tarayıcı oturumunda bir kez
    belirtec = st.context.cookies.get(CEREZ)
    hatirlanan = vt.belirtecle_giris(belirtec)
    if hatirlanan:
        oturum_ac(hatirlanan)
        durum.belirtec = belirtec

if "kullanici" not in durum:
    giris_ekrani()
    st.stop()

if durum.pop("cerez_yaz", False):
    cerez_betigi(durum.belirtec, vt.HATIRLA_GUN)

kullanici = durum.kullanici
fizyo = kullanici["rol"] == vt.FIZYOTERAPIST  # fizyoterapiste özel alanlar yalnızca buna göre açılır
hasta = durum.get("hasta")  # üzerinde çalışılan hasta (hasta hesabında kişinin kendisi)
# Hastanın kayıtlı seansları (hasta seçilince veritabanından yüklenir); "sonuc" ilk açılışta diskten yüklenir.
durum.setdefault("seanslar", [])   # [{"no", "sonuc", "egzersiz", "kaynak", "saat", "kisi", "not", ...}]
# Hastanın programı: fizyoterapistin atadığı egzersizler {egzersiz: {"asagi", "yukari", "hedef", "sure"}}
durum.setdefault("program", {})
durum.setdefault("surumler", {})  # planın geçmişi (plan.py): geçmiş günler o günkü plana göre değerlendirilir
SURE_SECENEKLERI = [0, 30, 60, 120, 300]  # süre sınırı seçenekleri (s); 0 = yok
DINLENME_SN = 60  # setler arası dinlenme süresi
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
durum.setdefault("secili", None)   # sonuç ekranında gösterilen seansın numarası
durum.setdefault("canli", False)   # kamera açık mı
durum.setdefault("egzersiz", None)  # ana ekrandaki kartlardan seçilir; başta hiçbiri seçili değil
# İki görünüm: "ana" = egzersiz seçimi ve kamera/video; "seans" = yalnızca bir seansın sonucu
durum.setdefault("sayfa", "ana")

# Program ve seans listesi her çalıştırmada tazelenir: fizyoterapistin programdaki değişikliği hastaya,
# hastanın yeni seansı fizyoterapiste yansısın. Diskten yüklenmiş seans sonuçları korunur.
if hasta is not None and not durum.canli:
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    durum.surumler = vt.program_surumleri(kullanici["id"], hasta["id"])
    yuklenmis = {k["no"]: k["sonuc"] for k in durum.seanslar}
    durum.seanslar = vt.seanslari_getir(kullanici["id"], hasta["id"])
    for k in durum.seanslar:
        k["sonuc"] = yuklenmis.get(k["no"])
    if not fizyo and durum.program and durum.egzersiz not in durum.program:
        durum.egzersiz = None  # programdan çıkarılan egzersiz seçili kalmasın


# ---------------- Yardımcılar ----------------
def seans_ekle(sonuc, kaynak, video_ozeti="", tarih=None):
    """Biten seansı sporcunun hesabına kaydeder. Canlı kamerada bugün planlı set kaldıysa dinlenme ekranına,
    yoksa sonuç ekranına geçer; ikisinde de kutlama kartı gösterilir. tarih: videonun çekim zamanı."""
    try:
        kayit = vt.seans_kaydet(kullanici["id"], hasta["id"], sonuc, kaynak, video_ozeti, tarih)
    except Exception as e:
        st.error(f"Seans kaydedilemedi: {e}")
        return
    onceki_rozetler = kazanilanlar(durum.seanslar, durum.program, surumler=durum.surumler)
    durum.seanslar.append(kayit)
    yeni = kazanilanlar(durum.seanslar, durum.program, surumler=durum.surumler) - onceki_rozetler
    adlar = {kod: ad for kod, ad, _, _ in TANIMLAR}
    durum.yeni_rozetler = sorted((adlar[kod], seviye) for kod, seviye in yeni)  # sonraki çizimde bildirilir
    durum.secili = kayit["no"]
    durum.sayfa = "seans"
    durum.kutlama = kayit["no"]  # sonuç ekranında bir kez kutlama kartı
    bugun = datetime.now().date()
    plan = next((p for p in gun_plani(durum.surumler, durum.seanslar, bugun) if p["egz"] == sonuc.egzersiz), None)
    if kaynak == "Canlı kamera" and plan and plan["yapilan"] < plan["set"]:
        durum.sayfa = "dinlenme"
        durum.dinlenme = {"egz": sonuc.egzersiz, "no": kayit["no"], "bitis": time.time() + DINLENME_SN}


def ana_sayfaya():
    sayfa_ac("ana")


def sayfa_ac(ad):
    """Sol menüden sayfa değiştirir: "ana" (antrenman/program), "gecmis", "rozetler", "lig", "profil"."""
    durum.sayfa = ad
    durum.secili = None
    durum.egzersiz = None


def takvim_ay_degistir(adim):
    yil, ay = durum.takvim_ay
    ay += adim
    durum.takvim_ay = (yil + (ay - 1) // 12, (ay - 1) % 12 + 1)


def seans_sil(no):
    """Seansı hesaptan kalıcı olarak siler. Açıksa ana sayfaya dönülür."""
    vt.seans_sil(kullanici["id"], no)
    durum.seanslar = [k for k in durum.seanslar if k["no"] != no]
    if durum.secili == no:
        sayfa_ac("gecmis")


def hasta_ekle_formu():
    """Hoca sporcuya bağlantı isteği gönderir; sporcu onaylayınca listeye girer."""
    try:
        yeni = vt.hasta_ekle(kullanici["id"], durum.get("yeni_hasta", ""))
    except (ValueError, PermissionError) as e:
        durum.hasta_hatasi = str(e)
        return
    durum.yeni_hasta = ""
    durum.hesap_mesaji = f"{yeni['ad_soyad']} adlı sporcuya istek gönderildi. Onaylayınca listenize eklenecek."


def istek_yanitla(fizyo_id, onay):
    try:
        vt.istek_yanitla(kullanici["id"], fizyo_id, onay)
    except ValueError as e:
        durum.hesap_mesaji = str(e)
        return
    durum.hesap_mesaji = "Spor hocanıza bağlandınız; programınız artık burada görünecek." if onay else "İstek reddedildi."
    hasta_sec(kullanici)


def hastayi_cikar(hasta_id):
    vt.hasta_cikar(kullanici["id"], hasta_id)
    hasta_sec(None)
    durum.sayfa = "sporcular"


def son_seansi_ac(sporcu, no):
    hasta_sec(sporcu)
    seans_goster(no)


def hasta_listeden_secildi():
    hasta_sec(durum.hasta_listesi.get(durum.hasta_secimi))


def program_kaydet(egz, asagi, yukari, hedef, sure, gunler, setler):
    try:
        vt.program_kaydet(kullanici["id"], hasta["id"], egz, asagi, yukari, hedef, sure, gunler, setler)
    except ValueError as e:
        st.toast(str(e), icon=":material/warning:")
        return
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    durum.surumler = vt.program_surumleri(kullanici["id"], hasta["id"])
    st.toast(f"{EGZERSIZ_ADLARI[egz]}, {hasta['ad_soyad']} adlı sporcunun programına kaydedildi.", icon=":material/check_circle:")


def programdan_cikar(egz):
    vt.programdan_cikar(kullanici["id"], hasta["id"], egz)
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    durum.surumler = vt.program_surumleri(kullanici["id"], hasta["id"])
    for k in ("pa", "py", "ph", "ps", "pg", "pset"):
        durum.pop(f"{k}_{hasta['id']}_{egz}", None)  # panel varsayılan değerlere dönsün


def program_metni(p):
    """Program satırının kısa özeti: "3 × 10 tekrar · Pzt, Çar, Cum · 60 s · 90°–160°"."""
    parcalar = [set_metni(p), gun_metni(p["gunler"])]
    if p["sure"]:
        parcalar.append(f"{p['sure']} s")
    parcalar.append(f"{p['asagi']}°–{p['yukari']}°")
    return " · ".join(parcalar)


def hasta_hatirlatici(yer, anahtar):
    """Seans başlamadan önce kimin hesabına kaydedileceğini gösterir (yanlış hastaya kaydı önler)."""
    ek = f" · son seans {durum.seanslar[-1]['saat']}" if durum.seanslar else " · ilk seans"
    kime = f"<b>{escape(hasta['ad_soyad'])}</b> adlı sporcunun hesabına" if fizyo else "hesabınıza"
    yer.markdown(f'<div class="hasta-hatirlatma">Bu seans {kime} kaydedilecek{ek}.</div>',
                 unsafe_allow_html=True)


def seans_goster(no):
    """Kenar çubuğundan seçilen seansı yalnızca sonuçlarıyla gösterir (seçenekler gizlenir)."""
    durum.secili = no
    durum.egzersiz = None
    durum.sayfa = "seans"
    durum.kaydir = True  # sayfa aşağıdaysa sonucun başına çık


def secili_seans():
    for kayit in durum.seanslar:
        if kayit["no"] == durum.secili:
            if kayit["sonuc"] is None:  # önceki girişlerden kalan seans: diskten yükle
                try:
                    kayit["sonuc"] = vt.sonuc_yukle(kullanici["id"], kayit["no"])
                except (OSError, ValueError, KeyError, PermissionError) as e:
                    st.error("Bu seansın dosyaları bulunamadı ya da bozulmuş; sonuçları gösterilemiyor. "
                             f"Seansı silip yeniden kaydedebilirsiniz.  \n`{type(e).__name__}`")
                    if vt.seans_silebilir_mi(kullanici["id"], hasta["id"]):
                        st.button("Bu seansı sil", key=f"bozuk_sil_{kayit['no']}", icon=":material/delete:",
                                  on_click=seans_sil, args=(kayit["no"],))
                    return None
            return kayit
    return None


def kamerayi_kapat():
    kamera = durum.pop("kamera", None)
    if kamera is not None:
        kamera.release()


def canli_bitir():
    """Kamerayı kapatır, seansı raporlanabilir sonuca çevirir."""
    kamerayi_kapat()
    seans = durum.pop("seans", None)
    durum.canli = False
    if seans is not None and seans.kare_no > 0:
        with st.spinner("Kayıt hazırlanıyor..."):
            sonuc = seans.bitir()
        seans_ekle(sonuc, "Canlı kamera")


def bip_sesi(tur, sira):
    """Kısa WAV sesi (bayt). tur: "dogru" tiz bip, "hatali" pes çift bip, "uyari" kısa orta ton.
    sira: her seste farklı olsun diye sona eklenen sessizlik uzunluğu; aynı bayt
    tekrar gönderilirse tarayıcı sesi yeniden çalmayabilir."""
    hz = 22050
    def ton(frekans, sure):
        t = np.arange(int(hz * sure)) / hz
        zarf = np.minimum(1, np.minimum(t, sure - t) / 0.01)  # tıkırtısız başla/bitir
        return 0.35 * np.sin(2 * np.pi * frekans * t) * zarf
    sessiz = lambda sure: np.zeros(int(hz * sure))
    if tur == "dogru":
        dalga = ton(880, 0.12)
    elif tur == "hatali":
        dalga = np.concatenate([ton(300, 0.12), sessiz(0.06), ton(300, 0.12)])
    elif tur == "sayim":  # geri sayımda her saniye
        dalga = ton(660, 0.15)
    elif tur == "basla":  # geri sayım bitti, egzersize başla
        dalga = ton(1046, 0.45)
    else:
        dalga = ton(560, 0.08)
    dalga = np.concatenate([dalga, sessiz(0.02 + (sira % 50) / hz)])
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes((dalga * 32767).astype(np.int16).tobytes())
    return tampon.getvalue()


@st.cache_data
def _wav_oku(yol):
    with wave.open(yol, "rb") as w:
        return w.getparams(), w.readframes(w.getnframes())


def konusma_sesi(yol, sira):
    """sesler/ klasöründeki konuşma kaydını (ör. "Kolunu düz tut") bayt olarak döndürür.
    bip_sesi'ndeki gibi sona sıraya göre sessizlik eklenir ki aynı uyarı tekrar çalabilsin."""
    param, kareler = _wav_oku(yol)
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setparams(param)
        w.writeframes(kareler + b"\x00" * param.sampwidth * param.nchannels * (1 + sira % 50))
    return tampon.getvalue()


def ekran_boyutu(kare, genislik=800):
    h, w = kare.shape[:2]
    if w <= genislik:
        return kare
    return cv2.resize(kare, (genislik, int(h * genislik / w)))


def foto_b64(kullanici_id, kucuk=True):
    """Profil fotoğrafı (varsa) base64 JPEG; CSS'te arka plan olarak kullanılır."""
    yol = vt.profil_foto_yolu(kullanici_id, kucuk)
    if not yol:
        return None
    with open(yol, "rb") as f:
        return base64.b64encode(f.read()).decode()


def profil_ac():
    durum.sayfa = "profil"
    durum.secili = None
    durum.egzersiz = None


def gecmis_sayfasi():
    """Seans geçmişi: ay takvimi (antrenman günleri doğruluğa göre renkli) + o ayın seans kartları."""
    kimin = f"{hasta['ad_soyad']} adlı sporcunun seansları" if fizyo else "Takvimde antrenman yaptığınız günler renkli görünür"
    st.markdown(sayfa_basligi("Seans geçmişi", kimin), unsafe_allow_html=True)
    if not durum.seanslar:
        st.markdown(bos_durum("takvim", "Henüz seans yok", "İlk antrenmanını yaptığında takvimin burada "
                              "dolmaya başlar; her günün planını ve seanslarını buradan görürsün."), unsafe_allow_html=True)
        return
    bugun = datetime.now().date()
    tarihli = [(datetime.strptime(k["saat"], "%d.%m.%Y %H:%M"), k) for k in durum.seanslar]
    if "takvim_ay" not in durum:  # ilk açılışta en son seansın ayı
        son = max(t for t, _ in tarihli)
        durum.takvim_ay = (son.year, son.month)
    yil, ay = durum.takvim_ay

    ust = st.columns([1, 4, 1, 1.4], vertical_alignment="center")
    ust[0].button("", icon=":material/chevron_left:", key="ay_geri", help="Önceki ay",
                  on_click=takvim_ay_degistir, args=(-1,), width="stretch")
    ust[1].markdown(f'<p class="ay-adi">{AYLAR[ay - 1]} {yil}</p>', unsafe_allow_html=True)
    ust[2].button("", icon=":material/chevron_right:", key="ay_ileri", help="Sonraki ay",
                  on_click=takvim_ay_degistir, args=(1,), width="stretch")
    ust[3].button("Bu ay", key="ay_bugun", width="stretch",
                  on_click=lambda: durum.update(takvim_ay=(bugun.year, bugun.month)))

    bu_ay = sorted([(t, k) for t, k in tarihli if (t.year, t.month) == (yil, ay)], key=lambda x: x[0])
    gunler = {}
    for t, k in bu_ay:
        gunler.setdefault(t.day, []).append(k)
    import calendar
    son_gun = calendar.monthrange(yil, ay)[1]
    durumlar = {g: gun_durumu(durum.surumler, durum.seanslar, datetime(yil, ay, g).date(), bugun)
                for g in range(1, son_gun + 1)} if durum.surumler else {}

    with st.container(key="takvim"):
        bas_satir = st.columns(7, gap="small")
        for i, ad in enumerate(GUN_KISA):
            bas_satir[i].markdown(f'<div class="tk-bas">{ad}</div>', unsafe_allow_html=True)
        for hafta in calendar.Calendar(firstweekday=0).monthdayscalendar(yil, ay):
            satir = st.columns(7, gap="small")
            for i, gun in enumerate(hafta):
                if not gun:
                    continue
                etiket, sinif = takvim_hucresi(gun, gunler.get(gun, []), durumlar.get(gun))
                ek = "-bugun" if (yil, ay, gun) == (bugun.year, bugun.month, bugun.day) else ""
                satir[i].button(etiket, key=f"tk-{gun}-{sinif}{ek}", width="stretch",
                                on_click=gun_ac, args=(datetime(yil, ay, gun).date(),))
    st.markdown(takvim_lejant(bool(durum.surumler)), unsafe_allow_html=True)

    if bu_ay:
        tekrar = sum(k["toplam_tekrar"] for _, k in bu_ay)
        dogru = round(sum(k["toplam_tekrar"] * k["dogru_orani"] / 100 for _, k in bu_ay))
        st.markdown(ay_ozeti(len(bu_ay), len(gunler), tekrar, 100 * dogru / tekrar if tekrar else 0),
                    unsafe_allow_html=True)



def gun_ac(gun):
    durum.takvim_gun = gun
    durum.sayfa = "gun"


def gun_sayfasi():
    """Takvimde tıklanan günün sayfası: o günün planı (hocanın istediği ve ne kadarı yapıldı) ve seansları.
    Üstteki yol çubuğundan takvime dönülür."""
    secili = durum.takvim_gun
    bugun = datetime.now().date()
    fark = (bugun - secili).days
    goreli = "Bugün" if fark == 0 else "Dün" if fark == 1 else "Yarın" if fark == -1 else GUN_UZUN[secili.weekday()]
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="yol_cubugu"):
        st.button("Seans geçmişi", icon=":material/arrow_back:", type="tertiary", key="yol_gecmis",
                  on_click=sayfa_ac, args=("gecmis",))
        st.markdown(f'<span class="yol-ayrac">›</span><span class="yol-son">{secili.day} {AYLAR[secili.month - 1]}</span>',
                    unsafe_allow_html=True)
    st.markdown(sayfa_basligi(f"{secili.day} {AYLAR[secili.month - 1]} {secili.year}",
                              goreli + (f" · {hasta['ad_soyad']}" if fizyo else "")), unsafe_allow_html=True)
    plan = gun_plani(durum.surumler, durum.seanslar, secili) if durum.surumler else []
    if plan:
        yapilan, toplam = sum(p["yapilan"] for p in plan), sum(p["set"] for p in plan)
        kim = "Spor hocanızın bu gün için planı" if not fizyo else "Bu gün için atadığınız plan"
        st.markdown(f'<p class="bolum-baslik">{kim} · {yapilan}/{toplam} set</p><div class="gun-plan">'
                    + "".join(plan_satiri(p, KART_BILGI.get(p["egz"], (EGZERSIZ_ADLARI[p["egz"]],))[0],
                                          secili < bugun, genis=True) for p in plan) + "</div>",
                    unsafe_allow_html=True)
    elif durum.surumler:
        st.caption("Bu gün için planlanmış egzersiz yok; dinlenme günü.")

    gunun = sorted(((datetime.strptime(k["saat"], "%d.%m.%Y %H:%M"), k) for k in durum.seanslar
                    if datetime.strptime(k["saat"], "%d.%m.%Y %H:%M").date() == secili), key=lambda x: x[0], reverse=True)
    st.markdown(f'<p class="bolum-baslik">Seanslar · {len(gunun)}</p>', unsafe_allow_html=True)
    if not gunun:
        st.caption("Bu günde kayıtlı seans yok." if secili <= bugun else "Bu gün henüz gelmedi.")
        return
    sutunlar = st.columns(3, gap="small")
    for i, (t, k) in enumerate(gunun):
        baslik = KART_BILGI.get(k["egzersiz"], (EGZERSIZ_ADLARI.get(k["egzersiz"], k["egzersiz"]),))[0]
        oran = k["dogru_orani"]
        renk = "green" if oran >= 80 else "orange" if oran >= 50 else "red"
        yuzde = f":{renk}[**%{oran:.0f}**]" if k["toplam_tekrar"] else ":gray[—]"
        sutunlar[i % 3].button(f"**{baslik}**{' · notlu' if k['not'] else ''}  \n"
                               f"{t:%H:%M}  \n{k['toplam_tekrar']} tekrar · {yuzde} doğru",
                               key=f"seans_{k['no']}", width="stretch", on_click=seans_goster, args=(k["no"],))




AGRI_ADLARI = ["Ağrı yok", "Hafif ağrı", "Belirgin ağrı"]


def geri_bildirim_bolumu(kayit):
    """Sporcu: seans sonrası zorlanma (RPE 1-10) ve ağrı bildirir. Hoca: bildirimi görür, belirgin ağrıda uyarı."""
    if kayit.get("zorlanma") is not None:
        agri = kayit.get("agri") or 0
        not_html = f'<p>“{escape(kayit["sporcu_notu"])}”</p>' if kayit.get("sporcu_notu") else ""
        st.markdown(f'<div class="geri-bildirim agri{agri}"><span>Sporcunun bildirimi</span>'
                    f'<div><b>Zorlanma {kayit["zorlanma"]}/10</b><b>{AGRI_ADLARI[agri]}</b></div>{not_html}</div>',
                    unsafe_allow_html=True)
        return
    if fizyo:
        st.caption("Sporcu bu seans için henüz zorlanma ve ağrı bildirmedi.")
        return
    with st.form(key=f"geri_bildirim_{kayit['no']}", border=True):
        st.markdown("**Bu seans nasıldı?** Spor hocanız bildiriminizi görür.")
        c1, c2 = st.columns([3, 2], gap="medium")
        zorlanma = c1.slider("Ne kadar zorlandın?", 1, 10, 5,
                             help="1 = çok kolay, 5 = orta, 8 = zor, 10 = son gücümle (RPE ölçeği)")
        agri = c2.radio("Ağrı hissettin mi?", [0, 1, 2], format_func=lambda a: AGRI_ADLARI[a].replace(" ağrı", ""),
                        horizontal=True)
        not_metni = st.text_input("Not (isteğe bağlı)", placeholder="Ör. Son setlerde sol dizimde çekme oldu")
        if st.form_submit_button("Gönder", type="primary", icon=":material/send:"):
            vt.geri_bildirim_kaydet(kullanici["id"], kayit["no"], zorlanma, agri, not_metni)
            kayit.update(zorlanma=zorlanma, agri=agri, sporcu_notu=not_metni.strip())
            st.toast("Teşekkürler, bildiriminiz spor hocanıza iletildi.", icon=":material/check_circle:")
            st.rerun()


def _gun_once(t):
    fark = (datetime.now().date() - t).days
    return "Bugün" if fark == 0 else "Dün" if fark == 1 else f"{fark} gün önce"


def sporcular_sayfasi():
    """Hocanın panosu: her sporcunun bu haftaki plana uyumu, son antrenmanı, formu ve ağrı/zorlanma bildirimi.
    Dikkat isteyenler (belirgin ağrı, 2+ kaçırılan gün, 7 gündür antrenman yok) üstte ve kırmızı çerçeveli."""
    st.markdown(sayfa_basligi("Sporcularım", "Bu haftanın özeti · dikkat isteyen sporcular üstte"), unsafe_allow_html=True)
    bekleyen = vt.istekleri_getir(kullanici["id"])
    ozetler = vt.sporcu_ozetleri(kullanici["id"])
    if not ozetler:
        st.markdown(bos_durum("grup", "Henüz sporcunuz yok",
                              "Sol menüdeki Sporcu ekle bölümünden sporcunun kullanıcı adını yazıp istek gönderin. "
                              "Sporcu onaylayınca burada görünür."), unsafe_allow_html=True)
        if bekleyen:
            st.caption("Onay bekleyen: " + ", ".join(b["ad_soyad"] for b in bekleyen))
        return
    bugun = datetime.now().date()
    pazartesi = bugun - timedelta(days=bugun.weekday())
    satirlar = []
    for o in ozetler:
        yapilan, planli, kacti = uyum(o["surumler"], o["seanslar"], pazartesi, bugun)
        son7 = [k for k in o["seanslar"] if (bugun - datetime.strptime(k["saat"], "%d.%m.%Y %H:%M").date()).days < 7]
        agri = max([k["agri"] or 0 for k in son7 if k["agri"] is not None], default=None)
        zorlanmalar = [k["zorlanma"] for k in son7 if k["zorlanma"] is not None]
        tekrar = sum(k["toplam_tekrar"] for k in o["seanslar"])
        form = sum(k["toplam_tekrar"] * k["dogru_orani"] for k in o["seanslar"]) / tekrar if tekrar else None
        son = datetime.strptime(o["son_seans"]["saat"], "%d.%m.%Y %H:%M").date() if o["son_seans"] else None
        hareketsiz = son is None or (bugun - son).days >= 7
        uyari = agri == 2 or kacti >= 2 or (hareketsiz and bool(o["surumler"]))
        satirlar.append(dict(o=o, yapilan=yapilan, planli=planli, kacti=kacti, agri=agri, form=form, son=son,
                             zorlanma=sum(zorlanmalar) / len(zorlanmalar) if zorlanmalar else None, uyari=uyari))
    satirlar.sort(key=lambda r: (not r["uyari"], r["o"]["sporcu"]["ad_soyad"].lower()))

    toplam_yapilan, toplam_planli = sum(r["yapilan"] for r in satirlar), sum(r["planli"] for r in satirlar)
    st.markdown('<div class="ayar-izgara" style="margin-bottom:1.1rem">'
                f'<div class="ayar-hucre"><span>Sporcu</span><b>{len(satirlar)}</b></div>'
                f'<div class="ayar-hucre"><span>Bu hafta plana uyum</span><b>'
                f'{"%" + format(100 * toplam_yapilan / toplam_planli, ".0f") if toplam_planli else "—"}</b></div>'
                f'<div class="ayar-hucre"><span>Dikkat isteyen</span><b>{sum(r["uyari"] for r in satirlar)}</b></div>'
                f'<div class="ayar-hucre"><span>Onay bekleyen istek</span><b>{len(bekleyen)}</b></div></div>',
                unsafe_allow_html=True)
    oranlar = [2.6, 1.4, 1.2, 1.0, 1.7, 0.8]
    bas = st.columns(oranlar, gap="small")
    for sutun, ad in zip(bas, ["Sporcu", "Bu hafta", "Son antrenman", "Form", "Bildirim", ""]):
        sutun.markdown(f'<div class="pano-bas">{ad}</div>', unsafe_allow_html=True)
    for r in satirlar:
        sp = r["o"]["sporcu"]
        with st.container(key=f"pano_satir_{sp['id']}{'-uyari' if r['uyari'] else ''}"):
            c = st.columns(oranlar, gap="small", vertical_alignment="center")
            harfler = "".join(p[0] for p in sp["ad_soyad"].split()[:2])
            c[0].markdown(f'<div class="pano-kisi"><i>{escape(harfler)}</i><div><b>{escape(sp["ad_soyad"])}</b>'
                          f'<small>@{escape(sp["kullanici_adi"])}</small></div></div>', unsafe_allow_html=True)
            if r["planli"]:
                yuzde = 100 * r["yapilan"] / r["planli"]
                renk = "#58CC02" if yuzde >= 80 else "#FF9600" if yuzde >= 50 else "#FF4B4B"
                kacti = f' · {r["kacti"]} gün kaçtı' if r["kacti"] else ""
                c[1].markdown(f'<div class="pano-hucre"><b>{r["yapilan"]}/{r["planli"]} set</b><small>%{yuzde:.0f}{kacti}</small>'
                              f'<div class="pano-cubuk"><i style="width:{yuzde:.0f}%;background:{renk}"></i></div></div>',
                              unsafe_allow_html=True)
            else:
                c[1].markdown('<div class="pano-hucre"><b>—</b><small>Program yok</small></div>', unsafe_allow_html=True)
            c[2].markdown(f'<div class="pano-hucre"><b>{_gun_once(r["son"]) if r["son"] else "Hiç"}</b>'
                          f'<small>{"7+ gündür yok" if r["son"] and (bugun - r["son"]).days >= 7 else ""}</small></div>',
                          unsafe_allow_html=True)
            c[3].markdown(f'<div class="pano-hucre"><b>{"%" + format(r["form"], ".0f") if r["form"] is not None else "—"}</b>'
                          f'<small>son 14 gün</small></div>', unsafe_allow_html=True)
            etiketler = []
            if r["agri"] == 2:
                etiketler.append('<span class="etiket kirmizi">Belirgin ağrı</span>')
            elif r["agri"] == 1:
                etiketler.append('<span class="etiket turuncu">Hafif ağrı</span>')
            if r["zorlanma"] is not None:
                sinif = "kirmizi" if r["zorlanma"] >= 8 else "gri"
                etiketler.append(f'<span class="etiket {sinif}">Zorlanma {r["zorlanma"]:.0f}/10</span>')
            c[4].markdown(" ".join(etiketler) or '<span class="etiket gri">Bildirim yok</span>', unsafe_allow_html=True)
            son = r["o"]["son_seans"]
            c[5].button("Son seans", key=f"pano_ac_{sp['id']}", width="stretch", disabled=son is None,
                        help="Sporcunun en son seansını açar" if son else "Henüz seans yok",
                        on_click=son_seansi_ac, args=(sp, son["no"] if son else None))
    if bekleyen:
        st.caption("Onay bekleyen istekler: " + ", ".join(b["ad_soyad"] for b in bekleyen))


def kutlama_verisi(kayit):
    """Kutlama kartı için: başlık, alt yazı ve kazanılan lig puanı."""
    t = datetime.strptime(kayit["saat"], "%d.%m.%Y %H:%M").date()
    plan = next((p for p in gun_plani(durum.surumler, durum.seanslar, t) if p["egz"] == kayit["egzersiz"]), None)
    ad = KART_BILGI.get(kayit["egzersiz"], (EGZERSIZ_ADLARI[kayit["egzersiz"]],))[0]
    tam = plan is not None and kayit["toplam_tekrar"] >= max(plan["hedef"], 1)
    if plan and tam:
        baslik = "Günün programı tamamlandı!" if plan["yapilan"] >= plan["set"] else f"Set {plan['yapilan']} / {plan['set']} tamamlandı!"
    elif plan:
        baslik = "Yarım set kaydedildi"
    else:
        baslik = "Seans kaydedildi"
    puan = (SET_PUANI + (FORM_BONUSU if kayit["dogru_orani"] >= 90 else 0)) if tam else 0
    return baslik, f"{ad} · {kayit['toplam_tekrar']} tekrar · %{kayit['dogru_orani']:.0f} doğru form", puan, tam or not plan


def sonraki_set():
    egz = durum.dinlenme["egz"]
    durum.pop("dinlenme", None)
    durum.sayfa = "ana"
    durum.egzersiz = egz
    durum.otomatik_baslat = True  # kamera kurulumunda "Başlat"a basılmış gibi


def dinlenmeyi_bitir(goster):
    no = durum.pop("dinlenme", {}).get("no")
    if goster and no:
        seans_goster(no)
    else:
        sayfa_ac("ana")


def dinlenme_sayfasi():
    """Setler arası dinlenme: kutlama kartı + geri sayım halkası; süre bitince bip. Sonraki set kamerayı açar."""
    d = durum.dinlenme
    kayit = next((k for k in durum.seanslar if k["no"] == d["no"]), None)
    if kayit:
        baslik, alt, puan, iyi = kutlama_verisi(kayit)
        st.markdown(kutlama_karti(baslik, alt, puan, iyi), unsafe_allow_html=True)
    plan = next((p for p in gun_plani(durum.surumler, durum.seanslar, datetime.now().date()) if p["egz"] == d["egz"]), None)
    kalan_set = (plan["set"] - plan["yapilan"]) if plan else 0
    sol, sag = st.columns([1, 1], gap="large", vertical_alignment="center")
    halka = sol.empty()
    with sag:
        st.markdown(f'<div class="dinlenme-bilgi"><b>Dinlenme zamanı</b><span>Kalan {kalan_set} set · '
                    f'nefesini düzenle, su iç.</span></div>', unsafe_allow_html=True)
        st.button("Sonraki seti başlat", type="primary", icon=":material/play_arrow:", width="stretch",
                  on_click=sonraki_set)
        c1, c2 = st.columns(2)
        c1.button("Seans ayrıntıları", width="stretch", on_click=dinlenmeyi_bitir, args=(True,))
        c2.button("Bugünlük bitir", width="stretch", on_click=dinlenmeyi_bitir, args=(False,))
    ses = st.container(key="ses_alani").empty()
    while True:
        kalan = int(round(d["bitis"] - time.time()))
        halka.markdown(dinlenme_halkasi(max(kalan, 0), DINLENME_SN), unsafe_allow_html=True)
        if kalan <= 0:
            if not d.get("bip"):
                d["bip"] = True
                ses.audio(bip_sesi("basla", 1), format="audio/wav", autoplay=True)
            break
        time.sleep(1)


@st.dialog("Profil fotoğrafı", width="medium")
def foto_buyut():
    st.image(vt.profil_foto_yolu(kullanici["id"]), width="stretch")
    st.markdown(f'<p class="foto-alt">{escape(kullanici["ad_soyad"])}</p>', unsafe_allow_html=True)


def profil_sayfasi(rol_adi):
    """İsme tıklayınca açılan Profilim sayfası: fotoğraf, kişisel bilgiler, parola.
    Kullanıcı adı ve hesap türü değiştirilemez (hoca sporcuyu kullanıcı adıyla ekler)."""
    st.markdown('<p class="bolum-baslik">Profilim</p>', unsafe_allow_html=True)
    foto_var = vt.profil_foto_yolu(kullanici["id"]) is not None

    # Üst kart: büyük fotoğraf + ad + bağlantılar + fotoğraf yükleme
    with st.container(border=True, key="profil_ust"):
        sol, sag = st.columns([1, 3], gap="large", vertical_alignment="center")
        with sol:
            st.markdown(avatar_css("avatar_buyuk", foto_b64(kullanici["id"], kucuk=False),
                                   bas_harfler(kullanici["ad_soyad"]), 132, tiklanir=foto_var),
                        unsafe_allow_html=True)
            if st.button(" ", key="avatar_buyuk", help="Fotoğrafı büyüt" if foto_var else None) and foto_var:
                foto_buyut()
        with sag:
            if fizyo:
                sayi = len(vt.hastalari_getir(kullanici["id"]))
                bag = f"{sayi} sporcunuz var" if sayi else "Listenizde henüz sporcu yok"
            else:
                hocalar = vt.fizyoterapistleri_getir(kullanici["id"])
                bag = ("Spor hocanız: " + ", ".join(h["ad_soyad"] for h in hocalar)) if hocalar \
                    else "Henüz bir spor hocasına bağlı değilsiniz"
            st.markdown(f'<div class="profil-ad"><b>{escape(kullanici["ad_soyad"])}</b>'
                        f'<span>@{escape(kullanici["kullanici_adi"])} · {rol_adi}</span>'
                        f'<small>{escape(bag)}</small></div>', unsafe_allow_html=True)
            yuklenen = st.file_uploader("Profil fotoğrafı yükle (JPG, PNG; en fazla 8 MB)",
                                        type=["jpg", "jpeg", "png", "webp"], key="foto_yukle")
            if yuklenen is not None and durum.get("foto_son") != yuklenen.file_id:
                durum.foto_son = yuklenen.file_id  # aynı dosya her çalıştırmada yeniden kaydedilmesin
                try:
                    vt.profil_foto_kaydet(kullanici["id"], yuklenen.getvalue())
                except ValueError as e:
                    st.error(str(e))
                else:
                    durum.hesap_mesaji = "Profil fotoğrafınız güncellendi."
                    st.rerun()
            if foto_var:
                st.button("Fotoğrafı kaldır", icon=":material/delete:", type="tertiary",
                          on_click=lambda: (vt.profil_foto_sil(kullanici["id"]),
                                            durum.update(hesap_mesaji="Profil fotoğrafı kaldırıldı.")))

    bilgi, guvenlik = st.columns(2, gap="medium")
    with bilgi.container(border=True):
        st.markdown("**Kişisel bilgiler**")
        with st.form("ad_formu", border=False):
            yeni_ad = st.text_input("Ad soyad", value=kullanici["ad_soyad"], max_chars=60)
            st.text_input("Kullanıcı adı", value="@" + kullanici["kullanici_adi"], disabled=True,
                          help="Kullanıcı adı değiştirilemez; spor hocanız sizi bununla listesine ekler.")
            st.text_input("Hesap türü", value=rol_adi, disabled=True)
            if st.form_submit_button("Değişiklikleri kaydet", type="primary", icon=":material/save:"):
                try:
                    kullanici["ad_soyad"] = vt.ad_guncelle(kullanici["id"], yeni_ad)
                except ValueError as e:
                    st.error(str(e))
                else:
                    if not fizyo:  # hasta hesabında üzerinde çalışılan kişi de kendisidir
                        durum.hasta["ad_soyad"] = kullanici["ad_soyad"]
                    durum.hesap_mesaji = "Bilgileriniz güncellendi."
                    st.rerun()
        if not fizyo:  # gizlilik: sporcu isterse ligde görünmez
            st.toggle("Haftalık ligde görün", value=vt.lig_gorunurluk(kullanici["id"]), key="lig_gorunur",
                      on_change=lambda: vt.lig_gorunurluk(kullanici["id"], durum.lig_gorunur),
                      help="Kapalıyken diğer sporcular sizi ligde görmez ve puanınız hesaplanmaz.")
    with guvenlik.container(border=True):
        st.markdown("**Güvenlik**")
        with st.form("parola_formu", border=False, clear_on_submit=True):
            eski = st.text_input("Mevcut parola", type="password")
            yeni = st.text_input("Yeni parola (en az 6 karakter)", type="password")
            tekrar = st.text_input("Yeni parola (tekrar)", type="password")
            if st.form_submit_button("Parolayı değiştir", icon=":material/lock_reset:"):
                if yeni != tekrar:
                    st.error("Yeni parolalar birbirini tutmuyor.")
                else:
                    try:
                        vt.parola_degistir(kullanici["id"], eski, yeni)
                    except ValueError as e:
                        st.error(str(e))
                    else:
                        if durum.get("belirtec"):  # "beni hatırla" açıktı: bu cihaz için yeni çerez
                            durum.belirtec = vt.oturum_belirteci_olustur(kullanici["id"])
                            durum.cerez_yaz = True
                        durum.hesap_mesaji = "Parolanız değiştirildi. Diğer cihazlarda yeniden giriş gerekecek."
                        st.rerun()
    st.button("Çıkış yap", icon=":material/logout:", on_click=oturumu_kapat)


# ---------------- Kenar çubuğu ----------------
with st.sidebar:
    st.markdown(marka(), unsafe_allow_html=True)
    rol_adi = "Spor hocası" if fizyo else "Sporcu"
    st.markdown(avatar_css("profil_dugme", foto_b64(kullanici["id"]), bas_harfler(kullanici["ad_soyad"]), 42),
                unsafe_allow_html=True)
    hesap, cikis = st.columns([5, 1], gap="small", vertical_alignment="center")
    hesap.button(f"**{kullanici['ad_soyad']}**  \n{rol_adi}", key="profil_dugme",
                 width="stretch", disabled=durum.canli, on_click=profil_ac, help="Profilim",
                 type="primary" if durum.sayfa == "profil" else "secondary")
    cikis.button("", key="cikis_dugme", icon=":material/logout:", help="Çıkış yap", disabled=durum.canli,
                 on_click=oturumu_kapat)
    if mesaj := durum.pop("hesap_mesaji", None):
        st.toast(mesaj, icon=":material/check_circle:")

    if fizyo:  # hastalarım: seç / ekle / çıkar
        hastalar = vt.hastalari_getir(kullanici["id"])
        if hastalar:
            durum.hasta_listesi = {h["id"]: h for h in hastalar}
            durum.hasta_secimi = hasta["id"] if hasta and hasta["id"] in durum.hasta_listesi else None
            st.selectbox("Sporcu", list(durum.hasta_listesi), key="hasta_secimi",
                         format_func=lambda i: f"{durum.hasta_listesi[i]['ad_soyad']} "
                                               f"(@{durum.hasta_listesi[i]['kullanici_adi']})",
                         placeholder="Sporcu seçin", on_change=hasta_listeden_secildi, disabled=durum.canli)
        with st.popover("Sporcu ekle / çıkar", icon=":material/group_add:", width="stretch", disabled=durum.canli):
            st.text_input("Sporcunun kullanıcı adı", key="yeni_hasta", placeholder="Ör. ayse.yilmaz",
                          help="Sporcu önce kendisi 'Sporcu' olarak üye olur, kullanıcı adını size söyler.")
            st.button("İstek gönder", icon=":material/person_add:", on_click=hasta_ekle_formu, type="primary")
            st.caption("Sporcu isteği onaylayınca listenize eklenir. Her sporcunun tek spor hocası olur.")
            if durum.get("hasta_hatasi"):
                st.error(durum.pop("hasta_hatasi"))
            bekleyen = vt.istekleri_getir(kullanici["id"])
            if bekleyen:
                st.divider()
                st.markdown("**Onay bekleyen istekler**")
                for b in bekleyen:
                    c1, c2 = st.columns([3, 1], vertical_alignment="center")
                    c1.markdown(f"{escape(b['ad_soyad'])}  \n<small>@{escape(b['kullanici_adi'])}</small>",
                                unsafe_allow_html=True)
                    c2.button("İptal", key=f"istek_iptal_{b['id']}", type="tertiary",
                              on_click=vt.istek_iptal, args=(kullanici["id"], b["id"]))
            if hasta:
                st.divider()
                st.button(f"{hasta['ad_soyad']} adlı sporcuyu listemden çıkar", icon=":material/person_remove:",
                          on_click=hastayi_cikar, args=(hasta["id"],))
                st.caption("Sporcunun hesabı ve seansları silinmez; yalnızca listenizden çıkar.")
        st.divider()
    else:
        for istek in vt.istekleri_getir(kullanici["id"]):  # hocadan gelen bağlantı isteği: sporcu onaylar
            with st.container(border=True, key=f"istek_kart_{istek['id']}"):
                st.markdown(f'<div class="istek-baslik"><span>Bağlantı isteği</span><b>{escape(istek["ad_soyad"])}</b>'
                            f'<small>sizi sporcusu olarak eklemek istiyor. Onaylarsanız programınızı, seanslarınızı '
                            f've raporlarınızı görebilir.</small></div>', unsafe_allow_html=True)
                c1, c2 = st.columns(2)
                c1.button("Onayla", key=f"istek_onay_{istek['id']}", type="primary", width="stretch",
                          icon=":material/check:", on_click=istek_yanitla, args=(istek["id"], True))
                c2.button("Reddet", key=f"istek_red_{istek['id']}", width="stretch",
                          on_click=istek_yanitla, args=(istek["id"], False))
        fizyolar = vt.fizyoterapistleri_getir(kullanici["id"])
        if fizyolar:
            st.markdown('<div class="bag-satir"><span>Spor hocanız</span><b>'
                        + ", ".join(escape(f["ad_soyad"]) for f in fizyolar) + "</b></div>", unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="bag-satir"><span>Spor hocası</span><b>Henüz bağlı değil</b>'
                        f'<small>Kullanıcı adınızı (@{escape(kullanici["kullanici_adi"])}) '
                        f'spor hocanıza verin.</small></div>', unsafe_allow_html=True)

    ana_gorunum = durum.sayfa == "ana" or durum.canli
    etkin = "gecmis" if durum.sayfa in ("seans", "gun") else durum.sayfa  # gün ve seans, geçmişin altında
    menu = ([("sporcular", "Sporcularım", ":material/groups:")] if fizyo else []) + [
            ("ana", "Program" if fizyo else "Antrenman", ":material/assignment:" if fizyo else ":material/fitness_center:"),
            ("gecmis", "Seans geçmişi", ":material/calendar_month:"),
            ("rozetler", "Rozetler", ":material/military_tech:"),
            ("lig", "Haftalık lig", ":material/leaderboard:")]
    with st.container(key="menu"):
        for ad, etiket, simge in menu:
            hasta_gerekli = ad in ("ana", "gecmis", "rozetler") and hasta is None and fizyo
            st.button(etiket, key=f"menu_{ad}", icon=simge, width="stretch",
                      type="primary" if ad == etkin and not durum.canli else "secondary",
                      disabled=durum.canli or hasta_gerekli, on_click=sayfa_ac, args=(ad,))
    egzersiz = durum.egzersiz
    asagi = yukari = None
    program = durum.program.get(egzersiz) if egzersiz else None  # bu egzersiz hastaya atanmış mı
    if hasta is None or not ana_gorunum:
        pass  # hasta seçilmeden ya da seans görünümünde ayarlar gösterilmez
    elif fizyo:
        pass  # hocanın ayarları ana alandaki program panelinde
    elif egzersiz is not None:  # hasta: eşikler programdan (yoksa varsayılan); sol panelde gösterilmez
        _, asagi, yukari = EGZERSIZLER[egzersiz]
        if program:
            asagi, yukari = program["asagi"], program["yukari"]
    st.divider()


# ---------------- Ana alan ----------------

if durum.sayfa == "profil" and not durum.canli:
    profil_sayfasi(rol_adi)
    st.stop()

if not os.path.exists(MODEL_DOSYASI):
    st.markdown(f'<p class="ince-not">İlk başlatmada poz modeli (6 MB) internetten iner. İnternet yoksa '
                f'<a href="{MODEL_URL}">modeli indirip</a> bu klasöre <code>{MODEL_DOSYASI}</code> adıyla koyun.</p>',
                unsafe_allow_html=True)


def egzersiz_sec(ad):
    durum.egzersiz = ad


def program_paneli(egz):
    """Fizyoterapistin ana alanı: seçilen egzersizi hastaya atar ve ayarlarını belirler.
    Fizyoterapist kayıt yapmaz; kamera/video bölümü yalnızca hastada vardır."""
    p = durum.program.get(egz)
    _, v_asagi, v_yukari = EGZERSIZLER[egz]
    d = p or {"asagi": int(v_asagi), "yukari": int(v_yukari), "hedef": 10, "sure": 0, "gunler": [0, 2, 4], "set": 3}
    k = f"{hasta['id']}_{egz}"
    kutu = st.container(border=True)
    sol, sag = kutu.columns([3, 2], gap="medium")
    sag.markdown(nasil_durmali(egz), unsafe_allow_html=True)
    with sol:
        durum_yazisi = "Programda" if p else "Programda değil"
        st.markdown(f"**{escape(EGZERSIZ_ADLARI[egz])}** · {escape(hasta['ad_soyad'])} için program  \n"
                    f"<small>{durum_yazisi} · İzlenen: {escape(IZLENEN_ACI[egz])}</small>", unsafe_allow_html=True)
        gunler = st.pills("Antrenman günleri", list(range(7)), selection_mode="multi", default=d["gunler"],
                          format_func=lambda g: GUN_KISA[g], key=f"pg_{k}",
                          help="Sporcu bu egzersizi seçilen günlerde yapar; Antrenman sayfasında o günün planı görünür.")
        c1, c2, c3 = st.columns(3)
        setler = c1.number_input("Set sayısı", 1, 10, int(d["set"]), key=f"pset_{k}",
                                 help="Her set ayrı bir kayıttır; sporcu günde bu kadar set yapar.")
        hedef = c2.number_input("Set başına tekrar", 0, 100, int(d["hedef"]), key=f"ph_{k}",
                                help="Sporcu bu sayıya ulaşınca kayıt kendiliğinden durur (0 = sınır yok).")
        secenekler = sorted(set(SURE_SECENEKLERI) | {int(d["sure"])})
        sure = c3.selectbox("Süre sınırı", secenekler, index=secenekler.index(int(d["sure"])), key=f"ps_{k}",
                            format_func=lambda s: "Yok" if s == 0 else f"{s} s")
        asagi = st.slider("Aşağı eşiği (°)", 20, 170, int(d["asagi"]), key=f"pa_{k}")
        yukari = st.slider("Yukarı eşiği (°)", 30, 180, int(d["yukari"]), key=f"py_{k}")
        st.caption("Açı **aşağı eşiğinin** altına inip **yukarı eşiğinin** üstüne çıkınca 1 tekrar sayılır. "
                   "Hareket kısıtlılığı olan sporcularda eşikleri gevşetin.")
        if asagi >= yukari:
            st.error("Aşağı eşiği, yukarı eşiğinden küçük olmalı.")
        if not gunler:
            st.error("En az bir antrenman günü seçin.")
        degisti = p is None or (asagi, yukari, hedef, sure, sorted(gunler), setler) != \
            (p["asagi"], p["yukari"], p["hedef"], p["sure"], p["gunler"], p["set"])
        b1, b2 = st.columns(2)
        b1.button("Programı güncelle" if p else "Programa ekle", type="primary", width="stretch",
                  icon=":material/save:" if p else ":material/playlist_add:",
                  disabled=asagi >= yukari or not gunler or not degisti,
                  on_click=program_kaydet, args=(egz, asagi, yukari, hedef, sure, gunler, setler))
        b2.button("Programdan çıkar", icon=":material/playlist_remove:", width="stretch", disabled=p is None,
                  on_click=programdan_cikar, args=(egz,))
    ornek_video_paneli(egz)


def ornek_video_kaydet(egz):
    video = durum.get(f"ornek_yukle_{egz}")
    if video is not None:
        vt.ornek_video_kaydet(kullanici["id"], egz, video.name, video.getvalue())
        durum[f"ornek_mesaj_{egz}"] = True


def ornek_video_paneli(egz):
    """Hocanın örnek videosu: hoca egzersizi doğru yaptığı bir video yükler; sporcuları
    egzersizi seçince bu videoyu izleyebilir. Video bütün sporcularına görünür."""
    video = vt.ornek_video_getir(kullanici["id"], egz)
    kutu = st.container(border=True)
    sol, sag = kutu.columns([3, 2], gap="medium")
    with sol:
        st.markdown(f"**Örnek video** · {escape(EGZERSIZ_ADLARI[egz])}  \n"
                    "<small>Hareketin doğru yapılışını gösteren bir video yükleyin. Bütün sporcularınız bu "
                    "egzersizi seçince videoyu izleyebilir.</small>", unsafe_allow_html=True)
        st.file_uploader("Video yükle (mp4, webm, mov)" if not video else "Videoyu değiştir",
                         type=["mp4", "webm", "mov"], key=f"ornek_yukle_{egz}")
        if durum.get(f"ornek_yukle_{egz}") is not None:
            st.button("Örnek videoyu kaydet", type="primary", icon=":material/upload:",
                      key=f"ornek_kaydet_{egz}", on_click=ornek_video_kaydet, args=(egz,))
        if durum.pop(f"ornek_mesaj_{egz}", False):
            st.toast("Örnek video kaydedildi; sporcularınız artık izleyebilir.", icon=":material/check_circle:")
        if video:
            st.caption(f"Kayıtlı video · {video['guncelleme'][:16].replace('T', ' ')}")
            st.button("Örnek videoyu sil", icon=":material/delete:", key=f"ornek_sil_{egz}",
                      on_click=vt.ornek_video_sil, args=(kullanici["id"], egz))
        else:
            st.caption("Bu egzersiz için henüz örnek video yok.")
    with sag:
        if video:
            st.video(video["yol"])

if durum.sayfa == "sporcular" and fizyo and not durum.canli:
    sporcular_sayfasi()
    st.stop()

if hasta is None and durum.sayfa != "lig":  # fizyoterapist henüz hasta seçmedi (lig hastasız da açılır)
    if vt.hastalari_getir(kullanici["id"]):
        st.info("Çalışmak istediğiniz sporcuyu sol menüdeki **Sporcu** listesinden seçin.", icon=":material/arrow_back:")
    else:
        st.info("Listenizde henüz sporcu yok. Sporcunuz önce **Sporcu** olarak üye olsun; sonra sol menüdeki "
                "**Sporcu ekle / çıkar** ile kullanıcı adını yazarak listenize ekleyin.", icon=":material/group_add:")
    st.stop()


# ---------- Egzersiz kartları ----------
# Hastaya program atanmışsa hasta yalnızca programdaki egzersizleri görür
programli = not fizyo and bool(durum.program)
gosterilen = [e for e in EGZERSIZLER if e in durum.program] if programli else list(EGZERSIZLER)

yeni_rozetler = durum.pop("yeni_rozetler", [])  # az önce biten seansla açılan rozet seviyeleri
for ad, seviye in yeni_rozetler:
    st.toast(f"Yeni rozet: **{ad}** · Seviye {seviye}!", icon=":material/military_tech:")
if yeni_rozetler:
    st.balloons()

if durum.sayfa in ("ana", "rozetler", "lig") and not durum.canli:  # seri, rozetler ve lig
    liste = rozetler(durum.seanslar, durum.program, surumler=durum.surumler)
    seri, en_uzun = seri_hesapla(durum.seanslar, durum.surumler)
    # Haftalık lig: hocanın sporcuları, bu hafta PLANDAN tamamlanan setlere göre (her pazartesi sıfırlanır)
    bugun_t = datetime.now().date()
    lig = []
    for uye in vt.lig_verisi(kullanici["id"]):
        puan, set_sayisi = lig_puani(uye["surumler"], uye["seanslar"], bugun_t)
        lig.append({"id": uye["id"], "ad_soyad": uye["ad_soyad"], "puan": puan, "set": set_sayisi})
    lig.sort(key=lambda u: (-u["puan"], u["ad_soyad"].lower()))
    lig_gizli = not fizyo and not vt.lig_gorunurluk(kullanici["id"])
    kalan_gun = 6 - datetime.now().weekday()
    kalan = "bugün bitiyor" if kalan_gun == 0 else f"{kalan_gun} gün kaldı"
    if fizyo:
        lider = lig[0] if lig and lig[0]["puan"] else None
        lig_satiri = ((lider["ad_soyad"].split()[0] if lider else f"{len(lig)} sporcu"),
                      (f"lider · {lider['puan']} puan · {kalan}" if lider else f"henüz puan yok · {kalan}"))
    elif lig_gizli:
        lig_satiri = ("Gizli", "ligde görünmüyorsunuz · Profilim'den açılır")
    elif lig:
        ben = next(u for u in lig if u["id"] == kullanici["id"])
        sira = 1 + sum(u["puan"] > ben["puan"] for u in lig)
        lig_satiri = (f"{sira}. sıra", f"{len(lig)} kişi · {ben['puan']} puan · {kalan}")
    else:
        lig_satiri = ("—", "spor hocanıza bağlanınca katılırsınız")

    if durum.sayfa == "ana":
        if fizyo:
            st.markdown(sayfa_basligi("Program", f"{hasta['ad_soyad']} için egzersiz atayın ve ilerlemesini izleyin"),
                        unsafe_allow_html=True)
        else:
            ilk_ad = kullanici["ad_soyad"].split()[0]
            st.markdown(sayfa_basligi(f"Merhaba, {ilk_ad}",
                                      "Serini sürdürmek için bugün de antrenman yap." if seri else
                                      "Bir egzersiz seçip bugünkü antrenmanına başla."), unsafe_allow_html=True)
        st.markdown(ozet_kartlari(seri, en_uzun, liste, lig_satiri), unsafe_allow_html=True)
        if durum.program:  # haftalık plan: hangi gün hangi egzersiz, kaç set; bugün vurgulu
            bugun = datetime.now().date()
            hafta = hafta_plani(durum.surumler, durum.seanslar, bugun)
            sonraki = sonraki_antrenman(durum.surumler, bugun)
            adlar = {e: KART_BILGI.get(e, (EGZERSIZ_ADLARI[e],))[0] for e in EGZERSIZ_ADLARI}
            st.markdown(hafta_plani_html(hafta, adlar, GUN_KISA, GUN_UZUN,
                                         f"{GUN_UZUN[sonraki.weekday()]}, {sonraki.day} {AYLAR[sonraki.month - 1]}"
                                         if sonraki else None, sahip="Sporcunun" if fizyo else "Bugünkü"),
                        unsafe_allow_html=True)
        if fizyo and durum.seanslar:  # hoca için: son 8 hafta plana uyum (sütun) ve doğru form (çizgi)
            with st.container(border=True, key="ilerleme_kutu"):
                st.markdown('<div class="plan-ust" style="margin-bottom:0.2rem"><div><span>İlerleme · son 8 hafta</span>'
                            '<b>Plana uyum ve doğru form</b></div><div class="tk-lejant" style="margin:0">'
                            '<span><i style="background:var(--vurgu)"></i>Plana uyum %</span>'
                            '<span><i class="iyi"></i>Doğru form %</span></div></div>', unsafe_allow_html=True)
                st.altair_chart(ilerleme_grafigi(ilerleme_verisi(durum.surumler, durum.seanslar, datetime.now().date()),
                                                 PALET["koyu" if st.context.theme.type == "dark" else "acik"]),
                                width="stretch")
    elif durum.sayfa == "rozetler":
        kimin = f"{hasta['ad_soyad']} adlı sporcunun rozetleri" if fizyo else "Antrenman yaptıkça seviye atlayan rozetleriniz"
        st.markdown(sayfa_basligi("Rozetler", kimin), unsafe_allow_html=True)
        st.markdown(rozet_paneli(liste, seri, en_uzun, hafta_seridi(durum.seanslar)), unsafe_allow_html=True)
        st.stop()
    else:
        st.markdown(sayfa_basligi("Haftalık lig", "Sporcularınızın bu haftaki plana uyum sıralaması" if fizyo else
                                  "Spor hocanızın sporcuları arasında bu haftaki sıralamanız; "
                                  "lig her pazartesi sıfırlanır"), unsafe_allow_html=True)
        with st.container(border=True):
            if lig_gizli:
                st.info("Ligde görünmüyorsunuz; puanınız hesaplanmıyor ve diğer sporcular sizi görmüyor. "
                        "**Profilim** sayfasından açabilirsiniz.", icon=":material/visibility_off:")
            elif lig:
                st.markdown(lig_tablosu(lig, None if fizyo else kullanici["id"], kalan_gun, tam_ad=fizyo,
                                        kural=f"Plandaki her tamamlanan set {SET_PUANI} puan, %90 ve üstü doğru "
                                              f"formla yapılan set +{FORM_BONUSU}. Plan dışı fazladan seans puan getirmez."),
                            unsafe_allow_html=True)
            else:
                st.markdown(bos_durum("kupa", "Lig henüz boş", "Spor hocanıza bağlanınca onun diğer sporcularıyla "
                                      "her hafta plana uyum puanıyla yarışırsınız."), unsafe_allow_html=True)
        st.stop()

if durum.sayfa == "gecmis" and not durum.canli:
    gecmis_sayfasi()
    st.stop()

if durum.sayfa == "gun" and not durum.canli and durum.get("takvim_gun"):
    gun_sayfasi()
    st.stop()

if durum.sayfa == "dinlenme" and not durum.canli and durum.get("dinlenme"):
    dinlenme_sayfasi()
    st.stop()

if durum.sayfa == "ana" and not durum.canli:  # kartlar yalnızca ana sayfada; kamera açıkken gizli
    baslik_yazisi = ("Programınız" if programli else
                     f"{hasta['ad_soyad']} için egzersiz atayın" if fizyo else "Egzersiz seçin")
    st.markdown(f'<p class="bolum-baslik">{escape(baslik_yazisi)}</p>', unsafe_allow_html=True)
    kartlar = st.columns(max(3, min(len(gosterilen), 5)), gap="small")  # az egzersizde kartlar çok daralmasın
    for sutun, ad in zip(kartlar, gosterilen):
        secili = ad == egzersiz
        baslik, aciklama = KART_BILGI.get(ad, (EGZERSIZ_ADLARI.get(ad, ad), IZLENEN_ACI.get(ad, "")))
        p = durum.program.get(ad)
        if p:  # programdaki egzersiz: set × tekrar ve günler
            aciklama = f"{set_metni(p)} · {gun_metni(p['gunler'])}"
        if fizyo:
            rozet = '<em class="rozet">✓ Programda</em>' if p else ""
        else:
            rozet = '<em class="rozet bugun">Bugün</em>' if p and datetime.now().weekday() in p["gunler"] else ""
        with sutun.container(border=True, key=f"kart_sec_{ad}" if secili else f"kart_{ad}"):
            st.markdown(f'<div class="kart">{rozet}{kart_simgesi(ad) if ad in KART_BILGI else ""}'
                        f'<div><b>{escape(baslik)}</b><span>{escape(aciklama)}</span></div></div>',
                        unsafe_allow_html=True)
            st.button("Seçili" if secili else "Seç", key=f"sec_{ad}", width="stretch",
                      type="primary" if secili else "secondary",
                      icon=":material/check_circle:" if secili else None,
                      on_click=egzersiz_sec, args=(ad,))
    st.write("")

if durum.sayfa == "seans" and not durum.canli:
    pass  # seans görünümü: yalnızca aşağıdaki sonuç
elif egzersiz is None and not durum.canli:
    if fizyo:
        st.info("Sporcuya atamak istediğiniz egzersizi yukarıdan seçin; günleri, set × tekrarı ve eşikleri "
                "belirleyip programa ekleyin. Sporcunun seansları sol menüdeki **Seans geçmişi** bölümünde.",
                icon=":material/arrow_upward:")
    else:
        pass  # sporcu: plan kartı ve egzersiz kartları yeterli yönlendirme
elif fizyo:
    program_paneli(egzersiz)
else:
    if not durum.canli:  # hocanın örnek videosu (varsa); kamera açıkken gizli
        for ornek in vt.ornek_videolari_getir(kullanici["id"], hasta["id"], egzersiz):
            with st.expander(f"Örnek video · {ornek['hoca']}: "
                             f"{EGZERSIZ_ADLARI[egzersiz]} nasıl yapılır?"):
                st.video(ornek["yol"])
        # Eşikler ve hedef: sporcu görür, değiştiremez (sol panel yerine burada)
        st.markdown(ayar_kutucuklari("Spor hocanızın ayarları" if program else "Varsayılan ayarlar",
                                     IZLENEN_ACI[egzersiz], program, asagi, yukari), unsafe_allow_html=True)
    kaynak = st.radio("Kaynak", ["Canlı kamera", "Video yükle"], horizontal=True,
                      disabled=durum.canli, label_visibility="collapsed")

    # ---------- Canlı kamera ----------
    alan = st.empty()  # kurulum ve canlı ekran aynı yeri kullanır; eski öğeler ekranda kalmaz
    if kaynak == "Canlı kamera":
        with alan.container():
            if durum.get("kamera_hatasi"):
                st.error(durum.pop("kamera_hatasi"))
            if not durum.canli:
                kutu = st.container(border=True)
                metin, cizim = kutu.columns([3, 2], gap="medium", vertical_alignment="center")
                cizim.markdown(nasil_durmali(egzersiz), unsafe_allow_html=True)
                adim1, adim2 = kurulum_adimlari(egzersiz)
                metin.markdown(
                    f'<ol class="adimlar"><li>{adim1}</li><li>{adim2}</li>'
                    "<li><b>Başlat</b>'a basın, geri sayım bitince egzersize başlayın.</li>"
                    "<li>Bitirince <b>Durdur ve raporla</b>'ya basın.</li></ol>", unsafe_allow_html=True)
                c = kutu.columns([1, 1, 1, 1])
                kamera_no = c[0].number_input("Kamera numarası", 0, 5, 0,
                                              help="Dizüstünün kendi kamerası genelde 0'dır. "
                                                   "Harici USB kamera için 1 deneyin.")
                hazirlik = c[1].number_input("Geri sayım (s)", 0, 15, 5,
                                             help="Yerinize geçmeniz için süre; bu sürede sayım yapılmaz.")
                if program:  # fizyoterapistin belirlediği hedef ve süre: kilitli
                    sure_siniri, hedef = program["sure"], program["hedef"]
                    kilit = "Spor hocanız belirledi."
                    c[2].text_input("Süre sınırı", f"{sure_siniri} s" if sure_siniri else "Yok", disabled=True,
                                    help=kilit)
                    c[3].text_input("Hedef tekrar", str(hedef) if hedef else "Sınır yok", disabled=True,
                                    help=kilit + " Bu sayıya ulaşınca kayıt kendiliğinden durur.")
                else:
                    sure_siniri = c[2].selectbox("Süre sınırı", SURE_SECENEKLERI,
                                                 format_func=lambda s: "Yok" if s == 0 else f"{s} s")
                    hedef = c[3].number_input("Hedef tekrar (0 = yok)", 0, 100, 0,
                                              help="Bu sayıya ulaşınca kayıt kendiliğinden durur.")
                ses_acik = kutu.toggle("Sesli geri bildirim", value=True,
                                       help="Doğru tekrarda tiz, hatalı tekrarda pes bir bip çalar. "
                                            "Form bozulunca ne yapmanız gerektiği sesli söylenir "
                                            "(ör. \"Kolunu düz tut\").")

                hasta_hatirlatici(kutu, "kamera")
                if (kutu.button("Başlat", type="primary", disabled=asagi >= yukari, icon=":material/videocam:")
                        or durum.pop("otomatik_baslat", False)):
                    kamera = cv2.VideoCapture(int(kamera_no))
                    if not kamera.isOpened():
                        kamera.release()
                        st.error(
                            f"{kamera_no} numaralı kamera açılamadı. Şunları deneyin:\n"
                            "- Kamerayı kullanan başka bir uygulamayı (Zoom, Meet, `egzersiz.py`) kapatın.\n"
                            "- Kamera numarasını 1 yapın.\n"
                            "- Linux'ta kamera izni: `ls /dev/video*` ile cihazın göründüğünü kontrol edin.")
                    else:
                        try:
                            durum.seans = Seans(egzersiz, asagi, yukari)
                        except Exception as e:
                            kamera.release()
                            st.error(f"Poz modeli yüklenemedi: {e}")
                            st.stop()
                        durum.kamera = kamera
                        durum.canli = True
                        durum.baslangic = time.monotonic()
                        durum.ayarlar = {"hazirlik": hazirlik, "sure": sure_siniri, "hedef": hedef,
                                         "ses": ses_acik}
                        durum.secili = None
                        st.rerun()

            else:  # kamera açık
                ayar = durum.ayarlar
                sol, sag = st.columns([3, 2], gap="medium")
                goruntu_alani = sol.empty()
                panel_alani = sag.empty()
                # Kurulum ekranından kalan soluk öğeleri (ör. "Başlat") canlı takip sırasında gizle
                st.markdown("<style>[data-stale='true']{display:none !important}</style>",
                            unsafe_allow_html=True)
                if sag.button("Durdur ve raporla", type="primary", icon=":material/stop_circle:",
                              width="stretch"):
                    canli_bitir()
                    st.rerun()

                ses_alani = sag.container(key="ses_alani").empty()  # görünmez oynatıcı (CSS ile gizli)
                ses_sayaci = 0
                uyari_sesi_caldi = False  # her tekrarda en fazla bir sesli form uyarısı
                son_konusma = -10.0       # sesli uyarılar üst üste binmesin
                son_sayim = None          # geri sayımda en son bip çalınan sayı
                kamera, seans = durum.kamera, durum.seans
                bitti = False
                while not bitti:
                    ok, kare = kamera.read()
                    if not ok:
                        durum.kamera_hatasi = ("Kameradan görüntü gelmiyor. Kablo ya da bağlantı kopmuş olabilir; "
                                               "kamerayı kullanan başka bir uygulama varsa kapatıp tekrar başlatın.")
                        break
                    gecen = time.monotonic() - durum.baslangic
                    kalan_hazirlik = ayar["hazirlik"] - gecen

                    if kalan_hazirlik > 0:  # geri sayım: sadece görüntü
                        h, w = kare.shape[:2]
                        sayi_yazi = str(int(kalan_hazirlik) + 1)
                        if ayar.get("ses") and sayi_yazi != son_sayim:  # her yeni sayıda bir bip
                            son_sayim = sayi_yazi
                            ses_sayaci += 1
                            ses_alani.audio(bip_sesi("sayim", ses_sayaci), format="audio/wav", autoplay=True)
                        for kalinlik, renk in ((22, (36, 28, 23)), (10, (245, 230, 215))):
                            cv2.putText(kare, sayi_yazi, (w // 2 - 45, h // 2 + 45),
                                        cv2.FONT_HERSHEY_DUPLEX, 4, renk, kalinlik, cv2.LINE_AA)
                        panel_alani.markdown(canli_panel(0, 0, None, asagi, yukari, "yukari", [], 0,
                                                         ayar["hedef"], hazirlik=int(kalan_hazirlik) + 1),
                                             unsafe_allow_html=True)
                    else:
                        if son_sayim is not None and son_sayim != "basla":  # geri sayım az önce bitti
                            son_sayim = "basla"
                            ses_sayaci += 1
                            ses_alani.audio(bip_sesi("basla", ses_sayaci), format="audio/wav", autoplay=True)
                        zaman = gecen - ayar["hazirlik"]
                        onceki_sayi, onceki_hatali = seans.sayac.sayi, seans.sayac.hatali
                        kare = seans.kare_isle(kare, zaman)
                        panel_alani.markdown(canli_panel(
                            seans.sayac.sayi, seans.sayac.hatali, seans.son_aci if seans.poz_var else None,
                            asagi, yukari, seans.sayac.durum, seans.son_uyarilar, zaman, ayar["hedef"],
                            taraf=seans.taraf, egzersiz=seans.egzersiz),
                            unsafe_allow_html=True)
                        if ayar.get("ses"):
                            # Öncelik: tekrar bipi > form uyarısı (her tekrarda bir kez)
                            sesli_uyari = None
                            if seans.sayac.sayi > onceki_sayi:  # tekrar tamamlandı
                                ses_sayaci += 1
                                tur = "hatali" if seans.sayac.hatali > onceki_hatali else "dogru"
                                ses_alani.audio(bip_sesi(tur, ses_sayaci), format="audio/wav", autoplay=True)
                                uyari_sesi_caldi = False
                            elif seans.son_ascii_uyarilar and not uyari_sesi_caldi and zaman - son_konusma > 2.5:
                                sesli_uyari = seans.son_ascii_uyarilar[0]
                                uyari_sesi_caldi = True
                            if sesli_uyari:
                                ses_sayaci += 1
                                yol = uyari_ses_dosyasi(sesli_uyari)  # kayıt yoksa kısa uyarı bipi
                                ses_alani.audio(konusma_sesi(yol, ses_sayaci) if yol else bip_sesi("uyari", ses_sayaci),
                                                format="audio/wav", autoplay=True)
                                son_konusma = zaman
                        if ayar["sure"] and zaman >= ayar["sure"]:
                            bitti = True
                        if ayar["hedef"] and seans.sayac.sayi >= ayar["hedef"]:
                            bitti = True

                    goruntu_alani.image(cv2.cvtColor(ekran_boyutu(kare), cv2.COLOR_BGR2RGB), width="stretch")

                canli_bitir()
                st.rerun()

    # ---------- Video yükleme ----------
    else:
        yukleme, cizim = st.columns([3, 2], gap="medium", vertical_alignment="center")
        with yukleme:
            yuklenen = st.file_uploader("Video yükle", type=["mp4", "mov", "avi", "mkv", "webm"])
            st.caption("İpucu: Kişi kadrajda baştan ayağa görünmeli ve kameraya **yandan** (sol ya da sağ yanı) dönük olmalı.")
        cizim.markdown(nasil_durmali(egzersiz), unsafe_allow_html=True)

        if yuklenen:
            hasta_hatirlatici(st.container(), "video")
        if yuklenen and st.button("Analiz et", type="primary", disabled=asagi >= yukari):
            video_ozeti = hashlib.sha256(yuklenen.getbuffer()).hexdigest()
            if vt.video_daha_once_yuklendi(hasta["id"], video_ozeti):
                st.error("Bu video daha önce yüklenmiş. Aynı video ikinci kez kaydedilmez; yeni bir çekim yükleyin.")
                st.stop()
            klasor = tempfile.mkdtemp()
            yol = os.path.join(klasor, yuklenen.name)
            with open(yol, "wb") as f:
                f.write(yuklenen.getbuffer())
            cubuk = st.progress(0.0, text="Video işleniyor...")
            try:
                sonuc = videoyu_isle(yol, egzersiz, asagi, yukari, cikti_klasoru=klasor,
                                     ilerleme=lambda o: cubuk.progress(o, text=f"Video işleniyor... %{o * 100:.0f}"))
            except Exception as e:
                cubuk.empty()
                st.error(f"Analiz başarısız oldu: {e}")
                st.stop()
            cubuk.empty()
            cekim = video_cekim_tarihi(yol)  # eski bir video bugünün planını doldurmasın: çekildiği güne yazılır
            if cekim and cekim.date() != datetime.now().date():
                durum.hesap_mesaji = (f"Video {cekim.day} {AYLAR[cekim.month - 1]} tarihinde çekilmiş; "
                                      f"seans o güne kaydedildi.")
            seans_ekle(sonuc, yuklenen.name, video_ozeti, cekim)
            st.rerun()  # seans görünümüne geç

# ---------------- Sonuçlar ----------------
kayit = secili_seans()
if kayit and not durum.canli and durum.sayfa == "seans":
    sonuc, video_adi = kayit["sonuc"], kayit["kaynak"]
    st.markdown('<div id="seans-sonucu"></div>', unsafe_allow_html=True)
    tarih = datetime.strptime(kayit["saat"], "%d.%m.%Y %H:%M")
    egz_adi = KART_BILGI.get(sonuc.egzersiz, (EGZERSIZ_ADLARI[sonuc.egzersiz],))[0]
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="yol_cubugu"):
        st.button("Seans geçmişi", icon=":material/arrow_back:", type="tertiary", key="yol_gecmis",
                  on_click=sayfa_ac, args=("gecmis",))
        st.markdown('<span class="yol-ayrac">›</span>', unsafe_allow_html=True)
        st.button(f"{tarih.day} {AYLAR[tarih.month - 1]}", type="tertiary", key="yol_gun",
                  on_click=gun_ac, args=(tarih.date(),))
        st.markdown(f'<span class="yol-ayrac">›</span><span class="yol-son">{escape(egz_adi)}</span>',
                    unsafe_allow_html=True)
    kim = f"{kayit['kisi'] or hasta['ad_soyad']} · " if fizyo else ""
    st.markdown(sayfa_basligi(EGZERSIZ_ADLARI[sonuc.egzersiz],
                              f"{kim}{tarih.day} {AYLAR[tarih.month - 1]} {tarih.year}, {tarih:%H:%M} · {video_adi}"),
                unsafe_allow_html=True)
    if durum.pop("kaydir", False):  # kenar çubuğundan seans seçildi: sayfayı sonuca kaydır
        components.html("""<script>
            const hedef = () => window.parent.document.getElementById("seans-sonucu");
            let deneme = 0;
            const kaydir = () => { const h = hedef();
                if (h) h.scrollIntoView({behavior: "smooth", block: "start"});
                else if (deneme++ < 20) setTimeout(kaydir, 100); };
            setTimeout(kaydir, 150);
        </script>""", height=0)

    # İşlemler: rapor indirme ve silme, başlığın hemen altında tek satır
    taban = f"seans{kayit['no']}_" + os.path.splitext(video_adi)[0].replace(" ", "_").replace(":", "")
    with st.container(horizontal=True, gap="small", key="seans_islemleri"):
        st.download_button("PDF rapor", pdf_raporu(sonuc, kayit["kisi"], video_adi, kayit["not"]),
                           f"{taban}_rapor.pdf", "application/pdf", type="primary", icon=":material/picture_as_pdf:",
                           width="content")
        with st.popover("Veriyi indir", icon=":material/download:", width="content"):
            st.download_button("Tekrar tablosu (CSV)", csv_raporu(sonuc), f"{taban}_tekrarlar.csv", "text/csv",
                               icon=":material/table:", width="stretch")
            st.download_button("Kare verisi (CSV)", kare_csv(sonuc), f"{taban}_kareler.csv", "text/csv",
                               icon=":material/timeline:", width="stretch")
            if sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video):
                with open(sonuc.islenmis_video, "rb") as f:
                    st.download_button("İşlenmiş video", f.read(), f"{taban}_islenmis.mp4", "video/mp4",
                                       icon=":material/movie:", width="stretch")
        if vt.seans_silebilir_mi(kullanici["id"], hasta["id"]):  # hocası olan sporcu silemez
            with st.popover("Sil", icon=":material/delete:", width="content"):
                st.markdown(f"**{EGZERSIZ_ADLARI[sonuc.egzersiz]} · {kayit['saat']}** silinsin mi?")
                st.caption("Silme geri alınamaz; seansın videosu, raporu ve notu da kalıcı olarak silinir.")
                st.button("Evet, sil", key=f"sil_{kayit['no']}", type="primary", icon=":material/delete:",
                          on_click=seans_sil, args=(kayit["no"],))

    if durum.get("kutlama") == kayit["no"]:  # az önce biten seans: bir kez kutlama kartı
        durum.kutlama = None
        baslik, alt, puan, iyi = kutlama_verisi(kayit)
        st.markdown(kutlama_karti(baslik, alt, puan, iyi), unsafe_allow_html=True)

    m = st.columns(4)
    m[0].metric("Toplam tekrar", sonuc.toplam_tekrar)
    m[1].metric("Hatalı tekrar", sonuc.hatali_tekrar)
    m[2].metric("Doğru form", f"%{sonuc.dogru_orani:.0f}")
    m[3].metric("Poz tespit oranı", f"%{sonuc.tespit_orani:.0f}")
    plandaki = durum.program.get(sonuc.egzersiz)
    if plandaki and plandaki["hedef"] and sonuc.toplam_tekrar < plandaki["hedef"]:
        st.info(f"Bu seans set hedefine ({plandaki['hedef']} tekrar) ulaşmadığı için programda **yarım set** "
                f"olarak görünür ve tamamlanan setlere sayılmaz.", icon=":material/info:")

    geri_bildirim_bolumu(kayit)

    if sonuc.tespit_orani < 80:
        st.warning("Poz karelerin önemli bir kısmında bulunamadı; sonuçlar eksik olabilir. "
                   "Işığı, kamera açısını ve kadrajı kontrol edin.")
    if hasattr(sonuc, "taraf_metni"):
        st.caption(f"Ölçülen taraf: {sonuc.taraf_metni}")
    st.markdown(f'<div class="not-kutu">{escape(degerlendirme_metni(sonuc))}</div>', unsafe_allow_html=True)

    sol, sag = st.columns([1, 1])
    with sol:
        st.subheader("İşlenmiş video")
        if sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video):
            st.video(sonuc.islenmis_video)
        else:
            st.caption("Bu seans için video kaydı yok.")
    with sag:
        st.subheader("Açının zamana göre değişimi")
        if len(sonuc.kareler):
            st.altair_chart(aci_grafigi(sonuc, st.context.theme.type), width="stretch")
            st.caption("Kesikli çizgiler eşikleri, turuncu bantlar hatalı tekrarları, "
                       "üstteki sayılar tekrar numaralarını gösterir.")
        else:
            st.write("Hiçbir karede poz bulunamadı.")
        if sonuc.uyari_sayilari:
            st.subheader("Form uyarıları")
            st.dataframe(pd.DataFrame([{"Uyarı": u, "Süre (s)": round(n / sonuc.fps, 1)}
                                       for u, n in sonuc.uyari_sayilari.most_common()]),
                         hide_index=True, width="stretch")

    st.subheader("Tekrar ayrıntıları")
    if sonuc.toplam_tekrar:
        t = sonuc.tekrarlar  # ayrıntılı sütunlar (başlangıç, bitiş, min/maks) CSV indirmede
        tablo = pd.DataFrame({
            "Tekrar": t["tekrar"],
            "Süre": t["sure_s"].round(1),
            "Hareket aralığı": t["hareket_araligi"].round(0),
            "Form": [u if h else "Doğru" for h, u in zip(t["hatali"].astype(bool), t["uyarilar"].fillna(""))],
        })
        st.dataframe(tablo, hide_index=True, width="stretch", column_config={
            "Tekrar": st.column_config.NumberColumn(width="small"),
            "Süre": st.column_config.NumberColumn(format="%.1f sn", width="small"),
            "Hareket aralığı": st.column_config.ProgressColumn(format="%d°", min_value=0, max_value=180, width="medium"),
            "Form": st.column_config.TextColumn(width="large"),
        })
    else:
        st.write("Tamamlanmış tekrar tespit edilmedi.")

    # Fizyoterapist notu: yalnızca fizyoterapist yazar; hasta okur. Kaydedilen not PDF'e girer.
    st.subheader("Spor hocasının notu")
    if fizyo:
        with st.form(key=f"not_formu_{kayit['no']}", border=True):
            not_alani = st.text_area("Not (rapora eklenir, sporcu da görür)", value=kayit["not"], height=100,
                                     placeholder="Örn. 3. tekrardan sonra dizinde ağrı hissetti.")
            if st.form_submit_button("Notu kaydet", type="primary", icon=":material/save:"):
                vt.seans_notu_kaydet(kullanici["id"], kayit["no"], not_alani)
                kayit["not"] = not_alani.strip()
                st.toast("Not kaydedildi; PDF raporuna eklendi.", icon=":material/check_circle:")
                st.rerun()
    elif kayit["not"]:
        st.markdown(f'<div class="not-kutu">{escape(kayit["not"])}</div>', unsafe_allow_html=True)
        st.caption("Notu yalnızca spor hocanız yazabilir.")
    else:
        st.caption("Spor hocanız bu seansa not eklediğinde burada görünür.")


