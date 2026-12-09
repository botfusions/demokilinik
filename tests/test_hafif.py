"""Hermes'siz cevap yolunun kapıları.

Buradaki testlerin çoğu "Hermes'e devredilmeli" diyor. Sebep asimetri:
bilgi sorusu Hermes'e giderse yalnız pahalıya mal olur, cevap doğrudur.
Randevu isteği hafif yola düşerse ajan randevu açamaz ve hastayı çevirir.
Şüphe varsa pahalı ve doğru olanı seçiyoruz.
"""

import pytest

from app import hafif


def gecmis(*mesajlar) -> list[dict]:
    return [{"yon": "gelen", "mesaj": m} for m in mesajlar]


# ── Kapı 1: mesajdaki randevu sinyali ────────────────────────────

@pytest.mark.parametrize("mesaj", [
    "Randevu almak istiyorum",
    "randevumu iptal edin",
    "İptal etmek istiyorum",          # büyük İ — Python lower() burada tuzaklı
    "Yarına erteleyebilir miyiz?",
    "Müsait misiniz?",
    "Dişim çok ağrıyor",
    "Acil gelmem lazım",
    "Dolgum düştü",
    "Onaylıyorum",
])
def test_randevu_isteyen_mesaj_hermese_devredilir(mesaj, monkeypatch):
    monkeypatch.setattr(hafif.httpx, "post", _patlat)
    assert hafif.cevap_dene([], mesaj) is None


def test_buyuk_i_harfi_sinyali_kacirmaz():
    """'İptal'.lower() → 'i̇ptal' (birleşik noktalı i). Düz `in` araması
    kaçırırdı ve iptal isteği hafif yola düşerdi."""
    assert hafif._randevu_sinyali("İPTAL ETMEK İSTİYORUM")
    assert hafif._randevu_sinyali("Iptal")


# ── Kapı 2: konuşma bağlamı ──────────────────────────────────────

def test_randevu_konusmasinin_ortasi_hermeste_kalir(monkeypatch):
    """'14:00 olsun' tek başına sinyal taşımıyor, bağlam taşıyor."""
    monkeypatch.setattr(hafif.httpx, "post", _patlat)
    assert hafif.cevap_dene(gecmis("Randevu almak istiyorum"), "14:00 olsun") is None


def test_calisma_saati_sorusu_hafif_yola_duser(monkeypatch):
    """'saat' bilerek sinyal listesinde değil — kaçırmak istemediğimiz
    soruların çoğu bu kelimeyi içeriyor."""
    _sahte_api(monkeypatch, "Hafta içi ve cumartesi 09:00-18:00 açığız.")
    sonuc = hafif.cevap_dene([], "Çalışma saatleriniz nedir?")
    assert sonuc is not None and "09:00" in sonuc[0]


# ── Kapı 3: modelin kendi devretme işareti ───────────────────────

def test_model_devret_derse_hermese_gider(monkeypatch):
    _sahte_api(monkeypatch, "[RANDEVU]")
    assert hafif.cevap_dene([], "Yarın gelmek istiyorum") is None


def test_bos_cevap_hermese_gider(monkeypatch):
    _sahte_api(monkeypatch, "   ")
    assert hafif.cevap_dene([], "İmplant ne kadar sürer?") is None


# ── Sessiz geri düşüş ────────────────────────────────────────────

def test_api_hatasi_sessizce_hermese_duser(monkeypatch):
    monkeypatch.setattr(hafif.httpx, "post", _patlat)
    assert hafif.cevap_dene([], "Adresiniz nerede?") is None


def test_anahtar_yoksa_devre_disi(monkeypatch):
    monkeypatch.setenv("AJAN_PROVIDER", "zai")
    monkeypatch.delenv("ZAI_API_KEY", raising=False)
    assert hafif.cevap_dene([], "Adresiniz nerede?") is None


def test_kapatma_anahtari(monkeypatch):
    _sahte_api(monkeypatch, "cevap")
    monkeypatch.setenv("HAFIF_YOL", "0")   # _sahte_api bunu siliyor, sonra kur
    assert hafif.cevap_dene([], "Adresiniz nerede?") is None


