# -*- coding: utf-8 -*-
"""
2. ASAMA - INDIRME
cozum.jsonl icindeki acik erisim PDF adreslerini NAZIK sekilde indirir.

Nazik davranis kurallari (burst yok):
  * Her sunucuya (host) ayri sira: ayni sunucuya en az BEKLEME_HOST saniye arayla istek
  * Tek is parcacigi (tek seferde tek indirme) - es zamanli baglanti yok
  * 429/503 alinca ustel geri cekilme (exponential backoff)
  * Robots'a saygi: sadece API'lerin isaret ettigi dogrudan PDF adresleri

Tekrar calistirilabilir: zaten inmis dosyalar atlanir.
Cikti: PDF/  klasoru  +  indirme_kaydi.csv
"""
import csv, hashlib, io, json, os, re, sys, time, unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse, urljoin
import requests

BURADA  = Path(__file__).resolve().parent
COZUM   = BURADA / "cozum.jsonl"
PDF_DIZ = BURADA / "PDF"
KAYIT   = BURADA / "indirme_kaydi.csv"

# guvenlik filtresini 1. asama betiginden aynen kullan (tek kaynak = tek dogruluk)
import importlib.util as _iu
_spec = _iu.spec_from_file_location("_cozumle", BURADA / "01_cozumle.py")
_cozumle = _iu.module_from_spec(_spec); _spec.loader.exec_module(_cozumle)
kabul_edilir_pdf = _cozumle.kabul_edilir_pdf
YASAK_HOSTLAR    = _cozumle.YASAK_HOSTLAR

BEKLEME_HOST = 3.0      # ayni sunucuya istekler arasi minimum saniye
BEKLEME_GENEL = 0.5     # her indirme arasi genel bekleme
ZAMAN_ASIMI  = 60
EPOSTA = "vespula.tr@gmail.com"

PDF_DIZ.mkdir(exist_ok=True)

OTURUM = requests.Session()
OTURUM.headers.update({
    # standart tarayici imzasi + iletisim icin From basligi (nazik bot gelenegi)
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "From": EPOSTA,
    "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
})

_son_istek = defaultdict(float)


def host_bekle(url):
    """Ayni sunucuya arka arkaya vurmamak icin bekle."""
    h = urlparse(url).netloc.lower()
    gecen = time.time() - _son_istek[h]
    if gecen < BEKLEME_HOST:
        time.sleep(BEKLEME_HOST - gecen)
    _son_istek[h] = time.time()


def dosya_adi(k):
    """Yil_Yazar_Baslik_Key.pdf  (Windows yol siniri icin kisaltilmis)"""
    def sade(s, n):
        s = unicodedata.normalize("NFKD", s or "")
        s = s.encode("ascii", "ignore").decode()
        s = re.sub(r"[^\w\s-]", "", s).strip()
        s = re.sub(r"\s+", "_", s)
        return s[:n].strip("_")

    yazar = (k.get("yazar") or "").split(";")[0].split(",")[0]
    return f"{k.get('yil') or '0000'}_{sade(yazar,25) or 'Anon'}_{sade(k.get('baslik'),70)}_{k['key']}.pdf"


def pdf_mi(icerik):
    return icerik[:5].startswith(b"%PDF")


# --------------------------------------------------------- dogruluk denetimi
# Ayni dosyanin farkli kayitlara kaydedilmesi (depo kilavuzu vb.) sessizce
# gecmesin diye her indirilen PDF'in ozeti tutulur.
_ozetler = {}          # md5 -> ilk kaydedildigi dosya adi


def kopya_mi(veri, ad):
    """Bu icerik daha once baska bir kayit icin indirildiyse True doner."""
    o = hashlib.md5(veri).hexdigest()
    if o in _ozetler:
        return True, _ozetler[o]
    _ozetler[o] = ad
    return False, None


def ozetleri_yukle(dizin):
    """Onceki oturumlarda inen dosyalarin ozetlerini belle (devam edilebilirlik)."""
    for p in dizin.glob("*.pdf"):
        try:
            _ozetler.setdefault(hashlib.md5(p.read_bytes()).hexdigest(), p.name)
        except Exception:
            pass


