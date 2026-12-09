"""Ardışık mesajlara tek cevap + aylık AI tavanı (_mesaji_isle)."""

import pytest

from app.crm import gorusme_ekle, gorusme_gecmisi, kisi_bul, kisi_upsert, personel_notu_yaz

TEL = "905321112233"


@pytest.fixture
def ortam(conn, monkeypatch):
    import app.main as main

    gonderilen, sorulan = [], []
    monkeypatch.setattr(main.openwa, "mesaj_gonder", lambda tel, m: gonderilen.append(m) or "wa1")
    monkeypatch.setattr(main.hafif, "cevap_dene", lambda g, m, **kw: None)
    monkeypatch.setattr(main.kural, "cevap_dene", lambda c, m: None)
    monkeypatch.setattr(main.kural, "hatirlatma_cevabi_dene", lambda t, m: None)

    def ajan(gecmis, mesaj, **kw):
        sorulan.append((gecmis, mesaj))
        return "Tabii, yarın 10:00 uygun.", {"prompt_tokens": 100, "completion_tokens": 50}

    monkeypatch.setattr(main.ajan, "cevap_uret", ajan)
    return main, gonderilen, sorulan


def test_ardisik_mesajlar_tek_cevap_alir(ortam, conn):
    main, gonderilen, sorulan = ortam
    # İlk mesajın işi hâlâ bekliyor (henüz cevaplanmadı) — ikincisi gelir
    gorusme_ekle(conn, kisi_upsert(conn, TEL, None), "gelen", "merhaba", wa_message_id="w1")
    main._mesaji_isle(TEL, "randevu istiyorum", "w2", None)

    assert sorulan[0][1] == "merhaba\nrandevu istiyorum"
    assert sorulan[0][0] == []
    assert len(gonderilen) == 1


