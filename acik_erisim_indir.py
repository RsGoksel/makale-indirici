# -*- coding: utf-8 -*-
"""
5. ASAMA - GERCEK TARAYICI ILE ACIK ERISIM INDIRME
Bircok acik erisim sunucusu (HAL, MDPI, De Gruyter, Trans Tech...) icerik
serbest olmasina ragmen duz HTTP istemcilerini bot sanip engelliyor.
Bu betik gercek Chromium kullanir, JS dogrulamasini gecer ve PDF'i
tarayicinin oturumu uzerinden alir.

Guvenlik: 01_cozumle.py'deki YASAK_HOSTLAR filtresi burada da gecerlidir;
paywall'li yayinevi sitelerine hicbir istek gitmez.
"""
import asyncio, csv, hashlib, importlib.util as iu, json, random, re, sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.async_api import async_playwright

BURADA = Path(__file__).resolve().parent
PDF    = BURADA / "PDF"; PDF.mkdir(exist_ok=True)
HEDEF  = BURADA / "oa_hedefler.json"
KAYIT  = BURADA / "tarayici_kaydi.csv"


def yukle(ad):
    s = iu.spec_from_file_location(ad.replace(".py", ""), BURADA / ad)
    m = iu.module_from_spec(s); s.loader.exec_module(m)
    return m


C = yukle("01_cozumle.py")
D = yukle("02_indir.py")

BEKLE_MIN, BEKLE_MAX = 2.0, 4.5      # ayni sunucuya arka arkaya yuklenmemek icin


# --------------------------------------------------------- hedefleri hazirla
def hedefleri_hazirla():
    if HEDEF.exists():
        return json.loads(HEDEF.read_text(encoding="utf-8"))
    csv.field_size_limit(10**9)
    liste = next((q for q in sorted(BURADA.glob("*.csv"))
                  if q.name not in ("tarayici_kaydi.csv", "indirme_kaydi.csv",
                                    "tum_kayitlar.csv")), None)
    if liste is None:
        sys.exit("Liste (.csv) bulunamadi. Once 'python birlestir.py' calistirin "
                 "ya da CSV dosyanizi bu klasore koyun:\n  " + str(BURADA))
    print(f"Liste: {liste.name}")
    rows = list(csv.DictReader(open(liste, encoding="utf-8-sig")))
    anahtar = {C.temiz_doi(r["DOI"]).lower(): r for r in rows if C.temiz_doi(r["DOI"])}
    print(f"OpenAlex sorgulaniyor ({len(anahtar)} DOI)...")
    harita = C.openalex_toplu(list(anahtar.keys()))
    hedefler = []
    for d, w in harita.items():
        url, _, kaynak = C.openalex_pdf(w)
        r = anahtar.get(d)
        if url and r:
            hedefler.append({
                "key": r["Key"], "yil": r["Publication Year"], "yazar": r["Author"],
                "baslik": r["Title"], "dergi": r["Publication Title"], "doi": d,
                "pdf_url": url, "kaynak": kaynak,
                "oa": (w.get("open_access") or {}).get("oa_status"),
            })
    HEDEF.write_text(json.dumps(hedefler, ensure_ascii=False, indent=1), encoding="utf-8")
    return hedefler


# ------------------------------------------------------ sayfadan PDF adresi
_KOTU = ("help|about|policy|policies|guide|guia|manual|faq|terms|legal|licence|"
         "license|static|assets|template|newsletter|regulamento|instructions")

JS_PDF_BUL = """() => {
  const m = document.querySelector('meta[name="citation_pdf_url"]');
  if (m && m.content) return m.content;
  const kotu = new RegExp('/(' + KOTU + ')/', 'i');
  const secim = ['a[href*="bitstream"]','a[href*="/document"]','a[href*="fulltext"]',
                 'a[href*="/download"]','a[href*="pdfft"]','a[href*="/pdf"]',
                 'a[href$=".pdf"]'];
  for (const s of secim) {
    for (const a of document.querySelectorAll(s)) {
      if (a.href && !kotu.test(a.href)) return a.href;
    }
  }
  return null;
}""".replace("KOTU", repr(_KOTU).replace("'", "'"))


_isinmis = set()          # bot dogrulamasi gecilmis sunucular
_captcha_hostlar = {}     # host -> kac kez captcha cikardi

