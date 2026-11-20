"""
Seans raporu: SeansSonucu'ndan PDF ve CSV üretir.
"""
import io
import os
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from fpdf import FPDF

from isleme import EGZERSIZ_ADLARI, IZLENEN_ACI

FONT_KLASORU = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
MAVI = "#2a6fdb"
GRI = "#8a8f98"
KIRMIZI = "#c8462f"


def aci_grafigi(sonuc, genislik=8, yukseklik=3.2):
    """Zamana göre açı grafiği (PNG baytları). Hatalı tekrarlar kırmızı bantla işaretlenir."""
    fig, ax = plt.subplots(figsize=(genislik, yukseklik), dpi=150)
    df = sonuc.kareler
    for _, t in sonuc.tekrarlar[sonuc.tekrarlar["hatali"]].iterrows():
        ax.axvspan(t["baslangic_s"], t["bitis_s"], color=KIRMIZI, alpha=0.10, lw=0)
    ax.plot(df["zaman_s"], df["aci"], color=MAVI, lw=1.6)
    for esik, ad in [(sonuc.asagi_esik, "aşağı eşiği"), (sonuc.yukari_esik, "yukarı eşiği")]:
        ax.axhline(esik, color=GRI, lw=1, ls="--")
        ax.text(df["zaman_s"].max() if len(df) else 0, esik, f" {ad} {esik:.0f}°",
                va="center", ha="left", fontsize=7, color="#555")
    for _, t in sonuc.tekrarlar.iterrows():
        ax.text(t["bitis_s"], sonuc.yukari_esik + 4, str(int(t["tekrar"])),
                ha="center", fontsize=7.5, color="#333", fontweight="bold")
    ax.set_xlabel("Zaman (s)", fontsize=8)
    ax.set_ylabel("Açı (°)", fontsize=8)
    ax.tick_params(labelsize=7, colors="#555")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbb")
    ax.grid(axis="y", color="#eee", lw=0.8)
    fig.tight_layout()
    tampon = io.BytesIO()
    fig.savefig(tampon, format="png")
    plt.close(fig)
    return tampon.getvalue()


