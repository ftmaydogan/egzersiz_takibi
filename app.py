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
import threading
import time
import wave
from datetime import datetime, timedelta

import cv2
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from streamlit import runtime
from streamlit.runtime.scriptrunner import get_script_run_ctx

import veritabani as vt
from egzersiz import EGZERSIZLER, MODEL_DOSYASI, MODEL_URL, MODELLER
from goruntu import FILTRE_ADLARI, IYILESTIRME_ADLARI
from isleme import EGZERSIZ_ADLARI, IZLENEN_ACI, Seans, uyari_ses_dosyasi, video_cekim_tarihi, videoyu_isle
from rapor import csv_raporu, degerlendirme_metni, kare_csv, pdf_raporu
from html import escape

from plan import FORM_BONUSU, ilerleme_verisi, uyum, GUN_KISA, GUN_UZUN, SET_PUANI, gun_durumu, gun_plani, lig_puani, gun_metni, hafta_plani, set_metni, sonraki_antrenman
from rozetler import TANIMLAR, hafta_seridi, kazanilanlar, rozetler, seri_hesapla
from stil import (PALET, DISLI_IKON, KOPYA_IKON, hoca_secim_karti, tema_betigi, cam_betigi, sporcu_arama_betigi, kenar_arka_plan, figur_arka_plan, giris_arka_plan, giris_tanitim, hareketli_logo, avatar_css, hoca_karti, bos_durum, ilerleme_grafigi, kutlama_karti, dinlenme_halkasi, hafta_plani_html, marka, bas_harfler, sayfa_basligi, plan_satiri, takvim_hucresi, takvim_lejant, KART_BILGI, aci_grafigi, canli_panel, css, kart_simgesi, kurulum_adimlari, nasil_durmali, KISA_AD, canli_uyari, durum_karti, lig_gizli_gorsel, puan_rehberi, kart_html,
                  ayar_kutucuklari, lig_tablosu, ozet_kartlari, rozet_paneli, ust_bant)

st.set_page_config(page_title="Egzersiz Takibi", page_icon="🦵", layout="wide")
st.markdown(css(st.context.theme.type), unsafe_allow_html=True)

durum = st.session_state

# Tema uygulama açıkken değişince palet yeniden çalıştırmaya kadar eski temada kalıyordu: betik gizli düğmeye
# basıp yeniden çalıştırır. Kamera açıkken yok (yeniden çalıştırma canlı seansı bitirir).
if not durum.get("canli"):
    with st.container(key="tema_kutu"):  # CSS ile gizli: sayfada yer kaplamaz
        st.button("tema", key="tema_yenile")
        components.html(tema_betigi(st.context.theme.type), height=0)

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
    # Hoca bir sporcuyu açınca önce o sporcunun genel bakışı; sporcu kendi antrenman sayfasıyla başlar
    durum.sayfa = "genel" if hasta and durum.kullanici["rol"] == vt.FIZYOTERAPIST else "ana"


# Hocanın seçili sporcuya ait sayfaları (üstte sporcu başlığı ve sekmeler görünür)
SPORCU_SAYFALARI = ("genel", "ana", "gecmis", "gun", "seans")


def menu_ac(ad):
    """Sol menü. Hoca genel sayfalara (Sporcularım, lig, sporcu ekle) geçince seçili sporcu bırakılır."""
    if durum.kullanici["rol"] == vt.FIZYOTERAPIST and durum.get("hasta") is not None:
        hasta_sec(None)
    sayfa_ac(ad)


def oturum_ac(kullanici, hatirla=False):
    """Giriş başarılı. Hasta kendi seanslarıyla açılır; fizyoterapist hasta seçerek başlar.
    hatirla: tarayıcıya 30 günlük oturum çerezi yazılır."""
    durum.kullanici = kullanici
    if kullanici["rol"] == vt.FIZYOTERAPIST:
        hasta_sec(None)
        durum.sayfa = "sporcular"  # hoca önce bütün sporcularının özetini görür; sporcuyu oradan açar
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
    """Giriş ekranı: solda uygulamanın tanıtımı, sağda giriş / üye ol kartı; arka planda sırayla değişen fotoğraflar."""
    if durum.pop("cerez_sil", False):
        cerez_betigi("", 0)
    st.markdown(giris_arka_plan(), unsafe_allow_html=True)
    st.write("")
    tanitim, form = st.columns([1.15, 1], gap="large", vertical_alignment="center")
    with tanitim:
        components.html(hareketli_logo(st.context.theme.type, "giris"), height=84)  # açılıp kapanan logo
    tanitim.markdown(giris_tanitim(logo=False), unsafe_allow_html=True)
    with form.container(border=True, key="giris_karti"):
        st.markdown('<div class="giris-baslik"><b>Hoş geldiniz</b>'
                    '<span>Hesabınıza giriş yapın ya da yeni hesap açın.</span></div>', unsafe_allow_html=True)
        giris, uyelik = st.tabs(["Giriş yap", "Üye ol"])
        with giris, st.form("giris_formu", border=False):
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
        with uyelik:
            # Hesap türü formun dışında: seçilince davet kodu alanı yalnızca spor hocasında görünsün
            rol = st.segmented_control("Hesap türü", [vt.HASTA, vt.FIZYOTERAPIST], default=vt.HASTA,
                                       format_func={vt.HASTA: "Sporcu", vt.FIZYOTERAPIST: "Spor hocası"}.get,
                                       key="uyelik_rol", width="stretch") or vt.HASTA
            with st.form("uyelik_formu", border=False):
                ad_soyad = st.text_input("Ad soyad", placeholder="Ör. Ayşe Yılmaz")
                yeni_ad = st.text_input("Kullanıcı adı", placeholder="Ör. ayse.yilmaz", autocomplete="username",
                                        help="Küçük harf, rakam, nokta ve alt çizgi; 3-30 karakter.")
                yeni_parola = st.text_input("Parola", type="password", autocomplete="new-password",
                                            help="En az 6 karakter.")
                tekrar = st.text_input("Parola (tekrar)", type="password", autocomplete="new-password")
                davet = ""
                if rol == vt.FIZYOTERAPIST:
                    davet = st.text_input("Davet kodu", type="password",
                                          help="Spor hocası hesabı yalnızca davet koduyla açılır.")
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
        sn = (durum.program.get(sonuc.egzersiz) or {}).get("dinlenme", DINLENME_SN)
        durum.dinlenme = {"egz": sonuc.egzersiz, "no": kayit["no"], "bitis": time.time() + sn, "toplam": sn}


def ana_sayfaya():
    sayfa_ac("ana")


def sayfa_ac(ad):
    """Sol menüden sayfa değiştirir: "ana" (antrenman/program), "gecmis", "rozetler", "lig", "profil"."""
    durum.sayfa = ad
    durum.secili = None
    durum.egzersiz = None
    durum.pop("seans_kaynagi", None)


