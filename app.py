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
from datetime import datetime

import cv2
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from egzersiz import EGZERSIZLER, MODEL_DOSYASI, MODEL_URL
from isleme import EGZERSIZ_ADLARI, IZLENEN_ACI, Seans, uyari_ses_dosyasi, videoyu_isle
from rapor import csv_raporu, degerlendirme_metni, kare_csv, pdf_raporu
from html import escape

from stil import (KART_BILGI, aci_grafigi, canli_panel, css, kart_simgesi, kurulum_adimlari, nasil_durmali,
                  ust_bant)

st.set_page_config(page_title="Egzersiz Takibi", page_icon="🦵", layout="wide")
st.markdown(css(st.context.theme.type), unsafe_allow_html=True)

durum = st.session_state
# Bu oturumdaki seanslar. Her kayıt kendi kişi adını ve notunu taşır; böylece bir seansa
# yazılan not başka bir seansın raporuna karışmaz.
durum.setdefault("seanslar", [])   # [{"no", "sonuc", "kaynak", "saat", "kisi", "not"}]
durum.setdefault("secili", None)   # sonuç ekranında gösterilen seansın numarası
durum.setdefault("canli", False)   # kamera açık mı
durum.setdefault("egzersiz", None)  # ana ekrandaki kartlardan seçilir; başta hiçbiri seçili değil
# İki görünüm: "ana" = egzersiz seçimi ve kamera/video; "seans" = yalnızca bir seansın sonucu
durum.setdefault("sayfa", "ana")


# ---------------- Yardımcılar ----------------
def seans_ekle(sonuc, kaynak):
    """Biten seansı geçmişe ekler ve sonuç ekranında onu gösterir."""
    no = len(durum.seanslar) + 1
    durum.seanslar.append({"no": no, "sonuc": sonuc, "kaynak": kaynak,
                           "saat": datetime.now().strftime("%H:%M"),
                           "kisi": durum.get("kisi_adi", ""), "not": ""})
    durum.secili = no
    durum.sayfa = "seans"


def hasta_degisti():
    """Yeni hasta adı girilince ana sayfa sıfırlanır; eski seanslar geçmişte kalır."""
    durum.secili = None
    durum.egzersiz = None
    durum.sayfa = "ana"


def ana_sayfaya():
    durum.sayfa = "ana"
    durum.secili = None
    durum.egzersiz = None


def seans_sil(no):
    """Seansı oturum geçmişinden siler. Açıksa ana sayfaya dönülür."""
    durum.seanslar = [k for k in durum.seanslar if k["no"] != no]
    if durum.secili == no:
        ana_sayfaya()


def hasta_duzelt(no):
    """Kenar çubuğundaki "Düzenle" menüsü: seansı doğru hastaya taşır (yanlış hastaya kaydedildiyse)."""
    yeni = durum.get(f"duzelt_{no}", "").strip()
    for k in durum.seanslar:
        if k["no"] == no:
            k["kisi"] = yeni


def hasta_hatirlatici(yer, anahtar):
    """Seans başlamadan önce kimin adına kaydedileceğini gösterir (yanlış hastaya kaydı önler)."""
    ad = durum.get("kisi_adi", "").strip()
    onceki = [k for k in durum.seanslar if k["kisi"] == ad]
    if ad:
        ek = f" · bu hastanın son seansı {onceki[-1]['saat']}" if onceki else " · bu hastanın ilk seansı"
        yer.markdown(f'<div class="hasta-hatirlatma">👤 Bu seans <b>{escape(ad)}</b> adına kaydedilecek{ek}.</div>',
                     unsafe_allow_html=True)
    else:
        yer.markdown('<div class="hasta-hatirlatma uyari">⚠️ Hasta adı girilmedi; seans <b>Adsız hasta</b> '
                     'olarak kaydedilecek. Sol menüden adı girin.</div>', unsafe_allow_html=True)


def seans_goster(no):
    """Kenar çubuğundan seçilen seansı yalnızca sonuçlarıyla gösterir (seçenekler gizlenir)."""
    durum.secili = no
    durum.egzersiz = None
    durum.sayfa = "seans"
    durum.kaydir = True  # sayfa aşağıdaysa sonucun başına çık


