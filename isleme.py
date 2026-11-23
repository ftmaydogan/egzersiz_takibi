"""
Video işleme motoru: egzersiz.py'deki analiz ve sayaç mantığını kullanır,
kare kare verileri ve tekrar bazlı özetleri toplar. Arayüz (app.py) ve
rapor (rapor.py) bu modülün döndürdüğü SeansSonucu nesnesini kullanır.
"""
import os
import subprocess
import tempfile
from collections import Counter, deque
from dataclasses import dataclass, field
from functools import lru_cache

import cv2
import matplotlib
import mediapipe as mp
import numpy as np
import pandas as pd
from mediapipe.tasks.python import BaseOptions, vision
from PIL import Image, ImageDraw, ImageFont

from egzersiz import EGZERSIZLER, TekrarSayaci, iskelet_ciz, model_indir

EGZERSIZ_ADLARI = {
    "squat": "Squat (çömelme)",
    "curl": "Biceps curl (dirsek bükme)",
    "omuz": "Yana omuz kaldırma",
    "sinav": "Şınav",
    "kopru": "Köprü (kalça kaldırma)",
}
IZLENEN_ACI = {
    "squat": "Diz açısı (kalça-diz-ayak bileği)",
    "curl": "Dirsek açısı (omuz-dirsek-bilek)",
    "omuz": "180 - omuz açısı (kalça-omuz-dirsek)",
    "sinav": "Dirsek açısı (omuz-dirsek-bilek)",
    "kopru": "180 - kalça açısı (omuz-kalça-diz)",
}
# Ekrana basılan ASCII uyarıları raporda Türkçe karakterli göstermek için
UYARI_METNI = {
    "Govdeni fazla one egme": "Gövdeni fazla öne eğme",
    "Dirsegini govdene yakin tut": "Dirseğini gövdene yakın tut",
    "Kolunu omuz hizasindan fazla kaldirma": "Kolunu omuz hizasından fazla kaldırma",
    "Kolunu duz tut": "Kolunu düz tut",
    "Vucudunu duz tut": "Vücudunu düz tut",
    "Ayaklarini kalcana yaklastir": "Ayaklarını kalçana yaklaştır",
}
# Sesli uyarılar: her uyarı metni için sesler/ klasöründeki konuşma kaydı.
# Dosya adı, ASCII uyarı metninin küçük harfli, alt çizgili hali (ör. "Kolunu duz tut" -> kolunu_duz_tut.wav).
# Yeni bir uyarı eklerseniz aynı adla bir WAV kaydı da ekleyin; kayıt yoksa sistem bip sesi çalar.
SES_KLASORU = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sesler")


def uyari_ses_dosyasi(ascii_metin):
    yol = os.path.join(SES_KLASORU, ascii_metin.lower().replace(" ", "_") + ".wav")
    return yol if os.path.exists(yol) else None


@dataclass
class SeansSonucu:
    egzersiz: str
    asagi_esik: float
    yukari_esik: float
    fps: float
    toplam_kare: int
    poz_bulunan_kare: int
    kareler: pd.DataFrame          # zaman_s, aci, durum, uyari
    tekrarlar: pd.DataFrame        # tekrar, baslangic_s, bitis_s, sure_s, min_aci, max_aci, hareket_araligi, hatali, uyarilar
    uyari_sayilari: Counter = field(default_factory=Counter)
    islenmis_video: str | None = None
    sag_yan_kare: int = 0          # sağ yan kameraya dönükken ölçülen kare sayısı

    @property
    def sag_yan_orani(self):
        return self.sag_yan_kare / self.poz_bulunan_kare * 100 if self.poz_bulunan_kare else 0.0

    @property
    def taraf_metni(self):
        """Rapor ve sonuç ekranı için ölçülen taraf özeti."""
        if not self.poz_bulunan_kare:
            return "-"
        sag = self.sag_yan_orani
        if sag >= 95:
            return "Sağ yan"
        if sag <= 5:
            return "Sol yan"
        return f"Sol yan %{100 - sag:.0f}, sağ yan %{sag:.0f}"

    @property
    def toplam_tekrar(self):
        return len(self.tekrarlar)

    @property
    def hatali_tekrar(self):
        return int(self.tekrarlar["hatali"].sum()) if len(self.tekrarlar) else 0

    @property
    def dogru_orani(self):
        return (1 - self.hatali_tekrar / self.toplam_tekrar) * 100 if self.toplam_tekrar else 0.0

    @property
    def sure_s(self):
        return self.toplam_kare / self.fps if self.fps else 0.0

    @property
    def tespit_orani(self):
        return self.poz_bulunan_kare / self.toplam_kare * 100 if self.toplam_kare else 0.0


