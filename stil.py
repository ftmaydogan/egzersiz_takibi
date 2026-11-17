"""
Arayüz görünümü: renkler, yazı tipi, üst bant ve canlı takip paneli.

Açık ve koyu tema desteklenir. Streamlit temayı sistem ayarına göre seçer;
kullanıcı sağ üstteki menüden (Settings > Theme) değiştirebilir.
Renkleri değiştirirken PALET ile .streamlit/config.toml'u birlikte güncelleyin.
"""
from html import escape

PALET = {
    "acik": {
        "zemin": "#F5F7FA",       # nötr, hafif soğuk gri zemin
        "yuzey": "#FFFFFF",
        "murekkep": "#172033",    # ana yazı (koyu lacivert-gri)
        "soluk": "#5B6577",       # ikincil yazı
        "cizgi": "#E2E6EE",
        "vurgu": "#2E5BDA",       # sakin kurumsal mavi
        "vurgu_zemin": "#ECF1FE",
        "su": "#0B8DA6",          # açı göstergesi / ölçülen eklem (camgöbeği)
        "amber": "#B54708",       # form uyarısı
        "amber_zemin": "#FEF4E6",
        "halka": "#FFFFFF",
    },
    "koyu": {
        "zemin": "#0E1117",
        "yuzey": "#161B24",
        "murekkep": "#E7EAF0",
        "soluk": "#9AA4B5",
        "cizgi": "#252C38",
        "vurgu": "#6F96F5",
        "vurgu_zemin": "#1A2442",
        "su": "#4CC3D9",
        "amber": "#F2B04A",
        "amber_zemin": "#33260F",
        "halka": "#161B24",
    },
}

# Ekranda gösterilecek ekip adları (boş bırakılırsa gösterilmez)
EKIP = []  # ör. ["Ad Soyad", "Ad Soyad", "Ad Soyad"]


def _degiskenler(renkler):
    return "".join(f"--{ad.replace('_', '-')}: {deger};" for ad, deger in renkler.items())


def css(tema_tipi=None):
    """Sayfa stili. tema_tipi: st.context.theme.type ("light" / "dark" / None).
    Bilinmiyorsa tarayıcının sistem ayarı (prefers-color-scheme) kullanılır."""
    acik, koyu = _degiskenler(PALET["acik"]), _degiskenler(PALET["koyu"])
    if tema_tipi == "dark":
        degiskenler = f":root {{ {koyu} }}"
    elif tema_tipi == "light":
        degiskenler = f":root {{ {acik} }}"
    else:
        degiskenler = f":root {{ {acik} }} @media (prefers-color-scheme: dark) {{ :root {{ {koyu} }} }}"

    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible+Next:wght@400;600;800&display=swap');
{degiskenler}

