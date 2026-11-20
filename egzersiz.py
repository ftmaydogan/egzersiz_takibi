"""
Poz Tahmini ile Egzersiz Takibi - ilk prototip (MediaPipe Pose)

Kullanım:
    python egzersiz.py --egzersiz squat                 # webcam
    python egzersiz.py --egzersiz curl --video video.mp4
    python egzersiz.py --egzersiz squat --video video.mp4 --cikti sonuc.mp4
İlk çalıştırmada poz modeli (~6 MB) otomatik indirilir.
Çıkmak için 'q' tuşuna basın.
"""
import argparse
from collections import deque

import numpy as np


def aci_hesapla(a, b, c):
    """b noktasındaki açıyı (derece) verir. a, b, c: (x, y) koordinatları."""
    a, b, c = np.array(a), np.array(b), np.array(c)
    ba, bc = a - b, c - b
    uzunluk = np.linalg.norm(ba) * np.linalg.norm(bc)
    if uzunluk == 0:
        return 0.0
    cos = np.dot(ba, bc) / uzunluk
    return float(np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))))


class TekrarSayaci:
    """Açı eşiklerine dayalı durum makinesi.
    Açı 'asagi_esik'in altına inince 'aşağı', 'yukari_esik'in üstüne çıkınca
    'yukarı' olur; aşağı -> yukarı geçişi 1 tekrar sayılır."""

    def __init__(self, asagi_esik, yukari_esik, pencere=5, filtre="ortalama"):
        """filtre: "ortalama" (son 'pencere' açının ortalaması) ya da "one_euro" (goruntu.OneEuroFiltre)."""
        self.asagi_esik = asagi_esik
        self.yukari_esik = yukari_esik
        self.durum = "yukari"
        self.sayi = 0
        self.hatali = 0
        self._tekrar_hatali = False
        self._son = deque(maxlen=pencere)  # gürültü azaltma (hareketli ortalama)
        self._one_euro, self._kare = None, 0
        if filtre == "one_euro":
            from goruntu import OneEuroFiltre
            self._one_euro = OneEuroFiltre()

    def guncelle(self, aci, form_hatasi=False, zaman_s=None):
        """zaman_s: One-Euro filtresi kare aralığını bilmek için kullanır (verilmezse 30 fps varsayılır)."""
        if self._one_euro is not None:
            self._kare += 1
            aci = self._one_euro(aci, zaman_s if zaman_s is not None else self._kare / 30)
        else:
            self._son.append(aci)
            aci = sum(self._son) / len(self._son)
        # Form hatası yalnızca hareket sırasında tekrara yazılır. Tepede dinlenirken (açı yukarı eşiğinin
        # üstünde) görülen hata, henüz başlamamış bir sonraki tekrarı hatalı saydırmasın.
        if form_hatasi and (self.durum == "asagi" or aci < self.yukari_esik):
            self._tekrar_hatali = True
        if self.durum == "yukari" and aci < self.asagi_esik:
            self.durum = "asagi"
        elif self.durum == "asagi" and aci > self.yukari_esik:
            self.durum = "yukari"
            self.sayi += 1
            if self._tekrar_hatali:
                self.hatali += 1
            self._tekrar_hatali = False
        return aci


# Her egzersiz: hangi açı izlenir, eşikler, form kuralları.
# Noktalar MediaPipe indeksleri (sol taraf; sağ yan kameraya dönükse isleme.py sağ noktaları
# bu indekslere taşır): 11 omuz, 13 dirsek, 15 bilek,
# 23 kalça, 25 diz, 27 ayak bileği.
def squat_analiz(p):
    diz = aci_hesapla(p[23], p[25], p[27])
    govde = aci_hesapla(p[11], p[23], p[25])  # omuz-kalça-diz
    uyarilar = []
    if diz < 100 and govde < 60:
        uyarilar.append("Govdeni fazla one egme")
    return diz, uyarilar


def curl_analiz(p):
    dirsek = aci_hesapla(p[11], p[13], p[15])
    omuz = aci_hesapla(p[23], p[11], p[13])  # kalça-omuz-dirsek
    uyarilar = []
    if omuz > 35:
        uyarilar.append("Dirsegini govdene yakin tut")
    return dirsek, uyarilar


def omuz_kaldirma_analiz(p):
    omuz = aci_hesapla(p[23], p[11], p[13])
    dirsek = aci_hesapla(p[11], p[13], p[15])
    uyarilar = []
    if omuz > 110:
        uyarilar.append("Kolunu omuz hizasindan fazla kaldirma")
    if dirsek < 140:
        uyarilar.append("Kolunu duz tut")
    return omuz, uyarilar


def sinav_analiz(p):
    dirsek = aci_hesapla(p[11], p[13], p[15])   # omuz-dirsek-bilek
    vucut = aci_hesapla(p[11], p[23], p[27])    # omuz-kalça-ayak bileği
    uyarilar = []
    if vucut < 150:
        uyarilar.append("Vucudunu duz tut")
    return dirsek, uyarilar


def kopru_analiz(p):
    kalca = aci_hesapla(p[11], p[23], p[25])    # omuz-kalça-diz
    diz = aci_hesapla(p[23], p[25], p[27])      # kalça-diz-ayak bileği
    uyarilar = []
    if diz > 120:
        uyarilar.append("Ayaklarini kalcana yaklastir")
    return kalca, uyarilar


