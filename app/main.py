"""Klinik resepsiyonist köprüsü ve personel paneli.

Tek servis: WhatsApp webhook'unu karşılar, ajanı çağırır, cevabı gönderir; aynı
uygulama personelin paneli. İki ayrı yetki var — panel cookie'si (personel) ve
X-Ic-Anahtar (ajanın CRM'e yazması). Biri diğerini açmaz.
"""

import asyncio
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeSerializer

PROJE_KOKU = Path(__file__).resolve().parent.parent
load_dotenv(PROJE_KOKU / ".env")

from app import ajan, bildirim, devri, doktor, hafif, hatirlatma, instagram, iyilestirme, kazanc, kural, openwa, rapor, saglik, unipile  # noqa: E402  (load_dotenv'den sonra)
from app.crm import (  # noqa: E402
    CalismaSaatiDisi,
    GecmisTarih,
    RandevuCakismasi,
    DoktorYok,
    _calisma_penceresi,
    ayar_yaz,
    devir_yaz,
    devirdekiler,
    ayarlari_yukle,
    dolu_araliklar,
    doktor_bazli_doluluk,
    doktor_durum_yaz,
    doktor_eposta_guncelle,
    doktor_ekle,
    doktorlar_listele,
    en_bos_doktor,
    en_erken_uygun,
    gorusme_ekle,
    gorusme_wa_id_yaz,
    hastanin_doktoru,
    gun_bazli_doluluk,
    hizmet_dagilimi,
    ozet_sayilar,
    saat_bazli_doluluk,
    gorusme_gecmisi,
    kisi_bul,
    kisi_sil,
    kisi_upsert,
    kisiler_listele,
    personel_notu_yaz,
    randevu_iptal,
    randevu_durum_yaz,
    randevu_olustur,
    randevular_araliginda,
    randevular_listele,
    isaretlenmeyen_randevular,
)
from app.db import baglan, sema_kur  # noqa: E402
from app.hizmet import (  # noqa: E402
    HizmetVar,
    _tl,
    fiyat_guncelle,
    fiyat_metni,
    hizmet_ekle,
    hizmetler_listele,
    kampanya_durum_yaz,
    kampanya_ekle,
    kampanyalar_listele,
)
from app.kullanici import (  # noqa: E402
    HesapKilitli,
    KullaniciVar,
    ParolaZayif,
    ilk_admin_kur,
    islem_kayitlari,
    islem_yaz,
    kullanici_dogrula,
    kullanici_durum_yaz,
    kullanici_ekle,
    kullanici_getir,
    kullanici_telefon_yaz,
    kullanicilar_listele,
    parola_degistir,
)
from app.kb import (  # noqa: E402
    bilgi_ekle,
    bilgi_guncelle,
    bilgi_aktiflestir,
    bilgi_pasiflestir,
    bilgiler_listele,
    hermes_md_yaz,
)
from egitim import metni_ayristir  # noqa: E402  (URL tarama vendor konsolunda: egitim.sunucu)

log = logging.getLogger("klinik")

HERMES_MD = PROJE_KOKU / ".hermes.md"
COOKIE_ADI = "klinik_oturum"
HATA_MESAJI = (
    "Mesajınızı aldık, birazdan size dönüş yapacağız. Acil durumlar için bizi arayabilirsiniz."
)

_cookie_secret = os.environ.get("COOKIE_SECRET")
if not _cookie_secret:
    raise RuntimeError("COOKIE_SECRET env değişkeni zorunlu (panel oturum çerezlerini imzalar)")
imzalayici = URLSafeSerializer(_cookie_secret, salt="panel")
sablonlar = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

# Panelde görünen isimler — DB'deki 3 durum (bekliyor/onayli/iptal) değişmiyor,
# yalnız daha açıklayıcı görünsün diye eşleniyor. CSS sınıfı hâlâ ham değeri
# kullanıyor (rozet.aktif/pasif gibi renk sınıfları bundan etkilenmez).
DURUM_ETIKETLERI = {"bekliyor": "Planlandı", "onayli": "Teyit Edildi",
                    "geldi": "Geldi", "gelmedi": "Gelmedi", "iptal": "İptal Edildi"}
sablonlar.env.filters["durum_etiketi"] = lambda d: DURUM_ETIKETLERI.get(d, d)

# Coolify konteynere deploy edilen commit'i `SOURCE_COMMIT` ile veriyor. Panelin
# altında görünmesi "sunucudaki kod hangi commit" sorusunu SSH'siz cevaplıyor —
# tanımlı değilse (yerel çalıştırma) hiç basılmaz.
sablonlar.env.globals["surum"] = os.environ.get("SOURCE_COMMIT", "")[:7]


@asynccontextmanager
async def yasam(app: FastAPI):
    import asyncio

    c = baglan()
    sema_kur(c)
    # Panelden girilen ayarlar env'i ezer — env yalnız hiç kayıt yoksa geçerli.
    ayarlari_yukle(c)
    hermes_md_yaz(c, HERMES_MD)
    if ilk_admin_kur(c):
        log.warning("İlk yönetici oluşturuldu: kullanıcı 'admin', parola .env'deki PANEL_PAROLA")
    c.close()

    # Nöbetçiler doktorun gözetiminde: kayıt + supervisor başlatır. Biri
    # çökerse doktor yeniden doğurur (app/doktor.py supervisor).
    doktor.baglan_fn_ayarla(baglan)
    doktor.kayit("saglik", saglik.nobetci, os.environ.get("SAGLIK_NOBETCISI", "1") == "1")
    doktor.kayit("hatirlatma", hatirlatma.nobetci, os.environ.get("HATIRLATMA_NOBETCISI", "1") == "1")
    # İnsan devri geri alması: personel 2 saat cevap vermezse asistan geri döner
    doktor.kayit("devri", devri.nobetci, os.environ.get("DEVRI_NOBETCISI", "1") == "1")
    # Instagram taşıma katmanı env ile seçilir (HANDOFF madde 8): varsayılan
    # Composio yoklaması, `INSTAGRAM_SAGLAYICI=unipile` ile Unipile webhook'una
    # geçilir — Composio IG nöbetçisi o an durur, ikisi yan yana çalışmaz.
    if os.environ.get("INSTAGRAM_SAGLAYICI") == "unipile" and unipile.yapilandirildi_mi():
        ig_acik = os.environ.get("INSTAGRAM_NOBETCISI", "1") == "1"
        doktor.kayit("instagram", unipile.nobetci, ig_acik)
        if ig_acik:
            log.info("Instagram bilgilendirme kanalı Unipile'da (webhook + hesap durumu)")
    else:
        # Composio yolunda yapılandırılmamışsa nöbetçi hiç başlamaz — boşa
        # Composio çağrısı yapmaz, sağlık nöbetçisi de alarm çalmaz.
        ig_acik = (os.environ.get("INSTAGRAM_NOBETCISI", "1") == "1"
                   and instagram.yapilandirildi_mi())
        doktor.kayit("instagram", instagram.nobetci, ig_acik)
        if ig_acik:
            log.info("Instagram bilgilendirme kanalı açık (%d sn aralık)", instagram.ARALIK_SN)
    # Telegram yapılandırılmamışsa haftalık rapor da atlanır — göndereceği yer yok.
    rapor_acik = (os.environ.get("RAPOR_NOBETCISI", "1") == "1"
                  and bool(os.environ.get("TELEGRAM_BOT_TOKEN")))
    doktor.kayit("rapor", rapor.nobetci, rapor_acik)
    doktor_gorevi = asyncio.create_task(doktor.supervisor())
    yield
    doktor_gorevi.cancel()


app = FastAPI(title="Klinik Resepsiyonist", lifespan=yasam)
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")

# Panel başlığı ve marka. Her kliniğe ayrı kurulum yapıldığı için tek değişken yeter.
KLINIK_ADI = os.environ.get("KLINIK_ADI", "Klinik Paneli")
# Jinja global: her şablona ayrı ayrı context'e koymak yerine tek yerden.
sablonlar.env.globals["klinik_adi"] = KLINIK_ADI


def db():
    c = baglan()
    try:
        yield c
    finally:
        c.close()


# ── yetkilendirme ───────────────────────────────────────────

def _oturum_kullanici_id(request: Request) -> int | None:
    kurabiye = request.cookies.get(COOKIE_ADI)
    if not kurabiye:
        return None
    try:
        veri = imzalayici.loads(kurabiye)
        return int(veri["k"]) if isinstance(veri, dict) and "k" in veri else None
    except (BadSignature, KeyError, ValueError, TypeError):
        return None


# Demo izleyicisi: gerçek kullanıcı değil, GET /demo/<token> çerezi. Bütün
# sayfaları görür, hiçbir POST'u geçemez — kontrol aşağıda personel'de, tek yerde.
IZLEYICI = {"id": 0, "kullanici_adi": "demo-izleyici", "ad": "Demo İzleyici",
            "rol": "izleyici", "aktif": True}


