"""
Üyelik, roller ve kalıcı seans kaydı (SQLite + dosya).

İki rol vardır:
    hasta          kendi seanslarını yapar ve görür; programını ve notları değiştiremez.
    fizyoterapist  hastalarını kullanıcı adıyla listesine ekler; onlara program atar (egzersiz,
                   eşikler, hedef tekrar, süre), seanslarını görür ve seanslara not yazar.
                   Yalnızca davet koduyla açılır.

Seanslar her zaman hastanın hesabına aittir (kullanici_id = hasta); fizyoterapistin kaydettiği
seansta kaydeden_id fizyoterapisttir. Dosyalar veri/seanslar/<seans_id>/ altında:
    bilgi.json, kareler.parquet, tekrarlar.parquet, islenmis.mp4 (varsa)
Yetki kontrolleri bu modülde yapılır; arayüz kilitleri yalnızca görünümdür.
"""
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta

import pandas as pd

from isleme import SeansSonucu

VERI_KLASORU = os.environ.get("EGZERSIZ_VERI", "veri")
VERITABANI = os.path.join(VERI_KLASORU, "uygulama.db")
SEANS_KLASORU = os.path.join(VERI_KLASORU, "seanslar")
_TUR = 200_000  # PBKDF2 tur sayısı
HATIRLA_GUN = 30  # "Beni hatırla" süresi
HASTA, FIZYOTERAPIST = "hasta", "fizyoterapist"
# Fizyoterapist üyeliği için davet kodu. Uygulama .streamlit/secrets.toml'daki
# fizyoterapist_kodu ile bunu doldurur; ortam değişkeni de kullanılabilir. Boşsa üyelik kapalı.
DAVET_KODU = os.environ.get("FIZYOTERAPIST_KODU", "")

_SEMA = """
CREATE TABLE IF NOT EXISTS kullanicilar (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kullanici_adi TEXT NOT NULL UNIQUE COLLATE NOCASE,
    ad_soyad      TEXT NOT NULL,
    parola_ozeti  TEXT NOT NULL,
    tuz           TEXT NOT NULL,
    olusturma     TEXT NOT NULL,
    rol           TEXT NOT NULL DEFAULT 'hasta'
);
CREATE TABLE IF NOT EXISTS seanslar (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kullanici_id  INTEGER NOT NULL REFERENCES kullanicilar(id),
    tarih         TEXT NOT NULL,
    egzersiz      TEXT NOT NULL,
    kaynak        TEXT NOT NULL,
    kisi          TEXT NOT NULL DEFAULT '',
    notlar        TEXT NOT NULL DEFAULT '',
    toplam_tekrar INTEGER NOT NULL,
    dogru_orani   REAL NOT NULL,
    kaydeden_id   INTEGER REFERENCES kullanicilar(id)
);
CREATE INDEX IF NOT EXISTS seanslar_kullanici ON seanslar(kullanici_id);
CREATE TABLE IF NOT EXISTS oturumlar (
    belirtec_ozeti TEXT PRIMARY KEY,
    kullanici_id   INTEGER NOT NULL REFERENCES kullanicilar(id),
    son_kullanma   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hasta_baglari (
    fizyo_id INTEGER NOT NULL REFERENCES kullanicilar(id),
    hasta_id INTEGER NOT NULL REFERENCES kullanicilar(id),
    PRIMARY KEY (fizyo_id, hasta_id)
);
-- Hastanın programı: fizyoterapistin atadığı egzersizler ve her birinin ayarları
CREATE TABLE IF NOT EXISTS esikler (
    hasta_id     INTEGER NOT NULL REFERENCES kullanicilar(id),
    egzersiz     TEXT NOT NULL,
    asagi        INTEGER NOT NULL,
    yukari       INTEGER NOT NULL,
    fizyo_id     INTEGER NOT NULL REFERENCES kullanicilar(id),
    guncelleme   TEXT NOT NULL,
    hedef_tekrar INTEGER NOT NULL DEFAULT 0,
    sure_siniri  INTEGER NOT NULL DEFAULT 0,
    gunler       TEXT NOT NULL DEFAULT '0123456',  -- haftanın günleri (0 = pazartesi ... 6 = pazar)
    setler       INTEGER NOT NULL DEFAULT 1,       -- günde kaç set (her set ayrı bir seans)
    olusturma    TEXT NOT NULL DEFAULT '',         -- egzersizin programa ilk eklendiği an
    dinlenme     INTEGER NOT NULL DEFAULT 60,      -- setler arası dinlenme (sn)
    PRIMARY KEY (hasta_id, egzersiz)
);
-- Sporcunun spor hocasına bağlantı isteği: hoca onaylayınca hasta_baglari'na geçer (hasta_baglari = onaylı bağlar)
CREATE TABLE IF NOT EXISTS baglanti_istekleri (
    fizyo_id INTEGER NOT NULL REFERENCES kullanicilar(id),
    hasta_id INTEGER NOT NULL REFERENCES kullanicilar(id),
    tarih    TEXT NOT NULL,
    PRIMARY KEY (fizyo_id, hasta_id)
);
-- Programın geçmişi: her gün/set/tekrar değişikliği yeni bir sürüm; geçmiş günler o günkü sürüme göre
-- değerlendirilir. gunler = '' ise egzersiz o andan itibaren programdan çıkarılmıştır.
CREATE TABLE IF NOT EXISTS program_surumleri (
    hasta_id  INTEGER NOT NULL REFERENCES kullanicilar(id),
    egzersiz  TEXT NOT NULL,
    baslangic TEXT NOT NULL,
    gunler    TEXT NOT NULL,
    setler    INTEGER NOT NULL,
    hedef     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS surum_hasta ON program_surumleri(hasta_id);
-- Kişiye bir kez gösterilecek haberler (istek onaylandı/reddedildi, hocadan ayrıldı...): gösterilince silinir
CREATE TABLE IF NOT EXISTS bildirimler (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    alici_id INTEGER NOT NULL REFERENCES kullanicilar(id),
    metin    TEXT NOT NULL,
    tarih    TEXT NOT NULL
);
-- Hocanın örnek videoları: egzersiz başına bir video (dosya veri/ornek_videolar/ altında)
CREATE TABLE IF NOT EXISTS ornek_videolar (
    fizyo_id   INTEGER NOT NULL REFERENCES kullanicilar(id),
    egzersiz   TEXT NOT NULL,
    dosya      TEXT NOT NULL,
    guncelleme TEXT NOT NULL,
    PRIMARY KEY (fizyo_id, egzersiz)
);
"""
# Önceki sürümlerden kalan veritabanlarına sonradan eklenen sütunlar
_EK_SUTUNLAR = {"kullanicilar": [("rol", "TEXT NOT NULL DEFAULT 'hasta'"),
                                 ("lig_gorunur", "INTEGER NOT NULL DEFAULT 1"),
                                 ("pano_bakis", "TEXT NOT NULL DEFAULT ''")],  # hocanın panoya son bakışı
                "seanslar": [("kaydeden_id", "INTEGER"),
                             ("video_ozeti", "TEXT NOT NULL DEFAULT ''"),
                             ("zorlanma", "INTEGER"),               # sporcunun RPE bildirimi (1-10)
                             ("agri", "INTEGER"),                   # 0 yok, 1 hafif, 2 belirgin
                             ("sporcu_notu", "TEXT NOT NULL DEFAULT ''"),
                             ("video_paylasildi", "INTEGER NOT NULL DEFAULT 0")],  # sporcu bu seansın videosunu hocayla paylaştı mı
                "esikler": [("hedef_tekrar", "INTEGER NOT NULL DEFAULT 0"),
                            ("sure_siniri", "INTEGER NOT NULL DEFAULT 0"),
                            ("gunler", "TEXT NOT NULL DEFAULT '0123456'"),
                            ("setler", "INTEGER NOT NULL DEFAULT 1"),
                            ("olusturma", "TEXT NOT NULL DEFAULT ''"),
                            ("dinlenme", "INTEGER NOT NULL DEFAULT 60"),
                            ("talimat", "TEXT NOT NULL DEFAULT ''")]}  # hocanın egzersize kalıcı notu