def test_instagram_bu_yoldan_gecmez(monkeypatch):
    """Instagram'ın kanal sınırı ajan.py'deki prompt'ta yazılı. Aynı sınırı
    iki yerde tutmamak için bu kanal hafif yola hiç girmiyor."""
    _sahte_api(monkeypatch, "cevap")
    assert hafif.cevap_dene([], "Fiyatlarınız nedir?", kanal="instagram") is None


# ── Prompt içeriği ───────────────────────────────────────────────

def test_prompt_kimlik_ve_bilgi_tabani_icerir(monkeypatch):
    """Hafif yol Hermes'i atlıyor ama SOUL'daki sınırları atlamamalı —
    teşhis yasağı ve konu kilidi burada da geçerli."""
    yakalanan = {}
    _sahte_api(monkeypatch, "cevap", yakala=yakalanan)
    hafif.cevap_dene([], "Adresiniz nerede?")

    sistem = yakalanan["json"]["messages"][0]["content"]
    assert "Teşhis koymazsın" in sistem       # SOUL.md
    assert "Klinik bilgileri" in sistem       # .hermes.md eklendi
    assert hafif.DEVRET in sistem             # devretme talimatı


def test_gecmis_rol_sirasi(monkeypatch):
    yakalanan = {}
    _sahte_api(monkeypatch, "cevap", yakala=yakalanan)
    hafif.cevap_dene(
        [{"yon": "gelen", "mesaj": "Merhaba"}, {"yon": "giden", "mesaj": "Buyurun"}],
        "Adresiniz nerede?",
    )

    roller = [m["role"] for m in yakalanan["json"]["messages"]]
    assert roller == ["system", "user", "assistant", "user"]


def test_fiyat_tanimsizsa_maliyet_uydurulmaz(monkeypatch):
    monkeypatch.delenv("AJAN_1M_GIRIS_USD", raising=False)
    monkeypatch.delenv("AJAN_1M_CIKIS_USD", raising=False)
    _sahte_api(monkeypatch, "cevap")
    assert hafif.cevap_dene([], "Adresiniz nerede?")[1] is None


def test_fiyat_tanimliysa_maliyet_hesaplanir(monkeypatch):
    monkeypatch.setenv("AJAN_1M_GIRIS_USD", "1.0")
    monkeypatch.setenv("AJAN_1M_CIKIS_USD", "2.0")
    _sahte_api(monkeypatch, "cevap", kullanim={"prompt_tokens": 1_000_000,
                                               "completion_tokens": 500_000})
    assert hafif.cevap_dene([], "Adresiniz nerede?")[1] == 2.0


# ── Yardımcılar ──────────────────────────────────────────────────

def _patlat(*a, **kw):
    raise hafif.httpx.ConnectError("bağlantı yok")


def _sahte_api(monkeypatch, cevap: str, yakala: dict | None = None,
               kullanim: dict | None = None):
    monkeypatch.setenv("AJAN_PROVIDER", "zai")
    monkeypatch.setenv("ZAI_API_KEY", "sahte")
    monkeypatch.setenv("AJAN_MODEL", "sahte-model")
    monkeypatch.delenv("HAFIF_YOL", raising=False)
    # Yerel .env'deki gerçek Jev anahtarı testlere sızmasın.
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.delenv("JEV_API_KEY", raising=False)

    class SahteYanit:
        @staticmethod
        def raise_for_status():
            pass

        @staticmethod
        def json():
            return {"choices": [{"message": {"content": cevap}}],
                    "usage": kullanim or {}}

    def sahte_post(url, **kw):
        if yakala is not None:
            yakala.update(url=url, **kw)
        return SahteYanit()

    monkeypatch.setattr(hafif.httpx, "post", sahte_post)


