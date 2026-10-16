"""
Arayüz görünümü: renkler, yazı tipi, üst bant ve canlı takip paneli.

Açık ve koyu tema desteklenir. Streamlit temayı sistem ayarına göre seçer;
kullanıcı sağ üstteki menüden (Settings > Theme) değiştirebilir.
Renkleri değiştirirken PALET ile .streamlit/config.toml'u birlikte güncelleyin.
"""
from html import escape

PALET = {
    "acik": {
        "zemin": "#F3F6F5",       # serin klinik zemin
        "yuzey": "#FFFFFF",
        "murekkep": "#1E2A2B",    # ana yazı
        "soluk": "#5E6B6A",       # ikincil yazı
        "cizgi": "#D5DFDC",
        "vurgu": "#2F6F62",       # okaliptüs yeşili
        "vurgu_zemin": "#E3EFEB",
        "su": "#4E7F99",          # açı göstergesi
        "amber": "#9A6514",       # form uyarısı
        "amber_zemin": "#FBF1DE",
        "halka": "#FFFFFF",
    },
    "koyu": {
        "zemin": "#121B1A",
        "yuzey": "#1A2624",
        "murekkep": "#E4ECEA",
        "soluk": "#9AABA7",
        "cizgi": "#2D3D3A",
        "vurgu": "#6CBBA7",
        "vurgu_zemin": "#1E3833",
        "su": "#82B6D2",
        "amber": "#E6B054",
        "amber_zemin": "#3A2E17",
        "halka": "#1A2624",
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


def canli_panel(tekrar, hatali, aci, asagi, yukari, durum, uyarilar, sure_s, hedef=0, hazirlik=None):
    """Kameranın yanındaki büyük sayaç paneli (HTML)."""
    hedef_html = f'<span class="hedef"> / {hedef}</span>' if hedef else ""
    ilerleme = ""
    if hedef:
        oran = min(tekrar / hedef, 1) * 100
        ilerleme = f'<div class="ilerleme"><div style="width:{oran:.0f}%"></div></div>'

    evre = ""
    if hazirlik is not None:
        form = f'<div class="form bekle">Yerinize geçin, {hazirlik} sn sonra sayım başlıyor.</div>'
    elif aci is None:
        form = '<div class="form bekle">Sizi göremiyorum. Baştan ayağa kadraja girin.</div>'
    else:
        form = (f'<div class="form uyari">{escape(" · ".join(uyarilar))}</div>' if uyarilar
                else '<div class="form iyi">Form iyi görünüyor</div>')
        evre = ('<div class="evre">Hareketin dibindesiniz, şimdi geri dönün.</div>' if durum == "asagi"
                else '<div class="evre">Başlangıç konumundasınız.</div>')

    dk, sn = divmod(int(sure_s), 60)
    return "".join([
        '<div class="panel">',
        f'<div class="ust"><span>Tekrar</span><span>{dk}:{sn:02d}</span></div>',
        f'<div class="sayi">{tekrar}{hedef_html}</div>',
        ilerleme,
        '<div class="govde"><div class="bilgi">',
        f'<div class="satir"><span>Hatalı tekrar</span><b>{hatali}</b></div>',
        f'<div class="satir"><span>Doğru tekrar</span><b>{tekrar - hatali}</b></div>',
        evre,
        '</div>',
        _gonyometre(aci, asagi, yukari),
        '</div>',
        form,
        '</div>',
    ])
