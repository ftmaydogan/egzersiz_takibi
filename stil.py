"""
Arayüz görünümü: renkler, yazı tipi, üst bant ve canlı takip paneli.

Açık ve koyu tema desteklenir. Streamlit temayı sistem ayarına göre seçer;
kullanıcı sağ üstteki menüden (Settings > Theme) değiştirebilir.
Renkleri değiştirirken PALET ile .streamlit/config.toml'u birlikte güncelleyin.
"""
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
body *:not([data-testid*="Icon"]):not(.material-symbols-rounded):not(code) {{
  font-family: 'Atkinson Hyperlegible Next', 'Atkinson Hyperlegible', system-ui, sans-serif;
}}
.block-container {{ padding-top: 3.2rem; max-width: 1240px; }}
/* Sayfa değişince tarayıcı kaydırmayı eski içeriğe sabitlemesin (yeni sayfa en üstten açılsın) */
[data-testid="stMain"], [data-testid="stMain"] * {{ overflow-anchor: none; }}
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
.seri-sayi b {{ display: block; font-size: 1.9rem; line-height: 1; color: #FF9600; font-weight: 800; }}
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
/* Sol menü: düz, sola yaslı gezinme öğeleri; seçili sayfa vurgulu */
.st-key-menu {{ gap: 0.15rem; margin: 0.2rem 0 0.4rem; }}
.st-key-menu button {{ justify-content: flex-start !important; border: none !important; background: transparent !important;
                       color: var(--murekkep) !important; padding: 0.5rem 0.75rem !important; min-height: 2.5rem;
                       border-radius: 10px !important; box-shadow: none !important; }}
.st-key-menu button > div {{ justify-content: flex-start !important; width: 100%; gap: 0.7rem; }}
.st-key-menu button p {{ font-size: 0.95rem; font-weight: 600; }}
.st-key-menu button span[data-testid="stIconMaterial"] {{ color: var(--soluk); }}
.st-key-menu button:hover {{ background: var(--cizgi) !important; }}
.st-key-menu button[kind="primary"] {{ background: var(--vurgu-zemin) !important; color: var(--vurgu) !important; }}
.st-key-menu button[kind="primary"] span[data-testid="stIconMaterial"] {{ color: var(--vurgu); }}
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
.st-key-bugun_basla {{ border-color: var(--vurgu) !important; background: var(--vurgu-zemin); }}
.basla-kart span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                    color: var(--vurgu); }}
.basla-kart b {{ display: block; font-size: 1.2rem; color: var(--murekkep); margin: 0.1rem 0; }}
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
.plan-egz.eksik {{ border-color: rgba(255,150,0,.6); }}
.plan-egz.eksik em {{ color: #E07E00; }}
.plan-egz.kacti {{ border-style: dashed; border-color: rgba(255,75,75,.6); }}
.plan-egz.kacti em {{ color: #E03E3E; }}
.plan-dinlenme {{ margin: auto 0; text-align: center; font-size: 0.72rem; color: var(--soluk); font-style: italic; }}
.kart .rozet.bugun, .rozet.bugun {{ background: var(--vurgu) !important; color: #fff !important; }}
/* Kenar çubuğu: fizyoterapist bilgisi */
.bag-satir {{ border: 1px solid var(--cizgi); border-radius: 12px; padding: 0.55rem 0.75rem; margin: 0.2rem 0 0.6rem; }}
.bag-satir span {{ display: block; font-size: 0.7rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
                   color: var(--soluk); }}
.bag-satir b {{ display: block; font-size: 0.9rem; color: var(--murekkep); margin-top: 0.1rem; }}
.bag-satir small {{ display: block; font-size: 0.78rem; color: var(--soluk); margin-top: 0.2rem; line-height: 1.35; }}
.st-key-cikis_dugme button {{ min-height: 2.6rem; }}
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
.st-key-giris_karti {{ padding: 1.4rem 1.4rem 0.8rem !important; border-radius: 18px !important; background: var(--yuzey); }}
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
</style>"""


LOGO = """<svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true">
<rect width="52" height="52" rx="14" style="fill:var(--vurgu)"/>
<path d="M14 38 L26 22 L40 34" fill="none" style="stroke:var(--yuzey)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M20.5 29.5 A9 9 0 0 0 33 29.5" fill="none" style="stroke:var(--vurgu-zemin)" stroke-width="2.2" stroke-linecap="round"/>
<circle cx="14" cy="38" r="3.6" style="fill:var(--yuzey)"/><circle cx="26" cy="22" r="4.2" style="fill:var(--yuzey)"/><circle cx="40" cy="34" r="3.6" style="fill:var(--yuzey)"/>
</svg>"""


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


def giris_tanitim():
    """Giriş ekranının sol tarafı: logo, başlık, kısa açıklama ve dört temel özellik (HTML)."""
    ozellikler = "".join(
        f'<div class="ozellik"><i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{svg}</svg></i><div><b>{baslik}</b><span>{metin}</span></div></div>'
        for svg, baslik, metin in _OZELLIKLER)
    ekip = f'<p class="giris-ekip">{escape(" · ".join(EKIP))}</p>' if EKIP else ""
    return (f'<div class="giris-tanitim">{LOGO}<h1>Egzersiz Takibi</h1>'
            f'<p class="giris-alt">Evde yapılan egzersizin doğruluğunu kamerayla ölçer: tekrarları sayar, '
            f'hatalı formu anında uyarır, spor hocası ilerlemeyi takip eder.</p><div class="ozellikler">{ozellikler}</div>{ekip}</div>')


def marka():
    """Kenar çubuğunun en üstündeki küçük logo ve uygulama adı (giriş sonrası her sayfada)."""
    return (f'<div class="marka">{LOGO}<div><b>Egzersiz Takibi</b>'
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


def canli_panel(tekrar, hatali, aci, asagi, yukari, durum, uyarilar, sure_s, hedef=0, hazirlik=None,
                taraf=None, egzersiz=None, son_tekrar_s=None, son_tekrar_hatali=False, uyari_s=None):
    """Kameranın yanındaki büyük sayaç paneli (HTML).
    Form uyarısı varsa panelin çerçevesi amber olur (uzaktan da fark edilsin).
    taraf: ölçülen yan ("sol" / "sag"), panelde gösterilir.
    egzersiz: evre cümlesini egzersize göre seçmek için.
    son_tekrar_s / uyari_s: son tekrardan / yeni form uyarısından bu yana geçen süre (s); animasyon için."""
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
        f'<div class="ust"><span>Tekrar</span><span>{dk}:{sn:02d}</span></div>',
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


def ozet_kartlari(seri, en_uzun, rozetler, lig_satiri):
    """Ana sayfadaki üç özet kartı (HTML): seri, rozet seviyeleri, haftalık lig.
    lig_satiri: (büyük yazı, alt yazı) ör. ("#2", "120 puan · 3 gün kaldı")."""
    alev_renk = "#FF9600" if seri else _KILITLI[0]
    alev = f'<svg viewBox="0 0 24 24"><path d="{_ALEV}" fill="{alev_renk}"/></svg>'
    kazanilan = sum(1 for r in rozetler if r["seviye"])
    siradaki = max((r for r in rozetler if not r["tamam"]), key=lambda r: r["deger"] / r["hedef"], default=None)
    if siradaki:  # en çok ilerlemiş, henüz bitmemiş rozet: sporcunun bir sonraki hedefi
        yuzde = 100 * min(siradaki["deger"], siradaki["hedef"]) / siradaki["hedef"]
        siradaki_html = (f'<small>Sıradaki: {escape(siradaki["ad"])} · {siradaki["deger"]} / {siradaki["hedef"]}</small>'
                         f'<div class="pano-cubuk"><i style="width:{yuzde:.0f}%;background:{ROZET_STIL[siradaki["kod"]][0]}"></i></div>')
    else:
        siradaki_html = "<small>Bütün rozetler tamamlandı</small>"
    lig_buyuk, lig_alt = lig_satiri
    buyuk_altigen = _mini_altigen(ROZET_STIL["tekrar"][0]).replace("<svg ", '<svg style="width:30px;height:32px" ')
    return (
        '<div class="ozet-satir">'
        f'<div class="ozet-kart"><div class="ikon" style="background:rgba(255,150,0,.14)">{alev}</div>'
        f'<div><span>Antrenman serisi</span><b>{seri} gün</b><small>En uzun {en_uzun} gün · dinlenme bozmaz</small></div></div>'
        f'<div class="ozet-kart"><div class="ikon" style="background:rgba(206,130,255,.14)">'
        f'{buyuk_altigen}</div>'
        f'<div style="min-width:0;flex:1"><span>Rozetler</span><b>{kazanilan} / {len(rozetler)}</b>{siradaki_html}</div></div>'
        f'<div class="ozet-kart"><div class="ikon" style="background:rgba(255,200,0,.14)">'
        f'<svg viewBox="0 0 24 24">{_KUPA}</svg></div>'
        f'<div><span>Haftalık lig</span><b>{escape(lig_buyuk)}</b><small>{escape(lig_alt)}</small></div></div>'
        '</div>')


def ayar_kutucuklari(kimden, izlenen, program, asagi, yukari):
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
    return (f'<div class="ayar-kutu"><div class="ayar-ust"><b>{_KILIT}{escape(kimden)}</b>'
            f'<small>Yalnızca spor hocanız değiştirebilir</small></div><div class="ayar-izgara">'
            + hucre("Günler", gun_metni(p["gunler"]))
            + hucre("Set × tekrar" if p["set"] > 1 else "Hedef", hedef, "tekrar" if p["hedef"] else "")
            + hucre("Süre", p["sure"] or "Sınırsız", "sn" if p["sure"] else "")
            + hucre("Aşağı eşiği", f"{int(asagi)}°") + hucre("Yukarı eşiği", f"{int(yukari)}°")
            + f'</div><div class="ayar-alt">İzlenen: {escape(izlenen)}. Açı aşağı eşiğinin altına inip yukarı '
              f'eşiğinin üstüne çıkınca 1 tekrar sayılır.</div></div>' + talimat)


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
    return f'<div class="plan-kart">{ust}<div class="plan-hafta">{"".join(sutunlar)}</div></div>'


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
        tamam = " ✓" if plan_durumu == "tamam" else ""
        etiket = f"**{gun}**{tamam}  \n{len(seanslar)} seans  \n:{renk}[**%{oran:.0f}**]" if tekrar else \
            f"**{gun}**{tamam}  \n{len(seanslar)} seans"
        return etiket, sinif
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
               '<span>✓ Günün programı tamam</span>' if plan_var else "") + '</div>')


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
                    f" box-shadow: 0 0 0 2px var(--vurgu); cursor: {'zoom-in' if tiklanir else 'default'}; }}"
                    f"{secici}::before {{ inset: 0; }}"
                    + (f"{secici}:hover {{ filter: brightness(0.92); }}" if tiklanir else
                       f"{secici}:active, {secici}:focus {{ transform: none; }}"))
    return (f"<style>{secici}::before {{ content: {icerik}; position: absolute; width: {boyut}px; height: {boyut}px;"
            f" border-radius: 50%; {zemin} color: #fff; font-weight: 800; font-size: {boyut * 0.38:.0f}px;"
            f" display: grid; place-items: center; letter-spacing: .02em; }}{yerlesim}</style>")


def lig_tablosu(lig, ben_id, kalan_gun, tam_ad=False, kural=""):
    """Haftalık lig sıralaması (HTML). tam_ad False ise başkalarının soyadı baş harfle kısaltılır
    (sporcular birbirinin tam adını görmesin); kişinin kendisi "Sen" olarak işaretlenir."""
    madalya = {1: "🥇", 2: "🥈", 3: "🥉"}
    satirlar, onceki_puan, sira = [], None, 0
    for i, u in enumerate(lig, 1):
        if u["puan"] != onceki_puan:  # eşit puanlılar aynı sırayı paylaşır
            sira, onceki_puan = i, u["puan"]
        ben = u["id"] == ben_id
        parcalar = u["ad_soyad"].title().split()
        ad = " ".join(parcalar) if tam_ad or ben or len(parcalar) < 2 else f"{' '.join(parcalar[:-1])} {parcalar[-1][0]}."
        isaret = madalya.get(sira, sira) if u["puan"] else "–"
        satirlar.append(
            f'<div class="lig-satir{" ben" if ben else ""}"><span class="sira">{isaret}</span>'
            f'<span class="ad">{escape(ad)}{" (siz)" if ben else ""}<small>{u["set"]} set tamamlandı</small></span>'
            f'<span class="puan">{u["puan"]} <small>puan</small></span></div>')
    ust = (f'<div class="lig-ust"><span>{escape(kural)}</span>'
           f'<span>Lig {"bugün" if kalan_gun == 0 else f"{kalan_gun} gün sonra"} bitiyor</span></div>')
    return ust + "".join(satirlar)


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