def secili_seans():
    for kayit in durum.seanslar:
        if kayit["no"] == durum.secili:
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
    ana_gorunum = durum.sayfa == "ana" or durum.canli
    st.button("Ana sayfa", icon=":material/home:", width="stretch", disabled=durum.canli,
              type="primary" if ana_gorunum else "secondary", on_click=ana_sayfaya)
    st.write("")
    egzersiz = durum.egzersiz
    asagi = yukari = None
    if not ana_gorunum:
        pass  # seans görünümünde egzersiz ayarları gösterilmez
    elif egzersiz is None:
        st.header("Ayarlar")
        st.caption("Egzersiz seçilmedi. Ana sayfadaki kartlardan birini seçin.")
    else:
        st.header("Ayarlar")
        _, v_asagi, v_yukari = EGZERSIZLER[egzersiz]
        st.markdown(f"**{EGZERSIZ_ADLARI[egzersiz]}**")
        st.caption(f"İzlenen: {IZLENEN_ACI[egzersiz]}")

        with st.expander("Eşikler (fizyoterapist ayarı)"):
            st.caption("Açı **aşağı eşiğinin** altına inip **yukarı eşiğinin** üstüne çıkınca "
                       "1 tekrar sayılır. Hareket kısıtlılığı olan hastalarda eşikleri gevşetin.")
            asagi = st.slider("Aşağı eşiği (°)", 20, 170, int(v_asagi), key=f"a_{egzersiz}",
                              disabled=durum.canli)
            yukari = st.slider("Yukarı eşiği (°)", 30, 180, int(v_yukari), key=f"y_{egzersiz}",
                               disabled=durum.canli)
            if asagi >= yukari:
                st.error("Aşağı eşiği, yukarı eşiğinden küçük olmalı.")

    st.divider()
    st.text_input("Hasta adı", key="kisi_adi", on_change=hasta_degisti, disabled=durum.canli,
                  placeholder="Ör. Ayşe Yılmaz",
                  help="Yeni seanslar bu ada kaydedilir. Ad değişince ana sayfa yeni hasta için "
                       "sıfırlanır; önceki hastanın seansları aşağıdaki listede kalır.")

    # Oturumdaki seanslar: hastaya göre gruplu; tıklanınca ayrıntılar ana sayfada açılır
    if durum.seanslar:
        with st.expander(f"Oturumdaki seanslar · {len(durum.seanslar)}", expanded=durum.sayfa == "seans"):
            hastalar = list(dict.fromkeys(k["kisi"] for k in durum.seanslar))
            for hasta in hastalar:
                seanslari = [k for k in durum.seanslar if k["kisi"] == hasta][::-1]  # en yeni üstte
                ad = hasta or "Adsız hasta"
                bas_harf = "".join(p[0] for p in ad.split()[:2]).upper()
                st.markdown(f'<div class="hasta-baslik"><span class="avatar">{escape(bas_harf)}</span>'
                            f'<div><b>{escape(ad)}</b><small>{len(seanslari)} seans</small></div></div>',
                            unsafe_allow_html=True)
                for k in seanslari:
                    s = k["sonuc"]
                    baslik = KART_BILGI.get(s.egzersiz, (EGZERSIZ_ADLARI[s.egzersiz],))[0]
                    not_isareti = " · 📝" if k["not"] else ""
                    satir, duzenle = st.columns([5, 1], gap="small", vertical_alignment="center")
                    satir.button(f"**{baslik}** · {k['saat']}  \n"
                                 f"{s.toplam_tekrar} tekrar · %{s.dogru_orani:.0f} doğru{not_isareti}",
                                 key=f"seans_{k['no']}", width="stretch", disabled=durum.canli,
                                 type="primary" if k["no"] == durum.secili else "secondary",
                                 on_click=seans_goster, args=(k["no"],))
                    with duzenle.popover("", icon=":material/edit:", disabled=durum.canli,
                                         help="Düzenle: hasta adı / sil"):
                        st.markdown(f"**Seans {k['no']} · {baslik} · {k['saat']}**")
                        st.text_input("Hasta adı", value=k["kisi"], key=f"duzelt_{k['no']}",
                                      on_change=hasta_duzelt, args=(k["no"],),
                                      help="Seans yanlış hastaya kaydedildiyse doğru adı yazıp Enter'a basın.")
                        st.caption("Doğru adı yazıp **Enter**'a basın; seans o hastanın altına taşınır.")
                        st.divider()
                        st.button("Seansı sil", key=f"sil_{k['no']}", icon=":material/delete:",
                                  on_click=seans_sil, args=(k["no"],))
                        st.caption("Silme geri alınamaz; PDF'ini indirmediyseniz rapor da kaybolur.")
            st.caption("Ayrıntılar için bir seansa tıklayın. 📝 notu olan seans.")