def _baglan():
    os.makedirs(VERI_KLASORU, exist_ok=True)
    vt = sqlite3.connect(VERITABANI)
    vt.row_factory = sqlite3.Row
    vt.executescript(_SEMA)
    for tablo, sutunlar in _EK_SUTUNLAR.items():
        var = {s[1] for s in vt.execute(f"PRAGMA table_info({tablo})")}
        for ad, tanim in sutunlar:
            if ad not in var:
                vt.execute(f"ALTER TABLE {tablo} ADD COLUMN {ad} {tanim}")
    # Sürümü olmayan eski programlar için başlangıç sürümü (bir kez)
    vt.execute("UPDATE esikler SET olusturma = guncelleme WHERE olusturma = ''")
    vt.execute("INSERT INTO program_surumleri SELECT e.hasta_id, e.egzersiz, e.olusturma, e.gunler, e.setler, "
               "e.hedef_tekrar FROM esikler e WHERE NOT EXISTS (SELECT 1 FROM program_surumleri p "
               "WHERE p.hasta_id = e.hasta_id AND p.egzersiz = e.egzersiz)")
    vt.commit()
    return vt


def _ozet(parola, tuz):
    return hashlib.pbkdf2_hmac("sha256", parola.encode(), bytes.fromhex(tuz), _TUR).hex()


def _simdi():
    return datetime.now().isoformat(timespec="seconds")


def ad_bicimle(ad):
    """Ad soyadı her kelimenin baş harfi büyük olacak şekilde gösterir; Türkçe i/ı kuralına uyar
    ("sumeyra tosun" -> "Sumeyra Tosun", "ilker" -> "İlker", "ışık" -> "Işık")."""
    def kelime(k):
        bas = {"i": "İ", "ı": "I"}.get(k[0], k[0].upper())
        return bas + k[1:].replace("I", "ı").replace("İ", "i").lower()
    return " ".join(kelime(k) for k in ad.split())


def _kullanici(satir):
    return {"id": satir["id"], "kullanici_adi": satir["kullanici_adi"], "ad_soyad": ad_bicimle(satir["ad_soyad"]),
            "rol": satir["rol"]}


def ad_guncelle(kullanici_id, yeni_ad):
    """Kişinin ad soyadını değiştirir; biçimlenmiş yeni adı döndürür."""
    yeni_ad = " ".join(yeni_ad.split())
    if not yeni_ad:
        raise ValueError("Ad soyad boş olamaz.")
    if len(yeni_ad) > 60:
        raise ValueError("Ad soyad en fazla 60 karakter olabilir.")
    yeni_ad = ad_bicimle(yeni_ad)
    with closing(_baglan()) as vt, vt:
        vt.execute("UPDATE kullanicilar SET ad_soyad = ? WHERE id = ?", (yeni_ad, kullanici_id))
        vt.execute("UPDATE seanslar SET kisi = ? WHERE kullanici_id = ?", (yeni_ad, kullanici_id))  # raporlarda da
    return yeni_ad


def parola_degistir(kullanici_id, eski_parola, yeni_parola):
    """Eski parola doğruysa yenisini kaydeder. Güvenlik için bütün "beni hatırla" oturumları
    kapatılır (başka cihazlarda da yeniden giriş gerekir)."""
    if len(yeni_parola) < 6:
        raise ValueError("Yeni parola en az 6 karakter olmalı.")
    with closing(_baglan()) as vt, vt:
        satir = vt.execute("SELECT tuz, parola_ozeti FROM kullanicilar WHERE id = ?", (kullanici_id,)).fetchone()
        if satir is None or not hmac.compare_digest(_ozet(eski_parola, satir["tuz"]), satir["parola_ozeti"]):
            raise ValueError("Mevcut parola hatalı.")
        tuz = secrets.token_hex(16)
        vt.execute("UPDATE kullanicilar SET parola_ozeti = ?, tuz = ? WHERE id = ?",
                   (_ozet(yeni_parola, tuz), tuz, kullanici_id))
        vt.execute("DELETE FROM oturumlar WHERE kullanici_id = ?", (kullanici_id,))