def personel(request: Request):
    """Panel sayfaları için. Yetkisizse /giris'e yönlendirir.

    Kullanıcıyı request.state'e koyar; işlem kaydı kimin yaptığını oradan okur.
    Pasifleştirilen kullanıcının açık oturumu bir sonraki istekte kapanır.
    """
    kurabiye = request.cookies.get(COOKIE_ADI)
    veri = None
    if kurabiye:
        try:
            veri = imzalayici.loads(kurabiye)
        except (BadSignature, TypeError):
            veri = None
        if isinstance(veri, dict) and veri.get("d"):
            # Kill-switch: DEMO_KAPALI=1 env'i izleyiciyi anında kapatır.
            if os.environ.get("DEMO_KAPALI"):
                raise HTTPException(status_code=303, headers={"Location": "/giris"})
            if request.method == "POST":
                raise HTTPException(403, "Demo modunda değişiklik yapılamaz")
            request.state.kullanici = IZLEYICI
            request.state.oturum = veri
            return

    # İmzalı çerezin kendisi — yönetici damgası ("y") yonetici() okur.
    request.state.oturum = veri if isinstance(veri, dict) else {}

    kid = _oturum_kullanici_id(request)
    if kid is None:
        # Test süresince oturumsuz gelen şifre ekranına değil demo izleyiciye
        # düşer (DEMO_KAPALI=1 ile eski haline döner). Personel /giris'ten
        # giriş yapınca çerezin üzerine yazar, demo bitmiş olur.
        hedef = "/giris" if os.environ.get("DEMO_KAPALI") else "/demo"
        raise HTTPException(status_code=303, headers={"Location": hedef})

    c = baglan()
    try:
        k = kullanici_getir(c, kid)
    finally:
        c.close()

    if not k or not k["aktif"]:
        raise HTTPException(status_code=303, headers={"Location": "/giris?hata=oturum"})

    request.state.kullanici = k


def _damga_dakika() -> int:
    return int(os.environ.get("YONETICI_DAMGA_DAKIKA", "30"))


def yonetici(request: Request):
    """Yalnız admin + ikinci parola damgası. Kullanıcı yönetimi ve doktor tanımı buradan geçer.

    Demo izleyicisi buradan da geçer (sayfaları görür); POST'ları personel
    kestiği için yazma yolu yok. Admin için ek şart: oturum çerezindeki "y"
    damgası (parolayı az önce yeniden doğrulamanın imzalı kanıtı) geçerli
    olmalı — resepsiyonda açık kalan ekranda fiyat değiştirilemesin diye.
    Damga giriş ve /yonetici-kilit doğrulamalarında konur, süre dolunca
    yönetici sayfaları küçük parola ekranına düşer.
    """
    personel(request)
    if request.state.kullanici["rol"] == "izleyici":
        return
    if request.state.kullanici["rol"] != "admin":
        raise HTTPException(403, "Bu sayfa yalnızca yöneticiler içindir")
    if getattr(request.state, "oturum", {}).get("y", 0) < time.time():
        raise HTTPException(status_code=303, headers={"Location": "/yonetici-kilit"})


def _kim(request: Request) -> dict | None:
    return getattr(request.state, "kullanici", None)


def ic_anahtar(request: Request):
    """Ajanın kullandığı iç API için. Panel cookie'si buraya geçmez."""
    beklenen = os.environ.get("IC_API_ANAHTARI")
    if not beklenen or request.headers.get("X-Ic-Anahtar") != beklenen:
        raise HTTPException(status_code=401, detail="Geçersiz iç anahtar")


@app.exception_handler(HTTPException)
async def yonlendir_ya_da_hata(request: Request, exc: HTTPException):
    if exc.status_code == 303 and "Location" in (exc.headers or {}):
        return RedirectResponse(exc.headers["Location"], status_code=303)
    # Ajan iç API'yi curl ile çağırıp cevabı okuyor; HTML dönerse "o saat dolu"
    # ile "sunucu çöktü" arasındaki farkı göremez ve hastaya yanlış şey söyler.
    if request.url.path.startswith("/api/"):
        return JSONResponse({"hata": exc.detail}, status_code=exc.status_code)

    return HTMLResponse(f"<h1>{exc.status_code}</h1><p>{exc.detail}</p>", status_code=exc.status_code)


# ── giriş ───────────────────────────────────────────────────

@app.get("/giris", response_class=HTMLResponse)
def giris_sayfasi(request: Request, hata: str = ""):
    return sablonlar.TemplateResponse(request, "giris.html", {"hata": hata})


@app.post("/giris")
def giris(kullanici_adi: str = Form(...), parola: str = Form(...), conn=Depends(db)):
    try:
        k = kullanici_dogrula(conn, kullanici_adi, parola)
    except HesapKilitli:
        return RedirectResponse("/giris?hata=kilit", status_code=303)
    if not k:
        # Kullanıcı adı mı parola mı yanlış, söylemiyoruz — hesap sayımına yardım etmez
        return RedirectResponse("/giris?hata=1", status_code=303)

    islem_yaz(conn, k, "giriş")
    # Girişte parola az önce doğrulandı — admin oturumu damgayla açılır,
    # yönetici ilk sayfada ikinci parola ekranına düşmez.
    veri = {"k": k["id"]}
    if k["rol"] == "admin":
        veri["y"] = time.time() + _damga_dakika() * 60
    y = RedirectResponse("/", status_code=303)
    y.set_cookie(COOKIE_ADI, imzalayici.dumps(veri), httponly=True, samesite="lax")
    return y


# ── yönetici ikinci parolası ────────────────────────────────

@app.get("/yonetici-kilit", response_class=HTMLResponse, dependencies=[Depends(personel)])
def yonetici_kilit_sayfasi(request: Request, hata: str = ""):
    if request.state.kullanici["rol"] != "admin":
        raise HTTPException(403, "Bu sayfa yalnızca yöneticiler içindir")
    return sablonlar.TemplateResponse(request, "yonetici-kilit.html", {"hata": hata})


@app.post("/yonetici-kilit", dependencies=[Depends(personel)])
def yonetici_kilit(request: Request, parola: str = Form(...), conn=Depends(db)):
    """Damga süresi dolunca yönetici KENDİ parolasını yeniden doğrular.

    Aynı `kullanici_dogrula` geçer: hatalı denemeler burada da sayılıp
    hesabı aynı şekilde kilitler.
    """
    k = request.state.kullanici
    try:
        d = kullanici_dogrula(conn, k["kullanici_adi"], parola)
    except HesapKilitli:
        return RedirectResponse("/yonetici-kilit?hata=kilit", status_code=303)
    if not d:
        islem_yaz(conn, k, "yönetici doğrulaması başarısız")
        return RedirectResponse("/yonetici-kilit?hata=1", status_code=303)

    islem_yaz(conn, k, "yönetici doğrulaması")
    y = RedirectResponse("/yonetici", status_code=303)
    y.set_cookie(
        COOKIE_ADI,
        imzalayici.dumps({"k": k["id"], "y": time.time() + _damga_dakika() * 60}),
        httponly=True, samesite="lax",
    )
    return y


@app.post("/cikis")
def cikis():
    y = RedirectResponse("/giris", status_code=303)
    y.delete_cookie(COOKIE_ADI)
    return y


@app.get("/demo")
def demo_giris():
    """Herkese açık salt-okunur panel girişi — QR koda basılan tek sabit link.

    Parola sormaz, izleyici çerezi bırakır. Demo verisi sahteyken güvenli;
    gerçek klinik verisi geldiğinde `DEMO_KAPALI=1` env'i ile kapatılır
    (açık oturumlar dahil, bir sonraki istekte düşer).
    """
    y = RedirectResponse("/", status_code=303)
    y.set_cookie(COOKIE_ADI, imzalayici.dumps({"d": 1}), httponly=True, samesite="lax")
    return y


# ── panel ───────────────────────────────────────────────────

GUNLER_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
            "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(personel)])
def ozet(request: Request, conn=Depends(db)):
    gunler = gun_bazli_doluluk(conn)
    saatler = saat_bazli_doluluk(conn)
    d = devirdekiler(conn)
    b = date.today()

    # Grafiğin başlığında "en yoğun gün" yazılır; hiç randevu yoksa bir gün seçilmez
    yogun_gun = max(gunler, key=lambda g: g["adet"]) if gunler else None
    yogun_saat = max(saatler, key=lambda s: s["adet"]) if saatler else None

    return sablonlar.TemplateResponse(request, "ozet.html", {
        "sayfa": "ozet",
        "kullanici": _kim(request),
        "bugun": f"{b.day} {AYLAR_TR[b.month - 1]} {b.year}, {GUNLER_TR[b.weekday()]}",
        "sayilar": ozet_sayilar(conn),
        "devir_sayisi": len(d),
        "devirdekiler": d,
        "gunler": gunler,
        "saatler": saatler,
        "yogun_gun": yogun_gun if yogun_gun and yogun_gun["adet"] else None,
        "yogun_saat": yogun_saat if yogun_saat and yogun_saat["adet"] else None,
        "hizmetler": hizmet_dagilimi(conn),
        "randevular": randevular_listele(conn, gun=b),
        "isaretlenmeyen": isaretlenmeyen_randevular(conn),
        "doktor_yuk": doktor_bazli_doluluk(conn),
        "kisiler": kisiler_listele(conn)[:8],
        "saglik": saglik.saglik_ozeti(conn),
    })


