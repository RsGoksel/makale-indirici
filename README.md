# Makale İndirici

Scopus/Zotero listenizdeki akademik yayınların tam metin PDF'lerini toplu indirir.
Tek tek tıklamak yerine listeyi verip bırakıyorsunuz.

İki kanal var:

| Kanal | Ne yapar | Erişim gerekir mi |
|---|---|---|
| **Açık erişim** | Yayıncının/yazarın serbest bıraktığı kopyaları bulur | Hayır |
| **Kurumsal** | Sizin YTÜ/Duke aboneliğinizle indirir | Evet, sizin girişiniz |
| **Elsevier API** | 10.1016 makalelerini resmî kanaldan indirir | Ücretsiz API anahtarı |

---

## Yapay zekâya verilecek hazır komut

Claude Code / Codex gibi bir araca şunu yapıştırmanız yeterli:

```
https://github.com/RsGoksel/makale-indirici reposunu klonla, README'yi oku
ve kurulumu yap. tum_kayitlar.csv listesindeki yayınların PDF'lerini indir.
Önce acik_erisim_indir.py ile bedava olanları topla, sonra indir.py'yi
çalıştır — o aşamada Chrome açılacak, kurumsal girişi BEN yapacağım,
sen bekle. Şifremi sorma, sana vermeyeceğim.
```

**Giriş nasıl çalışır:** Program açılışta gerçek bir makale üzerinde erişimi
sınar. Erişim yoksa Chrome'u açıp bekler ve **20 saniyede bir tekrar dener** —
siz girişi tamamladığınız anda kendiliğinden devam eder. Terminale dönüp
ENTER'a basmanız gerekmez.

Erişim kurulamazsa program **başlamadan durur**; 659 kaydı boşuna denemez.
Ayrıca çalışma sırasında üst üste 15 başarısızlık olur ve tek bir başarı
yoksa kendini durdurur.

> **Şifrenizi hiçbir yapay zekâya vermeyin.** Bu programın şifreye ihtiyacı yok:
> Chrome penceresi açılır, girişi *siz* yaparsınız, program o oturumu kullanır.
> Şifre isteyen bir akış varsa yanlış bir şey oluyordur.

**Liste hazır geliyor:** `tum_kayitlar.csv` (737 benzersiz yayın) repoda mevcut.
Ham hâlleri `liste/` klasöründe. Kendi listenizi kullanacaksanız `.xlsx`/`.csv`
dosyanızı ana klasöre koyup `python indir.py dosyaadi.xlsx` deyin.

---

## Hızlı başlangıç (elle)

```bash
git clone https://github.com/RsGoksel/makale-indirici
cd makale-indirici
pip install -r requirements.txt
playwright install chromium
python indir.py
```

Açılan Chrome'da **kurumsal girişinizi yapın**, terminale dönüp **ENTER**'a basın.
Gerisi kendiliğinden akar. PDF'ler `PDF/` klasörüne düşer.

Giriş bir kez yapılır, sonraki çalıştırmalarda hatırlanır.
Yeniden giriş: `python indir.py --giris`

---

## ⚠️ Önce bunu okuyun: neden yavaş indiriyor?

Program iki makale arasında **15–25 saniye bekler**. Bu bir hata değil, kasıtlı.

Yayınevleri (özellikle Elsevier/ScienceDirect) toplu indirmeyi tespit ederse
**tek bir hesabı değil, üniversitenin tüm IP bloğunu** erişime kapatır.
Bu bekleme hem sizi hem kurumu korur. **Düşürmeyin.**

650 yayın için ~3 saat sürer. Arka planda çalışmaya bırakabilirsiniz;
bilgisayarı kapatırsanız kaldığı yerden devam eder.

Ayrıca bu program **ScienceDirect, Springer, Wiley, IEEE, ACS, SAGE, Taylor &
Francis, IOP, AIP** sitelerine kendi başına hiç istek atmaz. Bu sitelere
yalnızca *siz giriş yaptıktan sonra*, sizin tarayıcı oturumunuz üzerinden
gidilir.

---

## Elsevier makaleleri (en büyük blok)

Listelerin çoğunda ağırlık Elsevier'dedir (bizim listede 737 yayının 312'si).
Bunlar için **yayınevinin kendi onayladığı** resmî yol var — kazıma değil,
o yüzden kurum engellenmez.

**1. Ücretsiz API anahtarı alın** (~3 dakika)

https://dev.elsevier.com/apikey/manage → kurumsal e-postanızla giriş →
"Create API Key" → bir isim verin (ör. `YTU literature review`)

**2. Anahtarı tanımlayın**

```bash
setx ELSEVIER_API_KEY "buraya_anahtariniz"
```

Terminali kapatıp yeniden açın.

**3. Kampüs ağından veya YTÜ VPN'i açıkken çalıştırın**

```bash
python elsevier_indir.py
```

