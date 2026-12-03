# Poz Tahmini ile Egzersiz ve Fizyoterapi Takibi

Videodaki kişinin iskelet noktalarını MediaPipe Pose ile çıkarır, eklem açılarından tekrar sayar,
form hatalarını işaretler ve seans raporu (PDF/CSV) üretir.

## Hızlı başlangıç (demo veriyle)

Python 3.10 kurulu olsun, sonra proje klasöründe:

| Sistem | Çalıştırma |
|---|---|
| macOS | `baslat.command` dosyasına çift tıklayın |
| Windows | `baslat.bat` dosyasına çift tıklayın |
| Linux | `./baslat.sh` |

İlk açılışta paketler ve poz modeli iner, birkaç dakika sürer. Site `http://localhost:8501` adresinde açılır;
çalıştığı pencere kapanırsa site de durur. Hesaplar ve parola `demo_veri/egzersiz_demo_HESAPLARI.txt` dosyasındadır.

## Kurulum

Python 3.10 veya üstü gerekir.

```bash
python3.10 -m venv .venv
.venv/bin/pip install --only-binary :all: -r requirements.txt
```

`--only-binary :all:` hazır paketleri kullanır; yoksa macOS'ta OpenCV kaynak koddan derlenmeye çalışılır (çok uzun sürer).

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

Yalnızca kendi bilgisayarınızdan erişmek için `--server.address localhost` ekleyin.

**Görüntü işleme ayarları** (canlı kamerada "Görüntü işleme" düğmesi, video yüklemede "Görüntü işleme ayarları"):

| Ayar | Seçenekler | Ne yapar |
|---|---|---|
| Görüntü iyileştirme | Kapalı / Otomatik / CLAHE / Gamma | Kare modele verilmeden önce iyileştirilir. Otomatik: karanlık karede gamma + CLAHE, düşük kontrastta CLAHE |
| Poz modeli | Lite / Full / Heavy | Büyük model daha doğru ama yavaş; seçilen model ilk kullanımda iner |
| Açı yumuşatma | Hareketli ortalama / One-Euro | One-Euro hızlı harekette daha az gecikir |

Seçilen ayarlar seans raporuna yazılır. Seçilen yandaki gerekli eklemlerden biri net görünmüyorsa (MediaPipe
visibility < 0,5) o karede ölçüm yapılmaz; tahmin edilen noktalarla tekrar sayılmaz.

**Komut satırı (arayüzsüz, OpenCV penceresiyle):**
```bash
python egzersiz.py --egzersiz squat
python egzersiz.py --egzersiz curl --video video.mp4 --cikti sonuc.mp4
```

### Üyelik ve kayıtlı seanslar

Web arayüzü açılınca **Giriş yap / Üye ol** ekranı gelir. İki hesap türü vardır:

| | Sporcu | Spor hocası |
|---|---|---|
| Üyelik | Serbest | Yalnızca **davet koduyla** |
| Egzersiz yapma (kamera / video) | ✔ | — (kayıt yapmaz) |
| Haftalık program (egzersiz, günler, set × tekrar, eşikler, süre) | 🔒 Görür, değiştiremez | Sporcu başına atar |
| Seansları ve raporları görme | Kendi seansları | Listesindeki sporcuların seansları |
| Seans videosu | Kendisi görür, isterse hocasıyla paylaşır | Yalnızca paylaşılan videolar |
| Seans notu | 🔒 Okur | Yazar (PDF raporuna girer) |
| Zorlanma / ağrı bildirimi | Seans sonrası gönderir | Görür, belirgin ağrıda uyarı alır |
| Seans silme | Kendi seansı | Sporcusunun seansı |

Sporcu önce kendisi üye olur, sol menüdeki **Hocanı seç** sayfasında hocasının kartından **İstek gönder** der.
Hoca **Sporcu istekleri** sayfasında isteği onaylayınca sporcu **Sporcularım** listesine girer. Hoca bir
sporcuyu seçip kartlardan bir egzersize tıklayınca kamera yerine **program paneli** açılır: günler, set ve
hedef tekrar, süre sınırı ve eşikler belirlenip **Programa ekle** denir. Program atanmış sporcu yalnızca
programdaki egzersizleri görür; hedef ve süre kilitlidir. Programı olmayan sporcu bütün egzersizleri
varsayılan ayarlarla yapabilir. Yetki kontrolleri sunucu tarafında (`veritabani.py`) yapılır; kimse bağlı
olmadığı birinin seansını göremez.

**Sporcu menüsü:**

- **Antrenman:** Bugünün planı ve egzersiz kartları; kamera ya da video buradan başlatılır.
- **Seans geçmişi:** Takvim görünümü; bir güne tıklayınca o günün seansları, PDF/CSV raporlar ve işlenmiş video.
- **Rozetler:** Seanslardan hesaplanan üç seviyeli başarımlar ve antrenman serisi (art arda antrenman günleri).
- **Haftalık lig:** Plandaki her tamamlanan set ve doğru formla yapılan set puan getirir; lig her pazartesi
  sıfırlanır. İsteyen ligde gizli kalabilir.