def takvim_ay_degistir(adim):
    yil, ay = durum.takvim_ay
    ay += adim
    durum.takvim_ay = (yil + (ay - 1) // 12, (ay - 1) % 12 + 1)


def seans_sil(no):
    """Seansı hesaptan kalıcı olarak siler. Açıksa ana sayfaya dönülür."""
    vt.seans_sil(kullanici["id"], no)
    durum.seanslar = [k for k in durum.seanslar if k["no"] != no]
    if durum.secili == no:
        if durum.kullanici["rol"] == vt.FIZYOTERAPIST:  # pencere kapanır, hoca bulunduğu sayfada kalır
            durum.pop("seans_pencere", None)
            durum.secili = None
        else:
            sayfa_ac("gecmis")


def hoca_istegi(hoca_kullanici_adi):
    """Sporcu "Hocanı seç" sayfasındaki karttan spor hocasına bağlantı isteği gönderir; hoca onaylayınca bağlanır."""
    try:
        hoca = vt.hoca_istegi_gonder(kullanici["id"], hoca_kullanici_adi)
    except (ValueError, PermissionError) as e:
        durum.hoca_hatasi = str(e)
        return
    durum.hesap_mesaji = f"{hoca['ad_soyad']} adlı spor hocasına istek gönderildi. Onaylayınca bağlanacaksınız."


def istek_yanitla(hasta_id, onay):
    """Hoca sporcunun isteğini onaylar ya da reddeder."""
    try:
        vt.istek_yanitla(kullanici["id"], hasta_id, onay)
    except (ValueError, PermissionError) as e:
        durum.hesap_mesaji = str(e)
        return
    durum.hesap_mesaji = "Sporcu listenize eklendi." if onay else "İstek reddedildi."


def hastayi_cikar(hasta_id):
    vt.hasta_cikar(kullanici["id"], hasta_id)
    hasta_sec(None)
    durum.sayfa = "sporcular"


def son_seansi_ac(sporcu, no):
    hasta_sec(sporcu)
    seans_goster(no)


def sporcuya_git(sporcu, sayfa):
    """Panodaki satırdan sporcuyu seçip ilgili sayfasını açar (sol menüden ayrıca seçmek gerekmesin)."""
    hasta_sec(sporcu)
    sayfa_ac(sayfa)


def hasta_listeden_secildi():
    hasta_sec(durum.hasta_listesi.get(durum.hasta_secimi))


PANEL_ANAHTARLARI = ("pa", "py", "ph", "ps", "pg", "pset", "pdin", "ptal")


def panel_sifirla(egz):
    """Program panelinin bu egzersizdeki girişlerini unutur; panel kayıtlı değerlerle yeniden açılır."""
    for k in PANEL_ANAHTARLARI:
        durum.pop(f"{k}_{hasta['id']}_{egz}", None)


def program_tazele():
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    durum.surumler = vt.program_surumleri(kullanici["id"], hasta["id"])
    durum.pop(f"tablo_{hasta['id']}", None)  # program tablosu kayıtlı programdan yeniden çizilsin


def program_kaydet(egz, asagi, yukari, hedef, sure, gunler, setler, dinlenme, talimat=None):
    try:
        vt.program_kaydet(kullanici["id"], hasta["id"], egz, asagi, yukari, hedef, sure, gunler, setler, dinlenme,
                          talimat)
    except ValueError as e:
        st.toast(str(e), icon=":material/warning:")
        return
    program_tazele()
    st.toast(f"{EGZERSIZ_ADLARI[egz]}, {hasta['ad_soyad']} adlı sporcunun programına kaydedildi.", icon=":material/check_circle:")


def programdan_cikar(egz):
    vt.programdan_cikar(kullanici["id"], hasta["id"], egz)
    program_tazele()
    panel_sifirla(egz)  # panel varsayılan değerlere dönsün
    st.toast(f"{EGZERSIZ_ADLARI[egz]} programdan çıkarıldı.", icon=":material/playlist_remove:")


@st.dialog("Programdan çıkarılsın mı?")
def cikarma_onayi(egzersizler):
    """Programdan çıkarma geri alınamaz bir işlem gibi algılanmasın diye önce onay ister."""
    adlar = ", ".join(EGZERSIZ_ADLARI[e] for e in egzersizler)
    st.write(f"**{adlar}**, {hasta['ad_soyad']} adlı sporcunun programından çıkarılacak. "
             "Geçmiş seansları silinmez; bugünden sonraki günlerde bu egzersiz planda görünmez.")
    c1, c2 = st.columns(2)
    if c1.button("Evet, çıkar", type="primary", width="stretch"):
        for e in egzersizler:
            programdan_cikar(e)
        durum.pop(f"tablo_{hasta['id']}", None)
        st.rerun()
    if c2.button("Vazgeç", width="stretch"):
        st.rerun()


@st.dialog("Hocanızdan ayrılmak istiyor musunuz?")
def hocadan_ayrilma_onayi(hoca):
    st.write(f"**{hoca['ad_soyad']}** artık programınızı ve seanslarınızı göremeyecek; programınız kapanacak. "
             "Seanslarınız ve geçmişiniz silinmez. Sonra yeni bir hocaya istek gönderebilirsiniz.")
    c1, c2 = st.columns(2)
    if c1.button("Evet, ayrıl", type="primary", width="stretch"):
        vt.hocadan_ayril(kullanici["id"])
        hasta_sec(kullanici)
        durum.hesap_mesaji = "Spor hocanızdan ayrıldınız."
        st.rerun()
    if c2.button("Vazgeç", width="stretch"):
        st.rerun()


@st.dialog("Sporcu listeden çıkarılsın mı?")
def sporcu_cikarma_onayi(sporcu):
    st.write(f"**{sporcu['ad_soyad']}** listenizden çıkarılacak ve programı kapanacak. Sporcunun hesabı ve "
             "seansları silinmez; tekrar eklenmesi için sporcunun yeniden istek göndermesi gerekir.")
    c1, c2 = st.columns(2)
    if c1.button("Evet, çıkar", type="primary", width="stretch"):
        hastayi_cikar(sporcu["id"])
        st.rerun()
    if c2.button("Vazgeç", width="stretch"):
        st.rerun()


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
    if durum.kullanici["rol"] == vt.FIZYOTERAPIST:  # hoca: arkadaki sayfa yerinde kalır, seans pencerede açılır
        durum.seans_pencere = no
        return
    durum.egzersiz = None
    durum.sayfa = "seans"
    durum.kaydir = True  # sayfa aşağıdaysa sonucun başına çık
    durum.pop("seans_kaynagi", None)


def bildirimden_seans_ac(no):
    """Genel bakıştaki bildirimden seans açılır; geri dönüş genel bakışa olur."""
    seans_goster(no)
    durum.seans_kaynagi = "genel"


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


@st.cache_resource
def _acik_kamera():
    """Sunucuda açık olan kamera ve sahibi olan oturum. Sayfa yenilenince ya da sekme kapanınca Streamlit eski
    oturumun betiğini durdurur ve kamera açık kalır; bu gözcü sahipsiz kalan kamerayı birkaç saniyede bırakır."""
    kayit = {}

    def gozcu():
        while True:
            time.sleep(2)
            oturum = kayit.get("oturum")
            if oturum and runtime.exists() and not runtime.get_instance().is_active_session(oturum):
                kayit.pop("oturum", None)
                kamera = kayit.pop("kamera", None)
                if kamera is not None:
                    kamera.release()
    threading.Thread(target=gozcu, daemon=True).start()
    return kayit


def kamera_ac(numara):
    """Önceden açık kalan kamerayı kapatıp kamerayı açar ve bu oturuma kaydeder."""
    kayit = _acik_kamera()
    kayit.pop("oturum", None)
    eski = kayit.pop("kamera", None)
    if eski is not None:
        eski.release()
        time.sleep(0.3)  # işletim sistemi cihazı bıraksın
    kamera = cv2.VideoCapture(numara)
    ctx = get_script_run_ctx()
    if kamera.isOpened() and ctx is not None:
        kayit["kamera"], kayit["oturum"] = kamera, ctx.session_id
    return kamera


def canli_bitir():
    """Kamerayı kapatır, seansı raporlanabilir sonuca çevirir."""
    kamerayi_kapat()
    seans = durum.pop("seans", None)
    durum.canli = False
    durum.pop("duraklatildi", None)
    durum.pop("duraklama_basi", None)
    durum.pop("bitir_onayi", None)
    if seans is not None and seans.kare_no > 0:
        with st.spinner("Kayıt hazırlanıyor..."):
            sonuc = seans.bitir()
        if sonuc.toplam_tekrar:
            seans_ekle(sonuc, "Canlı kamera")
        else:  # boş seans geçmişe, seriye ve rozetlere girmesin
            durum.setdefault("kamera_hatasi", "Tekrar algılanmadı, seans kaydedilmedi.")


def devam_ettir():
    """Duraklamadan ya da bitirme penceresinden dönüş: duraklamada geçen süre geri sayıma, süre sınırına ve sayıma katılmaz."""
    durum.baslangic += time.monotonic() - durum.pop("duraklama_basi", time.monotonic())
    durum.duraklatildi = False
    durum.bitir_onayi = False
    for _ in range(8):  # duraklarken kamerada biriken eski kareleri at
        durum.kamera.grab()


def bitis_penceresi():
    """"Bitir"e basınca açılan onay penceresi: yarım kayıt uyarısı ve Evet / Vazgeç. Pencere kapatılırsa set kaldığı yerden sürer."""
    def icerik():
        if (durum.get("ayarlar") or {}).get("hedef", 0):  # hedefe ulaşan set zaten kendiliğinden biter; buradaysa yarım kalır
            st.warning("Seansınız yarım kaydedilecek.", icon=":material/warning:")
        c1, c2 = st.columns(2, gap="small")
        if c1.button("Evet, bitir", type="primary", icon=":material/check:", width="stretch", key="bitir_evet"):
            canli_bitir()
            st.rerun()
        if c2.button("Vazgeç", icon=":material/undo:", width="stretch", key="bitir_vazgec"):
            devam_ettir()
            st.rerun()
    st.dialog("Seti bitirelim mi?", width="medium", on_dismiss=devam_ettir)(icerik)()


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


def ekran_boyutu(kare, genislik=1280):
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
    if not fizyo:  # hocada sporcunun adı ve sekmeler zaten üstte
        st.markdown(sayfa_basligi("Seans geçmişi", "Takvimde antrenman yaptığınız günler renkli görünür"),
                    unsafe_allow_html=True)
    if not durum.seanslar:
        st.markdown(bos_durum("takvim", "Henüz seans yok", "İlk antrenmanınızı yaptığınızda takviminiz burada "
                              "dolmaya başlar; her günün planını ve seanslarını buradan görürsünüz."), unsafe_allow_html=True)
        return
    bugun = datetime.now().date()
    tarihli = [(datetime.strptime(k["saat"], "%d.%m.%Y %H:%M"), k) for k in durum.seanslar]
    if "takvim_ay" not in durum:  # ilk açılışta en son seansın ayı
        son = max(t for t, _ in tarihli)
        durum.takvim_ay = (son.year, son.month)
    yil, ay = durum.takvim_ay

    ust = st.columns([5, 0.8, 0.8, 1.8], vertical_alignment="center", gap="small")
    ust[0].markdown(f'<p class="ay-adi">{AYLAR[ay - 1]} {yil}</p>', unsafe_allow_html=True)
    ust[1].button("", icon=":material/chevron_left:", key="ay_geri", help="Önceki ay",
                  on_click=takvim_ay_degistir, args=(-1,), width="stretch")
    ust[2].button("", icon=":material/chevron_right:", key="ay_ileri", help="Sonraki ay",
                  on_click=takvim_ay_degistir, args=(1,), width="stretch")
    ust[3].button("Bugün", key="ay_bugun", width="stretch",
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
    if not fizyo:  # hocada yol çubuğu sporcu başlığının yerinde (yol_cubugu)
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="yol_cubugu"):
            st.button("Seans geçmişi", icon=":material/arrow_back:", type="tertiary", key="yol_gecmis",
                      on_click=sayfa_ac, args=("gecmis",))
            st.markdown(f'<span class="yol-ayrac">›</span><span class="yol-son">{secili.day} {AYLAR[secili.month - 1]}</span>',
                        unsafe_allow_html=True)
    st.markdown(sayfa_basligi(f"{secili.day} {AYLAR[secili.month - 1]} {secili.year}",
                              goreli + (f" · {hasta['ad_soyad']}" if fizyo else "")), unsafe_allow_html=True)
    plan = gun_plani(durum.surumler, durum.seanslar, secili) if durum.surumler else []
    gunun = sorted(((datetime.strptime(k["saat"], "%d.%m.%Y %H:%M"), k) for k in durum.seanslar
                    if datetime.strptime(k["saat"], "%d.%m.%Y %H:%M").date() == secili), key=lambda x: x[0])

    # 1) Plan: spor hocasının istediği ve ne kadarının yapıldığı (yalnızca özet satırları)
    if plan:
        yapilan, toplam = sum(p["yapilan"] for p in plan), sum(p["set"] for p in plan)
        kim = "Spor hocanızın planı" if not fizyo else "Atadığınız plan"
        st.markdown(f'<p class="bolum-baslik">{kim} · {yapilan}/{toplam} set tamamlandı</p><div class="gun-plan">'
                    + "".join(plan_satiri(p, KART_BILGI.get(p["egz"], (EGZERSIZ_ADLARI[p["egz"]],))[0],
                                          secili < bugun, genis=True) for p in plan) + "</div>",
                    unsafe_allow_html=True)
    elif durum.surumler:
        st.markdown('<p class="bolum-baslik">Plan</p>', unsafe_allow_html=True)
        st.caption("Bu gün için planlanmış egzersiz yok; dinlenme günü.")

    # 2) Yapılanlar: o gün gerçekten kaydedilen antrenmanlar
    baslik = "Yapılan antrenmanlar" if fizyo else "Antrenmanlarım"
    st.markdown(f'<p class="bolum-baslik" style="margin-top:1.4rem">{baslik} · {len(gunun)}</p>', unsafe_allow_html=True)
    if not gunun:
        st.caption("Bu günde kayıtlı antrenman yok." if secili <= bugun else "Bu gün henüz gelmedi.")
        return
    seans_kartlari(gunun, planlar={p["egz"]: p for p in plan} if durum.surumler else None)


def seans_kartlari(liste, planlar=None):
    """Antrenman kartları (3 sütun); tıklanınca seans açılır. Her kart üç satır:
      1) egzersiz ve saat (+ hoca notu varsa),
      2) planlıysa ne sayıldığı: "1. set tamamlandı ✓" / "Yarım set · hedef 10 tekrar" / "Ekstra set" / "Plan dışı",
      3) gerçek sayılar: "8 tekrar: 6 doğru · 2 hatalı" (yüzde yok; neyin oranı olduğu karışmasın).
    planlar: {egzersiz: o günün plan kaydı}; liste eskiden yeniye sıralı olmalı (ilk hedefe ulaşanlar planlı set)."""
    planlar = planlar or {}
    sayilan = {}
    sutunlar = st.columns(3, gap="small")
    for i, (t, k) in enumerate(liste):
        egz, tekrar = k["egzersiz"], k["toplam_tekrar"]
        ad = KART_BILGI.get(egz, (EGZERSIZ_ADLARI.get(egz, egz),))[0]
        dogru = round(tekrar * k["dogru_orani"] / 100)
        hatali = tekrar - dogru
        satirlar = [f"**{ad}** · {t:%H:%M}" + (" · :blue[hoca notu var]" if k["not"] else "")]
        if planlar:
            p = planlar.get(egz)
            if p is None:
                satirlar.append(":gray[Plan dışı]")
            elif tekrar == 0:
                satirlar.append(":gray[**Tekrar yapılmadı**]")
            elif tekrar >= max(p["hedef"], 1) and sayilan.get(egz, 0) < p["set"]:
                sayilan[egz] = sayilan.get(egz, 0) + 1
                satirlar.append(f":green[**{sayilan[egz]}. set tamamlandı ✓**]")
            elif tekrar >= max(p["hedef"], 1):
                satirlar.append(":blue[**Ekstra set**]")
            else:
                satirlar.append(f":orange[**Yarım set**] · hedef {p['hedef']} tekrar")
        if tekrar:
            satirlar.append(f"{tekrar} tekrar: :green[{dogru} doğru] · " + (f":red[{hatali} hatalı]" if hatali else "0 hatalı"))
        elif not planlar:  # planlıyken durum satırı ("Tekrar yapılmadı") zaten söylüyor
            satirlar.append(":gray[Hiç tekrar sayılmadı]")
        sutunlar[i % 3].button("  \n".join(satirlar), key=f"seans_{k['no']}", width="stretch",
                               on_click=seans_goster, args=(k["no"],))


AGRI_ADLARI = ["Ağrı yok", "Hafif ağrı", "Belirgin ağrı"]


def not_bolumu(kayit):
    """Spor hocasının notu: hoca yazar (PDF'e girer), sporcu okur. Not yoksa sporcuya kısa bir satır."""
    if fizyo:
        with st.form(key=f"not_formu_{kayit['no']}", border=True):
            st.markdown("**Spor hocasının notu** · sporcu görür, PDF raporuna eklenir")
            not_alani = st.text_area("Not", value=kayit["not"], height=90, label_visibility="collapsed",
                                     placeholder="Ör. 3. tekrardan sonra gövde öne eğildi; tempoyu düşür.")
            if st.form_submit_button("Notu kaydet", type="primary", icon=":material/save:"):
                vt.seans_notu_kaydet(kullanici["id"], kayit["no"], not_alani)
                kayit["not"] = not_alani.strip()
                st.toast("Not kaydedildi; PDF raporuna eklendi.", icon=":material/check_circle:")
                st.rerun()
    elif kayit["not"]:
        st.markdown(f'<div class="hoca-notu"><span>Spor hocanızın notu</span><p>{escape(kayit["not"])}</p></div>',
                    unsafe_allow_html=True)


def geri_bildirim_bolumu(kayit):
    """Sporcu: seans sonrası zorlanma (RPE 1-10) ve ağrı bildirir. Hoca: bildirimi görür, belirgin ağrıda uyarı."""
    if kayit.get("zorlanma") is not None:
        agri = kayit.get("agri") or 0
        not_html = f'<p>“{escape(kayit["sporcu_notu"])}”</p>' if kayit.get("sporcu_notu") else ""
        st.markdown(f'<div class="geri-bildirim agri{agri}"><span>Sporcunun bildirimi</span>'
                    f'<div><b>{"Zorlanma " + str(kayit["zorlanma"]) + "/10" if kayit["zorlanma"] else "Zorlanma belirtilmedi"}</b>'
                    f'<b>{AGRI_ADLARI[agri]}</b></div>{not_html}</div>',
                    unsafe_allow_html=True)
        return
    if fizyo:
        st.caption("Sporcu bu seans için henüz zorlanma ve ağrı bildirmedi.")
        return
    with st.form(key=f"geri_bildirim_{kayit['no']}", border=True):
        st.markdown("**Bu seans nasıldı?** Spor hocanız bildiriminizi görür.")
        c1, c2 = st.columns([3, 2], gap="medium")
        zorlanma = c1.slider("Ne kadar zorlandınız?", 0, 10, 0,
                             help="0 = belirtmek istemiyorum, 1 = çok kolay, 5 = orta, 8 = zor, 10 = son gücümle (RPE ölçeği)")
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


_GUN_HARF = "PSÇPCCP"
_GUN_DURUM = {"tamam": "tamamlandı", "eksik": "yarım kaldı", "kacti": "kaçırıldı", "plan": "planlı", None: "dinlenme"}


def hafta_seridi_html(surumler, seanslar, bugun):
    """Bu haftanın yedi günü yedi küçük yuvarlak: yeşil = tamam, amber = yarım, kırmızı = kaçırıldı,
    kesikli = planlı, silik = dinlenme. Bugün mavi halkalı."""
    pazartesi = bugun - timedelta(days=bugun.weekday())
    noktalar = []
    for i in range(7):
        g = pazartesi + timedelta(days=i)
        durumu = gun_durumu(surumler, seanslar, g, bugun)
        sinif = (durumu or "yok") + (" bugun" if g == bugun else "")
        noktalar.append(f'<i class="hd {sinif}" title="{GUN_UZUN[i]} · {_GUN_DURUM[durumu]}">{_GUN_HARF[i]}</i>')
    return '<div class="hafta-seridi">' + "".join(noktalar) + "</div>"


def form_egrisi_html(seanslar, bugun):
    """Son 14 günün doğru form oranı (günlük, tekrar ağırlıklı) için minik çizgi grafik; 2 günden az veri varsa boş."""
    gunluk = {}
    for k in seanslar:
        g = datetime.strptime(k["saat"], "%d.%m.%Y %H:%M").date()
        if 0 <= (bugun - g).days < 14 and k["toplam_tekrar"]:
            a = gunluk.setdefault(g, [0.0, 0])
            a[0] += k["toplam_tekrar"] * k["dogru_orani"]
            a[1] += k["toplam_tekrar"]
    noktalar = sorted((g, a[0] / a[1]) for g, a in gunluk.items())
    if len(noktalar) < 2:
        return ""
    genislik, yukseklik = 84, 28
    alt, ust = min(v for _, v in noktalar) - 6, max(v for _, v in noktalar) + 6
    if ust - alt < 24:
        ort = (ust + alt) / 2
        alt, ust = ort - 12, ort + 12
    ilk = bugun - timedelta(days=13)
    xy = [((g - ilk).days / 13 * (genislik - 6) + 3, yukseklik - 3 - (v - alt) / (ust - alt) * (yukseklik - 6)) for g, v in noktalar]
    fark = noktalar[-1][1] - noktalar[0][1]
    renk = "#2E9E3E" if fark >= 3 else "#E5484D" if fark <= -3 else "var(--vurgu)"
    yon = "yükseliyor" if fark >= 3 else "düşüyor" if fark <= -3 else "sabit"
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    return (f'<svg class="spark" viewBox="0 0 {genislik} {yukseklik}" role="img" aria-label="Form eğrisi: {yon}">'
            f'<title>Son 14 günde form {yon} ({fark:+.0f} puan)</title>'
            f'<polyline points="{pts}" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" '
            f'style="stroke:{renk}"/><circle cx="{xy[-1][0]:.1f}" cy="{xy[-1][1]:.1f}" r="3" style="fill:{renk}"/></svg>')


def sporcular_sayfasi():
    """Hocanın panosu: her sporcunun bu haftaki plana uyumu, son antrenmanı, formu ve ağrı/zorlanma bildirimi.
    Dikkat isteyenler (belirgin ağrı, 2+ kaçırılan gün, 7 gündür antrenman yok) üstte ve kırmızı çerçeveli."""
    ozetler = vt.sporcu_ozetleri(kullanici["id"])
    if not ozetler:
        st.markdown(sayfa_basligi("Sporcularım", ""), unsafe_allow_html=True)
        st.markdown(bos_durum("grup", "Henüz sporcunuz yok",
                              "Sporcular \u201cHocanı seç\u201d sayfasında sizi seçip istek gönderir; onayladığınızda burada görünür."),
                    unsafe_allow_html=True)
        st.button("Sporcu istekleri", icon=":material/person_add:", type="primary", on_click=menu_ac, args=("davet",))
        return
    bugun = datetime.now().date()
    pazartesi = bugun - timedelta(days=bugun.weekday())
    # Bu ziyarette "Yeni" etiketi: hocanın panoya önceki bakışından sonra gelen bildirimler
    if "pano_onceki" not in durum:
        durum.pano_onceki = vt.pano_bakisi(kullanici["id"], yeni=True)
    onceki = datetime.fromisoformat(durum.pano_onceki) if durum.pano_onceki else None
    satirlar = []
    for o in ozetler:
        yapilan, planli, kacti = uyum(o["surumler"], o["seanslar"], pazartesi, bugun)
        son7 = [k for k in o["seanslar"] if (bugun - datetime.strptime(k["saat"], "%d.%m.%Y %H:%M").date()).days < 7]
        agri = max([k["agri"] or 0 for k in son7 if k["agri"] is not None], default=None)
        zorlanmalar = [k["zorlanma"] for k in son7 if k["zorlanma"]]  # 0 = belirtilmedi
        en_zor = max(zorlanmalar, default=None)  # ortalama tek kötü günü gizlemesin
        tekrar = sum(k["toplam_tekrar"] for k in o["seanslar"])
        form = sum(k["toplam_tekrar"] * k["dogru_orani"] for k in o["seanslar"]) / tekrar if tekrar else None
        son = datetime.strptime(o["son_seans"]["saat"], "%d.%m.%Y %H:%M").date() if o["son_seans"] else None
        hareketsiz = son is None or (bugun - son).days >= 7
        nedenler = []  # ağrı ve zorlanma Bildirim sütununda; burada yalnızca devamla ilgili uyarılar
        if kacti >= 2:
            nedenler.append(f"Bu hafta {kacti} gün kaçırdı")
        if hareketsiz and o["surumler"]:
            nedenler.append("7+ gündür antrenman yok")
        yeni = onceki is not None and any(
            (k["agri"] or k["zorlanma"] or k["sporcu_notu"])
            and datetime.strptime(k["saat"], "%d.%m.%Y %H:%M") > onceki for k in son7)
        uyari = bool(nedenler) or bool(agri) or (en_zor is not None and en_zor >= 8)
        acil = agri == 2 or (en_zor is not None and en_zor >= 8) or "7+ gündür antrenman yok" in nedenler
        parcalar = ([ "Belirgin ağrı" ] if agri == 2 else ["Hafif ağrı"] if agri == 1 else [])
        if en_zor is not None:
            parcalar.append(f"Zorlanma {en_zor}/10")
        parcalar += nedenler
        satirlar.append(dict(o=o, yapilan=yapilan, planli=planli, kacti=kacti, agri=agri, form=form, son=son,
                             zorlanma=en_zor, nedenler=nedenler, yeni=yeni, uyari=uyari, acil=acil,
                             durum="acil" if acil else "dikkat" if uyari else "yolunda",
                             detay=" · ".join(parcalar) or "Sorun bildirmedi"))
    satirlar.sort(key=lambda r: (0 if r["acil"] else 1 if r["uyari"] else 2, r["o"]["sporcu"]["ad_soyad"].lower()))

    toplam_yapilan, toplam_planli = sum(r["yapilan"] for r in satirlar), sum(r["planli"] for r in satirlar)
    dikkat_sayi = sum(r["uyari"] for r in satirlar)
    uyum_yazi = (f" · bu hafta plana uyum %{100 * toplam_yapilan / toplam_planli:.0f}" if toplam_planli else "")
    dikkat_yazi = f" · {dikkat_sayi} sporcu dikkat istiyor" if dikkat_sayi else ""
    st.markdown(sayfa_basligi("Sporcularım", f"{len(satirlar)} sporcu{uyum_yazi}{dikkat_yazi}"), unsafe_allow_html=True)
    # Filtre (Tümü / Dikkat isteyen) ve arama. Arama tarayıcıda, yazdıkça satırları süzer (Enter beklemez).
    filtre, ara = st.columns([2, 3], vertical_alignment="center")
    secim = filtre.segmented_control(
        "Filtre", ["tum", "dikkat"], default="tum", key="pano_filtre", label_visibility="collapsed",
        format_func=lambda f: f"Tümü · {len(satirlar)}" if f == "tum" else f"Dikkat isteyen · {dikkat_sayi}")
    ara.text_input("Sporcu ara", key="pano_ara", placeholder="Sporcu ara: ad ya da kullanıcı adı",
                   label_visibility="collapsed", icon=":material/search:")
    if secim == "dikkat":
        satirlar = [r for r in satirlar if r["uyari"]]
    if not satirlar:
        st.caption("Dikkat isteyen sporcu yok.")
        return
    components.html(sporcu_arama_betigi(), height=0)
    oranlar = [3, 2.6, 2.6, 0.5]
    bas = st.columns(oranlar, gap="small")
    for sutun, ad in zip(bas, ["Sporcu", "Bu hafta", "Durum", ""]):
        sutun.markdown(f'<div class="pano-bas">{ad}</div>', unsafe_allow_html=True)
    bugun = datetime.now().date()
    DURUM_YAZI = {"acil": "Acil", "dikkat": "Dikkat", "yolunda": "Yolunda"}
    for r in satirlar:
        sp = r["o"]["sporcu"]
        with st.container(key=f"pano_satir_{sp['id']}{'-uyari' if r['acil'] else ''}"):
            c = st.columns(oranlar, gap="small", vertical_alignment="center")
            harfler = "".join(p[0] for p in sp["ad_soyad"].split()[:2])
            ara_metni = escape(f'{sp["ad_soyad"]} {sp["kullanici_adi"]}', quote=True)
            c[0].markdown(f'<div class="pano-kisi" data-ara="{ara_metni}"><i>{escape(harfler)}</i>'
                          f'<div><b>{escape(sp["ad_soyad"])}</b>'
                          f'<small>@{escape(sp["kullanici_adi"])}</small></div></div>', unsafe_allow_html=True)
            if r["planli"]:
                yuzde = 100 * r["yapilan"] / r["planli"]
                c[1].markdown(f'<div class="pano-hucre">{hafta_seridi_html(r["o"]["surumler"], r["o"]["seanslar"], bugun)}'
                              f'<small>{r["yapilan"]}/{r["planli"]} set · son antrenman '
                              f'{_gun_once(r["son"]).lower() if r["son"] else "yok"}</small></div>', unsafe_allow_html=True)
            else:
                c[1].markdown('<div class="pano-hucre"><b>—</b><small>Program yok</small></div>', unsafe_allow_html=True)
            yeni = ' <span class="etiket yeni">Yeni</span>' if r["yeni"] else ""
            c[2].markdown(f'<div class="pano-hucre"><span class="durum durum-{r["durum"]}">{DURUM_YAZI[r["durum"]]}</span>{yeni}'
                          f'<small>{escape(r["detay"])}</small></div>', unsafe_allow_html=True)
            c[3].button("Aç", key=f"pano_ac_{sp['id']}", width="stretch", on_click=sporcuya_git, args=(sp, "genel"))
    st.markdown('<p class="pano-bos" style="display:none">Aramaya uyan sporcu yok.</p>', unsafe_allow_html=True)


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
    if puan and not fizyo and not vt.lig_gorunurluk(kullanici["id"]):
        puan = 0  # ligde görünmeyen sporcuya puan gösterilmez
    return baslik, f"{ad} · {kayit['toplam_tekrar']} tekrar · %{kayit['dogru_orani']:.0f} doğru form", puan, tam or not plan


def bugune_basla(egz):
    """Antrenman sayfasındaki "Antrenmana başla": sıradaki egzersiz seçilir ve kamera geri sayımla açılır."""
    durum.egzersiz = egz
    durum.otomatik_baslat = True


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


@st.fragment(run_every=1)
def dinlenme_sayaci(d):
    """Geri sayım halkası. Sayfayı meşgul eden döngü yerine saniyede bir yalnızca bu parça yenilenir;
    böylece önceki ekrandan kalan öğeler silinir. Süre bitince bir kez bip çalar."""
    kalan = int(round(d["bitis"] - time.time()))
    st.markdown(dinlenme_halkasi(max(kalan, 0), d.get("toplam", DINLENME_SN)), unsafe_allow_html=True)
    if -2 <= kalan <= 0:  # aynı ses öğesi korunur, tekrar çalmaz
        with st.container(key="ses_alani"):
            st.audio(bip_sesi("basla", 1), format="audio/wav", autoplay=True)


def dinlenme_sayfasi():
    """Setler arası dinlenme: kutlama kartı + geri sayım halkası; süre bitince bip. Sonraki set kamerayı açar."""
    d = durum.dinlenme
    kayit = next((k for k in durum.seanslar if k["no"] == d["no"]), None)
    if kayit:
        baslik, alt, puan, iyi = kutlama_verisi(kayit)
        st.markdown(kutlama_karti(baslik, alt, puan, iyi), unsafe_allow_html=True)
    if durum.pop("dinlenme_sonuc", False) and kayit:  # dinlenme sayacı durmaz; sonuç pencerede açılır
        def sonuc_icerigi():
            if kayit["sonuc"] is None:  # önceki girişten kalan seans: diskten yükle
                kayit["sonuc"] = vt.sonuc_yukle(kullanici["id"], kayit["no"])
            seans_icerigi(kayit, pencere=True)
        st.dialog("Bu setin sonucu", width="large", on_dismiss="rerun")(sonuc_icerigi)()
    plan = next((p for p in gun_plani(durum.surumler, durum.seanslar, datetime.now().date()) if p["egz"] == d["egz"]), None)
    kalan_set = (plan["set"] - plan["yapilan"]) if plan else 0
    sol, sag = st.columns([1, 1], gap="large", vertical_alignment="center")
    with sol:
        dinlenme_sayaci(d)
    with sag:
        st.markdown(f'<div class="dinlenme-bilgi"><b>Dinlenme zamanı</b><span>Kalan {kalan_set} set · '
                    f'nefesini düzenle, su iç.</span></div>', unsafe_allow_html=True)
        p_din = durum.program.get(d["egz"])
        if p_din and p_din.get("talimat"):  # bir sonraki set öncesi hocanın hatırlatması
            st.markdown(ayar_kutucuklari("", "", p_din, 0, 0, bolum="talimat"), unsafe_allow_html=True)
        st.button("Sonraki seti başlat", type="primary", icon=":material/play_arrow:", width="stretch",
                  on_click=sonraki_set)
        c1, c2 = st.columns(2)
        c1.button("Bu setin sonucu", width="stretch", on_click=lambda: durum.update(dinlenme_sonuc=True))
        c2.button("Bugünlük bitir", width="stretch", on_click=dinlenmeyi_bitir, args=(False,))


@st.dialog("Profil fotoğrafı", width="medium")
def foto_penceresi():
    """Avatara basınca açılır: mevcut fotoğraf büyük görünür; yeni fotoğraf seçilip kaydedilir ya da fotoğraf kaldırılır."""
    yol = vt.profil_foto_yolu(kullanici["id"])
    if yol:
        st.image(yol, width="stretch")
    else:
        st.markdown(f'<div class="foto-yer"><i>{escape(bas_harfler(kullanici["ad_soyad"]))}</i></div>', unsafe_allow_html=True)
    yuklenen = st.file_uploader("Yeni fotoğraf seç (JPG, PNG; en fazla 8 MB)", type=["jpg", "jpeg", "png", "webp"],
                                key="foto_yukle")
    if yuklenen is not None:
        st.image(yuklenen, caption="Yeni fotoğraf", width=160)
        if st.button("Fotoğrafı kaydet", type="primary", icon=":material/check:", key="foto_kaydet"):
            try:
                vt.profil_foto_kaydet(kullanici["id"], yuklenen.getvalue())
            except ValueError as e:
                st.error(str(e))
            else:
                durum.hesap_mesaji = "Profil fotoğrafınız güncellendi."
                st.rerun()
    if yol and yuklenen is None:
        if st.button("Fotoğrafı kaldır", icon=":material/delete:", type="tertiary", key="foto_kaldir"):
            vt.profil_foto_sil(kullanici["id"])
            durum.hesap_mesaji = "Profil fotoğrafı kaldırıldı."
            st.rerun()


def hocalar_sayfasi():
    """Sporcunun spor hocası seçtiği sayfa: her hoca için fotoğraflı kart ve "İstek gönder" düğmesi.
    Bekleyen istek varsa o hocanın kartında "İstek gönderildi" görünür; başka karta gönderilen istek eskisinin yerine geçer."""
    st.markdown(sayfa_basligi("Spor hocanı seç", "Bir hocaya istek gönder; onaylayınca programını ve seanslarını görebilir"),
                unsafe_allow_html=True)
    if hata := durum.pop("hoca_hatasi", None):
        st.error(hata)
    if bagli := vt.fizyoterapistleri_getir(kullanici["id"]):
        st.success(f"Spor hocanız: **{bagli[0]['ad_soyad']}**. Her sporcunun tek spor hocası olabilir.")
        return
    hocalar = vt.hocalari_listele()
    if not hocalar:
        st.markdown(bos_durum("grup", "Henüz spor hocası yok", "Kayıtlı bir spor hocası olunca burada görünür."),
                    unsafe_allow_html=True)
        return
    if len(hocalar) > 6:
        ara = st.text_input("Hoca ara", placeholder="Ad ya da kullanıcı adı", icon=":material/search:",
                            label_visibility="collapsed").strip().casefold()
        if ara:
            hocalar = [h for h in hocalar if ara in h["ad_soyad"].casefold() or ara in h["kullanici_adi"]]
    bekleyen = {h["id"] for h in vt.istekleri_getir(kullanici["id"])}
    sutunlar = st.columns(3, gap="medium")
    for i, h in enumerate(hocalar):
        with sutunlar[i % 3], st.container(border=True, key=f"hoca_kart_{h['id']}"):
            st.markdown(hoca_secim_karti(h["ad_soyad"], h["kullanici_adi"], h["sporcu_sayisi"], foto_b64(h["id"]),
                                         h["id"] in bekleyen), unsafe_allow_html=True)
            if h["id"] in bekleyen:
                st.button("İsteği geri çek", key=f"hoca_geri_{h['id']}", width="stretch",
                          on_click=vt.istek_iptal, args=(kullanici["id"],))
            else:
                st.button("İstek gönder", key=f"hoca_istek_{h['id']}", type="primary", width="stretch",
                          icon=":material/send:", on_click=hoca_istegi, args=(h["kullanici_adi"],))


def profil_sayfasi(rol_adi):
    """İsme tıklayınca açılan Profilim sayfası: fotoğraf, kişisel bilgiler, parola.
    Kullanıcı adı ve hesap türü değiştirilemez. Sporcu buradan hocasından ayrılabilir."""
    st.markdown(sayfa_basligi("Profilim", "Hesap bilgileriniz, fotoğrafınız ve güvenlik ayarlarınız"),
                unsafe_allow_html=True)
    foto_var = vt.profil_foto_yolu(kullanici["id"]) is not None

    # Üst kart: büyük fotoğraf (basınca değiştirme penceresi) + ad + bağlantılar
    with st.container(border=True, key="profil_ust"):
        sol, sag = st.columns([1, 3], gap="large", vertical_alignment="center")
        with sol:
            st.markdown(avatar_css("avatar_buyuk", foto_b64(kullanici["id"], kucuk=False),
                                   bas_harfler(kullanici["ad_soyad"]), 132, tiklanir=True),
                        unsafe_allow_html=True)
            if st.button(" ", key="avatar_buyuk", help="Fotoğrafı değiştir"):  # WhatsApp gibi: fotoğrafa basınca açılır
                foto_penceresi()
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

    bilgi, guvenlik = st.columns(2, gap="medium")
    with bilgi.container(border=True):
        st.markdown("**Kişisel bilgiler**")
        with st.form("ad_formu", border=False):
            yeni_ad = st.text_input("Ad soyad", value=kullanici["ad_soyad"], max_chars=60)
            st.text_input("Kullanıcı adı", value="@" + kullanici["kullanici_adi"], disabled=True,
                          help="Kullanıcı adı değiştirilemez; spor hocanız sizi bununla tanır.")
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

    if not fizyo and (hocalar := vt.fizyoterapistleri_getir(kullanici["id"])):
        with st.container(border=True, key="hoca_ayril_kutu"):
            c1, c2 = st.columns([3, 1.2], vertical_alignment="center")
            c1.markdown(f"**Spor hocası** · {escape(hocalar[0]['ad_soyad'])}  \n"
                        ":gray[Ayrılırsanız programınız kapanır; seanslarınız ve geçmişiniz sizde kalır.]")
            if c2.button("Hocamdan ayrıl", icon=":material/link_off:", width="stretch", disabled=durum.canli):
                hocadan_ayrilma_onayi(hocalar[0])


# Giriş sonrası her sayfanın arkasında kayan egzersiz figürleri (sporcu ve hoca); kamera açıkken yok
if not durum.canli:
    st.markdown(figur_arka_plan(st.context.theme.type), unsafe_allow_html=True)

# ---------------- Kenar çubuğu ----------------
with st.sidebar:
    # Kenar çubuğunun tepesinde, kapatma (<<) düğmesinin hizasında küçük ev simgesi: ana sayfaya döner (CSS: stil.py)
    st.button("", key="ev_dugme", icon=":material/home:", help="Ana sayfa", disabled=durum.canli,
              on_click=menu_ac, args=("sporcular" if fizyo else "ana",))
    # Üst bölüm tek kapta: kamera açıkken öğe sayısı değişse de altındaki menünün yeri kaymaz,
    # yoksa Streamlit eski menüyü soluk bir kopya ("yansıma") olarak ekranda bırakıyor.
    with st.container(key="kenar_ust"):
        if durum.canli:  # kamera açıkken hareket dikkati dağıtmasın: sabit logo
            st.markdown(marka(), unsafe_allow_html=True)
        else:
            components.html(hareketli_logo(st.context.theme.type, "kenar"), height=56)  # marka yazısının üstünde
            components.html(cam_betigi(), height=0)  # çerçeveli kutular buzlu cam (figur_arka_plan CSS'i)
            with st.container(key="kenar_arka"):  # arka plan: logodan akan ışık + alttaki büyük figür (akıştan çıkar)
                st.markdown(kenar_arka_plan(st.context.theme.type), unsafe_allow_html=True)
            st.markdown(marka(logo=False), unsafe_allow_html=True)
    rol_adi = "Spor hocası" if fizyo else "Sporcu"
    st.markdown(avatar_css("profil_dugme", foto_b64(kullanici["id"]), bas_harfler(kullanici["ad_soyad"]), 42),
                unsafe_allow_html=True)
    with st.container(key="profil_kutu"):  # kartın sağındaki dişli: tıklanınca profil ve ayarlar açılır
        st.button(f"**{kullanici['ad_soyad']}**  \n{rol_adi}", key="profil_dugme", help="Profil ve ayarlar",
                  width="stretch", disabled=durum.canli, on_click=profil_ac,
                  type="primary" if durum.sayfa == "profil" else "secondary")
        st.markdown(f'<span class="profil-disli" aria-hidden="true">{DISLI_IKON}</span>', unsafe_allow_html=True)
    if mesaj := durum.pop("hesap_mesaji", None):
        st.toast(mesaj, icon=":material/check_circle:")
    if not durum.canli:  # kamera açıkken toast dikkat dağıtmasın; durunca gösterilir
        for haber in vt.bildirimleri_al(kullanici["id"]):  # istek onay/ret, listeden çıkarma, ayrılma
            st.toast(haber, icon=":material/notifications:", duration="long")
        if fizyo:  # yeni gelen sporcu istekleri: giriş yapınca ve oturum sırasında gelenler bir kez haber verilir
            gosterilen = durum.setdefault("gosterilen_istekler", set())
            yeniler = [b for b in vt.istekleri_getir(kullanici["id"]) if b["id"] not in gosterilen]
            if yeniler:
                gosterilen.update(b["id"] for b in yeniler)
                kim = yeniler[0]["ad_soyad"] if len(yeniler) == 1 else f"{len(yeniler)} sporcu"
                st.toast(f"{kim} size bağlantı isteği gönderdi. Sporcu istekleri sayfasından yanıtlayabilirsiniz.",
                         icon=":material/person_add:", duration="long")

    if fizyo:  # hoca: sporcu seçimi Sporcularım sayfasından yapılır; menüde yalnızca üç sayfa
        st.divider()
    else:
        fizyolar = vt.fizyoterapistleri_getir(kullanici["id"])
        if fizyolar:
            st.markdown(hoca_karti([f["ad_soyad"] for f in fizyolar]), unsafe_allow_html=True)
        elif bekleyen := vt.istekleri_getir(kullanici["id"]):  # sporcunun gönderdiği istek: hoca onaylayacak
            hoca = bekleyen[0]
            with st.container(border=True, key=f"istek_kart_{hoca['id']}"):
                st.markdown(f'<div class="istek-baslik"><span>Onay bekleniyor</span><b>{escape(hoca["ad_soyad"])}</b>'
                            f'<small>@{escape(hoca["kullanici_adi"])} · Onaylarsa programınızı, seanslarınızı '
                            f've raporlarınızı görebilir.</small></div>', unsafe_allow_html=True)
                st.button("İsteği geri çek", key="istek_iptal", width="stretch",
                          on_click=vt.istek_iptal, args=(kullanici["id"],))
        else:  # hocası yok: "Hocanı seç" sayfasındaki kartlardan birine istek gönderir
            with st.container(border=True, key="hoca_istek_kutu"):
                st.markdown(hoca_karti([]), unsafe_allow_html=True)
                st.button("Hocanı seç", key="hoca_sec_dugme", icon=":material/person_search:", width="stretch",
                          type="secondary" if durum.sayfa == "hocalar" else "primary", disabled=durum.canli,
                          on_click=sayfa_ac, args=("hocalar",))

    ana_gorunum = durum.sayfa == "ana" or durum.canli
    if fizyo:
        # Hoca menüsü sade: sporcu sayfaları (genel bakış, program, geçmiş) Sporcularım'ın altında açılır
        etkin = "sporcular" if durum.sayfa in SPORCU_SAYFALARI else durum.sayfa
        bekleyen_sayi = len(vt.istekleri_getir(kullanici["id"]))
        menu = [("sporcular", "Sporcularım", ":material/groups:"),
                ("lig", "Haftalık lig", ":material/leaderboard:"),
                ("davet", "Sporcu istekleri" + (f" · {bekleyen_sayi} bekliyor" if bekleyen_sayi else ""),
                 ":material/person_add:")]
    else:
        etkin = "gecmis" if durum.sayfa in ("seans", "gun") else durum.sayfa  # gün ve seans, geçmişin altında
        menu = [("ana", "Antrenman", ":material/fitness_center:"),
                ("gecmis", "Seans geçmişi", ":material/calendar_month:"),
                ("rozetler", "Rozetler", ":material/military_tech:"),
                ("lig", "Haftalık lig", ":material/leaderboard:")]
    with st.container(key="menu"):
        for ad, etiket, simge in menu:
            st.button(etiket, key=f"menu_{ad}", icon=simge, width="stretch",
                      type="primary" if ad == etkin and not durum.canli else "secondary",
                      disabled=durum.canli, on_click=menu_ac, args=(ad,))
    # Çıkış: kenar çubuğunun sol alt köşesi (CSS ile en alta itilir; kısa pencerede menünün altında akışta kalır)
    st.button("Çıkış yap", key="cikis_dugme", icon=":material/logout:", disabled=durum.canli, on_click=oturumu_kapat)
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


# ---------------- Ana alan ----------------
_konum = (durum.sayfa, durum.get("secili"), str(durum.get("takvim_gun")), (hasta or {}).get("id"))
if durum.get("son_konum") != _konum:  # başka sayfaya geçildi: önceki kaydırma konumunda kalmasın
    durum.son_konum = _konum
    durum.kaydirma_sayaci = durum.get("kaydirma_sayaci", 0) + 1
    # Sayaç betiği her geçişte farklı yapar; aynı içerikte Streamlit iframe'i yeniden çalıştırmaz
    components.html(f"""<script>
        // geçiş {durum.kaydirma_sayaci}: içerik yerleşirken birkaç kez en üste al
        const yukari = () => {{ const d = window.parent.document;
            const m = d.querySelector('[data-testid="stMain"]') || d.querySelector('section.main');
            if (m) m.scrollTo({{top: 0}}); window.parent.scrollTo(0, 0); }};
        [0, 150, 400, 800, 1300].forEach(t => setTimeout(yukari, t));
    </script>""", height=0)

if durum.sayfa == "profil" and not durum.canli:
    profil_sayfasi(rol_adi)
    st.stop()

if durum.sayfa == "hocalar" and not fizyo and not durum.canli:
    hocalar_sayfasi()
    st.stop()

if not os.path.exists(MODEL_DOSYASI):
    st.markdown(f'<p class="ince-not">İlk başlatmada poz modeli (6 MB) internetten iner. İnternet yoksa '
                f'<a href="{MODEL_URL}">modeli indirip</a> bu klasöre <code>{MODEL_DOSYASI}</code> adıyla koyun.</p>',
                unsafe_allow_html=True)


def goruntu_ayarlari(yer):
    """Görüntü işleme ayarları (poz modeli, ön işleme, açı yumuşatma). Canlı kamera ve video yükleme aynı
    seçimi paylaşır; seçim oturum boyunca durum.goruntu_ayar'da saklanır. Seans'a verilecek sözlüğü döndürür."""
    ayar = durum.setdefault("goruntu_ayar", {"model": "lite", "iyilestirme": "kapali", "filtre": "ortalama"})
    for ad, etiket, secenekler, yardim in [
        ("iyilestirme", "Görüntü iyileştirme", IYILESTIRME_ADLARI,
         "Kare poz modeline verilmeden önce iyileştirilir. Otomatik: karanlık karede gamma + CLAHE, "
         "düşük kontrastta CLAHE uygular; iyi ışıkta dokunmaz."),
        ("model", "Poz modeli", MODELLER,
         "Büyük model eklemleri daha doğru bulur ama yavaştır; canlı kamerada Lite ya da Full önerilir."),
        ("filtre", "Açı yumuşatma", FILTRE_ADLARI,
         "Titreşimli açıyı düzeltir. One-Euro, hızlı harekette hareketli ortalamadan daha az gecikir."),
    ]:
        anahtarlar = list(secenekler)
        ayar[ad] = st.selectbox(etiket, anahtarlar, index=anahtarlar.index(ayar[ad]), format_func=secenekler.get,
                                key=f"{yer}_{ad}", help=yardim)
    return dict(ayar)


def egzersiz_sec(ad):
    if durum.egzersiz == ad:  # seçili karta tekrar basmak seçimi kaldırır
        durum.egzersiz = None
        return
    durum.egzersiz = ad
    durum.kaydir_kurulum = True  # kurulum sayfanın aşağısında açılır; seçince oraya kay


def program_paneli(egz):
    """Programdaki bir egzersizin ayarları: eşikler, dinlenme, süre sınırı ve sporcuya talimat.
    Gün, set ve tekrar yalnızca program tablosundan değişir (aynı bilgi iki yerde düzenlenmesin)."""
    p = durum.program[egz]
    _, v_asagi, v_yukari = EGZERSIZLER[egz]
    k = f"{hasta['id']}_{egz}"

    def varsayilan_esikler():
        durum[f"pa_{k}"], durum[f"py_{k}"] = int(v_asagi), int(v_yukari)

    with st.container(border=True, key=f"ayar_kutu_{egz}"):
        sol, sag = st.columns([3, 2], gap="large")
        sag.markdown(nasil_durmali(egz), unsafe_allow_html=True)
        with sol:
            st.markdown(f"**{escape(EGZERSIZ_ADLARI[egz])}**  \n<small>{escape(set_metni(p))} · "
                        f"{escape(gun_metni(p['gunler']))} · ölçülen: {escape(IZLENEN_ACI[egz])}</small>",
                        unsafe_allow_html=True)
            asagi = st.slider("Aşağı eşiği (°)", 20, 170, int(p["asagi"]), key=f"pa_{k}")
            yukari = st.slider("Yukarı eşiği (°)", 30, 180, int(p["yukari"]), key=f"py_{k}",
                               help="Açı aşağı eşiğinin altına inip yukarı eşiğinin üstüne çıkınca 1 tekrar sayılır.")
            st.button(f"Varsayılan eşikler ({int(v_asagi)}° / {int(v_yukari)}°)", key=f"pvars_{k}",
                      icon=":material/restart_alt:", type="tertiary",
                      disabled=(asagi, yukari) == (int(v_asagi), int(v_yukari)), on_click=varsayilan_esikler)
            c1, c2 = st.columns(2)
            dinlenme = c1.number_input("Setler arası dinlenme (sn)", 10, 600, int(p.get("dinlenme", 60)), step=10,
                                       key=f"pdin_{k}")
            secenekler = sorted(set(SURE_SECENEKLERI) | {int(p["sure"])})
            sure = c2.selectbox("Set süre sınırı", secenekler, index=secenekler.index(int(p["sure"])), key=f"ps_{k}",
                                format_func=lambda s: "Yok" if s == 0 else f"{s} saniye",
                                help="Süre dolunca set, tekrar sayısına bakılmadan biter.")
            talimat = st.text_area("Sporcuya talimat", p.get("talimat", ""), key=f"ptal_{k}", max_chars=500, height=80,
                                   placeholder="Ör. Dirseğini gövdene yakın tut, kolunu tam aç.",
                                   help="Sporcu bu egzersizi her yapışında görür.")
            if asagi >= yukari:
                st.error("Aşağı eşiği, yukarı eşiğinden küçük olmalı.")
            degisti = (asagi, yukari, sure, dinlenme, talimat.strip()) !=                 (p["asagi"], p["yukari"], p["sure"], p.get("dinlenme", 60), p.get("talimat", ""))
            st.button("Ayarları kaydet", type="primary", icon=":material/save:", key=f"pkaydet_{k}",
                      disabled=asagi >= yukari or not degisti,
                      on_click=program_kaydet, args=(egz, asagi, yukari, p["hedef"], sure, p["gunler"], p["set"],
                                                     dinlenme, talimat))
    with st.expander(f"Örnek video · bütün sporcularınız görür", icon=":material/movie:"):
        ornek_video_paneli(egz)


GUN_SUTUNLARI = [GUN_KISA[g] for g in range(7)]


def program_tablosu():
    """Programın tamamı tek tabloda: her egzersiz için programda mı, hangi günler, set ve tekrar.
    Eşikler, dinlenme, süre ve talimat egzersizin ayrıntı panelinde."""
    import pandas as pd
    satirlar = []
    for egz in EGZERSIZLER:
        p = durum.program.get(egz)
        satir = {"Egzersiz": KART_BILGI.get(egz, (EGZERSIZ_ADLARI[egz],))[0], "Programda": p is not None}
        for g in range(7):
            satir[GUN_SUTUNLARI[g]] = bool(p) and g in p["gunler"]
        satir["Set"] = p["set"] if p else 3
        satir["Tekrar"] = p["hedef"] if p else 10
        satirlar.append(satir)
    df = pd.DataFrame(satirlar, index=list(EGZERSIZLER))
    anahtar = f"tablo_{hasta['id']}"
    # Sabit, dar sütunlar: tablo yana kaydırmadan ekrana sığsın
    sutunlar = {"Egzersiz": st.column_config.TextColumn("Egzersiz", disabled=True, width=150),
                "Programda": st.column_config.CheckboxColumn("Programda", width=92, alignment="center",
                                                            help="İşaretli egzersizler programa girer")}
    for g in GUN_SUTUNLARI:
        sutunlar[g] = st.column_config.CheckboxColumn(g, width=56, alignment="center")
    sutunlar["Set"] = st.column_config.NumberColumn("Set", min_value=1, max_value=10, step=1, width=64,
                                                    alignment="center")
    sutunlar["Tekrar"] = st.column_config.NumberColumn("Tekrar", min_value=0, max_value=100, step=1, width=72,
                                                       alignment="center", help="Set başına tekrar (0 = sınır yok)")
    with st.container(border=True, key="program_tablosu"):
        st.markdown('<div class="plan-ust" style="margin-bottom:0.3rem"><div><span>Haftalık program</span>'
                    '<b>Egzersiz, gün, set ve tekrarı buradan düzenleyin</b></div></div>', unsafe_allow_html=True)
        yeni = st.data_editor(df, column_config=sutunlar, hide_index=True, width="stretch", key=anahtar,
                              num_rows="fixed")
        eklenen, guncellenen, cikan, hatalar = [], [], [], []
        for egz in EGZERSIZLER:
            r, p = yeni.loc[egz], durum.program.get(egz)
            gunler = [g for g in range(7) if bool(r[GUN_SUTUNLARI[g]])]
            if not bool(r["Programda"]):
                if p:
                    cikan.append(egz)
                continue
            if not gunler:
                hatalar.append(f"{EGZERSIZ_ADLARI[egz]} için en az bir gün işaretleyin.")
                continue
            if pd.isna(r["Set"]) or pd.isna(r["Tekrar"]):  # hücre boşaltıldı
                hatalar.append(f"{EGZERSIZ_ADLARI[egz]} için set ve tekrar sayısını girin.")
                continue
            ayar = (gunler, int(r["Set"]), int(r["Tekrar"]))
            if p is None:
                eklenen.append((egz, ayar))
            elif ayar != (p["gunler"], p["set"], p["hedef"]):
                guncellenen.append((egz, ayar))
        for h in hatalar:
            st.warning(h, icon=":material/warning:")
        degisiklik = bool(eklenen or guncellenen or cikan)
        b1, b2, b3 = st.columns([2, 1, 2], vertical_alignment="center")
        if b1.button("Değişiklikleri kaydet", type="primary", icon=":material/save:", width="stretch",
                     disabled=not degisiklik or bool(hatalar), key="tablo_kaydet"):
            for egz, (gunler, setler, hedef) in eklenen + guncellenen:
                p = durum.program.get(egz) or {}
                _, v_asagi, v_yukari = EGZERSIZLER[egz]
                vt.program_kaydet(kullanici["id"], hasta["id"], egz, p.get("asagi", int(v_asagi)),
                                  p.get("yukari", int(v_yukari)), hedef, p.get("sure", 0), gunler, setler,
                                  p.get("dinlenme", 60))
                panel_sifirla(egz)
            program_tazele()
            if eklenen or guncellenen:
                st.toast(f"{len(eklenen) + len(guncellenen)} egzersiz kaydedildi.", icon=":material/check_circle:")
            if cikan:
                cikarma_onayi(cikan)  # çıkarma için ayrıca onay
            else:
                durum.pop(anahtar, None)
                st.rerun()
        if b2.button("Geri al", icon=":material/undo:", width="stretch", disabled=not degisiklik, key="tablo_geri"):
            durum.pop(anahtar, None)
            st.rerun()
        b3.caption("Değişiklik bugünden itibaren geçerli olur." if not degisiklik else
                   f"Kaydedilmemiş değişiklik: {len(eklenen)} ekleme, {len(guncellenen)} güncelleme, "
                   f"{len(cikan)} çıkarma.")
    return yeni


def program_kopyala():
    diger = {h["id"]: h for h in vt.hastalari_getir(kullanici["id"]) if h["id"] != hasta["id"]}
    with st.popover("Bu programı başka sporcuya kopyala", icon=":material/content_copy:", disabled=not durum.program
                    or not diger):
        hedef_id = st.selectbox("Hangi sporcuya?", list(diger), key="kopya_hedef",
                                format_func=lambda i: diger[i]["ad_soyad"])
        st.caption("Seçtiğiniz sporcunun mevcut programı bu programla **değiştirilir** (günler, set, tekrar, "
                   "eşikler ve talimatlar).")
        if st.button("Kopyala", type="primary", icon=":material/content_copy:", key="kopya_dugme"):
            try:
                n = vt.program_kopyala(kullanici["id"], hasta["id"], hedef_id)
            except (ValueError, PermissionError) as e:
                st.error(str(e))
            else:
                st.toast(f"{n} egzersiz {diger[hedef_id]['ad_soyad']} adlı sporcuya kopyalandı.",
                         icon=":material/check_circle:")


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

SEKMELER = {"genel": "Genel bakış", "ana": "Program", "gecmis": "Seans geçmişi"}


def sekme_degisti():
    secim = durum.get("sporcu_sekme")
    if secim:
        sayfa_ac(secim)


def yol_cubugu(parcalar):
    """Tek gezinme biçimi: Sporcularım › Emre Demir › Seans geçmişi › Şınav. Sonuncusu bulunulan yerdir;
    öncekilere tıklanınca o seviyeye dönülür. parcalar: [(ad, işlev ya da None, args)]."""
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="yol_hoca"):
        for i, (ad, islev, args) in enumerate(parcalar):
            if i:
                st.markdown('<span class="yol-ayrac">›</span>', unsafe_allow_html=True)
            if islev:
                st.button(ad, type="tertiary", key=f"yol_hoca_{i}", on_click=islev, args=args)
            else:
                st.markdown(f'<span class="yol-son">{escape(ad)}</span>', unsafe_allow_html=True)


