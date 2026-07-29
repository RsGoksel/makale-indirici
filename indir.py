# -*- coding: utf-8 -*-
"""
===========================================================================
  MAKALE INDIRICI - kurumsal erisiminizle toplu PDF indirme
===========================================================================
Excel/CSV listenizdeki yayinlarin PDF'ini, SIZIN tarayiciniz ve SIZIN
kurumsal aboneliginiz (YTU / Duke vb.) uzerinden tek tek indirir.

  * Gercek Chrome kullanilir. Bir kez giris yaparsiniz, oturum saklanir.
    Sifreniz programa girilmez, hicbir yerde tutulmaz.
  * Iki makale arasinda 15-25 saniye beklenir. Bu KASITLIDIR:
    yayinevleri toplu indirmeyi fark ederse kurumun tum IP blogunu
    kapatabilir. Bu bekleme sizi ve universiteyi korur.
  * Yarida kesilirse tekrar calistirin; kaldigi yerden devam eder.
  * CAPTCHA cikan sayfalari kendiliginden atlar, sizi bekletmez.

KULLANIM
    python indir.py                 # liste dosyasini otomatik bulur
    python indir.py liste.xlsx      # belirli bir dosya
    python indir.py --giris         # yeniden kurumsal giris yapmak icin
===========================================================================
"""
import asyncio, csv, random, re, sys, unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlparse

try:
    from playwright.async_api import async_playwright
except ImportError:
    sys.exit("Once kurulum yapin:\n\n"
             "    pip install -r requirements.txt\n"
             "    playwright install chromium\n")

BURADA  = Path(__file__).resolve().parent
PDF_DIZ = BURADA / "PDF"
PROFIL  = BURADA / "chrome_profili"
KAYIT   = BURADA / "indirme_kaydi.csv"

BEKLE_MIN, BEKLE_MAX = 15, 25          # saniye - DUSURMEYIN
ZAMAN_ASIMI = 60_000

PDF_DIZ.mkdir(exist_ok=True)
csv.field_size_limit(10**9)

# "Insan oldugunuzu dogrulayin" ekranlari - beklemeden atlanir
CAPTCHA = re.compile(r"verifying you are human|just a moment|checking your browser|"
                     r"security service to protect|cf-challenge|turnstile|"
                     r"attention required", re.I)

BOILERPLATE = re.compile(r"/(help|about|policy|policies|guide|manual|faq|terms|"
                         r"legal|licence|license|static|assets|template)/", re.I)


# ------------------------------------------------------------- liste okuma
def temiz_doi(d):
    d = str(d or "").strip()
    return re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d, flags=re.I).rstrip(".")


def liste_bul():
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        return Path(sys.argv[1])
    for kalip in ("*.csv", "*.xlsx"):
        for p in sorted(BURADA.glob(kalip)):
            if p.name != KAYIT.name:
                return p
    sys.exit("Liste dosyasi bulunamadi.\n"
             "Excel (.xlsx) veya CSV dosyanizi bu klasore koyun:\n  " + str(BURADA))


def kayitlari_oku(yol):
    """Zotero CSV veya ham Scopus Excel - ikisini de anlar."""
    if yol.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        w = openpyxl.load_workbook(yol, read_only=True)
        s = w[w.sheetnames[0]]
        satir = list(s.iter_rows(values_only=True))
        hdr = [str(h or "") for h in satir[0]]
        ham = [dict(zip(hdr, r)) for r in satir[1:] if any(r)]
    else:
        ham = list(csv.DictReader(yol.open(encoding="utf-8-sig")))

    def al(r, *adlar):
        for a in adlar:
            if r.get(a) not in (None, ""):
                return str(r[a]).strip()
        return ""

    out = []
    for i, r in enumerate(ham, 1):
        out.append({
            "no": i,
            "yil":    al(r, "Publication Year", "Year"),
            "yazar":  al(r, "Author", "Authors"),
            "baslik": al(r, "Title"),
            "doi":    temiz_doi(al(r, "DOI")),
            "url":    al(r, "Url", "Link", "URL"),
            "key":    al(r, "Key", "EID") or f"k{i:04d}",
        })
    return out


def dosya_adi(k):
    def sade(s, n):
        s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
        return re.sub(r"\s+", "_", re.sub(r"[^\w\s-]", "", s).strip())[:n].strip("_")
    yazar = (k["yazar"] or "").split(";")[0].split(",")[0]
    anahtar = re.sub(r"\W+", "", k["key"])[-12:]
    return f"{k['yil'] or '0000'}_{sade(yazar,22) or 'Anon'}_{sade(k['baslik'],62)}_{anahtar}.pdf"


# ------------------------------------------------------------ sayfa islemleri
JS_PDF = """() => {
  const m = document.querySelector('meta[name="citation_pdf_url"]');
  if (m && m.content) return m.content;
  const kotu = /\\/(help|about|policy|guide|manual|faq|terms|legal|licen[cs]e|static|assets)\\//i;
  const secim = ['a[href*="pdfft"]','a[href*="bitstream"]','a[href*="/document"]',
                 'a[aria-label*="PDF" i]','a[title*="PDF" i]','a[href*="/pdf"]',
                 'a[href$=".pdf"]'];
  for (const s of secim)
    for (const a of document.querySelectorAll(s))
      if (a.href && !kotu.test(a.href)) return a.href;
  return null;
}"""


