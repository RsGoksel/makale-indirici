# -*- coding: utf-8 -*-
"""
1. ASAMA - COZUMLEME (resolve)
Son.csv icindeki her kayit icin YASAL ve ACIK ERISIM (open access) PDF adresi arar.
Hicbir yayinevi paywall'i asilmaz; sadece yayincinin/yazarin serbest biraktigi
kopyalar (OpenAlex + Unpaywall + Semantic Scholar + arXiv + PubMed Central) taranir.

Cikti: cozum.jsonl  (her satir bir kayit)
Tekrar calistirilabilir - mevcut cozum.jsonl'i okuyup kaldigi yerden devam eder.
"""
import csv, json, os, re, sys, time, unicodedata
from pathlib import Path
from urllib.parse import urlparse
import requests

BURADA   = Path(__file__).resolve().parent
CSV_YOLU = BURADA.parent / "Son.csv"
COZUM    = BURADA / "cozum.jsonl"
EPOSTA   = "vespula.tr@gmail.com"          # OpenAlex/Unpaywall "polite pool" icin gerekli

OTURUM = requests.Session()
OTURUM.headers.update({
    "User-Agent": f"YTU-Literature-Collector/1.0 (mailto:{EPOSTA})",
    "Accept": "application/json",
})

csv.field_size_limit(10**9)


# ----------------------------------------------------------------- yardimcilar
def yavas(sn):
    time.sleep(sn)


def istek(url, params=None, deneme=3, zaman_asimi=30):
    """Nazik GET: hata durumunda artan bekleme ile yeniden dener."""
    for d in range(deneme):
        try:
            c = OTURUM.get(url, params=params, timeout=zaman_asimi)
            if c.status_code == 429:                 # rate limit -> geri cekil
                yavas(10 * (d + 1))
                continue
            if c.status_code in (404, 422):
                return None
            c.raise_for_status()
            return c.json()
        except Exception:
            if d == deneme - 1:
                return None
            yavas(2 * (d + 1))
    return None


def normalize(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def benzerlik(a, b):
    """Basit jaccard - baslik eslesmesini dogrulamak icin."""
    A, B = set(normalize(a).split()), set(normalize(b).split())
    if not A or not B:
        return 0.0
    return len(A & B) / len(A | B)


def temiz_doi(d):
    d = (d or "").strip()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d, flags=re.I)
    return d.strip().rstrip(".")


# --------------------------------------------------- PDF adresi guvenlik filtresi
# 1) doi.org/dx.doi.org sadece bir YONLENDIRICI'dir - PDF degildir. Bunu takip
#    etmek bizi dogrudan yayinevinin paywall sayfasina goturur.
# 2) Asagidaki yayinevi sunucularina OTOMATIK istek atilmaz. Toplu indirme
#    tespit edilirse kurumun (YTU) TUM IP blogu kapatilir. Bu alanlar icin
#    resmi API (bkz. 03_elsevier_api.py) veya kutuphane yolu kullanilir.
YONLENDIRICILER = {"doi.org", "dx.doi.org", "www.doi.org"}

YASAK_HOSTLAR = {
    "sciencedirect.com", "elsevier.com", "linkinghub.elsevier.com",
    "link.springer.com", "springer.com", "springerlink.com",
    "onlinelibrary.wiley.com", "wiley.com",
    "asmedigitalcollection.asme.org",
    "ieeexplore.ieee.org", "pubs.acs.org", "journals.sagepub.com",
    "tandfonline.com", "iopscience.iop.org", "pubs.aip.org",
    "scopus.com", "www.scopus.com", "webofscience.com",
}


def kabul_edilir_pdf(url):
    """Bu adrese otomatik istek atmak guvenli ve anlamli mi?"""
    if not url:
        return False
    try:
        h = urlparse(url).netloc.lower().lstrip("www.")
        tam = urlparse(url).netloc.lower()
    except Exception:
        return False
    if tam in YONLENDIRICILER or h in YONLENDIRICILER:
        return False                      # PDF degil, yonlendirici
    for yasak in YASAK_HOSTLAR:
        if h == yasak or h.endswith("." + yasak) or tam == yasak:
            return False                  # kurumu riske atma
    return True