# "Insan oldugunuzu dogrulayin" tipi ekranlar. Bunlar KULLANICIDAN tiklama
# bekler; program asla beklemez, kisa bir sure tanir ve host'u atlar.
CAPTCHA_IZLERI = re.compile(
    r"verifying you are human|just a moment|checking your browser|"
    r"security service to protect|cf-challenge|cf_chl|turnstile|"
    r"enable javascript and cookies|attention required", re.I)


async def captcha_var_mi(sayfa):
    try:
        govde = await sayfa.content()
    except Exception:
        return False
    return bool(CAPTCHA_IZLERI.search(govde[:6000]))


async def captcha_bekle_gec(sayfa, saniye=8):
    """Otomatik cozulen dogrulamalara kisa sure tani; cozulmezse pes et."""
    for _ in range(saniye):
        await sayfa.wait_for_timeout(1000)
        if not await captcha_var_mi(sayfa):
            return True
    return False


def pmc_duzelt(url):
    """PMC adreslerini dogrudan PDF bicimine cevir."""
    m = re.search(r"/pmc/articles/(?:PMC)?(\d+)", url)
    return (f"https://www.ncbi.nlm.nih.gov/pmc/articles/PMC{m.group(1)}/pdf/"
            if m else url)


async def _isit(sayfa, url):
    """Sunucunun ana sayfasini bir kez ziyaret ederek JS dogrulamasini gec."""
    h = urlparse(url).netloc
    if h in _isinmis:
        return
    try:
        await sayfa.goto(f"{urlparse(url).scheme}://{h}/", timeout=45_000,
                         wait_until="domcontentloaded")
        await sayfa.wait_for_timeout(2500)      # dogrulama tamamlansin
    except Exception:
        pass
    _isinmis.add(h)


async def _govde(sayfa, url):
    """Tarayicinin cerezleriyle dosyayi al."""
    c = await sayfa.request.get(url, timeout=90_000)
    veri = await c.body()
    return veri if veri[:5].startswith(b"%PDF") else None


async def tek_indir(sayfa, hedef):
    """
    Sira: (1) sunucuyu isit, (2) adresi dogrudan cek,
          (3) olmazsa sayfayi ac ve icindeki gercek PDF baglantisini bul.
    """
    url = hedef["pdf_url"]
    if "ncbi.nlm.nih.gov" in url:
        url = pmc_duzelt(url)
    if not C.kabul_edilir_pdf(url):
        return None, f"guvenlik-durdurdu({urlparse(url).netloc})"

    # Bu sunucu daha once 2 kez CAPTCHA cikardiysa hic ugrasma - zaman kaybi.
    # Yonlendiriciler (hdl.handle.net) haric: onlar her seferinde baska bir
    # depoya gidebilir, pesinen elenmemeli.
    h0 = urlparse(url).netloc
    YONLENDIRICI = {"hdl.handle.net", "handle.net", "doi.org", "dx.doi.org"}
    if h0 not in YONLENDIRICI and _captcha_hostlar.get(h0, 0) >= 2:
        return None, f"CAPTCHA-host-atlandi({h0})"

    # 0) Once duz HTTP dene: tarayici acmadan inen sunucular icin cok daha
    #    hizli. Basarisiz olursa asagida gercek tarayiciya dusulur.
    try:
        veri, _ = D.indir(url)
        if veri and len(veri) > 20_000:
            return veri, "ok(http)"
    except Exception:
        pass

    # 1) Adresi tarayicida ac. Bu hem JS bot dogrulamasini gecirir hem de
    #    o yola ait cerezleri kurar. (Sunucu kokunu ziyaret etmek yetmiyor.)
    #    Bazi yayincilar (MDPI vb.) PDF'i "ek dosya" olarak gonderir; o zaman
    #    goto hata verir ama tarayici dosyayi indirir - onu yakaliyoruz.
    try:
        async with sayfa.expect_download(timeout=25_000) as inis:
            try:
                await sayfa.goto(url, timeout=25_000, wait_until="domcontentloaded")
            except Exception:
                pass
        d = await inis.value
        p = await d.path()
        if p:
            veri = Path(p).read_bytes()
            if veri[:5].startswith(b"%PDF"):
                return veri, "ok"
    except Exception:
        pass                       # indirme tetiklenmedi - normal akisa devam

    try:
        await sayfa.goto(url, timeout=45_000, wait_until="domcontentloaded")
        await sayfa.wait_for_timeout(2000)
    except Exception:
        pass                       # PDF viewer'da acilmis olabilir

    # --- CAPTCHA denetimi: KULLANICIDAN ASLA TIKLAMA ISTENMEZ ---
    # Otomatik cozulen dogrulamalara kisa sure taninir, cozulmezse atlanir.
    # NOT: Suclu host, YONLENDIRME SONRASI adrestir. hdl.handle.net gibi
    # yonlendiriciler farkli depolara gider; birinde CAPTCHA cikmasi
    # digerlerini engellememeli.
    if await captcha_var_mi(sayfa):
        if not await captcha_bekle_gec(sayfa):
            h = urlparse(sayfa.url).netloc or urlparse(url).netloc
            _captcha_hostlar[h] = _captcha_hostlar.get(h, 0) + 1
            return None, f"CAPTCHA-atlandi({h})"

    # 2) simdi ayni adresi oturumla cek
    try:
        veri = await _govde(sayfa, url)
        if veri:
            return veri, "ok"
    except Exception:
        pass

    # 3) sayfadaki gercek PDF baglantisini bul
    try:
        aday = await sayfa.evaluate(JS_PDF_BUL)
    except Exception:
        aday = None
    if not aday:
        return None, "pdf-baglantisi-yok"

    aday = urljoin(sayfa.url, aday)
    if not C.kabul_edilir_pdf(aday):
        return None, f"guvenlik-durdurdu({urlparse(aday).netloc})"
    try:
        veri = await _govde(sayfa, aday)
        if veri:
            return veri, "ok"
    except Exception:
        pass
    return None, "pdf-alinamadi"