# Her egzersizin açı ve form kuralı için kullandığı noktalar (sol taraf indeksleri). Bunlardan biri
# görünmüyorsa (MediaPipe visibility düşükse) o karede ölçüm yapılmaz; tahmin edilen noktaya güvenilmez.
GEREKLI_NOKTALAR = {
    "squat": (11, 23, 25, 27),
    "curl": (11, 13, 15, 23),
    "omuz": (11, 13, 15, 23),
    "sinav": (11, 13, 15, 23, 27),
    "kopru": (11, 23, 25, 27),
}

# analiz fonksiyonu, aşağı eşiği, yukarı eşiği
EGZERSIZLER = {
    "squat": (squat_analiz, 90, 160),
    "curl": (curl_analiz, 50, 150),
    # omuz kaldırmada "aşağı" = kol yukarıda (açı büyük); açıyı ters çeviriyoruz
    "omuz": (lambda p: (lambda a, u: (180 - a, u))(*omuz_kaldirma_analiz(p)), 100, 150),
    "sinav": (sinav_analiz, 90, 160),
    # köprüde "aşağı" = kalça yukarıda (açı büyük); omuz kaldırmadaki gibi açıyı ters çeviriyoruz
    "kopru": (lambda p: (lambda a, u: (180 - a, u))(*kopru_analiz(p)), 20, 40),
}


# MediaPipe'ın üç poz modeli: büyüdükçe doğruluk artar, hız düşer.
MODELLER = {
    "lite": "Lite · en hızlı (~6 MB)",
    "full": "Full · dengeli (~9 MB)",
    "heavy": "Heavy · en doğru, yavaş (~30 MB)",
}


def model_url(model="lite"):
    return ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
            f"pose_landmarker_{model}/float16/latest/pose_landmarker_{model}.task")


def model_dosyasi(model="lite"):
    return f"pose_landmarker_{model}.task"


MODEL_URL, MODEL_DOSYASI = model_url(), model_dosyasi()


def model_indir(model="lite"):
    import os
    import urllib.request
    if model not in MODELLER:
        raise ValueError(f"Bilinmeyen model: {model}")
    dosya = model_dosyasi(model)
    if not os.path.exists(dosya):
        print(f"Model indiriliyor ({model})...")
        urllib.request.urlretrieve(model_url(model), dosya + ".indiriliyor")
        os.replace(dosya + ".indiriliyor", dosya)  # yarım kalan indirme bozuk model bırakmasın
    return dosya


def iskelet_ciz(kare, p, baglantilar):
    import cv2
    for b in baglantilar:
        cv2.line(kare, tuple(map(int, p[b.start])), tuple(map(int, p[b.end])), (255, 255, 255), 2)
    for x, y in p:
        cv2.circle(kare, (int(x), int(y)), 4, (0, 128, 255), -1)


def main():
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python import vision

    ap = argparse.ArgumentParser()
    ap.add_argument("--egzersiz", choices=EGZERSIZLER, default="squat")
    ap.add_argument("--video", help="video dosyası (boşsa webcam)")
    ap.add_argument("--cikti", help="işlenmiş videoyu bu dosyaya kaydet (ör. sonuc.mp4)")
    ap.add_argument("--ekransiz", action="store_true", help="pencere açma")
    args = ap.parse_args()

    analiz, asagi, yukari = EGZERSIZLER[args.egzersiz]
    sayac = TekrarSayaci(asagi, yukari)
    secenekler = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=model_indir()),
        running_mode=vision.RunningMode.VIDEO,
    )
    baglantilar = vision.PoseLandmarksConnections.POSE_LANDMARKS
    kamera = cv2.VideoCapture(args.video if args.video else 0)
    fps = kamera.get(cv2.CAP_PROP_FPS) or 30
    yazici = None
    kare_no = 0

    with vision.PoseLandmarker.create_from_options(secenekler) as landmarker:
        while kamera.isOpened():
            ok, kare = kamera.read()
            if not ok:
                break
            goruntu = mp.Image(image_format=mp.ImageFormat.SRGB,
                               data=cv2.cvtColor(kare, cv2.COLOR_BGR2RGB))
            sonuc = landmarker.detect_for_video(goruntu, int(kare_no * 1000 / fps))
            kare_no += 1
            if sonuc.pose_landmarks:
                h, w = kare.shape[:2]
                p = [(lm.x * w, lm.y * h) for lm in sonuc.pose_landmarks[0]]
                aci, uyarilar = analiz(p)
                aci = sayac.guncelle(aci, form_hatasi=bool(uyarilar))
                iskelet_ciz(kare, p, baglantilar)
                cv2.putText(kare, f"Tekrar: {sayac.sayi}  Hatali: {sayac.hatali}", (10, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                cv2.putText(kare, f"Aci: {aci:.0f}  Durum: {sayac.durum}", (10, 80),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
                for i, u in enumerate(uyarilar):
                    cv2.putText(kare, u, (10, 120 + 35 * i),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            if args.cikti:
                if yazici is None:
                    h, w = kare.shape[:2]
                    yazici = cv2.VideoWriter(args.cikti, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                yazici.write(kare)
            if not args.ekransiz:
                cv2.imshow("Egzersiz Takibi", kare)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    kamera.release()
    if yazici:
        yazici.release()
    cv2.destroyAllWindows()
    print(f"Toplam tekrar: {sayac.sayi}, hatali tekrar: {sayac.hatali}")


if __name__ == "__main__":
    main()