# ── istek_govdesi: opsiyonel effort (reasoning modelleri) ─────────
def test_istek_govdesi_effort_yoksa_payloada_girmez(monkeypatch):
    monkeypatch.delenv("AJAN_EFFORT", raising=False)
    g = hafif.istek_govdesi("m", [{"role": "user", "content": "x"}])
    assert "reasoning_effort" not in g
    assert g["temperature"] == 0.3


def test_istek_govdesi_effort_doluysa_eklenir(monkeypatch):
    """OpenAI reasoning modeli: ad `reasoning_effort`, temperature yasak.

    İkisi de yanlışken canlıda her çağrı 400 döndü, ajan hiç cevap veremedi.
    """
    monkeypatch.setenv("AJAN_EFFORT", "high")
    g = hafif.istek_govdesi("m", [{"role": "user", "content": "x"}], tools=None)
    assert g["reasoning_effort"] == "high"
    assert "effort" not in g
    assert "temperature" not in g
    assert g["tools"] is None


def test_istek_govdesi_araclarla_reasoning_kapanir(monkeypatch):
    """gpt-5.6-luna araç + reasoning'i kabul etmiyor, açıkça 'none' şart.

    Parametreyi atlamak da 400 döndürüyor — canlıda ölçüldü.
    """
    monkeypatch.setenv("AJAN_EFFORT", "high")
    g = hafif.istek_govdesi("m", [{"role": "user", "content": "x"}],
                            tools=[{"type": "function"}])
    assert g["reasoning_effort"] == "none"


# ── prompt boyutu: hafif yol randevu akışını taşımaz ─────────

def test_hafif_yolda_randevu_akisi_yok():
    """Hafif yolun randevu aracı yok; akış metnini taşımak boşuna token.

    Kesme SOUL.md'deki `# Randevu` başlığına dayanıyor — başlık yeniden
    adlandırılırsa bu test kırmızıya döner (sessizce büyümesin diye).
    """
    tam = hafif.kimlik_ve_bilgi()
    kisa = hafif.kimlik_ve_bilgi(randevu_akisi=False)
    assert tam and kisa

    assert "randevu_olustur" in tam and "randevu_olustur" not in kisa
    assert len(kisa) < len(tam) - 2000          # gerçekten kesilmiş olmalı

    # Kesilmemesi gerekenler: kimlik, sınırlar, konu kilidi ve klinik bilgileri
    for korunan in ("# Kimlik", "Teşhis koymazsın", "Konu kilidi", "# Klinik bilgileri"):
        assert korunan in kisa


# ── Jev kapısı: dilden bağımsız randevu niyeti ───────────────────

def _jev_ve_llm(monkeypatch, p_randevu: float | None, llm_cevap: str = "bilgi cevabı"):
    """Jev URL'ine P(randevu) döner (None = Jev hata verir); diğer URL hafif LLM."""
    _sahte_api(monkeypatch, llm_cevap)
    llm_post = hafif.httpx.post
    monkeypatch.setenv("TYPESAFE_API_KEY", "sahte-jev")
    cagrilar = []

    class JevYanit:
        @staticmethod
        def raise_for_status():
            pass

        @staticmethod
        def json():
            return {"answers": {"niyet": {"type": "choice", "probabilities": {
                "randevu": p_randevu, "bilgi": 1 - p_randevu, "diger": 0.0}}}}

    def post(url, **kw):
        cagrilar.append(url)
        if url == hafif.JEV_URL:
            if p_randevu is None:
                raise hafif.httpx.ConnectError("jev yok")
            return JevYanit()
        return llm_post(url, **kw)

    monkeypatch.setattr(hafif.httpx, "post", post)
    return cagrilar


def test_jev_yabanci_dilde_randevuyu_tam_ajana_gonderir(monkeypatch):
    """Sinyal listesi Felemenkçeyi tanımaz; Jev tanır ve hafif LLM hiç çağrılmaz."""
    cagrilar = _jev_ve_llm(monkeypatch, 0.9)
    assert hafif.cevap_dene([], "Kan ik morgen een afspraak maken?") is None
    assert cagrilar == [hafif.JEV_URL]