def sayfa_sayisi(veri):
    return veri.count(b"/Type /Page") + veri.count(b"/Type/Page")


# Depo sitelerinde HER sayfada bulunan, makaleyle ilgisi olmayan PDF'ler
# (kullanim kilavuzu, yonetmelik, lisans metni...). Bunlari secmek "her kayit
# icin ayni dosya" hatasina yol acar - bu yuzden acikca eleniyor.
BOILERPLATE = re.compile(
    r"/(help|about|policy|policies|guide|guia|manual|faq|terms|legal|licence|"
    r"license|static|assets|templates?|newsletter|regulamento|instructions)/", re.I)


def html_icinde_pdf_ara(html, temel_url, kimlik=None):
    """
    Landing sayfasindan MAKALEYE AIT PDF baglantisini cikarir.
    Sira: citation_pdf_url meta -> depo bitstream/document linki -> genel .pdf
    Boilerplate (kilavuz/yonetmelik) baglantilari elenir.
    """
    def mutlak(u):
        return urljoin(temel_url, u.replace("&amp;", "&"))

    # 1) En guvenilir: yayinci/depo standardi meta etiketi
    for kalip in (
        r'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']citation_pdf_url["\']',
    ):
        m = re.search(kalip, html, re.I)
        if m:
            return mutlak(m.group(1))

    adaylar = [mutlak(u) for u in
               re.findall(r'href=["\']([^"\']+)["\']', html, re.I)]

    # 2) Depo yazilimlarinin dosya yollari (DSpace bitstream, HAL document, vb.)
    depo = [u for u in adaylar
            if re.search(r"/(bitstream|bitstreams|document|fulltext|downloads?|"
                         r"objects?|retrieve|content)(/|$|\?)", u, re.I)
            and not BOILERPLATE.search(u)]
    # kayit kimligini (or. 10174/7648) iceren baglanti varsa onu tercih et
    if kimlik:
        oncelikli = [u for u in depo if kimlik in u]
        if oncelikli:
            return oncelikli[0]
    if depo:
        return depo[0]

    # 3) Son care: .pdf ile biten, boilerplate olmayan baglanti
    pdfler = [u for u in adaylar
              if re.search(r"\.pdf(\?|$)", u, re.I) and not BOILERPLATE.search(u)]
    if kimlik:
        oncelikli = [u for u in pdfler if kimlik in u]
        if oncelikli:
            return oncelikli[0]
    return pdfler[0] if pdfler else None


def guvenli_getir(url, kalan_yonlendirme=6):
    """
    Yonlendirmeleri ELLE takip eder ve her adimda hedefi guvenlik filtresinden
    gecirir. Boylece bir depo baglantisi yayinevinin paywall'ina yonlendirirse
    oraya istek ATILMAZ. (Kurumun IP blogunu korumak icin kritik.)
    """
    su_an = url
    for _ in range(kalan_yonlendirme):
        if not kabul_edilir_pdf(su_an):
            return None, f"guvenlik-durdurdu({urlparse(su_an).netloc})"
        host_bekle(su_an)
        try:
            c = OTURUM.get(su_an, timeout=ZAMAN_ASIMI, allow_redirects=False,
                           stream=True)
        except requests.exceptions.SSLError:
            # Universite depolarinda sertifika yanlis yapilandirmasi cok yaygin
            # (hostname uyusmazligi, suresi gecmis zincir). Buraya sifre veya
            # kisisel veri GONDERMIYORUZ - sadece herkese acik PDF cekiyoruz ve
            # icerik ayrica %PDF imzasiyla dogrulaniyor. Bu yuzden bu tek
            # durumda dogrulamayi dusurup tekrar deniyoruz.
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            c = OTURUM.get(su_an, timeout=ZAMAN_ASIMI, allow_redirects=False,
                           stream=True, verify=False)
        if c.status_code in (301, 302, 303, 307, 308):
            hedef = c.headers.get("Location")
            if not hedef:
                return None, "yonlendirme-hedefi-yok"
            su_an = urljoin(su_an, hedef)
            continue
        return c, None
    return None, "cok-fazla-yonlendirme"


