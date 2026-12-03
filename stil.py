"""
Arayüz görünümü: renkler, yazı tipi, üst bant ve canlı takip paneli.

Açık ve koyu tema desteklenir. Streamlit temayı sistem ayarına göre seçer;
kullanıcı sağ üstteki menüden (Settings > Theme) değiştirebilir.
Renkleri değiştirirken PALET ile .streamlit/config.toml'u birlikte güncelleyin.
"""
import functools
import json
from html import escape

PALET = {
    "acik": {
        "zemin": "#E8ECF2",       # yumuşak gri-mavi zemin (göz yormasın diye beyaz değil)
        "yuzey": "#F4F6F9",       # kartlar zeminden biraz açık, saf beyaz değil
        "murekkep": "#172033",    # ana yazı (koyu lacivert-gri)
        "soluk": "#566071",       # ikincil yazı
        "cizgi": "#D3DAE4",
        "vurgu": "#2E5BDA",       # sakin kurumsal mavi
        "vurgu_zemin": "#DCE5FA",
        "su": "#0B8DA6",          # açı göstergesi / ölçülen eklem (camgöbeği)
        "amber": "#B54708",       # form uyarısı
        "amber_zemin": "#FEF4E6",
        "yesil": "#16803C",       # doğru tekrar animasyonu
        "halka": "#FFFFFF",
        "girdi": "#DDE3EB",       # giriş kutuları (config.toml secondaryBackgroundColor ile aynı)
        "foto_ortu": "rgba(232,236,242,0)",  # giriş fotoğraflarının sağ yarısı: açık temada olduğu gibi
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
        "yesil": "#4ADE80",
        "halka": "#161B24",
        "girdi": "#0E1117",       # kart (yuzey) ile aynı renk olmasın; yoksa kutular görünmez
        "foto_ortu": "rgba(14,17,23,.4)",    # koyu temada fotoğraflar biraz karartılır
    },
}

# Canlı panel animasyon süreleri (s): tekrar tamamlanınca sayı "pop", yeni form uyarısında kutu sallanır
POP_SURE = 0.9
SALLA_SURE = 0.5
# Hareketli duruş çiziminde bir tekrarın süresi (s)
FIGUR_SURE = 3.2

# Ekranda gösterilecek ekip adları (boş bırakılırsa gösterilmez)
EKIP = []  # ör. ["Ad Soyad", "Ad Soyad", "Ad Soyad"]


def _degiskenler(renkler):
    return "".join(f"--{ad.replace('_', '-')}: {deger};" for ad, deger in renkler.items())


def _figur_imlec(tema, dugme=False):
    """Fare imleci: kartlardaki çöp adam kolunu uzatıp parmağıyla gösterir (sıcak nokta sol üstte, 3,3).
    dugme=True: tıklanabilir öğe üzerinde kolunu kaldırmış hâli. Renkler temaya göre (zeminde seçilsin diye
    gövdenin altında karşıt renkte ince bir kontur var)."""
    from urllib.parse import quote
    if tema == "koyu":
        govde, kontur, kol, eklem, uc = "#E7EAF0", "#0E1117", "#6F96F5", "#4CC3D9", "#FFFFFF"
    else:
        govde, kontur, kol, eklem, uc = "#172033", "#FFFFFF", "#2E5BDA", "#0B8DA6", "#172033"
    if dugme:
        bacak, diger_kol, eklem = "M20 10 L20 21 L15 27 M20 21 L26 27", "M20 12 L28 5", "#4ADE80"
    else:
        bacak, diger_kol = "M20 10 L20 21 L17 30 M20 21 L24 30", "M20 12 L26 17"
    cizgi = lambda d, renk, gen: (f"<path d='{d}' fill='none' stroke='{renk}' stroke-width='{gen}' "
                                  f"stroke-linecap='round' stroke-linejoin='round'/>")
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='32' height='32'>"
           + cizgi(f"{bacak} {diger_kol} M20 12 L3 3", kontur, 4.4)            # kontur
           + f"<circle cx='21' cy='6' r='4.4' fill='{kontur}'/>"
           + cizgi(f"{bacak} {diger_kol}", govde, 2.4)
           + cizgi("M20 12 L3 3", kol, 2.6)                                   # işaret eden kol (ölçülen kol rengi)
           + f"<circle cx='21' cy='6' r='3.4' fill='{govde}'/>"
           + f"<circle cx='20' cy='12' r='2.2' fill='{eklem}' stroke='{kontur}' stroke-width='1'/>"
           + f"<circle cx='3' cy='3' r='2' fill='{uc}' stroke='{kontur}' stroke-width='1'/></svg>")
    return "data:image/svg+xml," + quote(svg)


def _imlec_degiskenleri(tema):
    return (f'--imlec: url("{_figur_imlec(tema)}") 3 3, auto; '
            f'--imlec-el: url("{_figur_imlec(tema, dugme=True)}") 3 3, pointer;')


def tema_betigi(tema_tipi):
    """Tema değişince sayfayı yeniden çalıştıran betik (components.html, yükseklik 0).
    st.context.theme.type yalnızca yeniden çalıştırmada güncellenir; kullanıcı ayarlardan ya da sistemden temayı
    değiştirince Streamlit'in kendi renkleri koyuya geçer ama bu dosyadaki palet açıkta kalır (yazılar görünmez).
    Betik Streamlit'in gerçek temasını kenar çubuğunun zemininden okur (bu zemini CSS değiştirmez); sunucunun
    bildiğiyle uyuşmazsa gizli "tema_yenile" düğmesine basar. Yeniden çalıştırmada tip düzelir ve döngü durur."""
    if tema_tipi not in ("light", "dark"):
        return ""
    return f"""<script>
    const SUNUCU = "{tema_tipi}";
    let deneme = 0;
    function gercekTema() {{
        const d = window.parent.document;
        const kenar = d.querySelector('[data-testid="stSidebar"]') || d.querySelector('[data-testid="stApp"]');
        if (!kenar) return null;
        const m = getComputedStyle(kenar).backgroundColor.match(/[\\d.]+/g);
        if (!m || m.length < 3 || (m.length > 3 && +m[3] === 0)) return null;
        const parlaklik = (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255;
        return parlaklik < 0.5 ? "dark" : "light";
    }}
    setInterval(() => {{
        const t = gercekTema();
        if (!t || t === SUNUCU || deneme >= 3) return;
        const dugme = window.parent.document.querySelector('.st-key-tema_yenile button');
        if (dugme) {{ deneme++; dugme.click(); }}
    }}, 400);
    </script>"""


def css(tema_tipi=None):
    """Sayfa stili. tema_tipi: st.context.theme.type ("light" / "dark" / None).
    Bilinmiyorsa tarayıcının sistem ayarı (prefers-color-scheme) kullanılır."""
    acik = _degiskenler(PALET["acik"]) + _imlec_degiskenleri("acik")
    koyu = _degiskenler(PALET["koyu"]) + _imlec_degiskenleri("koyu")
    if tema_tipi == "dark":
        degiskenler = f":root {{ {koyu} }}"
    elif tema_tipi == "light":
        degiskenler = f":root {{ {acik} }}"
    else:
        degiskenler = f":root {{ {acik} }} @media (prefers-color-scheme: dark) {{ :root {{ {koyu} }} }}"

    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible+Next:wght@400;600;800&display=swap');
{degiskenler}
/* Fare imleci: işaret eden çöp adam; tıklanabilir öğede kolunu kaldırır; yazı alanlarında normal yazı imleci */
.stApp, .stApp * {{ cursor: var(--imlec); }}
.stApp :is(button, button *, a, a *, summary, [role="button"], [role="button"] *, [role="tab"], [role="tab"] *,
  [role="option"], [role="option"] *, [role="switch"], label:has(input[type="checkbox"]), label:has(input[type="checkbox"]) *,
  [data-baseweb="select"], [data-baseweb="select"] *, [data-testid="stSelectbox"] div:has(> input),
  [data-testid="stSelectbox"] div:has(> input) *, [data-testid="stSidebarCollapseButton"] *,
  [data-testid="stExpandSidebarButton"] *) {{ cursor: var(--imlec-el) !important; }}
.stApp :is(input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([role="combobox"]), textarea, [contenteditable="true"]) {{
  cursor: text !important; }}
.stApp :is(button:disabled, button:disabled *, [aria-disabled="true"], [aria-disabled="true"] *) {{ cursor: not-allowed !important; }}