# ---------------- Kullanıcılar ----------------
def kullanici_olustur(kullanici_adi, ad_soyad, parola, rol=HASTA, davet_kodu=""):
    """Yeni üye kaydeder ve kullanıcıyı döndürür. Geçersiz girdide ValueError (Türkçe mesaj)."""
    kullanici_adi, ad_soyad = kullanici_adi.strip().lower(), ad_bicimle(ad_soyad)
    if rol not in (HASTA, FIZYOTERAPIST):
        raise ValueError("Geçersiz hesap türü.")
    if rol == FIZYOTERAPIST:
        if not DAVET_KODU:
            raise ValueError("Spor hocası üyeliği bu sunucuda kapalı (davet kodu tanımlanmamış).")
        if not hmac.compare_digest(davet_kodu.strip().encode(), DAVET_KODU.encode()):
            raise ValueError("Davet kodu hatalı.")
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", kullanici_adi):
        raise ValueError("Kullanıcı adı 3-30 karakter olmalı; yalnızca küçük harf, rakam, nokta ve alt çizgi.")
    if not ad_soyad:
        raise ValueError("Ad soyad boş olamaz.")
    if len(parola) < 6:
        raise ValueError("Parola en az 6 karakter olmalı.")
    tuz = secrets.token_hex(16)
    try:
        with closing(_baglan()) as vt, vt:
            imlec = vt.execute(
                "INSERT INTO kullanicilar (kullanici_adi, ad_soyad, parola_ozeti, tuz, olusturma, rol) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (kullanici_adi, ad_soyad, _ozet(parola, tuz), tuz, _simdi(), rol))
            return {"id": imlec.lastrowid, "kullanici_adi": kullanici_adi, "ad_soyad": ad_soyad, "rol": rol}
    except sqlite3.IntegrityError:
        raise ValueError("Bu kullanıcı adı alınmış.") from None


def giris_dogrula(kullanici_adi, parola):
    """Bilgiler doğruysa kullanıcıyı, değilse None döndürür."""
    with closing(_baglan()) as vt:
        satir = vt.execute("SELECT * FROM kullanicilar WHERE kullanici_adi = ?",
                           (kullanici_adi.strip().lower(),)).fetchone()
    if satir is None:
        _ozet(parola, secrets.token_hex(16))  # olmayan kullanıcıda da aynı süre geçsin
        return None
    if not hmac.compare_digest(_ozet(parola, satir["tuz"]), satir["parola_ozeti"]):
        return None
    return _kullanici(satir)


def _rol(vt, kullanici_id):
    satir = vt.execute("SELECT rol FROM kullanicilar WHERE id = ?", (kullanici_id,)).fetchone()
    return satir["rol"] if satir else None


def _erisebilir(vt, isteyen_id, hasta_id):
    """Hastanın kendisi ya da ona bağlı fizyoterapist mi?"""
    if isteyen_id == hasta_id:
        return True
    return vt.execute("SELECT 1 FROM hasta_baglari WHERE fizyo_id = ? AND hasta_id = ?",
                      (isteyen_id, hasta_id)).fetchone() is not None


def _bagli_fizyo(vt, isteyen_id, hasta_id):
    """İsteyen, bu hastaya bağlı bir fizyoterapist mi?"""
    return isteyen_id != hasta_id and _rol(vt, isteyen_id) == FIZYOTERAPIST and _erisebilir(vt, isteyen_id, hasta_id)


# ---------------- Fizyoterapist - hasta bağları ----------------
def hoca_istegi_gonder(hasta_id, hoca_kullanici_adi):
    """Sporcu spor hocasına bağlantı isteği gönderir; hoca onaylayınca hocanın listesine girer. Hocayı döndürür.
    Her sporcunun tek spor hocası olur: hocası olan sporcu istek gönderemez. Bekleyen tek istek tutulur;
    yeni istek eskisinin yerine geçer."""
    with closing(_baglan()) as vt, vt:
        if _rol(vt, hasta_id) != HASTA:
            raise PermissionError("Yalnızca sporcular spor hocasına istek gönderebilir.")
        satir = vt.execute("SELECT * FROM kullanicilar WHERE kullanici_adi = ?",
                           (hoca_kullanici_adi.strip().lstrip("@").lower(),)).fetchone()
        if satir is None:
            raise ValueError("Bu kullanıcı adıyla bir hesap yok. Spor hocanızın kullanıcı adını kontrol edin.")
        if satir["rol"] != FIZYOTERAPIST:
            raise ValueError("Bu hesap bir spor hocası hesabı değil.")
        hocasi = vt.execute("SELECT fizyo_id FROM hasta_baglari WHERE hasta_id = ?", (hasta_id,)).fetchone()
        if hocasi and hocasi["fizyo_id"] == satir["id"]:
            raise ValueError("Zaten bu spor hocasına bağlısınız.")
        if hocasi:
            raise ValueError("Zaten bir spor hocanız var. Her sporcunun tek spor hocası olabilir.")
        vt.execute("DELETE FROM baglanti_istekleri WHERE hasta_id = ?", (hasta_id,))
        vt.execute("INSERT INTO baglanti_istekleri VALUES (?, ?, ?)", (satir["id"], hasta_id, _simdi()))
    return _kullanici(satir)


def hocalari_listele():
    """Sporcunun istek göndermek için seçebileceği bütün spor hocaları (ada göre sıralı), sporcu sayılarıyla."""
    with closing(_baglan()) as vt:
        satirlar = vt.execute("SELECT k.*, (SELECT COUNT(*) FROM hasta_baglari b WHERE b.fizyo_id = k.id) AS sporcu_sayisi "
                              "FROM kullanicilar k WHERE k.rol = ? ORDER BY k.ad_soyad", (FIZYOTERAPIST,)).fetchall()
    return [_kullanici(r) | {"sporcu_sayisi": r["sporcu_sayisi"]} for r in satirlar]


def istekleri_getir(kullanici_id):
    """Bekleyen bağlantı istekleri. Hoca için: istek gönderen sporcular; sporcu için: istek gönderdiği hoca."""
    with closing(_baglan()) as vt:
        if _rol(vt, kullanici_id) == FIZYOTERAPIST:
            satirlar = vt.execute("SELECT k.* FROM baglanti_istekleri i JOIN kullanicilar k ON k.id = i.hasta_id "
                                  "WHERE i.fizyo_id = ? ORDER BY i.tarih", (kullanici_id,)).fetchall()
        else:
            satirlar = vt.execute("SELECT k.* FROM baglanti_istekleri i JOIN kullanicilar k ON k.id = i.fizyo_id "
                                  "WHERE i.hasta_id = ? ORDER BY i.tarih", (kullanici_id,)).fetchall()
    return [_kullanici(r) for r in satirlar]


def istek_yanitla(fizyo_id, hasta_id, onay):
    """Spor hocası sporcunun isteğini onaylar ya da reddeder. Onayda sporcunun bekleyen istekleri düşer."""
    with closing(_baglan()) as vt, vt:
        if _rol(vt, fizyo_id) != FIZYOTERAPIST:
            raise PermissionError("İstekleri yalnızca spor hocası yanıtlayabilir.")
        if not vt.execute("SELECT 1 FROM baglanti_istekleri WHERE fizyo_id = ? AND hasta_id = ?",
                          (fizyo_id, hasta_id)).fetchone():
            raise ValueError("Bu istek artık geçerli değil.")
        if onay:
            if vt.execute("SELECT 1 FROM hasta_baglari WHERE hasta_id = ?", (hasta_id,)).fetchone():
                vt.execute("DELETE FROM baglanti_istekleri WHERE hasta_id = ?", (hasta_id,))
                raise ValueError("Bu sporcunun artık başka bir spor hocası var.")
            vt.execute("INSERT INTO hasta_baglari VALUES (?, ?)", (fizyo_id, hasta_id))
            vt.execute("DELETE FROM baglanti_istekleri WHERE hasta_id = ?", (hasta_id,))
            _bildir(vt, hasta_id, f"{_ad(vt, fizyo_id)} isteğinizi onayladı; artık spor hocanız.")
        else:
            vt.execute("DELETE FROM baglanti_istekleri WHERE fizyo_id = ? AND hasta_id = ?", (fizyo_id, hasta_id))
            _bildir(vt, hasta_id, f"{_ad(vt, fizyo_id)} isteğinizi kabul etmedi. Başka bir hoca seçebilirsiniz.")


def istek_iptal(hasta_id):
    """Sporcu bekleyen isteğini geri çeker."""
    with closing(_baglan()) as vt, vt:
        vt.execute("DELETE FROM baglanti_istekleri WHERE hasta_id = ?", (hasta_id,))


def _bagi_kopar(vt, fizyo_id, hasta_id):
    """Bağı kaldırır ve sporcunun programını kapatır (değiştirebilecek hoca kalmadığı için kilitli program
    bırakılmaz). Seanslar ve geçmiş plan sürümleri sporcunun hesabında kalır; takvimdeki geçmiş korunur.
    Bağ yoksa False."""
    if not vt.execute("SELECT 1 FROM hasta_baglari WHERE fizyo_id = ? AND hasta_id = ?",
                      (fizyo_id, hasta_id)).fetchone():
        return False
    vt.execute("DELETE FROM hasta_baglari WHERE fizyo_id = ? AND hasta_id = ?", (fizyo_id, hasta_id))
    for r in vt.execute("SELECT egzersiz FROM esikler WHERE hasta_id = ?", (hasta_id,)).fetchall():
        _surum_ekle(vt, hasta_id, r["egzersiz"], "", 0, 0)
    vt.execute("DELETE FROM esikler WHERE hasta_id = ?", (hasta_id,))
    return True


def hasta_cikar(fizyo_id, hasta_id):
    """Hoca sporcuyu listesinden çıkarır; sporcuya haber gider."""
    with closing(_baglan()) as vt, vt:
        if _bagi_kopar(vt, fizyo_id, hasta_id):
            _bildir(vt, hasta_id, f"{_ad(vt, fizyo_id)} sizi sporcu listesinden çıkardı. Yeni bir hoca seçebilirsiniz.")


def hocadan_ayril(hasta_id):
    """Sporcu spor hocasından ayrılır (program kapanır, seanslar kalır); hocaya haber gider."""
    with closing(_baglan()) as vt, vt:
        satir = vt.execute("SELECT fizyo_id FROM hasta_baglari WHERE hasta_id = ?", (hasta_id,)).fetchone()
        if satir and _bagi_kopar(vt, satir["fizyo_id"], hasta_id):
            _bildir(vt, satir["fizyo_id"], f"{_ad(vt, hasta_id)} sporcu listenizden ayrıldı.")


def _ad(vt, kullanici_id):
    satir = vt.execute("SELECT ad_soyad FROM kullanicilar WHERE id = ?", (kullanici_id,)).fetchone()
    return ad_bicimle(satir["ad_soyad"]) if satir else "Bir kullanıcı"


def _bildir(vt, alici_id, metin):
    vt.execute("INSERT INTO bildirimler (alici_id, metin, tarih) VALUES (?, ?, ?)", (alici_id, metin, _simdi()))


def bildirimleri_al(kullanici_id):
    """Kişinin bekleyen haberlerini (eskiden yeniye) döndürür ve siler: her haber bir kez gösterilir."""
    with closing(_baglan()) as vt, vt:
        satirlar = vt.execute("SELECT id, metin FROM bildirimler WHERE alici_id = ? ORDER BY id",
                              (kullanici_id,)).fetchall()
        if satirlar:
            vt.execute(f"DELETE FROM bildirimler WHERE id IN ({','.join('?' * len(satirlar))})",
                       [r["id"] for r in satirlar])
    return [r["metin"] for r in satirlar]


def hastalari_getir(fizyo_id):
    with closing(_baglan()) as vt:
        satirlar = vt.execute(
            "SELECT k.* FROM hasta_baglari b JOIN kullanicilar k ON k.id = b.hasta_id "
            "WHERE b.fizyo_id = ? ORDER BY k.ad_soyad COLLATE NOCASE", (fizyo_id,)).fetchall()
    return [_kullanici(s) for s in satirlar]


def fizyoterapistleri_getir(hasta_id):
    with closing(_baglan()) as vt:
        satirlar = vt.execute(
            "SELECT k.* FROM hasta_baglari b JOIN kullanicilar k ON k.id = b.fizyo_id "
            "WHERE b.hasta_id = ? ORDER BY k.ad_soyad COLLATE NOCASE", (hasta_id,)).fetchall()
    return [_kullanici(s) for s in satirlar]


# ---------------- Hastanın programı (atanan egzersizler ve ayarları) ----------------
def program_getir(isteyen_id, hasta_id):
    """{egzersiz: {"asagi", "yukari", "hedef", "sure", "gunler", "set", "baslangic"}}; atanmamış egzersizler
    listede yoktur. hedef (set başına tekrar) / sure 0 ise sınır yoktur. gunler: [0..6] (0 = pazartesi);
    baslangic: programa eklendiği gün (date)."""
    with closing(_baglan()) as vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            return {}
        satirlar = vt.execute("SELECT * FROM esikler WHERE hasta_id = ? ORDER BY rowid", (hasta_id,)).fetchall()
    return {s["egzersiz"]: {"asagi": s["asagi"], "yukari": s["yukari"],
                            "hedef": s["hedef_tekrar"], "sure": s["sure_siniri"],
                            "gunler": sorted(int(g) for g in s["gunler"]), "set": s["setler"],
                            "dinlenme": s["dinlenme"], "talimat": s["talimat"],
                            "baslangic": datetime.fromisoformat(s["olusturma"] or s["guncelleme"]).date()}
            for s in satirlar}


def program_kaydet(fizyo_id, hasta_id, egzersiz, asagi, yukari, hedef=0, sure=0, gunler=range(7), setler=1,
                   dinlenme=60, talimat=None):
    """Egzersizi hastanın programına ekler ya da ayarlarını günceller.
    gunler: haftanın hangi günleri (0 = pazartesi); setler: o günlerde kaç set (her set bir seans).
    talimat: sporcunun her antrenmanda göreceği hoca notu; None ise mevcut not korunur."""
    if talimat is not None and len(talimat) > 500:
        raise ValueError("Talimat en fazla 500 karakter olabilir.")
    if not 0 < asagi < yukari <= 180:
        raise ValueError("Aşağı eşiği, yukarı eşiğinden küçük olmalı.")
    if not (0 <= hedef <= 500 and 0 <= sure <= 3600):
        raise ValueError("Hedef tekrar ya da süre sınırı geçersiz.")
    gunler = sorted({int(g) for g in gunler})
    if not gunler or not all(0 <= g <= 6 for g in gunler):
        raise ValueError("En az bir gün seçin.")
    if not 1 <= int(setler) <= 10:
        raise ValueError("Set sayısı 1 ile 10 arasında olmalı.")
    if not 10 <= int(dinlenme) <= 600:
        raise ValueError("Dinlenme süresi 10 ile 600 saniye arasında olmalı.")
    with closing(_baglan()) as vt, vt:
        if not _bagli_fizyo(vt, fizyo_id, hasta_id):
            raise PermissionError("Programı yalnızca sporcunun spor hocası değiştirebilir.")
        vt.execute(
            "INSERT INTO esikler (hasta_id, egzersiz, asagi, yukari, fizyo_id, guncelleme, hedef_tekrar, sure_siniri, "
            "gunler, setler, olusturma, dinlenme) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (hasta_id, egzersiz) DO UPDATE SET "
            "asagi = excluded.asagi, yukari = excluded.yukari, fizyo_id = excluded.fizyo_id, "
            "guncelleme = excluded.guncelleme, hedef_tekrar = excluded.hedef_tekrar, sure_siniri = excluded.sure_siniri, "
            "gunler = excluded.gunler, setler = excluded.setler, dinlenme = excluded.dinlenme",  # olusturma kalır
            (hasta_id, egzersiz, int(asagi), int(yukari), fizyo_id, _simdi(), int(hedef), int(sure),
             "".join(str(g) for g in gunler), int(setler), _simdi(), int(dinlenme)))
        if talimat is not None:
            vt.execute("UPDATE esikler SET talimat = ? WHERE hasta_id = ? AND egzersiz = ?",
                       (talimat.strip(), hasta_id, egzersiz))
        _surum_ekle(vt, hasta_id, egzersiz, "".join(str(g) for g in gunler), int(setler), int(hedef))


def program_kopyala(fizyo_id, kaynak_id, hedef_id):
    """Kaynak sporcunun programını hedef sporcuya kopyalar; hedefin programı bununla değiştirilir
    (kaynakta olmayan egzersizler hedeften çıkarılır). Kopyalanan egzersiz sayısını döndürür."""
    if kaynak_id == hedef_id:
        raise ValueError("Aynı sporcuya kopyalanamaz.")
    with closing(_baglan()) as vt:
        if not (_bagli_fizyo(vt, fizyo_id, kaynak_id) and _bagli_fizyo(vt, fizyo_id, hedef_id)):
            raise PermissionError("İki sporcu da sizin listenizde olmalı.")
    kaynak, hedef = program_getir(fizyo_id, kaynak_id), program_getir(fizyo_id, hedef_id)
    for egz in hedef:
        if egz not in kaynak:
            programdan_cikar(fizyo_id, hedef_id, egz)
    for egz, p in kaynak.items():
        program_kaydet(fizyo_id, hedef_id, egz, p["asagi"], p["yukari"], p["hedef"], p["sure"], p["gunler"],
                       p["set"], p["dinlenme"], p["talimat"])
    return len(kaynak)


def pano_bakisi(fizyo_id, yeni=False):
    """Hocanın Sporcularım panosuna son bakış zamanı (ISO; hiç bakmadıysa ''). yeni=True: şimdiye ayarlar
    ve ÖNCEKİ değeri döndürür (bu ziyarette "yeni" etiketleri o zamana göre gösterilir)."""
    with closing(_baglan()) as vt, vt:
        satir = vt.execute("SELECT pano_bakis FROM kullanicilar WHERE id = ?", (fizyo_id,)).fetchone()
        onceki = satir["pano_bakis"] if satir else ""
        if yeni:
            vt.execute("UPDATE kullanicilar SET pano_bakis = ? WHERE id = ?", (_simdi(), fizyo_id))
    return onceki


def programdan_cikar(fizyo_id, hasta_id, egzersiz):
    with closing(_baglan()) as vt, vt:
        if not _bagli_fizyo(vt, fizyo_id, hasta_id):
            raise PermissionError("Programı yalnızca sporcunun spor hocası değiştirebilir.")
        vt.execute("DELETE FROM esikler WHERE hasta_id = ? AND egzersiz = ?", (hasta_id, egzersiz))
        _surum_ekle(vt, hasta_id, egzersiz, "", 0, 0)  # bu andan sonra planda yok


def _surum_ekle(vt, hasta_id, egzersiz, gunler, setler, hedef):
    """Plan değiştiyse yeni sürüm yazar (eşik/süre değişikliği planı etkilemez, sürüm açmaz)."""
    son = vt.execute("SELECT gunler, setler, hedef FROM program_surumleri WHERE hasta_id = ? AND egzersiz = ? "
                     "ORDER BY baslangic DESC, rowid DESC LIMIT 1", (hasta_id, egzersiz)).fetchone()
    if son is None or (son["gunler"], son["setler"], son["hedef"]) != (gunler, setler, hedef):
        vt.execute("INSERT INTO program_surumleri VALUES (?, ?, ?, ?, ?, ?)",
                   (hasta_id, egzersiz, _simdi(), gunler, setler, hedef))


def _surumler(vt, hasta_id):
    satirlar = vt.execute("SELECT * FROM program_surumleri WHERE hasta_id = ? ORDER BY baslangic, rowid",
                          (hasta_id,)).fetchall()
    sonuc = {}
    for r in satirlar:
        sonuc.setdefault(r["egzersiz"], []).append(
            {"baslangic": datetime.fromisoformat(r["baslangic"]), "gunler": [int(g) for g in r["gunler"]],
             "set": r["setler"], "hedef": r["hedef"]})
    return sonuc


def program_surumleri(isteyen_id, hasta_id):
    """{egzersiz: [{"baslangic" (datetime), "gunler", "set", "hedef"}, ...]} eskiden yeniye; plan.py kullanır."""
    with closing(_baglan()) as vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            return {}
        return _surumler(vt, hasta_id)


# ---------------- Profil fotoğrafı ----------------
PROFIL_KLASORU = os.path.join(VERI_KLASORU, "profil")
EN_BUYUK_FOTO = 8 * 1024 * 1024  # yüklenebilecek en büyük dosya (bayt)


def _foto_yollari(kullanici_id):
    """(büyük 512 px, küçük 128 px) JPEG yolları."""
    taban = os.path.join(PROFIL_KLASORU, str(int(kullanici_id)))
    return taban + ".jpg", taban + "_k.jpg"


def profil_foto_kaydet(kullanici_id, veri):
    """Yüklenen resmi doğrular, ortadan kare kırpar ve iki boyutta JPEG olarak kaydeder.
    Resim değilse ya da çok büyükse ValueError."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if len(veri) > EN_BUYUK_FOTO:
        raise ValueError("Fotoğraf en fazla 8 MB olabilir.")
    try:
        resim = Image.open(io.BytesIO(veri))
        resim.load()
    except (UnidentifiedImageError, OSError):
        raise ValueError("Bu dosya bir fotoğraf olarak açılamadı. JPG ya da PNG yükleyin.") from None
    resim = ImageOps.exif_transpose(resim).convert("RGB")  # telefon fotoğrafı yan dönmesin
    os.makedirs(PROFIL_KLASORU, exist_ok=True)
    for yol, boyut in zip(_foto_yollari(kullanici_id), (512, 128)):
        ImageOps.fit(resim, (boyut, boyut), Image.LANCZOS).save(yol, "JPEG", quality=88)


def profil_foto_yolu(kullanici_id, kucuk=False):
    yol = _foto_yollari(kullanici_id)[1 if kucuk else 0]
    return yol if os.path.exists(yol) else None


def profil_foto_sil(kullanici_id):
    for yol in _foto_yollari(kullanici_id):
        try:
            os.remove(yol)
        except OSError:
            pass


# ---------------- Haftalık lig ----------------
def hafta_baslangici(bugun=None):
    """Bu haftanın pazartesisi (lig her pazartesi 00:00'da sıfırlanır)."""
    bugun = bugun or datetime.now().date()
    return bugun - timedelta(days=bugun.weekday())


def sporcu_ozetleri(fizyo_id, gun_sayisi=14):
    """Hocanın panosu için her sporcunun son gun_sayisi gündeki seansları ve plan sürümleri:
    [{"sporcu": kullanıcı, "seanslar": [kayıt...], "son_seans": kayıt ya da None, "surumler"}]"""
    baslangic = (datetime.now() - timedelta(days=gun_sayisi)).isoformat()
    with closing(_baglan()) as vt:
        if _rol(vt, fizyo_id) != FIZYOTERAPIST:
            return []
        sporcular = vt.execute("SELECT k.* FROM hasta_baglari b JOIN kullanicilar k ON k.id = b.hasta_id "
                               "WHERE b.fizyo_id = ? ORDER BY k.ad_soyad COLLATE NOCASE", (fizyo_id,)).fetchall()
        sonuc = []
        for k in sporcular:
            seanslar = vt.execute("SELECT * FROM seanslar WHERE kullanici_id = ? AND tarih >= ? ORDER BY tarih",
                                  (k["id"], baslangic)).fetchall()
            son = vt.execute("SELECT * FROM seanslar WHERE kullanici_id = ? ORDER BY tarih DESC LIMIT 1",
                             (k["id"],)).fetchone()
            sonuc.append({"sporcu": _kullanici(k), "seanslar": [_kayit(r) for r in seanslar],
                          "son_seans": _kayit(son) if son else None, "surumler": _surumler(vt, k["id"])})
    return sonuc


def lig_gorunurluk(kullanici_id, gorunur=None):
    """Sporcunun ligde görünüp görünmediği; gorunur verilirse ayarlar. Gizli sporcu kimsenin liginde çıkmaz."""
    with closing(_baglan()) as vt, vt:
        if gorunur is not None:
            vt.execute("UPDATE kullanicilar SET lig_gorunur = ? WHERE id = ?", (int(bool(gorunur)), kullanici_id))
        return bool(vt.execute("SELECT lig_gorunur FROM kullanicilar WHERE id = ?", (kullanici_id,)).fetchone()[0])


def seans_video_paylasimi(sahip_id, seans_id, paylas=None):
    """Seansın videosu hocayla paylaşılıyor mu (varsayılan: hayır). paylas verilirse ayarlanır;
    bunu yalnızca seansın sahibi olan sporcu yapabilir."""
    with closing(_baglan()) as vt, vt:
        satir = vt.execute("SELECT kullanici_id, video_paylasildi FROM seanslar WHERE id = ?", (seans_id,)).fetchone()
        if satir is None or satir["kullanici_id"] != sahip_id:
            if paylas is not None:
                raise PermissionError("Videonun paylaşımını yalnızca sporcu değiştirebilir.")
            return False
        if paylas is not None:
            vt.execute("UPDATE seanslar SET video_paylasildi = ? WHERE id = ?", (int(bool(paylas)), seans_id))
            return bool(paylas)
        return bool(satir["video_paylasildi"])


def lig_verisi(isteyen_id, bugun=None):
    """İsteyenin ligindeki sporcular ve puan hesabı için bu haftaki seansları ile plan sürümleri.
    Hoca için kendi sporcuları; sporcu için hocalarının bütün sporcuları. Ligde gizli olanlar çıkarılır.
    Dönüş: [{"id", "ad_soyad", "seanslar": [{"saat", "egzersiz", "toplam_tekrar", "dogru_orani"}], "surumler"}]"""
    baslangic = hafta_baslangici(bugun).isoformat()
    with closing(_baglan()) as vt:
        if _rol(vt, isteyen_id) == FIZYOTERAPIST:
            uyeler = vt.execute("SELECT hasta_id FROM hasta_baglari WHERE fizyo_id = ?", (isteyen_id,)).fetchall()
        else:
            uyeler = vt.execute(
                "SELECT DISTINCT hasta_id FROM hasta_baglari WHERE fizyo_id IN "
                "(SELECT fizyo_id FROM hasta_baglari WHERE hasta_id = ?)", (isteyen_id,)).fetchall()
        idler = [u["hasta_id"] for u in uyeler]
        if not idler:
            return []
        yer = ",".join("?" * len(idler))
        kisiler = vt.execute(f"SELECT id, ad_soyad FROM kullanicilar WHERE id IN ({yer}) AND lig_gorunur = 1",
                             idler).fetchall()
        sonuc = []
        for k in kisiler:
            seanslar = vt.execute("SELECT * FROM seanslar WHERE kullanici_id = ? AND tarih >= ?",
                                  (k["id"], baslangic)).fetchall()
            sonuc.append({"id": k["id"], "ad_soyad": ad_bicimle(k["ad_soyad"]),
                          "seanslar": [_kayit(r) for r in seanslar], "surumler": _surumler(vt, k["id"])})
    return sonuc


# ---------------- Hocanın örnek videoları ----------------
ORNEK_KLASORU = os.path.join(VERI_KLASORU, "ornek_videolar")
_VIDEO_UZANTILARI = {".mp4", ".webm", ".mov"}


def ornek_video_kaydet(fizyo_id, egzersiz, dosya_adi, veri):
    """Hocanın bu egzersiz için örnek videosunu kaydeder (öncekinin yerine geçer)."""
    uzanti = os.path.splitext(dosya_adi)[1].lower()
    if uzanti not in _VIDEO_UZANTILARI:
        raise ValueError("Yalnızca mp4, webm ya da mov videosu yüklenebilir.")
    if not re.fullmatch(r"[a-z_]+", egzersiz):
        raise ValueError("Geçersiz egzersiz.")
    with closing(_baglan()) as vt, vt:
        if _rol(vt, fizyo_id) != FIZYOTERAPIST:
            raise PermissionError("Örnek videoyu yalnızca spor hocası yükleyebilir.")
        eski = vt.execute("SELECT dosya FROM ornek_videolar WHERE fizyo_id = ? AND egzersiz = ?",
                          (fizyo_id, egzersiz)).fetchone()
        dosya = f"{int(fizyo_id)}_{egzersiz}{uzanti}"
        os.makedirs(ORNEK_KLASORU, exist_ok=True)
        with open(os.path.join(ORNEK_KLASORU, dosya), "wb") as f:
            f.write(veri)
        if eski and eski["dosya"] != dosya:  # farklı uzantılı eski video kalmasın
            _dosya_sil(eski["dosya"])
        vt.execute("INSERT OR REPLACE INTO ornek_videolar VALUES (?, ?, ?, ?)",
                   (fizyo_id, egzersiz, dosya, _simdi()))


def _dosya_sil(dosya):
    try:
        os.remove(os.path.join(ORNEK_KLASORU, dosya))
    except OSError:
        pass


def ornek_video_sil(fizyo_id, egzersiz):
    with closing(_baglan()) as vt, vt:
        satir = vt.execute("SELECT dosya FROM ornek_videolar WHERE fizyo_id = ? AND egzersiz = ?",
                           (fizyo_id, egzersiz)).fetchone()
        vt.execute("DELETE FROM ornek_videolar WHERE fizyo_id = ? AND egzersiz = ?", (fizyo_id, egzersiz))
    if satir:
        _dosya_sil(satir["dosya"])


def _ornek(satir):
    yol = os.path.join(ORNEK_KLASORU, satir["dosya"])
    return {"yol": yol, "guncelleme": satir["guncelleme"]} if os.path.exists(yol) else None


def ornek_video_getir(fizyo_id, egzersiz):
    """Hocanın kendi örnek videosu (program panelinde göstermek için) ya da None."""
    with closing(_baglan()) as vt:
        satir = vt.execute("SELECT * FROM ornek_videolar WHERE fizyo_id = ? AND egzersiz = ?",
                           (fizyo_id, egzersiz)).fetchone()
    return _ornek(satir) if satir else None


def ornek_videolari_getir(isteyen_id, hasta_id, egzersiz):
    """Sporcunun bağlı olduğu hocaların bu egzersiz için örnek videoları:
    [{"yol", "guncelleme", "hoca"}, ...] (yetki yoksa boş liste)."""
    with closing(_baglan()) as vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            return []
        satirlar = vt.execute(
            "SELECT o.*, k.ad_soyad FROM ornek_videolar o JOIN kullanicilar k ON k.id = o.fizyo_id "
            "JOIN hasta_baglari b ON b.fizyo_id = o.fizyo_id "
            "WHERE b.hasta_id = ? AND o.egzersiz = ? ORDER BY o.guncelleme DESC", (hasta_id, egzersiz)).fetchall()
    sonuc = []
    for s in satirlar:
        ornek = _ornek(s)
        if ornek:
            sonuc.append({**ornek, "hoca": ad_bicimle(s["ad_soyad"])})
    return sonuc


# ---------------- "Beni hatırla" oturumları ----------------
# Tarayıcı çerezinde rastgele bir belirteç durur; veritabanında yalnızca SHA-256 özeti saklanır,
# böylece veritabanı ele geçse bile çerez üretilemez.
def _belirtec_ozeti(belirtec):
    return hashlib.sha256(belirtec.encode()).hexdigest()


def oturum_belirteci_olustur(kullanici_id):
    """Yeni hatırlama belirteci üretir; çereze yazılacak düz değeri döndürür."""
    belirtec = secrets.token_hex(32)
    son = (datetime.now() + timedelta(days=HATIRLA_GUN)).isoformat(timespec="seconds")
    with closing(_baglan()) as vt, vt:
        vt.execute("INSERT INTO oturumlar VALUES (?, ?, ?)", (_belirtec_ozeti(belirtec), kullanici_id, son))
    return belirtec


def belirtecle_giris(belirtec):
    """Geçerli belirteç ise kullanıcıyı, değilse None döndürür. Süresi dolanlar temizlenir."""
    if not isinstance(belirtec, str) or not re.fullmatch(r"[0-9a-f]{64}", belirtec):
        return None
    with closing(_baglan()) as vt, vt:
        vt.execute("DELETE FROM oturumlar WHERE son_kullanma < ?", (_simdi(),))
        satir = vt.execute(
            "SELECT k.* FROM oturumlar o JOIN kullanicilar k ON k.id = o.kullanici_id "
            "WHERE o.belirtec_ozeti = ?", (_belirtec_ozeti(belirtec),)).fetchone()
    return _kullanici(satir) if satir else None


def oturum_belirteci_sil(belirtec):
    if belirtec:
        with closing(_baglan()) as vt, vt:
            vt.execute("DELETE FROM oturumlar WHERE belirtec_ozeti = ?", (_belirtec_ozeti(belirtec),))


# ---------------- Seanslar ----------------
def _klasor(seans_id):
    return os.path.join(SEANS_KLASORU, str(int(seans_id)))


def _kayit(satir):
    """Veritabanı satırını arayüzün kullandığı seans sözlüğüne çevirir (sonuç gerektiğinde yüklenir)."""
    return {"no": satir["id"], "sonuc": None, "egzersiz": satir["egzersiz"], "kaynak": satir["kaynak"],
            "saat": datetime.fromisoformat(satir["tarih"]).strftime("%d.%m.%Y %H:%M"),
            "kisi": ad_bicimle(satir["kisi"]), "not": satir["notlar"],
            "zorlanma": satir["zorlanma"], "agri": satir["agri"], "sporcu_notu": satir["sporcu_notu"],
            "toplam_tekrar": satir["toplam_tekrar"], "dogru_orani": satir["dogru_orani"]}


def _seans_sahibi(vt, seans_id):
    satir = vt.execute("SELECT kullanici_id FROM seanslar WHERE id = ?", (seans_id,)).fetchone()
    return satir["kullanici_id"] if satir else None


def video_daha_once_yuklendi(hasta_id, video_ozeti):
    """Bu video (SHA-256 özeti) bu kişinin hesabına daha önce kaydedildi mi? Aynı videoyu yeniden
    yükleyerek set, puan ya da rozet toplanmasın diye."""
    if not video_ozeti:
        return False
    with closing(_baglan()) as vt:
        return vt.execute("SELECT 1 FROM seanslar WHERE kullanici_id = ? AND video_ozeti = ?",
                          (hasta_id, video_ozeti)).fetchone() is not None


def seans_kaydet(isteyen_id, hasta_id, sonuc, kaynak, video_ozeti="", tarih=None):
    """Biten seansı hastanın hesabına (diske ve veritabanına) yazar; arayüz kaydını döndürür.
    İşlenmiş video geçici klasörden seans klasörüne kopyalanır ve sonuc.islenmis_video güncellenir."""
    with closing(_baglan()) as vt, vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            raise PermissionError("Bu sporcu adına seans kaydetme yetkiniz yok.")
        if video_ozeti and vt.execute("SELECT 1 FROM seanslar WHERE kullanici_id = ? AND video_ozeti = ?",
                                      (hasta_id, video_ozeti)).fetchone():
            raise ValueError("Bu video daha önce yüklenmiş; aynı video ikinci kez kaydedilmez.")
        kisi = ad_bicimle(vt.execute("SELECT ad_soyad FROM kullanicilar WHERE id = ?",
                                     (hasta_id,)).fetchone()["ad_soyad"])
        imlec = vt.execute(
            "INSERT INTO seanslar (kullanici_id, tarih, egzersiz, kaynak, kisi, toplam_tekrar, dogru_orani, "
            "kaydeden_id, video_ozeti) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (hasta_id, (tarih or datetime.now()).isoformat(timespec="seconds"), sonuc.egzersiz, kaynak, kisi,
             sonuc.toplam_tekrar, float(sonuc.dogru_orani), isteyen_id, video_ozeti))
        seans_id = imlec.lastrowid
        klasor = _klasor(seans_id)
        try:
            os.makedirs(klasor, exist_ok=True)
            sonuc.kareler.to_parquet(os.path.join(klasor, "kareler.parquet"), index=False)
            sonuc.tekrarlar.to_parquet(os.path.join(klasor, "tekrarlar.parquet"), index=False)
            if sonuc.islenmis_video and os.path.exists(sonuc.islenmis_video):
                hedef = os.path.join(klasor, "islenmis.mp4")
                shutil.copyfile(sonuc.islenmis_video, hedef)
                sonuc.islenmis_video = hedef
            bilgi = {"egzersiz": sonuc.egzersiz, "asagi_esik": sonuc.asagi_esik,
                     "yukari_esik": sonuc.yukari_esik, "fps": sonuc.fps, "toplam_kare": sonuc.toplam_kare,
                     "poz_bulunan_kare": sonuc.poz_bulunan_kare, "sag_yan_kare": sonuc.sag_yan_kare,
                     "gorunmez_kare": sonuc.gorunmez_kare, "iyilestirilen_kare": sonuc.iyilestirilen_kare,
                     "ayarlar": sonuc.ayarlar,
                     "uyari_sayilari": dict(sonuc.uyari_sayilari)}
            with open(os.path.join(klasor, "bilgi.json"), "w", encoding="utf-8") as f:
                json.dump(bilgi, f, ensure_ascii=False, indent=1)
        except Exception:
            shutil.rmtree(klasor, ignore_errors=True)
            raise  # veritabanı satırı da geri alınır
        satir = vt.execute("SELECT * FROM seanslar WHERE id = ?", (seans_id,)).fetchone()
    kayit = _kayit(satir)
    kayit["sonuc"] = sonuc
    return kayit


def seanslari_getir(isteyen_id, hasta_id):
    """Hastanın tüm seansları, eskiden yeniye (yetki yoksa boş liste)."""
    with closing(_baglan()) as vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            return []
        satirlar = vt.execute("SELECT * FROM seanslar WHERE kullanici_id = ? ORDER BY id",
                              (hasta_id,)).fetchall()
    return [_kayit(s) for s in satirlar]


def sonuc_yukle(isteyen_id, seans_id):
    """Diskteki seansı SeansSonucu olarak geri kurar."""
    with closing(_baglan()) as vt:
        sahip = _seans_sahibi(vt, seans_id)
        if sahip is None or not _erisebilir(vt, isteyen_id, sahip):
            raise PermissionError("Bu seansı görme yetkiniz yok.")
        # Hocaya video yalnızca sporcu bu seans için paylaşmışsa verilir; kısıtlama burada, dosya yolu verilmeden
        paylasildi = isteyen_id == sahip or bool(
            vt.execute("SELECT video_paylasildi FROM seanslar WHERE id = ?", (seans_id,)).fetchone()[0])
    klasor = _klasor(seans_id)
    with open(os.path.join(klasor, "bilgi.json"), encoding="utf-8") as f:
        bilgi = json.load(f)
    video = os.path.join(klasor, "islenmis.mp4")
    bilgi["uyari_sayilari"] = Counter(bilgi["uyari_sayilari"])
    return SeansSonucu(**bilgi,
                       kareler=pd.read_parquet(os.path.join(klasor, "kareler.parquet")),
                       tekrarlar=pd.read_parquet(os.path.join(klasor, "tekrarlar.parquet")),
                       islenmis_video=video if paylasildi and os.path.exists(video) else None)


def geri_bildirim_kaydet(hasta_id, seans_id, zorlanma, agri, not_metni=""):
    """Sporcu seansın ardından zorlanmasını (1-10; 0 = belirtmedi) ve ağrısını (0 yok, 1 hafif, 2 belirgin) bildirir."""
    if not 0 <= int(zorlanma) <= 10 or int(agri) not in (0, 1, 2):  # zorlanma 0 = belirtilmedi
        raise ValueError("Geçersiz geri bildirim.")
    with closing(_baglan()) as vt, vt:
        if _seans_sahibi(vt, seans_id) != hasta_id:
            raise PermissionError("Yalnızca seansın sahibi geri bildirim verebilir.")
        vt.execute("UPDATE seanslar SET zorlanma = ?, agri = ?, sporcu_notu = ? WHERE id = ?",
                   (int(zorlanma), int(agri), not_metni.strip()[:500], seans_id))


def seans_notu_kaydet(fizyo_id, seans_id, notlar):
    """Seans notunu yalnızca sporcunun spor hocası yazabilir."""
    with closing(_baglan()) as vt, vt:
        sahip = _seans_sahibi(vt, seans_id)
        if sahip is None or not _bagli_fizyo(vt, fizyo_id, sahip):
            raise PermissionError("Seans notunu yalnızca sporcunun spor hocası yazabilir.")
        vt.execute("UPDATE seanslar SET notlar = ? WHERE id = ?", (notlar.strip(), seans_id))


def seans_silebilir_mi(isteyen_id, sahip_id):
    """Hocası olan sporcu kendi seansını silemez (kayıtlar güzelleştirilmesin); silme hocadadır.
    Hocası olmayan sporcu kendi seansını silebilir."""
    with closing(_baglan()) as vt:
        return _silebilir(vt, isteyen_id, sahip_id)


def _silebilir(vt, isteyen_id, sahip_id):
    if isteyen_id == sahip_id:
        return vt.execute("SELECT 1 FROM hasta_baglari WHERE hasta_id = ?", (sahip_id,)).fetchone() is None
    return _bagli_fizyo(vt, isteyen_id, sahip_id)


def seans_sil(isteyen_id, seans_id):
    """Hocası olmayan sporcu kendi seansını, hoca ise sporcusunun seansını silebilir."""
    with closing(_baglan()) as vt, vt:
        sahip = _seans_sahibi(vt, seans_id)
        if sahip is None or not _silebilir(vt, isteyen_id, sahip):
            raise PermissionError("Bu seansı silme yetkiniz yok. Seanslarınızı yalnızca spor hocanız silebilir.")
        vt.execute("DELETE FROM seanslar WHERE id = ?", (seans_id,))
    shutil.rmtree(_klasor(seans_id), ignore_errors=True)
