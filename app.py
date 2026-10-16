"""
Egzersiz Takibi - Streamlit arayüzü

Çalıştırma:
    pip install -r requirements.txt
    python -m streamlit run app.py
Tarayıcıda http://localhost:8501 açılır.
"""
import os
import tempfile
import time
from datetime import datetime

import cv2
import pandas as pd
import streamlit as st

from egzersiz import EGZERSIZLER, MODEL_DOSYASI, MODEL_URL
from isleme import EGZERSIZ_ADLARI, IZLENEN_ACI, Seans, videoyu_isle
from rapor import csv_raporu, degerlendirme_metni, kare_csv, pdf_raporu

st.set_page_config(page_title="Egzersiz Takibi", page_icon="🏋️", layout="wide")

durum = st.session_state
durum.setdefault("gecmis", [])     # bu oturumdaki analizlerin özeti
durum.setdefault("sonuc", None)    # (SeansSonucu, kaynak adı)
durum.setdefault("canli", False)   # kamera açık mı


# ---------------- Yardımcılar ----------------
def gecmise_ekle(sonuc, kaynak):
    durum.gecmis.append({
        "Saat": datetime.now().strftime("%H:%M"),
        "Kaynak": kaynak,
        "Egzersiz": EGZERSIZ_ADLARI[sonuc.egzersiz],
        "Tekrar": sonuc.toplam_tekrar,
        "Hatalı": sonuc.hatali_tekrar,
        "Doğru form %": round(sonuc.dogru_orani),
        "Ort. aralık °": round(sonuc.tekrarlar["hareket_araligi"].mean()) if sonuc.toplam_tekrar else None,
    })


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
        kaynak = f"Canlı kamera {datetime.now():%H:%M}"
        durum.sonuc = (sonuc, kaynak)
        gecmise_ekle(sonuc, kaynak)


def ekran_boyutu(kare, genislik=800):
    h, w = kare.shape[:2]
    if w <= genislik:
        return kare
    return cv2.resize(kare, (genislik, int(h * genislik / w)))


# ---------------- Kenar çubuğu ----------------
with st.sidebar:
    st.header("Ayarlar")
    egzersiz = st.selectbox("Egzersiz", list(EGZERSIZLER), format_func=EGZERSIZ_ADLARI.get,
                            disabled=durum.canli)
    _, v_asagi, v_yukari = EGZERSIZLER[egzersiz]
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
    kisi = st.text_input("Kişi / hasta adı (rapora yazılır)", "")
    notlar = st.text_area("Notlar (rapora eklenir)", "", height=80)

# ---------------- Ana alan ----------------
st.title("Poz Tahmini ile Egzersiz Takibi")
st.write("Kamerayla canlı takip edin ya da bir egzersiz videosu yükleyin. Sistem tekrarları "
         "sayar, form hatalarını işaretler ve indirilebilir bir seans raporu hazırlar.")

if not os.path.exists(MODEL_DOSYASI):
    st.info(f"İlk analizde poz modeli (~6 MB) indirilecek. İnternet yoksa modeli "
            f"[buradan]({MODEL_URL}) indirip bu klasöre `{MODEL_DOSYASI}` adıyla koyun.")

kaynak = st.radio("Kaynak", ["📷 Canlı kamera", "🎞️ Video yükle"], horizontal=True,
                  disabled=durum.canli, label_visibility="collapsed")