async def main():
    hedefler = hedefleri_hazirla()
    D.ozetleri_yukle(PDF)
    kalan = [h for h in hedefler if not (PDF / D.dosya_adi(h)).exists()]
    print(f"\nAcik erisim hedefi: {len(hedefler)} | Kalan: {len(kalan)}\n")

    yeni = not KAYIT.exists()
    kutuk = KAYIT.open("a", newline="", encoding="utf-8-sig")
    yaz = csv.writer(kutuk)
    if yeni:
        yaz.writerow(["Key", "Yil", "Yazar", "Baslik", "DOI", "OA", "Host",
                      "URL", "Dosya", "KB", "Sayfa", "Sonuc"])

    ok = 0
    async with async_playwright() as p:
        tar = await p.chromium.launch(headless=False, args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
        ])
        ctx = await tar.new_context(
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
            viewport={"width": 1380, "height": 900},
            accept_downloads=True, locale="en-US",
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
        sayfa = await ctx.new_page()

        for i, h in enumerate(kalan, 1):
            ad = D.dosya_adi(h)
            veri, sonuc = await tek_indir(sayfa, h)
            kb = sayfa_s = 0
            if veri:
                kopya, ilk = D.kopya_mi(veri, ad)
                if kopya:
                    sonuc, veri = f"KOPYA({ilk[:35]})", None
                elif len(veri) < 20_000:
                    sonuc, veri = f"supheli-kucuk({len(veri)//1024}KB)", None
                else:
                    (PDF / ad).write_bytes(veri)
                    kb, sayfa_s = len(veri) // 1024, D.sayfa_sayisi(veri)
                    ok += 1
                    print(f"[{i}/{len(kalan)}] OK {kb:6d}KB s{sayfa_s:3d} {ad[:50]}")
            if not veri:
                print(f"[{i}/{len(kalan)}] -- {sonuc[:32]:32s} {(h['baslik'] or '')[:36]}")

            yaz.writerow([h["key"], h["yil"], (h["yazar"] or "").split(";")[0],
                          h["baslik"], h["doi"], h["oa"], urlparse(h["pdf_url"]).netloc,
                          h["pdf_url"], ad if veri else "", kb, sayfa_s, sonuc])
            kutuk.flush()
            await asyncio.sleep(random.uniform(BEKLE_MIN, BEKLE_MAX))

        await tar.close()
    kutuk.close()
    print(f"\n{'='*58}\nINDIRILEN: {ok} / {len(kalan)}\nKlasor: {PDF}")
    if _captcha_hostlar:
        print("\nCAPTCHA nedeniyle atlanan sunucular "
              "(bunlar hocanin kendi tarayicisindan inebilir):")
        for h, n in sorted(_captcha_hostlar.items(), key=lambda x: -x[1]):
            print(f"  {n:3d}x  {h}")


if __name__ == "__main__":
    asyncio.run(main())