@app.get("/bilgi", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def bilgi_sayfasi(request: Request, hata: str = "", conn=Depends(db)):
    gunler, ac, kapa = _calisma_penceresi()
    return sablonlar.TemplateResponse(request, "bilgi.html", {
        "sayfa": "bilgi",
        "kullanici": _kim(request),
        "bilgiler": bilgiler_listele(conn),
        "hata": hata,
        "calisma_gunleri": gunler,
        "acilis": ac.strftime("%H:%M"),
        "kapanis": kapa.strftime("%H:%M"),
        "saglik": saglik.saglik_ozeti(conn),
    })


@app.post("/bilgi/calisma", dependencies=[Depends(yonetici)])
def calisma_kaydet(request: Request, acilis: str = Form(...), kapanis: str = Form(...),
                   gun: list[int] = Form([]), conn=Depends(db)):
    """Çalışma günleri/saatleri — randevu penceresinin tek doğru kaynağı.

    Bilgi tabanındaki "çalışma saatleri" metni ajanın AĞZI, burası sistemin
    KAPISI. İkisi ayrışınca ajan cumartesi öneriyor ama randevu 422 dönüyor;
    canlıda tam olarak bu yaşandı, o yüzden ayar metnin yanına kondu.
    """
    if not gun:
        return RedirectResponse("/bilgi?hata=En az bir gün seçilmeli", status_code=303)
    if acilis >= kapanis:
        return RedirectResponse("/bilgi?hata=Açılış kapanıştan önce olmalı", status_code=303)

    ayar_yaz(conn, "calisma_gunleri", ",".join(str(g) for g in sorted(gun)))
    ayar_yaz(conn, "calisma_saatleri", f"{acilis}-{kapanis}")
    islem_yaz(conn, _kim(request), "çalışma penceresini değiştirdi",
              f"{sorted(gun)} {acilis}-{kapanis}")
    return RedirectResponse("/bilgi", status_code=303)


@app.post("/bilgi", dependencies=[Depends(yonetici)])
def bilgi_kaydet(
    request: Request, baslik: str = Form(...), icerik: str = Form(...), kategori: str = Form("genel"),
    conn=Depends(db),
):
    bid = bilgi_ekle(conn, baslik, icerik, kategori)
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "bilgi ekledi", f"#{bid} {baslik}")
    return RedirectResponse("/bilgi", status_code=303)


@app.post("/bilgi/{bilgi_id}/guncelle", dependencies=[Depends(yonetici)])
def bilgi_duzenle(
    request: Request, bilgi_id: int, baslik: str = Form(...), icerik: str = Form(...),
    kategori: str = Form("genel"), conn=Depends(db),
):
    bilgi_guncelle(conn, bilgi_id, baslik, icerik, kategori)
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "bilgi düzenledi", f"#{bilgi_id} {baslik}")
    return RedirectResponse("/bilgi", status_code=303)


@app.post("/bilgi/{bilgi_id}/pasiflestir", dependencies=[Depends(yonetici)])
def bilgi_kapat(request: Request, bilgi_id: int, conn=Depends(db)):
    bilgi_pasiflestir(conn, bilgi_id)
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "bilgi pasifleştirdi", f"#{bilgi_id}")
    return RedirectResponse("/bilgi", status_code=303)


@app.post("/bilgi/{bilgi_id}/aktiflestir", dependencies=[Depends(yonetici)])
def bilgi_ac(request: Request, bilgi_id: int, conn=Depends(db)):
    bilgi_aktiflestir(conn, bilgi_id)
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "bilgi aktifleştirdi", f"#{bilgi_id}")
    return RedirectResponse("/bilgi", status_code=303)


# ── ajan eğitim merkezi ──────────────────────────────────────
# İki girdi: sohbetle eğit (personel yazar, AKTİF iner) ve site tarama
# (makine kazır, PASİF/taslak iner — onay Bilgi Tabanı'nda, yukarıdaki rotalarla).

# Ajana sor: personelin "ne öğrendim?" diye sorduğu demo sohbeti.
# ponytail: oturum-başı sohbet bellekte (dict[user_id]). Demo aracıdır;
# yeniden başlatmada sıfırlanır, çok-worker'da paylaşılmaz. Üretim değil.
_egitim_sohbet: dict[int, list[dict]] = {}


def _ajan_sor(conn, gecmis: list[dict], mesaj: str) -> str:
    """Demo yolu: kural → hafif → ajan. WhatsApp/CRM yan etkisi yoktur.

    Bu gerçek ajan beynidir — simülasyon değil. Ajan araç çağırabilir
    (randevu açar vb.); burada WhatsApp yerine bu ekran kullanıldığı için
    görüşme DB'ye yazılmaz, kimseye mesaj gitmez. Aynısı vendor konsolunda
    (egitim.sunucu._ajan_sor) — iki ayrı app, bilinçli tekrar."""
    yanit = kural.cevap_dene(conn, mesaj)
    if yanit:
        return yanit
    dene = hafif.cevap_dene(gecmis, mesaj)
    if dene:
        return dene[0]
    yanit, _kullanim = ajan.cevap_uret(gecmis, mesaj)
    yanit, _konum = ajan.konum_ayikla(yanit)
    return yanit


def _egitim_render(request: Request, conn, **ekstra):
    kid = _kim(request)["id"]
    return sablonlar.TemplateResponse(request, "egitim.html", {
        "sayfa": "egitim",
        "kullanici": _kim(request),
        "taslak_adedi": sum(1 for b in bilgiler_listele(conn) if not b["aktif"]),
        "saglik": saglik.saglik_ozeti(conn),
        "sohbet": _egitim_sohbet.get(kid, []),
        **ekstra,
    })