def test_jev_bilgi_derse_hafif_yol_calisir(monkeypatch):
    cagrilar = _jev_ve_llm(monkeypatch, 0.05, "Adresimiz Libadiye Cd.")
    sonuc = hafif.cevap_dene([], "Wo ist die Klinik?")
    assert sonuc is not None and "Libadiye" in sonuc[0]
    assert cagrilar[0] == hafif.JEV_URL and len(cagrilar) == 2


def test_jev_hatasi_eski_davranisa_duser(monkeypatch):
    _jev_ve_llm(monkeypatch, None, "Adresimiz Libadiye Cd.")
    assert hafif.cevap_dene([], "Adresiniz nerede?") is not None


def test_jev_anahtari_yoksa_jev_cagrilmaz(monkeypatch):
    cagrilar = _jev_ve_llm(monkeypatch, 0.9)
    monkeypatch.delenv("TYPESAFE_API_KEY")
    assert hafif.cevap_dene([], "Adresiniz nerede?") is not None
    assert hafif.JEV_URL not in cagrilar


def test_turkce_sinyal_jevden_once_keser(monkeypatch):
    """Türkçe sinyal yakalıyorsa Jev'e boşuna istek atılmaz."""
    cagrilar = _jev_ve_llm(monkeypatch, 0.0)
    assert hafif.cevap_dene([], "Randevu almak istiyorum") is None
    assert cagrilar == []


def test_jev_openrouter_yolu(monkeypatch):
    """sk-or- anahtarı OpenRouter ucuna gider (jev_ anahtarı TypeSafe'e)."""
    _sahte_api(monkeypatch, "x")
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.delenv("JEV_ENDPOINT", raising=False)
    monkeypatch.setenv("JEV_API_KEY", "sk-or-sahte")
    yakalanan = {}

    class Y:
        raise_for_status = staticmethod(lambda: None)
        json = staticmethod(lambda: {"answers": {"niyet": {"probabilities": {"randevu": 0.9}}}})

    def post(url, **kw):
        yakalanan.update(url=url, model=kw["json"]["model"])
        return Y()

    monkeypatch.setattr(hafif.httpx, "post", post)
    assert hafif.cevap_dene([], "Kan ik morgen komen?") is None
    assert yakalanan == {"url": hafif.JEV_OPENROUTER_URL, "model": "~typesafe/jev-latest"}


def test_personel_notu_hafif_yola_da_girer(monkeypatch):
    yakalanan = {}
    _sahte_api(monkeypatch, "cevap", yakala=yakalanan)
    hafif.cevap_dene([], "Adresiniz nerede?", personel_notu="Salı günlerini tercih eder")
    assert "Salı günlerini tercih eder" in yakalanan["json"]["messages"][0]["content"]

    hafif.cevap_dene([], "Adresiniz nerede?", personel_notu=None)
    assert "Personel notu" not in yakalanan["json"]["messages"][0]["content"]


# ── Özet taslağı (personel onayına gider, kaydetmez) ─────────────

def test_ozet_taslagi_sistem_satirlarini_atlar_ve_metni_doner(monkeypatch):
    yakala = {}
    _sahte_api(monkeypatch, "Hasta dolgu fiyatı sordu.", yakala)
    g = [{"yon": "gelen", "mesaj": "dolgu ne kadar"},
         {"yon": "sistem", "mesaj": "DEVIR KAYDI"},
         {"yon": "giden", "mesaj": "1500 TL"}]
    assert hafif.ozet_taslagi(g) == "Hasta dolgu fiyatı sordu."
    icerik = yakala["json"]["messages"][1]["content"]
    assert "Hasta: dolgu ne kadar" in icerik and "Klinik: 1500 TL" in icerik
    assert "DEVIR KAYDI" not in icerik


def test_ozet_taslagi_hata_ya_da_bos_gecmiste_none(monkeypatch):
    _sahte_api(monkeypatch, "x")
    assert hafif.ozet_taslagi([]) is None
    monkeypatch.setattr(hafif.httpx, "post", _patlat)
    assert hafif.ozet_taslagi(gecmis("merhaba")) is None