def sporcu_basligi():
    """Hocanın sporcu sayfalarının üstü: geri dönüş, sporcunun adı ve üç sekme. Sporcuyla ilgili her şey burada."""
    ad = hasta["ad_soyad"]
    if durum.sayfa in ("gun", "seans"):  # derin sayfa: yalnızca yol çubuğu; sekmeler ve başlık gizli
        kayit = next((k for k in durum.seanslar if k["no"] == durum.secili), None) if durum.sayfa == "seans" else None
        genel = durum.get("seans_kaynagi") == "genel"
        yol = [("Sporcularım", menu_ac, ("sporcular",)), (ad, sayfa_ac, ("genel",))]
        if not genel:  # bildirimden açılan seansta ara basamak yok: sporcunun adı genel bakışa döner
            yol.append(("Seans geçmişi", sayfa_ac, ("gecmis",)))
        if durum.sayfa == "gun":
            g = durum.takvim_gun
            yol.append((f"{g.day} {AYLAR[g.month - 1]}", None, ()))
        elif kayit:
            tarih = datetime.strptime(kayit["saat"], "%d.%m.%Y %H:%M")
            if not genel:  # takvimden gelindi: gün adımı da yolda, bir adım geri dönülebilsin
                yol.append((f"{tarih.day} {AYLAR[tarih.month - 1]}", gun_ac, (tarih.date(),)))
            yol.append((KART_BILGI.get(kayit["egzersiz"], (EGZERSIZ_ADLARI[kayit["egzersiz"]],))[0], None, ()))
        yol_cubugu(yol)
        return
    st.button("Sporcularım", icon=":material/arrow_back:", type="tertiary", key="geri_pano",
              on_click=menu_ac, args=("sporcular",))
    sol, sag = st.columns([4, 1], vertical_alignment="center")
    harfler = "".join(p[0] for p in hasta["ad_soyad"].split()[:2])
    sol.markdown(f'<div class="sporcu-baslik"><i>{escape(harfler)}</i><div><b>{escape(hasta["ad_soyad"])}</b>'
                 f'<small>@{escape(hasta["kullanici_adi"])}</small></div></div>', unsafe_allow_html=True)
    with sag.popover("Diğer", icon=":material/more_horiz:", width="stretch"):
        if st.button("Listemden çıkar", icon=":material/person_remove:", key="sporcu_cikar", width="stretch"):
            sporcu_cikarma_onayi(hasta)
    durum.sporcu_sekme = durum.sayfa
    st.segmented_control("Bölüm", list(SEKMELER), format_func=SEKMELER.get, key="sporcu_sekme",
                         label_visibility="collapsed", on_change=sekme_degisti)