def _tarayici_icin_donustur(girdi, cikti, giris_fps=None):
    """OpenCV'nin mp4v çıktısı tarayıcıda oynamaz; H.264'e çevir.
    giris_fps: kameradan kayıtta gerçek kare hızı (video doğru hızda oynasın diye)."""
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg = "ffmpeg"
    komut = [ffmpeg, "-y", "-loglevel", "error"]
    if giris_fps:
        komut += ["-r", f"{giris_fps:.2f}"]
    komut += ["-i", girdi, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", cikti]
    try:
        subprocess.run(komut, check=True)
        return cikti
    except Exception:
        return girdi


BEYAZ, AMBER = (255, 255, 255), (74, 176, 242)  # BGR; arayüzdeki (koyu tema) amber ile aynı
KOYU = (36, 28, 23)  # BGR; koyu lacivert-gri kenar
FONT_DOSYASI = os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "DejaVuSans-Bold.ttf")


@lru_cache(maxsize=8)
def _font(boy):
    return ImageFont.truetype(FONT_DOSYASI, boy)


def _yazilar(kare, satirlar):
    """Videonun sol üstüne koyu kenarlı, Türkçe karakterli yazılar.
    satirlar: [(metin, ölçek, BGR renk), ...]. OpenCV Türkçe karakter yazamadığı için Pillow kullanılır;
    hız için yalnızca yazıların olduğu şerit dönüştürülür."""
    if not satirlar:
        return
    h, w = kare.shape[:2]
    taban = max(16, int(min(h, w) * 0.042))   # yazı boyu kısa kenara göre (dikey videoda dev olmasın)
    yukseklik = min(h, int(14 + sum(taban * o * 1.4 for _, o, _ in satirlar) + taban * 0.4))
    serit = Image.fromarray(cv2.cvtColor(kare[:yukseklik], cv2.COLOR_BGR2RGB))
    ciz = ImageDraw.Draw(serit)
    y = 12
    for metin, olcek, renk in satirlar:
        boy = int(taban * olcek)
        ciz.text((14, y), metin, font=_font(boy), fill=renk[::-1],
                 stroke_width=max(2, boy // 9), stroke_fill=KOYU[::-1])
        y += int(boy * 1.4)
    kare[:yukseklik] = cv2.cvtColor(np.asarray(serit), cv2.COLOR_RGB2BGR)


# Taraf seçimi: MediaPipe her noktaya bir derinlik (z) verir; küçük z = kameraya yakın.
# Kameraya hangi yan dönükse o yanın noktaları ölçülür. Kurallar sol taraf indekslerini kullandığından
# sağ yan dönükse sol ve sağ noktaların yeri değiştirilir (kurallar aynen çalışır).
SOL_NOKTALAR, SAG_NOKTALAR = (11, 23, 25), (12, 24, 26)  # omuz, kalça, diz
YON_ESIGI = 0.10  # iki yan arasındaki fark bundan küçükse karar değişmez
# MediaPipe sol-sağ nokta çiftleri: omuz, dirsek, bilek, kalça, diz, ayak bileği
SOL_SAG_CIFTLERI = [(11, 12), (13, 14), (15, 16), (23, 24), (25, 26), (27, 28)]


TARAF_ADI = {"sol": "Sol", "sag": "Sağ"}


def sag_yani_sola_cevir(p):
    """Sağ yan kameraya dönükken sağ taraf noktalarını sol taraf indekslerine koyar."""
    p = list(p)
    for sol, sag in SOL_SAG_CIFTLERI:
        p[sol], p[sag] = p[sag], p[sol]
    return p


SUTUNLAR = ["tekrar", "baslangic_s", "bitis_s", "sure_s", "min_aci", "max_aci",
            "hareket_araligi", "hatali", "uyarilar"]


class Seans:
    """Kare kare analiz yapan seans. Hem video dosyası hem canlı kamera bunu kullanır.

    s = Seans("squat", 90, 160)
    for kare, zaman_s in ...:
        cizili = s.kare_isle(kare, zaman_s)
    sonuc = s.bitir()
    """

    def __init__(self, egzersiz, asagi_esik=None, yukari_esik=None, cikti_klasoru=None, fps=None):
        self.analiz, v_asagi, v_yukari = EGZERSIZLER[egzersiz]
        self.egzersiz = egzersiz
        self.asagi_esik = v_asagi if asagi_esik is None else asagi_esik
        self.yukari_esik = v_yukari if yukari_esik is None else yukari_esik
        self.sayac = TekrarSayaci(self.asagi_esik, self.yukari_esik)
        self.fps = fps  # video dosyasında bilinir; kamerada sonunda ölçülür

        self.klasor = cikti_klasoru or tempfile.mkdtemp()
        self.ham_video = os.path.join(self.klasor, "islenmis_ham.mp4")
        self.son_video = os.path.join(self.klasor, "islenmis.mp4")

        secenekler = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_indir()),
            running_mode=vision.RunningMode.VIDEO,
        )
        self.landmarker = vision.PoseLandmarker.create_from_options(secenekler)
        self.baglantilar = vision.PoseLandmarksConnections.POSE_LANDMARKS

        self.satirlar, self.tekrarlar = [], []
        self.uyari_sayilari = Counter()
        self.yazici = None
        self.kare_no = self.bulunan = 0
        self.son_zaman = 0.0
        self._son_ms = -1
        self.son_aci = None
        self.son_uyarilar = []
        self.son_ascii_uyarilar = []
        self.poz_var = False
        self.taraf = "sol"                 # ölçülen yan: "sol" ya da "sag" (kameraya dönük olan)
        self._yon_gecmisi = deque(maxlen=15)
        self.sag_yan_kare = 0
        # o anki tekrarın verileri
        self._t_bas, self._t_min, self._t_max, self._t_uyari = 0.0, None, None, set()

    def kare_isle(self, kare, zaman_s):
        """BGR kareyi işler, üzerine iskelet ve sayaç çizer, kareyi döndürür."""
        zaman_ms = max(int(zaman_s * 1000), self._son_ms + 1)  # MediaPipe artan zaman ister
        self._son_ms = zaman_ms
        self.son_zaman = zaman_s
        goruntu = mp.Image(image_format=mp.ImageFormat.SRGB,
                           data=cv2.cvtColor(kare, cv2.COLOR_BGR2RGB))
        sonuc = self.landmarker.detect_for_video(goruntu, zaman_ms)
        self.kare_no += 1
        self.son_uyarilar = []
        self.son_ascii_uyarilar = []
        self.poz_var = bool(sonuc.pose_landmarks)

        if sonuc.pose_landmarks:
            self.bulunan += 1
            sayac = self.sayac
            h, w = kare.shape[:2]
            noktalar = sonuc.pose_landmarks[0]
            p = [(lm.x * w, lm.y * h) for lm in noktalar]

            # Taraf seçimi: hangi yan belirgin şekilde yakınsa o oy alır; son karelerin çoğunluğu karar verir
            sol_z = sum(noktalar[i].z for i in SOL_NOKTALAR) / len(SOL_NOKTALAR)
            sag_z = sum(noktalar[i].z for i in SAG_NOKTALAR) / len(SAG_NOKTALAR)
            if abs(sol_z - sag_z) > YON_ESIGI:
                self._yon_gecmisi.append(sag_z < sol_z)  # True: sağ yan yakın
            if self._yon_gecmisi:
                self.taraf = "sag" if sum(self._yon_gecmisi) > len(self._yon_gecmisi) / 2 else "sol"
            self.sag_yan_kare += self.taraf == "sag"

            aci, uyarilar = self.analiz(sag_yani_sola_cevir(p) if self.taraf == "sag" else p)
            onceki, onceki_hatali = sayac.sayi, sayac.hatali
            aci = sayac.guncelle(aci, form_hatasi=bool(uyarilar))
            self.son_aci = aci
            self.son_uyarilar = [UYARI_METNI.get(u, u) for u in uyarilar]
            self.son_ascii_uyarilar = list(uyarilar)  # ses dosyalarını bulmak için

            self._t_min = aci if self._t_min is None else min(self._t_min, aci)
            self._t_max = aci if self._t_max is None else max(self._t_max, aci)
            for u in self.son_uyarilar:
                self._t_uyari.add(u)
                self.uyari_sayilari[u] += 1

            if sayac.sayi > onceki:  # tekrar tamamlandı
                self.tekrarlar.append({
                    "tekrar": sayac.sayi,
                    "baslangic_s": round(self._t_bas, 2),
                    "bitis_s": round(zaman_s, 2),
                    "sure_s": round(zaman_s - self._t_bas, 2),
                    "min_aci": round(self._t_min, 1),
                    "max_aci": round(self._t_max, 1),
                    "hareket_araligi": round(self._t_max - self._t_min, 1),
                    "hatali": sayac.hatali > onceki_hatali,
                    "uyarilar": ", ".join(sorted(self._t_uyari)),
                })
                self._t_bas, self._t_min, self._t_max, self._t_uyari = zaman_s, aci, aci, set()

            self.satirlar.append({"zaman_s": round(zaman_s, 3), "aci": round(aci, 2),
                                  "durum": sayac.durum, "uyari": "; ".join(self.son_uyarilar)})

            iskelet_ciz(kare, p, self.baglantilar)
            yazilar = [(f"Tekrar {sayac.sayi}    Hatalı {sayac.hatali}", 1.0, BEYAZ),
                       (f"Açı {aci:.0f}°    {TARAF_ADI[self.taraf]} yan", 0.8, BEYAZ)]
            yazilar += [(u, 0.8, AMBER) for u in self.son_uyarilar]
            yazili = kare.copy()  # kayda yazılı hâli gider; ekrana yazısız kare döner (bilgi panelde ve bantta)
            _yazilar(yazili, yazilar)
        else:
            yazili = kare.copy()
            _yazilar(yazili, [("Kişi görünmüyor", 0.9, AMBER)])

        if self.yazici is None:
            h, w = kare.shape[:2]
            self.yazici = cv2.VideoWriter(self.ham_video, cv2.VideoWriter_fourcc(*"mp4v"),
                                          self.fps or 30, (w, h))
        self.yazici.write(yazili)
        return kare

    def bitir(self):
        """Kaynakları kapatır ve SeansSonucu döndürür."""
        try:
            self.landmarker.close()
        except Exception:
            pass
        canli = self.fps is None
        if canli:  # kamerada gerçek kare hızını ölç
            self.fps = (self.kare_no / self.son_zaman) if self.son_zaman > 0 else 30.0
        video = None
        if self.yazici:
            self.yazici.release()
            video = _tarayici_icin_donustur(self.ham_video, self.son_video,
                                            giris_fps=self.fps if canli else None)
        return SeansSonucu(
            egzersiz=self.egzersiz, asagi_esik=self.asagi_esik, yukari_esik=self.yukari_esik,
            fps=self.fps, toplam_kare=self.kare_no, poz_bulunan_kare=self.bulunan,
            kareler=pd.DataFrame(self.satirlar, columns=["zaman_s", "aci", "durum", "uyari"]),
            tekrarlar=pd.DataFrame(self.tekrarlar, columns=SUTUNLAR),
            uyari_sayilari=self.uyari_sayilari, islenmis_video=video,
            sag_yan_kare=self.sag_yan_kare,
        )


