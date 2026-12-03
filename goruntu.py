"""
Görüntü işleme: poz modeline verilmeden önce kareyi iyileştirme ve açı sinyalini yumuşatma.

Ön işleme (kare -> model):
    - CLAHE (Contrast Limited Adaptive Histogram Equalization): görüntü küçük karolara bölünür, her karonun
      histogramı ayrı ayrı eşitlenir; kırpma sınırı gürültünün aşırı büyümesini engeller. Renkler bozulmasın
      diye yalnızca LAB uzayının parlaklık (L) kanalına uygulanır.
    - Gamma düzeltme: çıkış = 255 * (giriş/255) ^ gamma. gamma < 1 karanlık bölgeleri açar. Gamma, karenin
      ortalama parlaklığı hedef parlaklığa (orta gri) gelecek şekilde otomatik seçilir.
    - Otomatik: karanlık karede gamma + CLAHE, düşük kontrastlı karede yalnızca CLAHE, iyi karede hiçbir şey.

Yumuşatma (açı -> sayaç):
    - Hareketli ortalama: son N açının ortalaması. Basit ama hızlı harekette gecikir (N/2 kare kadar).
    - One-Euro filtresi (Casiez vd., 2012): hıza göre kesim frekansını ayarlayan alçak geçiren filtre.
      Yavaşken güçlü yumuşatır (titreme azalır), hızlıyken az yumuşatır (gecikme azalır).
"""
import math

import cv2
import numpy as np

IYILESTIRME_ADLARI = {
    "kapali": "Kapalı",
    "otomatik": "Otomatik (ışığa göre)",
    "clahe": "CLAHE (kontrast)",
    "gamma": "Gamma (aydınlatma)",
}
FILTRE_ADLARI = {
    "ortalama": "Hareketli ortalama",
    "one_euro": "One-Euro filtresi",
}

KARANLIK_ESIGI = 90       # ortalama parlaklık (0-255) bunun altındaysa kare karanlık sayılır
DUSUK_KONTRAST_ESIGI = 30  # parlaklığın standart sapması bunun altındaysa kontrast düşük sayılır
HEDEF_PARLAKLIK = 0.5      # otomatik gamma hedefi (0-1)

_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))


def parlaklik_olc(kare):
    """(ortalama, standart sapma): gri tonlu karenin parlaklığı ve kontrastı (0-255)."""
    gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)
    ort, std = cv2.meanStdDev(gri)
    return float(ort[0][0]), float(std[0][0])


def clahe_uygula(kare):
    """BGR kareye LAB uzayının L kanalında CLAHE uygular."""
    lab = cv2.cvtColor(kare, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    return cv2.cvtColor(cv2.merge((_clahe.apply(l), a, b)), cv2.COLOR_LAB2BGR)


def gamma_hesapla(ortalama):
    """Ortalama parlaklığı HEDEF_PARLAKLIK'a taşıyan gamma (0.3-1.0 arası; görüntüyü yalnızca açar)."""
    oran = min(max(ortalama / 255.0, 0.01), 0.99)
    return float(np.clip(math.log(HEDEF_PARLAKLIK) / math.log(oran), 0.3, 1.0))


def gamma_uygula(kare, gamma):
    """Arama tablosu (LUT) ile gamma düzeltme; her piksel için üs almaktan çok daha hızlıdır."""
    tablo = (255.0 * (np.arange(256) / 255.0) ** gamma).clip(0, 255).astype(np.uint8)
    return cv2.LUT(kare, tablo)


def iyilestir(kare, mod):
    """Kareyi seçilen yönteme göre iyileştirir. (yeni kare, uygulanan adımlar listesi) döndürür."""
    if mod == "kapali":
        return kare, []
    ortalama, std = parlaklik_olc(kare)
    if mod == "clahe":
        return clahe_uygula(kare), ["CLAHE"]
    if mod == "gamma":
        g = gamma_hesapla(ortalama)
        return (gamma_uygula(kare, g), [f"gamma {g:.2f}"]) if g < 0.98 else (kare, [])
    # otomatik: yalnızca gerektiğinde
    adimlar = []
    if ortalama < KARANLIK_ESIGI:
        g = gamma_hesapla(ortalama)
        kare = gamma_uygula(kare, g)
        adimlar.append(f"gamma {g:.2f}")
    if ortalama < KARANLIK_ESIGI or std < DUSUK_KONTRAST_ESIGI:
        kare = clahe_uygula(kare)
        adimlar.append("CLAHE")
    return kare, adimlar


class OneEuroFiltre:
    """One-Euro filtresi. min_kesim (Hz): durağan sinyalde yumuşatma (küçük = daha yumuşak);
    beta: hıza tepki (büyük = hızlı harekette daha az gecikme)."""

    def __init__(self, min_kesim=1.0, beta=0.02, turev_kesim=1.0):
        self.min_kesim, self.beta, self.turev_kesim = min_kesim, beta, turev_kesim
        self._x = self._dx = self._t = None

    @staticmethod
    def _alfa(kesim, dt):
        tau = 1.0 / (2 * math.pi * kesim)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x, t):
        if self._x is None:
            self._x, self._dx, self._t = x, 0.0, t
            return x
        dt = max(t - self._t, 1e-3)
        dx = (x - self._x) / dt
        a_d = self._alfa(self.turev_kesim, dt)
        self._dx = a_d * dx + (1 - a_d) * self._dx
        kesim = self.min_kesim + self.beta * abs(self._dx)
        a = self._alfa(kesim, dt)
        self._x = a * x + (1 - a) * self._x
        self._t = t
        return self._x