def genel_bakis():
    """Hocanın sporcu özeti: dört temel sayı, son bildirimler, bu haftanın planı ve ilerleme grafiği."""
    bugun = datetime.now().date()
    pazartesi = bugun - timedelta(days=bugun.weekday())
    yapilan, planli, kacti = uyum(durum.surumler, durum.seanslar, pazartesi, bugun) if durum.surumler else (0, 0, 0)
    son14 = [k for k in durum.seanslar if (bugun - datetime.strptime(k["saat"], "%d.%m.%Y %H:%M").date()).days < 14]
    tekrar = sum(k["toplam_tekrar"] for k in son14)
    form = sum(k["toplam_tekrar"] * k["dogru_orani"] for k in son14) / tekrar if tekrar else None
    seri, _ = seri_hesapla(durum.seanslar, durum.surumler)
    son = datetime.strptime(durum.seanslar[-1]["saat"], "%d.%m.%Y %H:%M").date() if durum.seanslar else None

    def hucre(ad, deger, alt=""):
        return (f'<div class="ayar-hucre"><span>{ad}</span><b>{deger}</b>'
                f'{f"<small>{alt}</small>" if alt else ""}</div>')
    st.markdown('<div class="ayar-izgara genel-izgara">'
                + hucre("Bu hafta", f"{yapilan}/{planli} set" if planli else "—",
                        (f"%{100 * yapilan / planli:.0f} plana uyum" + (f" · {kacti} gün kaçtı" if kacti else ""))
                        if planli else "program yok")
                + hucre("Doğru form", f"%{form:.0f}" if form is not None else "—", "son 14 gün")
                + hucre("Antrenman serisi", f"{seri} gün", "planlı günler aralıksız")
                + hucre("Son antrenman", _gun_once(son) if son else "Hiç", son.strftime("%d.%m.%Y") if son else "")
                + '</div>', unsafe_allow_html=True)

    bildirimler = [k for k in reversed(son14) if k["agri"] or k["zorlanma"] or k["sporcu_notu"]]
    onceki = datetime.fromisoformat(durum.pano_onceki) if durum.get("pano_onceki") else None
    yeni_sayi = sum(1 for k in bildirimler
                    if onceki and datetime.strptime(k["saat"], "%d.%m.%Y %H:%M") > onceki)
    with st.container(border=True, key="bildirim_kutu"):
        rozet = (f'<em class="bildirim-sayi">{len(bildirimler)}</em>' if bildirimler else "")
        yeni = f'<span class="etiket yeni">{yeni_sayi} yeni</span>' if yeni_sayi else ""
        st.markdown(f'<div class="bildirim-baslik"><span class="material-symbols-rounded">notifications</span>'
                    f'<b>Bildirimler</b>{rozet}{yeni}<small>Sporcunun son 14 günde bildirdiği ağrı, zorlanma ve '
                    f'notlar · en yenisi üstte</small></div>', unsafe_allow_html=True)
        if not bildirimler:
            st.markdown('<p class="bildirim-bos">Bu dönemde bildirim yok.</p>', unsafe_allow_html=True)
        liste = st.container(height=300 if len(bildirimler) > 3 else "content", border=False,
                             key="bildirim_liste")
        for k in bildirimler:
            etiket = []
            if onceki and datetime.strptime(k["saat"], "%d.%m.%Y %H:%M") > onceki:
                etiket.append('<span class="etiket yeni">Yeni</span>')
            if k["agri"]:
                etiket.append('<span class="etiket kirmizi">Belirgin ağrı</span>' if k["agri"] == 2 else
                              '<span class="etiket turuncu">Hafif ağrı</span>')
            if k["zorlanma"]:
                etiket.append(f'<span class="etiket {"kirmizi" if k["zorlanma"] >= 8 else "gri"}">'
                              f'Zorlanma {k["zorlanma"]}/10</span>')
            t = datetime.strptime(k["saat"], "%d.%m.%Y %H:%M")
            with liste.container(key=f"bildirim_{k['no']}"):
                c1, c2 = st.columns([6, 1.2], vertical_alignment="center")
                c1.markdown(f'<div class="bildirim-satir"><div class="bildirim-ust">'
                            f'<b>{escape(KART_BILGI.get(k["egzersiz"], (EGZERSIZ_ADLARI[k["egzersiz"]],))[0])}</b>'
                            f'<span class="bildirim-zaman">{_gun_once(t.date())} · {t:%H:%M}</span>'
                            f'{" ".join(etiket)}</div>'
                            + (f'<small>“{escape(k["sporcu_notu"])}”</small>' if k["sporcu_notu"] else "")
                            + '</div>', unsafe_allow_html=True)
                c2.button("Seansı aç", key=f"bildirim_ac_{k['no']}", icon=":material/open_in_new:",
                          width="stretch", on_click=bildirimden_seans_ac, args=(k["no"],))

    if durum.program:
        sonraki = sonraki_antrenman(durum.surumler, bugun)
        adlar = {e: KISA_AD.get(e, KART_BILGI.get(e, (EGZERSIZ_ADLARI[e],))[0]) for e in EGZERSIZ_ADLARI}
        st.markdown(hafta_plani_html(hafta_plani(durum.surumler, durum.seanslar, bugun), adlar, GUN_KISA, GUN_UZUN,
                                     f"{GUN_UZUN[sonraki.weekday()]}, {sonraki.day} {AYLAR[sonraki.month - 1]}"
                                     if sonraki else None, sahip="Bu hafta"), unsafe_allow_html=True)
    else:
        st.info("Bu sporcunun henüz programı yok. **Program** sekmesinden egzersiz ekleyin.",
                icon=":material/assignment:")
    if durum.seanslar:
        with st.container(border=True, key="ilerleme_kutu"):
            st.markdown('<div class="plan-ust" style="margin-bottom:0.2rem"><div><span>İlerleme · haftalık</span>'
                        '<b>Plana uyum ve doğru form</b></div><div class="tk-lejant" style="margin:0">'
                        '<span><i style="background:var(--vurgu)"></i>Plana uyum %</span>'
                        '<span><i class="iyi"></i>Doğru form %</span></div></div>', unsafe_allow_html=True)
            st.altair_chart(ilerleme_grafigi(ilerleme_verisi(durum.surumler, durum.seanslar, bugun),
                                             PALET["koyu" if st.context.theme.type == "dark" else "acik"]),
                            width="stretch")