/* Simge yazı tipine dokunmadan her yere Atkinson */
body *:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded):not(code) {{
  font-family: 'Atkinson Hyperlegible Next', 'Atkinson Hyperlegible', system-ui, sans-serif;
}}
.block-container {{ padding-top: 3.2rem; max-width: 1240px; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
h3 {{ font-weight: 600; }}

[data-testid="stSidebar"] {{ border-right: 1px solid var(--cizgi); }}
[data-testid="stSidebar"] h2 {{ font-size: 1.05rem; color: var(--soluk); font-weight: 600; }}

.stButton > button, .stDownloadButton > button {{ border-radius: 10px; font-weight: 600; padding: 0.55rem 1.1rem; }}
.stButton > button:focus-visible, .stDownloadButton > button:focus-visible {{
  outline: 3px solid var(--su); outline-offset: 2px;
}}

[data-testid="stMetric"] {{ background: var(--yuzey); border: 1px solid var(--cizgi); border-radius: 12px; padding: 0.8rem 1rem; }}
[data-testid="stMetricValue"] {{ font-weight: 800; }}

.ust-bant {{ display: flex; align-items: center; gap: 1rem; margin: 0 0 1.4rem; }}
.ust-bant svg {{ flex: none; }}
.ust-bant h1 {{ font-size: 1.85rem; font-weight: 800; margin: 0; padding: 0; line-height: 1.15; }}
.ust-bant p {{ margin: 0.2rem 0 0; color: var(--soluk); font-size: 1rem; }}
.ust-bant .ekip {{ font-size: 0.9rem; margin-top: 0.15rem; }}

.adimlar {{ margin: 0.2rem 0 0.8rem; padding-left: 1.2rem; line-height: 1.7; }}
.not-kutu {{ background: var(--vurgu-zemin); color: var(--murekkep); border-radius: 12px;
             padding: 0.85rem 1rem; line-height: 1.55; margin: 0.4rem 0 1rem; }}
.ince-not {{ color: var(--soluk); font-size: 0.92rem; margin: -0.6rem 0 1rem; }}

.panel {{ background: var(--yuzey); color: var(--murekkep); border: 1px solid var(--cizgi);
          border-radius: 16px; padding: 1.1rem 1.2rem; }}
.panel .ust {{ display: flex; justify-content: space-between; align-items: baseline; color: var(--soluk); }}
.panel .sayi {{ font-size: 6.5rem; font-weight: 800; line-height: 1; color: var(--vurgu);
               font-variant-numeric: tabular-nums; margin: 0.15rem 0 0.1rem; }}
.panel .hedef {{ font-size: 1.6rem; color: var(--soluk); font-weight: 600; }}
.panel .ilerleme {{ height: 8px; background: var(--vurgu-zemin); border-radius: 4px; overflow: hidden; margin: 0.4rem 0 0.9rem; }}
.panel .ilerleme div {{ height: 100%; background: var(--vurgu); }}
.panel .satir {{ display: flex; justify-content: space-between; padding: 0.45rem 0; border-top: 1px solid var(--cizgi); font-size: 1.05rem; }}
.panel .satir b {{ font-variant-numeric: tabular-nums; }}
.panel .govde {{ display: flex; gap: 1.2rem; align-items: stretch; margin-top: 0.6rem; }}
.panel .bilgi {{ flex: 1; }}
.panel .evre {{ color: var(--soluk); font-size: 0.95rem; margin-top: 0.3rem; }}
.panel .form {{ border-radius: 10px; padding: 0.7rem 0.8rem; margin-top: 0.9rem; font-weight: 600; }}
.panel .form.iyi {{ background: var(--vurgu-zemin); color: var(--vurgu); }}
.panel .form.uyari {{ background: var(--amber-zemin); color: var(--amber); }}
.panel .form.bekle {{ background: var(--zemin); color: var(--soluk); }}
/* Form uyarısında bütün panel amber çerçeve alır; uyarı yazısı büyür */
.panel.uyari-var {{ border: 3px solid var(--amber); box-shadow: 0 0 0 6px var(--amber-zemin); }}
.panel.uyari-var .form.uyari {{ font-size: 1.25rem; padding: 0.9rem 1rem; }}
/* Sesli geri bildirim oynatıcısı ekranda görünmesin */
.st-key-ses_alani {{ position: absolute !important; width: 1px; height: 1px; overflow: hidden; opacity: 0; pointer-events: none; }}

/* Egzersiz kartları: st.container(key="kart_...") -> .st-key-kart_... */
[class*="st-key-kart_"] {{ border-radius: 16px;
  transition: border-color .15s, background .15s, transform .2s ease, box-shadow .2s ease; }}
[class*="st-key-kart_sec_"] {{ border: 2px solid var(--vurgu) !important; background: var(--vurgu-zemin); }}
/* İmleç gelince kart hafifçe kalkar ve çöp adam egzersizi yapar (hareketli figür görünür) */
[class*="st-key-kart_"]:hover {{ transform: translateY(-4px); border-color: var(--vurgu) !important;
  box-shadow: 0 10px 22px -12px rgba(0, 0, 0, .35); }}
.kart svg .hareketli {{ display: none; }}
[class*="st-key-kart_"]:hover .kart svg .durgun {{ display: none; }}
[class*="st-key-kart_"]:hover .kart svg .hareketli {{ display: inline; }}
@media (prefers-reduced-motion: reduce) {{
  [class*="st-key-kart_"] {{ transition: none; }}
  [class*="st-key-kart_"]:hover {{ transform: none; }}
  [class*="st-key-kart_"]:hover .kart svg .durgun {{ display: inline; }}
  [class*="st-key-kart_"]:hover .kart svg .hareketli {{ display: none; }}
}}
/* Kartlar sütunun tüm yüksekliğini kaplasın; "Seç" düğmeleri aynı hizada, alta yaslı dursun */
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has([class*="st-key-kart_"]),
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-kart_"]) {{ height: 100%; }}
[class*="st-key-kart_"] {{ height: 100%; justify-content: space-between; }}
.kart {{ display: flex; flex-direction: column; align-items: flex-start; gap: 0.3rem; min-height: 7.6rem; }}
.kart svg {{ flex: none; }}
.kart b {{ display: block; font-size: 1.08rem; line-height: 1.25; color: var(--murekkep); overflow-wrap: break-word; }}
/* Dar ekranda 5 kart yan yana sığsın: iç boşluk ve yazı biraz küçülür */
@media (max-width: 1200px) {{
  [class*="st-key-kart_"] {{ padding: 0.6rem !important; }}
  .kart b {{ font-size: 0.95rem; }}
  .kart span {{ font-size: 0.8rem; }}
  [class*="st-key-kart_"] button {{ padding: 0.45rem 0.3rem; min-width: 0; white-space: nowrap; }}
  [class*="st-key-kart_"] button [data-testid="stIconMaterial"] {{ display: none; }}  /* "Seçili" sığsın */
}}
.kart span {{ display: block; color: var(--soluk); font-size: 0.88rem; line-height: 1.35; margin-top: 0.15rem; }}
.bolum-baslik {{ color: var(--soluk); font-size: 0.82rem; font-weight: 600; letter-spacing: 0.06em;
                 text-transform: uppercase; margin: 0 0 0.5rem; }}

/* "Nasıl durmalı" çizimi */
.durus {{ background: var(--zemin); border: 1px solid var(--cizgi); border-radius: 14px; padding: 0.7rem 0.8rem 0.5rem; }}
.durus p {{ margin: 0.35rem 0 0; color: var(--soluk); font-size: 0.86rem; text-align: center; }}

/* Kenar çubuğundaki seans listesi: hasta başlığı + liste satırları */
.hasta-baslik {{ display: flex; align-items: center; gap: 0.6rem; margin: 0.4rem 0 0.35rem; }}
.hasta-baslik .avatar {{ width: 2rem; height: 2rem; border-radius: 50%; flex: none; display: grid; place-items: center;
                        background: var(--vurgu-zemin); color: var(--vurgu); font-weight: 800; font-size: 0.8rem; }}
.hasta-baslik b {{ display: block; font-size: 0.95rem; line-height: 1.2; }}
.hasta-baslik small {{ color: var(--soluk); font-size: 0.78rem; }}
[class*="st-key-seans_"] button {{
  justify-content: flex-start !important; text-align: left; padding: 0.5rem 0.75rem !important;
  background: var(--yuzey) !important; color: var(--murekkep) !important;
  border: 1px solid var(--cizgi) !important; border-left: 3px solid var(--cizgi) !important;
  border-radius: 10px !important; font-weight: 400 !important; min-height: 0 !important; }}
[class*="st-key-seans_"] button p {{ font-size: 0.84rem; line-height: 1.4; margin: 0; color: var(--soluk); }}
[class*="st-key-seans_"] button p strong {{ color: var(--murekkep); font-size: 0.9rem; }}
[class*="st-key-seans_"] button:hover {{ border-left-color: var(--vurgu) !important; background: var(--vurgu-zemin) !important; }}
[class*="st-key-seans_"] button[kind="primary"] {{ background: var(--vurgu-zemin) !important;
  border-color: var(--vurgu) !important; border-left: 3px solid var(--vurgu) !important; }}
[class*="st-key-seans_"] button[kind="primary"] p strong {{ color: var(--vurgu); }}
[class*="st-key-seans_"] {{ margin-bottom: -0.45rem; }}
/* Başlat'tan önce hasta hatırlatması */
.hasta-hatirlatma {{ background: var(--vurgu-zemin); color: var(--murekkep); border-radius: 10px;
                     padding: 0.6rem 0.85rem; font-size: 0.95rem; }}
.hasta-hatirlatma.uyari {{ background: var(--amber-zemin); color: var(--amber); }}
/* Hasta hesabında fizyoterapiste özel ayarlar: salt okunur, kilitli kutu */
.kilit {{ border: 1px dashed var(--cizgi); border-radius: 10px; padding: 0.6rem 0.8rem;
          color: var(--murekkep); font-size: 0.9rem; line-height: 1.5; }}
.kilit small {{ color: var(--soluk); }}
/* Fizyoterapist: programdaki egzersizin kartında rozet, kenar çubuğunda program özeti */
.kart {{ position: relative; }}
.rozet {{ position: absolute; top: 0; right: 0; font-style: normal; font-size: 0.72rem; font-weight: 600;
          color: var(--vurgu); background: var(--vurgu-zemin); border-radius: 999px; padding: 0.1rem 0.5rem; }}
.program-satir {{ border-left: 3px solid var(--vurgu); padding: 0.15rem 0 0.15rem 0.6rem; margin-bottom: 0.5rem; }}
.program-satir b {{ display: block; color: var(--murekkep); font-size: 0.92rem; }}
.program-satir small {{ color: var(--soluk); }}
</style>"""


LOGO = """<svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true">
<rect width="52" height="52" rx="14" style="fill:var(--vurgu)"/>
<path d="M14 38 L26 22 L40 34" fill="none" style="stroke:var(--yuzey)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M20.5 29.5 A9 9 0 0 0 33 29.5" fill="none" style="stroke:var(--vurgu-zemin)" stroke-width="2.2" stroke-linecap="round"/>
<circle cx="14" cy="38" r="3.6" style="fill:var(--yuzey)"/><circle cx="26" cy="22" r="4.2" style="fill:var(--yuzey)"/><circle cx="40" cy="34" r="3.6" style="fill:var(--yuzey)"/>
</svg>"""


def ust_bant():
    ekip = f'<p class="ekip">{escape(", ".join(EKIP))}</p>' if EKIP else ""
    return (f'<div class="ust-bant">{LOGO}<div><h1>Poz Tahmini ile Egzersiz ve Fizyoterapi Takibi</h1>'
            f'<p>Kamerayla tekrar sayar, formu izler, seans raporu hazırlar.</p>{ekip}</div></div>')


def _gonyometre(aci, asagi, yukari, yukseklik=240):
    """Dikey açı çubuğu: 0° altta, 180° üstte; eşikler arası taralı, anlık açı işaretli."""
    w, ust, alt, cx = 112, 14, yukseklik - 14, 58
    y = lambda a: alt - (max(0, min(180, a)) / 180) * (alt - ust)
    etiket = f"Anlık açı {aci:.0f} derece" if aci is not None else "Açı bekleniyor"
    p = [f'<svg width="{w}" height="{yukseklik}" viewBox="0 0 {w} {yukseklik}" role="img" '
         f'aria-label="{etiket}" style="flex:none">',
         f'<rect x="{cx - 7}" y="{ust}" width="14" height="{alt - ust}" rx="7" style="fill:var(--zemin);stroke:var(--cizgi)"/>',
         f'<rect x="{cx - 7}" y="{y(yukari):.1f}" width="14" height="{y(asagi) - y(yukari):.1f}" style="fill:var(--vurgu-zemin)"/>']
    for esik in (yukari, asagi):
        p.append(f'<line x1="{cx - 11}" x2="{cx + 11}" y1="{y(esik):.1f}" y2="{y(esik):.1f}" style="stroke:var(--soluk)" stroke-width="1.5"/>')
        p.append(f'<text x="{cx + 16}" y="{y(esik) + 4:.1f}" font-size="12" style="fill:var(--soluk)">{esik:.0f}°</text>')
    if aci is not None:
        p.append(f'<circle cx="{cx}" cy="{y(aci):.1f}" r="9" style="fill:var(--su);stroke:var(--halka)" stroke-width="2.5"/>')
        p.append(f'<text x="{cx - 16}" y="{y(aci) + 5:.1f}" text-anchor="end" font-size="15" font-weight="700" '
                 f'style="fill:var(--su)">{aci:.0f}°</text>')
    p.append("</svg>")
    return "".join(p)


# Canlı paneldeki evre cümlesi: (hareketin dibinde / "aşağı" durumu, başlangıç konumunda)
EVRE_METNI = {
    "squat": ("En alttasınız, şimdi kalkın.", "Ayaktasınız, çömelmeye hazırsınız."),
    "curl": ("Kolunuz bükülü, şimdi indirin.", "Kolunuz aşağıda, bükmeye hazırsınız."),
    "omuz": ("Kolunuz omuz hizasında, şimdi indirin.", "Kolunuz aşağıda, yana kaldırın."),
    "sinav": ("Göğsünüz aşağıda, şimdi itin.", "Kollarınız düz, göğsünüzü indirin."),
    "kopru": ("Kalçanız yukarıda, şimdi indirin.", "Sırtüstü konumdasınız, kalçanızı kaldırın."),
}
EVRE_VARSAYILAN = ("Hareketin dibindesiniz, şimdi geri dönün.", "Başlangıç konumundasınız.")

# Kurulum talimatının ilk iki adımı: ayakta yapılan ve yerde (yatarak) yapılan egzersizler
YERDE = {"sinav", "kopru"}
KURULUM_ADIMLARI = {
    "ayakta": ("Kamerayı masaya ya da rafa, bel hizasında sabitleyin; <b>sol ya da sağ yanınız</b> kameraya dönük olsun.",
               "Baştan ayağa kadraja girecek kadar uzaklaşın, genelde 2–3 metre."),
    "yerde": ("Kamerayı <b>yere yakın</b> bir yere sabitleyin; yattığınızda <b>sol ya da sağ yanınız</b> kameraya dönük olsun.",
              "Yattığınızda başınızdan ayağınıza tüm vücudunuz kadraja girsin, genelde 2–3 metre."),
}


def kurulum_adimlari(egzersiz):
    return KURULUM_ADIMLARI["yerde" if egzersiz in YERDE else "ayakta"]


def canli_panel(tekrar, hatali, aci, asagi, yukari, durum, uyarilar, sure_s, hedef=0, hazirlik=None,
                taraf=None, egzersiz=None):
    """Kameranın yanındaki büyük sayaç paneli (HTML).
    Form uyarısı varsa panelin çerçevesi amber olur (uzaktan da fark edilsin).
    taraf: ölçülen yan ("sol" / "sag"), panelde gösterilir.
    egzersiz: evre cümlesini egzersize göre seçmek için."""
    hedef_html = f'<span class="hedef"> / {hedef}</span>' if hedef else ""
    ilerleme = ""
    if hedef:
        oran = min(tekrar / hedef, 1) * 100
        ilerleme = f'<div class="ilerleme"><div style="width:{oran:.0f}%"></div></div>'

    evre = ""
    if hazirlik is not None:
        form = f'<div class="form bekle">Yerinize geçin, {hazirlik} sn sonra sayım başlıyor.</div>'
    elif aci is None:
        form = '<div class="form bekle">Sizi göremiyorum. Tüm vücudunuz kadraja girsin.</div>'
    else:
        form = (f'<div class="form uyari">{escape(" · ".join(uyarilar))}</div>' if uyarilar
                else '<div class="form iyi">Form iyi görünüyor</div>')
        dip, baslangic = EVRE_METNI.get(egzersiz, EVRE_VARSAYILAN)
        evre = f'<div class="evre">{dip if durum == "asagi" else baslangic}</div>'

    dk, sn = divmod(int(sure_s), 60)
    uyari_var = hazirlik is None and aci is not None and bool(uyarilar)
    return "".join([
        f'<div class="panel{" uyari-var" if uyari_var else ""}">',
        f'<div class="ust"><span>Tekrar</span><span>{dk}:{sn:02d}</span></div>',
        f'<div class="sayi">{tekrar}{hedef_html}</div>',
        ilerleme,
        '<div class="govde"><div class="bilgi">',
        f'<div class="satir"><span>Hatalı tekrar</span><b>{hatali}</b></div>',
        f'<div class="satir"><span>Doğru tekrar</span><b>{tekrar - hatali}</b></div>',
        (f'<div class="satir"><span>Ölçülen taraf</span><b>{"Sağ" if taraf == "sag" else "Sol"} yan</b></div>'
         if taraf and aci is not None and hazirlik is None else ""),
        evre,
        '</div>',
        _gonyometre(aci, asagi, yukari),
        '</div>',
        form,
        '</div>',
    ])


# ---------------- Egzersiz kartları ve "nasıl durmalı" çizimleri ----------------
# Kart başlığı, kısa açıklama
KART_BILGI = {
    "squat": ("Squat", "Diz açısı · çömelip kalkın"),
    "curl": ("Biceps curl", "Dirsek açısı · kolu bükün"),
    "omuz": ("Omuz kaldırma", "Omuz açısı · kolu kaldırın"),
    "sinav": ("Şınav", "Dirsek açısı · gövde düz"),
    "kopru": ("Köprü", "Kalça açısı · kalçayı kaldırın"),
}

# Yandan görünüm (kişi sola bakıyor; sistem sol ve sağ yanı da ölçer). 130x150'lik kutuda eklem konumları.
# Her egzersiz: (başlangıç pozu, hareketin dibi), izlenen açının üç noktası, evre adları
_AYAKTA = {"bas": (60, 18), "omuz": (60, 34), "dirsek": (60, 58), "bilek": (60, 82),
           "kalca": (60, 80), "diz": (60, 110), "ayak": (60, 140)}
POZLAR = {
    "squat": (_AYAKTA,
              {"bas": (48, 52), "omuz": (54, 66), "dirsek": (38, 72), "bilek": (22, 72),
               "kalca": (78, 102), "diz": (48, 112), "ayak": (56, 140)},
              ("kalca", "diz", "ayak"), ("Ayakta", "Çömelmiş")),
    "curl": (_AYAKTA,
             {**_AYAKTA, "bilek": (46, 38)},
             ("omuz", "dirsek", "bilek"), ("Kol aşağıda", "Kol bükülü")),
    "omuz": (_AYAKTA,
             {**_AYAKTA, "dirsek": (36, 36), "bilek": (14, 38)},
             ("kalca", "omuz", "dirsek"), ("Kol aşağıda", "Omuz hizasında")),
    "sinav": ({"bas": (14, 84), "omuz": (28, 90), "dirsek": (28, 114), "bilek": (28, 140),
               "kalca": (76, 115), "diz": (96, 125), "ayak": (116, 136)},
              {"bas": (16, 116), "omuz": (30, 122), "dirsek": (46, 128), "bilek": (30, 140),
               "kalca": (76, 131), "diz": (96, 134), "ayak": (116, 138)},
              ("omuz", "dirsek", "bilek"), ("Kollar düz", "Göğüs aşağıda")),
    "kopru": ({"bas": (12, 135), "omuz": (26, 136), "dirsek": (44, 139), "bilek": (60, 140),
               "kalca": (66, 136), "diz": (90, 108), "ayak": (106, 140)},
              {"bas": (12, 135), "omuz": (26, 136), "dirsek": (44, 139), "bilek": (60, 140),
               "kalca": (66, 114), "diz": (92, 100), "ayak": (106, 140)},
              ("omuz", "kalca", "diz"), ("Sırtüstü", "Kalça yukarıda")),
}
_KEMIKLER = [("omuz", "dirsek"), ("dirsek", "bilek"), ("omuz", "kalca"), ("kalca", "diz"), ("diz", "ayak")]


HAREKET_SURESI = 1.8  # kart simgesinde bir tekrarın süresi (s)


def _figur(noktalar, izlenen, dx=0, hedef=None):
    """Tek bir çöp adam. İzlenen açının iki kolu vurgu renginde, eklemi mavi.
    hedef: verilirse figür noktalar -> hedef -> noktalar arasında sürekli gidip gelir (SVG animasyonu)."""
    def n(ad, poz=None):
        x, y = (poz or noktalar)[ad]
        return x + dx, y

    def hareket(nitelik, ad, eksen):
        """Bir koordinatın başlangıç ve hedef pozu arasında yumuşak gidip gelmesi."""
        if hedef is None:
            return ""
        a, b = n(ad)[eksen], n(ad, hedef)[eksen]
        if a == b:
            return ""
        return (f'<animate attributeName="{nitelik}" values="{a};{b};{a}" keyTimes="0;0.5;1" '
                f'calcMode="spline" keySplines=".45 0 .55 1;.45 0 .55 1" dur="{HAREKET_SURESI}s" '
                f'repeatCount="indefinite"/>')

    def cizgi(a, b, stil):
        (x1, y1), (x2, y2) = n(a), n(b)
        ic = (hareket("x1", a, 0) + hareket("y1", a, 1) + hareket("x2", b, 0) + hareket("y2", b, 1))
        return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" style="{stil}" stroke-linecap="round">{ic}</line>'

    def daire(ad, r, stil, ek=""):
        x, y = n(ad)
        return (f'<circle cx="{x}" cy="{y}" r="{r}" style="{stil}"{ek}>'
                f'{hareket("cx", ad, 0)}{hareket("cy", ad, 1)}</circle>')

    vurgulu = {(izlenen[0], izlenen[1]), (izlenen[1], izlenen[2]),
               (izlenen[1], izlenen[0]), (izlenen[2], izlenen[1])}
    p = []
    for a, b in _KEMIKLER:
        stil = "stroke:var(--vurgu);stroke-width:5" if (a, b) in vurgulu else "stroke:var(--soluk);stroke-width:4"
        p.append(cizgi(a, b, stil))
    p.append(cizgi("omuz", "bas", "stroke:var(--soluk);stroke-width:4"))
    p.append(daire("bas", 8, "fill:var(--soluk)"))
    p.append(daire(izlenen[1], 5.5, "fill:var(--su);stroke:var(--yuzey)", ' stroke-width="2"'))
    return "".join(p)


def kart_simgesi(egzersiz, boyut=54):
    """Kartlardaki küçük simge: normalde hareketin dibindeki poz; imleç karta gelince
    (CSS ile) hareketli figür görünür ve egzersizi yapar."""
    bas, dip, izlenen, _ = POZLAR[egzersiz]
    return (f'<svg width="{boyut}" height="{boyut}" viewBox="0 0 130 150" aria-hidden="true">'
            f'<line x1="4" y1="143" x2="126" y2="143" style="stroke:var(--cizgi);stroke-width:3"/>'
            f'<g class="durgun">{_figur(dip, izlenen)}</g>'
            f'<g class="hareketli">{_figur(bas, izlenen, hedef=dip)}</g></svg>')


def nasil_durmali(egzersiz):
    """Başlangıç ve hareketin dibi yan yana; kameranın göreceği yandan görüntü."""
    bas, dip, izlenen, (ad1, ad2) = POZLAR[egzersiz]
    svg = (f'<svg viewBox="0 0 300 172" width="100%" role="img" '
           f'aria-label="{escape(KART_BILGI[egzersiz][0])}: {escape(ad1)} ve {escape(ad2)} pozları, yandan görünüm">'
           f'<line x1="6" y1="143" x2="294" y2="143" style="stroke:var(--cizgi);stroke-width:3"/>'
           f'{_figur(bas, izlenen, dx=10)}'
           f'<path d="M142 80 h18 m-6 -6 l6 6 l-6 6" fill="none" style="stroke:var(--soluk)" stroke-width="2.5" '
           f'stroke-linecap="round" stroke-linejoin="round"/>'
           f'{_figur(dip, izlenen, dx=160)}'
           f'<text x="75" y="165" text-anchor="middle" font-size="13" style="fill:var(--soluk)">{escape(ad1)}</text>'
           f'<text x="225" y="165" text-anchor="middle" font-size="13" style="fill:var(--soluk)">{escape(ad2)}</text>'
           f'</svg>')
    return (f'<div class="durus">{svg}<p>Kameranın göreceği görüntü: yandan; <b>sol ya da sağ yanınız</b> kameraya dönük olabilir. '
            f'Mavi nokta ölçülen eklem.</p></div>')


def aci_grafigi(sonuc, tema_tipi=None):
    """Sonuç ekranındaki açı-zaman grafiği (Altair). PDF'teki grafikle aynı bilgi:
    kesikli çizgiler eşikler, amber bantlar hatalı tekrarlar, üstteki sayılar tekrar numaraları."""
    import altair as alt
    import pandas as pd

    r = PALET["koyu" if tema_tipi == "dark" else "acik"]
    df = sonuc.kareler[["zaman_s", "aci"]]
    x = alt.X("zaman_s:Q", title="Zaman (s)")
    katmanlar = []

    hatali = sonuc.tekrarlar[sonuc.tekrarlar["hatali"].astype(bool)]
    if len(hatali):
        katmanlar.append(alt.Chart(hatali).mark_rect(color=r["amber"], opacity=0.22).encode(
            x="baslangic_s:Q", x2="bitis_s:Q",
            tooltip=[alt.Tooltip("tekrar:Q", title="Hatalı tekrar"), alt.Tooltip("uyarilar:N", title="Uyarı")]))

    esikler = pd.DataFrame({"esik": [sonuc.asagi_esik, sonuc.yukari_esik],
                            "ad": [f"aşağı eşiği {sonuc.asagi_esik:.0f}°", f"yukarı eşiği {sonuc.yukari_esik:.0f}°"]})
    katmanlar.append(alt.Chart(esikler).mark_rule(color=r["soluk"], strokeDash=[5, 4]).encode(
        y="esik:Q", tooltip=alt.Tooltip("ad:N", title="Eşik")))

    katmanlar.append(alt.Chart(df).mark_line(color=r["su"], strokeWidth=2.2).encode(
        x=x, y=alt.Y("aci:Q", title="Açı (°)", scale=alt.Scale(domain=[0, 200], nice=False),
                     axis=alt.Axis(values=[0, 45, 90, 135, 180])),
        tooltip=[alt.Tooltip("zaman_s:Q", title="Zaman (s)", format=".1f"),
                 alt.Tooltip("aci:Q", title="Açı (°)", format=".0f")]))

    if len(sonuc.tekrarlar):
        numaralar = sonuc.tekrarlar.assign(y=192)  # 180°'nin üstünde, eğriyle çakışmaz
        katmanlar.append(alt.Chart(numaralar).mark_text(color=r["murekkep"], fontWeight="bold", fontSize=12).encode(
            x="bitis_s:Q", y="y:Q", text="tekrar:Q"))

    return alt.layer(*katmanlar).properties(height=300).configure_view(strokeWidth=0)
