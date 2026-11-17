"""
Egzersiz Takibi - Streamlit arayüzü

Çalıştırma:
    pip install -r requirements.txt
    python -m streamlit run app.py
Tarayıcıda http://localhost:8501 açılır.
"""
import io
import os
import tempfile
import time
import wave

import cv2
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import veritabani as vt
from egzersiz import EGZERSIZLER, MODEL_DOSYASI, MODEL_URL
from isleme import EGZERSIZ_ADLARI, IZLENEN_ACI, Seans, uyari_ses_dosyasi, videoyu_isle
from rapor import csv_raporu, degerlendirme_metni, kare_csv, pdf_raporu
from html import escape

from stil import (KART_BILGI, aci_grafigi, canli_panel, css, kart_simgesi, kurulum_adimlari, nasil_durmali,
                  ust_bant)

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
                           format_func={vt.HASTA: "Hasta", vt.FIZYOTERAPIST: "Fizyoterapist"}.get)
            ad_soyad = st.text_input("Ad soyad", placeholder="Ör. Ayşe Yılmaz")
            yeni_ad = st.text_input("Kullanıcı adı", placeholder="Ör. ayse.yilmaz", autocomplete="username",
                                    help="Küçük harf, rakam, nokta ve alt çizgi; 3-30 karakter.")
            yeni_parola = st.text_input("Parola", type="password", autocomplete="new-password",
                                        help="En az 6 karakter.")
            tekrar = st.text_input("Parola (tekrar)", type="password", autocomplete="new-password")
            davet = st.text_input("Davet kodu (yalnızca fizyoterapist)", type="password",
                                  help="Fizyoterapist hesabı yalnızca davet koduyla açılır. Hastaların "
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
SURE_SECENEKLERI = [0, 30, 60, 120, 300]  # süre sınırı seçenekleri (s); 0 = yok
durum.setdefault("secili", None)   # sonuç ekranında gösterilen seansın numarası
durum.setdefault("canli", False)   # kamera açık mı
durum.setdefault("egzersiz", None)  # ana ekrandaki kartlardan seçilir; başta hiçbiri seçili değil
# İki görünüm: "ana" = egzersiz seçimi ve kamera/video; "seans" = yalnızca bir seansın sonucu
durum.setdefault("sayfa", "ana")

# Program ve seans listesi her çalıştırmada tazelenir: fizyoterapistin programdaki değişikliği hastaya,
# hastanın yeni seansı fizyoterapiste yansısın. Diskten yüklenmiş seans sonuçları korunur.
if hasta is not None and not durum.canli:
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    yuklenmis = {k["no"]: k["sonuc"] for k in durum.seanslar}
    durum.seanslar = vt.seanslari_getir(kullanici["id"], hasta["id"])
    for k in durum.seanslar:
        k["sonuc"] = yuklenmis.get(k["no"])
    if not fizyo and durum.program and durum.egzersiz not in durum.program:
        durum.egzersiz = None  # programdan çıkarılan egzersiz seçili kalmasın


# ---------------- Yardımcılar ----------------
def seans_ekle(sonuc, kaynak):
    """Biten seansı hastanın hesabına kaydeder ve sonuç ekranında onu gösterir."""
    try:
        kayit = vt.seans_kaydet(kullanici["id"], hasta["id"], sonuc, kaynak)
    except Exception as e:
        st.error(f"Seans kaydedilemedi: {e}")
        return
    durum.seanslar.append(kayit)
    durum.secili = kayit["no"]
    durum.sayfa = "seans"


def ana_sayfaya():
    durum.sayfa = "ana"
    durum.secili = None
    durum.egzersiz = None


def seans_sil(no):
    """Seansı hesaptan kalıcı olarak siler. Açıksa ana sayfaya dönülür."""
    vt.seans_sil(kullanici["id"], no)
    durum.seanslar = [k for k in durum.seanslar if k["no"] != no]
    if durum.secili == no:
        ana_sayfaya()


def hasta_ekle_formu():
    try:
        yeni = vt.hasta_ekle(kullanici["id"], durum.get("yeni_hasta", ""))
    except (ValueError, PermissionError) as e:
        durum.hasta_hatasi = str(e)
        return
    durum.yeni_hasta = ""
    hasta_sec(yeni)


def hastayi_cikar(hasta_id):
    vt.hasta_cikar(kullanici["id"], hasta_id)
    hasta_sec(None)


def hasta_listeden_secildi():
    hasta_sec(durum.hasta_listesi.get(durum.hasta_secimi))


def program_kaydet(egz, asagi, yukari, hedef, sure):
    vt.program_kaydet(kullanici["id"], hasta["id"], egz, asagi, yukari, hedef, sure)
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    st.toast(f"{EGZERSIZ_ADLARI[egz]}, {hasta['ad_soyad']} adlı hastanın programına kaydedildi.", icon="✅")


def programdan_cikar(egz):
    vt.programdan_cikar(kullanici["id"], hasta["id"], egz)
    durum.program = vt.program_getir(kullanici["id"], hasta["id"])
    for k in ("pa", "py", "ph", "ps"):
        durum.pop(f"{k}_{hasta['id']}_{egz}", None)  # panel varsayılan değerlere dönsün


def program_metni(p):
    """Program satırının kısa özeti: "10 tekrar · 60 s · 90°–160°"."""
    parcalar = [f"{p['hedef']} tekrar" if p["hedef"] else "tekrar sınırı yok"]
    if p["sure"]:
        parcalar.append(f"{p['sure']} s")
    parcalar.append(f"{p['asagi']}°–{p['yukari']}°")
    return " · ".join(parcalar)


def hasta_hatirlatici(yer, anahtar):
    """Seans başlamadan önce kimin hesabına kaydedileceğini gösterir (yanlış hastaya kaydı önler)."""
    ek = f" · son seans {durum.seanslar[-1]['saat']}" if durum.seanslar else " · ilk seans"
    kime = f"<b>{escape(hasta['ad_soyad'])}</b> adlı hastanın hesabına" if fizyo else "hesabınıza"
    yer.markdown(f'<div class="hasta-hatirlatma">👤 Bu seans {kime} kaydedilecek{ek}.</div>',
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
                    st.error(f"Seans dosyaları okunamadı: {e}")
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


# ---------------- Kenar çubuğu ----------------
with st.sidebar:
    hesap, cikis = st.columns([4, 1], vertical_alignment="center")
    rol_adi = "Fizyoterapist" if fizyo else "Hasta"
    hesap.markdown(f"{'🩺' if fizyo else '👤'} **{escape(kullanici['ad_soyad'])}**  \n"
                   f"<small>@{escape(kullanici['kullanici_adi'])} · {rol_adi}</small>", unsafe_allow_html=True)
    cikis.button("", icon=":material/logout:", help="Çıkış yap", disabled=durum.canli, on_click=oturumu_kapat)

    if fizyo:  # hastalarım: seç / ekle / çıkar
        hastalar = vt.hastalari_getir(kullanici["id"])
        if hastalar:
            durum.hasta_listesi = {h["id"]: h for h in hastalar}
            durum.hasta_secimi = hasta["id"] if hasta and hasta["id"] in durum.hasta_listesi else None
            st.selectbox("Hasta", list(durum.hasta_listesi), key="hasta_secimi",
                         format_func=lambda i: f"{durum.hasta_listesi[i]['ad_soyad']} "
                                               f"(@{durum.hasta_listesi[i]['kullanici_adi']})",
                         placeholder="Hasta seçin", on_change=hasta_listeden_secildi, disabled=durum.canli)
        with st.popover("Hasta ekle / çıkar", icon=":material/group_add:", width="stretch", disabled=durum.canli):
            st.text_input("Hastanın kullanıcı adı", key="yeni_hasta", placeholder="Ör. ayse.yilmaz",
                          help="Hasta önce kendisi 'Hasta' olarak üye olur, kullanıcı adını size söyler.")
            st.button("Listeme ekle", icon=":material/person_add:", on_click=hasta_ekle_formu, type="primary")
            if durum.get("hasta_hatasi"):
                st.error(durum.pop("hasta_hatasi"))
            if hasta:
                st.divider()
                st.button(f"{hasta['ad_soyad']} adlı hastayı listemden çıkar", icon=":material/person_remove:",
                          on_click=hastayi_cikar, args=(hasta["id"],))
                st.caption("Hastanın hesabı ve seansları silinmez; yalnızca listenizden çıkar.")
        st.divider()
    else:
        fizyolar = vt.fizyoterapistleri_getir(kullanici["id"])
        if fizyolar:
            st.caption("🩺 Fizyoterapistiniz: " + ", ".join(escape(f["ad_soyad"]) for f in fizyolar))
        else:
            st.caption(f"🩺 Henüz bir fizyoterapiste bağlı değilsiniz. Kullanıcı adınızı "
                       f"(**@{escape(kullanici['kullanici_adi'])}**) fizyoterapistinize verin.")

    ana_gorunum = durum.sayfa == "ana" or durum.canli
    st.button("Ana sayfa", icon=":material/home:", width="stretch", disabled=durum.canli,
              type="primary" if ana_gorunum else "secondary", on_click=ana_sayfaya)
    st.write("")
    egzersiz = durum.egzersiz
    asagi = yukari = None
    program = durum.program.get(egzersiz) if egzersiz else None  # bu egzersiz hastaya atanmış mı
    if hasta is None or not ana_gorunum:
        pass  # hasta seçilmeden ya da seans görünümünde ayarlar gösterilmez
    elif fizyo:  # fizyoterapist: hastanın programının özeti (ayarlar ana alandaki panelde)
        st.header("Program")
        if durum.program:
            for egz, p in durum.program.items():
                st.markdown(f'<div class="program-satir"><b>{escape(KART_BILGI.get(egz, (EGZERSIZ_ADLARI[egz],))[0])}</b>'
                            f'<small>{escape(program_metni(p))}</small></div>', unsafe_allow_html=True)
        else:
            st.caption("Bu hastaya henüz egzersiz atanmadı. Ana sayfadaki kartlardan birini seçip programa ekleyin.")
    elif egzersiz is None:
        st.header("Ayarlar")
        st.caption("Egzersiz seçilmedi. Ana sayfadaki kartlardan birini seçin.")
    else:  # hasta: ayarları görür ama değiştiremez
        st.header("Ayarlar")
        _, asagi, yukari = EGZERSIZLER[egzersiz]
        if program:
            asagi, yukari = program["asagi"], program["yukari"]
        st.markdown(f"**{EGZERSIZ_ADLARI[egzersiz]}**")
        st.caption(f"İzlenen: {IZLENEN_ACI[egzersiz]}")
        if program:
            satirlar = (f"Hedef: {program['hedef'] or 'sınır yok'}{' tekrar' if program['hedef'] else ''}<br>"
                        f"Süre: {str(program['sure']) + ' s' if program['sure'] else 'sınır yok'}<br>"
                        f"Eşikler: aşağı {asagi}° · yukarı {yukari}°")
            baslik = "Fizyoterapistinizin programı"
        else:
            satirlar = f"Eşikler: aşağı {int(asagi)}° · yukarı {int(yukari)}°"
            baslik = "Varsayılan ayarlar"
        st.markdown(f'<div class="kilit">🔒 <b>{baslik}</b><br>{satirlar}<br>'
                    f'<small>Yalnızca fizyoterapistiniz değiştirebilir.</small></div>', unsafe_allow_html=True)

    st.divider()

    # Hastanın kayıtlı seansları: tıklanınca ayrıntılar ana sayfada açılır
    if hasta is not None and durum.seanslar:
        with st.expander(f"Kayıtlı seanslar · {len(durum.seanslar)}", expanded=True):
            ad = hasta["ad_soyad"]
            bas_harf = "".join(p[0] for p in ad.split()[:2]).upper()
            st.markdown(f'<div class="hasta-baslik"><span class="avatar">{escape(bas_harf)}</span>'
                        f'<div><b>{escape(ad)}</b><small>{len(durum.seanslar)} seans</small></div></div>',
                        unsafe_allow_html=True)
            for k in durum.seanslar[::-1]:  # en yeni üstte
                baslik = KART_BILGI.get(k["egzersiz"], (EGZERSIZ_ADLARI.get(k["egzersiz"], k["egzersiz"]),))[0]
                not_isareti = " · 📝" if k["not"] else ""
                satir, duzenle = st.columns([5, 1], gap="small", vertical_alignment="center")
                satir.button(f"**{baslik}** · {k['saat']}  \n"
                             f"{k['toplam_tekrar']} tekrar · %{k['dogru_orani']:.0f} doğru{not_isareti}",
                             key=f"seans_{k['no']}", width="stretch", disabled=durum.canli,
                             type="primary" if k["no"] == durum.secili else "secondary",
                             on_click=seans_goster, args=(k["no"],))
                with duzenle.popover("", icon=":material/delete:", disabled=durum.canli, help="Seansı sil"):
                    st.markdown(f"**{baslik} · {k['saat']}**")
                    st.button("Seansı sil", key=f"sil_{k['no']}", icon=":material/delete:",
                              on_click=seans_sil, args=(k["no"],))
                    st.caption("Silme geri alınamaz; seansın videosu ve raporu da kalıcı olarak silinir.")
            st.caption("Ayrıntılar için bir seansa tıklayın. 📝 fizyoterapist notu olan seans.")

# ---------------- Ana alan ----------------
st.markdown(ust_bant(), unsafe_allow_html=True)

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
    d = p or {"asagi": int(v_asagi), "yukari": int(v_yukari), "hedef": 10, "sure": 0}
    k = f"{hasta['id']}_{egz}"
    kutu = st.container(border=True)
    sol, sag = kutu.columns([3, 2], gap="medium")
    sag.markdown(nasil_durmali(egz), unsafe_allow_html=True)
    with sol:
        durum_yazisi = "✅ Programda" if p else "Programda değil"
        st.markdown(f"**{escape(EGZERSIZ_ADLARI[egz])}** · {escape(hasta['ad_soyad'])} için program  \n"
                    f"<small>{durum_yazisi} · İzlenen: {escape(IZLENEN_ACI[egz])}</small>", unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        hedef = c1.number_input("Hedef tekrar (0 = sınır yok)", 0, 100, int(d["hedef"]), key=f"ph_{k}",
                                help="Hasta bu sayıya ulaşınca kayıt kendiliğinden durur.")
        secenekler = sorted(set(SURE_SECENEKLERI) | {int(d["sure"])})
        sure = c2.selectbox("Süre sınırı", secenekler, index=secenekler.index(int(d["sure"])), key=f"ps_{k}",
                            format_func=lambda s: "Yok" if s == 0 else f"{s} s")
        asagi = st.slider("Aşağı eşiği (°)", 20, 170, int(d["asagi"]), key=f"pa_{k}")
        yukari = st.slider("Yukarı eşiği (°)", 30, 180, int(d["yukari"]), key=f"py_{k}")
        st.caption("Açı **aşağı eşiğinin** altına inip **yukarı eşiğinin** üstüne çıkınca 1 tekrar sayılır. "
                   "Hareket kısıtlılığı olan hastalarda eşikleri gevşetin.")
        if asagi >= yukari:
            st.error("Aşağı eşiği, yukarı eşiğinden küçük olmalı.")
        degisti = p is None or (asagi, yukari, hedef, sure) != (p["asagi"], p["yukari"], p["hedef"], p["sure"])
        b1, b2 = st.columns(2)
        b1.button("Programı güncelle" if p else "Programa ekle", type="primary", width="stretch",
                  icon=":material/save:" if p else ":material/playlist_add:",
                  disabled=asagi >= yukari or not degisti,
                  on_click=program_kaydet, args=(egz, asagi, yukari, hedef, sure))
        b2.button("Programdan çıkar", icon=":material/playlist_remove:", width="stretch", disabled=p is None,
                  on_click=programdan_cikar, args=(egz,))


if hasta is None:  # fizyoterapist henüz hasta seçmedi
    if vt.hastalari_getir(kullanici["id"]):
        st.info("Çalışmak istediğiniz hastayı sol menüdeki **Hasta** listesinden seçin.", icon="👈")
    else:
        st.info("Listenizde henüz hasta yok. Hastanız önce **Hasta** olarak üye olsun; sonra sol menüdeki "
                "**Hasta ekle / çıkar** ile kullanıcı adını yazarak listenize ekleyin.", icon="🩺")
    st.stop()


# ---------- Egzersiz kartları ----------
# Hastaya program atanmışsa hasta yalnızca programdaki egzersizleri görür
programli = not fizyo and bool(durum.program)
gosterilen = [e for e in EGZERSIZLER if e in durum.program] if programli else list(EGZERSIZLER)

if durum.sayfa == "ana" and not durum.canli:  # kartlar yalnızca ana sayfada; kamera açıkken gizli
    baslik_yazisi = ("Programınız" if programli else
                     f"{hasta['ad_soyad']} için egzersiz atayın" if fizyo else "Egzersiz seçin")
    st.markdown(f'<p class="bolum-baslik">{escape(baslik_yazisi)}</p>', unsafe_allow_html=True)
    kartlar = st.columns(len(EGZERSIZLER), gap="small")  # kart genişliği program kısa olsa da aynı kalsın
    for sutun, ad in zip(kartlar, gosterilen):
        secili = ad == egzersiz
        baslik, aciklama = KART_BILGI.get(ad, (EGZERSIZ_ADLARI.get(ad, ad), IZLENEN_ACI.get(ad, "")))
        if ad in durum.program:  # programdaki egzersiz: hedefi göster, fizyoterapiste rozet
            aciklama = program_metni(durum.program[ad]).split(" · ")[0] + " · " + aciklama.split(" · ")[0]
        rozet = '<em class="rozet">✓ Programda</em>' if fizyo and ad in durum.program else ""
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
        st.info("Hastaya atamak istediğiniz egzersizi yukarıdan seçin; hedef tekrarı, süreyi ve eşikleri "
                "belirleyip programa ekleyin. Hastanın seansları sol menüdeki **Kayıtlı seanslar** listesinde.",
                icon="👆")
    else:
        neyi = "Fizyoterapistinizin programındaki egzersizlerden birini" if programli else "Bir egzersiz"
        st.info(f"Başlamak için yukarıdan {neyi[0].lower() + neyi[1:]} seçin. Önceki seansları sol menüdeki "
                "**Kayıtlı seanslar** listesinden açabilirsiniz.", icon="👆")
elif fizyo:
    program_paneli(egzersiz)
else:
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
                    kilit = "🔒 Fizyoterapistiniz belirledi."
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
                if kutu.button("Başlat", type="primary", disabled=asagi >= yukari, icon=":material/videocam:"):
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
                        for kalinlik, renk in ((22, (36, 28, 23)), (10, (245, 230, 215))):
                            cv2.putText(kare, sayi_yazi, (w // 2 - 45, h // 2 + 45),
                                        cv2.FONT_HERSHEY_DUPLEX, 4, renk, kalinlik, cv2.LINE_AA)
                        panel_alani.markdown(canli_panel(0, 0, None, asagi, yukari, "yukari", [], 0,
                                                         ayar["hedef"], hazirlik=int(kalan_hazirlik) + 1),
                                             unsafe_allow_html=True)
                    else:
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
            seans_ekle(sonuc, yuklenen.name)
            st.rerun()  # seans görünümüne geç

# ---------------- Sonuçlar ----------------
kayit = secili_seans()
if kayit and not durum.canli and durum.sayfa == "seans":
    sonuc, video_adi = kayit["sonuc"], kayit["kaynak"]
    st.markdown('<div id="seans-sonucu"></div>', unsafe_allow_html=True)
    if durum.pop("kaydir", False):  # kenar çubuğundan seans seçildi: sayfayı sonuca kaydır
        components.html("""<script>
            const hedef = () => window.parent.document.getElementById("seans-sonucu");
            let deneme = 0;
            const kaydir = () => { const h = hedef();
                if (h) h.scrollIntoView({behavior: "smooth", block: "start"});
                else if (deneme++ < 20) setTimeout(kaydir, 100); };
            setTimeout(kaydir, 150);
        </script>""", height=0)
    st.divider()
    st.subheader(f"{kayit['kisi'] or hasta['ad_soyad']} · {EGZERSIZ_ADLARI[sonuc.egzersiz]}")
    st.caption(f"{video_adi} · {kayit['saat']}")

    m = st.columns(4)
    m[0].metric("Toplam tekrar", sonuc.toplam_tekrar)
    m[1].metric("Hatalı tekrar", sonuc.hatali_tekrar)
    m[2].metric("Doğru form", f"%{sonuc.dogru_orani:.0f}")
    m[3].metric("Poz tespit oranı", f"%{sonuc.tespit_orani:.0f}")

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
        tablo = sonuc.tekrarlar.rename(columns={
            "tekrar": "#", "baslangic_s": "Başlangıç (s)", "bitis_s": "Bitiş (s)", "sure_s": "Süre (s)",
            "min_aci": "Min °", "max_aci": "Maks °", "hareket_araligi": "Aralık °",
            "hatali": "Hatalı", "uyarilar": "Uyarılar"})
        st.dataframe(tablo, hide_index=True, width="stretch")
    else:
        st.write("Tamamlanmış tekrar tespit edilmedi.")

    # Fizyoterapist notu: yalnızca fizyoterapist yazar; hasta okur. Kaydedilen not PDF'e girer.
    st.subheader("Fizyoterapist notu")
    if fizyo:
        with st.form(key=f"not_formu_{kayit['no']}", border=True):
            not_alani = st.text_area("Not (rapora eklenir, hasta da görür)", value=kayit["not"], height=100,
                                     placeholder="Örn. Hasta 3. tekrardan sonra dizinde ağrı hissetti.")
            if st.form_submit_button("Notu kaydet", type="primary", icon=":material/save:"):
                vt.seans_notu_kaydet(kullanici["id"], kayit["no"], not_alani)
                kayit["not"] = not_alani.strip()
                st.toast("Not kaydedildi; PDF raporuna eklendi.", icon="✅")
                st.rerun()
    elif kayit["not"]:
        st.markdown(f'<div class="not-kutu">{escape(kayit["not"])}</div>', unsafe_allow_html=True)
        st.caption("🔒 Notu yalnızca fizyoterapistiniz yazabilir.")
    else:
        st.caption("🔒 Fizyoterapistiniz bu seansa not eklediğinde burada görünür.")

    st.subheader("Rapor indir")
    taban = f"seans{kayit['no']}_" + os.path.splitext(video_adi)[0].replace(" ", "_").replace(":", "")
    d = st.columns(4)
    d[0].download_button("PDF seans raporu", pdf_raporu(sonuc, kayit["kisi"], video_adi, kayit["not"]),
                         f"{taban}_rapor.pdf", "application/pdf", type="primary", icon=":material/picture_as_pdf:")
    d[1].download_button("Tekrar tablosu (CSV)", csv_raporu(sonuc), f"{taban}_tekrarlar.csv", "text/csv", icon=":material/table:")
    d[2].download_button("Kare verisi (CSV)", kare_csv(sonuc), f"{taban}_kareler.csv", "text/csv", icon=":material/timeline:")
    if sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video):
        with open(sonuc.islenmis_video, "rb") as f:
            d[3].download_button("İşlenmiş video", f.read(), f"{taban}_islenmis.mp4", "video/mp4", icon=":material/movie:")