def hoca_program():
    """Program sekmesi: haftalık program tablosu ve programdaki egzersizlerin ayarları."""
    program_tablosu()
    program_kopyala()
    if not durum.program:
        return
    st.markdown('<p class="bolum-baslik" style="margin-top:1.2rem">Egzersiz ayarları</p>', unsafe_allow_html=True)
    anahtar = f"ayrinti_{hasta['id']}"
    if durum.get(anahtar) not in durum.program:
        durum[anahtar] = next(iter(durum.program))  # ilk egzersiz açık gelsin
    secim = st.segmented_control("Egzersiz", list(durum.program), key=anahtar, label_visibility="collapsed",
                                 format_func=lambda e: EGZERSIZ_ADLARI[e])
    if secim:
        program_paneli(secim)


def davet_sayfasi():
    """Sporcu istekleri: solda hocanın kullanıcı adı ve gelen istekler (onayla/reddet), sağda "nasıl çalışır"."""
    st.markdown(sayfa_basligi("Sporcu istekleri", "Sporcular listeden sizi seçip istek gönderir; onaylayınca listenize eklenir"),
                unsafe_allow_html=True)
    sol, sag = st.columns([3, 2], gap="large")
    with sol:
        with st.container(border=True, key="davet_kutu"):
            ad = escape("@" + kullanici["kullanici_adi"])
            st.markdown('<p class="davet-baslik">Kullanıcı adınız</p>'
                        '<p class="davet-alt">Sporcular sizi listeden adınızla bulur; bu kullanıcı adı ayırt etmeye yarar.</p>'
                        f'<span class="hoca-ad" role="button" tabindex="0" data-kopya="{ad}" '
                        f'title="Kopyalamak için tıklayın">{ad} {KOPYA_IKON}</span>', unsafe_allow_html=True)
        bekleyen = vt.istekleri_getir(kullanici["id"])
        st.markdown(f'<p class="bolum-baslik" style="margin-top:1.4rem">Gelen istekler'
                    f'{f" · {len(bekleyen)}" if bekleyen else ""}</p>', unsafe_allow_html=True)
        if not bekleyen:
            st.markdown(bos_durum("grup", "Bekleyen istek yok",
                                  "Sporcuların gönderdiği istekler siz yanıtlayana kadar burada görünür."),
                        unsafe_allow_html=True)
        for b in bekleyen:
            with st.container(key=f"bekleyen_{b['id']}"):
                c1, c2, c3 = st.columns([4, 1.2, 1.2], vertical_alignment="center")
                harfler = "".join(p[0] for p in b["ad_soyad"].split()[:2])
                c1.markdown(f'<div class="bekle-kisi"><i>{escape(harfler)}</i><div><b>{escape(b["ad_soyad"])}</b>'
                            f'<small>@{escape(b["kullanici_adi"])}</small>'
                            f'<em class="bekle-chip">Onayınızı bekliyor</em></div></div>', unsafe_allow_html=True)
                c2.button("Onayla", key=f"istek_onay_{b['id']}", type="primary", width="stretch",
                          icon=":material/check:", on_click=istek_yanitla, args=(b["id"], True))
                c3.button("Reddet", key=f"istek_red_{b['id']}", width="stretch",
                          on_click=istek_yanitla, args=(b["id"], False))
    with sag:
        adimlar = [("Sporcu üye olur", "Giriş ekranında “Üye ol” der, hesap türü olarak <b>Sporcu</b>’yu seçer."),
                   ("Sporcu sizi seçer", "“Hocanı seç” sayfasında kartınızdan istek gönderir."),
                   ("İstek gönderir", "İstek bu sayfaya düşer; menüde bekleyen sayısı görünür."),
                   ("Siz onaylarsınız", "Onaylayınca Sporcularım listenizde görünür. Her sporcunun tek spor hocası olur.")]
        st.markdown('<div class="adim-kart"><p class="davet-baslik">Nasıl çalışır?</p><ol class="davet-adimlar">'
                    + "".join(f"<li><i>{n}</i><div><b>{b}</b><span>{a}</span></div></li>"
                              for n, (b, a) in enumerate(adimlar, 1)) + "</ol></div>", unsafe_allow_html=True)