# ---------- Canlı kamera ----------
if kaynak.startswith("📷"):
    if not durum.canli:
        st.markdown(
            "**Nasıl yapılır?**\n"
            "1. Kamerayı yere ya da masaya sabitleyin; **sol yanınız** kameraya dönük olsun.\n"
            "2. Baştan ayağa kadraja girecek kadar uzaklaşın (genelde 2–3 m).\n"
            "3. **Başlat**'a basın. Geri sayım bitince egzersize başlayın.\n"
            "4. Bitince **Durdur**'a basın; rapor aşağıda açılır.")
        c = st.columns([1, 1, 1, 1])
        kamera_no = c[0].number_input("Kamera numarası", 0, 5, 0,
                                      help="Dizüstünün kendi kamerası genelde 0'dır. "
                                           "Harici USB kamera için 1 deneyin.")
        hazirlik = c[1].number_input("Geri sayım (s)", 0, 15, 5,
                                     help="Yerinize geçmeniz için süre; bu sürede sayım yapılmaz.")
        sure_siniri = c[2].selectbox("Süre sınırı", [0, 30, 60, 120, 300],
                                     format_func=lambda s: "Yok" if s == 0 else f"{s} s")
        hedef = c[3].number_input("Hedef tekrar (0 = yok)", 0, 100, 0,
                                  help="Bu sayıya ulaşınca kayıt kendiliğinden durur.")

        if st.button("▶ Başlat", type="primary", disabled=asagi >= yukari):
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
                durum.ayarlar = {"hazirlik": hazirlik, "sure": sure_siniri, "hedef": hedef}
                durum.sonuc = None
                st.rerun()

    else:  # kamera açık
        if st.button("■ Durdur ve raporla", type="primary"):
            canli_bitir()
            st.rerun()

        ayar = durum.ayarlar
        m = st.columns(4)
        m_tekrar, m_hatali, m_aci, m_sure = (k.empty() for k in m)
        uyari_alani = st.empty()
        goruntu_alani = st.empty()

        kamera, seans = durum.kamera, durum.seans
        bitti = False
        while not bitti:
            ok, kare = kamera.read()
            if not ok:
                st.error("Kameradan görüntü alınamadı.")
                break
            gecen = time.monotonic() - durum.baslangic
            kalan_hazirlik = ayar["hazirlik"] - gecen

            if kalan_hazirlik > 0:  # geri sayım: sadece görüntü
                h, w = kare.shape[:2]
                cv2.putText(kare, f"{int(kalan_hazirlik) + 1}", (w // 2 - 40, h // 2 + 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 4, (0, 255, 255), 8)
                cv2.putText(kare, "Yerine gec", (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
                m_sure.metric("Durum", "Hazırlan")
            else:
                zaman = gecen - ayar["hazirlik"]
                kare = seans.kare_isle(kare, zaman)
                m_tekrar.metric("Tekrar", seans.sayac.sayi,
                                help=f"Hedef: {ayar['hedef']}" if ayar["hedef"] else None)
                m_hatali.metric("Hatalı", seans.sayac.hatali)
                m_aci.metric("Açı", f"{seans.son_aci:.0f}°" if seans.son_aci is not None else "–")
                m_sure.metric("Süre", f"{int(zaman) // 60}:{int(zaman) % 60:02d}")
                if seans.son_uyarilar:
                    uyari_alani.warning(" · ".join(seans.son_uyarilar))
                else:
                    uyari_alani.empty()
                if ayar["sure"] and zaman >= ayar["sure"]:
                    bitti = True
                if ayar["hedef"] and seans.sayac.sayi >= ayar["hedef"]:
                    bitti = True

            goruntu_alani.image(cv2.cvtColor(ekran_boyutu(kare), cv2.COLOR_BGR2RGB))

        canli_bitir()
        st.rerun()

# ---------- Video yükleme ----------
else:
    yuklenen = st.file_uploader("Video yükle", type=["mp4", "mov", "avi", "mkv", "webm"])
    st.caption("İpucu: Kişi kadrajda baştan ayağa görünmeli ve kameraya **yandan (sol taraf)** dönük olmalı.")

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
        durum.sonuc = (sonuc, yuklenen.name)
        gecmise_ekle(sonuc, yuklenen.name)

# ---------------- Sonuçlar ----------------
if durum.sonuc and not durum.canli:
    sonuc, video_adi = durum.sonuc
    st.divider()
    st.subheader(f"Sonuç · {video_adi}")

    m = st.columns(4)
    m[0].metric("Toplam tekrar", sonuc.toplam_tekrar)
    m[1].metric("Hatalı tekrar", sonuc.hatali_tekrar)
    m[2].metric("Doğru form", f"%{sonuc.dogru_orani:.0f}")
    m[3].metric("Poz tespit oranı", f"%{sonuc.tespit_orani:.0f}")

    if sonuc.tespit_orani < 80:
        st.warning("Poz karelerin önemli bir kısmında bulunamadı; sonuçlar eksik olabilir. "
                   "Işığı, kamera açısını ve kadrajı kontrol edin.")
    st.info(degerlendirme_metni(sonuc))

    sol, sag = st.columns([1, 1])
    with sol:
        st.subheader("İşlenmiş video")
        if sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video):
            st.video(sonuc.islenmis_video)
    with sag:
        st.subheader("Açının zamana göre değişimi")
        if len(sonuc.kareler):
            grafik = sonuc.kareler[["zaman_s", "aci"]].rename(columns={"aci": "Açı (°)"})
            grafik["Aşağı eşiği"] = sonuc.asagi_esik
            grafik["Yukarı eşiği"] = sonuc.yukari_esik
            st.line_chart(grafik, x="zaman_s", x_label="Zaman (s)", y_label="Açı (°)",
                          color=["#2a6fdb", "#b0b5bd", "#6f747c"])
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

    st.subheader("Rapor indir")
    taban = os.path.splitext(video_adi)[0].replace(" ", "_").replace(":", "")
    d = st.columns(4)
    d[0].download_button("📄 PDF seans raporu", pdf_raporu(sonuc, kisi, video_adi, notlar),
                         f"{taban}_rapor.pdf", "application/pdf", type="primary")
    d[1].download_button("📊 Tekrar tablosu (CSV)", csv_raporu(sonuc), f"{taban}_tekrarlar.csv", "text/csv")
    d[2].download_button("📈 Kare verisi (CSV)", kare_csv(sonuc), f"{taban}_kareler.csv", "text/csv")
    if sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video):
        with open(sonuc.islenmis_video, "rb") as f:
            d[3].download_button("🎬 İşlenmiş video", f.read(), f"{taban}_islenmis.mp4", "video/mp4")

if len(durum.gecmis) > 1 and not durum.canli:
    st.divider()
    st.subheader("Bu oturumdaki seanslar")
    st.dataframe(pd.DataFrame(durum.gecmis), hide_index=True, width="stretch")