def test_beklerken_yeni_mesaj_gelirse_eski_is_susar(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    kid = kisi_upsert(conn, TEL, None)
    # Bekleme sırasında hasta bir mesaj daha yazdı
    monkeypatch.setattr(main.time, "sleep",
                        lambda s: gorusme_ekle(conn, kid, "gelen", "yarın olur mu", wa_message_id="w9"))
    main._mesaji_isle(TEL, "merhaba", "w1", None)

    assert sorulan == [] and gonderilen == []


def test_cevaplanmis_mesaj_tekrar_partiye_girmez(ortam, conn):
    main, gonderilen, sorulan = ortam
    main._mesaji_isle(TEL, "merhaba", "w1", None)
    main._mesaji_isle(TEL, "fiyat?", "w2", None)

    assert sorulan[1][1] == "fiyat?"
    assert [g["yon"] for g in sorulan[1][0]] == ["gelen", "giden"]


def test_tavan_doluysa_model_cagrilmaz(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    uyarilar = []
    monkeypatch.setattr(main.saglik, "uyari_telegram_gonder", uyarilar.append)
    monkeypatch.setattr(main, "_tavan_uyarisi_ay", None)
    monkeypatch.setenv("AYLIK_AI_TAVAN_USD", "1")
    monkeypatch.setenv("AJAN_1M_GIRIS_USD", "1")
    monkeypatch.setenv("AJAN_1M_CIKIS_USD", "1")
    kid = kisi_upsert(conn, TEL, None)
    gorusme_ekle(conn, kid, "giden", "eski", giris_token=2_000_000, cikis_token=0)

    main._mesaji_isle(TEL, "merhaba", "w1", None)
    main._mesaji_isle(TEL, "orada mısınız", "w2", None)

    assert sorulan == []
    assert gonderilen == [main.HATA_MESAJI, main.HATA_MESAJI]
    assert len(uyarilar) == 1


def test_tavan_altindaysa_model_cagrilir(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    monkeypatch.setenv("AYLIK_AI_TAVAN_USD", "1")
    monkeypatch.setenv("AJAN_1M_GIRIS_USD", "1")
    monkeypatch.setenv("AJAN_1M_CIKIS_USD", "1")

    main._mesaji_isle(TEL, "merhaba", "w1", None)

    assert len(sorulan) == 1


def test_ajan_yazarken_gelen_mesaj_bos_parti_olmaz(ortam, conn):
    """A cevaplanırken B gelir; A'nın cevabı B'den sonra yazılır. B yine cevaplanmalı."""
    main, gonderilen, sorulan = ortam
    main._mesaji_isle(TEL, "merhaba", "w1", None)
    kid = kisi_bul(conn, TEL)["id"]
    # B'yi, A'nın cevabından ÖNCE yazılmış gibi göster: cevabı sil, B'yi ekle, cevabı yeniden yaz
    with conn.cursor() as cur:
        cur.execute("DELETE FROM gorusmeler WHERE kisi_id = %s AND yon = 'giden'", (kid,))
    conn.commit()
    gorusme_ekle(conn, kid, "gelen", "randevu istiyorum", wa_message_id="w2")
    gorusme_ekle(conn, kid, "giden", "Tabii, yarın 10:00 uygun.")
    # w2'nin işi (kayıt zaten var → tekrar teslimat sayılır), bu yüzden partiyi doğrudan sına
    gecmis, mesaj = main._cevapsiz_parti(gorusme_gecmisi(conn, kid), main._cevaplanan[kid])
    assert mesaj == "randevu istiyorum"
    assert [g["mesaj"] for g in gecmis] == ["merhaba", "Tabii, yarın 10:00 uygun."]


def test_mesai_disi_devir_istegi_onceki_mesaji_sustumaz(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    monkeypatch.setattr(main.devri, "mesai_ici", lambda t: False)
    monkeypatch.setattr(main.devri, "gonder", lambda kanal, tel, m: gonderilen.append(m))
    monkeypatch.setattr(main.kural, "devir_istedi_mi", lambda m: "yetkili" in m)
    # A'nın işi hâlâ bekliyor; B mesai dışı devir isteği
    gorusme_ekle(conn, kisi_upsert(conn, TEL, None), "gelen", "randevu istiyorum", wa_message_id="w1")
    main._mesaji_isle(TEL, "yetkiliyle görüşmek istiyorum", "w2", None)

    assert [m for _, m in sorulan] == ["randevu istiyorum"]
    assert len(gonderilen) == 2          # dönüş saati mesajı + A'nın cevabı


def test_tek_mesai_disi_devir_istegine_ajan_cevap_vermez(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    monkeypatch.setattr(main.devri, "mesai_ici", lambda t: False)
    monkeypatch.setattr(main.devri, "gonder", lambda kanal, tel, m: gonderilen.append(m))
    monkeypatch.setattr(main.kural, "devir_istedi_mi", lambda m: True)
    main._mesaji_isle(TEL, "yetkiliyle görüşmek istiyorum", "w1", None)

    assert sorulan == [] and len(gonderilen) == 1



def test_evet_ve_soru_birlikte_gelirse_soru_ajana_gider(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    monkeypatch.setattr(main.kural, "hatirlatma_cevabi_dene",
                        lambda t, m: "Teşekkürler, sizi bekliyoruz." if m == "evet" else None)
    gorusme_ekle(conn, kisi_upsert(conn, TEL, None), "gelen", "evet", wa_message_id="w1")
    main._mesaji_isle(TEL, "ama saati değiştirebilir miyiz?", "w2", None)

    assert [m for _, m in sorulan] == ["evet\nama saati değiştirebilir miyiz?"]


def test_devirde_yazilan_mesaj_devirden_sonra_tekrar_cevaplanmaz(ortam, conn):
    """Devir açıkken X gelir, personel cevaplar ve devri kapatır; hasta M yazar."""
    from app.crm import devir_yaz
    main, gonderilen, sorulan = ortam
    kid = kisi_upsert(conn, TEL, None)
    from datetime import datetime
    devir_yaz(conn, kid, datetime.now(), "test")
    main._mesaji_isle(TEL, "fatura lazım", "w1", None)
    with conn.cursor() as cur:
        cur.execute("UPDATE kisiler SET insan_devri_at = NULL WHERE id = %s", (kid,))
    conn.commit()
    gorusme_ekle(conn, kid, "giden", "Faturanızı gönderdik.")   # personel
    main._mesaji_isle(TEL, "teşekkürler, yarın randevu var mı", "w2", None)

    assert [m for _, m in sorulan] == ["teşekkürler, yarın randevu var mı"]


def test_mesai_disi_devir_istegi_sonraki_partide_tekrar_cevaplanmaz(ortam, conn, monkeypatch):
    main, gonderilen, sorulan = ortam
    monkeypatch.setattr(main.devri, "mesai_ici", lambda t: False)
    monkeypatch.setattr(main.devri, "gonder", lambda kanal, tel, m: gonderilen.append(m))
    monkeypatch.setattr(main.kural, "devir_istedi_mi", lambda m: "yetkili" in m)
    kid = kisi_upsert(conn, TEL, None)
    # B'nin işi beklerken C geldi: B'nin işi susar, partiyi C'nin işi kurar
    monkeypatch.setattr(main.time, "sleep",
                        lambda s: gorusme_ekle(conn, kid, "gelen", "fiyat ne", wa_message_id="w3"))
    main._mesaji_isle(TEL, "yetkiliyle görüşmek istiyorum", "w2", None)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    gecmis = gorusme_gecmisi(conn, kid)
    _, mesaj = main._cevapsiz_parti(gecmis, main._cevaplanan[kid], main._atlanan)

    assert mesaj == "fiyat ne"


def test_personel_notu_ajana_iletilir(ortam, conn, monkeypatch):
    main, gonderilen, _ = ortam
    kid = kisi_upsert(conn, TEL, None)
    personel_notu_yaz(conn, kid, "Dişçi korkusu var")
    gorulen = {}
    monkeypatch.setattr(main.ajan, "cevap_uret",
                        lambda g, m, **kw: gorulen.update(kw) or ("Tamam.", None))
    main._mesaji_isle(TEL, "merhaba", "w1", None)

    assert gorulen["personel_notu"] == "Dişçi korkusu var"