def seans_icerigi(kayit, pencere=False):
    """Bir seansın sonuç sayfası: işlemler, ölçümler, geri bildirim, not, grafik, video ve tekrar tablosu.
    Sporcuda tam sayfa, hocada pencerenin (st.dialog) içeriği."""
    sonuc, video_adi = kayit["sonuc"], kayit["kaynak"]
    st.markdown('<div id="seans-sonucu"></div>', unsafe_allow_html=True)
    tarih = datetime.strptime(kayit["saat"], "%d.%m.%Y %H:%M")
    egz_adi = KART_BILGI.get(sonuc.egzersiz, (EGZERSIZ_ADLARI[sonuc.egzersiz],))[0]
    if not fizyo and not pencere:  # hocada sekmeler zaten geri dönüş yolu; ikinci bir geri düğmesi karışıklık yaratır
        if durum.get("seans_kaynagi") == "genel":
            st.button("Genel bakış", icon=":material/arrow_back:", type="tertiary", key="yol_genel",
                      on_click=sayfa_ac, args=("genel",))
        else:
            st.button("Seans geçmişi", icon=":material/arrow_back:", type="tertiary", key="yol_gecmis",
                      on_click=sayfa_ac, args=("gecmis",))
    kim = f"{kayit['kisi'] or hasta['ad_soyad']} · " if fizyo else ""
    alt = f"{kim}{tarih.day} {AYLAR[tarih.month - 1]} {tarih.year}, {tarih:%H:%M} · {video_adi}"
    if fizyo or pencere:  # pencerenin başlığı egzersiz adı; burada yalnızca tarih satırı
        st.caption(alt)
    else:
        st.markdown(sayfa_basligi(EGZERSIZ_ADLARI[sonuc.egzersiz], alt), unsafe_allow_html=True)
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

    if (not fizyo and sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video)
            and not vt.seans_silebilir_mi(kullanici["id"], kullanici["id"])):  # yalnızca hocası olan sporcuya
        st.toggle("Bu seansın videosunu hocamla paylaş", value=vt.seans_video_paylasimi(kullanici["id"], kayit["no"]),
                  key=f"video_paylas_{kayit['no']}",
                  on_change=lambda no=kayit["no"]: vt.seans_video_paylasimi(kullanici["id"], no, durum[f"video_paylas_{no}"]),
                  help="Kapalıyken hocanız yalnızca ölçümleri görür: tekrar sayısı, açı grafiği ve form uyarıları. "
                       "Videoyu istediğiniz seans için açabilirsiniz.")

    if durum.get("kutlama") == kayit["no"]:  # az önce biten seans: bir kez kutlama kartı
        durum.kutlama = None
        baslik, alt, puan, iyi = kutlama_verisi(kayit)
        st.markdown(kutlama_karti(baslik, alt, puan, iyi), unsafe_allow_html=True)

    m = st.columns(3)
    m[0].metric("Toplam tekrar", sonuc.toplam_tekrar)
    m[1].metric("Hatalı tekrar", sonuc.hatali_tekrar)
    m[2].metric("Doğru form", f"%{sonuc.dogru_orani:.0f}")
    plandaki = durum.program.get(sonuc.egzersiz)
    if plandaki and plandaki["hedef"] and sonuc.toplam_tekrar < plandaki["hedef"]:
        st.info(f"Bu seans set hedefine ({plandaki['hedef']} tekrar) ulaşmadığı için programda **yarım set** "
                f"olarak görünür ve tamamlanan setlere sayılmaz.", icon=":material/info:")

    geri_bildirim_bolumu(kayit)
    not_bolumu(kayit)  # spor hocasının notu üstte: sporcu için en önemli bilgilerden

    if sonuc.tespit_orani < 80:
        st.warning("Poz karelerin önemli bir kısmında bulunamadı; sonuçlar eksik olabilir. "
                   "Işığı, kamera açısını ve kadrajı kontrol edin.")
    st.markdown(f'<div class="not-kutu">{escape(degerlendirme_metni(sonuc))}</div>', unsafe_allow_html=True)
    teknik = [f"Ölçülen taraf: {sonuc.taraf_metni}"] if hasattr(sonuc, "taraf_metni") else []
    teknik.append(f"Poz tespit oranı %{sonuc.tespit_orani:.0f}")
    if getattr(sonuc, "gorunmez_kare", 0):
        teknik.append(f"{sonuc.gorunmez_kare} karede eklemler net görünmediği için ölçüm yapılmadı")
    st.caption(" · ".join(teknik))
    if getattr(sonuc, "ayarlar", None):
        st.caption(sonuc.ayar_metni)

    video_var = bool(sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video))
    if fizyo and not video_var:
        st.caption(":material/visibility_off: Sporcu bu seansın videosunu paylaşmadı; yalnızca ölçümler görünür.")
    grafik_yeri, video_yeri = (st.columns([1, 1], gap="medium") if video_var else (st.container(), None))
    with grafik_yeri:
        st.markdown('<p class="bolum-baslik">Açının zamana göre değişimi</p>', unsafe_allow_html=True)
        if len(sonuc.kareler):
            st.altair_chart(aci_grafigi(sonuc, st.context.theme.type), width="stretch")
            st.caption("Kesikli çizgiler eşikleri, turuncu bantlar hatalı tekrarları, "
                       "üstteki sayılar tekrar numaralarını gösterir.")
        else:
            st.caption("Hiçbir karede poz bulunamadı.")
    if video_yeri is not None:
        with video_yeri:
            st.markdown('<p class="bolum-baslik">İşlenmiş video</p>', unsafe_allow_html=True)
            st.video(sonuc.islenmis_video)

    st.markdown('<p class="bolum-baslik">Tekrar ayrıntıları</p>', unsafe_allow_html=True)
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
        st.caption("Tamamlanmış tekrar tespit edilmedi.")