**Spor hocası menüsü:** **Sporcularım** (her sporcunun bu haftaki plana uyumu, son antrenmanı, formu ve
bildirimleri), **Haftalık lig**, **Sporcu istekleri**.

**Davet kodu:** `.streamlit/secrets.toml` dosyasına yazılır (git'e eklenmez):
```toml
fizyoterapist_kodu = "kodunuz"
```
Ortam değişkeni `FIZYOTERAPIST_KODU` de kullanılabilir. Kod tanımlı değilse spor hocası üyeliği kapalıdır. (Değişken adı eski "fizyoterapist" rolünden kalmadır.)

Veriler proje klasöründeki `veri/` altında tutulur (`uygulama.db` SQLite veritabanı ve
`seanslar/<no>/` klasörleri). Parolalar düz metin değil, PBKDF2 özeti olarak saklanır. `veri/`
klasörü kişisel veri içerdiği için git'e eklenmez. Başka bir konum için `EGZERSIZ_VERI`
ortam değişkenini ayarlayın.

Girişte **Beni hatırla** işaretliyse tarayıcıya 30 günlük bir oturum çerezi yazılır (sunucuda yalnızca
özeti saklanır); bu sürede sayfa yenilense de giriş açık kalır. **Çıkış yap** çerezi siler.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `egzersiz.py` | Açı hesabı, tekrar sayacı (durum makinesi), egzersiz kuralları, CLI |
| `isleme.py` | Videoyu işler; kare verisi ve tekrar bazlı özet (süre, min/maks açı, hareket aralığı) toplar |
| `goruntu.py` | Görüntü ön işleme (CLAHE, otomatik gamma) ve açı yumuşatma (One-Euro filtresi) |
| `rapor.py` | PDF seans raporu, CSV dışa aktarma, otomatik değerlendirme metni |
| `veritabani.py` | Üyelik, hoca–sporcu bağları, program, bildirimler ve seansların kalıcı kaydı (SQLite + `veri/` klasörü) |
| `plan.py` | Haftalık plan: hangi gün ne yapılacağı, ne kadarının yapıldığı, plan serisi ve lig puanı |
| `rozetler.py` | Rozetler ve antrenman serisi |
| `app.py` | Streamlit arayüzü |
| `stil.py` | Renkler, yazı tipi, üst bant, canlı takip paneli; ekip adları `EKIP` listesinden |
| `.streamlit/config.toml` | Arayüz teması |
| `baslat.sh` / `.bat` / `.command` | Tek tıkla kurulum ve demo veriyle başlatma |
| `demo_veri/` | Sunum için örnek hesaplar ve seanslar (`demo_calisma/` kopyası üzerinde çalışılır) |
| `sesler/` | Form uyarılarının sesli kayıtları |

## Desteklenen egzersizler

| Egzersiz | İzlenen açı | Varsayılan eşikler | Form kuralı |
|---|---|---|---|
| Squat | Diz (kalça-diz-ayak bileği) | < 90° / > 160° | Gövde öne fazla eğilirse uyarı |
| Biceps curl | Dirsek (omuz-dirsek-bilek) | < 50° / > 150° | Dirsek gövdeden açılırsa uyarı |
| Yana omuz kaldırma | 180 − omuz açısı | < 100° / > 150° | Kol omuz hizasını aşarsa / bükülürse uyarı |
| Şınav | Dirsek (omuz-dirsek-bilek) | < 90° / > 160° | Vücut düz çizgiden saparsa uyarı |
| Köprü (kalça kaldırma) | 180 − kalça açısı (omuz-kalça-diz) | < 20° / > 40° | Ayaklar kalçadan fazla uzaksa (diz > 120°) uyarı |

Eşikleri spor hocası program panelinden sporcu başına değiştirebilir (hareket kısıtlılığı olan sporcular için).

## Çekim önerileri

- Kişi kameraya **yandan** dönük olmalı. Sol ya da sağ yan fark etmez: sistem kameraya yakın olan yanı
  otomatik seçer (MediaPipe derinlik bilgisiyle) ve o yanın noktalarını ölçer. Ölçülen taraf rapora yazılır.
- Köprü için kişi sırtüstü yatar, dizler bükülü; kamerayı yer seviyesine yakın, yandan yerleştirin.
- Baştan ayağa kadrajda, iyi aydınlatılmış, sabit kamera.
- Rapordaki "poz tespit oranı" %80'in altındaysa sonuçlar güvenilir değildir.

> Bu sistem bir eğitim projesidir; tıbbi tanı veya tedavi kararı için kullanılmamalıdır.