# ---------------- Ana alan ----------------
st.markdown(ust_bant(), unsafe_allow_html=True)

if not os.path.exists(MODEL_DOSYASI):
    st.markdown(f'<p class="ince-not">İlk başlatmada poz modeli (6 MB) internetten iner. İnternet yoksa '
                f'<a href="{MODEL_URL}">modeli indirip</a> bu klasöre <code>{MODEL_DOSYASI}</code> adıyla koyun.</p>',
                unsafe_allow_html=True)


def egzersiz_sec(ad):
    durum.egzersiz = ad


# ---------- Egzersiz kartları ----------
if durum.sayfa == "ana" and not durum.canli:  # kartlar yalnızca ana sayfada; kamera açıkken gizli
    st.markdown('<p class="bolum-baslik">Egzersiz seçin</p>', unsafe_allow_html=True)
    kartlar = st.columns(len(EGZERSIZLER), gap="small")
    for sutun, ad in zip(kartlar, EGZERSIZLER):
        secili = ad == egzersiz
        baslik, aciklama = KART_BILGI.get(ad, (EGZERSIZ_ADLARI.get(ad, ad), IZLENEN_ACI.get(ad, "")))
        with sutun.container(border=True, key=f"kart_sec_{ad}" if secili else f"kart_{ad}"):
            st.markdown(f'<div class="kart">{kart_simgesi(ad) if ad in KART_BILGI else ""}'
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
    st.info("Başlamak için yukarıdan bir egzersiz seçin. Önceki seansları sol menüdeki **Oturumdaki seanslar** listesinden açabilirsiniz.", icon="👆")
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
                sure_siniri = c[2].selectbox("Süre sınırı", [0, 30, 60, 120, 300],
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
                        if seans.sayac.sayi > onceki_sayi:
                            son_tekrar_zamani = zaman
                            son_tekrar_hatali = seans.sayac.hatali > onceki_hatali
                        if seans.son_uyarilar:
                            # 1 sn'den uzun aradan sonra gelen uyarı "yeni" sayılır; titreyen uyarı sürekli sallanmasın
                            if zaman - son_uyari_zamani > 1.0:
                                uyari_baslangici = zaman
                            son_uyari_zamani = zaman
                        panel_alani.markdown(canli_panel(
                            seans.sayac.sayi, seans.sayac.hatali, seans.son_aci if seans.poz_var else None,
                            asagi, yukari, seans.sayac.durum, seans.son_uyarilar, zaman, ayar["hedef"],
                            taraf=seans.taraf, egzersiz=seans.egzersiz,
                            son_tekrar_s=None if son_tekrar_zamani is None else zaman - son_tekrar_zamani,
                            son_tekrar_hatali=son_tekrar_hatali,
                            uyari_s=None if uyari_baslangici is None else zaman - uyari_baslangici),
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
    st.subheader(f"Seans {kayit['no']} · {kayit['kisi'] or 'Adsız hasta'} · {EGZERSIZ_ADLARI[sonuc.egzersiz]}")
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

    # Not: form içinde yazılır, "Kaydet"e basınca bu seansa kaydedilir ve PDF'e girer.
    st.subheader("Seans notu")
    with st.form(key=f"not_formu_{kayit['no']}", border=True):
        not_alani = st.text_area("Not (rapora eklenir)", value=kayit["not"], height=100,
                                 placeholder="Örn. Hasta 3. tekrardan sonra dizinde ağrı hissetti.")
        if st.form_submit_button("Notu kaydet", type="primary", icon=":material/save:"):
            kayit["not"] = not_alani.strip()
            st.toast("Not kaydedildi; PDF raporuna eklendi.", icon="✅")
            st.rerun()
    if kayit["not"]:
        st.caption("Kaydedilmiş not PDF raporuna eklenir.")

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