def seans_penceresi_kapat():
    durum.pop("seans_pencere", None)
    durum.secili = None


def seans_penceresi():
    """Hoca için seans sonucu: sağ üstte ✕ olan geniş pencere; kapanınca hoca bulunduğu sayfada kalır."""
    k = secili_seans()
    if k is None:  # silindi, kapandı ya da dosyası bozuk: pencere kapanır (yoksa sayfa sonsuz yenilenir)
        durum.pop("seans_pencere", None)
        return
    tarih = datetime.strptime(k["saat"], "%d.%m.%Y %H:%M")
    baslik = f"{EGZERSIZ_ADLARI[k['egzersiz']]} · {tarih.day} {AYLAR[tarih.month - 1]}"

    def icerik():
        kayit_ = secili_seans()
        if kayit_ is None:
            st.rerun()
        seans_icerigi(kayit_)
    st.dialog(baslik, width="large", on_dismiss=seans_penceresi_kapat)(icerik)()


if fizyo and not durum.canli and hasta is not None and durum.get("seans_pencere") is not None:
    seans_penceresi()

if fizyo and not durum.canli:
    if durum.sayfa == "sporcular":
        sporcular_sayfasi()
        st.stop()
    if durum.sayfa == "davet":
        davet_sayfasi()
        st.stop()
    if durum.sayfa in SPORCU_SAYFALARI:
        if hasta is None:  # sporcu seçilmeden sporcu sayfası açılamaz: panoya dön
            durum.sayfa = "sporcular"
            sporcular_sayfasi()
            st.stop()
        sporcu_basligi()
        if durum.sayfa == "genel":
            genel_bakis()
            st.stop()
        if durum.sayfa == "ana":
            hoca_program()
            st.stop()
        # "gecmis", "gun" ve "seans" aşağıdaki ortak sayfalarla çizilir

