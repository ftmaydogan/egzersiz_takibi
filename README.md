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

**Web arayüzü (video yükleyerek):**
```bash
streamlit run app.py
```
Tarayıcıda `http://localhost:8501` açılır. Egzersizi seçin, videoyu yükleyin, **Analiz et**'e basın.
Sonuç ekranında işlenmiş video, açı grafiği, tekrar tablosu ve indirme düğmeleri bulunur.

**Komut satırı (webcam ile canlı):**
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

## Desteklenen egzersizler

| Egzersiz | İzlenen açı | Varsayılan eşikler | Form kuralı |
|---|---|---|---|
| Squat | Diz (kalça-diz-ayak bileği) | < 90° / > 160° | Gövde öne fazla eğilirse uyarı |
| Biceps curl | Dirsek (omuz-dirsek-bilek) | < 50° / > 150° | Dirsek gövdeden açılırsa uyarı |
| Yana omuz kaldırma | 180 − omuz açısı | < 100° / > 150° | Kol omuz hizasını aşarsa / bükülürse uyarı |

Eşikler arayüzde kenar çubuğundan değiştirilebilir (hareket kısıtlılığı olan hastalar için).

## Çekim önerileri

- Kişi kameraya **yandan (sol tarafı görünecek şekilde)** dönük olmalı; kurallar sol taraf noktalarını kullanır.
- Baştan ayağa kadrajda, iyi aydınlatılmış, sabit kamera.
- Rapordaki "poz tespit oranı" %80'in altındaysa sonuçlar güvenilir değildir.

> Bu sistem bir eğitim projesidir; tıbbi tanı veya tedavi kararı için kullanılmamalıdır.