@app.get("/egitim", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def egitim_sayfasi(request: Request, conn=Depends(db)):
    return _egitim_render(request, conn)


@app.post("/egitim/sor", dependencies=[Depends(yonetici)])
def egitim_sor(request: Request, mesaj: str = Form(...), conn=Depends(db)):
    """Öğrenileni sorgula: ajanın beynine gider, hiçbir yere mesaj yazmaz."""
    kid = _kim(request)["id"]
    gecmis = list(_egitim_sohbet.get(kid, []))
    try:
        yanit = _ajan_sor(conn, gecmis, mesaj)
    except Exception as e:
        log.warning("Ajana sor başarısız: %s", e)
        return _egitim_render(request, conn, soru=mesaj, soru_hata=str(e))
    _egitim_sohbet.setdefault(kid, []).append({"yon": "gelen", "mesaj": mesaj})
    _egitim_sohbet[kid].append({"yon": "giden", "mesaj": yanit})
    return _egitim_render(request, conn)


@app.post("/egitim/sohbet/sifirla", dependencies=[Depends(yonetici)])
def egitim_sohbet_sifirla(request: Request, conn=Depends(db)):
    _egitim_sohbet.pop(_kim(request)["id"], None)
    return RedirectResponse("/egitim", status_code=303)


@app.post("/egitim/egit", dependencies=[Depends(yonetici)])
def egitim_egit(request: Request, metin: str = Form(...), conn=Depends(db)):
    try:
        kayitlar, uyarilar = metni_ayristir(metin)
    except Exception as e:  # sağlayıcı/LLM hatası — panele kullanıcı dostu düşer
        log.warning("Eğitim başarısız: %s", e)
        return RedirectResponse(f"/egitim?hata={quote(str(e))}", status_code=303)
    mevcut = {b["baslik"] for b in bilgiler_listele(conn)}  # dedup: aktif + pasif
    eklendi = 0
    for k in kayitlar:
        if k["baslik"] in mevcut:
            continue
        bid = bilgi_ekle(conn, k["baslik"], k["icerik"], k["kategori"], aktif=True)
        mevcut.add(k["baslik"])
        islem_yaz(conn, _kim(request), "eğitimle bilgi ekledi", f"#{bid} {k['baslik']}")
        eklendi += 1
    if eklendi:
        hermes_md_yaz(conn, HERMES_MD)
    qs = f"eklendi={eklendi}"
    if uyarilar:
        qs += "&uyari=" + quote("; ".join(uyarilar))
    return RedirectResponse(f"/egitim?{qs}", status_code=303)


@app.get("/iyilestirme", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def iyilestirme_sayfasi(request: Request, conn=Depends(db)):
    """Ajan hiçbir şeyi otomatik değiştirmez — burası salt-okunur bir öneri
    listesi. Kararı ve yazımı (bilgi tabanı/SOUL.md) hep personel verir."""
    return sablonlar.TemplateResponse(request, "iyilestirme.html", {
        "sayfa": "iyilestirme",
        "kullanici": _kim(request),
        "bosluklar": iyilestirme.kb_bosluklari(conn),
        "tekrarlar": iyilestirme.tekrarlanan_sorular(conn),
        "saglik": saglik.saglik_ozeti(conn),
    })


# ── kayıp ve kurtarma raporu ────────────────────────────────

@app.get("/rapor", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def rapor_sayfasi(request: Request, ay: str = "", conn=Depends(db)):
    """İK-6: ay bazlı kayıp/kurtarma tablosu. Ay 'YYYY-MM' olarak seçilir;
    boş ya da geçersizse içinde bulunulan ay gösterilir."""
    b = date.today()
    y, m = b.year, b.month
    if ay:
        try:
            y, m = (int(x) for x in ay.split("-"))
            kazanc.ay_baslangic(y, m)  # yıl/ay aralığı denetimi
        except ValueError:
            y, m = b.year, b.month

    # Son 12 ay seçim kutusu için — en yeni önce.
    aylar, a = [], b.replace(day=1)
    for _ in range(12):
        aylar.append({"deger": f"{a.year}-{a.month:02d}",
                      "ad": f"{AYLAR_TR[a.month - 1]} {a.year}"})
        a = (a - timedelta(days=1)).replace(day=1)

    return sablonlar.TemplateResponse(request, "kazanc.html", {
        "sayfa": "rapor",
        "kullanici": _kim(request),
        "ozet": kazanc.ay_ozeti(conn, y, m),
        "ay_adi": f"{AYLAR_TR[m - 1]} {y}",
        "aylar": aylar,
        "secili": f"{y}-{m:02d}",
        "tl": _tl,
    })


# ── sistem doktoru ──────────────────────────────────────────
# saglik tespit eder, doktor onarır. Burası hem durum ekranı hem elle tetik:
# personel bir servisi kırılı kırılmaz 'Onar' düğmesiyle yeniden deneyebilir.

@app.get("/doktor", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def doktor_sayfasi(request: Request, conn=Depends(db)):
    return sablonlar.TemplateResponse(request, "doktor.html", {
        "sayfa": "doktor",
        "kullanici": _kim(request),
        "saglik": saglik.saglik_ozeti(conn),
        "gorevler": doktor.gorev_durumu(),
        "gecmis": doktor.gecmis(conn),
    })


@app.post("/doktor/onar", dependencies=[Depends(yonetici)])
def doktor_onar(request: Request, servis: str = Form(...), conn=Depends(db)):
    ok, mesaj = doktor.onar(conn, servis, "manuel")
    islem_yaz(conn, _kim(request), "sistem onardı", f"{servis}: {mesaj}")
    qs = f"servis={quote(servis)}&ok={'1' if ok else '0'}"
    return RedirectResponse(f"/doktor?{qs}", status_code=303)


# ── takvim ──────────────────────────────────────────────────

# Hekim renkleri: listedeki sıraya göre deterministik atanır. Rastgele ya da
# id'ye göre modüler seçim, doktor eklenince tüm renklerin kaymasına yol açardı;
# personel takvimi renkten tanıyor.
DOKTOR_RENKLERI = ["#10b981", "#6366f1", "#f59e0b", "#ec4899", "#06b6d4", "#8b5cf6"]


def hafta_basi(gun: date) -> date:
    """O günün içinde bulunduğu haftanın pazartesisi."""
    return gun - timedelta(days=gun.isoweekday() - 1)


@app.get("/takvim", response_class=HTMLResponse, dependencies=[Depends(personel)])
def takvim_sayfasi(request: Request, hafta: str = "", conn=Depends(db)):
    bas = hafta_basi(date.fromisoformat(hafta) if hafta else date.today())
    bit = bas + timedelta(days=7)

    doktorlar = doktorlar_listele(conn, yalniz_aktif=True)
    renk = {d["id"]: DOKTOR_RENKLERI[i % len(DOKTOR_RENKLERI)]
            for i, d in enumerate(doktorlar)}

    return sablonlar.TemplateResponse(request, "takvim.html", {
        "sayfa": "takvim",
        "kullanici": _kim(request),
        "randevular": randevular_araliginda(conn, bas, bit),
        "doktorlar": doktorlar,
        "renk": renk,
        "gunler": [bas + timedelta(days=i) for i in range(7)],
        "saatler": list(range(9, 19)),
        "bugun": date.today(),
        "hafta_bas": bas,
        "onceki": (bas - timedelta(days=7)).isoformat(),
        "sonraki": bit.isoformat(),
        # Composio anahtarı yokken eşitleme düğmesi pasif kalır; sahte
        # "eşitlendi" göstermek personeli yanıltırdı.
        "takvim_bagli": bool(os.environ.get("COMPOSIO_API_KEY")),
        "saglik": saglik.saglik_ozeti(conn),
    })


# ── yönetici: fiyat ve kampanya ─────────────────────────────

@app.get("/yonetici", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def yonetici_sayfasi(request: Request, hata: str = "", conn=Depends(db)):
    hizmetler = hizmetler_listele(conn)
    gecerli = kampanyalar_listele(conn, yalniz_gecerli=True)
    return sablonlar.TemplateResponse(request, "yonetici.html", {
        "sayfa": "yonetici",
        "kullanici": _kim(request),
        "hizmetler": hizmetler,
        "kampanyalar": kampanyalar_listele(conn),
        # Panelde "ajan bunu şöyle söyleyecek" satırı — fiyatın hastaya nasıl
        # gideceğini kaydetmeden önce görmek, yanlış kampanyayı yakalatır.
        "onizleme": {h["id"]: fiyat_metni(h, gecerli) for h in hizmetler},
        "bugun_tarih": date.today(),
        "hata": hata,
        "saglik": saglik.saglik_ozeti(conn),
    })


@app.post("/hizmet", dependencies=[Depends(yonetici)])
def hizmet_kaydet(request: Request, ad: str = Form(...), fiyat: float = Form(...),
                  conn=Depends(db)):
    try:
        hid = hizmet_ekle(conn, ad, fiyat)
    except HizmetVar as e:
        return RedirectResponse(f"/yonetici?hata={e}", status_code=303)
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "hizmet ekledi", f"#{hid} {ad} {fiyat}")
    return RedirectResponse("/yonetici", status_code=303)


@app.post("/hizmet/fiyatlar", dependencies=[Depends(yonetici)])
async def fiyatlari_kaydet(request: Request, conn=Depends(db)):
    """Fiyat listesinin toplu kaydı — form `fiyat_<id>` alanlarıyla gelir."""
    form = await request.form()
    degisen = []
    for anahtar, deger in form.items():
        if not anahtar.startswith("fiyat_"):
            continue
        try:
            hid, yeni = int(anahtar[6:]), float(deger)
        except ValueError:
            continue
        if fiyat_guncelle(conn, hid, yeni):
            degisen.append(f"#{hid}={yeni:g}")

    if degisen:
        hermes_md_yaz(conn, HERMES_MD)
        islem_yaz(conn, _kim(request), "fiyat güncelledi", ", ".join(degisen))
    return RedirectResponse("/yonetici", status_code=303)


@app.post("/kampanya", dependencies=[Depends(yonetici)])
def kampanya_kaydet(request: Request, ad: str = Form(...), indirim: int = Form(...),
                    hizmet_id: str = Form(""), bitis: str = Form(""), conn=Depends(db)):
    if not 1 <= indirim <= 100:
        return RedirectResponse("/yonetici?hata=İndirim 1-100 arası olmalı", status_code=303)

    kid = kampanya_ekle(
        conn, ad, indirim,
        hizmet_id=int(hizmet_id) if hizmet_id else None,
        bitis=date.fromisoformat(bitis) if bitis else None,
    )
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "kampanya ekledi", f"#{kid} {ad} %{indirim}")
    return RedirectResponse("/yonetici", status_code=303)


@app.post("/kampanya/{kampanya_id}/durum", dependencies=[Depends(yonetici)])
def kampanya_durum(request: Request, kampanya_id: int, aktif: str = Form(""),
                   conn=Depends(db)):
    acik = aktif == "1"
    kampanya_durum_yaz(conn, kampanya_id, acik)
    hermes_md_yaz(conn, HERMES_MD)
    islem_yaz(conn, _kim(request), "kampanya " + ("açtı" if acik else "kapattı"),
              f"#{kampanya_id}")
    return RedirectResponse("/yonetici", status_code=303)


@app.get("/randevular", response_class=HTMLResponse, dependencies=[Depends(personel)])
def randevu_sayfasi(request: Request, gun: str = "", hata: str = "", conn=Depends(db)):
    secilen = date.fromisoformat(gun) if gun else None
    return sablonlar.TemplateResponse(request, "randevular.html", {
        "sayfa": "randevular",
        "kullanici": _kim(request),
        "randevular": randevular_listele(conn, gun=secilen),
        "doktorlar": doktorlar_listele(conn, yalniz_aktif=True),
        "gun": gun,
        "hata": hata,
        "saglik": saglik.saglik_ozeti(conn),
    })


@app.post("/randevular", dependencies=[Depends(personel)])
def randevu_ekle_elle(
    request: Request,
    telefon: str = Form(...), hizmet: str = Form(...),
    baslangic: str = Form(...), bitis: str = Form(...),
    doktor_id: str = Form(""), acil: str = Form(""),
    conn=Depends(db),
):
    kid = kisi_upsert(conn, telefon)
    try:
        rid = randevu_olustur(
            conn, kid, hizmet,
            datetime.fromisoformat(baslangic), datetime.fromisoformat(bitis),
            doktor_id=int(doktor_id) if doktor_id else None,
            acil=bool(acil),
        )
    except (RandevuCakismasi, GecmisTarih, CalismaSaatiDisi, DoktorYok) as e:
        return RedirectResponse(f"/randevular?hata={e}", status_code=303)

    hatirlatma.hatirlatma_planla(conn, rid)
    bildirim.yeni_randevu_bildir(conn, rid)
    islem_yaz(conn, _kim(request), "randevu açtı", f"#{rid} {telefon} {baslangic}")
    return RedirectResponse("/randevular", status_code=303)


@app.post("/randevular/{randevu_id}/iptal", dependencies=[Depends(personel)])
def randevu_iptal_et(request: Request, randevu_id: int, conn=Depends(db)):
    randevu_iptal(conn, randevu_id)
    hatirlatma.hatirlatmalari_iptal_et(conn, randevu_id)
    islem_yaz(conn, _kim(request), "randevu iptal etti", f"#{randevu_id}")
    return RedirectResponse("/randevular", status_code=303)


@app.post("/randevular/{randevu_id}/geldi", dependencies=[Depends(personel)])
def randevu_geldi(request: Request, randevu_id: int, conn=Depends(db)):
    """Hasta geldiğinde personel elle işaretler. Randevu geçerli kalır —
    'geldi' iptal değil, saat hâlâ dolu sayılır."""
    randevu_durum_yaz(conn, randevu_id, "geldi")
    hatirlatma.hatirlatmalari_iptal_et(conn, randevu_id)
    islem_yaz(conn, _kim(request), "randevuyu geldi işaretledi", f"#{randevu_id}")
    return RedirectResponse("/randevular", status_code=303)


@app.post("/randevular/{randevu_id}/gelmedi", dependencies=[Depends(personel)])
def randevu_gelmedi(request: Request, randevu_id: int, conn=Depends(db)):
    """Hasta gelmediğinde personel ELLE işaretler. "Saati geçti → gelmedi"
    otomasyonu bilinçli yok: personel butona basmayı unuttuğunda gelen hastayı
    gelmedi sayar, no-show raporu yalan olur. Slot geçerli kalır — gelmeyen
    hasta o saati işgal etmişti, dolulukta sayılmaya devam eder."""
    randevu_durum_yaz(conn, randevu_id, "gelmedi")
    hatirlatma.hatirlatmalari_iptal_et(conn, randevu_id)
    islem_yaz(conn, _kim(request), "randevuyu gelmedi işaretledi", f"#{randevu_id}")
    return RedirectResponse("/randevular", status_code=303)


@app.get("/hastalar", response_class=HTMLResponse, dependencies=[Depends(personel)])
def hastalar(request: Request, conn=Depends(db)):
    return sablonlar.TemplateResponse(request, "hastalar.html", {
        "sayfa": "hastalar",
        "kullanici": _kim(request),
        "kisiler": kisiler_listele(conn),
        "saglik": saglik.saglik_ozeti(conn),
    })


def _kisi_ya_404(conn, kisi_id: int) -> dict:
    from psycopg.rows import dict_row

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM kisiler WHERE id = %s", (kisi_id,))
        kisi = cur.fetchone()
    if not kisi:
        raise HTTPException(404, "Hasta bulunamadı")
    return kisi


@app.get("/hastalar/{kisi_id}", response_class=HTMLResponse, dependencies=[Depends(personel)])
def hasta_detay(request: Request, kisi_id: int, conn=Depends(db)):
    return _hasta_sayfasi(request, kisi_id, conn)


def _hasta_sayfasi(request: Request, kisi_id: int, conn, **ek):
    kisi = _kisi_ya_404(conn, kisi_id)

    return sablonlar.TemplateResponse(request, "hasta.html", {
        "sayfa": "hastalar",
        "kullanici": _kim(request),
        "kisi": kisi,
        "gorusmeler": gorusme_gecmisi(conn, kisi_id, limit=200, sistem_dahil=True),
        "saglik": saglik.saglik_ozeti(conn),
        **ek,
    })


@app.post("/hastalar/{kisi_id}/ozet", response_class=HTMLResponse, dependencies=[Depends(personel)])
def hasta_ozet_taslagi(request: Request, kisi_id: int, conn=Depends(db)):
    """Özet taslağını not kutusuna doldurur; kaydetmek personelin "Notu kaydet"idir."""
    _kisi_ya_404(conn, kisi_id)
    taslak = None if hafif.aylik_tavan_doldu(conn) else hafif.ozet_taslagi(
        gorusme_gecmisi(conn, kisi_id, limit=200))
    return _hasta_sayfasi(request, kisi_id, conn, taslak=taslak, ozet_istendi=True)


@app.post("/hastalar/{kisi_id}/not", dependencies=[Depends(personel)])
def hasta_notu(request: Request, kisi_id: int, personel_notu: str = Form(""), conn=Depends(db)):
    personel_notu_yaz(conn, kisi_id, personel_notu)
    islem_yaz(conn, _kim(request), "hasta notu yazdı", f"hasta #{kisi_id}")
    return RedirectResponse(f"/hastalar/{kisi_id}", status_code=303)


@app.post("/hastalar/{kisi_id}/sil", dependencies=[Depends(yonetici)])
def hasta_sil(request: Request, kisi_id: int, conn=Depends(db)):
    """Hastayı tüm kayıtlarıyla siler (KVKK silme talebi). Yalnız yönetici;
    personel satırı görür, butonu görmez."""
    ad = kisi_sil(conn, kisi_id)
    if ad is not None:
        islem_yaz(conn, _kim(request), "hasta sildi", ad)
    return RedirectResponse("/hastalar", status_code=303)


# ── insan devri — panel tarafı (PRD 4.4, 4.5) ───────────────

@app.post("/hastalar/{kisi_id}/mesaj", dependencies=[Depends(personel)])
def hasta_mesaj(request: Request, kisi_id: int, metin: str = Form(...), conn=Depends(db)):
    """Panelden hastaya yazma. Önce kaydet sonra gönder (`_mesaji_isle`'deki
    sıra): WhatsApp'a ulaşılamasa da personel ne yazdığını görür.

    Gönderim K1 sayacını da tazeler — personel yazdıysa asistan 2 saat daha
    susar. Personel yazınca devir zaten açık sayılır.
    """
    kisi = _kisi_ya_404(conn, kisi_id)
    metin = metin.strip()
    if not metin:
        return RedirectResponse(f"/hastalar/{kisi_id}", status_code=303)

    gorusme_ekle(conn, kisi_id, "giden", metin)
    try:
        devri.gonder(devri.son_kanal(conn, kisi_id), kisi["telefon"], metin)
    except Exception as e:
        log.warning("Personel mesajı gitmedi (%s): %s", kisi["telefon"], e)
    devir_yaz(conn, kisi_id, datetime.now())

    islem_yaz(conn, _kim(request), "hastaya mesaj yazdı", f"hasta #{kisi_id}")
    return RedirectResponse(f"/hastalar/{kisi_id}", status_code=303)


@app.post("/hastalar/{kisi_id}/devri-baslat", dependencies=[Depends(personel)])
def hasta_devri_baslat(request: Request, kisi_id: int, conn=Depends(db)):
    """Personel kendi başına devralır — hasta istemese de araya girebilmeli."""
    _kisi_ya_404(conn, kisi_id)
    devir_yaz(conn, kisi_id, datetime.now(), devri.NEDEN_PANEL)
    gorusme_ekle(conn, kisi_id, "sistem", f"devir açıldı: {devri.NEDEN_PANEL}")
    islem_yaz(conn, _kim(request), "insan devrini başlattı", f"hasta #{kisi_id}")
    return RedirectResponse(f"/hastalar/{kisi_id}", status_code=303)


@app.post("/hastalar/{kisi_id}/devri-bitir", dependencies=[Depends(personel)])
def hasta_devri_bitir(request: Request, kisi_id: int, conn=Depends(db)):
    _kisi_ya_404(conn, kisi_id)
    devir_yaz(conn, kisi_id, None)
    islem_yaz(conn, _kim(request), "insan devrini bitirdi", f"hasta #{kisi_id}")
    return RedirectResponse(f"/hastalar/{kisi_id}", status_code=303)



# ── doktorlar (yalnız yönetici tanımlar) ────────────────────

@app.get("/doktorlar", response_class=HTMLResponse, dependencies=[Depends(personel)])
def doktor_sayfasi(request: Request, hata: str = "", conn=Depends(db)):
    return sablonlar.TemplateResponse(request, "doktorlar.html", {
        "sayfa": "doktorlar",
        "kullanici": _kim(request),
        "doktorlar": doktorlar_listele(conn),
        "yuk": doktor_bazli_doluluk(conn),
        "hata": hata,
        "saglik": saglik.saglik_ozeti(conn),
    })


@app.post("/doktorlar", dependencies=[Depends(yonetici)])
def doktor_kaydet(request: Request, ad: str = Form(...), uzmanlik: str = Form(""),
                  notlar: str = Form(""), telefon: str = Form(""),
                  eposta: str = Form(""), conn=Depends(db)):
    did = doktor_ekle(conn, ad.strip(), uzmanlik.strip() or None, notlar.strip() or None,
                      telefon.strip() or None, eposta.strip() or None)
    islem_yaz(conn, _kim(request), "doktor ekledi", f"#{did} {ad}")
    return RedirectResponse("/doktorlar", status_code=303)


@app.post("/doktorlar/{doktor_id}/durum", dependencies=[Depends(yonetici)])
def doktor_durum(request: Request, doktor_id: int, aktif: str = Form(""), conn=Depends(db)):
    yeni = bool(aktif)
    doktor_durum_yaz(conn, doktor_id, yeni)
    islem_yaz(conn, _kim(request), "doktor " + ("aktifleştirdi" if yeni else "pasifleştirdi"),
              f"#{doktor_id}")
    return RedirectResponse("/doktorlar", status_code=303)


@app.post("/doktorlar/{doktor_id}/eposta", dependencies=[Depends(yonetici)])
def doktor_eposta(request: Request, doktor_id: int, eposta: str = Form(""),
                  conn=Depends(db)):
    doktor_eposta_guncelle(conn, doktor_id, eposta.strip() or None)
    islem_yaz(conn, _kim(request), "doktor e-postası güncelledi", f"#{doktor_id}")
    return RedirectResponse("/doktorlar", status_code=303)


# ── kullanıcılar (yalnız yönetici) ──────────────────────────

@app.get("/kullanicilar", response_class=HTMLResponse, dependencies=[Depends(yonetici)])
def kullanici_sayfasi(request: Request, hata: str = "", conn=Depends(db)):
    return sablonlar.TemplateResponse(request, "kullanicilar.html", {
        "sayfa": "kullanicilar",
        "kullanici": _kim(request),
        "kullanicilar": kullanicilar_listele(conn),
        "kayitlar": islem_kayitlari(conn, limit=60),
        "hata": hata,
        "saglik": saglik.saglik_ozeti(conn),
    })


@app.post("/kullanicilar", dependencies=[Depends(yonetici)])
def kullanici_kaydet(request: Request, kullanici_adi: str = Form(...),
                     parola: str = Form(...), rol: str = Form("personel"),
                     ad: str = Form(""), telefon: str = Form(""),
                     conn=Depends(db)):
    try:
        kid = kullanici_ekle(conn, kullanici_adi, parola, rol, ad.strip() or None,
                             telefon.strip() or None)
    except (ParolaZayif, KullaniciVar) as e:
        return RedirectResponse(f"/kullanicilar?hata={e}", status_code=303)

    islem_yaz(conn, _kim(request), "kullanıcı açtı", f"#{kid} {kullanici_adi} ({rol})")
    return RedirectResponse("/kullanicilar", status_code=303)


@app.post("/kullanicilar/{kullanici_id}/telefon", dependencies=[Depends(yonetici)])
def kullanici_telefon(request: Request, kullanici_id: int, telefon: str = Form(""),
                      conn=Depends(db)):
    kullanici_telefon_yaz(conn, kullanici_id, telefon)
    islem_yaz(conn, _kim(request), "bildirim numarası güncelledi",
              f"kullanıcı #{kullanici_id}")
    return RedirectResponse("/kullanicilar", status_code=303)


@app.post("/kullanicilar/{kullanici_id}/parola", dependencies=[Depends(yonetici)])
def kullanici_parola(request: Request, kullanici_id: int, parola: str = Form(...),
                     conn=Depends(db)):
    try:
        parola_degistir(conn, kullanici_id, parola)
    except ParolaZayif as e:
        return RedirectResponse(f"/kullanicilar?hata={e}", status_code=303)

    islem_yaz(conn, _kim(request), "parola değiştirdi", f"kullanıcı #{kullanici_id}")
    return RedirectResponse("/kullanicilar", status_code=303)


@app.post("/kullanicilar/{kullanici_id}/durum", dependencies=[Depends(yonetici)])
def kullanici_durum(request: Request, kullanici_id: int, aktif: str = Form(""),
                    conn=Depends(db)):
    yeni = bool(aktif)
    try:
        kullanici_durum_yaz(conn, kullanici_id, yeni)
    except ValueError as e:
        return RedirectResponse(f"/kullanicilar?hata={e}", status_code=303)

    islem_yaz(conn, _kim(request), "kullanıcı " + ("aktifleştirdi" if yeni else "pasifleştirdi"),
              f"#{kullanici_id}")
    return RedirectResponse("/kullanicilar", status_code=303)


# ── ajanın kullandığı iç API ────────────────────────────────

@app.get("/api/doktorlar", dependencies=[Depends(ic_anahtar)])
def doktorlar_api(telefon: str = "", conn=Depends(db)):
    """Aktif doktorlar. `telefon` verilirse hastanın daha önce gittiği doktor da döner."""
    cevap = {
        "doktorlar": [
            {"id": d["id"], "ad": d["ad"], "uzmanlik": d["uzmanlik"]}
            for d in doktorlar_listele(conn, yalniz_aktif=True)
        ],
        "onceki_doktor": None,
        "ilk_ziyaret": True,
    }

    if telefon:
        k = kisi_bul(conn, telefon)
        if k:
            onceki = hastanin_doktoru(conn, k["id"])
            cevap["ilk_ziyaret"] = onceki is None
            if onceki and onceki["aktif"]:
                cevap["onceki_doktor"] = {"id": onceki["id"], "ad": onceki["ad"]}

    return cevap


@app.get("/api/uygunluk", dependencies=[Depends(ic_anahtar)])
def uygunluk(gun: str, doktor_id: int | None = None, conn=Depends(db)):
    gunler, ac, kapa = _calisma_penceresi()
    g = date.fromisoformat(gun)
    if g.isoweekday() not in gunler:
        return {"gun": gun, "acik": False, "dolu": []}

    return {
        "gun": gun,
        "acik": True,
        "acilis": ac.strftime("%H:%M"),
        "kapanis": kapa.strftime("%H:%M"),
        "doktor_id": doktor_id,
        "dolu": [
            {
                "baslangic": d["baslangic"].strftime("%H:%M"),
                "bitis": d["bitis"].strftime("%H:%M"),
                "doktor": d.get("doktor_ad"),
            }
            for d in dolu_araliklar(conn, g, doktor_id)
        ],
    }


@app.get("/api/en-erken", dependencies=[Depends(ic_anahtar)])
def en_erken(sure_dk: int = 30, doktor_id: int | None = None, conn=Depends(db)):
    """Acil vaka için en erken müsait slot ve o slotta en boş doktor."""
    slot = en_erken_uygun(conn, sure_dk, doktor_id=doktor_id)
    if not slot:
        return {"bulundu": False}

    return {
        "bulundu": True,
        "baslangic": slot["baslangic"].isoformat(),
        "bitis": slot["bitis"].isoformat(),
        "doktor_id": slot.get("doktor_id"),
        "doktor_ad": slot.get("doktor_ad"),
    }


@app.post("/api/randevu", dependencies=[Depends(ic_anahtar)])
def randevu_api(govde: dict, conn=Depends(db)):
    try:
        kid = kisi_upsert(conn, govde["telefon"], govde.get("ad"))
        bas = datetime.fromisoformat(govde["baslangic"])
        bit = datetime.fromisoformat(govde["bitis"])
        doktor_id = govde.get("doktor_id")
        otomatik = False

        # Doktor belirtilmediyse o aralıkta en boş hekime dağıt. Klinikte hiç
        # doktor tanımlı değilse doktor_id NULL kalır ve sistem tek hekimli çalışır.
        if doktor_id is None and doktorlar_listele(conn, yalniz_aktif=True):
            secilen = en_bos_doktor(conn, bas, bit)
            if not secilen:
                raise RandevuCakismasi(f"{bas:%d.%m.%Y %H:%M} saatinde müsait doktor yok")
            doktor_id, otomatik = secilen["id"], True

        rid = randevu_olustur(
            conn, kid, govde["hizmet"], bas, bit, govde.get("notlar"),
            doktor_id=doktor_id, acil=bool(govde.get("acil")), kaynak="ajan",
        )
    except RandevuCakismasi as e:
        raise HTTPException(409, f"O saat dolu: {e}")
    except (GecmisTarih, CalismaSaatiDisi) as e:
        raise HTTPException(422, str(e))
    except DoktorYok as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise HTTPException(400, f"Eksik alan: {e}")

    hatirlatma.hatirlatma_planla(conn, rid)
    bildirim.yeni_randevu_bildir(conn, rid)

    doktor = kullanilan = None
    if doktor_id:
        kullanilan = next((d for d in doktorlar_listele(conn) if d["id"] == doktor_id), None)
        doktor = kullanilan["ad"] if kullanilan else None

    return {"randevu_id": rid, "durum": "bekliyor",
            "doktor_id": doktor_id, "doktor_ad": doktor, "doktor_otomatik_secildi": otomatik}


@app.get("/api/hasta-randevulari", dependencies=[Depends(ic_anahtar)])
def hasta_randevulari(telefon: str, conn=Depends(db)):
    """Hastanın gelecek randevuları — hatırlatmaya 'iptal' cevabı geldiğinde gerekir."""
    k = kisi_bul(conn, telefon)
    if not k:
        return {"randevular": []}

    from psycopg.rows import dict_row

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT r.id, r.hizmet, r.baslangic, r.bitis, r.durum, d.ad AS doktor_ad
              FROM randevular r LEFT JOIN doktorlar d ON d.id = r.doktor_id
             WHERE r.kisi_id = %s AND r.durum <> 'iptal' AND r.baslangic > now()
             ORDER BY r.baslangic
            """,
            (k["id"],),
        )
        satirlar = cur.fetchall()

    return {"randevular": [
        {
            "randevu_id": r["id"],
            "hizmet": r["hizmet"],
            "baslangic": r["baslangic"].isoformat(),
            "doktor_ad": r["doktor_ad"],
            "durum": r["durum"],
        }
        for r in satirlar
    ]}


@app.post("/api/randevu/{randevu_id}/iptal", dependencies=[Depends(ic_anahtar)])
def randevu_iptal_api(randevu_id: int, govde: dict | None = None, conn=Depends(db)):
    """Hasta WhatsApp'tan iptal ettiğinde ajan burayı çağırır.

    Telefon zorunlu: ajan yalnızca konuştuğu hastanın randevusunu iptal edebilsin,
    rastgele bir numarayla başkasının randevusunu düşüremesin.
    """
    telefon = (govde or {}).get("telefon")
    if not telefon:
        raise HTTPException(400, "telefon alanı zorunlu")

    k = kisi_bul(conn, telefon)
    if not k:
        raise HTTPException(404, "Hasta bulunamadı")

    with conn.cursor() as cur:
        cur.execute(
            "SELECT kisi_id, durum FROM randevular WHERE id = %s", (randevu_id,)
        )
        r = cur.fetchone()

    if not r:
        raise HTTPException(404, "Randevu bulunamadı")
    if r[0] != k["id"]:
        raise HTTPException(403, "Bu randevu başka bir hastaya ait")
    if r[1] == "iptal":
        return {"randevu_id": randevu_id, "durum": "iptal", "zaten_iptal": True}

    randevu_iptal(conn, randevu_id)
    hatirlatma.hatirlatmalari_iptal_et(conn, randevu_id)
    return {"randevu_id": randevu_id, "durum": "iptal"}


@app.post("/api/randevu/{randevu_id}/onayla", dependencies=[Depends(ic_anahtar)])
def randevu_onayla_api(randevu_id: int, govde: dict | None = None, conn=Depends(db)):
    """Hasta hatırlatmaya 'evet' dediğinde randevu 'onayli' olur."""
    telefon = (govde or {}).get("telefon")
    if not telefon:
        raise HTTPException(400, "telefon alanı zorunlu")

    k = kisi_bul(conn, telefon)
    with conn.cursor() as cur:
        cur.execute("SELECT kisi_id FROM randevular WHERE id = %s", (randevu_id,))
        r = cur.fetchone()

    if not k or not r:
        raise HTTPException(404, "Randevu bulunamadı")
    if r[0] != k["id"]:
        raise HTTPException(403, "Bu randevu başka bir hastaya ait")

    randevu_durum_yaz(conn, randevu_id, "onayli")
    return {"randevu_id": randevu_id, "durum": "onayli"}


# ── WhatsApp webhook ────────────────────────────────────────

@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request, arka_plan: BackgroundTasks):
    ham = await request.body()
    gizli = os.environ.get("WEBHOOK_SECRET", "")

    if not openwa.imza_dogrula(ham, request.headers.get("X-OpenWA-Signature"), gizli):
        raise HTTPException(401, "Geçersiz imza")

    olay = await request.json()
    # "message.received" yalnız gelen mesajları verir; "message" gidenleri de
    # (fromMe) verir — personel WhatsApp Desktop'tan cevap yazabilsin diye
    # webhook artık "message" kayıtlı, eski ad da kabul edilir.
    if olay.get("event") not in ("message", "message.received"):
        return {"durum": "yoksayildi"}

    veri = olay.get("data", {})
    # Grup mesajlarına ajan cevap vermez — klinik grubuna düşen sohbet hastaya gitmez
    if veri.get("isGroup"):
        return {"durum": "grup_yoksayildi"}

    mesaj = (veri.get("body") or "").strip()
    if not mesaj:
        return {"durum": "bos"}

    # Bağlı cihazdan (masaüstü/telefon) manuel gönderilen personel cevabı:
    # giden kaydı düşer, devri açıksa K1 sayacı tazelenir — personel panel'e
    # girip "Devri bitir"e basmak zorunda değil.
    if veri.get("fromMe"):
        arka_plan.add_task(
            _giden_mesaji_isle,
            openwa.telefon_ayikla(veri.get("to", "")),
            mesaj,
            veri.get("id"),
        )
        return {"durum": "giden"}

    arka_plan.add_task(
        _mesaji_isle,
        openwa.telefon_ayikla(veri.get("from", "")),
        mesaj,
        veri.get("id"),
        (veri.get("contact") or {}).get("name"),
    )
    return {"durum": "alindi"}


# ── Unipile webhook (Instagram DM) ───────────────────────────

@app.post("/webhook/unipile")
async def unipile_webhook(request: Request, arka_plan: BackgroundTasks):
    """Unipile `message_received` olayları. Bu uç da internete açık; kimlik
    Unipile'ın webhook kaydına eklettiğimiz başlık gizlisinden (POST
    /api/v1/webhooks `headers` alanı) gelir — imza mekanizması yok.
    """
    gizli = os.environ.get("UNIPILE_WEBHOOK_ANAHTAR", "")
    if gizli and request.headers.get("X-Unipile-Anahtar") != gizli:
        raise HTTPException(401, "Geçersiz anahtar")

    m = await asyncio.to_thread(unipile.olay_ayikla, await request.json(),
                                getir=unipile.mesaj_getir)
    if m is None:
        return {"durum": "yoksayildi"}
    arka_plan.add_task(_unipile_mesaji_isle, m)
    return {"durum": "alindi"}


def _unipile_mesaji_isle(m: dict) -> None:
    """Unipile webhook'unun arka plan işi. Kayıt → ajan → gönderim instagram.py'de."""
    conn = baglan()
    try:
        instagram.cevapla(conn, m, unipile.mesaj_gonder)
    except Exception as e:
        log.exception("Unipile mesajı işlenemedi (%s): %s", m.get("igsid"), e)
    finally:
        conn.close()


def _devri_baslat(conn, kisi: dict, neden: str = devri.NEDEN_HASTA) -> None:
    """Devri açar, hastaya aktarım mesajı yollar, personele haber verir.

    Görünürlük: panelde rozet + sayaç, personel WhatsApp'ına bildirim
    (numaralar DB'den: kullanicilar.telefon — numarası girili aktif
    personel yoksa bildirim atlanır). 'sistem' satırı haftalık raporun
    devir sayımı için.
    """
    simdi = datetime.now()
    devir_yaz(conn, kisi["id"], simdi, neden)
    gorusme_ekle(conn, kisi["id"], "sistem", f"devir açıldı: {neden}")

    metin = devri.aktarim_mesaji(simdi)   # K2: mesai dışındaysa dönüş saati eklenir
    gorusme_ekle(conn, kisi["id"], "giden", metin)
    try:
        devri.gonder("whatsapp", kisi["telefon"], metin)
    except Exception as e:
        log.warning("Devir aktarım mesajı gitmedi (%s): %s", kisi["telefon"], e)

    try:
        devri.personel_bildir(conn, kisi, neden)
    except Exception as e:
        log.warning("Personel bildirimi gönderilemedi: %s", e)


# Hasta art arda yazınca ("merhaba" / "randevu istiyorum" / "yarın olur mu")
# tek cevap gider: son mesajdan sonra bu kadar beklenir, arada yenisi gelirse
# cevabı o mesajın işi verir (idea: Pulso debounce). 0 = beklemeden cevapla.
def _bekleme_sn() -> float:
    return float(os.environ.get("MESAJ_BEKLEME_SN", "8"))


# Bir kişinin cevapları sırayla üretilir: ajan cevap yazarken gelen mesaj,
# önceki partiyi ikinci kez cevaplamasın.
# shortcut: tek süreç varsayımı (bkz. AYAR_ENV notu); birden çok worker'da
# kilit DB'ye (pg_advisory_lock) taşınmalı. Sözlük kişi sayısı kadar büyür.
_kisi_kilitleri: dict[int, threading.Lock] = {}
_kilit_kilidi = threading.Lock()


def _kisi_kilidi(kisi_id: int) -> threading.Lock:
    with _kilit_kilidi:
        return _kisi_kilitleri.setdefault(kisi_id, threading.Lock())


# Kişi başına cevaplanmış son 'gelen' id'si (kilit altında okunur/yazılır).
# Satır sırasına bakmak yetmez: ajan A'yı cevaplarken B gelirse A'nın cevabı
# B'den SONRA yazılır ve "sondaki gelenler" boş çıkar.
# shortcut: süreç belleğinde; restart sonrası ilk mesajda DB'den tahmin
# edilir (_cevaplanmis_tahmin) — o anda havada olan cevap varsa şaşabilir.
_cevaplanan: dict[int, int] = {}
# Başka yoldan cevaplanmış 'gelen' id'leri (mesai dışı devir isteği): sonraki
# partiye girip ikinci kez cevaplanmasın. shortcut: süreç ömrü boyunca büyür
# (int başına birkaç bayt); dert olursa 2 dakikadan eskileri at.
_atlanan: set[int] = set()


def _cevaplandi_isaretle(kisi_id: int, gelen_id: int) -> None:
    """İşaretçiyi yalnız ileri götürür; kilit dışından da çağrılabilir."""
    with _kilit_kilidi:
        _cevaplanan[kisi_id] = max(_cevaplanan.get(kisi_id, 0), gelen_id)


def _cevaplanmis_tahmin(conn, kisi_id: int) -> int:
    """Ardından bir 'giden' gelmiş son 'gelen' id'si (yoksa 0)."""
    with conn.cursor() as cur:
        cur.execute(
            """SELECT coalesce(max(id), 0) FROM gorusmeler
               WHERE kisi_id = %s AND yon = 'gelen' AND id < (
                   SELECT coalesce(max(id), 0) FROM gorusmeler WHERE kisi_id = %s AND yon = 'giden')""",
            (kisi_id, kisi_id),
        )
        return cur.fetchone()[0]


def _cevapsiz_parti(gecmis: list[dict], cevaplanan: int,
                    atla: set[int] | frozenset = frozenset()) -> tuple[list[dict], str]:
    """Geçmişi (önceki konuşma, cevaplanacak mesajlar) diye ayırır.

    Parti = `cevaplanan`'dan sonraki 'gelen' satırları, en yeni gelenden en
    fazla 2 dakika önceye kadar. Daha eskiler (ör. devri sırasında cevapsız
    kalanlar) bağlamda kalır.
    `atla`: başka yoldan cevaplanmış satırlar (mesai dışı devir isteği).
    """
    gelenler = [g for g in gecmis if g["yon"] == "gelen"]
    if not gelenler:
        return gecmis, ""
    en_yeni = gelenler[-1]["olusturma"]
    parti = [g for g in gelenler
             if g["id"] > cevaplanan and g["id"] not in atla
             and en_yeni - g["olusturma"] <= timedelta(minutes=2)]
    return [g for g in gecmis if g not in parti], "\n".join(g["mesaj"] for g in parti)


def _son_gelen_id(conn, kisi_id: int) -> int | None:
    with conn.cursor() as cur:
        cur.execute("SELECT max(id) FROM gorusmeler WHERE kisi_id = %s AND yon = 'gelen'", (kisi_id,))
        return cur.fetchone()[0]


_tavan_uyarisi_ay: str | None = None


def _tavan_uyarisi() -> None:
    """Aylık AI tavanı dolunca vendor'a (Telegram) ayda bir uyarı."""
    global _tavan_uyarisi_ay
    ay = datetime.now().strftime("%Y-%m")
    if _tavan_uyarisi_ay == ay:
        return
    _tavan_uyarisi_ay = ay
    saglik.uyari_telegram_gonder(
        "Aylık AI tavanı doldu (AYLIK_AI_TAVAN_USD). WhatsApp'ta model çağrılmıyor; "
        "hastalara bekleme mesajı gidiyor. Tavanı yükselt ya da ay başını bekle."
    )


def _mesaji_isle(telefon: str, mesaj: str, wa_id: str | None, ad: str | None) -> None:
    """Webhook'un arka plan işi. Kayıt → bekle → ajan → gönderim."""
    conn = baglan()
    kilit = None
    try:
        kid = kisi_upsert(conn, telefon, ad)

        if (gelen_id := gorusme_ekle(conn, kid, "gelen", mesaj, wa_message_id=wa_id)) is None:
            log.info("Tekrar teslimat yoksayıldı: %s", wa_id)
            return
        if kid not in _cevaplanan:      # restart sonrası ilk mesaj; cevap yazılmadan ÖNCE bak
            _cevaplanan.setdefault(kid, _cevaplanmis_tahmin(conn, kid))

        # İnsan devri (PRD 16-08-2026): mesaj HER durumda kaydedilir; devri
        # açıkken ajan çağrılmaz, cevap yok — konuşmayı personel devralır.
        kisi = kisi_bul(conn, telefon)
        if kisi["insan_devri_at"]:
            _cevaplandi_isaretle(kid, gelen_id)   # personel cevaplar; ajan sonra yeniden cevaplamasın
            return
        if kural.devir_istedi_mi(mesaj):
            if devri.mesai_ici(datetime.now()):
                _devri_baslat(conn, kisi)
                _cevaplandi_isaretle(kid, gelen_id)
                return
            # Mesai dışı: personel yok, devri AÇILMAZ (gece bildirimi de
            # gitmez). Dönüş saati mesajı gider, ajan FAQ'ya devam eder;
            # mesai içinde tekrar isterse devir normal açılır. Bu mesaj
            # cevaplandı sayılır ama iş sürer: hemen öncesinde yazılmış ve
            # bu mesaj yüzünden susmuş bir mesaj varsa onu bu iş cevaplar.
            metin = devri.aktarim_mesaji(datetime.now())
            gorusme_ekle(conn, kid, "giden", metin)
            try:
                devri.gonder("whatsapp", telefon, metin)
            except Exception as e:
                log.warning("Mesai dışı aktarım mesajı gitmedi (%s): %s", telefon, e)
            _atlanan.add(gelen_id)

        conn.rollback()                 # beklerken açık işlem (idle in transaction) kalmasın
        time.sleep(_bekleme_sn())
        kilit = _kisi_kilidi(kid)
        kilit.acquire()
        if _son_gelen_id(conn, kid) != gelen_id:
            return                      # daha yeni mesaj geldi, partiyi o cevaplar
        kisi = kisi_bul(conn, telefon)  # bekleme sonrası taze: devir + personel notu
        if kisi["insan_devri_at"]:
            _cevaplandi_isaretle(kid, gelen_id)
            return                      # beklerken personel devraldı

        # 'sistem' satırları gorusme_gecmisi'nde filtrelenir (İK-3); cevapsız
        # parti prompt'a yeni mesaj olarak ayrıca girdiğinden geçmişten ayrılır
        gecmis, mesaj = _cevapsiz_parti(gorusme_gecmisi(conn, kid, limit=10),
                                        _cevaplanan[kid], _atlanan)
        _cevaplandi_isaretle(kid, gelen_id)
        if not mesaj:
            return                      # tek mesaj mesai dışı devir isteğiydi, cevabı gitti

        # Kural (LLM'siz) → hatırlatma kısayolu (LLM'siz) → hafif yol (araçsız
        # LLM) → tam ajan (araçlı LLM). Sıralama en ucuzdan en pahalıya:
        # "100 mesajın 100'ü araçlı tura" olmasın. Hafif yolun kendi kapıları
        # (randevu sinyali, geçmişte randevu) şüphede tam ajana düşürür.
        maliyet = None
        if (yanit := kural.cevap_dene(conn, mesaj)) is not None:
            kullanim = None
        # Çok satırlı partide kısayol tek kelimeyle eşleşmez, tam ajana gider —
        # bilinçli: "evet" + "saati değiştirebilir miyiz?" onaylanıp soru yutulmasın.
        elif (yanit := kural.hatirlatma_cevabi_dene(telefon, mesaj)) is not None:
            kullanim = None
        elif hafif.aylik_tavan_doldu(conn):
            log.warning("Aylık AI tavanı dolu, model çağrılmadı (%s)", telefon)
            _tavan_uyarisi()
            yanit, kullanim = HATA_MESAJI, None
        elif (dene := hafif.cevap_dene(
                gecmis, mesaj, personel_notu=kisi["personel_notu"])) is not None:
            yanit, maliyet, kullanim = dene
        else:
            try:
                yanit, kullanim = ajan.cevap_uret(gecmis, mesaj, telefon=telefon, ad=ad,
                                                  personel_notu=kisi["personel_notu"])
            except ajan.CevapUretilemedi as e:
                log.error("Ajan cevap üretemedi (%s): %s", telefon, e)
                yanit, kullanim = HATA_MESAJI, None

        yanit, konum_istendi = ajan.konum_ayikla(yanit)

        # Önce kaydet, sonra gönder: WhatsApp'a ulaşılamazsa bile personel
        # panelde ajanın ne dediğini görebilmeli. wa id sonradan yazılır ki
        # "message" webhook'unun giden kopyası ikinci satır açmasın.
        satir = gorusme_ekle(
            conn, kid, "giden", yanit,
            maliyet_usd=maliyet,
            giris_token=(kullanim or {}).get("prompt_tokens"),
            cikis_token=(kullanim or {}).get("completion_tokens"),
        )
        wamid = openwa.mesaj_gonder(telefon, yanit)
        if satir and wamid:
            gorusme_wa_id_yaz(conn, satir, wamid)

        # Konum iğnesi metinden SONRA gider: hasta önce adresi okur, sonra
        # haritayı görür. Konum tanımlı değilse sessizce atlanır — adres zaten
        # cevabın içinde yazılı.
        if konum_istendi and (koordinat := ajan.klinik_konumu()):
            try:
                openwa.konum_gonder(telefon, *koordinat)
            except Exception as e:
                log.warning("Konum gönderilemedi (%s): %s", telefon, e)
    except Exception as e:
        log.exception("Mesaj işlenemedi (%s): %s", telefon, e)
    finally:
        if kilit:
            kilit.release()
        conn.close()


def _giden_mesaji_isle(telefon: str, mesaj: str, wa_id: str | None) -> None:
    """Bağlı cihazdan (WhatsApp Desktop/telefon) manuel gönderilen cevap.

    Personelin tembel akışı: bildirim WhatsApp'a düşer, cevabı masaüstünden
    yazar, panel'e hiç girmez. Burada giden kaydı düşer ve devri açıksa K1
    sayacı tazelenir — ajan susmaya devam eder, personel sessiz kalırsa 2
    saat sonunda geri döner. Yalnız bilinen hastaya kaydedilir; personel
    bilinmeyen numaraya yazarsa hasta kaydı açılmaz.
    """
    conn = baglan()
    try:
        kisi = kisi_bul(conn, telefon)
        if kisi is None:
            return
        # Ajanın kendi gönderiminin webhook kopyası da buraya düşer; tekil
        # wa_message_id indeksi ikinci satırı engeller (id _mesaji_isle'de
        # sonradan yazılır).
        if gorusme_ekle(conn, kisi["id"], "giden", mesaj, wa_message_id=wa_id) is None:
            return
        if kisi["insan_devri_at"]:
            devir_yaz(conn, kisi["id"], datetime.now(), None)
    except Exception as e:
        log.exception("Giden mesaj işlenemedi (%s): %s", telefon, e)
    finally:
        conn.close()