Yetkilendirme kurumun aboneliğine göre IP üzerinden yapılır, o yüzden
kampüs ağı veya VPN şart.

---

## Betikler

| Dosya | Ne işe yarar |
|---|---|
| `indir.py` | **Ana program.** Kurumsal erişiminizle indirir |
| `acik_erisim_indir.py` | Açık erişim kopyalarını tarar ve indirir (erişim gerekmez) |
| `elsevier_indir.py` | Elsevier resmî TDM API'si ile indirir |
| `birlestir.py` | Birden çok listeyi tek dosyada birleştirir, mükerrerleri ayıklar |
| `rapor.py` | `RAPOR.xlsx` üretir: ne indi, ne inmedi, neden |
| `01_cozumle.py` | Açık erişim adres çözümleyici (diğerleri bunu kullanır) |
| `02_indir.py` | İndirme motoru + güvenlik filtresi (diğerleri bunu kullanır) |

### Önerilen sıra

```bash
python birlestir.py           # listeleri birleştir (birden fazlaysa)
python acik_erisim_indir.py   # bedava olanları topla
python elsevier_indir.py      # Elsevier'leri resmî API ile al
python indir.py               # kalanları kendi erişiminizle
python rapor.py               # ne eksik kaldı, RAPOR.xlsx'e bak
```

---

## Neleri kendiliğinden halleder

| | |
|---|---|
| **Kaldığı yerden devam** | Yarıda keserseniz tekrar çalıştırın, inenleri atlar |
| **CAPTCHA'yı atlar** | "İnsan olduğunuzu doğrulayın" ekranında sizi bekletmez |
| **Mükerrer denetimi** | Aynı dosyanın iki kayda inmesini MD5 ile yakalar |
| **Bozuk dosya denetimi** | `%PDF` imzası ve boyut kontrolü; HTML'i PDF diye kaydetmez |
| **Sertifika sorunu** | Üniversite depolarındaki hatalı SSL sertifikalarını aşar |
| **İki format** | Zotero CSV ve ham Scopus Excel'i birlikte okur |
| **Şifre saklamaz** | Giriş sizin tarayıcınızda kalır, program şifre görmez |

## Dosya adlandırma

```
2019_Bejan_Constructal_law_of_design_and_evolution_ABC12345.pdf
 yıl  yazar  başlık                                     kayıt no
```

---

## İnmeyenler ne olacak?

`indirme_kaydi.csv` dosyasında her satırın **Sonuc** sütununa bakın:

| Sonuç | Anlamı | Ne yapmalı |
|---|---|---|
| `ok` | İndi | — |
| `pdf-baglantisi-yok` | Sayfada PDF linki yok | Aboneliğiniz kapsamıyor olabilir |
| `CAPTCHA-atlandi` | Site bot doğrulaması istedi | Elle açıp indirin |
| `pdf-degil(403)` | Erişim reddedildi | Kurumsal girişi kontrol edin |
| `guvenlik-durdurdu` | Paywall'lı yayınevi — kasıtlı atlandı | `indir.py` ile kendi girişinizden |
| `adres-yok` | Kayıtta DOI/link yok | Kütüphane / ILL talebi |

Toplu görmek için `python rapor.py` → **RAPOR.xlsx** → *Eksikler* sayfası.
Her satırda DOI linki ve önerilen yol yazar.

---

## Sorun giderme

**`playwright` bulunamadı**
```bash
pip install -r requirements.txt
playwright install chromium
```

**Chrome açılıyor ama giriş sayfası gelmiyor** → `python indir.py --giris`

**Her makalede `pdf-degil(403)` / hiç PDF inmiyor**

Kurumsal oturum kurulmamış demektir. Sırayla:

1. `python indir.py --giris`
2. Açılan Chrome'da YTÜ / Duke girişini tamamlayın
3. **Aynı pencerede** bir ScienceDirect makalesi açıp PDF'in gerçekten
   indiğini kendiniz görün — bu adımı atlamayın, asıl doğrulama budur
4. Program erişimi kendiliğinden algılayıp devam eder

Kampüs dışındaysanız **VPN açık olmalı**. Bazı kurumlarda erişim yalnızca
kütüphane proxy'si üzerinden gelir; o durumda önce proxy adresinden bir
makaleye girip oturumu açın.

**Çok yavaş** → Kasıtlı. Bkz. yukarıdaki uyarı. Değiştirmeyin.

---

## İlgili proje

Bot koruması (Cloudflare, "insan olduğunuzu doğrulayın" ekranları) yüzünden
inmeyen sayfalar için gelişmiş bir tarayıcı otomasyonu isterseniz:

**MechCP** — https://github.com/RsGoksel/MechCP

Stealth tarayıcı MCP sunucusu; JS doğrulaması gerektiren sitelerde bu repodaki
`acik_erisim_indir.py`'nin yapamadığını yapabilir. İsteğe bağlıdır, bu program
onsuz da çalışır.

---

## Lisans

MIT