# --------------------------------------------------------- OpenAlex (toplu)
def openalex_toplu(doiler):
    """OpenAlex tek istekte 50 DOI kabul ediyor -> 556 DOI ~12 istek."""
    sonuc = {}
    guvenli = [d for d in doiler if "," not in d and "|" not in d]
    for i in range(0, len(guvenli), 50):
        grup = guvenli[i:i + 50]
        filtre = "doi:" + "|".join("https://doi.org/" + d for d in grup)
        v = istek("https://api.openalex.org/works",
                  {"filter": filtre, "per-page": 50, "mailto": EPOSTA})
        if v:
            for w in v.get("results", []):
                d = temiz_doi(w.get("doi", ""))
                if d:
                    sonuc[d.lower()] = w
        print(f"  OpenAlex {min(i+50, len(guvenli))}/{len(guvenli)}", flush=True)
        yavas(0.3)
    return sonuc


def openalex_pdf(w):
    """OpenAlex kaydindan en iyi acik erisim PDF adresini cikar."""
    if not w:
        return None, None, None
    adaylar = []
    for anahtar in ("best_oa_location", "primary_location"):
        loc = w.get(anahtar)
        if loc:
            adaylar.append(loc)
    adaylar += (w.get("locations") or [])
    # once gercek pdf_url alanlari
    for loc in adaylar:
        if loc and kabul_edilir_pdf(loc.get("pdf_url")):
            return loc["pdf_url"], (loc.get("source") or {}).get("display_name"), "openalex"
    # sonra depo (repository) barindirilan landing sayfalari
    for loc in adaylar:
        if not loc:
            continue
        if loc.get("is_oa") and kabul_edilir_pdf(loc.get("landing_page_url")):
            return (loc["landing_page_url"],
                    (loc.get("source") or {}).get("display_name"), "openalex-landing")
    oa = w.get("open_access") or {}
    if kabul_edilir_pdf(oa.get("oa_url")):
        return oa["oa_url"], None, "openalex-oaurl"
    return None, None, None


# ------------------------------------------------------------------ Unpaywall
def unpaywall(doi):
    v = istek(f"https://api.unpaywall.org/v2/{doi}", {"email": EPOSTA})
    if not v:
        return None, None
    tum = [v.get("best_oa_location") or {}] + (v.get("oa_locations") or [])
    # once dogrudan PDF baglantilari
    for loc in tum:
        if kabul_edilir_pdf(loc.get("url_for_pdf")):
            return loc["url_for_pdf"], loc.get("host_type")
    # sonra depo landing sayfalari (yayinevi sitesi degil)
    for loc in tum:
        if loc.get("host_type") == "repository" and kabul_edilir_pdf(loc.get("url")):
            return loc["url"], loc.get("host_type")
    return None, None


# ----------------------------------------------------------- Semantic Scholar
def semantic_scholar(doi):
    v = istek(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}",
              {"fields": "openAccessPdf,externalIds"})
    if not v:
        return None, None
    pdf = (v.get("openAccessPdf") or {}).get("url")
    if not kabul_edilir_pdf(pdf):
        pdf = None
    dis = v.get("externalIds") or {}
    # PubMed Central varsa en guvenilir ve tamamen serbest kaynak odur
    if not pdf and dis.get("PubMedCentral"):
        pdf = (f"https://www.ncbi.nlm.nih.gov/pmc/articles/"
               f"PMC{str(dis['PubMedCentral']).lstrip('PMC')}/pdf/")
    return pdf, dis.get("ArXiv")


# ------------------------------------------------- DOI'si olmayanlar icin arama
ESIK = 0.62      # baslik benzerlik esigi (jaccard)


def doi_bul(baslik, yil, dergi):
    """Once Crossref, sonra OpenAlex baslik aramasi. Baslik benzerligi ile dogrulanir."""
    if not (baslik or "").strip():
        return None, 0.0, None

    # --- Crossref bibliyografik arama ---
    sorgu = " ".join(x for x in (baslik, dergi, yil) if x)
    v = istek("https://api.crossref.org/works",
              {"query.bibliographic": sorgu[:480], "rows": 5, "mailto": EPOSTA})
    en_iyi, en_skor = None, 0.0
    if v:
        for it in (v.get("message", {}) or {}).get("items", []):
            bas = (it.get("title") or [""])[0]
            skor = benzerlik(baslik, bas)
            if skor > en_skor:
                en_iyi, en_skor = temiz_doi(it.get("DOI", "")), skor
    if en_skor >= ESIK:
        return en_iyi, en_skor, "crossref"

    # --- OpenAlex baslik aramasi (yedek) ---
    yavas(0.3)
    v = istek("https://api.openalex.org/works",
              {"filter": f"title.search:{normalize(baslik)[:200]}",
               "per-page": 5, "mailto": EPOSTA})
    if v:
        for w in (v.get("results") or []):
            skor = benzerlik(baslik, w.get("title") or w.get("display_name") or "")
            if skor > en_skor:
                en_iyi, en_skor = temiz_doi(w.get("doi", "")), skor
        if en_skor >= ESIK and en_iyi:
            return en_iyi, en_skor, "openalex-baslik"
    return None, en_skor, None