def video_cekim_tarihi(video_yolu):
    """Videonun kendi meta verisindeki çekim zamanı (yerel saat, datetime) ya da bulunamazsa None.
    Telefonla çekilen mp4/mov dosyalarında genelde "creation_time" bulunur."""
    import re
    from datetime import datetime, timezone
    try:
        import imageio_ffmpeg
        cikti = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", video_yolu],
                               capture_output=True, text=True, errors="ignore", timeout=30).stderr
    except Exception:
        return None
    bulunan = re.search(r"creation_time\s*:\s*(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})", cikti)
    if not bulunan:
        return None
    try:
        utc = datetime.fromisoformat(bulunan.group(1).replace(" ", "T")).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    yerel = utc.astimezone().replace(tzinfo=None)
    # Bazı cihazlar saati 1970 ya da gelecekte yazar: o zaman güvenilmez sayılır
    return yerel if datetime(2015, 1, 1) <= yerel <= datetime.now() else None


def videoyu_isle(video_yolu, egzersiz, asagi_esik=None, yukari_esik=None,
                 cikti_klasoru=None, ilerleme=None):
    """Video dosyasını işler ve SeansSonucu döndürür.
    ilerleme: (oran 0-1) alan isteğe bağlı fonksiyon."""
    kamera = cv2.VideoCapture(video_yolu)
    fps = kamera.get(cv2.CAP_PROP_FPS) or 30
    toplam = int(kamera.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    seans = Seans(egzersiz, asagi_esik, yukari_esik, cikti_klasoru, fps=fps)
    try:
        while True:
            ok, kare = kamera.read()
            if not ok:
                break
            seans.kare_isle(kare, seans.kare_no / fps)
            if ilerleme and toplam:
                ilerleme(min(seans.kare_no / toplam, 1.0))
    finally:
        kamera.release()
    return seans.bitir()