async def captcha_mi(sayfa):
    try:
        return bool(CAPTCHA.search((await sayfa.content())[:6000]))
    except Exception:
        return False


async def tek_indir(sayfa, k):
    hedef = f"https://doi.org/{k['doi']}" if k["doi"] else k["url"]
    if not hedef:
        return None, "adres-yok"

    # 1) PDF dogrudan indirme olarak gelebilir - yakala
    try:
        async with sayfa.expect_download(timeout=20_000) as inis:
            try:
                await sayfa.goto(hedef, timeout=20_000, wait_until="domcontentloaded")
            except Exception:
                pass
        d = await inis.value
        p = await d.path()
        if p:
            veri = Path(p).read_bytes()
            if veri[:5].startswith(b"%PDF"):
                return veri, "ok"
    except Exception:
        pass

    # 2) makale sayfasini ac
    try:
        await sayfa.goto(hedef, timeout=ZAMAN_ASIMI, wait_until="domcontentloaded")
        await sayfa.wait_for_timeout(2500)
    except Exception:
        pass

    if await captcha_mi(sayfa):
        for _ in range(8):                       # kendiliginden cozulur mu?
            await sayfa.wait_for_timeout(1000)
            if not await captcha_mi(sayfa):
                break
        else:
            return None, f"CAPTCHA-atlandi({urlparse(sayfa.url).netloc})"

    # 3) PDF adresini bul ve oturumla indir
    try:
        aday = await sayfa.evaluate(JS_PDF)
    except Exception:
        aday = None
    if not aday:
        return None, "pdf-baglantisi-yok"
    aday = urljoin(sayfa.url, aday)
    try:
        c = await sayfa.request.get(aday, timeout=ZAMAN_ASIMI)
        veri = await c.body()
        if veri[:5].startswith(b"%PDF") and len(veri) > 20_000:
            return veri, "ok"
        return None, f"pdf-degil({c.status})"
    except Exception as e:
        return None, f"hata:{type(e).__name__}"


# ------------------------------------------------------------------------ ana
async def main():
    yol = liste_bul()
    kayitlar = kayitlari_oku(yol)
    mevcut = {p.name for p in PDF_DIZ.glob("*.pdf")}
    kalan = [k for k in kayitlar if dosya_adi(k) not in mevcut]

    print(f"Liste     : {yol.name}")
    print(f"Kayit     : {len(kayitlar)} | Zaten inen: {len(mevcut)} | Kalan: {len(kalan)}")
    print(f"Tahmini sure: ~{len(kalan)*(BEKLE_MIN+BEKLE_MAX)//2//60} dakika "
          f"(makale arasi {BEKLE_MIN}-{BEKLE_MAX} sn)\n")
    if not kalan:
        return

    yeni = not KAYIT.exists()
    kutuk = KAYIT.open("a", newline="", encoding="utf-8-sig")
    yaz = csv.writer(kutuk)
    if yeni:
        yaz.writerow(["No", "Yil", "Yazar", "Baslik", "DOI", "Dosya", "KB", "Sonuc"])

    ok = 0
    ilk_kurulum = not (PROFIL / "Default").exists() or "--giris" in sys.argv

    async with async_playwright() as p:
        tar = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFIL), headless=False, accept_downloads=True,
            viewport={"width": 1400, "height": 900},
            args=["--disable-blink-features=AutomationControlled"])
        sayfa = tar.pages[0] if tar.pages else await tar.new_page()

        if ilk_kurulum:
            await sayfa.goto("https://www.sciencedirect.com/", timeout=ZAMAN_ASIMI)
            print(">> Acilan pencerede KURUMSAL GIRIS yapin (YTU / Duke).")
            print(">> Bitince buraya donup ENTER'a basin...")
            input()

        for i, k in enumerate(kalan, 1):
            ad = dosya_adi(k)
            veri, sonuc = await tek_indir(sayfa, k)
            kb = 0
            if veri:
                (PDF_DIZ / ad).write_bytes(veri); kb = len(veri) // 1024; ok += 1
                print(f"[{i}/{len(kalan)}] OK {kb:6d}KB  {ad[:56]}")
            else:
                print(f"[{i}/{len(kalan)}] -- {sonuc[:30]:30s} {(k['baslik'] or '')[:38]}")
            yaz.writerow([k["no"], k["yil"], (k["yazar"] or "").split(";")[0],
                          k["baslik"], k["doi"], ad if veri else "", kb, sonuc])
            kutuk.flush()
            await asyncio.sleep(random.uniform(BEKLE_MIN, BEKLE_MAX))

        await tar.close()

    kutuk.close()
    print(f"\n{'='*58}\nIndirilen: {ok} / {len(kalan)}")
    print(f"PDF klasoru : {PDF_DIZ}")
    print(f"Ayrinti     : {KAYIT.name}")


if __name__ == "__main__":
    asyncio.run(main())