# ------------------------------------------------------------------------ ana
def main():
    kayitlar = list(csv.DictReader(open(CSV_YOLU, encoding="utf-8-sig")))
    print(f"CSV'de {len(kayitlar)} kayit bulundu.\n")

    # daha once cozulmus olanlari yukle (devam edilebilirlik)
    onceki = {}
    if COZUM.exists():
        for satir in COZUM.open(encoding="utf-8"):
            try:
                o = json.loads(satir)
                onceki[o["key"]] = o
            except Exception:
                pass
        print(f"Onceki cozumden {len(onceki)} kayit yuklendi.\n")

    # --- 1) DOI'si olmayanlar icin DOI bul --------------------------------
    doisiz = [k for k in kayitlar
              if not temiz_doi(k["DOI"]) and k["Key"] not in onceki]
    if doisiz:
        print(f"[1/3] DOI'si olmayan {len(doisiz)} kayit icin Crossref taramasi...")
        for i, k in enumerate(doisiz, 1):
            d, skor, nereden = doi_bul(k["Title"], k["Publication Year"],
                                       k["Publication Title"])
            if d:
                k["DOI"] = d
                k["_doi_kaynak"] = f"{nereden}({skor:.2f})"
            if i % 20 == 0:
                print(f"  {i}/{len(doisiz)}", flush=True)
            yavas(0.6)                                    # Crossref'e nazik davran
        bulunan = sum(1 for k in doisiz if temiz_doi(k["DOI"]))
        print(f"  -> {bulunan} tanesi icin DOI bulundu.\n")

    # --- 2) OpenAlex toplu sorgu ------------------------------------------
    hedef = [k for k in kayitlar if k["Key"] not in onceki]
    doiler = [temiz_doi(k["DOI"]) for k in hedef if temiz_doi(k["DOI"])]
    print(f"[2/3] OpenAlex toplu sorgu ({len(doiler)} DOI)...")
    oa_harita = openalex_toplu(doiler) if doiler else {}
    print(f"  -> OpenAlex'te {len(oa_harita)} kayit eslesti.\n")

    # --- 3) Kayit kayit cozumle -------------------------------------------
    print(f"[3/3] Acik erisim PDF adresleri cozumleniyor ({len(hedef)} kayit)...")
    cikti = COZUM.open("a", encoding="utf-8")
    acik = 0
    for i, k in enumerate(hedef, 1):
        doi = temiz_doi(k["DOI"])
        w   = oa_harita.get(doi.lower()) if doi else None

        pdf, barindiran, kaynak = openalex_pdf(w)

        # OpenAlex bulamadiysa Unpaywall'a sor
        if not pdf and doi:
            pdf, barindiran = unpaywall(doi)
            if pdf:
                kaynak = "unpaywall"
            yavas(0.15)

        # o da bulamadiysa Semantic Scholar
        arxiv = None
        if doi:
            if not pdf:
                pdf, arxiv = semantic_scholar(doi)
                if pdf:
                    kaynak = "semanticscholar"
                yavas(0.4)

        # arXiv varsa dogrudan arXiv PDF'i tercih et (en guvenilir)
        if arxiv:
            pdf, kaynak = f"https://arxiv.org/pdf/{arxiv}.pdf", "arxiv"

        kayit = {
            "key":        k["Key"],
            "tip":        k["Item Type"],
            "yil":        k["Publication Year"],
            "yazar":      k["Author"],
            "baslik":     k["Title"],
            "dergi":      k["Publication Title"],
            "doi":        doi,
            "doi_kaynak": k.get("_doi_kaynak", "csv" if doi else "yok"),
            "url":        k["Url"],
            "acik_erisim": bool(pdf),
            "pdf_url":    pdf,
            "barindiran": barindiran,
            "kaynak":     kaynak,
            "oa_durum":   ((w or {}).get("open_access") or {}).get("oa_status"),
        }
        cikti.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        cikti.flush()
        if pdf:
            acik += 1
        if i % 25 == 0:
            print(f"  {i}/{len(hedef)}  (acik erisim: {acik})", flush=True)
    cikti.close()

    toplam = len(onceki) + len(hedef)
    print(f"\nBitti. {toplam} kayit cozumlendi, bu oturumda {acik} acik erisim PDF bulundu.")
    print(f"Cikti: {COZUM}")


if __name__ == "__main__":
    main()