/* Simge yazı tipine dokunmadan her yere Atkinson */
body *:not([data-testid*="Icon"]):not(.material-symbols-rounded):not(code) {{
  font-family: 'Atkinson Hyperlegible Next', 'Atkinson Hyperlegible', system-ui, sans-serif;
}}
.block-container {{ padding-top: 3.2rem; max-width: 1240px; }}
/* Sayfa değişince tarayıcı kaydırmayı eski içeriğe sabitlemesin (yeni sayfa en üstten açılsın) */
[data-testid="stMain"], [data-testid="stMain"] * {{ overflow-anchor: none; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
h3 {{ font-weight: 600; }}

[data-testid="stSidebar"] {{ border-right: 1px solid var(--cizgi); }}
.st-key-tema_kutu {{ display: none !important; }}  /* tema_betigi ve bastığı gizli düğme */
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

/* Canlı panel animasyonları. Panel her karede yeniden çizildiği için animasyon, olaydan bu yana geçen
   süre kadar negatif animation-delay ile başlatılır; böylece yeniden çizimde baştan başlamaz, akar. */
.panel .sayi.pop {{ transform-origin: left center;
                   animation: tekrar-pop {POP_SURE}s cubic-bezier(.2, .9, .3, 1.2) both; }}
.panel .sayi.pop.dogru {{ --pop-renk: var(--yesil); }}
.panel .sayi.pop.hatali {{ --pop-renk: var(--amber); }}
@keyframes tekrar-pop {{
  0%   {{ transform: scale(1); color: var(--vurgu); }}
  25%  {{ transform: scale(1.28); color: var(--pop-renk); }}
  70%  {{ transform: scale(1); color: var(--pop-renk); }}
  100% {{ transform: scale(1); color: var(--vurgu); }}
}}
.panel .form.salla {{ animation: uyari-salla {SALLA_SURE}s ease-in-out both; }}
@keyframes uyari-salla {{
  0%, 100% {{ transform: translateX(0); }}
  15% {{ transform: translateX(-7px); }} 35% {{ transform: translateX(6px); }}
  55% {{ transform: translateX(-4px); }} 75% {{ transform: translateX(2px); }}
}}

/* Hareketli duruş çizimi; "hareketi azalt" açıksa sabit iki poz gösterilir */
.durus .sabit {{ display: none; }}
.durus .hareketli {{ max-height: 230px; }}
@media (prefers-reduced-motion: reduce) {{
  .durus .hareketli {{ display: none; }}
  .durus .sabit {{ display: block; }}
  .panel .sayi.pop, .panel .form.salla {{ animation: none; }}
}}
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
.bolum-alt {{ color: var(--soluk); font-size: 0.95rem; margin: 0.2rem 0 0.1rem; }}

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
[class*="st-key-seans_"] {{ margin-bottom: -0.55rem; }}
/* Kenar çubuğu: seans geçmişi başlığı ve gün ayraçları */
.yan-baslik {{ display: flex; align-items: center; gap: 0.45rem; margin: 0.2rem 0 0.1rem; font-size: 0.78rem;
               font-weight: 800; letter-spacing: .06em; text-transform: uppercase; color: var(--soluk); }}
.yan-baslik span {{ background: var(--vurgu-zemin); color: var(--vurgu); border-radius: 999px; padding: 0 0.5rem;
                    font-size: 0.72rem; letter-spacing: 0; }}
.gun-baslik {{ margin: 0.7rem 0 0.35rem !important; font-size: 0.74rem !important; font-weight: 700;
               color: var(--soluk); }}
[data-testid="stSidebar"] .yan-baslik {{ font-size: 0.78rem !important; }}
[class*="st-key-seans_"] button > div {{ justify-content: flex-start !important; width: 100%; }}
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
/* Rozetler (Duolingo tarzı): seri kartı + hafta şeridi, altıgen rozetli satırlar */
.seri-kart {{ display: flex; align-items: center; gap: 1.2rem; flex-wrap: wrap; padding: 1rem 1.2rem;
              border: 2px solid var(--cizgi); border-radius: 16px; margin-bottom: 1rem; background: var(--yuzey); }}
.seri-sayi {{ display: flex; align-items: center; gap: 0.6rem; min-width: 150px; }}
.seri-sayi svg {{ width: 44px; height: 52px; flex: none; }}
.seri-sayi b {{ display: block; font-size: 1.9rem; line-height: 1; color: var(--murekkep); font-weight: 800; }}
.seri-sayi.sonuk b {{ color: var(--soluk); }}
.seri-sayi small {{ display: block; color: var(--soluk); font-size: 0.82rem; margin-top: 0.2rem; }}
.hafta {{ display: flex; gap: 0.45rem; flex: 1; justify-content: flex-end; flex-wrap: wrap; }}
.gun {{ display: flex; flex-direction: column; align-items: center; gap: 0.25rem; font-size: 0.72rem;
        font-weight: 700; color: var(--soluk); }}
.gun i {{ width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; font-style: normal;
          background: var(--cizgi); color: transparent; font-size: 0.95rem; }}
.gun.yapildi i {{ background: #FF9600; color: #fff; box-shadow: inset 0 -3px 0 rgba(0,0,0,.18); }}
.gun.bugun {{ color: var(--murekkep); }}
.gun.bugun i {{ outline: 2px solid #FF9600; outline-offset: 2px; }}
.gun.gelecek i {{ opacity: 0.45; }}
.rozet-liste {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 0.7rem; }}
.rozet-satir {{ display: flex; align-items: center; gap: 1rem; padding: 0.85rem 1rem; border-radius: 16px;
                border: 2px solid var(--cizgi); background: var(--yuzey); }}
.rozet-gorsel {{ position: relative; width: 74px; flex: none; }}
.rozet-gorsel svg {{ width: 74px; height: 82px; display: block; }}
.rozet-gorsel .sev {{ position: absolute; left: 50%; bottom: -6px; transform: translateX(-50%); white-space: nowrap;
                      font-size: 0.62rem; font-weight: 800; letter-spacing: .04em; padding: 2px 7px; border-radius: 6px;
                      color: #fff; border: 2px solid var(--yuzey); }}
.rozet-bilgi {{ flex: 1; min-width: 0; }}
.rozet-bilgi b {{ display: block; font-size: 1.02rem; color: var(--murekkep); font-weight: 800; }}
.rozet-bilgi small {{ display: block; color: var(--soluk); font-size: 0.83rem; margin: 0.15rem 0 0.5rem; line-height: 1.35; }}
.ilerleme {{ position: relative; height: 16px; border-radius: 8px; background: var(--cizgi); overflow: hidden; }}
.ilerleme span {{ position: absolute; inset: 0 auto 0 0; border-radius: 8px; }}
.ilerleme span::after {{ content: ""; position: absolute; left: 6px; right: 6px; top: 3px; height: 4px;
                         border-radius: 2px; background: rgba(255,255,255,.35); }}
.ilerleme em {{ position: relative; display: block; text-align: center; font-size: 0.7rem; line-height: 16px;
                font-style: normal; font-weight: 800; color: var(--murekkep); }}
/* Ana sayfa özet kartları: seri, rozetler, lig */
.ozet-satir {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.8rem; margin: 0.2rem 0 0.6rem; }}
.ozet-kart {{ display: flex; align-items: center; gap: 0.9rem; padding: 0.9rem 1.1rem; border-radius: 16px;
              border: 2px solid var(--cizgi); background: var(--yuzey); }}
.ozet-kart .ikon {{ width: 46px; height: 46px; flex: none; display: grid; place-items: center; border-radius: 12px; }}
.ozet-kart .ikon svg {{ width: 28px; height: 28px; }}
/* Özet kartı simgeleri (3B görünümlü SVG'ler, ozet_kartlari):
   alev = üç katman ayrı hızlarda titrer, kıvılcımlar yükselir; altıgen = yüzeyli mücevher, ara ara döner ve
   üstünden ışık geçer; kupa = altın gövde, sallanır ve parlar. Hareketi azalt ayarında hepsi durur. */
.ozet-kart .ikon {{ perspective: 160px; overflow: visible; }}
.ozet-kart .ikon svg.oz3 {{ width: 34px; height: 38px; overflow: visible; }}
.oz3 .k {{ transform-box: fill-box; transform-origin: 50% 100%; }}
.oz-alev .dis {{ animation: oz-titre1 1.3s ease-in-out infinite; }}
.oz-alev .orta {{ animation: oz-titre2 .9s ease-in-out infinite; }}
.oz-alev .ic {{ animation: oz-titre3 .7s ease-in-out infinite; }}
.oz-alev .isik {{ transform-box: fill-box; transform-origin: center; animation: oz-isik 1.3s ease-in-out infinite; }}
.oz-alev .kv {{ transform-box: fill-box; transform-origin: center; opacity: 0; animation: oz-kivilcim 1.8s ease-out infinite; }}
.oz-alev .kv2 {{ animation-delay: .6s; }} .oz-alev .kv3 {{ animation-delay: 1.2s; }}
.oz-alev.sonuk {{ opacity: .92; }}  /* seri yokken de yanar, ama daha sakin ve kıvılcımsız */
.oz-alev.sonuk .dis {{ animation-duration: 2.4s; }} .oz-alev.sonuk .orta {{ animation-duration: 2s; }}
.oz-alev.sonuk .ic {{ animation-duration: 1.6s; }} .oz-alev.sonuk .kv {{ display: none; }}
@keyframes oz-titre1 {{ 0%,100% {{ transform: scale(1,1) skewX(0); }} 25% {{ transform: scale(.95,1.07) skewX(-4deg); }}
  55% {{ transform: scale(1.04,.96) skewX(3deg); }} 80% {{ transform: scale(.97,1.05) skewX(-2deg); }} }}
@keyframes oz-titre2 {{ 0%,100% {{ transform: scale(1,1) skewX(0); }} 30% {{ transform: scale(.93,1.1) skewX(4deg); }}
  65% {{ transform: scale(1.05,.94) skewX(-3deg); }} }}
@keyframes oz-titre3 {{ 0%,100% {{ transform: scale(1,1); }} 40% {{ transform: scale(.9,1.14); }} 70% {{ transform: scale(1.06,.92); }} }}
@keyframes oz-isik {{ 0%,100% {{ transform: scale(1); opacity: .55; }} 50% {{ transform: scale(1.18); opacity: .85; }} }}
@keyframes oz-kivilcim {{ 0% {{ transform: translate(0,0) scale(1); opacity: 0; }} 15% {{ opacity: 1; }}
  100% {{ transform: translate(3px,-16px) scale(.3); opacity: 0; }} }}
.oz-rozet {{ animation: oz-don 4.5s ease-in-out infinite; transform-style: preserve-3d; }}
.oz-rozet .parilti {{ animation: oz-parla 4.5s ease-in-out infinite; }}
.oz-rozet-golge {{ transform-box: fill-box; transform-origin: center; animation: oz-golge 4.5s ease-in-out infinite; }}
@keyframes oz-don {{ 0%,50% {{ transform: rotateY(0) translateY(0); }} 60% {{ transform: rotateY(0) translateY(-4px); }}
  82% {{ transform: rotateY(360deg) translateY(-4px); }} 92%,100% {{ transform: rotateY(360deg) translateY(0); }} }}
@keyframes oz-parla {{ 0%,20% {{ transform: translateX(-30px); }} 40%,100% {{ transform: translateX(36px); }} }}
@keyframes oz-golge {{ 0%,50%,92%,100% {{ transform: scale(1); opacity: .35; }} 60%,82% {{ transform: scale(.7); opacity: .18; }} }}
.oz-kupa .govde {{ transform-box: view-box; transform-origin: 50% 92%; animation: oz-salla 3.6s ease-in-out infinite; }}
.oz-kupa .parilti {{ animation: oz-parla2 3.6s ease-in-out infinite; }}
@keyframes oz-salla {{ 0%,60%,100% {{ transform: rotate(0); }} 68% {{ transform: rotate(-8deg); }} 76% {{ transform: rotate(6deg); }}
  84% {{ transform: rotate(-3deg); }} 92% {{ transform: rotate(1.5deg); }} }}
@keyframes oz-parla2 {{ 0%,15% {{ transform: translateX(-26px); }} 40%,100% {{ transform: translateX(30px); }} }}
@media (prefers-reduced-motion: reduce) {{ .ozet-kart .ikon svg, .ozet-kart .ikon svg * {{ animation: none !important; }} }}
.ozet-kart b {{ display: block; font-size: 1.55rem; line-height: 1.1; font-weight: 800; color: var(--murekkep); }}
.ozet-kart span {{ display: block; font-size: 0.8rem; font-weight: 700; letter-spacing: .03em; color: var(--soluk);
                   text-transform: uppercase; }}
.ozet-kart small {{ display: block; font-size: 0.8rem; color: var(--soluk); margin-top: 0.1rem; }}
.mini-rozetler {{ display: flex; gap: 3px; margin-top: 0.35rem; }}
.mini-rozetler svg {{ width: 18px; height: 20px; }}
/* Özet kartlarının altındaki "Rozetler | Haftalık lig" seçimi: sağa yaslı */
.st-key-ozet_secim {{ align-items: flex-end; margin-top: -0.3rem; }}
/* Kenar çubuğundaki hesap düğmesi (isme tıklayınca hesap penceresi): düz, sola yaslı */
[data-testid="stSidebar"] [data-testid="stPopover"] button {{ justify-content: flex-start; }}
/* Kenar çubuğu markası */
.marka {{ display: flex; align-items: center; gap: 0.65rem; margin: -0.6rem 0 1rem; }}
.marka svg {{ width: 36px; height: 36px; flex: none; border-radius: 10px; }}
.marka b {{ display: block; font-size: 1.05rem; font-weight: 800; color: var(--murekkep); line-height: 1.15; }}
.marka small {{ display: block; font-size: 0.72rem; color: var(--soluk); }}
/* Seans sayfası yol çubuğu (breadcrumb) */
/* Hap şeklinde kutu: bağlantılar vurgu renginde, ayraçlar soluk, bulunulan sayfa kalın */
.st-key-yol_cubugu {{ width: fit-content !important; max-width: 100%; align-items: center !important; gap: 0.5rem !important;
                     padding: 0.4rem 1rem !important; margin-bottom: 0.4rem; border-radius: 999px;
                     background: var(--yuzey); border: 1px solid var(--cizgi); }}
.st-key-yol_cubugu > div {{ width: auto !important; flex: 0 0 auto !important; }}
.st-key-yol_cubugu [data-testid="stMarkdown"], .st-key-yol_cubugu [data-testid="stMarkdownContainer"] {{ margin: 0 !important; }}
.st-key-yol_cubugu [data-testid="stMarkdownContainer"] p,
.st-key-yol_gecmis button > div, .st-key-yol_gun button > div, .st-key-yol_genel button > div,
.st-key-geri_pano button > div {{ margin: 0; height: 26px; display: flex; align-items: center; }}
/* Geri dönüş bağlantıları (yol çubuğu ve "Sporcularım") aynı görünür: vurgu renginde, kalın, üzerine gelince altı çizili */
.st-key-yol_gecmis button, .st-key-yol_gun button, .st-key-yol_genel button,
.st-key-geri_pano button {{ padding: 0 !important; min-height: 0; color: var(--vurgu) !important; }}
.st-key-yol_gecmis button:hover p, .st-key-yol_gun button:hover p, .st-key-yol_genel button:hover p,
.st-key-geri_pano button:hover p {{ text-decoration: underline; text-underline-offset: 3px; }}
.st-key-yol_gecmis button p, .st-key-yol_gun button p, .st-key-yol_genel button p,
.st-key-geri_pano button p {{ font-size: 0.95rem; font-weight: 700; line-height: 1; }}
/* Seans işlemleri (PDF rapor, Veriyi indir, Sil): düğmeler yazılarına göre genişlesin, sıkışıp kesilmesin;
   dar ekranda alt satıra geçsin */
.st-key-seans_islemleri {{ flex-wrap: wrap !important; }}
.st-key-seans_islemleri > div {{ width: auto !important; flex: 0 0 auto !important; }}
/* Düğme yazıları "Veriyi in…", "Sea…" gibi kesilmesin: Streamlit yazı kutusunu daraltıp üç nokta koyuyordu
   (yazı tipimiz varsayılandan geniş olduğu için). Yazı kutusu daralmaz, düğme yazıya göre genişler. */
button [data-testid="stMarkdownContainer"], button span:has(> [data-testid="stMarkdownContainer"]) {{
  flex-shrink: 0 !important; }}
.yol-ayrac {{ color: var(--soluk); font-size: 1.15rem; font-weight: 700; line-height: 1; }}
.yol-son {{ color: var(--murekkep); font-size: 0.95rem; font-weight: 800; line-height: 1; }}
.yol-ayrac + .yol-son {{ margin-left: 0.5rem; }}
/* Kenar çubuğunun tepesindeki ev simgesi: akıştan çıkıp kapatma (<<) düğmesinin hizasına, sola oturur */
.st-key-ev_dugme {{ position: absolute; top: 15px; left: 1.25rem; width: auto !important; z-index: 3; }}
.st-key-ev_dugme button {{ min-height: 0 !important; width: 2rem; height: 1.85rem; padding: 0 !important; border: none !important;
    background: transparent !important; box-shadow: none !important; color: var(--soluk) !important; border-radius: 8px !important;
    transition: background .15s, color .15s; }}
.st-key-ev_dugme button span[data-testid="stIconMaterial"] {{ font-size: 1.35rem; }}
.st-key-ev_dugme button:hover:not(:disabled) {{ background: var(--vurgu-zemin) !important; color: var(--vurgu) !important; }}
.st-key-ev_dugme button:disabled {{ opacity: 0.4; }}
/* Sol menü: düz, sola yaslı gezinme öğeleri; seçili sayfa vurgulu */
.st-key-menu {{ gap: 0.45rem; margin: 0.2rem 0 0.4rem; }}
.st-key-menu button {{ justify-content: flex-start !important; border: none !important; background: transparent !important;
                       color: var(--murekkep) !important; padding: 0.5rem 0.75rem !important; min-height: 2.5rem;
                       border-radius: 10px !important; box-shadow: none !important; }}
.st-key-menu button > div {{ justify-content: flex-start !important; width: 100%; gap: 0.7rem; }}
.st-key-menu button p {{ font-size: 0.95rem; font-weight: 600; }}
/* Her sayfanın kendi rengi (--m-renk). Her öğe yalnız çerçeveli ayrı bir kart, sağda ok;
   simge 3B kutuda: sol üstten ışık alan renk geçişi, üstte parlama, altta kalınlık kenarı ve gölge.
   Seçili sayfada kart çerçevesi sayfa renginde, simge kutusu dolu; fareyle üzerine gelince kart hafifçe kalkar. */
/* Simge kutuları canlı renklerde (iki temada da aynı): mavi, camgöbeği, turuncu, mor, yeşil */
.st-key-menu_ana, .st-key-menu_sporcular {{ --m-renk: #3D7BFF; }}
.st-key-menu_gecmis {{ --m-renk: #00ADD0; }}
.st-key-menu_rozetler {{ --m-renk: #FF8A1F; }}
.st-key-menu_lig {{ --m-renk: #8B5CF6; }}
.st-key-menu_davet {{ --m-renk: #22B455; }}
.st-key-menu button {{ border: 1px solid color-mix(in srgb, var(--soluk) 32%, transparent) !important;
                       box-shadow: 0 2px 0 color-mix(in srgb, var(--soluk) 16%, transparent) !important;
                       transition: background .18s, box-shadow .18s, transform .18s, border-color .18s; }}
.st-key-menu button > div {{ flex: 1; }}
.st-key-menu button::after {{ content: ""; flex: none; width: 0.95rem; height: 0.95rem; margin-left: 0.4rem;
    background: var(--soluk); -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m9 6 6 6-6 6'/%3E%3C/svg%3E") center / contain no-repeat; mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m9 6 6 6-6 6'/%3E%3C/svg%3E") center / contain no-repeat;
    transition: transform .18s; }}
.st-key-menu button span[data-testid="stIconMaterial"] {{
    position: relative; display: grid; place-items: center; flex: none; width: 1.85rem; height: 1.85rem; border-radius: 9px;
    font-size: 1.1rem; color: #fff; text-shadow: 0 1px 1px rgba(0,0,0,.3);
    background: linear-gradient(145deg, color-mix(in srgb, var(--m-renk, var(--soluk)) 60%, #fff),
                                        var(--m-renk, var(--soluk)) 55%, color-mix(in srgb, var(--m-renk, var(--soluk)) 78%, #000));
    box-shadow: 0 2px 0 color-mix(in srgb, var(--m-renk, var(--soluk)) 70%, #000),
                0 4px 8px color-mix(in srgb, var(--m-renk, var(--soluk)) 35%, transparent),
                inset 0 1px 0 rgba(255,255,255,.5);
    transform: perspective(90px) rotateX(6deg); transition: transform .18s ease, box-shadow .18s; }}
.st-key-menu button span[data-testid="stIconMaterial"]::after {{ content: ""; position: absolute; left: 3px; right: 3px; top: 2px;
    height: 46%; border-radius: 7px 7px 10px 10px; pointer-events: none;
    background: linear-gradient(rgba(255,255,255,.5), rgba(255,255,255,0)); }}
.st-key-menu button:hover:not(:disabled) {{ background: color-mix(in srgb, var(--yuzey) 45%, transparent) !important;
    border-color: color-mix(in srgb, var(--m-renk, var(--vurgu)) 45%, transparent) !important; transform: translateY(-1px);
    box-shadow: 0 3px 0 color-mix(in srgb, var(--m-renk, var(--vurgu)) 22%, transparent) !important; }}
.st-key-menu button:hover:not(:disabled) span[data-testid="stIconMaterial"] {{ transform: perspective(90px) rotateX(0deg) translateY(-1px) scale(1.08); }}
.st-key-menu button:hover:not(:disabled)::after {{ transform: translateX(2px); }}
.st-key-menu button[kind="primary"] {{ background: var(--yuzey) !important; color: var(--m-renk, var(--vurgu)) !important;
    border-color: var(--m-renk, var(--vurgu)) !important;
    box-shadow: 0 2px 0 color-mix(in srgb, var(--m-renk, var(--vurgu)) 40%, transparent) !important; }}
.st-key-menu button[kind="primary"]:hover {{ background: var(--yuzey) !important; }}
.st-key-menu button[kind="primary"]::after {{ background: var(--m-renk, var(--vurgu)); }}
.st-key-menu button[kind="primary"] span[data-testid="stIconMaterial"] {{ transform: perspective(90px) rotateX(6deg) scale(1.06);
    box-shadow: 0 2px 0 color-mix(in srgb, var(--m-renk, var(--vurgu)) 70%, #000),
                0 5px 14px color-mix(in srgb, var(--m-renk, var(--vurgu)) 55%, transparent), inset 0 1px 0 rgba(255,255,255,.5); }}
@media (prefers-reduced-motion: reduce) {{ .st-key-menu button, .st-key-menu button span[data-testid="stIconMaterial"],
    .st-key-menu button::after {{ transition: none; }} .st-key-menu button:hover {{ transform: none; }} }}
.st-key-menu button:disabled {{ opacity: 0.45; }}
/* Sayfa başlığı */
.sayfa-baslik {{ margin: 0.2rem 0 1rem; }}
.sayfa-baslik h2 {{ font-size: 1.6rem; font-weight: 800; margin: 0; padding: 0; color: var(--murekkep); }}
.sayfa-baslik p {{ color: var(--soluk); margin: 0.25rem 0 0; font-size: 0.95rem; }}
/* Seans takvimi */
.ay-adi {{ text-align: center; font-size: 1.15rem; font-weight: 800; color: var(--murekkep); margin: 0; }}
.takvim {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; margin-top: 0.6rem; }}
.tk-bas {{ text-align: center; font-size: 0.72rem; font-weight: 700; letter-spacing: .05em; color: var(--soluk);
           text-transform: uppercase; padding-bottom: 0.2rem; }}
.tk-gun {{ min-height: 74px; border-radius: 12px; border: 1px solid var(--cizgi); background: var(--yuzey);
           padding: 0.4rem 0.5rem; display: flex; flex-direction: column; gap: 0.1rem; }}
.tk-gun.bos {{ background: transparent; border-color: transparent; }}
.tk-gun b {{ font-size: 0.85rem; color: var(--soluk); font-weight: 700; }}
.tk-gun small {{ font-size: 0.7rem; color: var(--murekkep); margin-top: auto; }}
.tk-gun em {{ font-style: normal; font-size: 0.95rem; font-weight: 800; }}
.tk-gun.iyi {{ background: rgba(88,204,2,.14); border-color: rgba(88,204,2,.55); }}
.tk-gun.iyi em {{ color: #3FA001; }}
.tk-gun.orta {{ background: rgba(255,150,0,.14); border-color: rgba(255,150,0,.55); }}
.tk-gun.orta em {{ color: #E07E00; }}
.tk-gun.zayif {{ background: rgba(255,75,75,.13); border-color: rgba(255,75,75,.5); }}
.tk-gun.zayif em {{ color: #E03E3E; }}
.tk-gun.iyi b, .tk-gun.orta b, .tk-gun.zayif b {{ color: var(--murekkep); }}
.tk-gun.bugun {{ box-shadow: 0 0 0 2px var(--vurgu); }}
.tk-gun.bugun b {{ color: var(--vurgu); }}
.tk-lejant {{ display: flex; gap: 1rem; flex-wrap: wrap; justify-content: flex-end; margin-top: 0.5rem;
              font-size: 0.75rem; color: var(--soluk); }}
.tk-lejant i {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 0.35rem; }}
.tk-lejant i.iyi {{ background: #58CC02; }} .tk-lejant i.orta {{ background: #FF9600; }} .tk-lejant i.zayif {{ background: #FF4B4B; }}
.tk-lejant i.planli {{ border: 1.5px dashed var(--vurgu); }} .tk-lejant i.kacti {{ border: 1.5px dashed #FF4B4B; }}
/* Tıklanabilir takvim: her gün bir düğme (st-key-tk-<gün>-<durum>[-sec][-bugun]) */
.st-key-takvim {{ gap: 6px; }}
.st-key-takvim [data-testid="stHorizontalBlock"] {{ gap: 6px; }}
[class*="st-key-tk-"] button {{ width: 100%; min-height: 78px; padding: 0.4rem 0.55rem !important; border-radius: 12px !important;
    align-items: flex-start !important; justify-content: flex-start !important; text-align: left;
    background: var(--yuzey) !important; border: 1px solid var(--cizgi) !important; }}
[class*="st-key-tk-"] button > div {{ justify-content: flex-start !important; align-items: flex-start; width: 100%; }}
[class*="st-key-tk-"] button p {{ font-size: 0.72rem; line-height: 1.35; margin: 0; color: var(--murekkep); }}
[class*="st-key-tk-"] button p strong {{ font-size: 0.88rem; }}
[class*="st-key-tk-"] button:hover {{ border-color: var(--vurgu) !important; }}
[class*="st-key-tk-"][class*="-iyi"] button {{ background: rgba(88,204,2,.14) !important; border-color: rgba(88,204,2,.55) !important; }}
[class*="st-key-tk-"][class*="-orta"] button {{ background: rgba(255,150,0,.14) !important; border-color: rgba(255,150,0,.55) !important; }}
[class*="st-key-tk-"][class*="-zayif"] button {{ background: rgba(255,75,75,.13) !important; border-color: rgba(255,75,75,.5) !important; }}
[class*="st-key-tk-"][class*="-planli"] button {{ border: 1.5px dashed var(--vurgu) !important; }}
[class*="st-key-tk-"][class*="-kacti"] button {{ border: 1.5px dashed rgba(255,75,75,.7) !important; }}
[class*="st-key-tk-"][class*="-bugun"] button p strong {{ color: var(--vurgu); }}
[class*="st-key-tk-"][class*="-sec"] button {{ box-shadow: 0 0 0 2px var(--vurgu) !important; }}
.tk-bas {{ text-align: center; white-space: nowrap; line-height: 1.6; margin: 0 0 0.45rem; padding: 0; }}
/* Takvim başlık satırı: ilk haftanın kutuları gün adlarının üstüne binmesin */
.st-key-takvim [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
.st-key-takvim [data-testid="stElementContainer"]:has(.tk-bas) {{ margin-bottom: 0.2rem; }}
/* Sporcu: "Sıradaki" kartı */
.st-key-bugun_basla {{ border: 2px solid var(--cizgi) !important; background: var(--yuzey) !important; border-radius: 16px !important; }}
.basla-kart {{ display: flex; flex-direction: column; gap: 2px; padding: 0.25rem 0.4rem; }}
.basla-kart span {{ display: block; font-size: 0.8rem; font-weight: 700; letter-spacing: .03em; text-transform: uppercase;
                    color: var(--soluk); }}
.basla-kart b {{ display: block; font-size: 1.4rem; line-height: 1.2; font-weight: 800; color: var(--murekkep); }}
.basla-kart small {{ color: var(--soluk); font-size: 0.82rem; }}
/* Seçili gün paneli */
.gun-panel-baslik {{ display: flex; align-items: baseline; gap: 0.6rem; margin: 1.2rem 0 0.6rem; }}
.gun-panel-baslik b {{ font-size: 1.2rem; font-weight: 800; color: var(--murekkep); }}
.gun-panel-baslik span {{ color: var(--soluk); font-size: 0.9rem; }}
.gun-plan {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 0.5rem; margin-bottom: 0.9rem; }}
/* Haftalık plan kartı (Antrenman sayfası) */
.plan-kart {{ border: 2px solid var(--cizgi); border-radius: 16px; background: var(--yuzey); padding: 1rem 1.1rem;
              margin: 0.2rem 0 1rem; }}
.plan-ust {{ display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.9rem; }}
.plan-ust span {{ display: block; font-size: 0.72rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                  color: var(--soluk); }}
.plan-ust b {{ display: block; font-size: 1.15rem; font-weight: 800; color: var(--murekkep); margin-top: 0.1rem; }}
.plan-ust small {{ display: block; font-size: 0.85rem; color: var(--soluk); margin-top: 0.15rem; }}
.plan-cubuk {{ flex: 0 1 280px; height: 12px; border-radius: 6px; background: var(--cizgi); overflow: hidden; }}
.plan-cubuk i {{ display: block; height: 100%; border-radius: 6px; background: #58CC02; }}
.plan-hafta {{ display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 0.45rem; }}
.plan-gun {{ border: 1px solid var(--cizgi); border-radius: 12px; padding: 0.5rem; min-height: 96px;
             display: flex; flex-direction: column; gap: 0.3rem; background: var(--zemin); }}
.plan-gun.bugun {{ border: 2px solid var(--vurgu); background: var(--vurgu-zemin); }}
.plan-gun.gecmis {{ opacity: 0.75; }}
.plan-tarih {{ display: flex; align-items: baseline; justify-content: space-between; }}
.plan-tarih span {{ font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--soluk); letter-spacing: .04em; }}
.plan-tarih b {{ font-size: 0.95rem; color: var(--murekkep); }}
.plan-gun.bugun .plan-tarih span, .plan-gun.bugun .plan-tarih b {{ color: var(--vurgu); }}
.plan-egz {{ position: relative; border-radius: 8px; padding: 0.3rem 1.7rem 0.3rem 0.45rem; background: var(--yuzey);
             border: 1px solid var(--cizgi); }}
.plan-egz b {{ display: block; font-size: 0.74rem; color: var(--murekkep); line-height: 1.2; overflow: hidden;
               text-overflow: ellipsis; white-space: nowrap; }}
.plan-egz small {{ display: block; font-size: 0.68rem; color: var(--soluk); }}
.plan-egz em {{ position: absolute; right: 0.4rem; top: 50%; transform: translateY(-50%); font-style: normal;
                font-size: 0.66rem; font-weight: 800; color: var(--soluk); }}
.plan-egz.genis {{ padding: 0.6rem 6.5rem 0.6rem 0.8rem; border-radius: 12px; }}
.plan-egz.genis b {{ font-size: 0.95rem; }}
.plan-egz.genis small {{ font-size: 0.8rem; }}
.plan-egz.genis em {{ font-size: 0.8rem; right: 0.8rem; }}
.plan-egz.tamam {{ border-color: rgba(88,204,2,.6); background: rgba(88,204,2,.12); }}
.plan-egz.tamam em {{ color: #3FA001; font-size: 0.85rem; }}
.plan-egz.eksik {{ border-color: var(--vurgu); }}
.plan-egz.eksik em {{ color: var(--vurgu); }}
.plan-egz.kacti {{ border-style: dashed; border-color: rgba(255,75,75,.6); }}
.plan-egz.kacti em {{ color: #E03E3E; }}
.plan-dinlenme {{ margin: auto 0; text-align: center; font-size: 0.72rem; color: var(--soluk); font-style: italic; }}
.kart .rozet.bugun, .rozet.bugun {{ background: var(--vurgu) !important; color: #fff !important; }}
/* Kenar çubuğu: fizyoterapist bilgisi */
/* Kenar çubuğu profil kartı: sağda dişli kutusu (ayarlar olduğu anlaşılsın); fareyle üzerine gelince dişli döner */
.st-key-profil_kutu {{ position: relative; gap: 0; }}
.st-key-profil_kutu .st-key-profil_dugme button {{ padding-right: 2.9rem !important; }}
.st-key-profil_kutu [data-testid="stElementContainer"]:has(.profil-disli) {{ position: absolute; right: 0.6rem; top: 50%;
    transform: translateY(-50%); width: auto !important; pointer-events: none; }}
.profil-disli {{ display: grid; place-items: center; width: 1.8rem; height: 1.8rem; border-radius: 8px;
                 background: var(--vurgu-zemin); color: var(--vurgu); }}
.profil-disli svg {{ width: 1.1rem; height: 1.1rem; transition: transform .5s ease; }}
.st-key-profil_kutu:has(button:hover:not(:disabled)) .profil-disli svg {{ transform: rotate(90deg); }}
.st-key-profil_kutu:has(button:disabled) .profil-disli {{ opacity: .45; }}
@media (prefers-reduced-motion: reduce) {{ .profil-disli svg {{ transition: none; }} }}
/* Kenar çubuğu: spor hocası kartı (bağlı değilken kesik çizgili davet kutusu, bağlıyken kişi kartı) */
.hoca-davet {{ border: 1.5px dashed color-mix(in srgb, var(--vurgu) 45%, var(--cizgi)); border-radius: 12px;
               background: color-mix(in srgb, var(--vurgu-zemin) 55%, transparent); padding: 0.75rem 0.7rem;
               margin: 0.2rem 0 0.6rem; text-align: center; }}
.hoca-davet > svg {{ width: 1.6rem; height: 1.6rem; color: var(--vurgu); }}
.hoca-davet b {{ display: block; font-size: 0.9rem; color: var(--murekkep); margin-top: 0.15rem; }}
.hoca-davet small {{ display: block; font-size: 0.78rem; color: var(--soluk); margin-top: 0.1rem; line-height: 1.35; }}
.hoca-ad {{ display: inline-flex; align-items: center; gap: 0.3rem; margin-top: 0.45rem; padding: 0.2rem 0.55rem;
            font-size: 0.8rem; font-weight: 700; color: var(--vurgu); background: var(--yuzey); border-radius: 8px;
            border: 1px solid color-mix(in srgb, var(--vurgu) 30%, var(--cizgi)); cursor: var(--imlec-el) !important;
            transition: background .15s; user-select: none; }}
.hoca-ad:hover {{ background: var(--vurgu-zemin); }}
.hoca-ad:focus-visible {{ outline: 2px solid var(--vurgu); outline-offset: 2px; }}
.hoca-ad svg {{ width: 0.85rem; height: 0.85rem; }}
.hoca-ad.kopyalandi {{ color: var(--yesil); border-color: var(--yesil); }}
.hoca-bagli {{ display: flex; align-items: center; gap: 0.6rem; border: 1px solid var(--cizgi); border-radius: 12px;
               background: color-mix(in srgb, var(--yuzey) 55%, transparent); padding: 0.5rem 0.7rem; margin: 0.2rem 0 0.6rem; }}
.hoca-bagli b {{ display: block; font-size: 0.9rem; color: var(--murekkep); }}
.hoca-bagli small {{ display: block; font-size: 0.76rem; color: var(--soluk); }}
.hoca-av {{ position: relative; flex: none; width: 2.1rem; height: 2.1rem; border-radius: 50%; display: grid; place-items: center;
            background: linear-gradient(135deg, var(--su), var(--vurgu)); color: #fff; font-size: 0.8rem; font-weight: 700; }}
.hoca-av i {{ position: absolute; right: -1px; bottom: -1px; width: 0.6rem; height: 0.6rem; border-radius: 50%;
              background: var(--yesil); border: 2px solid var(--yuzey); }}
/* "Hocanı seç" sayfası: fotoğraflı hoca kartları */
.hoca-secim {{ display: flex; flex-direction: column; align-items: center; text-align: center; padding: 0.4rem 0 0.2rem; }}
.hs-av {{ width: 5.5rem; height: 5.5rem; border-radius: 50%; display: grid; place-items: center; margin-bottom: 0.6rem;
          background: linear-gradient(135deg, var(--su), var(--vurgu)) center/cover no-repeat; color: #fff;
          font-size: 1.7rem; font-weight: 800; box-shadow: 0 0 0 4px var(--yuzey), 0 0 0 5px var(--cizgi); }}
.hs-av[style] {{ background-size: cover; }}
.hoca-secim b {{ font-size: 1.05rem; color: var(--murekkep); }}
.hoca-secim small {{ font-size: 0.82rem; color: var(--soluk); }}
.hs-sayi {{ margin-top: 0.45rem; font-size: 0.75rem; font-weight: 700; color: var(--vurgu); background: var(--vurgu-zemin);
            border-radius: 999px; padding: 0.15rem 0.6rem; }}
.hs-etiket {{ margin-top: 0.4rem; font-style: normal; font-size: 0.75rem; font-weight: 700; color: var(--amber);
              background: var(--amber-zemin); border-radius: 999px; padding: 0.15rem 0.6rem; }}
[class*="st-key-hoca_kart_"]:has(.hs-etiket) {{ border-color: var(--amber) !important; }}
/* Çıkış: kenar çubuğunun sol alt köşesi. Kenar çubuğu içeriği tam boy sütun olur, düğme margin-top:auto ile en alta
   itilir; içerik uzunsa menünün altında akışta kalır. Fareyle üzerine gelince kırmızıya döner. */
[data-testid="stSidebarContent"] {{ display: flex; flex-direction: column; }}
[data-testid="stSidebarUserContent"] {{ flex: 1 0 auto; display: flex; flex-direction: column; padding-bottom: 0.9rem; }}
[data-testid="stSidebarUserContent"] > div {{ flex: 1 0 auto; display: flex; flex-direction: column; }}
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {{ flex: 1 0 auto; }}
[data-testid="stSidebar"] .st-key-cikis_dugme {{ margin-top: auto; padding-top: 0.8rem; width: auto !important; align-self: flex-start; }}
.st-key-cikis_dugme button {{ border: none !important; background: transparent !important; box-shadow: none !important;
    color: var(--soluk) !important; padding: 0.35rem 0.6rem !important; min-height: 0 !important; border-radius: 9px !important;
    transition: background .15s, color .15s; }}
.st-key-cikis_dugme button p {{ font-size: 0.88rem; font-weight: 600; }}
.st-key-cikis_dugme button:hover:not(:disabled) {{ color: #E5484D !important;
    background: color-mix(in srgb, #E5484D 12%, transparent) !important; }}
/* Profilim sayfası */
.st-key-foto_yukle [data-testid="stFileUploaderDropzoneInstructions"],
[class*="st-key-ornek_yukle_"] [data-testid="stFileUploaderDropzoneInstructions"] {{ display: none; }}  /* "200MB per file": sınır etikette yazıyor */
/* Hocanın egzersiz talimatı (sporcu ekranı) */
.talimat {{ border-left: 4px solid var(--vurgu); background: var(--yuzey); border-radius: 10px; padding: 0.6rem 0.85rem;
            margin: 0.2rem 0 0.9rem; font-size: 0.92rem; color: var(--murekkep); }}
.talimat span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                 color: var(--soluk); margin-bottom: 0.15rem; }}
/* Sporcularım panosu: satır düğmeleri ve "yeni" etiketi */
[class*="st-key-pano_satir_"] button {{ padding-left: 0.4rem; padding-right: 0.4rem; }}
.etiket.yeni {{ background: var(--vurgu); color: #fff; }}
/* Streamlit'in İngilizce "Press Enter to apply" ipucu gizlensin (arama yazdıkça çalışıyor) */
[data-testid="InputInstructions"] {{ display: none !important; }}
.pano-neden {{ display: block; font-size: 0.74rem; color: #E5484D; margin-top: 0.15rem; }}
/* Hocanın sporcu sayfaları: başlık, özet sayılar, bildirimler */
.sporcu-baslik {{ display: flex; align-items: center; gap: 0.9rem; margin: 0 0 0.2rem; }}
.sporcu-baslik i {{ width: 52px; height: 52px; border-radius: 50%; background: var(--vurgu); color: #fff; font-style: normal;
                    font-weight: 800; font-size: 1.1rem; display: flex; align-items: center; justify-content: center; }}
.sporcu-baslik b {{ display: block; font-size: 1.55rem; line-height: 1.2; color: var(--murekkep); }}
.sporcu-baslik small {{ color: var(--soluk); font-size: 0.85rem; }}
.st-key-sporcu_sekme {{ margin: 0.4rem 0 1rem; }}
.ayar-hucre small {{ display: block; font-size: 0.74rem; color: var(--soluk); margin-top: 0.15rem; font-weight: 500; }}
.genel-izgara {{ margin-bottom: 1rem; }}
.kutu-baslik {{ font-size: 0.72rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; color: var(--soluk);
                margin-bottom: 0.3rem; }}
/* Genel bakış · Bildirimler kutusu */
.st-key-bildirim_kutu {{ border-left: 4px solid var(--vurgu) !important; }}
.bildirim-baslik {{ display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.4rem; }}
.bildirim-baslik .material-symbols-rounded {{ font-family: 'Material Symbols Rounded' !important; font-size: 1.35rem;
    color: var(--vurgu); line-height: 1; }}
.bildirim-baslik b {{ font-size: 1.1rem; color: var(--murekkep); }}
.bildirim-sayi {{ font-style: normal; font-size: 0.75rem; font-weight: 800; color: #fff; background: var(--vurgu);
                  border-radius: 999px; padding: 0.05rem 0.5rem; }}
.bildirim-baslik small {{ flex-basis: 100%; color: var(--soluk); font-size: 0.8rem; }}
.bildirim-bos {{ color: var(--soluk); font-size: 0.9rem; margin: 0.3rem 0; }}
[class*="st-key-bildirim_"]:not(.st-key-bildirim_kutu):not(.st-key-bildirim_liste) {{
    border-bottom: 1px solid var(--cizgi); padding: 0.15rem 0.2rem; }}
[class*="st-key-bildirim_ac_"] button {{ min-height: 2rem; padding: 0.15rem 0.6rem; }}
.st-key-bildirim_liste [data-testid="stVerticalBlock"] {{ gap: 0.2rem; }}
[class*="st-key-bildirim_"]:not(.st-key-bildirim_kutu):not(.st-key-bildirim_liste):last-child {{ border-bottom: none; }}
.bildirim-satir {{ font-size: 0.9rem; color: var(--murekkep); }}
.bildirim-ust {{ display: flex; align-items: center; flex-wrap: wrap; gap: 0.4rem; }}
.bildirim-zaman {{ color: var(--soluk); font-size: 0.8rem; }}
.bildirim-satir small {{ display: block; color: var(--soluk); margin-top: 0.2rem; font-style: italic; }}
/* Sonuç sayfası işlem satırı */
.st-key-seans_islemleri {{ margin: -0.3rem 0 0.9rem; }}
.st-key-seans_islemleri button {{ min-width: max-content; }}
.st-key-seans_islemleri .stMarkdownEllipsis {{ overflow: visible; text-overflow: clip; }}
.st-key-profil_ust {{ padding: 0.6rem 0.4rem; }}
.st-key-avatar_buyuk {{ display: flex; justify-content: center; }}
.profil-ad b {{ display: block; font-size: 1.6rem; font-weight: 800; color: var(--murekkep); line-height: 1.2; }}
.profil-ad span {{ display: block; color: var(--soluk); font-size: 0.95rem; margin-top: 0.15rem; }}
.profil-ad small {{ display: inline-block; margin: 0.55rem 0 0.4rem; padding: 0.2rem 0.65rem; border-radius: 999px;
                    background: var(--vurgu-zemin); color: var(--vurgu); font-size: 0.82rem; font-weight: 600; }}
.foto-alt {{ text-align: center; color: var(--soluk); margin-top: 0.4rem; }}
[role="dialog"] [data-testid="stImage"] img {{ max-height: 68vh; width: auto !important; max-width: 100%;
                                              margin: 0 auto; display: block; border-radius: 16px; }}
/* Giriş ekranı */
.giris-tanitim {{ padding: 1rem 0.5rem 1rem 0; }}
.giris-tanitim > svg {{ width: 64px; height: 64px; border-radius: 18px; }}
.giris-tanitim h1 {{ font-size: 2.4rem; font-weight: 800; margin: 0.8rem 0 0.3rem; padding: 0; color: var(--murekkep); }}
.giris-alt {{ color: var(--soluk); font-size: 1.05rem; line-height: 1.5; margin: 0 0 1.6rem; max-width: 30rem; }}
.ozellikler {{ display: grid; gap: 1rem; }}
.ozellik {{ display: flex; gap: 0.9rem; align-items: flex-start; }}
.ozellik i {{ width: 42px; height: 42px; flex: none; border-radius: 12px; display: grid; place-items: center;
              background: var(--vurgu-zemin); color: var(--vurgu); }}
.ozellik i svg {{ width: 22px; height: 22px; }}
.ozellik b {{ display: block; color: var(--murekkep); font-size: 0.98rem; }}
.ozellik span {{ display: block; color: var(--soluk); font-size: 0.88rem; line-height: 1.4; }}
.giris-ekip {{ margin-top: 1.6rem; color: var(--soluk); font-size: 0.85rem; }}
/* Giriş ekranı: tam sayfa, sırayla değişen arka plan fotoğrafları (giris_arka_plan) */
.giris-arka {{ position: fixed; inset: 0; z-index: -1; overflow: hidden; background: var(--zemin); }}
.giris-foto {{ position: absolute; inset: 0; opacity: 0; background-size: cover; background-position: right center; }}
.giris-ortu {{ position: absolute; inset: 0; background: linear-gradient(90deg, var(--zemin) 0%, var(--zemin) 34%,
               color-mix(in srgb, var(--zemin) 85%, transparent) 44%, var(--foto-ortu) 62%); }}
.stApp:has(.giris-arka), .stApp:has(.giris-arka) [data-testid="stHeader"] {{ background: transparent; }}
body:has(.giris-arka) {{ background: var(--zemin); }}
/* Giriş ekranında tanıtım ve kart sayfanın dikey ortasında dursun (pencere kısaysa yukarıdan başlar, kaydırılır) */
.stMain:has(.giris-arka) .block-container {{ min-height: 100vh; display: flex; flex-direction: column;
                                             padding-top: 2rem; padding-bottom: 2rem; }}
.stMain:has(.giris-arka) .block-container > [data-testid="stVerticalBlock"] {{ justify-content: center; }}
@media (max-width: 760px) {{ .giris-ortu {{ background: color-mix(in srgb, var(--zemin) 80%, transparent); }} }}
@media (prefers-reduced-motion: reduce) {{ .giris-foto {{ animation: none !important; }} .giris-foto:first-child {{ opacity: 1; }} }}
.st-key-giris_karti {{ padding: 1.4rem 1.4rem 0.8rem !important; border-radius: 18px !important; background: var(--yuzey); }}
/* Kart zemini (yuzey) koyu temada Streamlit'in kutu rengiyle aynı; kutuları ayrıştır */
.st-key-giris_karti [data-testid="stTextInputRootElement"] {{ background: var(--girdi) !important; border: 1px solid var(--cizgi) !important; }}
.st-key-giris_karti [data-testid="stTextInputRootElement"] input {{ background: transparent !important; }}
.st-key-giris_karti [data-testid="stTextInputRootElement"]:focus-within {{ border-color: var(--vurgu) !important; }}
.giris-baslik b {{ display: block; font-size: 1.5rem; font-weight: 800; color: var(--murekkep); }}
.giris-baslik span {{ display: block; color: var(--soluk); font-size: 0.92rem; margin: 0.2rem 0 0.4rem; }}
/* Kamera kurulumu: bugünkü set rozeti */
.set-rozeti {{ display: inline-block; padding: 0.3rem 0.8rem; border-radius: 999px; font-size: 0.85rem; font-weight: 800;
               margin-bottom: 0.3rem; }}
.set-rozeti.bugun {{ background: var(--vurgu); color: #fff; }}
.set-rozeti.tamam {{ background: rgba(88,204,2,.15); color: #3FA001; }}
.set-rozeti.ekstra {{ background: var(--zemin); color: var(--soluk); border: 1px solid var(--cizgi); }}
/* Sonuç sayfası: spor hocasının notu */
.hoca-notu {{ border-left: 4px solid var(--vurgu); background: var(--vurgu-zemin); border-radius: 10px;
              padding: 0.7rem 1rem; margin: 0.2rem 0 1rem; }}
.hoca-notu span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                   color: var(--vurgu); }}
.hoca-notu p {{ margin: 0.25rem 0 0; color: var(--murekkep); }}
/* Boş durumlar */
.bos-durum {{ text-align: center; padding: 2.2rem 1rem; border: 2px dashed var(--cizgi); border-radius: 18px;
              color: var(--soluk); margin: 0.4rem 0 1rem; }}
.bos-durum svg {{ width: 64px; height: 64px; color: var(--vurgu); opacity: 0.85; }}
.bos-durum b {{ display: block; font-size: 1.15rem; color: var(--murekkep); margin-top: 0.6rem; }}
.bos-durum p {{ margin: 0.3rem auto 0; max-width: 460px; font-size: 0.92rem; }}
/* Sporcularım panosu */
.pano-bas {{ font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; color: var(--soluk); }}
[class*="st-key-pano_satir_"] {{ border: 1px solid var(--cizgi) !important; border-radius: 14px !important;
                                 background: var(--yuzey); padding: 0.55rem 0.9rem !important; }}
[class*="st-key-pano_satir_"][class*="-uyari"] {{ border-color: rgba(255,75,75,.6) !important; }}
/* Streamlit metin kutularına -1rem alt boşluk verir (paragraf boşluğunu dengelemek için); buradaki hücrelerde
   paragraf yok, bu yüzden içerik satırın dışına taşıyordu (çubuk ve kullanıcı adı alt kenarın altına kayıyordu) */
[class*="st-key-pano_satir_"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[class*="st-key-pano_satir_"] .pano-kisi small {{ display: block; }}
.pano-kisi {{ display: flex; align-items: center; gap: 0.6rem; }}
.pano-kisi i {{ width: 36px; height: 36px; border-radius: 50%; flex: none; display: grid; place-items: center; font-style: normal;
                font-weight: 800; font-size: 0.8rem; color: #fff; background: linear-gradient(135deg, var(--vurgu), #8B5CF6); }}
.pano-kisi b {{ display: block; color: var(--murekkep); font-size: 0.95rem; }}
.pano-kisi small {{ color: var(--soluk); font-size: 0.78rem; }}
.pano-hucre b {{ display: block; color: var(--murekkep); font-size: 0.95rem; }}
.pano-hucre small {{ display: block; color: var(--soluk); font-size: 0.75rem; }}
.pano-cubuk {{ height: 7px; border-radius: 4px; background: var(--cizgi); overflow: hidden; margin-top: 0.3rem; }}
.pano-cubuk i {{ display: block; height: 100%; border-radius: 4px; }}
.etiket {{ display: inline-block; padding: 0.15rem 0.55rem; border-radius: 999px; font-size: 0.75rem; font-weight: 700; }}
.etiket.kirmizi {{ background: rgba(255,75,75,.15); color: #E03E3E; }}
.etiket.turuncu {{ background: rgba(255,150,0,.15); color: #D07000; }}
.etiket.yesil {{ background: rgba(88,204,2,.15); color: #3FA001; }}
.etiket.gri {{ background: var(--zemin); color: var(--soluk); }}
/* Kutlama kartı (seans/set sonu) */
.kutlama {{ display: flex; align-items: center; gap: 1rem; padding: 1rem 1.2rem; border-radius: 16px; margin: 0 0 1rem;
            border: 2px solid var(--k); background: color-mix(in srgb, var(--k) 12%, var(--yuzey)); }}
.kutlama svg {{ width: 48px; height: 48px; flex: none; }}
.kutlama-metin {{ flex: 1; }}
.kutlama-metin b {{ display: block; font-size: 1.3rem; font-weight: 800; color: var(--murekkep); }}
.kutlama-metin span {{ color: var(--soluk); font-size: 0.92rem; }}
.kutlama-puan {{ text-align: center; padding: 0.4rem 0.9rem; border-radius: 12px; background: var(--yuzey); }}
.kutlama-puan b {{ display: block; font-size: 1.4rem; font-weight: 800; color: #E0A800; }}
.kutlama-puan span {{ font-size: 0.72rem; color: var(--soluk); text-transform: uppercase; letter-spacing: .04em; font-weight: 700; }}
/* Dinlenme ekranı */
.dinlenme-halka {{ position: relative; width: 220px; height: 220px; margin: 0.5rem auto; }}
.dinlenme-halka svg {{ width: 100%; height: 100%; transform: rotate(-90deg); }}
.dinlenme-halka circle {{ fill: none; stroke-width: 9; }}
.dinlenme-halka .iz {{ stroke: var(--cizgi); }}
.dinlenme-halka .dolu {{ stroke: var(--vurgu); stroke-linecap: round; transition: stroke-dashoffset 0.9s linear; }}
.dinlenme-halka > div {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center;
                         justify-content: center; }}
.dinlenme-halka b {{ font-size: 2.6rem; font-weight: 800; color: var(--murekkep); font-variant-numeric: tabular-nums; }}
.dinlenme-halka span {{ font-size: 0.85rem; color: var(--soluk); }}
.dinlenme-bilgi {{ margin-bottom: 0.8rem; }}
.dinlenme-bilgi b {{ display: block; font-size: 1.3rem; font-weight: 800; color: var(--murekkep); }}
.dinlenme-bilgi span {{ color: var(--soluk); font-size: 0.92rem; }}
/* Bağlantı isteği kartı (sporcunun sol menüsü) */
[class*="st-key-istek_kart_"] {{ border-color: var(--vurgu) !important; background: var(--vurgu-zemin); }}
.istek-baslik span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                      color: var(--vurgu); }}
.istek-baslik b {{ display: block; font-size: 0.95rem; color: var(--murekkep); margin-top: 0.1rem; }}
.istek-baslik small {{ display: block; font-size: 0.78rem; color: var(--soluk); line-height: 1.35; margin-top: 0.15rem; }}
/* Sporcunun zorlanma/ağrı bildirimi */
.geri-bildirim {{ border-radius: 14px; padding: 0.7rem 1rem; margin: 0.3rem 0 1rem; border: 1px solid var(--cizgi);
                  background: var(--yuzey); }}
.geri-bildirim > span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                         color: var(--soluk); }}
.geri-bildirim div {{ display: flex; gap: 0.6rem; flex-wrap: wrap; margin-top: 0.35rem; }}
.geri-bildirim div b {{ padding: 0.2rem 0.7rem; border-radius: 999px; background: var(--zemin); color: var(--murekkep);
                        font-size: 0.88rem; }}
.geri-bildirim p {{ margin: 0.5rem 0 0; color: var(--murekkep); font-style: italic; }}
.geri-bildirim.agri1 {{ border-color: rgba(255,150,0,.6); }}
.geri-bildirim.agri2 {{ border-color: rgba(255,75,75,.7); background: rgba(255,75,75,.08); }}
.geri-bildirim.agri2 div b:last-child {{ background: #FF4B4B; color: #fff; }}
/* Sporcunun ayar kutucukları */
.ayar-kutu {{ border: 2px solid var(--cizgi); border-radius: 16px; padding: 0.9rem 1rem 0.8rem; background: var(--yuzey);
              margin-bottom: 0.4rem; }}
.ayar-ust {{ display: flex; justify-content: space-between; align-items: center; gap: 0.6rem; flex-wrap: wrap;
             margin-bottom: 0.7rem; }}
.ayar-ust b {{ display: flex; align-items: center; gap: 0.45rem; color: var(--murekkep); font-size: 0.98rem; }}
.ayar-ust b svg {{ width: 16px; height: 16px; }}
.ayar-ust small {{ color: var(--soluk); font-size: 0.8rem; }}
.ayar-izgara {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 0.55rem; }}
.ayar-hucre {{ border-radius: 12px; background: var(--zemin); padding: 0.6rem 0.8rem; border: 1px solid var(--cizgi); }}
.ayar-hucre span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; color: var(--soluk);
                    text-transform: uppercase; }}
.ayar-hucre b {{ display: block; font-size: 1.25rem; font-weight: 800; color: var(--murekkep); margin-top: 0.15rem; }}
.ayar-hucre b em {{ font-style: normal; font-size: 0.85rem; font-weight: 600; color: var(--soluk); margin-left: 0.15rem; }}
.ayar-alt {{ color: var(--soluk); font-size: 0.8rem; margin-top: 0.65rem; }}
/* Haftalık lig */
.lig-ust {{ display: flex; justify-content: space-between; color: var(--soluk); font-size: 0.85rem; margin-bottom: 0.5rem; }}
.lig-satir {{ display: flex; align-items: center; gap: 0.7rem; padding: 0.55rem 0.7rem; border-radius: 10px;
              color: var(--murekkep); border: 1px solid transparent; }}
.lig-satir + .lig-satir {{ margin-top: 0.25rem; }}
.lig-satir.ben {{ background: var(--vurgu-zemin); border-color: var(--vurgu); }}
.lig-satir .sira {{ width: 2rem; text-align: center; font-weight: 700; font-size: 1.05rem; }}
.lig-satir .ad {{ flex: 1; }}
.lig-satir .ad small {{ display: block; color: var(--soluk); font-size: 0.78rem; }}
.lig-satir .puan {{ font-weight: 700; font-variant-numeric: tabular-nums; }}
.lig-satir .puan small {{ font-weight: 400; color: var(--soluk); }}

/* ---- Program kartları (sade) ---- */
.kart-canli {{ gap: 0.5rem; width: 100%; }}
.kart-sahne {{ position: relative; width: 100%; display: grid; place-items: center; padding: 0.5rem 0 0.2rem; }}
.kart-sahne .rozet {{ top: 0.2rem; right: 0.2rem; z-index: 1; }}
.kart-metin {{ margin-bottom: 0.6rem; }}
.kart-metin b {{ font-size: 1.1rem; }}
.kart-chip {{ display: inline-block; font-style: normal; font-weight: 700; font-size: 0.8rem; margin-top: 0.3rem;
              padding: 0.15rem 0.65rem; border-radius: 999px; background: color-mix(in srgb, var(--vurgu) 16%, transparent);
              color: var(--vurgu); }}
.kart.kart-oynat svg .durgun {{ display: none; }}
.kart.kart-oynat svg .hareketli {{ display: inline !important; }}

/* ---- Haftalık lig: podyum ---- */
.lig-ust {{ align-items: center; gap: 1rem; margin-bottom: 0.2rem; }}
.lig-sayac {{ background: var(--vurgu-zemin); color: var(--vurgu); border-radius: 999px; padding: 0.2rem 0.8rem;
              font-weight: 700; white-space: nowrap; }}
.podyum {{ display: flex; align-items: flex-end; justify-content: center; gap: 14px; margin: 1.3rem auto 1.5rem; max-width: 720px; }}
.podyum-kisi {{ flex: 1; display: flex; flex-direction: column; align-items: center; text-align: center; min-width: 0; }}
.podyum-kisi .tac {{ font-size: 1.8rem; line-height: 1; margin-bottom: -0.3rem; display: inline-block;
                     animation: sallan 2.6s ease-in-out infinite; filter: drop-shadow(0 3px 6px rgba(255, 200, 0, .55)); }}
@keyframes sallan {{ 0%, 100% {{ transform: rotate(-7deg); }} 50% {{ transform: rotate(7deg); }} }}
@media (prefers-reduced-motion: reduce) {{ .podyum-kisi .tac {{ animation: none; }} }}
.lig-avatar {{ display: grid; place-items: center; border-radius: 50%; color: #fff; font-style: normal; font-weight: 800;
               border: 3px solid var(--yuzey); box-shadow: 0 8px 16px -8px rgba(0, 0, 0, .55); flex: none; }}
.podyum-kisi b {{ margin-top: 0.5rem; font-size: 1rem; color: var(--murekkep); max-width: 100%;
                  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.podyum-kisi small {{ color: var(--soluk); font-size: 0.78rem; margin-bottom: 0.55rem; }}
.podyum-blok {{ width: 100%; border-radius: 14px 14px 4px 4px; display: flex; flex-direction: column; align-items: center;
                padding-top: 0.7rem; color: #fff; box-shadow: inset 0 3px 0 rgba(255, 255, 255, .38); }}
.podyum-blok span {{ font-size: 2.3rem; font-weight: 800; line-height: 1; text-shadow: 0 2px 0 rgba(0, 0, 0, .18); }}
.podyum-blok em {{ font-style: normal; font-weight: 700; font-size: 0.86rem; margin-top: 0.25rem; opacity: .96; }}
.podyum-kisi.ben .lig-avatar {{ box-shadow: 0 0 0 3px var(--vurgu); }}
.lig-liste {{ display: flex; flex-direction: column; gap: 0.4rem; }}
.lig-satir {{ background: var(--yuzey); border: 1px solid var(--cizgi); }}
.lig-satir .sira {{ color: var(--soluk); }}
.lig-cubuk {{ height: 6px; background: var(--cizgi); border-radius: 3px; overflow: hidden; margin-top: 0.4rem; }}
.lig-cubuk i {{ display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, var(--vurgu), #8B5CF6); }}

/* ---- Seans geçmişi takvimi ---- */
.st-key-takvim {{ gap: 8px; }}
.st-key-takvim [data-testid="stHorizontalBlock"] {{ gap: 8px; }}
.ay-adi {{ text-align: left; font-size: 1.5rem; font-weight: 800; letter-spacing: -0.01em; }}
.tk-bas {{ text-align: left; padding-left: 12px; font-size: 0.7rem; letter-spacing: .08em; }}
[class*="st-key-tk-"] button {{ position: relative; min-height: 86px; padding: 10px 12px !important; border-radius: 14px !important;
    background: var(--yuzey) !important; border: 1px solid var(--cizgi) !important; box-shadow: none !important;
    transition: transform .12s ease, box-shadow .12s ease, border-color .12s ease; }}
[class*="st-key-tk-"] button p {{ font-size: 0.74rem; line-height: 1.5; color: var(--soluk); }}
[class*="st-key-tk-"] button p > strong {{ font-size: 1.05rem; color: var(--murekkep); }}
[class*="st-key-tk-"] button:hover {{ transform: translateY(-2px); border-color: var(--soluk) !important;
    box-shadow: 0 8px 18px -12px rgba(0, 0, 0, .45) !important; }}
[class*="st-key-tk-"][class*="-iyi"] button {{ background: rgba(46, 158, 62, .10) !important; border-color: rgba(46, 158, 62, .45) !important; }}
[class*="st-key-tk-"][class*="-orta"] button {{ background: rgba(245, 158, 11, .11) !important; border-color: rgba(245, 158, 11, .5) !important; }}
[class*="st-key-tk-"][class*="-zayif"] button {{ background: rgba(229, 72, 77, .10) !important; border-color: rgba(229, 72, 77, .45) !important; }}
[class*="st-key-tk-"][class*="-planli"] button {{ border: 1.5px dashed var(--soluk) !important; background: transparent !important; }}
[class*="st-key-tk-"][class*="-kacti"] button {{ border: 1.5px dashed rgba(229, 72, 77, .6) !important; background: transparent !important; }}
[class*="st-key-tk-"][class*="-bos"] button {{ background: transparent !important; }}
[class*="st-key-tk-"][class*="-bugun"] button {{ border: 2px solid var(--vurgu) !important; box-shadow: none !important; }}
[class*="st-key-tk-"][class*="-bugun"] button p > strong {{ color: var(--vurgu); }}
/* Günün programı tamam: köşede net bir yeşil onay işareti */
[class*="st-key-tk-"][class*="-tamam"] button::after {{ content: ""; position: absolute; top: 9px; right: 9px; width: 20px; height: 20px;
    border-radius: 50%; background: #2E9E3E url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M6.5 12.5l3.5 3.5 7.5-8' fill='none' stroke='white' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/14px no-repeat; }}
.tk-lejant {{ justify-content: flex-start; gap: 1.1rem; margin-top: 0.9rem; }}

/* ---- Antrenman: rozet özet kartı ---- */
.rozet-ozet b em {{ font-style: normal; font-size: 0.9rem; font-weight: 600; color: var(--soluk); }}
.rozet-ozet .mini-rozetler {{ display: flex; gap: 6px; margin: 0.5rem 0 0.55rem; }}
.rozet-ozet .mini-rozetler svg {{ filter: drop-shadow(0 2px 3px rgba(0, 0, 0, .28)); }}
.rozet-ozet .siradaki {{ font-size: 0.8rem; color: var(--soluk); }}
.rozet-ozet .siradaki b {{ display: inline; font-size: 0.8rem; font-weight: 700; color: var(--murekkep); }}
.tk-lejant i.tamam-isaret {{ width: 14px; height: 14px; border-radius: 50%; background: #2E9E3E; display: inline-block; vertical-align: -2px; }}
.rozet-ozet .rozet-not {{ display: block; font-size: 0.72rem; color: var(--soluk); margin: -0.2rem 0 0.5rem; }}
/* Takvim üst çubuk: düğmeler sade */
.st-key-ay_geri button, .st-key-ay_ileri button {{ background: transparent !important; border: 1px solid var(--cizgi) !important; min-height: 38px; }}
.st-key-ay_bugun button {{ background: transparent !important; border: 1px solid var(--cizgi) !important; min-height: 38px; font-size: .85rem; }}
[class*="st-key-tk-"][class*="-bos"] button {{ border-color: var(--cizgi) !important; opacity: .55; min-height: 70px; }}
.tk-lejant i.tamam-isaret {{ width: 18px !important; height: 18px !important; margin-right: 2px; background: #2E9E3E url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M6.5 12.5l3.5 3.5 7.5-8' fill='none' stroke='white' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/12px no-repeat !important; }}
.tk-lejant {{ padding-left: 4px; }}
.tk-lejant i.iyi {{ background: #2E9E3E !important; }} .tk-lejant i.orta {{ background: #F59E0B !important; }} .tk-lejant i.zayif {{ background: #E5484D !important; }}
.tk-lejant i.planli {{ border: 1.5px dashed var(--soluk) !important; background: transparent !important; }}
.tk-lejant i.kacti {{ border: 1.5px dashed #E5484D !important; background: transparent !important; }}
[class*="st-key-tk-"][class*="-iyi"] button {{ background: rgba(46, 158, 62, .26) !important; border-color: #2E9E3E !important; }}
[class*="st-key-tk-"][class*="-orta"] button {{ background: rgba(245, 158, 11, .26) !important; border-color: #F59E0B !important; }}
[class*="st-key-tk-"][class*="-zayif"] button {{ background: rgba(229, 72, 77, .24) !important; border-color: #E5484D !important; }}
[class*="st-key-pano_satir_"] {{ padding: 0.8rem 1rem !important; overflow: visible; }}
[class*="st-key-pano_satir_"] [data-testid="stMarkdownContainer"] p {{ margin: 0; }}
[class*="st-key-pano_satir_"] [data-testid="stMarkdownContainer"] {{ line-height: 1.35; }}
.pano-kisi i {{ min-width: 36px; min-height: 36px; }}
.pano-kisi b, .pano-kisi small {{ line-height: 1.3; }}
.pano-hucre .pano-cubuk {{ margin-top: 0.4rem; max-width: 130px; }}
/* Yol çubuğu: sade, kutusuz */
.st-key-yol_hoca, .st-key-yol_cubugu {{ width: fit-content !important; max-width: 100%; align-items: center !important; gap: 0.15rem !important;
    padding: 0 !important; background: transparent !important; border: none !important; border-radius: 0 !important; margin-bottom: 0.3rem; }}
.st-key-yol_hoca > div {{ width: auto !important; flex: 0 0 auto !important; }}
.st-key-yol_hoca [data-testid="stMarkdownContainer"] {{ margin: 0 !important; }}
.st-key-yol_hoca button {{ padding: 0.1rem 0.4rem !important; min-height: 0 !important; color: var(--soluk) !important; }}
.st-key-yol_hoca button p {{ font-size: 0.95rem; font-weight: 600; }}
.st-key-yol_hoca button:hover p {{ color: var(--vurgu); text-decoration: underline; text-underline-offset: 3px; }}
.st-key-yol_hoca .yol-son {{ font-size: 0.95rem; font-weight: 800; color: var(--murekkep); padding-left: 0.4rem; }}
.st-key-yol_hoca .yol-ayrac {{ color: var(--soluk); opacity: .6; }}
.st-key-yol_hoca {{ flex-wrap: nowrap !important; min-height: 34px; margin-bottom: 0.6rem; }}
.st-key-yol_hoca button {{ height: 34px !important; }}
.st-key-yol_hoca [data-testid="stMarkdownContainer"] p, .st-key-yol_hoca .yol-son, .st-key-yol_hoca .yol-ayrac {{ line-height: 34px !important; margin: 0 !important; display: block; }}
.st-key-yol_hoca .yol-ayrac {{ padding: 0 0.1rem; font-size: 1.1rem; }}
.st-key-yol_hoca [data-testid="stElementContainer"] {{ display: flex; align-items: center; }}
/* Sporcu sayfası: başlık + alt çizgili sekmeler tek blok */
.st-key-geri_pano {{ margin: 0 0 0.2rem -0.4rem; }}
.st-key-geri_pano button {{ padding: 0.1rem 0.5rem !important; min-height: 0 !important; color: var(--soluk) !important; }}
.st-key-geri_pano button p {{ font-size: 0.92rem; font-weight: 600; }}
.st-key-geri_pano button:hover p, .st-key-geri_pano button:hover {{ color: var(--vurgu) !important; }}
.sporcu-baslik i {{ width: 46px; height: 46px; }}
.sporcu-baslik b {{ font-size: 1.45rem; }}
.st-key-sporcu_sekme {{ width: 100% !important; margin: 0.5rem 0 1.2rem !important; border-bottom: 1px solid var(--cizgi); }}
.st-key-sporcu_sekme [data-testid="stWidgetLabel"] {{ display: none; }}
.st-key-sporcu_sekme [role="radiogroup"] {{ gap: 0.3rem !important; background: transparent !important; border: none !important; padding: 0 !important; }}
.st-key-sporcu_sekme button {{ background: transparent !important; border: none !important; border-radius: 0 !important; box-shadow: none !important;
    border-bottom: 3px solid transparent !important; margin-bottom: -1px; padding: 0.55rem 1rem !important; color: var(--soluk) !important; }}
.st-key-sporcu_sekme button p {{ font-size: 0.98rem; font-weight: 600; }}
.st-key-sporcu_sekme button:hover {{ color: var(--murekkep) !important; background: transparent !important; }}
.st-key-sporcu_sekme button[aria-checked="true"] {{ color: var(--vurgu) !important; border-bottom-color: var(--vurgu) !important; }}
.st-key-sporcu_sekme button[aria-checked="true"] p {{ font-weight: 800; }}
/* ---- Haftalık lig: fare üstüne gelince hareket ---- */
.podyum-kisi {{ transition: transform .22s ease; cursor: default; }}
.podyum-blok, .lig-avatar {{ transition: transform .22s ease, box-shadow .22s ease, filter .22s ease; }}
.podyum-kisi:hover {{ transform: translateY(-8px); }}
.podyum-kisi:hover .podyum-blok {{ box-shadow: inset 0 3px 0 rgba(255, 255, 255, .38), 0 16px 28px -14px rgba(0, 0, 0, .55); filter: brightness(1.06); }}
.podyum-kisi:hover .lig-avatar {{ transform: scale(1.08); }}
.lig-satir {{ transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }}
.lig-satir:hover {{ transform: translateY(-3px) scale(1.005); border-color: var(--vurgu); box-shadow: 0 12px 24px -16px rgba(0, 0, 0, .5); }}
.lig-satir:hover .lig-cubuk i {{ filter: brightness(1.12); }}
@media (prefers-reduced-motion: reduce) {{ .podyum-kisi, .lig-satir {{ transition: none; }} .podyum-kisi:hover, .lig-satir:hover {{ transform: none; }} }}

/* ---- Sporcularım: tüm satır tıklanabilir kart ---- */
[class*="st-key-pano_satir_"] {{ position: relative; padding: 0.85rem 3rem 0.85rem 1rem !important; border: 1px solid var(--cizgi) !important;
    transition: transform .16s ease, box-shadow .16s ease, border-color .16s ease; }}
[class*="st-key-pano_satir_"]:hover {{ transform: translateY(-2px); border-color: var(--vurgu) !important; box-shadow: 0 12px 26px -16px rgba(0, 0, 0, .5); }}
[class*="st-key-pano_satir_"][class*="-uyari"] {{ border-left: 4px solid #E5484D !important; }}
[class*="st-key-pano_satir_"] [data-testid="stColumn"], [class*="st-key-pano_satir_"] [data-testid="stHorizontalBlock"],
[class*="st-key-pano_satir_"] [data-testid="stVerticalBlock"] {{ position: static !important; }}
[class*="st-key-pano_ac_"] {{ position: absolute !important; inset: 0; width: 100% !important; height: 100% !important; z-index: 3; }}
[class*="st-key-pano_ac_"] div, [class*="st-key-pano_ac_"] span, [class*="st-key-pano_ac_"] button {{ width: 100% !important; height: 100% !important; }}
[class*="st-key-pano_ac_"] button {{ opacity: 0; cursor: pointer; min-height: 0 !important; }}
[class*="st-key-pano_satir_"]::after {{ content: ""; position: absolute; right: 1.15rem; top: 50%; width: 9px; height: 9px;
    border-right: 2.5px solid var(--soluk); border-top: 2.5px solid var(--soluk); transform: translateY(-50%) rotate(45deg);
    transition: transform .16s ease, border-color .16s ease; pointer-events: none; }}
[class*="st-key-pano_satir_"]:hover::after {{ border-color: var(--vurgu); transform: translate(5px, -50%) rotate(45deg); }}

/* ---- Sporcu ekle ---- */
.st-key-davet_kutu {{ padding: 0.6rem 0.8rem !important; border-radius: 16px !important; }}
.davet-baslik {{ font-size: 1.1rem; font-weight: 800; color: var(--murekkep); margin: 0 0 0.15rem; }}
.davet-alt {{ color: var(--soluk); font-size: 0.9rem; margin: 0 0 0.8rem; }}
.adim-kart {{ border: 1px solid var(--cizgi); border-radius: 16px; background: var(--yuzey); padding: 1.2rem 1.3rem; }}
.davet-adimlar {{ list-style: none; margin: 0.8rem 0 0; padding: 0; position: relative; }}
.davet-adimlar li {{ display: flex; gap: 0.85rem; padding-bottom: 1.1rem; position: relative; }}
.davet-adimlar li:last-child {{ padding-bottom: 0; }}
.davet-adimlar li:not(:last-child)::before {{ content: ""; position: absolute; left: 14px; top: 30px; bottom: 2px; width: 2px; background: var(--cizgi); }}
.davet-adimlar i {{ flex: none; width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; font-style: normal;
    font-weight: 800; font-size: 0.85rem; background: var(--vurgu-zemin); color: var(--vurgu); }}
.davet-adimlar li > div > b {{ display: block; color: var(--murekkep); font-size: 0.95rem; }}
.davet-adimlar span b {{ color: var(--murekkep); }}
.davet-adimlar span {{ display: block; color: var(--soluk); font-size: 0.85rem; line-height: 1.45; margin-top: 0.1rem; }}
[class*="st-key-bekleyen_"] {{ border: 1px solid var(--cizgi); border-radius: 14px; background: var(--yuzey); padding: 0.7rem 1rem; margin-bottom: 0.5rem;
    transition: border-color .15s ease, transform .15s ease; }}
[class*="st-key-bekleyen_"]:hover {{ border-color: var(--vurgu); transform: translateY(-1px); }}
.bekle-kisi {{ display: flex; align-items: center; gap: 0.75rem; }}
.bekle-kisi i {{ flex: none; width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; font-style: normal;
    font-weight: 800; font-size: 0.85rem; background: var(--vurgu-zemin); color: var(--vurgu); }}
.bekle-kisi b {{ display: block; color: var(--murekkep); font-size: 0.95rem; }}
.bekle-kisi small {{ color: var(--soluk); font-size: 0.8rem; }}
.bekle-chip {{ margin-left: auto; font-style: normal; font-size: 0.74rem; font-weight: 700; padding: 0.15rem 0.65rem; border-radius: 999px;
    background: rgba(245, 158, 11, .16); color: #B45309; white-space: nowrap; display: inline-flex; align-items: center; gap: 0.4rem; }}
.bekle-chip::before {{ content: ""; width: 7px; height: 7px; border-radius: 50%; background: #F59E0B; animation: nabiz 1.6s ease-in-out infinite; }}
@keyframes nabiz {{ 0%, 100% {{ opacity: 1; transform: scale(1); }} 50% {{ opacity: .35; transform: scale(.7); }} }}
.bekle-kisi > div {{ min-width: 0; }}
.bekle-chip {{ margin-left: 0 !important; margin-top: 0.3rem; display: inline-flex !important; }}
.bekle-kisi small {{ display: block; }}
.davet-adimlar b, .davet-adimlar span {{ overflow-wrap: anywhere; }}
/* Sporcularım: satır yüksekliği içeriğe yetsin, sütunlar hizalı kalsın */
[class*="st-key-pano_satir_"] {{ border-left: 4px solid var(--cizgi) !important; }}
[class*="st-key-pano_satir_"][class*="-uyari"] {{ border-left-color: #E5484D !important; }}
[class*="st-key-pano_satir_"]:hover {{ border-left-color: var(--vurgu) !important; }}
[class*="st-key-pano_satir_"][class*="-uyari"]:hover {{ border-left-color: #E5484D !important; }}
[class*="st-key-pano_satir_"] .pano-hucre {{ padding: 0.15rem 0 0.35rem; }}
[class*="st-key-pano_satir_"] .pano-hucre .pano-cubuk {{ margin: 0.45rem 0 0; }}
/* ---- Sporcularım: hafta şeridi, form eğrisi, durum etiketi ---- */
.hafta-seridi {{ display: flex; gap: 5px; margin-bottom: 0.35rem; }}
.hd {{ width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-style: normal; font-size: 0.62rem; font-weight: 800;
       border: 1.5px solid var(--cizgi); color: var(--soluk); box-sizing: border-box; }}
.hd.tamam {{ background: #2E9E3E; border-color: #2E9E3E; color: #fff; }}
.hd.eksik {{ background: rgba(245, 158, 11, .22); border-color: #F59E0B; color: #D97706; }}
.hd.kacti {{ background: rgba(229, 72, 77, .16); border-color: #E5484D; color: #E5484D; }}
.hd.plan {{ border: 1.5px dashed var(--soluk); }}
.hd.yok {{ background: var(--cizgi); border-color: transparent; opacity: .45; }}
.hd.bugun {{ box-shadow: 0 0 0 2px var(--yuzey), 0 0 0 3.5px var(--vurgu); }}
.form-hucre {{ display: flex; align-items: center; gap: 0.8rem; }}
.spark {{ width: 84px; height: 28px; flex: none; overflow: visible; }}
.durum {{ display: inline-flex; align-items: center; gap: 0.4rem; font-weight: 800; font-size: 0.78rem; padding: 0.18rem 0.7rem; border-radius: 999px; }}
.durum::before {{ content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }}
.durum-acil {{ background: rgba(229, 72, 77, .15); color: #E5484D; }}
.durum-dikkat {{ background: rgba(245, 158, 11, .17); color: #D97706; }}
.durum-yolunda {{ background: rgba(46, 158, 62, .15); color: #2E9E3E; }}
[class*="st-key-pano_satir_"] .pano-hucre small {{ display: block; margin-top: 0.3rem; }}
[class*="st-key-pano_satir_"] {{ display: block !important; padding: 0.95rem 3rem 0.95rem 1rem !important; }}
/* Arama: eşleşmeyen satır gizlenir (üstteki display: block !important kuralını geçmek için daha özgül) */
[class*="st-key-pano_satir_"].pano-gizli {{ display: none !important; }}
/* Sporcu kartları sık dizilsin: sayfanın 1rem'lik blok aralığı 0.5rem'e iner */
[class*="st-key-pano_satir_"] {{ margin-bottom: -0.5rem !important; }}
/* Sporcularım: sade satır; içerik taşmasın */
[class*="st-key-pano_satir_"] {{ padding: 1.05rem 3rem 2rem 1.1rem !important; }}
[class*="st-key-pano_satir_"] .hafta-seridi {{ margin-bottom: 0.4rem; }}
.canli-isareti {{ display: block; height: 0; }}
[data-testid="stElementContainer"]:has(.canli-isareti) {{ margin: 0 !important; height: 0; }}
/* ---- Canlı ekran: büyük görüntü, durum çerçevesi, büyük uyarı, animasyonlu sayaç ---- */
[class*="st-key-kamera_cerceve"] img {{ border-radius: 18px; border: 5px solid var(--cizgi); transition: border-color .25s ease, box-shadow .25s ease; }}
[class*="st-key-kamera_cerceve"]:has(.kdurum.iyi) img {{ border-color: #2E9E3E; }}
[class*="st-key-kamera_cerceve"]:has(.kdurum.uyari) img {{ border-color: #F59E0B; box-shadow: 0 0 0 7px rgba(245, 158, 11, .28); }}
.kdurum {{ border-radius: 16px; padding: 0.9rem 1.2rem; margin-top: 0.9rem; font-weight: 800; font-size: 1.35rem; line-height: 1.25;
           display: flex; align-items: center; gap: 0.7rem; transition: background .25s ease, color .25s ease; }}
.kdurum::before {{ content: ""; width: 14px; height: 14px; border-radius: 50%; background: currentColor; flex: none; }}
.kdurum.bekle {{ background: var(--zemin); color: var(--soluk); font-size: 1.15rem; font-weight: 700; }}
.kdurum.iyi {{ background: rgba(46, 158, 62, .16); color: #2E9E3E; }}
.kdurum.uyari {{ background: rgba(245, 158, 11, .2); color: #D97706; font-size: 1.9rem; }}
.kdurum.uyari::before {{ animation: nabiz 1s ease-in-out infinite; }}
.panel .sayi {{ font-size: 8rem; transform-origin: left center; }}
.panel .sayi.zip0 {{ animation: zipA .38s cubic-bezier(.2, 1.4, .4, 1); }}
.panel .sayi.zip1 {{ animation: zipB .38s cubic-bezier(.2, 1.4, .4, 1); }}
@keyframes zipA {{ 0% {{ transform: scale(1.4); }} 100% {{ transform: scale(1); }} }}
@keyframes zipB {{ 0% {{ transform: scale(1.4); }} 100% {{ transform: scale(1); }} }}
@media (prefers-reduced-motion: reduce) {{ .panel .sayi.zip0, .panel .sayi.zip1, .kdurum.uyari::before {{ animation: none; }} }}
.panel .sayi {{ font-size: 6.2rem; white-space: nowrap; min-width: 0; }}
.panel .sayi .hedef {{ font-size: 1.3rem; }}
.panel .satir {{ font-size: 0.92rem; gap: 0.5rem; white-space: nowrap; }}
.panel .ilerleme {{ height: 14px; border-radius: 7px; margin: 0.5rem 0 1rem; }}
.panel .ilerleme div {{ border-radius: 7px; transition: width .4s ease, background .3s ease; }}
.panel .ilerleme.tamam div {{ background: #2E9E3E; }}
.kurulum-basi {{ height: 0; scroll-margin-top: 1.2rem; }}
/* Kurulum: hoca talimatı belirgin, ayar kutuları sıkı */
.talimat {{ border-left: 5px solid #F59E0B; background: rgba(245, 158, 11, .13); color: var(--murekkep); font-size: 1.12rem; font-weight: 600;
            line-height: 1.45; padding: 0.85rem 1.1rem; border-radius: 12px; margin: 0 0 0.8rem; }}
.talimat span {{ color: #B45309; font-size: 0.72rem; margin-bottom: 0.25rem; }}
.ayar-hucre {{ padding: 0.45rem 0.75rem; }}
.ayar-hucre b {{ font-size: 1.05rem; }}
/* ---- Haftalık şerit: okunur yazı, lejant, tek yeşil ---- */
.plan-tarih span {{ font-size: 0.78rem; }}
.plan-tarih b {{ font-size: 1rem; }}
.plan-gun {{ min-height: 108px; padding: 0.6rem; }}
.plan-egz:not(.genis) b {{ font-size: 0.84rem; }}
.plan-egz:not(.genis) small {{ font-size: 0.78rem; }}
.plan-egz:not(.genis) em {{ font-size: 0.82rem; }}
.plan-cubuk i {{ background: #2E9E3E; }}
.plan-egz.tamam {{ border-color: rgba(46, 158, 62, .6); background: rgba(46, 158, 62, .13); }}
.plan-egz.tamam em {{ color: #2E9E3E; }}
.plan-egz.kacti {{ border-color: rgba(229, 72, 77, .6); }}
.plan-egz.kacti em {{ color: #E5484D; }}
.plan-lejant {{ display: flex; gap: 1.1rem; margin-top: 0.8rem; font-size: 0.8rem; color: var(--soluk); flex-wrap: wrap; }}
.plan-lejant span {{ display: inline-flex; align-items: center; gap: 0.4rem; }}
.plan-lejant i {{ width: 14px; height: 14px; border-radius: 4px; border: 1.5px solid var(--cizgi); box-sizing: border-box; }}
.plan-lejant i.tamam {{ background: rgba(46, 158, 62, .25); border-color: #2E9E3E; }}
.plan-lejant i.eksik {{ border-color: var(--vurgu); }}
.plan-lejant i.kacti {{ border: 1.5px dashed #E5484D; }}
.plan-lejant i.bekliyor {{ border-color: var(--soluk); opacity: .7; }}
/* Özet kartları: ana işin (program) önüne geçmesin diye daha alçak */
.ozet-kart {{ padding: 0.6rem 0.95rem; gap: 0.75rem; }}
.ozet-kart .ikon {{ width: 38px; height: 38px; }}
.ozet-kart .ikon svg {{ width: 23px; height: 23px; }}
.ozet-kart b {{ font-size: 1.3rem; }}
/* Ekstra (plan dışı) antrenman: belirgin bant */
.ekstra-bant {{ display: flex; align-items: center; gap: 0.85rem; padding: 0.8rem 1rem; border-radius: 14px; margin-bottom: 0.6rem;
               background: rgba(245, 158, 11, .14); border: 1.5px solid rgba(245, 158, 11, .6); }}
.ekstra-bant i {{ flex: none; width: 34px; height: 34px; border-radius: 50%; background: #F59E0B; color: #fff; font-style: normal;
                 font-weight: 800; font-size: 1.4rem; display: grid; place-items: center; line-height: 1; }}
.ekstra-bant b {{ display: block; font-size: 1.05rem; color: var(--murekkep); }}
.ekstra-bant span {{ display: block; font-size: 0.88rem; color: var(--soluk); margin-top: 0.1rem; }}
.set-rozeti.tamam {{ background: rgba(46, 158, 62, .15); color: #2E9E3E; }}
.panel .ust .set-etiket {{ color: var(--vurgu); font-size: 1.05rem; font-weight: 800; }}
.duraklatildi {{ min-height: 340px; display: grid; place-content: center; text-align: center; gap: 0.4rem; border-radius: 18px;
                border: 5px dashed var(--cizgi); background: var(--zemin); color: var(--soluk); padding: 1.5rem; }}
.duraklatildi b {{ font-size: 2rem; color: var(--murekkep); }}
.duraklatildi span {{ font-size: 1rem; }}
/* Canlı ekran: video ekran yüksekliğine sığar, daha büyük görünür */
[class*="st-key-kamera_cerceve"] img {{ width: 100%; max-height: calc(100vh - 250px); object-fit: contain; }}
/* Durdur: Duraklat'tan ayrı ve sönük kırmızı; onay ekranındaki "Evet" dolu kırmızı */
.st-key-bitir_dugme {{ margin-top: 1.1rem; }}
.st-key-bitir_dugme button {{ border-color: #E5484D !important; background: transparent !important; }}
.st-key-bitir_evet button {{ background: #E5484D !important; border-color: #E5484D !important; color: #fff !important; }}
/* Canlı ekran: durum kartı (duraklat / bitir) videonun boyutunda; düğmeler her durumda aynı yerde, eşit aralıkla */
.durum-karti {{ width: 100%; aspect-ratio: 4 / 3; max-height: calc(100vh - 250px); display: flex; flex-direction: column;
               align-items: center; justify-content: center; gap: 0.5rem; text-align: center; padding: 1.5rem;
               border-radius: 18px; background: var(--yuzey); border: 1px solid var(--cizgi); }}
.durum-karti .ikon {{ width: 92px; height: 92px; border-radius: 50%; display: grid; place-items: center; margin-bottom: 0.7rem;
                     background: var(--vurgu-zemin); color: var(--vurgu); }}
.durum-karti.bitir .ikon {{ background: rgba(229, 72, 77, .15); color: #E5484D; }}
.durum-karti .ikon svg {{ width: 42px; height: 42px; }}
.durum-karti b {{ font-size: 2.1rem; color: var(--murekkep); line-height: 1.15; }}
.durum-karti span {{ color: var(--soluk); font-size: 1.05rem; max-width: 30rem; line-height: 1.45; }}
.panel-sonuk {{ opacity: .55; filter: grayscale(.4); }}
.st-key-duraklat_dugme, .st-key-bitir_dugme, .st-key-bitir_evet, .st-key-bitir_vazgec {{ margin-top: 0.7rem !important; }}
.st-key-duraklat_dugme button, .st-key-bitir_dugme button, .st-key-bitir_evet button, .st-key-bitir_vazgec button {{
    min-height: 3rem; font-weight: 700; }}
.st-key-bitir_dugme, .st-key-bitir_vazgec {{ margin-top: -0.3rem !important; }}
/* Canlı ekran düğmeleri: yan yana, tonlu (dolu değil), yumuşak köşeli */
.st-key-duraklat_dugme, .st-key-devam_dugme, .st-key-bitir_dugme, .st-key-bitir_evet, .st-key-bitir_vazgec {{ margin-top: 0 !important; }}
.st-key-duraklat_dugme button, .st-key-devam_dugme button, .st-key-bitir_dugme button, .st-key-bitir_evet button, .st-key-bitir_vazgec button {{
    min-height: 3.1rem; border-radius: 14px; font-weight: 800; font-size: 1rem; border: none !important; box-shadow: none !important;
    transition: filter .15s ease, transform .1s ease; }}
.st-key-duraklat_dugme button, .st-key-bitir_vazgec button {{ background: var(--vurgu-zemin) !important; color: var(--vurgu) !important; }}
.st-key-bitir_dugme button {{ background: rgba(229, 72, 77, .14) !important; color: #E5484D !important; }}
.st-key-devam_dugme button {{ background: var(--vurgu) !important; color: #fff !important; }}
.st-key-bitir_evet button {{ background: #E5484D !important; color: #fff !important; }}
.st-key-duraklat_dugme button:hover, .st-key-devam_dugme button:hover, .st-key-bitir_dugme button:hover,
.st-key-bitir_evet button:hover, .st-key-bitir_vazgec button:hover {{ filter: brightness(1.08); transform: translateY(-1px); }}
.st-key-canli_dugmeler {{ margin-top: 1.5rem; }}  /* panelin markdown'ı -16px alt boşlukla gelir */
.durum-karti.hazirlan {{ aspect-ratio: auto; min-height: 300px; }}
.durum-karti.hazirlan .ikon {{ animation: nabiz 1.4s ease-in-out infinite; }}
/* Profil fotoğrafı: avatarın köşesinde kamera rozeti, pencere için yer tutucu */
.st-key-avatar_buyuk button::after {{ content: ""; position: absolute; right: 2px; bottom: 2px; width: 36px; height: 36px; border-radius: 50%;
    border: 3px solid var(--yuzey); background: var(--vurgu) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='white'%3E%3Cpath d='M9 3L7.2 5H4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3.2L15 3H9zm3 15a5 5 0 1 1 0-10 5 5 0 0 1 0 10zm0-2a3 3 0 1 0 0-6 3 3 0 0 0 0 6z'/%3E%3C/svg%3E") center/18px no-repeat; }}
.foto-yer {{ width: 190px; height: 190px; border-radius: 50%; margin: 0.4rem auto 1rem; display: grid; place-items: center;
            background: linear-gradient(135deg, var(--vurgu), #8B5CF6); }}
.foto-yer i {{ font-style: normal; color: #fff; font-size: 4rem; font-weight: 800; letter-spacing: .02em; }}
/* Lig: görünürlük ayar satırı */
.st-key-lig_ayar {{ border: 1px solid var(--cizgi); border-radius: 14px; background: var(--yuzey); padding: 0.75rem 1.1rem; margin: 0.2rem 0 0.9rem; }}
.lig-ayar b {{ display: block; font-size: 0.98rem; color: var(--murekkep); }}
.lig-ayar span {{ display: block; font-size: 0.85rem; color: var(--soluk); margin-top: 0.1rem; }}
.st-key-lig_ayar [data-testid="stToggle"] {{ display: flex; justify-content: flex-end; }}
.st-key-lig_ayar [data-testid="stColumn"]:last-child {{ display: flex; justify-content: flex-end; align-items: center; }}
.st-key-lig_ayar [data-testid="stColumn"]:last-child > div {{ width: auto; }}
.st-key-lig_ayar [data-testid="stColumn"]:last-child [data-testid="stVerticalBlock"] {{ align-items: flex-end; justify-content: center; }}
/* Lig ayar satırı (son hâl): markdown'ın -16px alt boşluğu telafi edilir, içerik dikey ortalı */
.st-key-lig_ayar {{ padding: 1.05rem 1.3rem calc(1.05rem + 16px) !important; border-radius: 16px; }}
.lig-ayar b {{ font-size: 1.02rem; }}
.lig-ayar span {{ font-size: 0.88rem; margin-top: 0.2rem; line-height: 1.4; }}
.st-key-lig_ayar label, .st-key-lig_ayar [data-testid="stCheckbox"], .st-key-lig_ayar [data-testid="stToggle"] {{ background: transparent !important; outline: none !important; box-shadow: none !important; }}
.st-key-lig_ayar [data-baseweb="checkbox"] > div:first-child {{ transform: scale(1.12); transform-origin: right center; }}
.st-key-lig_ayar [data-testid="stColumn"]:last-child {{ transform: translateY(8px); }}
/* Lig: görünürlük hap düğmesi, sade başlık */
.st-key-lig_gor_acik button, .st-key-lig_gor_kapali button {{ border-radius: 999px; border: none !important; font-weight: 700; min-height: 2.6rem;
    padding: 0.3rem 1.1rem; box-shadow: none !important; }}
.st-key-lig_gor_acik button {{ background: var(--vurgu-zemin) !important; color: var(--vurgu) !important; }}
.st-key-lig_gor_kapali button {{ background: transparent !important; color: var(--soluk) !important; border: 1.5px dashed var(--soluk) !important; }}
.st-key-lig_gor_acik button:hover, .st-key-lig_gor_kapali button:hover {{ filter: brightness(1.08); transform: translateY(-1px); }}
.lig-ust {{ justify-content: flex-start; }}
/* ---- Lig: renkli, canlı ---- */
.st-key-lig_kart {{ position: relative; overflow: hidden; border-radius: 24px !important; border: 1px solid rgba(139, 92, 246, .38) !important;
    background: radial-gradient(circle at 50% -8%, rgba(255, 196, 0, .26), transparent 52%), radial-gradient(circle at 100% 100%, rgba(236, 72, 153, .12), transparent 45%),
                linear-gradient(180deg, rgba(139, 92, 246, .13), transparent 70%), var(--yuzey) !important; }}
.st-key-lig_kart::before {{ content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0; opacity: .55;
    background-image: radial-gradient(circle, #FFC400 2.4px, transparent 3px), radial-gradient(circle, #8B5CF6 2.8px, transparent 3.4px),
                      radial-gradient(circle, #EC4899 2.2px, transparent 2.8px), radial-gradient(circle, #2E9E3E 2.2px, transparent 2.8px);
    background-size: 150px 130px, 210px 170px, 240px 150px, 190px 190px;
    background-position: 12px 18px, 90px 70px, 40px 96px, 150px 30px; }}
.st-key-lig_kart > * {{ position: relative; z-index: 1; }}
.lig-sayac {{ background: linear-gradient(135deg, #F59E0B, #EF6C2E) !important; color: #fff !important; box-shadow: 0 8px 18px -8px rgba(239, 108, 46, .8); font-weight: 800; }}
.st-key-lig_gor_acik button {{ background: linear-gradient(135deg, #2E9E3E, #5BD16F) !important; color: #fff !important; box-shadow: 0 10px 22px -10px rgba(46, 158, 62, .8) !important; }}
.st-key-lig_gor_kapali button {{ background: linear-gradient(135deg, #8B5CF6, #EC4899 60%, #F59E0B) !important; color: #fff !important; border: none !important;
    box-shadow: 0 12px 26px -10px rgba(139, 92, 246, .85) !important; }}
.st-key-lig_gor_acik button span, .st-key-lig_gor_kapali button span {{ color: #fff !important; }}
.lig-gizli {{ text-align: center; padding: 1.6rem 1rem 1.2rem; }}
.lig-gizli svg {{ max-width: 100%; height: auto; }}
.lig-gizli b {{ display: block; font-size: 1.35rem; color: var(--murekkep); margin-top: 0.5rem; }}
.lig-gizli span {{ display: block; color: var(--soluk); margin-top: 0.25rem; }}
/* ---- Lig: rozet diline uyum (düz kart, kalın alt kenarlı düğme, konfeti yok) ---- */
.st-key-lig_kart {{ background: var(--yuzey) !important; border: 2px solid var(--cizgi) !important; border-radius: 18px !important; }}
.st-key-lig_kart::before {{ display: none !important; }}
.lig-sayac {{ background: #FF9600 !important; color: #fff !important; border-bottom: 3px solid #E07E00; box-shadow: none !important; border-radius: 10px !important; }}
.st-key-lig_gor_acik button, .st-key-lig_gor_kapali button {{ border-radius: 14px !important; font-weight: 800; letter-spacing: .04em; text-transform: uppercase;
    color: #fff !important; border: none !important; min-height: 2.8rem; transition: transform .08s ease, border-bottom-width .08s ease; }}
.st-key-lig_gor_acik button {{ background: #58CC02 !important; border-bottom: 5px solid #46A302 !important; box-shadow: none !important; }}
.st-key-lig_gor_kapali button {{ background: #1CB0F6 !important; border-bottom: 5px solid #1899D6 !important; box-shadow: none !important; }}
.st-key-lig_gor_acik button:hover, .st-key-lig_gor_kapali button:hover {{ filter: brightness(1.06); transform: none; }}
.st-key-lig_gor_acik button:active, .st-key-lig_gor_kapali button:active {{ border-bottom-width: 2px !important; transform: translateY(3px); }}
.puan-baslik {{ font-size: 0.78rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; color: var(--soluk); margin: 1.1rem 0 0.6rem; }}
.puan-liste {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 0.7rem; }}
.puan-kart {{ display: flex; align-items: center; gap: 0.9rem; padding: 0.7rem 1rem; border: 2px solid var(--cizgi); border-radius: 16px; background: var(--yuzey); }}
.puan-altigen {{ width: 52px; flex: none; }}
.puan-altigen svg {{ width: 52px; height: 57px; display: block; }}
.puan-kart b {{ display: block; font-size: 1.7rem; line-height: 1; font-weight: 800; color: var(--murekkep); }}
.puan-kart span {{ display: block; margin-top: 0.25rem; font-size: 0.85rem; color: var(--soluk); font-weight: 600; }}
/* ---- Lig: sitenin geri kalanıyla uyumlu, sade ---- */
.lig-sayac {{ background: var(--vurgu-zemin) !important; color: var(--vurgu) !important; border: none !important; border-radius: 999px !important; box-shadow: none !important; font-weight: 700; }}
.st-key-lig_gor_acik button, .st-key-lig_gor_kapali button {{ border-radius: 999px !important; border: none !important; text-transform: none !important; letter-spacing: 0 !important;
    font-weight: 700; min-height: 2.6rem; box-shadow: none !important; }}
.st-key-lig_gor_acik button {{ background: var(--vurgu-zemin) !important; color: var(--vurgu) !important; }}
.st-key-lig_gor_kapali button {{ background: var(--vurgu) !important; color: #fff !important; }}
.st-key-lig_gor_acik button span, .st-key-lig_gor_kapali button span {{ color: inherit !important; }}
.st-key-lig_gor_acik button:active, .st-key-lig_gor_kapali button:active {{ transform: none; }}
</style>"""


LOGO = """<svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true">
<rect width="52" height="52" rx="14" style="fill:var(--vurgu)"/>
<path d="M14 38 L26 22 L40 34" fill="none" style="stroke:var(--yuzey)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M20.5 29.5 A9 9 0 0 0 33 29.5" fill="none" style="stroke:var(--vurgu-zemin)" stroke-width="2.2" stroke-linecap="round"/>
<circle cx="14" cy="38" r="3.6" style="fill:var(--yuzey)"/><circle cx="26" cy="22" r="4.2" style="fill:var(--yuzey)"/><circle cx="40" cy="34" r="3.6" style="fill:var(--yuzey)"/>
</svg>"""


# Hareketli logonun açılınca gösterdiği simgeler (24x24, çizgi): dambıl, esneme, seri, hedef, rozet, takvim, ilerleme
_LOGO_SIMGELERI = [
    '<path d="M2 12h2M20 12h2M6 7v10M18 7v10M4 9.5v5M20 9.5v5M6 12h12"/>',
    '<circle cx="12" cy="4.5" r="1.8"/><path d="M5 9l7 1 7-1M12 10v5l-3 6M12 15l3 6"/>',
    '<path d="M12 3c1 3.2 4.5 4.6 4.5 9a4.5 4.5 0 0 1-9 0c0-2.2 1-3.4 2.2-4.4 0 2 1 3.2 2.3 3.2 0-3-1.2-5 0-7.8z"/>',
    '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/>',
    '<circle cx="12" cy="9" r="5.5"/><path d="M8.8 13.6 7.5 21l4.5-2.2 4.5 2.2-1.3-7.4"/>',
    '<rect x="4" y="5" width="16" height="15" rx="2.5"/><path d="M4 10h16M9 3v4M15 3v4M9 15l2 2 4-4"/>',
    '<path d="M4 20h16M5 16l4.5-4.5 3 3L19 8M15 8h4v4"/>',
]


def hareketli_logo(tema_tipi=None, yerlesim="giris", metin=""):
    """Açılıp egzersiz simgelerini gösteren, kapanıp dönen logo animasyonu (components.html için tam HTML).
    yerlesim: "giris" = logo solda durur, sağa doğru açılır (giriş ekranı başlığının üstü);
              "kenar" = "giris" gibi ama küçük (kenar çubuğundaki marka yazısının üstü);
              "orta" = ortada, altında `metin` (yükleme / analiz bekleme ekranı).
    tema_tipi: st.context.theme.type; bilinmiyorsa tarayıcının sistem ayarına bakılır.
    Hareketi azalt ayarı açıksa logo kapalı ve durağan kalır."""
    renk = {"acik": dict(c1="#DCE9FF", c2="#6F96F5", c3="#2E5BDA", s1="#6F96F5", s2="#2E5BDA", s3="#0B8DA6",
                         isik="rgba(46,91,218,.35)", yazi=PALET["acik"]["soluk"]),
            "koyu": dict(c1="#F2FBFF", c2="#4CC3D9", c3="#2E8FC9", s1="#F2FBFF", s2="#4CC3D9", s3="#6F96F5",
                         isik="rgba(76,195,217,.55)", yazi=PALET["koyu"]["soluk"])}
    def degiskenler(r):
        return ";".join(f"--{k}:{v}" for k, v in r.items())
    if tema_tipi in ("dark", "light"):
        tema_css = f":root{{{degiskenler(renk['koyu' if tema_tipi == 'dark' else 'acik'])}}}"
    else:
        tema_css = (f":root{{{degiskenler(renk['acik'])}}}"
                    f"@media (prefers-color-scheme: dark){{:root{{{degiskenler(renk['koyu'])}}}}}")
    simgeler = "".join(
        f'<svg class="ik" viewBox="0 0 24 24" fill="none" stroke="url(#ikr)" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round">{s}</svg>' for s in _LOGO_SIMGELERI)
    alt = f'<div class="metin">{escape(metin)}</div>' if metin else ""
    # kenar çubuğu ~260 px: daha küçük daireler ve simgeler, simgeler arasında boşluk kalsın
    k, amin, amax, dg, ikb = (0.68, 24, 32, 20, 18) if yerlesim == "kenar" else (1, 34, 50, 30, 34)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{tema_css}
html,body{{margin:0;height:100%;background:transparent;overflow:hidden;font-family:system-ui,sans-serif}}
#s{{position:relative;width:100%;height:100%}}
.dg{{position:absolute;width:{dg}px;height:{dg}px;margin:-{dg/2}px 0 0 -{dg/2}px;border-radius:50%;
     background:radial-gradient(circle at 35% 30%,var(--c1) 0%,var(--c2) 45%,var(--c3) 100%);box-shadow:0 0 16px var(--isik)}}
.ik{{position:absolute;width:{ikb}px;height:{ikb}px;margin:-{ikb/2}px 0 0 -{ikb/2}px;filter:drop-shadow(0 0 4px var(--isik))}}
.metin{{position:absolute;left:0;right:0;bottom:6px;text-align:center;font-size:14px;color:var(--yazi)}}
</style></head><body><svg width="0" height="0" style="position:absolute"><defs>
<linearGradient id="ikr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:var(--s1)"/><stop offset=".6" style="stop-color:var(--s2)"/><stop offset="1" style="stop-color:var(--s3)"/></linearGradient>
</defs></svg><div id="s">{simgeler}{alt}</div><script>
const S=document.getElementById('s'),ORTA={str(yerlesim == "orta").lower()},K={k},AMIN={amin},AMAX={amax},DG={dg};
const mk=()=>{{const d=document.createElement('div');d.className='dg';S.appendChild(d);return d}};
const ik=[...S.querySelectorAll('.ik')],N=ik.length;
const iz=[0,1,2].map(()=>[0,1,2].map(mk)),dg=[0,1,2].map(mk);
const cl=x=>Math.max(0,Math.min(1,x)),io=x=>x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2,oo=x=>1-Math.pow(1-x,3);
const yay=x=>{{const c=2.2;return 1+(c+1)*Math.pow(x-1,3)+c*Math.pow(x-1,2)}};
const L=5.6,gecmis=[];let tAn=0,son=performance.now();
const durgun=matchMedia('(prefers-reduced-motion: reduce)').matches;
function kare(now){{
 const dt=Math.min(.05,(now-son)/1000);son=now;if(!durgun)tAn+=dt;
 const t=tAn%L,W=S.clientWidth,H=S.clientHeight,cy=ORTA?(H-26)/2:H/2;
 const adim=ORTA?Math.max(AMIN,Math.min(AMAX,(W-4*K*15-30)/(N+1))):Math.max(18,Math.min(AMAX,(W-(18.6*K+DG/2+5)-DG/2-15*K-8)/((N+1)*1.22)));  // sağa açılırken esneme payı ve ışıma dahil sığsın
 let ac=0;if(t<.6)ac=0;else if(t<1.35)ac=yay(cl((t-.6)/.75));else if(t<3)ac=1;else if(t<3.55)ac=1-io(cl((t-3)/.55));
 let rot=0;if(t>4&&t<4.9)rot=yay(cl((t-4)/.9))*120;else if(t>=4.9)rot=120;
 const yr=Math.min(ac,1),a=rot*Math.PI/180;
 const tb=[[0,-15*K],[-15*K,11*K],[15*K,11*K]].map(([x,y])=>[x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a)]);
 // giriş: logo solda, sağa açılır; orta: iki yana açılır
 const cx=ORTA?W/2:18.6*K+DG/2+5,solK=ORTA?-(N+1)/2*adim*ac:0,sagK=ORTA?(N+1)/2*adim*ac:(N+1)*adim*ac;
 const pos=[[cx+tb[0][0]+(ORTA?0:adim*ac),cy+tb[0][1]+15*K*yr],[cx+tb[1][0]+solK+(ORTA?0:15*K*yr),cy+tb[1][1]-11*K*yr],[cx+tb[2][0]+sagK,cy+tb[2][1]-11*K*yr]];
 const ustO=1-.7*cl(ac*1.4),ustOp=1-cl(ac*1.6);
 dg.forEach((d,i)=>{{d.style.left=pos[i][0]+'px';d.style.top=pos[i][1]+'px';d.style.transform=i?'':'scale('+ustO+')';d.style.opacity=i?1:ustOp}});
 gecmis.unshift(pos.map(p=>p.slice()));gecmis.length=8;
 iz.forEach((g,k)=>{{const h=gecmis[2+k*2]||pos;g.forEach((d,i)=>{{d.style.left=h[i][0]+'px';d.style.top=h[i][1]+'px';
  const v=Math.hypot(h[i][0]-pos[i][0],h[i][1]-pos[i][1]);d.style.opacity=(i?1:ustOp)*Math.min(.35,v/50)*(1-k*.3);d.style.transform=i?'':'scale('+ustO+')'}})}});
 const merkez=ORTA?(N-1)/2:0;
 ik.forEach((e,i)=>{{const d=Math.abs(i-merkez),q=cl((ac-d*(ORTA?.12:.07))/(1-(ORTA?.36:.42)));
  const x=ORTA?cx+(i-merkez)*adim*oo(q):cx+15*K+adim*(1+(i)*oo(q));
  e.style.left=x+'px';e.style.top=cy+'px';e.style.opacity=q;e.style.transform='scale('+(.35+.65*q)+')';
  e.style.filter='drop-shadow(0 0 4px var(--isik)) blur('+((1-q)*4).toFixed(1)+'px)'}});
 requestAnimationFrame(kare)}}
requestAnimationFrame(kare);
</script></body></html>"""


def ust_bant():
    ekip = f'<p class="ekip">{escape(", ".join(EKIP))}</p>' if EKIP else ""
    return (f'<div class="ust-bant">{LOGO}<div><h1>Egzersiz Takibi</h1>'
            f'<p>Kamerayla tekrar sayar, formu izler, seans raporu hazırlar.</p>{ekip}</div></div>')


_OZELLIKLER = [
    ('<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/>'
     '<circle cx="12" cy="9" r="2"/><path d="M12 11v4M9 13l3-2 3 2M10 19l2-4 2 4"/>',
     "Kamerayla tekrar sayımı", "Poz tahmini eklem açılarını ölçer, her tekrarı otomatik sayar."),
    ('<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9L2.5 17.5A2 2 0 0 0 4.2 20.5h15.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
     "Anında form uyarısı", "Gövde öne eğilince ya da kol açılınca sesli olarak uyarır."),
    ('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/><path d="M8 15l2.5 2.5L16 13"/>',
     "Haftalık program", "Spor hocası günleri ve set × tekrarı belirler; sporcu takvimden izler."),
    ('<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
     "Spor hocası panosu", "Plana uyum, form gelişimi, ağrı ve zorlanma bildirimleri tek ekranda."),
]


def giris_tanitim(logo=True):
    """Giriş ekranının sol tarafı: logo, başlık, kısa açıklama ve dört temel özellik (HTML).
    logo=False: logo yerine üstte ayrı çizilen hareketli logo (hareketli_logo) kullanılır."""
    ozellikler = "".join(
        f'<div class="ozellik"><i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{svg}</svg></i><div><b>{baslik}</b><span>{metin}</span></div></div>'
        for svg, baslik, metin in _OZELLIKLER)
    ekip = f'<p class="giris-ekip">{escape(" · ".join(EKIP))}</p>' if EKIP else ""
    return (f'<div class="giris-tanitim">{LOGO if logo else ""}<h1>Egzersiz Takibi</h1>'
            f'<p class="giris-alt">Evde yapılan egzersizin doğruluğunu kamerayla ölçer: tekrarları sayar, '
            f'hatalı formu anında uyarır, spor hocası ilerlemeyi takip eder.</p><div class="ozellikler">{ozellikler}</div>{ekip}</div>')


# Giriş ekranı arka planında sırayla değişen fotoğraflar (static/giris/, kaynaklar KAYNAK.md'de).
# (dosya, aynala): aynalanan fotoğrafta kişi sağa geçer, yazıların arkasında kalmaz.
GIRIS_FOTOLARI = [("1.jpg", False), ("2.jpg", False), ("3.jpg", True), ("4.jpg", False)]
FOTO_SURE = 6  # her fotoğrafın ekranda kalma süresi (s)


def giris_arka_plan():
    """Giriş ekranı için tam sayfa, sırayla değişen fotoğraf katmanları (yalnızca CSS animasyonu).
    Soldaki örtü yazıların okunmasını sağlar; renkler tema değişkenlerinden (--zemin) gelir."""
    n, toplam = len(GIRIS_FOTOLARI), len(GIRIS_FOTOLARI) * FOTO_SURE
    gorunur = 100 / n            # her fotoğrafın döngüdeki payı (%)
    gecis = 1.5 / toplam * 100   # 1,5 sn yumuşak geçiş (%)
    katmanlar, kurallar = [], []
    for i, (dosya, ayna) in enumerate(GIRIS_FOTOLARI):
        sinif = "giris-foto ayna" if ayna else "giris-foto"
        katmanlar.append(f'<div class="{sinif}" style="background-image:url(app/static/giris/{dosya});'
                         f'animation-delay:{i * FOTO_SURE - 1.5}s"></div>')  # -1,5: ilki açılışta hemen görünsün
    for ad, on in (("giris-foto", ""), ("giris-foto-ayna", "scaleX(-1) ")):
        kurallar.append(
            f"@keyframes {ad} {{ 0% {{ opacity: 0; transform: {on}scale(1.03); }} "
            f"{gecis:.2f}% {{ opacity: 1; }} {gorunur:.2f}% {{ opacity: 1; }} "
            f"{gorunur + gecis:.2f}% {{ opacity: 0; transform: {on}scale(1.09); }} 100% {{ opacity: 0; }} }}")
    return (f"<style>{''.join(kurallar)}"
            f".giris-foto {{ animation: giris-foto {toplam}s linear infinite; }}"
            f".giris-foto.ayna {{ animation-name: giris-foto-ayna; }}</style>"
            f'<div class="giris-arka" aria-hidden="true">{"".join(katmanlar)}<div class="giris-ortu"></div></div>')


# İç sayfaların arka planındaki ışık kürelerinin renkleri (camgöbeği, mavi, koyu mavi, açık camgöbeği)
_KURE_RENK = {"koyu": ("rgba(76,195,217,.30)", "rgba(111,150,245,.28)", "rgba(46,143,201,.26)", "rgba(159,216,240,.20)"),
              "acik": ("rgba(11,141,166,.30)", "rgba(46,91,218,.26)", "rgba(111,150,245,.30)", "rgba(76,195,217,.28)")}

# İç sayfaların arka planı: kartlardaki egzersiz figürleri küçük ve soluk, kendi hareketlerini yaparak çapraz kayar.
# 5x2 figürlük tek bir döşeme SVG'si CSS arka planı olarak tekrarlanır (binlerce öğe yerine tek resim).
_DOSEME_EN, _DOSEME_BOY, _FIGUR_OLCEK = 220, 112, 0.27


@functools.lru_cache(maxsize=8)
def _figur_dosemesi(tema, hareketli=True):
    """Arka plan döşemesi (data URI). tema: "acik"/"koyu"; figürler tema renkleriyle çizilir
    (resim içindeki SVG sayfanın CSS değişkenlerini göremez)."""
    import base64
    import re
    renk = PALET[tema]
    sira = list(POZLAR)
    tanimlar = "".join(  # her figür bir kez tanımlanır, döşemede <use> ile tekrar kullanılır
        f'<g id="f{i}">{_hareketli_figur(*POZLAR[e][:3]) if hareketli else _figur(POZLAR[e][1], POZLAR[e][2])}</g>'
        for i, e in enumerate(sira))
    parcalar = []
    for r in range(2):
        for c in range(5):
            i = (c + r * 2) % 5
            x, y = c * 44 + (22 if r else 0), r * 56
            for kx in ((x, x - _DOSEME_EN) if x + 130 * _FIGUR_OLCEK > _DOSEME_EN else (x,)):  # taşan figür karşı kenardan sürsün
                parcalar.append(f'<use href="#f{i}" transform="translate({kx},{y}) scale({_FIGUR_OLCEK})"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_DOSEME_EN}" height="{_DOSEME_BOY}" '
           f'viewBox="0 0 {_DOSEME_EN} {_DOSEME_BOY}"><defs>{tanimlar}</defs>{"".join(parcalar)}</svg>')
    svg = re.sub(r"var\(--([a-z-]+)\)", lambda m: renk[m.group(1).replace("-", "_")], svg)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()



KENAR_FIGUR_SURE = FIGUR_SURE * 2  # kenar çubuğundaki büyük figür her egzersizi iki tekrar gösterir


@functools.lru_cache
def _kenar_figuru(tema, egzersiz, hareketli=True):
    """Kenar çubuğunun altındaki büyük figür (data URI): tek egzersiz, tema renkleriyle."""
    import base64
    import re
    bas, dip, izlenen = POZLAR[egzersiz][:3]
    ic = _hareketli_figur(bas, dip, izlenen) if hareketli else _figur(bas, izlenen)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 6 130 142">{ic}</svg>'
    svg = re.sub(r"var\(--([a-z-]+)\)", lambda m: PALET[tema][m.group(1).replace("-", "_")], svg)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def kenar_arka_plan(tema_tipi=None):
    """Kenar çubuğunun arka planı (HTML, st.container(key="kenar_arka") içine): üstte logonun arkasından
    aşağı doğru solan, yavaşça nefes alan mavi ışık; altta soluk, büyük bir figür sırayla egzersizleri yapar
    (her biri iki tekrar, geçişte yumuşakça değişir). Kamera açıkken çağrılmamalı.
    Hareketi azalt ayarında ışık sabit, figür ilk egzersizde durur."""
    sira = list(POZLAR)
    n = len(sira)

    def kural(tema, secici=":root"):
        p = [f"{secici} .kenar-figur.f{i} {{ background-image: url({_kenar_figuru(tema, e)}); }}" for i, e in enumerate(sira)]
        p.append(f"{secici} .kenar-figurler {{ opacity: {'.2' if tema == 'koyu' else '.16'}; }}")
        p.append(f"@media (prefers-reduced-motion: reduce) {{ {secici} .kenar-figur.f0 {{ "
                 f"background-image: url({_kenar_figuru(tema, sira[0], False)}); }} }}")
        return "".join(p)
    if tema_tipi in ("dark", "light"):
        tema_css = kural("koyu" if tema_tipi == "dark" else "acik")
    else:
        tema_css = kural("acik") + f"@media (prefers-color-scheme: dark) {{ {kural('koyu')} }}"
    gorunur = 100 / n
    return (f"<style>{tema_css}"
            "[data-testid='stSidebarContent'] { isolation: isolate; }"
            ".st-key-kenar_arka { position: absolute; inset: 0; z-index: -1; pointer-events: none; overflow: hidden; }"
            ".st-key-kenar_arka div:not(.kenar-isik):not(.kenar-figurler):not(.kenar-figur) { position: static !important; }"
            ".kenar-isik { position: absolute; left: -20%; right: -20%; top: -40px; height: 420px; "
            "background: radial-gradient(ellipse 65% 60% at 32% 24%, color-mix(in srgb, var(--vurgu) 48%, transparent), "
            "color-mix(in srgb, var(--su) 22%, transparent) 50%, transparent 78%); "
            "animation: kenar-nefes 7s ease-in-out infinite alternate; transform-origin: 32% 15%; }"
            "@keyframes kenar-nefes { from { opacity: .7; transform: scale(.94); } to { opacity: 1; transform: scale(1.06); } }"
            ".kenar-figurler { position: absolute; left: 50%; bottom: 3.4rem; width: 150px; height: 165px; transform: translateX(-50%); }"
            ".kenar-figur { position: absolute; inset: 0; background: center bottom / contain no-repeat; opacity: 0; "
            f"animation: kenar-figur {KENAR_FIGUR_SURE * n:.1f}s linear infinite; }}"
            f"@keyframes kenar-figur {{ 0% {{ opacity: 0; }} 2% {{ opacity: 1; }} {gorunur - 2:.1f}% {{ opacity: 1; }} "
            f"{gorunur + 1:.1f}% {{ opacity: 0; }} 100% {{ opacity: 0; }} }}"
            + "".join(f".kenar-figur.f{i} {{ animation-delay: {i * KENAR_FIGUR_SURE:.1f}s; }}" for i in range(n))
            + "@media (prefers-reduced-motion: reduce) { .kenar-isik, .kenar-figur { animation: none; } "
              ".kenar-figur.f0 { opacity: 1; } }"
            "</style><div class='kenar-isik'></div><div class='kenar-figurler' aria-hidden='true'>"
            + "".join(f"<div class='kenar-figur f{i}'></div>" for i in range(n)) + "</div>")

def cam_betigi():
    """Ana alandaki çerçeveli kutulara (st.container(border=True)) "cam-kutu" sınıfı ekleyen betik (components.html).
    Streamlit çerçeveli kutuyu CSS ile ayırt edilebilecek bir işaretle çizmediği için kenarlığı olanlar bulunur;
    sayfa değiştikçe MutationObserver ile tekrar işaretlenir. Gözcü ana sayfaya <script> olarak eklenir:
    components.html çerçevesi Streamlit tarafından yeniden oluşturulunca çerçevenin içindeki kod ölür,
    ana sayfadaki kod ise sayfa açık kaldıkça çalışmaya devam eder."""
    gozcu = """
(function () {
  if (window.__camKutuGozcu) return;
  let bekliyor = false;
  const isaretle = () => {
    bekliyor = false;
    document.querySelectorAll('[data-testid="stMain"] [data-testid="stVerticalBlock"]:not(.cam-kutu)').forEach(e => {
      const s = getComputedStyle(e);
      if (s.borderTopStyle !== "none" && parseFloat(s.borderTopWidth) > 0) e.classList.add("cam-kutu");
    });
  };
  const planla = () => { if (!bekliyor) { bekliyor = true; setTimeout(isaretle, 30); } };
  window.__camKutuGozcu = new MutationObserver(planla);
  window.__camKutuGozcu.observe(document.body, {childList: true, subtree: true, attributes: true, attributeFilter: ["class"]});
  isaretle();
})();"""
    return ("<script>const D = window.parent.document;"
            "if (!D.getElementById('cam-gozcu')) {"
            "const b = D.createElement('script'); b.id = 'cam-gozcu'; b.textContent = " + json.dumps(gozcu) + ";"
            "D.head.appendChild(b); }"
            "if (!D.getElementById('kopya-betik')) {"
            "const k = D.createElement('script'); k.id = 'kopya-betik'; k.textContent = " + json.dumps(_KOPYA_BETIK) + ";"
            "D.head.appendChild(k); }</script>")


# Kenar çubuğundaki "@kullanıcı adı" etiketi (hoca_karti): tıklanınca ya da Enter/boşlukla panoya kopyalar
_KOPYA_BETIK = """
(function () {
  if (window.__kopyaDinleyici) return;
  window.__kopyaDinleyici = true;
  const kopyala = (e) => {
    const m = e.textContent.trim();
    const bitti = () => {
      if (e.classList.contains("kopyalandi")) return;
      const eski = e.innerHTML;
      e.classList.add("kopyalandi");
      e.textContent = "Kopyalandı ✓";
      setTimeout(() => { e.innerHTML = eski; e.classList.remove("kopyalandi"); }, 1400);
    };
    const yedek = () => {
      const t = document.createElement("textarea"); t.value = m; document.body.appendChild(t);
      t.select(); try { document.execCommand("copy"); bitti(); } catch (_) {} t.remove();
    };
    if (navigator.clipboard) navigator.clipboard.writeText(e.dataset.kopya).then(bitti, yedek); else yedek();
  };
  document.addEventListener("click", (o) => { const e = o.target.closest(".hoca-ad"); if (e) kopyala(e); });
  document.addEventListener("keydown", (o) => {
    const e = o.target.closest && o.target.closest(".hoca-ad");
    if (e && (o.key === "Enter" || o.key === " ")) { o.preventDefault(); kopyala(e); }
  });
})();"""


def sporcu_arama_betigi():
    """Sporcularım arama kutusu: yazdıkça (Enter beklemeden) satırları tarayıcıda süzer. Betik ana sayfaya eklenir;
    components.html çerçevesi yeniden oluşunca ölmesin. Streamlit satırları yeniden çizerse süzme tekrar uygulanır."""
    betik = """
(function () {
  if (window.__sporcuArama) return;
  const kucuk = s => (s || "").toLocaleLowerCase("tr");
  const suz = () => {
    const kutu = document.querySelector('input[aria-label="Sporcu ara"]');
    if (!kutu) return;
    const aranan = kucuk(kutu.value.trim());
    let gorunen = 0;
    const satirlar = document.querySelectorAll('[class*="st-key-pano_satir_"]');
    satirlar.forEach(satir => {
      const ad = satir.querySelector("[data-ara]");
      const uyar = !aranan || kucuk(ad ? ad.dataset.ara : satir.innerText).includes(aranan);
      satir.classList.toggle("pano-gizli", !uyar);
      if (uyar) gorunen++;
    });
    const bos = document.querySelector(".pano-bos");
    if (bos) bos.style.display = gorunen ? "none" : "block";
  };
  let bekliyor = false;
  const planla = () => { if (!bekliyor) { bekliyor = true; setTimeout(() => { bekliyor = false; suz(); }, 40); } };
  document.addEventListener("input", o => { if (o.target.matches('input[aria-label="Sporcu ara"]')) suz(); }, true);
  window.__sporcuArama = new MutationObserver(planla);
  window.__sporcuArama.observe(document.body, {childList: true, subtree: true});
  suz();
})();"""
    return ("<script>const D = window.parent.document;"
            "if (!D.getElementById('sporcu-arama')) {"
            "const b = D.createElement('script'); b.id = 'sporcu-arama'; b.textContent = " + json.dumps(betik) + ";"
            "D.head.appendChild(b); }</script>")


def figur_arka_plan(tema_tipi=None):
    """Giriş sonrası sayfaların arka planı (HTML): sayfanın arkasında sabit, kayan figür deseni.
    Kamera açıkken çağrılmamalı (dikkat dağıtmasın). Hareketi azalt ayarında desen durur ve figürler sabit pozdadır."""
    def kural(tema, secici=":root"):
        kure = _KURE_RENK[tema]
        return (f"{secici} .figur-arka {{ background-image: url({_figur_dosemesi(tema)}); "
                f"opacity: {'.2' if tema == 'koyu' else '.17'}; }}"
                f"{secici} .kure-arka {{ " + " ".join(f"--k{i}: {r};" for i, r in enumerate(kure, 1)) + " }"
                f"@media (prefers-reduced-motion: reduce) {{ {secici} .figur-arka {{ animation: none; "
                f"background-image: url({_figur_dosemesi(tema, hareketli=False)}); }} }}")
    if tema_tipi in ("dark", "light"):
        tema_css = kural("koyu" if tema_tipi == "dark" else "acik")
    else:
        tema_css = kural("acik") + f"@media (prefers-color-scheme: dark) {{ {kural('koyu')} }}"
    return (f"<style>{tema_css}"
            f".figur-arka {{ position: fixed; inset: 0; z-index: -1; pointer-events: none; "
            f"background-size: {_DOSEME_EN}px {_DOSEME_BOY}px; animation: figur-kay 24s linear infinite; }}"
            f"@keyframes figur-kay {{ from {{ background-position: 0 0; }} "
            f"to {{ background-position: -{_DOSEME_EN}px -{_DOSEME_BOY}px; }} }}"
            f".stApp:has(.figur-arka), .stApp:has(.figur-arka) [data-testid=\"stHeader\"] {{ background: transparent; }}"
            f"body:has(.figur-arka) {{ background: var(--zemin); }}"
            # Işık küreleri: figürlerin arkasında büyük, bulanık ışıklar çok yavaş süzülür (logodaki küre renkleri)
            f".kure-arka {{ position: fixed; inset: 0; z-index: -2; overflow: hidden; pointer-events: none; }}"
            f".kure-arka i {{ position: absolute; border-radius: 50%; filter: blur(40px); }}"
            f".kure-arka i:nth-child(1) {{ width: 46vw; height: 46vw; left: -8vw; top: -12vw; "
            f"background: radial-gradient(circle, var(--k1), transparent 68%); animation: kure1 38s ease-in-out infinite alternate; }}"
            f".kure-arka i:nth-child(2) {{ width: 40vw; height: 40vw; right: -10vw; top: 8vh; "
            f"background: radial-gradient(circle, var(--k2), transparent 68%); animation: kure2 46s ease-in-out infinite alternate; }}"
            f".kure-arka i:nth-child(3) {{ width: 50vw; height: 50vw; left: 22vw; bottom: -26vw; "
            f"background: radial-gradient(circle, var(--k3), transparent 68%); animation: kure3 54s ease-in-out infinite alternate; }}"
            f".kure-arka i:nth-child(4) {{ width: 24vw; height: 24vw; left: 48vw; top: 18vh; "
            f"background: radial-gradient(circle, var(--k4), transparent 68%); animation: kure4 32s ease-in-out infinite alternate; }}"
            f"@keyframes kure1 {{ to {{ transform: translate(14vw, 10vh) scale(1.1); }} }}"
            f"@keyframes kure2 {{ to {{ transform: translate(-16vw, 18vh) scale(.92); }} }}"
            f"@keyframes kure3 {{ to {{ transform: translate(-12vw, -14vh) scale(1.08); }} }}"
            f"@keyframes kure4 {{ to {{ transform: translate(10vw, 24vh) scale(1.2); }} }}"
            f"@media (prefers-reduced-motion: reduce) {{ .kure-arka i {{ animation: none; }} }}"
            # Buzlu cam: çerçeveli kutular (cam_betigi işaretler) arkadaki figürleri bulanıklaştırır, kürelerin rengini alır
            f"body:has(.figur-arka) .cam-kutu {{ background: color-mix(in srgb, var(--yuzey) 62%, transparent) !important; "
            f"-webkit-backdrop-filter: blur(10px) saturate(1.3); backdrop-filter: blur(10px) saturate(1.3); "
            f"box-shadow: 0 6px 20px rgba(0, 0, 0, .08); }}"
            f"body:has(.figur-arka) .cam-kutu[class*=\"st-key-kart_sec_\"] {{ "
            f"background: color-mix(in srgb, var(--vurgu-zemin) 78%, transparent) !important; }}"
            # Cam kutudaki giriş alanları: Streamlit'in kutu rengi koyu camla aynı tonda kalıyordu; ayrı zemin + kenarlık
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stNumberInputContainer\"], "
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stSelectbox\"] div:has(> input), "
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stTextInputRootElement\"], "
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stTextArea\"] textarea {{ "
            f"background: var(--girdi) !important; border: 1px solid var(--cizgi) !important; }}"
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stNumberInputContainer\"]:focus-within, "
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stSelectbox\"] div:has(> input):focus-within, "
            f"body:has(.figur-arka) .cam-kutu [data-testid=\"stTextInputRootElement\"]:focus-within {{ "
            f"border-color: var(--vurgu) !important; }}</style>"
            f'<div class="kure-arka" aria-hidden="true"><i></i><i></i><i></i><i></i></div>'
            f'<div class="figur-arka" aria-hidden="true"></div>')


def marka(logo=True):
    """Kenar çubuğunun en üstündeki küçük logo ve uygulama adı (giriş sonrası her sayfada).
    logo=False: logo yerine üstte ayrı çizilen hareketli logo (hareketli_logo "kenar") kullanılır."""
    return (f'<div class="marka">{LOGO if logo else ""}<div><b>Egzersiz Takibi</b>'
            '<small>Poz tahmini ile hareket analizi</small></div></div>')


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


def canli_uyari(hazirlik, aci, uyarilar):
    """Kamera karesinin altındaki büyük durum bandı (HTML); sınıfı kare çerçevesinin rengini de belirler."""
    if hazirlik is not None:
        sinif, metin = "bekle", f"Yerinize geçin · {hazirlik} sn sonra sayım başlıyor"
    elif aci is None:
        sinif, metin = "bekle", "Sizi göremiyorum · tüm vücudunuz kadraja girsin"
    elif uyarilar:
        sinif, metin = "uyari", " · ".join(uyarilar)
    else:
        sinif, metin = "iyi", "Form iyi görünüyor"
    return f'<div class="kdurum {sinif}">{escape(metin)}</div>'


_IKON_DURAKLAT = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4.5" height="14" rx="1.5"/><rect x="13.5" y="5" width="4.5" height="14" rx="1.5"/></svg>'
_IKON_KAMERA = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="3" y="6.5" width="12.5" height="11" rx="2.5"/><path d="M17.5 10.5l3.7-2.3a.6.6 0 0 1 .9.5v6.6a.6.6 0 0 1-.9.5l-3.7-2.3z"/></svg>'
_IKON_BITIR = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2.5"/></svg>'


def durum_karti(tur, baslik, aciklama):
    """Duraklatma ve bitirme onayı için videonun yerine geçen kart (HTML). tur: "duraklat" | "bitir"."""
    ikon = {"bitir": _IKON_BITIR, "hazirlan": _IKON_KAMERA}.get(tur, _IKON_DURAKLAT)
    return (f'<div class="durum-karti {tur}"><div class="ikon">{ikon}</div><b>{escape(baslik)}</b>'
            f'<span>{escape(aciklama)}</span></div>')


def canli_panel(tekrar, hatali, aci, asagi, yukari, durum, uyarilar, sure_s, hedef=0, hazirlik=None,
                taraf=None, egzersiz=None, form_goster=True, set_yazisi=None,
                son_tekrar_s=None, son_tekrar_hatali=False, uyari_s=None):
    """Kameranın yanındaki büyük sayaç paneli (HTML).
    Form uyarısı varsa panelin çerçevesi amber olur (uzaktan da fark edilsin).
    taraf: ölçülen yan ("sol" / "sag"), panelde gösterilir.
    egzersiz: evre cümlesini egzersize göre seçmek için.
    form_goster: False ise form yazısı panelde değil, görüntünün altındaki bantta (canli_uyari) gösterilir.
    set_yazisi: üst satırdaki etiket (ör. "Set 2 / 3").
    son_tekrar_s / uyari_s: son tekrardan / yeni form uyarısından bu yana geçen süre (s); animasyon için."""
    hedef_html = f'<span class="hedef"> / {hedef} tekrar</span>' if hedef else '<span class="hedef"> tekrar</span>'
    ilerleme = ""
    if hedef:  # hedefe doğru dolan çubuk; hedefe ulaşınca yeşil
        oran = min(tekrar / hedef, 1) * 100
        ilerleme = (f'<div class="ilerleme{" tamam" if tekrar >= hedef else ""}" role="progressbar" aria-valuenow="{oran:.0f}">'
                    f'<div style="width:{oran:.0f}%"></div></div>')

    evre = ""
    if hazirlik is not None:
        form = f'<div class="form bekle">Yerinize geçin, {hazirlik} sn sonra sayım başlıyor.</div>'
    elif aci is None:
        form = '<div class="form bekle">Sizi göremiyorum. Tüm vücudunuz kadraja girsin.</div>'
    else:
        salla = (f' salla" style="animation-delay:-{uyari_s:.2f}s'
                 if uyari_s is not None and uyari_s < SALLA_SURE else "")
        form = (f'<div class="form uyari{salla}">{escape(" · ".join(uyarilar))}</div>' if uyarilar
                else '<div class="form iyi">Form iyi görünüyor</div>')
        dip, baslangic = EVRE_METNI.get(egzersiz, EVRE_VARSAYILAN)
        evre = f'<div class="evre">{dip if durum == "asagi" else baslangic}</div>'

    dk, sn = divmod(int(sure_s), 60)
    uyari_var = hazirlik is None and aci is not None and bool(uyarilar)
    return "".join([
        f'<div class="panel{" uyari-var" if uyari_var else ""}">',
        f'<div class="ust"><span class="set-etiket">{escape(set_yazisi or "Antrenman")}</span><span>{dk}:{sn:02d}</span></div>',
        # Yeni tekrarda sayı "pop" yapar (doğruda yeşil, hatalıda amber); panel her karede yeniden çizildiği için
        # animasyon geçen süre kadar geriden (negatif gecikme) başlatılır
        (f'<div class="sayi pop {"hatali" if son_tekrar_hatali else "dogru"}" '
         f'style="animation-delay:-{son_tekrar_s:.2f}s">{tekrar}{hedef_html}</div>'
         if son_tekrar_s is not None and son_tekrar_s < POP_SURE and hazirlik is None
         else f'<div class="sayi">{tekrar}{hedef_html}</div>'),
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
        form if form_goster else "",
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
_AYAKTA = {"bas": (61, 17), "omuz": (60, 34), "dirsek": (54, 58), "bilek": (50, 81),
           "kalca": (62, 80), "diz": (59, 110), "ayak": (62, 140)}
POZLAR = {
    "squat": (_AYAKTA,
              {"bas": (48, 52), "omuz": (54, 66), "dirsek": (38, 72), "bilek": (22, 72),
               "kalca": (78, 102), "diz": (48, 112), "ayak": (56, 140)},
              ("kalca", "diz", "ayak"), ("Ayakta", "Çömelmiş")),
    "curl": (_AYAKTA,
             {**_AYAKTA, "dirsek": (56, 59), "bilek": (40, 42)},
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
        stil = "stroke:var(--vurgu);stroke-width:7" if (a, b) in vurgulu else "stroke:var(--soluk);stroke-width:5.5"
        p.append(cizgi(a, b, stil))
    p.append(cizgi("omuz", "bas", "stroke:var(--soluk);stroke-width:5.5"))
    p.append(daire("bas", 9.5, "fill:var(--soluk)"))
    p.append(daire(izlenen[1], 6.5, "fill:var(--su);stroke:var(--yuzey)", ' stroke-width="2.5"'))
    return "".join(p)


# Hareketli figürün zamanlaması: başlangıç -> dip (yumuşak) -> kısa bekleme -> başlangıç -> kısa bekleme
_ANIM_ZAMAN = "0;0.4;0.55;0.95;1"
_ANIM_EGRI = "0.45 0 0.55 1;0 0 1 1;0.45 0 0.55 1;0 0 1 1"


def _anim(ozellik, bas, dip):
    """SVG (SMIL) animasyonu: özellik değeri bas -> dip -> bas arasında gidip gelir."""
    return (f'<animate attributeName="{ozellik}" values="{bas};{dip};{dip};{bas};{bas}" '
            f'keyTimes="{_ANIM_ZAMAN}" calcMode="spline" keySplines="{_ANIM_EGRI}" '
            f'dur="{FIGUR_SURE}s" repeatCount="indefinite"/>')


def _hareketli_figur(bas, dip, izlenen, dx=0):
    """_figur'un hareketli hali: her kemik ve eklem başlangıç ile dip pozu arasında gidip gelir."""
    def n(poz, ad):
        x, y = poz[ad]
        return x + dx, y

    def cizgi(a, b, stil):
        (x1, y1), (x2, y2) = n(bas, a), n(bas, b)
        (u1, v1), (u2, v2) = n(dip, a), n(dip, b)
        return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" style="{stil}" stroke-linecap="round">'
                f'{_anim("x1", x1, u1)}{_anim("y1", y1, v1)}{_anim("x2", x2, u2)}{_anim("y2", y2, v2)}</line>')

    def daire(ad, r, stil, ek=""):
        (x, y), (u, v) = n(bas, ad), n(dip, ad)
        return (f'<circle cx="{x}" cy="{y}" r="{r}" style="{stil}"{ek}>'
                f'{_anim("cx", x, u)}{_anim("cy", y, v)}</circle>')

    vurgulu = {(izlenen[0], izlenen[1]), (izlenen[1], izlenen[2]),
               (izlenen[1], izlenen[0]), (izlenen[2], izlenen[1])}
    p = [cizgi(a, b, "stroke:var(--vurgu);stroke-width:5" if (a, b) in vurgulu
               else "stroke:var(--soluk);stroke-width:4") for a, b in _KEMIKLER]
    p.append(cizgi("omuz", "bas", "stroke:var(--soluk);stroke-width:4"))
    p.append(daire("bas", 8, "fill:var(--soluk)"))
    p.append(daire(izlenen[1], 5.5, "fill:var(--su);stroke:var(--yuzey)", ' stroke-width="2"'))
    return "".join(p)


def kart_simgesi(egzersiz, boyut=76):
    """Kartlardaki küçük simge: normalde hareketin dibindeki poz; imleç karta gelince
    (CSS ile) hareketli figür görünür ve egzersizi yapar."""
    bas, dip, izlenen, _ = POZLAR[egzersiz]
    return (f'<svg width="{boyut}" height="{boyut}" viewBox="0 0 130 150" aria-hidden="true">'
            f'<line x1="4" y1="143" x2="126" y2="143" style="stroke:var(--cizgi);stroke-width:3"/>'
            f'<g class="durgun">{_figur(dip, izlenen)}</g>'
            f'<g class="hareketli">{_figur(bas, izlenen, hedef=dip)}</g></svg>')


KISA_AD = {"squat": "Squat", "curl": "Curl", "omuz": "Omuz", "sinav": "Şınav", "kopru": "Köprü"}  # haftalık şerit için
KART_RENK = {"squat": "#6F96F5", "curl": "#6F96F5", "omuz": "#6F96F5", "sinav": "#6F96F5", "kopru": "#6F96F5"}  # tek vurgu rengi
_GUN_HARF = ("P", "S", "Ç", "P", "C", "C", "P")


def kart_html(ad, baslik, aciklama, p=None, plan_bugun=None, bugun_gunu=0, rozet=""):
    """Egzersiz kartı (HTML): figür, başlık ve tek satır özet (programdaysa "3 × 10 tekrar"). Bugün sırası gelen
    egzersizin figürü sürekli hareket eder. Günler ve set durumu üstteki haftalık plan kartında zaten var."""
    renk = KART_RENK.get(ad, "#6F96F5")
    oynat = bool(plan_bugun and plan_bugun["yapilan"] < plan_bugun["set"])
    sinif = "kart kart-canli" + (" kart-oynat" if oynat else "")
    simge = kart_simgesi(ad, 132) if ad in KART_BILGI else ""
    if p:
        bilgi = (f'<em class="kart-chip">{p["set"]} × {p["hedef"]} tekrar</em>' if p["hedef"] else
                 f'<em class="kart-chip">{p["set"]} set</em>')
    else:
        bilgi = f'<span>{escape(aciklama)}</span>'
    return (f'<div class="{sinif}" style="--vurgu:{renk};--vurgu-zemin:{renk}22">'
            f'<div class="kart-sahne">{rozet}{simge}</div>'
            f'<div class="kart-metin"><b>{escape(baslik)}</b>{bilgi}</div></div>')


def nasil_durmali(egzersiz):
    """Hareketi döngüyle gösteren çöp adam; altında o anki evrenin adı.
    "Hareketi azalt" ayarı açıksa (CSS) başlangıç ve dip pozu yan yana sabit gösterilir."""
    bas, dip, izlenen, (ad1, ad2) = POZLAR[egzersiz]

    def etiket(metin, gorunur, gizli):
        return (f'<text x="80" y="166" text-anchor="middle" font-size="13" style="fill:var(--soluk)" opacity="{gorunur}">'
                f'{escape(metin)}<animate attributeName="opacity" values="{gorunur};{gizli};{gizli};{gorunur};{gorunur}" '
                f'keyTimes="{_ANIM_ZAMAN}" dur="{FIGUR_SURE}s" repeatCount="indefinite"/></text>')

    hareketli = (f'<svg class="hareketli" viewBox="0 0 160 172" width="100%" role="img" '
                 f'aria-label="{escape(KART_BILGI[egzersiz][0])}: {escape(ad1)} ve {escape(ad2)} arasında hareket, yandan görünüm">'
                 f'<line x1="6" y1="143" x2="154" y2="143" style="stroke:var(--cizgi);stroke-width:3"/>'
                 f'{_hareketli_figur(bas, dip, izlenen, dx=15)}'
                 f'{etiket(ad1, 1, 0)}{etiket(ad2, 0, 1)}</svg>')
    svg = (f'<svg class="sabit" viewBox="0 0 300 172" width="100%" role="img" '
           f'aria-label="{escape(KART_BILGI[egzersiz][0])}: {escape(ad1)} ve {escape(ad2)} pozları, yandan görünüm">'
           f'<line x1="6" y1="143" x2="294" y2="143" style="stroke:var(--cizgi);stroke-width:3"/>'
           f'{_figur(bas, izlenen, dx=10)}'
           f'<path d="M142 80 h18 m-6 -6 l6 6 l-6 6" fill="none" style="stroke:var(--soluk)" stroke-width="2.5" '
           f'stroke-linecap="round" stroke-linejoin="round"/>'
           f'{_figur(dip, izlenen, dx=160)}'
           f'<text x="75" y="165" text-anchor="middle" font-size="13" style="fill:var(--soluk)">{escape(ad1)}</text>'
           f'<text x="225" y="165" text-anchor="middle" font-size="13" style="fill:var(--soluk)">{escape(ad2)}</text>'
           f'</svg>')
    return (f'<div class="durus">{hareketli}{svg}<p>Kameranın göreceği görüntü: yandan; <b>sol ya da sağ yanınız</b> kameraya dönük olabilir. '
            f'Mavi nokta ölçülen eklem.</p></div>')


# Rozet renkleri (ana, koyu alt kenar) ve beyaz simgeler (24x24 SVG yolları)
ROZET_STIL = {
    "seri":     ("#FF9600", "#E07E00"),
    "sadik":    ("#FFC800", "#E0A800"),
    "hedef":    ("#58CC02", "#46A302"),
    "tekrar":   ("#CE82FF", "#A568CC"),
    "form":     ("#1CB0F6", "#1899D6"),
    "kusursuz": ("#FF4B4B", "#D63F3F"),
}
_KILITLI = ("#B7BEC9", "#9AA3B0")
_ALEV = "M12 2c.6 3.2 4.6 5.6 4.6 10.4A4.6 4.6 0 0 1 7.4 12.4c0-1.9.8-3.3 1.8-4.4.2 1.5 1 2.5 2 2.5C11.2 7.6 11.6 5 12 2z"
_SIMGE = {
    "seri": f'<path d="{_ALEV}" fill="#fff"/><path d="M12 11c.3 1.4 2 2.4 2 4.3a2 2 0 0 1-4 0c0-1.3.9-2.2 2-4.3z" fill="#FFC800"/>',
    "sadik": '<rect x="4" y="5" width="16" height="15" rx="3" fill="#fff"/><rect x="4" y="5" width="16" height="4.5" rx="2" fill="#fff" opacity=".7"/>'
             '<path d="M8 3v4M16 3v4" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>'
             '<path d="M8.5 14.5l2.3 2.3 4.7-4.8" stroke="currentColor" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "hedef": '<path d="M6 21V4" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>'
             '<path d="M6 4.5c3-1.8 5.5 1.8 8.5 0s4-.6 4-.6v8.6s-1 -1.2-4 .6-5.5-1.8-8.5 0z" fill="#fff"/>',
    "tekrar": '<rect x="2" y="9" width="3" height="6" rx="1" fill="#fff"/><rect x="19" y="9" width="3" height="6" rx="1" fill="#fff"/>'
              '<rect x="5" y="6.5" width="3.5" height="11" rx="1.2" fill="#fff"/><rect x="15.5" y="6.5" width="3.5" height="11" rx="1.2" fill="#fff"/>'
              '<rect x="8.5" y="10.8" width="7" height="2.4" fill="#fff"/>',
    "form": '<path d="M12 2.5l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.3l-5.8 3.1 1.1-6.5-4.7-4.6 6.5-.9z" fill="#fff"/>',
    "kusursuz": '<circle cx="12" cy="12" r="9.5" fill="#fff"/><circle cx="12" cy="12" r="6" fill="currentColor"/>'
                '<circle cx="12" cy="12" r="2.6" fill="#fff"/>',
}


def _altigen(renk, koyu, simge):
    """Duolingo tarzı 3B görünümlü altıgen rozet: koyu alt katman + renkli üst katman + parlaklık + simge."""
    ust = "M50 4 L90 26 L90 70 L50 92 L10 70 L10 26 Z"
    return (f'<svg viewBox="0 0 100 104" style="color:{koyu}">'
            f'<path d="{ust}" transform="translate(0 8)" fill="{koyu}" stroke="{koyu}" stroke-width="8" stroke-linejoin="round"/>'
            f'<path d="{ust}" fill="{renk}" stroke="{renk}" stroke-width="8" stroke-linejoin="round"/>'
            f'<path d="M50 10 L84 29 L84 40 Q50 30 16 40 L16 29 Z" fill="#fff" opacity=".18"/>'
            f'<g transform="translate(26 24) scale(2)">{simge}</g></svg>')


def rozet_paneli(rozetler, seri, en_uzun_seri, hafta):
    """Seri kartı (hafta şeridiyle) ve seviyeli rozet listesi (HTML). rozetler: rozetler.rozetler() çıktısı."""
    alev_renk = "#FF9600" if seri else _KILITLI[0]
    alev = f'<svg viewBox="0 0 24 28"><path d="{_ALEV}" transform="translate(0 2) scale(1.05)" fill="{alev_renk}"/></svg>'
    alt = (f"günlük seri · en uzun {en_uzun_seri} gün" if seri else
           "Bugün antrenman yaparak seriyi başlatın")
    gunler = "".join(f'<div class="gun{" yapildi" if g["yapildi"] else ""}{" bugun" if g["bugun"] else ""}'
                     f'{" gelecek" if g["gelecek"] else ""}"><i>✓</i>{g["gun"]}</div>' for g in hafta)
    seri_html = (f'<div class="seri-kart"><div class="seri-sayi{"" if seri else " sonuk"}">{alev}'
                 f'<div><b>{seri}</b><small>{alt}</small></div></div><div class="hafta">{gunler}</div></div>')
    satirlar = []
    for r in rozetler:
        renk, koyu = ROZET_STIL[r["kod"]] if r["seviye"] else _KILITLI
        yuzde = 100 if r["tamam"] else 100 * min(r["deger"], r["hedef"]) / r["hedef"]
        sev = "TAMAM" if r["tamam"] else f"SEVİYE {r['seviye']}" if r["seviye"] else "KİLİTLİ"
        cubuk_renk = ROZET_STIL[r["kod"]][0]
        ilerleme_yazi = "✓" if r["tamam"] else f"{min(r['deger'], r['hedef'])} / {r['hedef']}"
        satirlar.append(
            f'<div class="rozet-satir"><div class="rozet-gorsel">{_altigen(renk, koyu, _SIMGE[r["kod"]])}'
            f'<span class="sev" style="background:{koyu}">{sev}</span></div>'
            f'<div class="rozet-bilgi"><b>{escape(r["ad"])}</b><small>{escape(r["aciklama"])}</small>'
            f'<div class="ilerleme"><span style="width:{yuzde:.0f}%;background:{cubuk_renk}"></span>'
            f'<em>{ilerleme_yazi}</em>'
            f'</div></div></div>')
    return seri_html + f'<div class="rozet-liste">{"".join(satirlar)}</div>'


_KUPA = ('<path d="M7 3h10v5a5 5 0 0 1-10 0z" fill="#FFC800"/><path d="M7 5H4v1.5A3.5 3.5 0 0 0 7.5 10M17 5h3v1.5'
         'A3.5 3.5 0 0 1 16.5 10" stroke="#FFC800" stroke-width="1.8" fill="none"/><rect x="10.8" y="12.5" width="2.4" '
         'height="4" fill="#E0A800"/><rect x="7.5" y="16.5" width="9" height="3.5" rx="1" fill="#E0A800"/>')
_KILIT = ('<svg viewBox="0 0 24 24"><rect x="4.5" y="10" width="15" height="11" rx="2.5" fill="#FFC800"/>'
          '<path d="M8 10V7.5a4 4 0 0 1 8 0V10" stroke="#9AA3B0" stroke-width="2.4" fill="none"/></svg>')


def _mini_altigen(renk):
    return (f'<svg viewBox="0 0 20 22"><path d="M10 1.5 18 6v9l-8 4.5L2 15V6z" fill="{renk}" '
            f'stroke="{renk}" stroke-width="2" stroke-linejoin="round"/></svg>')


# Özet kartlarının 3B görünümlü simgeleri (animasyonlar css() içinde .oz-alev / .oz-rozet / .oz-kupa)
_ALEV_3B = """<svg class="oz3 oz-alev{sonuk}" viewBox="0 0 32 40" aria-hidden="true"><defs>
<radialGradient id="oz-a-isik" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFB347" stop-opacity=".9"/><stop offset="1" stop-color="#FF6A00" stop-opacity="0"/></radialGradient>
<linearGradient id="oz-a-dis" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#E8380D"/><stop offset=".55" stop-color="#FF7A00"/><stop offset="1" stop-color="#FFB020"/></linearGradient>
<linearGradient id="oz-a-orta" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#FF9500"/><stop offset="1" stop-color="#FFD43B"/></linearGradient>
<linearGradient id="oz-a-ic" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#FFF6D5"/><stop offset="1" stop-color="#FFE680"/></linearGradient>
<linearGradient id="oz-a-golge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#7A1A00" stop-opacity=".35"/></linearGradient>
</defs>
<ellipse class="isik" cx="16" cy="31" rx="13" ry="8" fill="url(#oz-a-isik)"/>
<g class="k dis"><path d="M16 2C18 9 26 13 26 24C26 31 21.5 36 16 36C10.5 36 6 31 6 24C6 18 10 15 11 10C13 13 14 15 15 15C15 10 14 6 16 2Z" fill="url(#oz-a-dis)"/>
<path d="M16 2C18 9 26 13 26 24C26 31 21.5 36 16 36C19 33 21 29 20.5 24C20 18 17 12 16 2Z" fill="url(#oz-a-golge)"/></g>
<path class="k orta" d="M16 12C17 17 22 19 22 26C22 30.5 19.3 33.5 16 33.5C12.7 33.5 10 30.5 10 26C10 22 13 20 14 17C15 19 16 19.5 16.5 19.5C16.5 17 15.5 15 16 12Z" fill="url(#oz-a-orta)"/>
<path class="k ic" d="M16 22C17 25 19.5 26 19.5 29C19.5 31.4 18 33 16 33C14 33 12.5 31.4 12.5 29C12.5 26.5 14.5 25.5 16 22Z" fill="url(#oz-a-ic)"/>
<circle class="kv" cx="13" cy="14" r="1.1" fill="#FFC94D"/><circle class="kv kv2" cx="19" cy="11" r=".9" fill="#FFB020"/><circle class="kv kv3" cx="16" cy="8" r=".8" fill="#FFE08A"/>
</svg>"""

_ROZET_3B = """<svg class="oz3 oz-rozet" viewBox="0 0 32 40" aria-hidden="true"><defs>
<linearGradient id="oz-r-yuz" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#E9C2FF"/><stop offset=".5" stop-color="#C77DFF"/><stop offset="1" stop-color="#9B4DE0"/></linearGradient>
<linearGradient id="oz-r-isik" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".85"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="oz-r-kes"><path d="M16 3 29 10.5v15L16 33 3 25.5v-15z"/></clipPath>
</defs>
<ellipse class="oz-rozet-golge" cx="16" cy="37.5" rx="9" ry="1.8" fill="#6B2FA0"/>
<path d="M16 3 29 10.5 24 13.2 16 8.6z" fill="#F3DBFF"/><path d="M29 10.5v15l-5-2.8v-9.5z" fill="#A855E8"/>
<path d="M29 25.5 16 33v-5.6l8-4.7z" fill="#7E30C2"/><path d="M16 33 3 25.5l5-2.8 8 4.7z" fill="#8C3BD1"/>
<path d="M3 25.5v-15l5 2.7v9.5z" fill="#C88CFF"/><path d="M3 10.5 16 3v5.6l-8 4.6z" fill="#E3B8FF"/>
<path d="M16 8.6 24 13.2v9.5L16 27.4 8 22.7v-9.5z" fill="url(#oz-r-yuz)"/>
<path d="M16 12l1.3 2.7 3 .4-2.2 2.1.5 3L16 18.8l-2.6 1.4.5-3-2.2-2.1 3-.4z" fill="#fff" opacity=".9"/>
<g clip-path="url(#oz-r-kes)"><rect class="parilti" x="2" y="0" width="7" height="40" fill="url(#oz-r-isik)" transform="skewX(-18)"/></g>
</svg>"""

_KUPA_3B = """<svg class="oz3 oz-kupa" viewBox="0 0 32 40" aria-hidden="true"><defs>
<linearGradient id="oz-k-altin" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFE9A8"/><stop offset=".35" stop-color="#FFC928"/><stop offset=".75" stop-color="#E9A000"/><stop offset="1" stop-color="#B87400"/></linearGradient>
<linearGradient id="oz-k-taban" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#C98A16"/><stop offset=".5" stop-color="#9A6409"/><stop offset="1" stop-color="#6E4504"/></linearGradient>
<linearGradient id="oz-k-isik" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="oz-k-kes"><path d="M8.5 5H23.5V13C23.5 18.5 20.2 22 16 22C11.8 22 8.5 18.5 8.5 13Z"/></clipPath>
</defs>
<ellipse cx="16" cy="37.6" rx="9.5" ry="1.6" fill="#8A5A00" opacity=".3"/>
<g class="govde">
<path d="M8.6 7.5H5C5 12.5 6.8 15.6 9.8 16.6" fill="none" stroke="#C98A10" stroke-width="2.2" stroke-linecap="round"/>
<path d="M23.4 7.5H27C27 12.5 25.2 15.6 22.2 16.6" fill="none" stroke="#E0A21A" stroke-width="2.2" stroke-linecap="round"/>
<path d="M8.5 5H23.5V13C23.5 18.5 20.2 22 16 22C11.8 22 8.5 18.5 8.5 13Z" fill="url(#oz-k-altin)"/>
<ellipse cx="16" cy="5" rx="7.5" ry="1.7" fill="#FFF1C4"/><ellipse cx="16" cy="5.2" rx="6" ry="1" fill="#D99A0E"/>
<path d="M16 9.2l1.2 2.4 2.6.4-1.9 1.8.5 2.6L16 15.2l-2.4 1.2.5-2.6-1.9-1.8 2.6-.4z" fill="#FFF6D8"/>
<g clip-path="url(#oz-k-kes)"><rect class="parilti" x="4" y="0" width="5" height="26" fill="url(#oz-k-isik)" transform="skewX(-15)"/></g>
<path d="M14.3 21.5h3.4l.6 5h-4.6z" fill="url(#oz-k-altin)"/>
<rect x="11" y="26.3" width="10" height="3.4" rx="1" fill="url(#oz-k-altin)"/>
<path d="M9.8 29.6H22.2L23.4 35.4H8.6Z" fill="url(#oz-k-taban)"/><rect x="12.6" y="31.2" width="6.8" height="2.4" rx=".6" fill="#FFD866" opacity=".85"/>
</g></svg>"""


def ozet_kartlari(seri, en_uzun, rozetler, lig_satiri):
    """Ana sayfadaki üç özet kartı (HTML): seri, rozetler, haftalık lig.
    lig_satiri: (büyük yazı, alt yazı) ör. ("2. sıra", "3 kişi · 120 puan · 3 gün kaldı")."""
    kazanilan = sum(1 for r in rozetler if r["seviye"])
    # 6 rozetin her biri küçük altıgen: renkli = en az 1. seviye açık, gri = henüz kilitli
    mini = "".join(
        f'<span title="{escape(r["ad"])}{" · seviye " + str(r["seviye"]) if r["seviye"] else " · kilitli"}">'
        + _mini_altigen("#6F96F5" if r["seviye"] else _KILITLI[0]).replace("<svg ", '<svg style="width:26px;height:29px" ')
        + "</span>" for r in rozetler)
    siradaki = max((r for r in rozetler if not r["tamam"]), key=lambda r: r["deger"] / r["hedef"], default=None)
    if siradaki:  # en çok ilerlemiş rozet: sporcunun bir sonraki hedefi
        kalan = max(siradaki["hedef"] - siradaki["deger"], 0)
        yuzde = 100 * min(siradaki["deger"], siradaki["hedef"]) / siradaki["hedef"]
        siradaki_html = (f'<small class="siradaki" style="display:block;margin-top:.7rem"><b>{escape(siradaki["ad"])}</b> için: {escape(siradaki["aciklama"])} · {siradaki["deger"]}/{siradaki["hedef"]}</small>'
                         f'<div class="pano-cubuk"><i style="width:{yuzde:.0f}%;background:#6F96F5"></i></div>')
    else:
        siradaki_html = "<small>Bütün rozetler tamamlandı</small>"
    lig_buyuk, lig_alt = lig_satiri
    return (
        '<div class="ozet-satir">'
        f'<div class="ozet-kart"><div class="ikon ik-alev" style="background:rgba(255,150,0,.14)">'
        f'{_ALEV_3B.replace("{sonuk}", "" if seri else " sonuk")}</div>'
        f'<div><span>Antrenman serisi</span><b>{seri} gün</b><small>En uzun {en_uzun} gün · dinlenme bozmaz</small></div></div>'
        f'<div class="ozet-kart"><div class="ikon ik-kupa" style="background:rgba(255,200,0,.14)">'
        f'{_KUPA_3B}</div>'
        f'<div><span>Haftalık lig</span><b>{escape(lig_buyuk)}</b><small>{escape(lig_alt)}</small></div></div>'
        '</div>')


def ayar_kutucuklari(kimden, izlenen, program, asagi, yukari, bolum="hepsi"):
    """Sporcunun görüp değiştiremediği ayarlar (HTML): günler, set × tekrar, süre, eşikler.
    program: bu egzersizin program kaydı ya da None (varsayılan ayarlar)."""
    from plan import gun_metni

    def hucre(ad, deger, birim=""):
        return f'<div class="ayar-hucre"><span>{ad}</span><b>{deger}{f"<em>{birim}</em>" if birim else ""}</b></div>'
    p = program or {"hedef": 0, "sure": 0, "set": 1, "gunler": list(range(7))}
    talimat = (f'<div class="talimat"><span>Spor hocanızın talimatı</span>{escape(p["talimat"])}</div>'
               if p.get("talimat") else "")
    if p["hedef"]:
        hedef = f"{p['set']} × {p['hedef']}" if p["set"] > 1 else p["hedef"]
    else:
        hedef = f"{p['set']} set" if p["set"] > 1 else "Sınırsız"
    if bolum == "talimat":  # hocanın notu her zaman görünür; ayar kutuları isteğe bağlı açılır bölümde
        return talimat
    return ((talimat if bolum == "hepsi" else "") + f'<div class="ayar-kutu"><div class="ayar-ust"><b>{_KILIT}{escape(kimden)}</b>'
            f'<small>Yalnızca spor hocanız değiştirebilir</small></div><div class="ayar-izgara">'
            + hucre("Günler", gun_metni(p["gunler"]))
            + hucre("Set × tekrar" if p["set"] > 1 else "Hedef", hedef, "tekrar" if p["hedef"] else "")
            + hucre("Süre", p["sure"] or "Sınırsız", "sn" if p["sure"] else "")
            + hucre("Aşağı eşiği", f"{int(asagi)}°") + hucre("Yukarı eşiği", f"{int(yukari)}°")
            + f'</div><div class="ayar-alt">İzlenen: {escape(izlenen)}. Açı aşağı eşiğinin altına inip yukarı '
              f'eşiğinin üstüne çıkınca 1 tekrar sayılır.</div></div>')


def hafta_plani_html(hafta, adlar, gun_kisa, gun_uzun, sonraki, sahip="Bugünkü program"):
    """Antrenman sayfasındaki haftalık plan kartı (HTML): üstte bugünün ilerlemesi, altında 7 günlük şerit.
    hafta: plan.hafta_plani() çıktısı; adlar: {egz: görünen ad}; sonraki: sıradaki antrenman günü yazısı."""
    bugun = next(g for g in hafta if g["bugun"])
    yapilan = sum(p["yapilan"] for p in bugun["plan"])
    toplam = sum(p["set"] for p in bugun["plan"])
    gun_adi = gun_uzun[bugun["tarih"].weekday()]
    if toplam:
        durum = "Bugünün programı tamamlandı! 🎉" if yapilan >= toplam else f"{yapilan} / {toplam} set tamamlandı"
        ust = (f'<div class="plan-ust"><div><span>{sahip} · {gun_adi}</span><b>{durum}</b></div>'
               f'<div class="plan-cubuk"><i style="width:{100 * yapilan / toplam:.0f}%"></i></div></div>')
    else:
        ust = (f'<div class="plan-ust"><div><span>{sahip} · {gun_adi}</span><b>Bugün dinlenme günü</b>'
               f'<small>{"Sıradaki antrenman: " + escape(sonraki) if sonraki else ""}</small></div></div>')
    sutunlar = []
    for g in hafta:
        sinif = "plan-gun" + (" bugun" if g["bugun"] else "") + (" gecmis" if g["gecmis"] else "")
        satirlar = [plan_satiri(p, adlar[p["egz"]], g["gecmis"]) for p in g["plan"]]
        icerik = "".join(satirlar) or '<div class="plan-dinlenme">Dinlenme</div>'
        sutunlar.append(f'<div class="{sinif}"><div class="plan-tarih"><span>{gun_kisa[g["tarih"].weekday()]}</span>'
                        f'<b>{g["tarih"].day}</b></div>{icerik}</div>')
    lejant = ('<div class="plan-lejant"><span><i class="tamam"></i>Tamam</span><span><i class="eksik"></i>Yarım</span>'
              '<span><i class="kacti"></i>Kaçırıldı</span><span><i class="bekliyor"></i>Planlı</span></div>')
    return f'<div class="plan-kart">{ust}<div class="plan-hafta">{"".join(sutunlar)}</div>{lejant}</div>'


def plan_satiri(p, ad, gecmis, genis=False):
    """Plandaki bir egzersiz (HTML): ad, set × tekrar ve durum (✓ tamam, 1/3 eksik, ✕ kaçırıldı)."""
    if p["yapilan"] >= p["set"]:
        durum, isaret = "tamam", "✓" if not genis else "✓ Tamamlandı"
    elif gecmis:
        durum, isaret = ("eksik", f"{p['yapilan']}/{p['set']}") if p["yapilan"] else ("kacti", "✕" if not genis else "Kaçırıldı")
    else:
        durum, isaret = ("eksik" if p["yapilan"] else "bekliyor"), f"{p['yapilan']}/{p['set']}"
    if genis and durum in ("eksik", "bekliyor"):
        isaret += " set"
    tekrar = (f"{p['set']} set × {p['hedef']} tekrar" if genis else f"{p['set']}×{p['hedef']}") \
        if p["hedef"] else f"{p['set']} set"
    return (f'<div class="plan-egz {durum}{" genis" if genis else ""}"><b>{escape(ad)}</b>'
            f'<small>{tekrar}</small><em>{isaret}</em></div>')


def takvim_hucresi(gun, seanslar, plan_durumu):
    """Takvimde bir günün düğme etiketi ve sınıf eki: (markdown etiket, "iyi"/"orta"/"zayif"/"kacti"/"planli"/"bos").
    Antrenman günleri ortalama doğru form oranına göre renklenir; plan durumu (plan.gun_durumu) da yazılır."""
    if seanslar:
        tekrar = sum(k["toplam_tekrar"] for k in seanslar)
        oran = (sum(k["toplam_tekrar"] * k["dogru_orani"] for k in seanslar) / tekrar) if tekrar else 0
        sinif = "iyi" if oran >= 80 else "orta" if oran >= 50 else "zayif"
        renk = {"iyi": "green", "orta": "orange", "zayif": "red"}[sinif]
        etiket = f"**{gun}**  \n:gray[{len(seanslar)} seans]  \n:{renk}[**%{oran:.0f}**]" if tekrar else \
            f"**{gun}**  \n:gray[{len(seanslar)} seans]"
        return etiket, sinif + ("-tamam" if plan_durumu == "tamam" else "")  # tamam: köşede yeşil onay işareti
    if plan_durumu == "kacti":
        return f"**{gun}**  \n:red[Kaçırıldı]", "kacti"
    if plan_durumu == "plan":
        return f"**{gun}**  \n:blue[Planlı]", "planli"
    return f"**{gun}**", "bos"


def takvim_lejant(plan_var):
    return ('<div class="tk-lejant"><span style="font-weight:700;color:var(--murekkep)">Günün doğru tekrar oranı:</span>'
            '<span><i class="iyi"></i>%80 ve üstü</span>'
            '<span><i class="orta"></i>%50–79</span><span><i class="zayif"></i>%50 altı</span>'
            + ('<span><i class="planli"></i>Planlı</span><span><i class="kacti"></i>Kaçırıldı</span>'
               '<span><i class="tamam-isaret"></i>Günün programı tamam</span>' if plan_var else "") + '</div>')


def kutlama_karti(baslik, alt, puan, iyi=True):
    """Seans/set bitince gösterilen kutlama kartı (HTML): büyük onay işareti, başlık, özet ve kazanılan puan."""
    renk = "#58CC02" if iyi else "#FF9600"
    isaret = ('<path d="M7 12.5l3.2 3.2L17 9" stroke="#fff" stroke-width="2.6" fill="none" stroke-linecap="round" '
              'stroke-linejoin="round"/>' if iyi else
              '<path d="M12 7v6M12 16.5v.5" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>')
    puan_html = f'<div class="kutlama-puan"><b>+{puan}</b><span>lig puanı</span></div>' if puan else ""
    return (f'<div class="kutlama" style="--k:{renk}"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" '
            f'fill="{renk}"/>{isaret}</svg><div class="kutlama-metin"><b>{escape(baslik)}</b>'
            f'<span>{escape(alt)}</span></div>{puan_html}</div>')


def dinlenme_halkasi(kalan, toplam):
    """Dinlenme geri sayımı: daire şeklinde ilerleme halkası ve ortada kalan saniye (HTML/SVG)."""
    cevre = 2 * 3.14159 * 54
    oran = kalan / toplam if toplam else 0
    yazi = f"{kalan // 60}:{kalan % 60:02d}" if kalan else "Hazır!"
    return (f'<div class="dinlenme-halka"><svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="54" class="iz"/>'
            f'<circle cx="60" cy="60" r="54" class="dolu" stroke-dasharray="{cevre:.1f}" '
            f'stroke-dashoffset="{cevre * (1 - oran):.1f}"/></svg><div><b>{yazi}</b>'
            f'<span>{"dinlenin" if kalan else "sonraki sete geçin"}</span></div></div>')


_BOS_SIMGELER = {
    "takvim": '<rect x="10" y="16" width="44" height="38" rx="7"/><path d="M10 27h44M22 10v10M42 10v10"/>'
              '<path d="M24 40l6 6 11-12"/>',
    "grup": '<circle cx="24" cy="24" r="8"/><circle cx="44" cy="27" r="6"/><path d="M8 52c2-10 9-14 16-14s14 4 16 14"/>'
            '<path d="M38 42c6-2 14 1 17 10"/>',
    "kupa": '<path d="M20 12h24v14a12 12 0 0 1-24 0z"/><path d="M20 16h-8v4a8 8 0 0 0 8 8M44 16h8v4a8 8 0 0 1-8 8"/>'
            '<path d="M32 38v8M22 54h20M26 46h12v8H26z"/>',
    "kosu": '<circle cx="38" cy="12" r="5"/><path d="M28 24l8-4 6 8 8 2M36 20l-6 14 8 6-4 14M30 34l-10 4-6-6"/>',
}


def bos_durum(simge, baslik, metin):
    """Boş durum kartı (HTML): çizgisel simge, başlık ve kısa yönlendirme. simge: _BOS_SIMGELER anahtarı."""
    return (f'<div class="bos-durum"><svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2.6" '
            f'stroke-linecap="round" stroke-linejoin="round">{_BOS_SIMGELER[simge]}</svg>'
            f'<b>{escape(baslik)}</b><p>{escape(metin)}</p></div>')


def ilerleme_grafigi(veri, renkler):
    """Son haftaların plana uyum (sütun) ve doğru form (çizgi) grafiği (Altair)."""
    import altair as alt
    import pandas as pd
    df = pd.DataFrame(veri)
    x = alt.X("hafta:N", title=None, sort=list(df["hafta"]), axis=alt.Axis(labelAngle=0))  # eskiden yeniye
    olcek = alt.Scale(domain=[0, 100])
    sutun = alt.Chart(df).mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5, size=22, color=renkler["vurgu"],
                                   opacity=0.85).encode(
        x=x, y=alt.Y("uyum:Q", title="%", scale=olcek),
        tooltip=[alt.Tooltip("hafta:N", title="Hafta"), alt.Tooltip("uyum:Q", title="Plana uyum %", format=".0f")])
    cizgi = alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=55, filled=True), strokeWidth=2.6,
                                    color="#58CC02").encode(
        x=x, y=alt.Y("form:Q", scale=olcek),
        tooltip=[alt.Tooltip("hafta:N", title="Hafta"), alt.Tooltip("form:Q", title="Doğru form %", format=".0f"),
                 alt.Tooltip("seans:Q", title="Seans")])
    return alt.layer(sutun, cizgi).properties(height=210).configure_view(strokeWidth=0).configure_axis(
        grid=True, gridColor=renkler["cizgi"], domain=False, labelColor=renkler["soluk"], titleColor=renkler["soluk"])


def sayfa_basligi(baslik, alt=""):
    """Sol menüden açılan sayfaların başlığı (HTML)."""
    return (f'<div class="sayfa-baslik"><h2>{escape(baslik)}</h2>'
            + (f"<p>{escape(alt)}</p>" if alt else "") + "</div>")


def ay_ozeti(seans, gun, tekrar, oran):
    """Takvimin altındaki aylık özet şeridi (HTML)."""
    def kutu(ad, deger):
        return f'<div class="ayar-hucre"><span>{ad}</span><b>{deger}</b></div>'
    return ('<div class="ayar-izgara" style="margin:0.9rem 0 1.2rem">' + kutu("Seans", seans) + kutu("Aktif gün", gun)
            + kutu("Toplam tekrar", tekrar) + kutu("Ortalama doğru", f"%{oran:.0f}") + "</div>")


def bas_harfler(ad):
    """"Fatma Aydoğan" -> "FA" (fotoğraf yokken avatarda gösterilir)."""
    return "".join({"i": "İ", "ı": "I"}.get(k[0], k[0].upper()) for k in ad.split()[:2]) or "?"


_DAVET_IKON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
               'stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="7" r="4"/><path d="M3 21v-2a4 4 0 0 1 4-4h4'
               'a4 4 0 0 1 4 4v2M16 11h6M19 8v6"/></svg>')
KOPYA_IKON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
               'stroke-linejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/>'
               '<path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>')

DISLI_IKON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
              'stroke-linejoin="round"><path d="M10.3 4.3c.4-1.8 3-1.8 3.4 0a1.7 1.7 0 0 0 2.6 1.1c1.5-.9 3.3.8 2.4 2.4'
              'a1.7 1.7 0 0 0 1 2.5c1.9.5 1.9 3 0 3.5a1.7 1.7 0 0 0-1 2.5c.9 1.6-.9 3.3-2.4 2.4a1.7 1.7 0 0 0-2.6 1.1'
              'c-.4 1.8-3 1.8-3.4 0a1.7 1.7 0 0 0-2.6-1.1c-1.5.9-3.3-.8-2.4-2.4a1.7 1.7 0 0 0-1-2.5c-1.9-.5-1.9-3 0-3.5'
              'a1.7 1.7 0 0 0 1-2.5c-.9-1.6.9-3.3 2.4-2.4 1 .6 2.3.1 2.6-1.1z"/><circle cx="12" cy="12" r="3"/></svg>')

def hoca_karti(hocalar):
    """Kenar çubuğundaki spor hocası kartı (HTML). Hoca varsa her biri için kişi kartı; yoksa kesik çizgili
    davet başlığı (altına app.py hocanın kullanıcı adını soran istek formunu koyar)."""
    if hocalar:
        return "".join(f'<div class="hoca-bagli"><span class="hoca-av">{escape(bas_harfler(ad))}<i></i></span>'
                       f'<div><b>{escape(ad)}</b><small>Spor hocanız · bağlı</small></div></div>' for ad in hocalar)
    return (f'<div class="hoca-davet">{_DAVET_IKON}<b>Spor hocanızı bağlayın</b>'
            f'<small>Hocanızı seçip istek gönderin; onaylayınca bağlanırsınız.</small></div>')


def hoca_secim_karti(ad, kullanici_adi, sporcu_sayisi, foto_b64, istek_gitti):
    """"Hocanı seç" sayfasındaki hoca kartının üst kısmı (HTML): büyük yuvarlak fotoğraf (yoksa baş harfler),
    ad, kullanıcı adı ve sporcu sayısı. İstek gönderilmişse "İstek gönderildi" etiketi."""
    if foto_b64:
        avatar = f'<span class="hs-av" style="background-image:url(\'data:image/jpeg;base64,{foto_b64}\')"></span>'
    else:
        avatar = f'<span class="hs-av">{escape(bas_harfler(ad))}</span>'
    sayi = f"{sporcu_sayisi} sporcu" if sporcu_sayisi else "Henüz sporcusu yok"
    etiket = '<em class="hs-etiket">İstek gönderildi · onay bekleniyor</em>' if istek_gitti else ""
    return (f'<div class="hoca-secim">{avatar}<b>{escape(ad)}</b><small>@{escape(kullanici_adi)}</small>'
            f'<span class="hs-sayi">{sayi}</span>{etiket}</div>')


def avatar_css(anahtar, foto_b64, harfler, boyut, tiklanir=False):
    """st.button(key=anahtar) düğmesinin solunda (ya da tamamında) yuvarlak avatar çizer.
    foto_b64 varsa fotoğraf, yoksa baş harfler gösterilir. Sidebar profil kartı ve Profilim sayfasındaki
    büyük fotoğraf aynı yöntemi kullanır. Dönüş: <style> bloğu."""
    zemin = (f'background: url("data:image/jpeg;base64,{foto_b64}") center/cover no-repeat;' if foto_b64 else
             'background: linear-gradient(135deg, var(--vurgu), #8B5CF6);')
    icerik = '""' if foto_b64 else f'"{harfler}"'
    secici = f".st-key-{anahtar} button"
    if anahtar == "profil_dugme":  # kenar çubuğu kartı: avatar solda, yazı sağında
        yerlesim = (f"{secici} {{ position: relative; justify-content: flex-start !important; text-align: left;"
                    f" padding: 0.55rem 0.7rem 0.55rem {boyut + 22}px !important; min-height: {boyut + 22}px; }}"
                    f"{secici} > div {{ justify-content: flex-start !important; width: 100%; }}"
                    f"{secici} p {{ margin: 0; font-size: 0.8rem; line-height: 1.35; color: var(--soluk);"
                    f" white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}"
                    f"{secici} p strong {{ color: var(--murekkep); font-size: 0.95rem; }}"
                    f"{secici}::before {{ left: 11px; top: 50%; transform: translateY(-50%); }}")
    else:  # büyük avatar: düğmenin kendisi daire
        yerlesim = (f"{secici} {{ width: {boyut}px; height: {boyut}px; min-height: 0; border-radius: 50%;"
                    f" padding: 0 !important; border: 3px solid var(--yuzey) !important; position: relative;"
                    f" box-shadow: 0 0 0 2px var(--vurgu); cursor: {'pointer' if tiklanir else 'default'}; }}"
                    f"{secici}::before {{ inset: 0; }}"
                    + (f"{secici}:hover {{ filter: brightness(0.92); }}" if tiklanir else
                       f"{secici}:active, {secici}:focus {{ transform: none; }}"))
    return (f"<style>{secici}::before {{ content: {icerik}; position: absolute; width: {boyut}px; height: {boyut}px;"
            f" border-radius: 50%; {zemin} color: #fff; font-weight: 800; font-size: {boyut * 0.38:.0f}px;"
            f" display: grid; place-items: center; letter-spacing: .02em; }}{yerlesim}</style>")


def puan_rehberi(set_puani, form_bonusu):
    """Lig sayfasının altında "puan nasıl kazanılır" kartları (HTML): sitenin özet kartlarıyla aynı ikon kutulu dil."""
    bayrak = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 3h1.8v18H6z"/><path d="M8.5 4.5c3-1.6 5.2 1.6 8 0 .9-.5 1.6-.3 2-.1v8.2c-.5-.3-1.2-.5-2 0-2.800 1.600-5-1.600-8 0z"/></svg>'
    yildiz = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.6 6.6 19.500l1.200-6L3.300 9.300l6.100-.700z"/></svg>'
    yasak = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="12" cy="12" r="8.5"/><path d="M6 18L18 6"/></svg>'

    def kart(simge, renk, sayi, alt):
        return (f'<div class="ozet-kart"><div class="ikon" style="background:{renk}22;color:{renk}">{simge}</div>'
                f'<div><span>{alt}</span><b>{sayi}</b></div></div>')
    return ('<p class="bolum-baslik" style="margin-top:1.4rem">Puan nasıl kazanılır</p><div class="ozet-satir">'
            + kart(bayrak, "#2E9E3E", f"+{set_puani} puan", "Tamamlanan her set")
            + kart(yildiz, "#6F96F5", f"+{form_bonusu} puan", "%90 üstü doğru form")
            + kart(yasak, "#8E9AAF", "0 puan", "Plan dışı seans")
            + "</div>")


def lig_gizli_gorsel():
    """Ligde gizliyken: solgun, kesik çizgili podyum ve soru işaretli avatarlar (HTML)."""
    def blok(x, y, h, renk, no):
        return (f'<rect x="{x}" y="{y}" width="84" height="{h}" rx="10" fill="{renk}" fill-opacity=".18" stroke="{renk}" '
                f'stroke-width="2.5" stroke-dasharray="7 6"/><text x="{x + 42}" y="{y + 38}" text-anchor="middle" font-size="30" '
                f'font-weight="800" fill="{renk}" fill-opacity=".8">{no}</text>')

    def avatar(cx, cy, renk):
        return (f'<circle cx="{cx}" cy="{cy}" r="19" fill="{renk}" fill-opacity=".15" stroke="{renk}" stroke-width="2.5" '
                f'stroke-dasharray="5 5"/><text x="{cx}" y="{cy + 7}" text-anchor="middle" font-size="20" font-weight="800" '
                f'fill="{renk}">?</text>')
    svg = ('<svg viewBox="0 0 360 200" width="360" role="img" aria-label="Boş podyum">'
           + blok(40, 118, 72, "#8E9AAF", 2) + blok(138, 92, 98, "#F5B301", 1) + blok(236, 138, 52, "#D98B4A", 3)
           + avatar(82, 92, "#8E9AAF") + avatar(180, 66, "#F5B301") + avatar(278, 112, "#D98B4A")
           + '<path d="M162 34l9 12 9-16 9 16 9-12-4 20h-28z" fill="#F5B301" fill-opacity=".55"/></svg>')
    return f'<div class="lig-gizli">{svg}<b>Ligde gizlisiniz</b><span>Yukarıdaki düğmeyle katılabilirsiniz.</span></div>'


def lig_tablosu(lig, ben_id, kalan_gun, tam_ad=False, kural=""):
    """Haftalık lig (HTML): ilk üç için podyum, gerisi ilerleme çubuklu liste. tam_ad False ise başkalarının
    soyadı baş harfle kısaltılır; kişinin kendisi "(siz)" olarak işaretlenir. Puanı olmayanlar podyuma çıkmaz."""
    renkler = {1: ("#FFC800", "#E0A800", "👑"), 2: ("#A9B3C1", "#7F8A9B", ""), 3: ("#E39A5B", "#C0793D", "")}
    zirve = max((u["puan"] for u in lig), default=0) or 1
    sirali, onceki_puan, sira = [], None, 0
    for i, u in enumerate(lig, 1):
        if u["puan"] != onceki_puan:  # eşit puanlılar aynı sırayı paylaşır
            sira, onceki_puan = i, u["puan"]
        parcalar = u["ad_soyad"].title().split()
        ben = u["id"] == ben_id
        ad = " ".join(parcalar) if tam_ad or ben or len(parcalar) < 2 else f"{' '.join(parcalar[:-1])} {parcalar[-1][0]}."
        sirali.append(dict(u, sira=sira, ad=ad, ben=ben))
    podyum = [u for u in sirali if u["puan"] and u["sira"] <= 3][:3]
    geri = [u for u in sirali if u not in podyum]

    def avatar(u, boyut):
        zemin = renkler.get(u["sira"], ("#8B5CF6", "#6D3FD6", ""))
        return (f'<i class="lig-avatar" style="width:{boyut}px;height:{boyut}px;font-size:{boyut * 0.36:.0f}px;'
                f'background:linear-gradient(135deg,{zemin[0]},{zemin[1]})">{escape(bas_harfler(u["ad_soyad"]))}</i>')

    def blok(u):
        ana, koyu, tac = renkler[u["sira"]]
        yukseklik = {1: 150, 2: 112, 3: 86}[u["sira"]]
        tac_html = f'<span class="tac">{tac}</span>' if tac else ""
        return (f'<div class="podyum-kisi{" ben" if u["ben"] else ""}">'
                f'{tac_html}{avatar(u, 64 if u["sira"] == 1 else 54)}'
                f'<b>{escape(u["ad"])}{" (siz)" if u["ben"] else ""}</b>'
                f'<small>{u["set"]} set</small>'
                f'<div class="podyum-blok" style="height:{yukseklik}px;background:linear-gradient(180deg,{ana},{koyu})">'
                f'<span>{u["sira"]}</span><em>{u["puan"]} puan</em></div></div>')

    sira_duzeni = [u for k in (2, 1, 3) for u in podyum if u["sira"] == k]  # 2. - 1. - 3. yan yana
    podyum_html = f'<div class="podyum">{"".join(blok(u) for u in sira_duzeni)}</div>' if podyum else ""
    satirlar = ""
    for u in geri:
        isaret = u["sira"] if u["puan"] else "–"
        yuzde = 100 * u["puan"] / zirve
        satirlar += (f'<div class="lig-satir{" ben" if u["ben"] else ""}"><span class="sira">{isaret}</span>'
                     f'{avatar(u, 38)}<span class="ad">{escape(u["ad"])}{" (siz)" if u["ben"] else ""}'
                     f'<small>{u["set"]} set tamamlandı</small>'
                     f'<div class="lig-cubuk"><i style="width:{yuzde:.0f}%"></i></div></span>'
                     f'<span class="puan">{u["puan"]} <small>puan</small></span></div>')
    sayac = "bugün bitiyor" if kalan_gun == 0 else f"{kalan_gun} gün kaldı"
    ust = (f'<div class="lig-ust"><span class="lig-kural">{escape(kural)}</span>'
           f'<span class="lig-sayac">⏳ {sayac}</span></div>')
    return ust + podyum_html + (f'<div class="lig-liste">{satirlar}</div>' if satirlar else "")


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