if hasta is None and durum.sayfa != "lig":  # yalnızca hoca için olabilir (lig sporcusuz da açılır)
    sporcular_sayfasi()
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
    if fizyo:  # hocanın ekranında seçili sporcunun ligdeki yeri
        secili_uye = next((u for u in lig if hasta and u["id"] == hasta["id"]), None)
        if secili_uye is None:
            lig_satiri = ("Gizli", "sporcu ligde görünmüyor")
        else:
            sira = 1 + sum(u["puan"] > secili_uye["puan"] for u in lig)
            lig_satiri = (f"{sira}. sıra", f"{len(lig)} sporcu · {secili_uye['puan']} puan · {kalan}")
    elif lig_gizli:
        lig_satiri = ("Gizli", "ligde görünmüyorsunuz · Lig sayfasından açılır")
    elif lig:
        ben = next(u for u in lig if u["id"] == kullanici["id"])
        sira = 1 + sum(u["puan"] > ben["puan"] for u in lig)
        lig_satiri = (f"{sira}. sıra", f"{len(lig)} kişi · {ben['puan']} puan · {kalan}")
    else:
        lig_satiri = ("—", "spor hocanıza bağlanınca katılırsınız")

    if durum.sayfa == "ana":
        if not fizyo:
            ilk_ad = kullanici["ad_soyad"].split()[0]
            bugun_d = datetime.now().date()
            plan_bugun = gun_plani(durum.surumler, durum.seanslar, bugun_d) if durum.surumler else []
            if plan_bugun:
                kalan_set = sum(max(p["set"] - p["yapilan"], 0) for p in plan_bugun)
                alt_yazi = "Bugünün programı tamamlandı." if not kalan_set else f"Bugün {kalan_set} set kaldı."
            elif durum.surumler:
                sonraki_g = sonraki_antrenman(durum.surumler, bugun_d)
                alt_yazi = "Bugün dinlenme günü." + (
                    f" Sıradaki antrenman {GUN_UZUN[sonraki_g.weekday()]} günü." if sonraki_g else "")
            else:
                alt_yazi = ""  # program yoksa yönlendirme yazısı özet kartlarının altında, "Egzersiz seçin"in üstünde
            st.markdown(sayfa_basligi(f"Merhaba, {ilk_ad}", alt_yazi), unsafe_allow_html=True)
            # Sıradaki set: sporcu ne yapacağını aramasın, tek düğmeyle başlasın
            sirada = next((p for p in plan_bugun if p["yapilan"] < p["set"]), None)
            if sirada and not durum.egzersiz:  # egzersiz seçiliyken odak kurulumdadır; ikinci bir başlat düğmesi çıkmaz
                ad = KART_BILGI.get(sirada["egz"], (EGZERSIZ_ADLARI[sirada["egz"]],))[0]
                hedef_yazi = f"{sirada['hedef']} tekrar" if sirada["hedef"] else "tekrar sınırı yok"
                with st.container(border=True, key="bugun_basla"):
                    c1, c2 = st.columns([4, 1.3], vertical_alignment="center")
                    c1.markdown(f'<div class="basla-kart"><span>Sıradaki set</span>'
                                f'<b>{escape(ad)}</b>'
                                f'<small>{sirada["yapilan"] + 1}. set / {sirada["set"]} · {hedef_yazi}</small></div>',
                                unsafe_allow_html=True)
                    c2.button("Antrenmana başla", type="primary", icon=":material/play_arrow:", width="stretch",
                              key="bugun_basla_dugme", on_click=bugune_basla, args=(sirada["egz"],))
        st.markdown(ozet_kartlari(seri, en_uzun, liste, lig_satiri), unsafe_allow_html=True)
        if durum.program:  # haftalık plan: hangi gün hangi egzersiz, kaç set; bugün vurgulu
            bugun = datetime.now().date()
            hafta = hafta_plani(durum.surumler, durum.seanslar, bugun)
            sonraki = sonraki_antrenman(durum.surumler, bugun)
            adlar = {e: KISA_AD.get(e, KART_BILGI.get(e, (EGZERSIZ_ADLARI[e],))[0]) for e in EGZERSIZ_ADLARI}
            st.markdown(hafta_plani_html(hafta, adlar, GUN_KISA, GUN_UZUN,
                                         f"{GUN_UZUN[sonraki.weekday()]}, {sonraki.day} {AYLAR[sonraki.month - 1]}"
                                         if sonraki else None, sahip="Sporcunun programı" if fizyo else "Bugünkü program"),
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
        if fizyo:
            st.markdown(sayfa_basligi("Haftalık lig", ""), unsafe_allow_html=True)
        else:  # başlığın yanında tek bir hap düğme: ligde görünür / gizli (basınca değişir)
            gorunur = vt.lig_gorunurluk(kullanici["id"])
            lig_bas, lig_gor = st.columns([4, 1.5], vertical_alignment="center")
            lig_bas.markdown(sayfa_basligi("Haftalık lig", ""), unsafe_allow_html=True)
            lig_gor.button("Görünüyorsunuz" if gorunur else "Lige katıl",
                           key="lig_gor_acik" if gorunur else "lig_gor_kapali", width="stretch",
                           icon=":material/visibility:" if gorunur else ":material/login:",
                           help=("Diğer sporcular sizi ligde görür, puanınız hesaplanır. Basarak gizleyebilirsiniz." if gorunur else
                                 "Ligde gizlisiniz: puanınız hesaplanmaz, kimse sizi görmez. Basarak görünür olun."),
                           on_click=lambda g=gorunur: vt.lig_gorunurluk(kullanici["id"], not g))
        with st.container(border=True):
            if lig_gizli:
                st.markdown(lig_gizli_gorsel(), unsafe_allow_html=True)
            elif lig:
                st.markdown(lig_tablosu(lig, None if fizyo else kullanici["id"], kalan_gun, tam_ad=fizyo), unsafe_allow_html=True)
            else:
                st.markdown(bos_durum("kupa", "Lig henüz boş", "Spor hocanıza bağlanınca onun diğer sporcularıyla "
                                      "her hafta plana uyum puanıyla yarışırsınız."), unsafe_allow_html=True)
        st.markdown(puan_rehberi(SET_PUANI, FORM_BONUSU), unsafe_allow_html=True)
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
    if not fizyo and not durum.surumler:
        st.markdown('<p class="bolum-alt">Bir egzersiz seçip antrenmana başlayın.</p>', unsafe_allow_html=True)
    st.markdown(f'<p class="bolum-baslik">{escape(baslik_yazisi)}</p>', unsafe_allow_html=True)
    kartlar = st.columns(max(3, min(len(gosterilen), 5)), gap="small")  # az egzersizde kartlar çok daralmasın
    bugun_planlari = ({q["egz"]: q for q in gun_plani(durum.surumler, durum.seanslar, datetime.now().date())}
                      if durum.surumler else {})
    for sutun, ad in zip(kartlar, gosterilen):
        secili = ad == egzersiz
        baslik, aciklama = KART_BILGI.get(ad, (EGZERSIZ_ADLARI.get(ad, ad), IZLENEN_ACI.get(ad, "")))
        p = durum.program.get(ad)
        if fizyo:
            rozet = '<em class="rozet">✓ Programda</em>' if p else ""
        else:
            rozet = '<em class="rozet bugun">Bugün</em>' if p and datetime.now().weekday() in p["gunler"] else ""
        with sutun.container(border=True, key=f"kart_sec_{ad}" if secili else f"kart_{ad}"):
            st.markdown(kart_html(ad, baslik, aciklama, p, bugun_planlari.get(ad), datetime.now().weekday(), rozet),
                        unsafe_allow_html=True)
            st.button("Seçili" if secili else "Seç", key=f"sec_{ad}", width="stretch",
                      type="primary" if secili else "secondary",
                      icon=":material/check_circle:" if secili else None,
                      on_click=egzersiz_sec, args=(ad,))
    st.write("")

if durum.sayfa == "ana" and not durum.canli and egzersiz is not None:
    st.markdown('<div id="kurulum-basi" class="kurulum-basi"></div>', unsafe_allow_html=True)
    if durum.pop("kaydir_kurulum", False):  # karttan seçildi: kurulum alt tarafta açılır, oraya kaydır
        components.html("""<script>
            const hedef = () => window.parent.document.getElementById("kurulum-basi");
            let deneme = 0;
            const kaydir = () => { const h = hedef();
                if (h) h.scrollIntoView({behavior: "smooth", block: "start"});
                else if (deneme++ < 20) setTimeout(kaydir, 100); };
            setTimeout(kaydir, 150);
        </script>""", height=0)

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
        baslik_ayar = "Spor hocanızın ayarları" if program else "Varsayılan ayarlar"
        st.markdown(ayar_kutucuklari(baslik_ayar, IZLENEN_ACI[egzersiz], program, asagi, yukari, bolum="talimat"),
                    unsafe_allow_html=True)
        ozet = f" · {set_metni(program)} · {gun_metni(program['gunler'])}" if program else ""
        with st.expander(baslik_ayar + ozet, icon=":material/tune:"):  # kapalıyken de önemli sayılar etikette
            st.markdown(ayar_kutucuklari(baslik_ayar, IZLENEN_ACI[egzersiz], program, asagi, yukari, bolum="kutular"),
                        unsafe_allow_html=True)
    if durum.canli:  # kamera açıkken kaynak seçimi anlamsız: gizli
        kaynak = "Canlı kamera"
    else:
        kaynak = st.segmented_control("Kaynak", ["Canlı kamera", "Video yükle"], default="Canlı kamera",
                                      key="kaynak_secimi", label_visibility="collapsed") or "Canlı kamera"
    # Canlı döngü bitmediği için kurulum ekranından kalan eski öğeler temizlenemez; bu işaretten sonrası canlıda gizlenir
    st.markdown('<span class="canli-isareti"></span>', unsafe_allow_html=True)

    # ---------- Canlı kamera ----------
    alan = st.empty()  # kurulum ve canlı ekran aynı yeri kullanır; eski öğeler ekranda kalmaz
    if kaynak == "Canlı kamera":
        with alan.container():
            if durum.get("kamera_hatasi"):
                st.error(durum.pop("kamera_hatasi"))
            if not durum.canli:
                kutu = st.container(border=True, key="kurulum_kutusu")
                if program:  # bugünkü planda kaçıncı set
                    p_bugun = next((p for p in gun_plani(durum.surumler, durum.seanslar, datetime.now().date())
                                    if p["egz"] == egzersiz), None)
                    if p_bugun and p_bugun["yapilan"] < p_bugun["set"]:
                        rozet_yazi, sinif = f"Bugün · Set {p_bugun['yapilan'] + 1} / {p_bugun['set']}", "bugun"
                    elif p_bugun:
                        rozet_yazi, sinif = ("Ekstra set", "Bugünün setleri tamam. Şimdi yapacağınız set fazladan sayılır; "
                                             "kaydedilir ama lige puan getirmez."), "ekstra"
                    else:
                        rozet_yazi, sinif = ("Ekstra antrenman", "Bu egzersiz bugünün planında yok. Kaydedilir ama lige puan "
                                             "getirmez."), "ekstra"
                    if sinif == "ekstra":  # plan dışı olduğu bir bakışta anlaşılsın: belirgin bant
                        kutu.markdown(f'<div class="ekstra-bant"><i>+</i><div><b>{escape(rozet_yazi[0])}</b>'
                                      f'<span>{escape(rozet_yazi[1])}</span></div></div>', unsafe_allow_html=True)
                    else:
                        kutu.markdown(f'<span class="set-rozeti {sinif}">{rozet_yazi}</span>', unsafe_allow_html=True)
                metin, cizim = kutu.columns([3, 2], gap="medium", vertical_alignment="center")
                cizim.markdown(nasil_durmali(egzersiz), unsafe_allow_html=True)
                adim1, adim2 = kurulum_adimlari(egzersiz)
                metin.markdown(
                    f'<ol class="adimlar"><li>{adim1}</li><li>{adim2}</li>'
                    f"<li><b>{'Seti başlat' if program else 'Başlat'}</b>'a basın, geri sayım bitince egzersize başlayın.</li>"
                    "<li>Bitirince <b>Bitir</b>'e basın.</li></ol>", unsafe_allow_html=True)
                gecis_yardimi = "Yerinize geçmeniz için süre; bu sürede sayım yapılmaz."
                ses_yardimi = ("Doğru tekrarda tiz, hatalı tekrarda pes bir bip çalar. Form bozulunca ne yapmanız "
                               "gerektiği sesli söylenir (ör. \"Kolunu düz tut\").")
                baslat_yazisi = "Seti başlat" if program else "Başlat"
                # Hedef ve süre programdaysa yukarıdaki kutucuklarda yazıyor; burada tekrar gösterilmez.
                # Bütün kontroller tek sırada; ana düğme hemen yanında, aşağı kaydırmadan basılır.
                if program:
                    sure_siniri, hedef = program["sure"], program["hedef"]
                    c = kutu.columns([1.1, 1.6, 1.5, 1], gap="small", vertical_alignment="bottom")
                    hazirlik = c[0].number_input("Geri sayım (sn)", 0, 15, 5, help=gecis_yardimi)
                    ses_acik = c[1].toggle("Sesli geri bildirim", value=True, help=ses_yardimi)
                    basla = c[2].button(baslat_yazisi, type="primary", disabled=asagi >= yukari,
                                        icon=":material/videocam:", width="stretch")
                    kamera_alani = c[3]
                else:
                    c = kutu.columns(3, gap="medium", vertical_alignment="bottom")
                    hazirlik = c[0].number_input("Geri sayım (sn)", 0, 15, 5, help=gecis_yardimi)
                    sure_siniri = c[1].selectbox("Süre sınırı", SURE_SECENEKLERI,
                                                 format_func=lambda s: "Yok" if s == 0 else f"{s} sn")
                    hedef = c[2].number_input("Hedef tekrar (0 = yok)", 0, 100, 0,
                                              help="Bu sayıya ulaşınca kayıt kendiliğinden durur.")
                    c2 = kutu.columns([2, 1.4, 1], gap="small", vertical_alignment="center")
                    ses_acik = c2[0].toggle("Sesli geri bildirim", value=True, help=ses_yardimi)
                    basla = c2[1].button(baslat_yazisi, type="primary", disabled=asagi >= yukari,
                                         icon=":material/videocam:", width="stretch")
                    kamera_alani = c2[2]
                # Kamera numarası ve görüntü işleme ayarları tek açılır pencerede (sıradaki dar sütuna sığsın)
                with kamera_alani.popover("Ayarlar", icon=":material/settings:", width="stretch"):
                    kamera_no = st.number_input("Kamera numarası", 0, 5, 0, key="kamera_no",
                                                help="Dizüstünün kendi kamerası genelde 0'dır. "
                                                     "Harici USB kamera için 1 deneyin.")
                    st.markdown("**Görüntü işleme**")
                    goruntu_ayar = goruntu_ayarlari("canli")
                if basla or durum.pop("otomatik_baslat", False):
                    # Kamera ve poz modeli yüklenirken eski kurulum ekranı silik "hayalet" olarak kalmasın:
                    # kutu ve eski öğeler hemen gizlenir, yerine hazırlanıyor kartı gelir.
                    st.markdown("<style>[data-stale='true']{display:none !important}"
                                "[data-testid='stElementContainer']:has(.canli-isareti) + * ~ *{display:none !important}"
                                ".st-key-kurulum_kutusu{display:none !important}</style>", unsafe_allow_html=True)
                    st.markdown('<div class="yukleniyor">' + durum_karti("hazirlan", "Kamera açılıyor",
                                "Poz modeli hazırlanıyor, birazdan başlıyoruz.") + "</div>", unsafe_allow_html=True)
                    GERI_GETIR = ("<style>.st-key-kurulum_kutusu{display:block !important}"
                                  ".yukleniyor{display:none !important}</style>")
                    kamera = kamera_ac(int(kamera_no))
                    if not kamera.isOpened():
                        kamera.release()
                        st.markdown(GERI_GETIR, unsafe_allow_html=True)  # kamera açılamadı: kurulum kutusu geri gelir
                        st.error(
                            f"{kamera_no} numaralı kamera açılamadı. Şunları deneyin:\n"
                            "- Kamerayı kullanan başka bir uygulamayı (Zoom, Meet, `egzersiz.py`) kapatın.\n"
                            "- Kamera numarasını 1 yapın.\n"
                            "- Linux'ta kamera izni: `ls /dev/video*` ile cihazın göründüğünü kontrol edin.")
                    else:
                        bekleme = st.empty()  # model yüklenirken (ilk seferde indirilirken) hareketli logo
                        with bekleme:
                            components.html(hareketli_logo(st.context.theme.type, "orta", "Poz modeli yükleniyor..."),
                                            height=150)
                        try:
                            durum.seans = Seans(egzersiz, asagi, yukari, **goruntu_ayar)
                        except Exception as e:
                            bekleme.empty()
                            kamera.release()
                            st.markdown(GERI_GETIR, unsafe_allow_html=True)
                            st.error(f"Poz modeli yüklenemedi: {e}")
                            st.stop()
                        durum.kamera = kamera
                        durum.canli = True
                        durum.baslangic = time.monotonic()
                        durum.duraklatildi = False
                        durum.bitir_onayi = False
                        durum.ayarlar = {"hazirlik": hazirlik, "sure": sure_siniri, "hedef": hedef,
                                         "ses": ses_acik}
                        durum.secili = None
                        st.rerun()

            else:  # kamera açık
                ayar = durum.ayarlar
                # Panelde "Set 2 / 3": programı olan sporcuda bugünkü planın kaçıncı seti; plan dışıysa ekstra
                bugun_plan = (next((p for p in gun_plani(durum.surumler, durum.seanslar, datetime.now().date())
                                    if p["egz"] == egzersiz), None) if durum.surumler else None)
                if not durum.surumler:
                    set_yazisi = None
                elif bugun_plan and bugun_plan["yapilan"] < bugun_plan["set"]:
                    set_yazisi = f"Set {bugun_plan['yapilan'] + 1} / {bugun_plan['set']}"
                else:
                    set_yazisi = "Ekstra set" if bugun_plan else "Ekstra antrenman"
                sol, sag = st.columns([9, 4], gap="medium")
                cerceve = sol.container(key="kamera_cerceve")  # görüntü + altındaki büyük durum bandı
                goruntu_alani = cerceve.empty()
                uyari_alani = cerceve.empty()
                panel_alani = sag.empty()

                def panel_yaz(html):  # son panel saklanır: duraklayınca sayaç silik de olsa ekranda kalır
                    durum.son_panel = html
                    panel_alani.markdown(html, unsafe_allow_html=True)
                # Kurulum ekranından kalan soluk öğeleri (ör. "Başlat") canlı takip sırasında gizle
                st.markdown("<style>[data-stale='true']{display:none !important}"
                            "[data-testid='stElementContainer']:has(.canli-isareti) + * ~ *{display:none !important}"
                            "[data-testid='stMainBlockContainer']{max-width:1600px !important}"
                            "[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none !important}</style>",
                            unsafe_allow_html=True)
                duraklatildi = bool(durum.get("duraklatildi"))
                bitis_onayi = bool(durum.get("bitir_onayi"))

                if (duraklatildi or bitis_onayi) and durum.get("son_panel"):  # durmuşken sayaç silik biçimde görünür kalır
                    panel_alani.markdown(f'<div class="panel-sonuk">{durum.son_panel}</div>', unsafe_allow_html=True)
                dugmeler = sag.container(key="canli_dugmeler").columns(2, gap="small")  # yan yana; panelden bir nefes uzak
                if dugmeler[0].button("Devam et" if duraklatildi else "Duraklat", width="stretch",
                                      key="devam_dugme" if duraklatildi else "duraklat_dugme",
                                      type="primary" if duraklatildi else "secondary",
                                      icon=":material/play_arrow:" if duraklatildi else ":material/pause:"):
                    if duraklatildi:
                        devam_ettir()
                    else:
                        durum.duraklatildi = True
                        durum.duraklama_basi = time.monotonic()
                    st.rerun()
                if dugmeler[1].button("Bitir", icon=":material/stop_circle:", width="stretch", key="bitir_dugme"):
                    if not duraklatildi:  # onay beklerken sayım dursun
                        durum.duraklatildi = True
                        durum.duraklama_basi = time.monotonic()
                    durum.bitir_onayi = True
                    st.rerun()
                if duraklatildi:  # döngüye girmeden dur; kamera ve seans açık kalır, "Devam et" sürdürür
                    goruntu_alani.markdown(durum_karti("duraklat", "Duraklatıldı",
                                                       "Hazır olunca Devam et'e basın. Süre ve sayım bekliyor."),
                                           unsafe_allow_html=True)
                    if bitis_onayi:  # "Bitir"e basıldı: arkadaki ekran duraklı kalır, onay penceresi açılır
                        bitis_penceresi()
                    st.stop()

                ses_alani = sag.container(key="ses_alani").empty()  # görünmez oynatıcı (CSS ile gizli)
                ses_sayaci = 0
                uyari_sesi_caldi = False  # her tekrarda en fazla bir sesli form uyarısı
                son_konusma = -10.0       # sesli uyarılar üst üste binmesin
                son_sayim = None          # geri sayımda en son bip çalınan sayı
                # Panel animasyonları için: son tekrarın ve yeni form uyarısının zamanı
                son_tekrar_zamani, son_tekrar_hatali = None, False
                uyari_baslangici, son_uyari_zamani = None, -10.0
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
                        panel_yaz(canli_panel(0, 0, None, asagi, yukari, "yukari", [], 0,
                                                         ayar["hedef"], hazirlik=int(kalan_hazirlik) + 1,
                                                         form_goster=False, set_yazisi=set_yazisi))
                        uyari_alani.markdown(canli_uyari(int(kalan_hazirlik) + 1, None, []), unsafe_allow_html=True)
                    else:
                        if son_sayim is not None and son_sayim != "basla":  # geri sayım az önce bitti
                            son_sayim = "basla"
                            ses_sayaci += 1
                            ses_alani.audio(bip_sesi("basla", ses_sayaci), format="audio/wav", autoplay=True)
                        zaman = gecen - ayar["hazirlik"]
                        onceki_sayi, onceki_hatali = seans.sayac.sayi, seans.sayac.hatali
                        kare = seans.kare_isle(kare, zaman)
                        if seans.sayac.sayi > onceki_sayi:
                            son_tekrar_zamani = zaman
                            son_tekrar_hatali = seans.sayac.hatali > onceki_hatali
                        if seans.son_uyarilar:
                            # 1 sn'den uzun aradan sonra gelen uyarı "yeni" sayılır; titreyen uyarı sürekli sallanmasın
                            if zaman - son_uyari_zamani > 1.0:
                                uyari_baslangici = zaman
                            son_uyari_zamani = zaman
                        panel_yaz(canli_panel(
                            seans.sayac.sayi, seans.sayac.hatali, seans.son_aci if seans.poz_var else None,
                            asagi, yukari, seans.sayac.durum, seans.son_uyarilar, zaman, ayar["hedef"],
                            taraf=seans.taraf, egzersiz=seans.egzersiz, form_goster=False, set_yazisi=set_yazisi,
                            son_tekrar_s=None if son_tekrar_zamani is None else zaman - son_tekrar_zamani,
                            son_tekrar_hatali=son_tekrar_hatali,
                            uyari_s=None if uyari_baslangici is None else zaman - uyari_baslangici))
                        uyari_alani.markdown(canli_uyari(None, seans.son_aci if seans.poz_var else None,
                                                         seans.son_uyarilar), unsafe_allow_html=True)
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
            with st.expander("Görüntü işleme ayarları", icon=":material/tune:"):
                goruntu_ayar = goruntu_ayarlari("video")
        cizim.markdown(nasil_durmali(egzersiz), unsafe_allow_html=True)

        if yuklenen and st.button("Analiz et", type="primary", disabled=asagi >= yukari):
            video_ozeti = hashlib.sha256(yuklenen.getbuffer()).hexdigest()
            if vt.video_daha_once_yuklendi(hasta["id"], video_ozeti):
                st.error("Bu video daha önce yüklenmiş. Aynı video ikinci kez kaydedilmez; yeni bir çekim yükleyin.")
                st.stop()
            klasor = tempfile.mkdtemp()
            yol = os.path.join(klasor, yuklenen.name)
            with open(yol, "wb") as f:
                f.write(yuklenen.getbuffer())
            bekleme = st.empty()  # analiz sürerken hareketli logo; ilerleme çubuğu altında
            with bekleme:
                components.html(hareketli_logo(st.context.theme.type, "orta", "Video analiz ediliyor"), height=150)
            cubuk = st.progress(0.0, text="Video işleniyor...")
            try:
                sonuc = videoyu_isle(yol, egzersiz, asagi, yukari, cikti_klasoru=klasor,
                                     ilerleme=lambda o: cubuk.progress(o, text=f"Video işleniyor... %{o * 100:.0f}"),
                                     **goruntu_ayar)
            except Exception as e:
                bekleme.empty()
                cubuk.empty()
                st.error(f"Analiz başarısız oldu: {e}")
                st.stop()
            bekleme.empty()
            cubuk.empty()
            if not sonuc.toplam_tekrar:  # boş seans geçmişe, seriye ve rozetlere girmesin
                st.warning("Video okunamadı, seans kaydedilmedi. Başka bir dosya deneyin." if not sonuc.toplam_kare else
                           "Bu videoda tekrar algılanmadı, seans kaydedilmedi. Kişi baştan ayağa ve yandan görünmeli.")
                st.stop()
            cekim = video_cekim_tarihi(yol)  # eski bir video bugünün planını doldurmasın: çekildiği güne yazılır
            if cekim and cekim.date() != datetime.now().date():
                durum.hesap_mesaji = (f"Video {cekim.day} {AYLAR[cekim.month - 1]} tarihinde çekilmiş; "
                                      f"seans o güne kaydedildi.")
            seans_ekle(sonuc, yuklenen.name, video_ozeti, cekim)
            st.rerun()  # seans görünümüne geç

# ---------------- Sonuçlar ----------------
kayit = secili_seans()
if kayit and not durum.canli and durum.sayfa == "seans" and not fizyo:  # sporcu: tam sayfa
    seans_icerigi(kayit)