def degerlendirme_metni(sonuc):
    """Sayılardan kısa, otomatik bir yorum üretir (klinik yorum değildir)."""
    if sonuc.toplam_tekrar == 0:
        return ("Bu videoda tamamlanmış tekrar tespit edilmedi. Kişinin kadrajda tam görünür "
                "olduğundan ve eşiklerin egzersize uygun olduğundan emin olun.")
    cumleler = [f"Toplam {sonuc.toplam_tekrar} tekrarın {sonuc.toplam_tekrar - sonuc.hatali_tekrar} "
                f"tanesi form uyarısı olmadan tamamlandı (%{sonuc.dogru_orani:.0f})."]
    t = sonuc.tekrarlar
    cumleler.append(f"Ortalama hareket aralığı {t['hareket_araligi'].mean():.0f}°, "
                    f"ortalama tekrar süresi {t['sure_s'].mean():.1f} saniye.")
    if len(t) >= 4:
        ilk, son = t["hareket_araligi"].iloc[: len(t) // 2].mean(), t["hareket_araligi"].iloc[len(t) // 2:].mean()
        if son < ilk * 0.9:
            cumleler.append("Seansın ikinci yarısında hareket aralığı belirgin şekilde azaldı; "
                            "yorgunluk göstergesi olabilir.")
    if sonuc.uyari_sayilari:
        en_sik = sonuc.uyari_sayilari.most_common(1)[0][0]
        cumleler.append(f"En sık görülen form uyarısı: \"{en_sik}\".")
    if sonuc.tespit_orani < 80:
        cumleler.append(f"Poz yalnızca karelerin %{sonuc.tespit_orani:.0f}'inde bulundu; "
                        "sonuçlar eksik olabilir (ışık, açı veya kadraj kontrol edilmeli).")
    return " ".join(cumleler)


class _PDF(FPDF):
    def header(self):
        self.set_font("DejaVu", "", 8)
        self.set_text_color(130)
        self.cell(0, 6, "Egzersiz Takibi · Poz tahmini ile hareket analizi", align="R")
        self.ln(8)

    def footer(self):
        self.set_y(-12)
        self.set_font("DejaVu", "", 8)
        self.set_text_color(130)
        self.cell(0, 6, f"Sayfa {self.page_no()}/{{nb}}  ·  Bu rapor otomatik üretilmiştir, "
                        "tıbbi tanı yerine geçmez.", align="C")


def pdf_raporu(sonuc, kisi="", video_adi="", notlar=""):
    pdf = _PDF(format="A4")
    pdf.add_font("DejaVu", "", os.path.join(FONT_KLASORU, "DejaVuSans.ttf"))
    pdf.add_font("DejaVu", "B", os.path.join(FONT_KLASORU, "DejaVuSans-Bold.ttf"))
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    W = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font("DejaVu", "B", 16)
    pdf.set_text_color(20)
    pdf.cell(0, 10, "Egzersiz Seans Raporu", new_x="LMARGIN", new_y="NEXT")

    # Bilgi bloğu
    pdf.set_font("DejaVu", "", 9.5)
    bilgiler = [
        ("Kişi", kisi or "-"),
        ("Egzersiz", EGZERSIZ_ADLARI.get(sonuc.egzersiz, sonuc.egzersiz)),
        ("İzlenen açı", IZLENEN_ACI.get(sonuc.egzersiz, "-")),
        ("Eşikler", f"aşağı < {sonuc.asagi_esik:.0f}°, yukarı > {sonuc.yukari_esik:.0f}°"),
        ("Video", f"{video_adi or '-'}  ({sonuc.sure_s:.1f} s, {sonuc.fps:.0f} fps)"),
        ("Ölçülen taraf", getattr(sonuc, "taraf_metni", "-")),
        ("Görüntü işleme", getattr(sonuc, "ayar_metni", "-")),
        ("Poz tespit oranı", f"%{sonuc.tespit_orani:.0f} ({sonuc.poz_bulunan_kare}/{sonuc.toplam_kare} kare)"),
        ("Rapor tarihi", datetime.now().strftime("%d.%m.%Y %H:%M")),
    ]
    for k, v in bilgiler:
        pdf.set_text_color(110)
        pdf.cell(38, 6, k)
        pdf.set_text_color(20)
        pdf.multi_cell(0, 6, v, new_x="LMARGIN", new_y="NEXT")  # uzun değer (ör. ayarlar) alt satıra geçsin
    pdf.ln(3)

    # Özet kutuları
    kutular = [("Toplam tekrar", str(sonuc.toplam_tekrar)),
               ("Hatalı tekrar", str(sonuc.hatali_tekrar)),
               ("Doğru form", f"%{sonuc.dogru_orani:.0f}"),
               ("Ort. hareket aralığı",
                f"{sonuc.tekrarlar['hareket_araligi'].mean():.0f}°" if sonuc.toplam_tekrar else "-")]
    kw = (W - 3 * 4) / 4
    y = pdf.get_y()
    for i, (etiket, deger) in enumerate(kutular):
        x = pdf.l_margin + i * (kw + 4)
        pdf.set_fill_color(244, 246, 250)
        pdf.rect(x, y, kw, 20, style="F")
        pdf.set_xy(x + 3, y + 2.5)
        pdf.set_font("DejaVu", "", 8)
        pdf.set_text_color(110)
        pdf.cell(kw - 6, 5, etiket)
        pdf.set_xy(x + 3, y + 8.5)
        pdf.set_font("DejaVu", "B", 15)
        pdf.set_text_color(20)
        pdf.cell(kw - 6, 9, deger)
    pdf.set_y(y + 25)

    # Değerlendirme
    pdf.set_font("DejaVu", "B", 11)
    pdf.cell(0, 7, "Değerlendirme", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", "", 9.5)
    pdf.multi_cell(0, 5.2, degerlendirme_metni(sonuc), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Seans notu: ayrı başlık ve açık mavi zeminli kutu, normal koyu yazı (silik görünmesin)
    if notlar.strip():
        pdf.set_font("DejaVu", "B", 11)
        pdf.set_text_color(20)
        pdf.cell(0, 7, "Seans notu", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("DejaVu", "", 10)
        pdf.set_fill_color(236, 241, 254)
        pdf.set_draw_color(46, 91, 218)
        pdf.multi_cell(0, 5.6, notlar.strip(), border="L", fill=True, padding=(2.5, 3, 2.5, 4),
                       new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # Grafik
    if len(sonuc.kareler):
        pdf.set_font("DejaVu", "B", 11)
        pdf.cell(0, 7, "Açının zamana göre değişimi", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("DejaVu", "", 8)
        pdf.set_text_color(110)
        pdf.cell(0, 5, "Kesikli çizgiler eşikleri, kırmızı bantlar hatalı tekrarları, "
                       "üstteki sayılar tekrar numaralarını gösterir.", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(20)
        pdf.image(io.BytesIO(aci_grafigi(sonuc)), w=W)
        pdf.ln(3)

    # Tekrar tablosu
    pdf.set_font("DejaVu", "B", 11)
    pdf.cell(0, 7, "Tekrar ayrıntıları", new_x="LMARGIN", new_y="NEXT")
    if sonuc.toplam_tekrar == 0:
        pdf.set_font("DejaVu", "", 9.5)
        pdf.cell(0, 6, "Tamamlanmış tekrar yok.", new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font("DejaVu", "", 8.5)
        with pdf.table(col_widths=(8, 14, 12, 12, 12, 16, 12, 40), text_align="CENTER",
                       line_height=5.5, first_row_as_headings=True) as tablo:
            tablo.row(["#", "Zaman (s)", "Süre (s)", "Min °", "Maks °", "Aralık °", "Form", "Uyarılar"])
            for _, t in sonuc.tekrarlar.iterrows():
                tablo.row([str(int(t["tekrar"])), f"{t['baslangic_s']:.1f}–{t['bitis_s']:.1f}",
                           f"{t['sure_s']:.1f}", f"{t['min_aci']:.0f}", f"{t['max_aci']:.0f}",
                           f"{t['hareket_araligi']:.0f}", "Hatalı" if t["hatali"] else "Doğru",
                           t["uyarilar"] or "-"])

    # Uyarı özeti
    if sonuc.uyari_sayilari:
        pdf.ln(4)
        pdf.set_font("DejaVu", "B", 11)
        pdf.cell(0, 7, "Form uyarıları", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("DejaVu", "", 9.5)
        for u, n in sonuc.uyari_sayilari.most_common():
            pdf.cell(0, 5.5, f"•  {u}: {n} kare ({n / sonuc.fps:.1f} s)", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def csv_raporu(sonuc):
    """Tekrar tablosu (UTF-8 BOM'lu; Excel'de Türkçe karakterler bozulmaz)."""
    df = sonuc.tekrarlar.copy()
    df["hatali"] = df["hatali"].map({True: "Hatalı", False: "Doğru"})
    return df.to_csv(index=False, sep=";").encode("utf-8-sig")


def kare_csv(sonuc):
    return sonuc.kareler.to_csv(index=False, sep=";").encode("utf-8-sig")
