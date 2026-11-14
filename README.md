# Poz Tahmini ile Egzersiz ve Fizyoterapi Takibi

Videodaki kişinin iskelet noktalarını MediaPipe Pose ile çıkarır, eklem açılarından tekrar sayar,
form hatalarını işaretler ve seans raporu (PDF/CSV) üretir.

## Kurulum

```bash
pip install -r requirements.txt
```

İlk çalıştırmada poz modeli (`pose_landmarker_lite.task`, ~6 MB) otomatik indirilir.
İnternet yoksa modeli elle indirip proje klasörüne koyun:
https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task

## Kullanım

**Web arayüzü:**
```bash
python -m streamlit run app.py
```
Tarayıcıda `http://localhost:8501` açılır. İki kaynak var:

- **Canlı kamera:** Egzersizi seçin, **Başlat**'a basın. Geri sayımdan sonra sayaç canlı çalışır.
  **Durdur**'a basınca (ya da süre sınırı / hedef tekrar dolunca) rapor ekranı açılır.
  Kamera açılmazsa kamera numarasını 1 yapın veya kamerayı kullanan diğer uygulamaları kapatın.
- **Video yükle:** Videoyu yükleyin, **Analiz et**'e basın.

Sonuç ekranında işlenmiş video, açı grafiği, tekrar tablosu ve indirme düğmeleri bulunur.

**Komut satırı (arayüzsüz, OpenCV penceresiyle):**
```bash
python egzersiz.py --egzersiz squat
python egzersiz.py --egzersiz curl --video video.mp4 --cikti sonuc.mp4
```

## Dosyalar

| Dosya | Görevi |
|---|---|
| `egzersiz.py` | Açı hesabı, tekrar sayacı (durum makinesi), egzersiz kuralları, CLI |
| `isleme.py` | Videoyu işler; kare verisi ve tekrar bazlı özet (süre, min/maks açı, hareket aralığı) toplar |
| `rapor.py` | PDF seans raporu, CSV dışa aktarma, otomatik değerlendirme metni |
| `app.py` | Streamlit arayüzü |
| `stil.py` | Renkler, yazı tipi, üst bant, canlı takip paneli; ekip adları `EKIP` listesinden |
| `.streamlit/config.toml` | Arayüz teması |

## Desteklenen egzersizler

| Egzersiz | İzlenen açı | Varsayılan eşikler | Form kuralı |
|---|---|---|---|
| Squat | Diz (kalça-diz-ayak bileği) | < 90° / > 160° | Gövde öne fazla eğilirse uyarı |
| Biceps curl | Dirsek (omuz-dirsek-bilek) | < 50° / > 150° | Dirsek gövdeden açılırsa uyarı |
| Yana omuz kaldırma | 180 − omuz açısı | < 100° / > 150° | Kol omuz hizasını aşarsa / bükülürse uyarı |
| Şınav | Dirsek (omuz-dirsek-bilek) | < 90° / > 160° | Vücut düz çizgiden saparsa uyarı |
| Köprü (kalça kaldırma) | 180 − kalça açısı (omuz-kalça-diz) | < 20° / > 40° | Ayaklar kalçadan fazla uzaksa (diz > 120°) uyarı |

Eşikler arayüzde kenar çubuğundan değiştirilebilir (hareket kısıtlılığı olan hastalar için).

## Çekim önerileri

- Kişi kameraya **yandan** dönük olmalı. Sol ya da sağ yan fark etmez: sistem kameraya yakın olan yanı
  otomatik seçer (MediaPipe derinlik bilgisiyle) ve o yanın noktalarını ölçer. Ölçülen taraf rapora yazılır.
- Köprü için kişi sırtüstü yatar, dizler bükülü; kamerayı yer seviyesine yakın, yandan yerleştirin.
- Baştan ayağa kadrajda, iyi aydınlatılmış, sabit kamera.
- Rapordaki "poz tespit oranı" %80'in altındaysa sonuçlar güvenilir değildir.

> Bu sistem bir eğitim projesidir; tıbbi tanı veya tedavi kararı için kullanılmamalıdır.
