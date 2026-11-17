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
    PRIMARY KEY (hasta_id, egzersiz)
);
"""
# Önceki sürümlerden kalan veritabanlarına sonradan eklenen sütunlar
_EK_SUTUNLAR = {"kullanicilar": [("rol", "TEXT NOT NULL DEFAULT 'hasta'")],
                "seanslar": [("kaydeden_id", "INTEGER")],
                "esikler": [("hedef_tekrar", "INTEGER NOT NULL DEFAULT 0"),
                            ("sure_siniri", "INTEGER NOT NULL DEFAULT 0")]}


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
    return vt


def _ozet(parola, tuz):
    return hashlib.pbkdf2_hmac("sha256", parola.encode(), bytes.fromhex(tuz), _TUR).hex()


def _simdi():
    return datetime.now().isoformat(timespec="seconds")


def _kullanici(satir):
    return {"id": satir["id"], "kullanici_adi": satir["kullanici_adi"], "ad_soyad": satir["ad_soyad"],
            "rol": satir["rol"]}


# ---------------- Kullanıcılar ----------------
def kullanici_olustur(kullanici_adi, ad_soyad, parola, rol=HASTA, davet_kodu=""):
    """Yeni üye kaydeder ve kullanıcıyı döndürür. Geçersiz girdide ValueError (Türkçe mesaj)."""
    kullanici_adi, ad_soyad = kullanici_adi.strip().lower(), " ".join(ad_soyad.split())
    if rol not in (HASTA, FIZYOTERAPIST):
        raise ValueError("Geçersiz hesap türü.")
    if rol == FIZYOTERAPIST:
        if not DAVET_KODU:
            raise ValueError("Fizyoterapist üyeliği bu sunucuda kapalı (davet kodu tanımlanmamış).")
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
def hasta_ekle(fizyo_id, hasta_kullanici_adi):
    """Fizyoterapist, hastayı kullanıcı adıyla listesine ekler; hastayı döndürür."""
    with closing(_baglan()) as vt, vt:
        if _rol(vt, fizyo_id) != FIZYOTERAPIST:
            raise PermissionError("Yalnızca fizyoterapistler hasta ekleyebilir.")
        satir = vt.execute("SELECT * FROM kullanicilar WHERE kullanici_adi = ?",
                           (hasta_kullanici_adi.strip().lstrip("@").lower(),)).fetchone()
        if satir is None:
            raise ValueError("Bu kullanıcı adıyla bir hesap yok. Hastanın önce üye olması gerekir.")
        if satir["rol"] != HASTA:
            raise ValueError("Bu hesap bir hasta hesabı değil.")
        vt.execute("INSERT OR IGNORE INTO hasta_baglari VALUES (?, ?)", (fizyo_id, satir["id"]))
    return _kullanici(satir)


def hasta_cikar(fizyo_id, hasta_id):
    """Bağı kaldırır; hastanın seansları ve eşikleri hastanın hesabında kalır."""
    with closing(_baglan()) as vt, vt:
        vt.execute("DELETE FROM hasta_baglari WHERE fizyo_id = ? AND hasta_id = ?", (fizyo_id, hasta_id))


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
    """{egzersiz: {"asagi", "yukari", "hedef", "sure"}}; atanmamış egzersizler listede yoktur.
    hedef/sure 0 ise sınır yoktur."""
    with closing(_baglan()) as vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            return {}
        satirlar = vt.execute("SELECT * FROM esikler WHERE hasta_id = ? ORDER BY rowid", (hasta_id,)).fetchall()
    return {s["egzersiz"]: {"asagi": s["asagi"], "yukari": s["yukari"],
                            "hedef": s["hedef_tekrar"], "sure": s["sure_siniri"]} for s in satirlar}


def program_kaydet(fizyo_id, hasta_id, egzersiz, asagi, yukari, hedef=0, sure=0):
    """Egzersizi hastanın programına ekler ya da ayarlarını günceller."""
    if not 0 < asagi < yukari <= 180:
        raise ValueError("Aşağı eşiği, yukarı eşiğinden küçük olmalı.")
    if not (0 <= hedef <= 500 and 0 <= sure <= 3600):
        raise ValueError("Hedef tekrar ya da süre sınırı geçersiz.")
    with closing(_baglan()) as vt, vt:
        if not _bagli_fizyo(vt, fizyo_id, hasta_id):
            raise PermissionError("Programı yalnızca hastanın fizyoterapisti değiştirebilir.")
        vt.execute(
            "INSERT INTO esikler (hasta_id, egzersiz, asagi, yukari, fizyo_id, guncelleme, hedef_tekrar, sure_siniri) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (hasta_id, egzersiz) DO UPDATE SET "
            "asagi = excluded.asagi, yukari = excluded.yukari, fizyo_id = excluded.fizyo_id, "
            "guncelleme = excluded.guncelleme, hedef_tekrar = excluded.hedef_tekrar, sure_siniri = excluded.sure_siniri",
            (hasta_id, egzersiz, int(asagi), int(yukari), fizyo_id, _simdi(), int(hedef), int(sure)))


def programdan_cikar(fizyo_id, hasta_id, egzersiz):
    with closing(_baglan()) as vt, vt:
        if not _bagli_fizyo(vt, fizyo_id, hasta_id):
            raise PermissionError("Programı yalnızca hastanın fizyoterapisti değiştirebilir.")
        vt.execute("DELETE FROM esikler WHERE hasta_id = ? AND egzersiz = ?", (hasta_id, egzersiz))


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
            "kisi": satir["kisi"], "not": satir["notlar"],
            "toplam_tekrar": satir["toplam_tekrar"], "dogru_orani": satir["dogru_orani"]}


def _seans_sahibi(vt, seans_id):
    satir = vt.execute("SELECT kullanici_id FROM seanslar WHERE id = ?", (seans_id,)).fetchone()
    return satir["kullanici_id"] if satir else None


def seans_kaydet(isteyen_id, hasta_id, sonuc, kaynak):
    """Biten seansı hastanın hesabına (diske ve veritabanına) yazar; arayüz kaydını döndürür.
    İşlenmiş video geçici klasörden seans klasörüne kopyalanır ve sonuc.islenmis_video güncellenir."""
    with closing(_baglan()) as vt, vt:
        if not _erisebilir(vt, isteyen_id, hasta_id):
            raise PermissionError("Bu hasta adına seans kaydetme yetkiniz yok.")
        kisi = vt.execute("SELECT ad_soyad FROM kullanicilar WHERE id = ?", (hasta_id,)).fetchone()["ad_soyad"]
        imlec = vt.execute(
            "INSERT INTO seanslar (kullanici_id, tarih, egzersiz, kaynak, kisi, toplam_tekrar, dogru_orani, "
            "kaydeden_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (hasta_id, _simdi(), sonuc.egzersiz, kaynak, kisi, sonuc.toplam_tekrar, float(sonuc.dogru_orani),
             isteyen_id))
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
    klasor = _klasor(seans_id)
    with open(os.path.join(klasor, "bilgi.json"), encoding="utf-8") as f:
        bilgi = json.load(f)
    video = os.path.join(klasor, "islenmis.mp4")
    bilgi["uyari_sayilari"] = Counter(bilgi["uyari_sayilari"])
    return SeansSonucu(**bilgi,
                       kareler=pd.read_parquet(os.path.join(klasor, "kareler.parquet")),
                       tekrarlar=pd.read_parquet(os.path.join(klasor, "tekrarlar.parquet")),
                       islenmis_video=video if os.path.exists(video) else None)


def seans_notu_kaydet(fizyo_id, seans_id, notlar):
    """Seans notunu yalnızca hastanın fizyoterapisti yazabilir."""
    with closing(_baglan()) as vt, vt:
        sahip = _seans_sahibi(vt, seans_id)
        if sahip is None or not _bagli_fizyo(vt, fizyo_id, sahip):
            raise PermissionError("Seans notunu yalnızca hastanın fizyoterapisti yazabilir.")
        vt.execute("UPDATE seanslar SET notlar = ? WHERE id = ?", (notlar.strip(), seans_id))


def seans_sil(isteyen_id, seans_id):
    """Hastanın kendisi ya da fizyoterapisti silebilir."""
    with closing(_baglan()) as vt, vt:
        sahip = _seans_sahibi(vt, seans_id)
        if sahip is None or not _erisebilir(vt, isteyen_id, sahip):
            raise PermissionError("Bu seansı silme yetkiniz yok.")
        vt.execute("DELETE FROM seanslar WHERE id = ?", (seans_id,))
    shutil.rmtree(_klasor(seans_id), ignore_errors=True)