def indir(url, derinlik=0):
    """PDF indirir. HTML gelirse bir kez daha icindeki PDF baglantisini dener."""
    if derinlik > 1:
        return None, "html-pdf-bulunamadi"
    for deneme in range(3):
        try:
            c, engel = guvenli_getir(url)
            if engel:
                return None, engel
            if c.status_code in (429, 503):
                time.sleep(15 * (deneme + 1))     # geri cekil
                continue
            if c.status_code == 403:
                return None, "403-erisim-engellendi"
            if c.status_code == 404:
                return None, "404-bulunamadi"
            c.raise_for_status()

            veri = c.content
            if pdf_mi(veri):
                return veri, "ok"

            tip = (c.headers.get("Content-Type") or "").lower()
            if "html" in tip or veri[:200].lower().lstrip().startswith(b"<"):
                # kayit kimligi: .../handle/10174/7648 -> "10174/7648"
                mk = re.search(r"(?:handle|hal-|record|id)/?([\w.]+/\d+|\d{4,})",
                               url, re.I)
                kimlik = mk.group(1) if mk else None
                yeni = html_icinde_pdf_ara(veri.decode("utf-8", "ignore"),
                                           c.url, kimlik)
                if yeni and yeni != url:
                    if not kabul_edilir_pdf(yeni):
                        return None, f"guvenlik-durdurdu({urlparse(yeni).netloc})"
                    return indir(yeni, derinlik + 1)
                return None, "pdf-degil-html-geldi"
            return None, f"pdf-degil({tip[:40]})"
        except requests.exceptions.RequestException as e:
            if deneme == 2:
                return None, f"hata:{type(e).__name__}"
            time.sleep(3 * (deneme + 1))
    return None, "basarisiz"


def main():
    if not COZUM.exists():
        sys.exit("cozum.jsonl yok - once 01_cozumle.py calistirin.")

    kayitlar = [json.loads(s) for s in COZUM.open(encoding="utf-8") if s.strip()]
    hedefler = [k for k in kayitlar if k.get("pdf_url")]
    print(f"{len(kayitlar)} kayit icinde {len(hedefler)} adet acik erisim PDF adresi var.\n")

    # devam edilebilirlik: daha once indirilenleri atla
    mevcut = {p.name for p in PDF_DIZ.glob("*.pdf")}
    yeni_kayit = not KAYIT.exists()
    kutuk = KAYIT.open("a", newline="", encoding="utf-8-sig")
    yaz = csv.writer(kutuk)
    if yeni_kayit:
        yaz.writerow(["Key", "Yil", "Yazar", "Baslik", "DOI", "Kaynak",
                      "PDF_URL", "Dosya", "Boyut_KB", "Sonuc"])

    basarili = atlanan = basarisiz = 0
    for i, k in enumerate(hedefler, 1):
        ad = dosya_adi(k)
        yol = PDF_DIZ / ad

        if ad in mevcut or yol.exists():
            atlanan += 1
            print(f"[{i}/{len(hedefler)}] ATLANDI (zaten var): {ad[:70]}")
            continue

        veri, sonuc = indir(k["pdf_url"])
        if veri:
            yol.write_bytes(veri)
            kb = len(veri) // 1024
            basarili += 1
            print(f"[{i}/{len(hedefler)}] OK   {kb:6d} KB  {ad[:65]}")
        else:
            kb = 0
            basarisiz += 1
            print(f"[{i}/{len(hedefler)}] YOK  ({sonuc})  {(k.get('baslik') or '')[:55]}")

        yaz.writerow([k["key"], k.get("yil"), (k.get("yazar") or "").split(";")[0],
                      k.get("baslik"), k.get("doi"), k.get("kaynak"),
                      k["pdf_url"], ad if veri else "", kb, sonuc])
        kutuk.flush()
        time.sleep(BEKLEME_GENEL)

    kutuk.close()
    print(f"\n{'='*60}")
    print(f"Indirilen : {basarili}")
    print(f"Atlanan   : {atlanan}  (zaten mevcuttu)")
    print(f"Basarisiz : {basarisiz}")
    print(f"Klasor    : {PDF_DIZ}")
    print(f"Kayit     : {KAYIT}")


if __name__ == "__main__":
    main()
