Status: active - send KVKK-AYDINLATMA-TASLAK.md to a lawyer (consent flow + OpenAI transfer basis); set AJAN_1M_GIRIS_USD, AJAN_1M_CIKIS_USD, AYLIK_AI_TAVAN_USD in Coolify

# Devir Notu

**Son güncelleme:** 2026-10-01 · **Durum:** **canlıda çalışıyor** —
`demoklinik.botfusions.com`, WhatsApp bağlı (2026-09-16 koptu, onarıldı —
aşağıda), Unipile IG **süresi bitti, kapatılıyor**, takvim **Berk'in
Composio'sunda** (berkresepta@gmail.com). Yeni müşteri kurulum adımları:
`MUSTERI-KURULUM.md`. **Satış:** Üsküdar kampanyası taslakta, **hiçbir şey
gönderilmedi** (aşağıda). **Tanıtım videosu:** 9:16 HyperFrames sürümü
**Instagram'da yayında (2026-09-29)**; onetake sürümleri iç demo (aşağıda).
**LinkedIn:** 01.10'da ilk tanıtım yorumu gönderildi (aşağıda).
**Yeni adres (2026-10-30):** tanıtım sitesi artık **`https://reseptaai.com/`**
(başlık "Resepta — Kliniğinizin dijital resepsiyonisti"). Canlı demo/panel
uygulaması aynı yerde: `demoklinik.botfusions.com` (taşınmadı, 200 dönüyor).
Tanıtım materyalinde ve postlarda site olarak reseptaai.com yazılır.
**Kapanış planı:** eski site `resepta.botfusions.com` kullanıcı kararıyla
yaklaşık 2026-11-30'da kapatılacak (kullanıcı 30.10'da "1 ay sonra" dedi).
Kapanmadan önce bu adrese giden link kalmasın: yayınlanmış Instagram postu ve
bio, LinkedIn yorumları, e-posta imzaları. Kapanışta `reseptaai.com`'a
yönlendirme (301) bırakmak linkleri korur.

## 2026-12-09: staff note reaches the agent + summary draft (live)

- `1e3ceea`: the patient's `personel_notu` goes into the system prompt of the
  hafif path, the full agent and Instagram as a hidden internal note
  (`hafif.not_blogu`). Empty note = prompt unchanged.
- `1d661eb`: "Özet taslağı" button on the patient page. One LLM call fills a
  2-4 line summary into the note box; nothing is stored until staff press
  "Notu kaydet". Skipped when the monthly AI cap is full.
- Deployed by hand via Coolify MCP (finished 18:21 TRT). Pushing to main does
  NOT auto-deploy this app.
- Not verified: the `/hastalar/{id}/ozet` route test (needs the Docker DB),
  a real WhatsApp message using a note, the button in the live panel.
- Known gap: summary tokens are not written to `gorusmeler`, so the monthly
  cap does not count them.
- Notes written before today are now visible to the model; notes and (with
  the button) whole conversations go to the model provider. Covered by the
  KVKK draft below.

### KVKK disclosure draft (not published, not committed)

- `KVKK-AYDINLATMA-TASLAK.md`: blank template (placeholders), written by the
  `musavir` agent, reviewed by `metin-bakis` (5 errors found; 4 fixed against
  code, the "provider not proven" one answered with the env check below).
- `KVKK-AYDINLATMA-DEMO.md`: same text filled for Demo Klinik. Name and
  address are real repo data (`SOUL.md`, `.hermes.md`); MERSIS, KEP, e-mail,
  phone and retention periods are marked "(örnek)" and are fake.
- Live env keys checked 2026-12-09 (names only): only `OPENAI_API_KEY` is set,
  no ZAI/OpenRouter key or `AJAN_TABAN_URL`, so the live provider is OpenAI.
  No `TYPESAFE_API_KEY`/`JEV_API_KEY`, so Jev is off live and left out of the
  text. `INSTAGRAM_SAGLAYICI` and `UNIPILE_*` are set; whether Instagram is
  really active was not checked. `AJAN_1M_*` and `AYLIK_AI_TAVAN_USD` are
  still not set.
- Findings for the lawyer / user (13 open questions at the end of the draft):
  no consent or disclosure flow exists in the product; patient text goes to
  OpenAI (USA) with no documented KVKK m.9 safeguard; the calendar event holds
  service type + name + phone (README line 281 says only calendar data goes
  to Composio, which understates it); deleting a patient leaves the name in
  the panel action log (`app/main.py:909`) and does not touch backups, past
  calendar events or OpenAI.
- Still unknown: server country, whether the backup cron runs live, media
  (voice/photo) handling.

## 2026-12-06: message batching + monthly AI cap (from Pulso review)

- Source of ideas: github.com/matheusmongarde/pulse (MIT, Brazilian clinic
  system, Node). Only the ideas were ported; no code copied.
- **Live** (commit `69d59a3`, Coolify deploy finished 16:49 TRT; panel 200,
  unsigned webhook 401). No end-to-end WhatsApp message test was run.
- Batching: `_mesaji_isle` waits `MESAJ_BEKLEME_SN` (default 8 s); the newest
  inbound job answers all unanswered inbound rows (2-min window) in one reply.
  Per-contact lock + in-memory "last answered inbound id" (`_cevaplanan`,
  seeded from DB on first message after restart) and `_atlanan` (off-hours
  handoff requests already answered). Every reply is ~8 s later now, demos too.
- Cap: `hafif.aylik_tavan_doldu` = this month's tokens x `AJAN_1M_*` prices
  >= `AYLIK_AI_TAVAN_USD` -> no LLM, WhatsApp gets HATA_MESAJI, Instagram
  silent, vendor Telegram alert once a month. **Inactive in production:**
  none of the three env vars exist in Coolify (checked key names 2026-12-06).
- Typing indicator: not built; upstream openwa has SIMULATE_TYPING on by
  default since 2026-07 (live container env not checked).
- Reviewed twice by a Fable agent; its findings fixed with tests in
  `tests/test_parti.py`. Last fix (handoff pointer, shared skip set) not
  re-reviewed. Known gaps: capped Instagram-only traffic sends no alert;
  hafif-path tokens are lost when it falls through to the full agent.
- Open decision for the user: when the cap is full, should a handoff open or
  staff be notified? Today the patient only gets the wait message.
- Pre-existing failing tests (not from this change): `test_panel.py`
  redirect-to-/giris (goes to /demo) x4, `test_hizmet.py::test_fiyat_metni_kampanyali`.
- Other Pulso ideas not done: AI-phrase cleanup filter, SSRF guard for
  `egitim/__init__.py:155` site crawl.

## 2026-10-01: LinkedIn tanıtım yorumu (ürün kodu değişmedi)

- WhatsApp→randevu kaybını anlatan başkasının LinkedIn yazısına Resepta'yı
  tanıtan yorum **gönderildi** (link yok, "demoyu gösterebilirim" ile biter).
- Gönderilen metin, kullanılmayan yorumlar ve **henüz paylaşılmamış kendi post
  taslağı**: repo kökünde `LINKEDIN-POST.md` (commit edilmedi).
- Demo isteyen çıkarsa: `demoklinik.botfusions.com` salt-okunur giriş +
  WhatsApp hattı; senaryo "Sırada ne var → Demo günü" maddesinde.
- Sıradaki: yoruma gelen cevapları takip et; kendi postu paylaşmadan önce
  Resepta sitesindeki "doktora bildirim gider" metnini düzelt
  (`DOKTORA_BILDIRIM=0`).

## 2026-09-29: Resepta tanıtım videosu (ürün kodu değişmedi)

**Yayın sürümü (günün sonu):** `resepta-tanitim-9x16-hyperframes.mp4` —
48,2 sn, 1080×1920, proje `hyperframes/film-9x16/` (kapak + film tek
HyperFrames projesi, GSAP; onetake kodu **kullanılmadı** → lisans engeli
yok). Müzik `assets/inspired.mp3`, tam parça + fade. Tüm yazılar y 285–1635
bandında. **29.09'da Instagram'da yayınlandı**; post metninde CC BY atıf
satırı var. İlk render `eski/resepta-tanitim-9x16-hyperframes-v1.mp4`
(iris gri ovaldi, kapanış başlıkları kalkmıyordu — düzeltildi). 16:9 yayın
sürümü yok; istenirse bu projeden türetilir. Aşağıdakiler onetake sürümünün
notları.

Kaynak site: `reseptaai.com` (yeni adres; eski `resepta.botfusions.com` hâlâ
200 veriyor ama artık kullanılmıyor; renk/metin/maskot oradan). Her şey
`~/Desktop/resepta-tanitim/` altında (repo'ya girmedi):

- `resepta-tanitim-16x9-kapakli.mp4` / `resepta-tanitim-9x16-kapakli.mp4` —
  **teslim edilenler** (48,2 sn: 3,2 sn kapak + 45 sn film). Kapaksızlar:
  `resepta-tanitim-45sn-taslak.mp4`, `resepta-tanitim-45sn-9x16-taslak.mp4`.
- `kaynak/` — film: `comp.html` (16:9), `vertical.html` (9:16), `score.py`
  (SFX), `mix.wav`, `look.json`, `robot.png` (sitedeki uçan maskot, altyazı/
  çerçeve kırpılmış). `hyperframes/kapak-16x9`, `hyperframes/kapak-9x16` —
  kapak projeleri (`npx hyperframes render . -o renders/kapak.mp4`).
- `MUZIK-KAYNAK.txt` — "Inspired", Kevin MacLeod, **CC BY 4.0: paylaşımda
  kaynak satırı zorunlu**.

Kararlar:
- Film **onetake** skill'iyle (github.com/feitangyuan/onetake) yapıldı, konsept
  "Maskot taşır": robot hasta mesajını → bilgi kartına → cevaba → takvim
  slotuna taşır, roket izi takvimin ilk çizgisi olur, sonra doktor telefonu +
  bildirim, "Resepta." kilidi. Tek eleman (`#card`) kart→cevap→slot olur.
- **onetake lisansı PolyForm Noncommercial** → kullanıcı "iç demo" seçti.
  Reklam/yayın için ana gövde **HyperFrames ile yeniden yapılmalı** (kapak
  zaten HyperFrames). → Yapıldı, yukarıda.
- Kapak: lacivert zemin, robot girer, "Resepta." + mor nokta; nokta büyüyüp
  kreme döner = filmin ilk karesi (kesmesiz geçiş).
- onetake oracle: süreklilik 1.00, kadraj/ritim geçti; **ses bacağı FAIL**
  (sessizlik %4,6 < %15) — sürekli müzik yüzünden, bilinçli kabul edildi.
- onetake sürümünün 4K60 son render'ı yapılmadı (gerek kalmadı).

Tuzaklar: onetake araçları scratchpad venv'inde koştu (scipy vb.); yeniden
render için `pip install playwright numpy scipy Pillow fonttools brotli
opencv-python-headless` + `render.py comp.html --sfx mix.wav` (dikey:
`--width 1080 --height 1920`). `stills.py` dikey kareleri bozuk oranla
basıyor — gerçek oranlı kare için Playwright ile `__seek` + screenshot.
Dikeyde kamera whip'i robotla aynı eğride (cubicInOut) olmalı, yoksa robot
kadrajdan çıkar.
Instagram akışı 9:16'yı 4:5 kırpar (üst/alt ~285 px gider): dikeyde tüm yazı
ve telefonlar y 285–1635 bandında tutuldu (A başlıkları aşağı, CAM_B zoom
0.65, CAM_C y 1059). Önceki sürüm `eski/…-v1.mp4`.

## 2026-09-28: Üsküdar satış kampanyası durumu (ürün kodu değişmedi)

Bu bölüm yalnız satış/outreach. Kod ve canlı env 09-16'dan beri aynı.

**Gönderim durumu: 0.** CRM'de `uskudar-dis` etiketli Contacted lead yok.
25.09'da kanal olarak Composio üzerinden Gmail (cenk@botfusions.com) seçildi.
Ancak Jarvis'te Composio bağlantısı **hiç kurulmadı**
(`list_composio_connections` boş döndü). İlk engel bu: OAuth linkini yeniden
üret, kullanıcı bağlasın. Jarvis'in kendi kanalı da çalışmıyor: Instantly 402
veriyor, Resend yok.

**Hazır taslaklar** (hepsi `~/Documents/Jarvis OS/` altında, onaysız gönderilmez):
- `Üsküdar_Diş_Mail_Taslakları.md`: v7, emaili olan 10 klinik. Gün 0/3/7 ritmi.
- `Üsküdar_Diş_Instagram_DM.md`: v1, elle gönderilecek, günde 5-7 DM. Gönderen
  hesap @resepta.botfusions. Gönderildiğine dair kayıt yok.
- `Üsküdar_Diş_Sitesiz_Taslaklar.md`: **yeni (26.09)**, sitesi olmayan ya da
  sitesi ölü 8 klinik. 4 WhatsApp mesajı hazır wa.me linkiyle, 3 sabit hat için
  telefon scripti, 1 mail (Adem Demir). #29 Triodental bekletiliyor: Instagram
  hesabı Suadiye'deki TrioDent'e ait olabilir, önce doğrulanmalı.

**26.09 web sitesi kontrolü** (`Üsküdar_Diş_Web_Kontrol.xlsx`):
- 45 kliniğin 11'inde site linki eksikti. Site bulunup ana Excel'e işlendi.
- Excel yedeği: `Üsküdar_Diş_Klinikleri.xlsx.bak-0926`.
- #18'in kaymış satırı düzeltildi.
- Gerçekten sitesi olmayan 6 klinik: #18 Altınel, #29 Triodental, #30 Asil,
  #31 Estetik, #39 Adem Demir, #45 Kurt.
- Sitesi ölü 2 klinik: #4 Oksijen (HTTP 500), #10 Fırat (alan adı başka siteye
  gidiyor).
- #31'in eski sitesi estetikdisklinigi.net 410 veriyor. #39'un eski sitesi
  doctorademir.com için alan adı yok (NXDOMAIN).
- CRM'de bu kliniklere `web-sitesi-yok` etiketi eklendi. Adem Demir'e mail
  eklendi: Dt.ademir@gmail.com.
- **Elle yapılacak:** CRM'deki `website` alanı `update_lead` ile değişmiyor.
  #18, #30, #31 ve #39'da ölü ya da Maps linkleri duruyor. Panelden temizle.

**Teklif kuralı (kullanıcı kararı, 26.09):** Sitesiz kliniklere "site +
WhatsApp" teklif ediliyor. **Site ücretli**, ayrı teklif verilir. 30 gün
ücretsiz deneme yalnız Resepta WhatsApp sistemi için geçerli. Mesajlarda fiyat
yazılmaz.

**Sıradaki adımlar:**
1. Composio Gmail bağlantısını kur (cenk@botfusions.com).
2. Kullanıcı onayıyla 10 maili gönder. Her gönderimden sonra
   `log_lead_activity` kaydı gir ve aşamayı Contacted yap.
3. Sitesiz listede sıra: Adem Demir (mail + WhatsApp), Oksijen, Fırat, Kurt
   (WhatsApp), Estetik, Altınel, Asil (telefon). Oksijen ve Fırat'a Instagram
   DM atıldıysa WhatsApp'ı en az 3 gün sonra gönder.

**Açık kalan başka işler:**
- Fuar kampanyasında 9 lead var. Takip tarihleri 13.07'de geçmiş, 77 gündür
  açıklar. Kapatılacaklar mı, son bir takip mi gidecek, karar verilmedi.
- Resepta sitesinde "doktora bildirim gider" metni hâlâ yanlış.
  `DOKTORA_BILDIRIM=0` olduğu için düzeltilmeli.

## 2026-09-16: WhatsApp koptu + onarıldı (kök neden: bayat openwa imajı)

- **Belirti:** sağlık nöbetçisi "bağlantı koptu, oturum qr_ready" uyardsı;
  gün içinde iki LOGOUT (05:51, 08:18 UTC). QR taranıyordu ama eşleşme yarıda
  kalıyordu ("saat sorunlu" hatası telefondan görünüyordu — yanıltıcı).
- **Kök neden:** openwa imajı 4 haftaydı güncellenmemişti; sabitlediği
  üçüncü parti WhatsApp Web sürümü (`Pinning WhatsApp Web version ...`
  logunda görünür) bayatlamıştı. Telefon/sunucu saati suçsuz (VPS NTP senkron).
- **Onarım sırası (işe yarayan):**
  1. `docker pull ghcr.io/rmyndharis/openwa:latest`
  2. Konteyneri yeniden yarat (env kaynağı `/root/openwa.env`, volume
     `demokilinik_openwa`, `--network coolify`, `-p 127.0.0.1:2785:2785`,
     `--restart unless-stopped`).
  3. Oturum DB'de `failed` damgalıysa AUTO_START dokunmaz — **elle başlat:
     `POST /api/sessions/<UUID>/start`** (UUID ister, oturum adı "klinik" 400
     verir). Session UUID: `eb584f90-f374-4218-a854-81c4375a3948`.
  4. Kayıtlı kimliklerle **QR'sız** bağlandı (`Session ready: 905323314569`),
     uçtan uca mesaj testi geçti (`POST /webhook/whatsapp 200`).
- **DENEMEYİN:** `WWEBJS_WEB_VERSION=off` — birinci parti build'de wwebjs
  enjeksiyonu kırılıyor ("event bridge never attached" ile session failed).
  Denendi, geri alındı; env dosyası temiz.
- **Dashboard erişimi:** openwa paneli VPS'te `127.0.0.1:2785`'e bağlı.
  Lokal: `ssh -f -N -L 2785:127.0.0.1:2785 root@5.182.33.26` →
  `http://localhost:2785`, API key `/root/openwa.env`'de (`API_MASTER_KEY`).
  İş bitince `pkill -f "ssh -f -N -L 2785"`.
- **Unipile süresi bitti** (hesap `401 missing_credentials` veriyor, log
  saniyede bir spamliyor). Kullanıcı kararı: "şimdilik gerek yok".
  Kapatma: Coolify env'e **`INSTAGRAM_NOBETCISI=0`** + Redeploy (kod
  değişikliği yok; `UNIPILE_*` env'leri durur, geri açmak için değeri sil).
  **Bu env girişi hâlâ yapılıyor — bekliyor.**
- **Deploy durumu düzeltmesi:** canlı imaj `43e2983` — 26-08 PRD'ının tüm
  commitleri CANLIDA (önceki not "deploy bekliyor" diyordu, geçerliliği yok).

## 2026-08-20: Unipile canlı doğrulandı (bir şüpheli kalsın) + IG cevap içeriği

- **Deploy yapıldı** (`e31f33d`): yeni kod canlıda — `/webhook/unipile` yanlış
  anahtarla 401, doğrusuyla 200; `UNIPILE_WEBHOOK_ANAHTAR` env girilmiş.
- **Webhook kayıtlı** (id `PBpH0VbZR2aeBWPOfoqUtQ`, enabled, Reseptaai hesabına);
  kayıtlı gizli ile canlı env eşleşiyor. Unipile'da teslim kaydı API'si yok
  (deliveries/logs uçları 404).
- **Uçtan uca:** cenktk1'den gerçek DM geldi; cevap **elle replay edilince**
  gitti ("Kliniğimize hoş geldiniz… WhatsApp hattımızdan…"). Yani uygulama
  tarafı (webhook → ajan → DM) sağlam. **ŞÜPHELİ:** orijinal DM kendiliğinden
  tetiklemedi — Unipile→sunucu teslimatı mı kırık, DM mi erken geldi ayrışmadı.
  Sonraki gerçek DM tetiklenirse konu kapandı; tetiklenmezse Coolify loglarında
  `POST /webhook/unipile` izine bak. Replay yöntemi: gerçek mesajı
  `GET /chats/{id}/messages`'tan al, `{event_name:"message_received",
  account_id, chat_id, message}` sarmalayıp doğru başlıkla POST et.
- **IG cevap içeriği düzeltildi** (`be151e0`): SOUL.md kimliği "Demo Klinik"
  adını söylüyor (belirsiz "kliniğimize" gitti — WhatsApp kanalı da etkilenir);
  IG promptu `https://wa.me/<numara>` linki taşıyor (`KLINIK_WHATSAPP_NUMARASI`
  env'i, demo hattı 905323314569). **Coolify'ya bu env + Redeploy bekliyor.**
- Güvenlik: `egitim/sunucu.py` COOKIE_SECRET fallback'i kaldırıldı, ana uygulama
  gibi hard-fail (`e821429`). Eğitim konsolu ayrı çalışıyorsa env artık zorunlu.
- `buliddin30.rtf` bilinçli olarak commit edilmedi — içinde Bearer token'lı MCP
  komutu var; repo dışında tutulmalı.
- Tuzak notu: Unipile X-API-KEY değerinde `=` geçiyor; shell'de `cut -d= -f2-`
  gerekir.

## 2026-08-19 (öğleden sonra): takvim Berk'e geçti + panel araçları

- **Takvim swap:** Composio hesabı değişti — Berk'in hesabı
  (`ak_A61eN3kqynt2MoZwDAKD`), connected account `ca_bY5Kq4VOUVNO`, user_id
  `pg-test-79a12647-8c03-4f08-990d-4d7faabfa052` (dashboard'dan bağlandığı
  için user_id otomatik üretildi; `klinik-takvim` linki ölümüne EXPIRED, önemi
  yok). Canlı env: `COMPOSIO_API_KEY` + `TAKVIM_KULLANICI` bunlar. Test
  randevusu (id 78) Berk'in takvimine düştü, davet maili doktora gitti.
- **Doktor e-postaları** panelde satır içi düzenlenebilir (yalnız yönetici):
  `POST /doktorlar/{id}/eposta`. Demo doktorların maili berkresepta@gmail.com
  yapıldı (hepsinebirden SQL ile).
- **Hasta silme** (yalnız yönetici): `POST /hastalar/{id}/sil` — görüşmeler,
  randevular, gelecek takvim etkinlikleri cascade gider; onay kutulu buton
  Hastalar sayfasında.
- **Randevuda ad soyad:** ajan teyit adımında hastanın gerçek adını soyadını
  sorar (SOUL.md + ajan.py prompt); `randevu_olustur` kaydına WhatsApp adı
  değil hastanın söylediği geçer.
- **Admin parolası** sunucuda sıfırlandı (`scripts/parola-sifirla.py`,
  `klinik2026`). Demo izleyici (QR linki) değişmedi — oturumsuz gelen `/demo`
  çerezi alır, POST yapamaz; `DEMO_KAPALI=1` ile kapatılır.
- **Demo verisi** temizlendi: 42 tekrar eden demo randevu silindi, ilk tur
  (17–24) + önümüzdeki 10 güne 10 yeni demo bırakıldı (takvim dolu görünsün).
- KVKK onay metni/butonu YOK — sonraya ertelendi (müşteri talebi).
- Canlı deploy: `e14b40a`'ya kadar her şey push edildi; redeploy manuel.

## 2026-08-19: Unipile kuruldu (adım 1-2 tamam, adım 3 kodda)

Unipile hesabı açıldı (`api60.unipile.com:19063`, min €49/ay planına geçilecek),
IG hesabı **Reseptaai** dashboard'dan bağlandı: account_id
`1eEYo25CSw-Th2inJS1wgQ`, kendi IG kullanıcı id `37551172832`, durum OK.
WhatsApp openwa'da KALDI (karar değişmedi).

Kod tarafı yazıldı, canlı deploy BEKLİYOR:
- **`app/unipile.py`:** ince istemci — hesap durumu yoklaması, DM gönderimi
  (`POST /api/v1/chats/{chat_id}/messages`), `message_received` olay ayıklama,
  hesap durumu nöbetçisi (sonucu mevcut `instagram_yoklama` kalp atışına yazar;
  saglik.py değişmedi — webhook'ta "mesaj gelmedi" hata olmadığı için canlılık
  hesap durumundan gelir).
- **`app/instagram.py`:** cevaplama mantığı yoklama döngüsünden `cevapla()`
  fonksiyonuna çıkarıldı — Composio yoklaması ve Unipile webhook'u aynı iş
  mantığını paylaşır. Kapsam kilidi değişmedi: yalnız bilgilendirme, randevu
  açmaz, hatırlatma göndermez (`test_bu_kanaldan_randevu_olusmaz` iki yolda da
  denetliyor).
- **`app/main.py`:** `INSTAGRAM_SAGLAYICI=unipile` seçince Composio IG nöbetçisi
  durur, Unipile nöbetçisi başlar. Yeni rota `POST /webhook/unipile` — kimlik:
  Unipile webhook kaydına ekletilen `X-Unipile-Anahtar` başlığı
  (`UNIPILE_WEBHOOK_ANAHTAR` env'i ile karşılaştırılır; Unipile'da HMAC imza
  mekanizması yok, başlık gizlisi tek seçenek).
- **Env (canlıya Coolify'dan girilmeli):** `INSTAGRAM_SAGLAYICI=unipile`,
  `UNIPILE_URL`, `UNIPILE_ANAHTAR`, `UNIPILE_HESAP`,
  `UNIPILE_WEBHOOK_ANAHTAR`, `INSTAGRAM_HESAP_ID=37551172832` (yerel `.env`'de
  duruyor, oradan kopyalanır).
- Testler: `tests/test_unipile.py` 11 yeşil.

**Kalan adımlar (deploy sonrası):**
1. Coolify'ya 6 env satırı + Redeploy (push otomatik deploy etmiyor).
2. Unipile'a webhook kaydı (aşağıdaki curl; `headers` alanı başlık gizlisini
   taşır):
   ```
   curl -X POST https://api60.unipile.com:19063/api/v1/webhooks \
     -H "X-API-KEY: <UNIPILE_ANAHTAR>" -H 'content-type: application/json' \
     -d '{"request_url":"https://demoklinik.botfusions.com/webhook/unipile",
          "source":"messaging","events":["message_received"],"format":"json",
          "account_ids":["1eEYo25CSw-Th2inJS1wgQ"],
          "headers":[{"key":"X-Unipile-Anahtar","value":"<UNIPILE_WEBHOOK_ANAHTAR>"}]}'
   ```
   (Unipile webhook'ları kayıt silinmedikçe durmaz; yanlış kayıt silme ucu
   `DELETE /api/v1/webhooks/{id}`, liste `GET /api/v1/webhooks`.)
3. Canlı doğrulama: Reseptaai hesabına başka bir IG'den DM → panelde
   `gorusmeler.kanal='instagram'` kaydı + cevap DM'i. Unipile mesaj gövdesi
   sürümle oynayabilir; ilk gerçek webhook'ta `olay_ayikla`'nın anahtar
   varsayımları (`name`, `message.sender_id`, `message.text`) doğrulanmalı —
   tanınmayan biçim sessizce yoksayılır.

## 2026-08-18: Güvenlik + insan devri DEPLOY EDİLDİ ve canlıda test edildi

Canlı `SOURCE_COMMIT=60c2d6a` (en son commit); `/yonetici-kilit`,
`/hastalar/{kisi_id}/mesaj|devri-baslat|devri-bitir` rotalarının hepsi
canlı openapi'de (**parametre adı `{kisi_id}`**, `{id}` değil — curl
kontrolünde yanlış negatif verme). İnsan devri uçtan uca canlıda test
edildi, 5/5 geçti: (1) "yetkiliyle görüşmek istiyorum" → `insan_devri_at`
dolar + aktarım mesajı; (2) K2 mesai eki doğru ("çarşamba 09:00'den
itibaren"); (3) devri açıkken gelen mesaj kaydedilir, ajan susar; (4) panel
personel mesajı K1'i tazeler, Devri bitir → NULL; (5) devri kapandıktan
sonra ajan cevap vermeye döner (kural katmanından, LLM'siz). Yöntem:
sahte numara `905000000009` + konteyner içinden HMAC-imzalı webhook +
panel girişi. Test kişisi kisi_id=90 olarak yaratıldı. K1'in 2 saatlik
otomatik geri alması canlıda bekleyerek denenmedi (birim testlerde yeşil;
nöbetçi döngüsü loglarda hatasız). 48 saatlik canlı log: 0 error.

Bu oturumda yapılanlar (hepsi origin'de):
- **Giriş güvenliği** (`7a7da2d`): 5 hatalı denemede 15 dk süreli kilit +
  yönetici ikinci parolası (imzalı `y` damgası, 30 dk) +
  `scripts/parola-sifirla.py`. Detay: aşağıda madde 4.
- **İnsan devri** (`0c6ca96` + `1ee39b9`): PRD
  `16-08-2026-PRD-insan-devri.md` tamamen kodda — ajan susar, personel
  panelden yazar, 2 saat cevapsızsa otomatik geri alma. Detay: madde 9.
  **Telegram bildirimi bilinçli YOK** — Telegram yalnız vendor teknik
  kanalıdır, klinik işine karıştırılmaz (kullanıcı kararı).
- **Rakip kıyas föyü** (repo kökünde `rakip-kiyas-foyu.html`, commit dışı):
  satış için tek sayfa; rakip ADLARI YOK (etik değil, kullanıcı kararı).

## 2026-08-14: Demo izleyici girişi canlıda (89c35f7)

**Teklif/QR linkleri:**
- WhatsApp — **KLİNİK HATTI: 0532 331 45 69** (`https://wa.me/905323314569`;
  link formatı ülke kodu ister: baştaki 0 atılır, `90` eklenir. Aynı numara,
  iki yazım — karışmasın)
- Panel demo (parolasız, salt-okunur): `https://demoklinik.botfusions.com/demo`

Canlıda doğrulandı: `/demo` 303 + izleyici çerezi → panel 200 → POST 403
("Demo modunda değişiklik yapılamaz"). İzleyici bütün sayfaları görür
(yönetici sekmeleri dahil, kenar çubuğunda "Demo İzleyici"), hiçbir POST'u
geçemez; tek istisna `POST /cikis`. Kill-switch: Coolify'ya `DEMO_KAPALI=1`
→ link ve açık oturumlar anında kapanır (pilot bitip gerçek hasta verisine
geçerken yapılacak). Kontrol tek yerde: `personel` bağımlılığı `request.method`
bakar, rotalar tek tek değişmedi.

Karar notları: (1) link HERKESE açık — adresini bilen paneli okuyabilir
(hasta adları/telefonlar, yazma kapalı); demo verisi sahte olduğu için 3
müşteri pilotunda kabul edildi, duruma göre karar verilecek. (2) Müşteri
başına link/token üreten panelli sürüm yazılıp bu kararla geri alındı;
"ayrı link" istenirse git geçmişinde var (89c35f7^..89c35f7 öncesi çalışma
dallarında değil, aynı gün commit'ler arasında).

**ÖNEMLİ — deploy elle:** GitHub push bu uygulamada otomatik deploy
tetiklemiyor (repoda webhook yok, Coolify'ya GitHub App bağlantısı da
çalışmıyor görünüyor; eski deploy'lar elle). Push sonrası Coolify UI'da
demokilinik → **Redeploy** tıklanmalı. Doğrulama: panel sağ alttaki sürüm
etiketi veya `SOURCE_COMMIT` (SSH, aşağıdaki env kontrol komutu).

## 2026-08-12: Canlı env envanteri, geç kalma cevabı, hafif yol üretimde

### Canlıdaki env — tek doğru kayıt burası

Yerel `.env` ile Coolify env'i AYRI. Yerelde doğru olan bir değer canlıda
yoksa kod sessizce varsayılana düşer; bu bölüm o farkı görünür tutmak için var.
Kontrol yöntemi (SSH):

```
ssh root@5.182.33.26 'docker exec $(docker ps -q --filter name=ar26914sno6qomlwm7q0fmp2) env | cut -d= -f1 | sort'
```

Kodun okuduğu tüm değişkenleri çıkarmak için: `app/*.py` içinde `environ` araması.

**Canlıda DOLU (2026-08-12):** `AJAN_PROVIDER`, `AJAN_MODEL`, `AJAN_EFFORT`,
`OPENAI_API_KEY` (luna geçişi yapılmış), `COMPOSIO_API_KEY`, `TAKVIM_KULLANICI`,
`DATABASE_URL`, `COOKIE_SECRET`, `IC_API_ANAHTARI`, `WEBHOOK_SECRET`,
`OPENWA_*`, `PANEL_PAROLA`, `POSTGRES_*`, `TZ`, `SOURCE_COMMIT` (Coolify veriyor).

**Canlıda EKSİK — sonucuyla birlikte:**

| Eksik | Ne oluyor |
|---|---|
| `CALISMA_GUNLERI` | **Canlı hata çıktı, sonra panele taşındı.** Varsayılan `1,2,3,4,5` (Pzt-Cum) iken `.hermes.md` "hafta içi **ve cumartesi**" diyordu → ajan cumartesi öneriyor, `randevu_olustur` 422 dönüyor, hasta boşa çevriliyordu. Artık **Bilgi Tabanı sayfasındaki form** tek doğru kaynak (`ayarlar` tablosu); env yalnız hiç kayıt yokken geçerli. Yeni klinikte Coolify'a girmeye gerek yok. |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Env dökümünde yoktu → sağlık uyarıları ve haftalık rapor hiçbir yere gitmiyordu (`saglik.py:113` log'a yazıp dönüyor, sessiz arıza). 2026-08-12'de eklendi ve **doğrulandı**: haftalık rapor Telegram'a düştü. SMTP/`YONETICI_EPOSTA` hâlâ yok → ikinci kanal kapalı. |
| `KLINIK_KONUM` | `[KONUM]` iğnesi ölü; adres yazıyla gidiyor, harita gitmiyor. |
| `KLINIK_ADI` | Uyarı/rapor başlığı "Klinik Paneli" çıkıyordu. 2026-08-12'de Coolify'a eklendi; bir sonraki haftalık raporda başlığın "Demo Klinik" olması doğrulama olacak. |
| `KLINIK_WHATSAPP_NUMARASI` | Instagram yönlendirmesi numarasız. |
| `AJAN_1M_GIRIS_USD` / `_CIKIS_USD` | `maliyet_usd` hep NULL, hafif yolun kazancı ölçülemiyor. |
| `DOKTORA_BILDIRIM` | Varsayılan `0` → doktor bildirimi kapalı (bilinçli). |
| `INSTAGRAM_KULLANICI` | Nöbetçi `_acik()` kapısıyla temiz kapanıyor, hata döngüsü yok. |

### Canlı kodun hangi commit olduğunu anlamak

İki yol, ikisi de SSH'siz:
1. Panelin sağ altındaki `sürüm <kısa SHA>` etiketi (`SOURCE_COMMIT`, giriş
   sayfasında değil — `temel.html`'i genişleten sayfalarda).
2. `curl https://demoklinik.botfusions.com/openapi.json` → rota listesini
   yereldeki `@app.get/@app.post` listesiyle karşılaştır. Rota değiştirmeyen
   commit'ler (prompt/mantık) bu yolla görünmez.

### Kod değişiklikleri (5595437, 7cd4e8f — ikisi de canlıda)

- **Geç kalma cevabı:** hasta 14:00 hatırlatmasına "14:30 gibi geliyorum" yazınca
  ajan konu kilidinin ret cümlesini basıyordu. `SOUL.md`'ye "Hatırlatmaya gelen
  cevaplar" bölümü: hatırlatma sonrası her mesaj konu içi, geç kalma bildirimi
  `randevu_onayla` + kısa teyitle karşılanıyor, saat değiştirilmiyor.
- **Elle "Geldi":** `durum` CHECK'ine dördüncü değer + mevcut kurulumlar için
  ALTER. `geldi` iptal değil, saat dolu kalır. Panelde buton.
- **Hafif yol üretime bağlandı:** `app/hafif.py` yazılmış ama üretim WhatsApp
  yoluna hiç bağlanmamıştı — yalnız panelin test ekranından çağrılıyordu, bilgi
  sorularının tamamı araç şemasıyla tam ajana gidiyordu. Sıra artık
  `kural → hatırlatma → hafif → tam ajan`. Reasoning modelinde hafif yolun
  effort'u ayrı: `AJAN_HAFIF_EFFORT`, varsayılan `none`.
- **Testler ağa çıkıyordu:** hafif yol bağlanınca `.env`'deki gerçek anahtarla
  canlı sağlayıcıya HTTP atmaya başladılar (23s → 155s, 3 test canlı cevapla
  düştü). `tests/conftest.py` artık LLM anahtarlarını siliyor.
- **Çalışma penceresi panele taşındı** (`7cd4e8f`): yeni `ayarlar` tablosu
  (anahtar-değer), Bilgi Tabanı sayfasında gün kutuları + açılış/kapanış formu.
  DB tek doğru kaynak, env yalnız kayıt yokken yedek. Okuma yolu hâlâ
  `os.environ` — açılışta (`ayarlari_yukle`) ve her kayıtta (`ayar_yaz`) DB'den
  env'e basılıyor, böylece `_calisma_penceresi()`'nin beş çağrı yerine `conn`
  taşınmadı. **Tek süreç varsayıyor**; çok worker'lı kurulumda kayıt yalnız
  kendi sürecine geçer (koda not düşüldü).
- **Panelde sürüm etiketi:** sağ altta `SOURCE_COMMIT`'in kısa SHA'sı.
- **Bugünkü deploy durumu:** `5595437` ve `7cd4e8f` canlıda doğrulandı
  (`/openapi.json` içinde `/bilgi/calisma` ve `/randevular/{id}/geldi` var).

## 2026-08-11: WhatsApp canlıya alındı + Google Takvim

VPS'te OpenWA kuruldu (Coolify dışında, `coolify` ağında manuel container), QR
okutuldu, hat **905323314569**. Env kaynağı sunucuda `/root/openwa.env` —
konteyneri yaratırken `--env-file` ile veriliyor; Coolify deploy'u openwa'yı
dokunmaz, env değişikliği = `docker rm -f openwa` + `docker run` (aynı bayraklarla,
volume `demokilinik_openwa`). 2026-08-14: WhatsApp "başka pencerede açık"
diyaloğu oturumu 2 gün kilitledi; `WWEBJS_ONBOARDING_CONTINUE_LABELS=Use here`
eklendi, konteyner yeniden yaratıldı, oturum QR'sız geri geldi. Uçtan uca doğrulandı: hasta yazıyor → kural/hafif/
tam ajan → randevu → Google Takvim etkinliği → iptalde etkinlik siliniyor.

**Canlıda çıkan beş hata — hepsi dış dünyayla temas noktasında, hiçbiri testle
yakalanamazdı.** Yeni bir entegrasyon açarken bu listeye bak:

1. **LID adreslemesi.** WhatsApp göndereni artık numara yerine LID veriyor
   (`253201391558876@lid`). Kod domaini kırpıp `@c.us` ekleyince `send-text` 400
   döndü — ajan cevabı üretti, hastaya hiç ulaşmadı. `openwa.telefon_ayikla` artık
   LID'i contacts ucundan numaraya çeviriyor, çözemezse adresi bozmadan bırakıyor.
2. **İmajda `SOUL.md` yoktu.** `.dockerignore` `hermes-home/` klasörünü tümüyle
   dışlıyordu; ajan ve hafif yol "SOUL.md okunamadı" ile düşüyordu. Yalnız kural
   katmanı çalışıyordu (o DB'den okuyor, dosyaya bakmıyor).
3. **`effort` yanlış parametre.** OpenAI'de adı `reasoning_effort`.
4. **`temperature` yasak.** gpt-5.6-luna yalnız varsayılan 1'i kabul ediyor.
5. **Araçlarla reasoning birlikte olmuyor.** `/chat/completions`'ta function tools
   varken `reasoning_effort: "none"` göndermek ZORUNLU — parametreyi atlamak da
   400 döndürüyor.

3-5 tek bir 400 durum kodunun arkasındaydı; `ajan.py` artık sağlayıcının hata
gövdesini de logluyor, iki teşhis turu bu yüzden kaybedildi.

**Randevu akışı SOUL.md'ye geri kondu.** SOUL.md "akışın tamamı `randevu-al`
skill'inde" diyordu ama o skill Hermes kaldırılırken silinmişti (7eb2949) — ajan
aylardır akışsız, doğaçlama çalışıyormuş. Akış git geçmişinden çıkarılıp SOUL.md'ye
yazıldı, üstüne yeni davranış eklendi: **hastayı soruyla değil seçenekle karşıla**
(önce `en_erken_musait`, sonra hekim adıyla 2-3 somut saat), kararsız hastaya
iki seçenekli daraltma sorusu (sabah/öğleden sonra) ama hep saatlerle birlikte,
işlem→uzmanlık eşlemesi (implant → cerrahi, tel → ortodonti, çocuk → pedodonti).

**Google Takvim eklendi** (`app/gtakvim.py`) — detay aşağıda.

**Bu güncellemede (2026-08-07):** Hermes CLI bağımlılığı tamamen kaldırıldı — ajan artık
`app/ajan.py`'de elle yazılmış, framework'süz bir in-process tool-calling
döngüsü (doğrudan `/chat/completions`, MCP/JSON-RPC yok). Ekonomik hedef için
yeni bir LLM'siz kural katmanı (`app/kural.py`) eklendi: bilgi tabanı
eşleşmeleri ve hatırlatma "evet"/"iptal" cevapları artık hiç LLM çağırmadan
karşılanıyor. Ayrıca bir **iyileştirme öneri paneli** eklendi (`app/iyilestirme.py`,
panelde `/iyilestirme`): ajanın "personelimiz size dönecek" dediği sorular
(bilgi tabanı boşluğu) ve aynı hastanın art arda tekrarladığı sorular
(muhtemel tatminsizlik) salt-okunur listelenir — ajan hiçbir şeyi otomatik
değiştirmez, karar ve yazım hep personelde. Ayrıca **satış demosu** hazırlığı:
doktora yeni randevu bildirimi (`app/bildirim.py`, WhatsApp, KVKK'ya uygun
asgari içerik), panelde durum etiketleri (Planlandı/Teyit Edildi/İptal Edildi),
ve `scripts/demo-veri.py` (DemoDent kliniği + 4 doktor + fiyat listesi). Detay
aşağıdaki ilgili maddelerde.

Yeni bir oturum bu dosyayı okuyarak devam edebilir. Gereksinimler `PRD.md`'de,
düzeltilen kusurlar `KUSURLAR.md`'de, kullanım `README.md`'de. **Eğitim
alt-sisteminin devir notu ayrı:** `egitim/HANDOFF.md`.

---

## 2026-08-07: Eğitim merkezi ayrıldı + Ajana sor demosu

Eğitim alt-sistemi klinik panelinden **ayrıldı**, kendi `egitim/` paketine
taşındı: vendor (kurulumcu) konsolu (`egitim/sunucu.py`, port 8001) site tarama
+ KB düzenleme + yazarak-eğit yapar; müşteri panelinin `/egitim`'i yalnız
yazarak-eğit çağırır (URL/tarama müşteriden kalktı). Ayrıca vendor konsoluna
**"Ajana sor" demosu** eklendi: WhatsApp mockup'ta gerçek pipeline (kural →
hafif → ajan) yan etkisiz çalışır — eğitim doğrulama = satış demosu. Detay ve
sınırlar `egitim/HANDOFF.md`'de.

## Bir cümlede

Bir **müşteri kliniğine** teslim edilecek WhatsApp resepsiyonist ajanı: hasta
WhatsApp'tan yazar, ajan klinik bilgi tabanından cevaplar, doktor seçip randevu
açar, Google Takvim'e yazar; personel Türkçe panelden yönetir.

## Nerede duruyor

| Katman | Durum |
|---|---|
| Postgres + OpenWA (Docker) | ✅ çalışıyor |
| CRM + bilgi tabanı | ✅ |
| Panel (dark, grafikli) | ✅ |
| Kendi ajanımız (Hermes yok, klasöre özel) | ✅ tool-calling döngüsü, sınırları tutuyor |
| Klinik araçları (kabuksuz) | ✅ 7 araç, in-process (`app/araclar.py`), kabuk/dosya erişimi yok |
| Kural katmanı (LLM'siz) | ✅ bilgi tabanı eşleşmesi + hatırlatma evet/iptal, hiç LLM çağırmaz |
| Hafif yol (bilgi soruları) | ✅ araçsız ucuz LLM, %68 daha az token |
| Köprü (webhook ↔ ajan ↔ WhatsApp) | ✅ OpenWA'nın gerçek HMAC imzası doğrulandı |
| Doktorlar + otomatik dağıtım | ✅ |
| Kullanıcılar + roller + işlem izi | ✅ |
| Randevu hatırlatmaları | ✅ kod hazır, canlıda hiç mesaj göndermedi |
| Instagram (yalnız bilgilendirme) | ✅ kod hazır, ⏳ gerçek IG hesabı bağlanmadı (Composio'daki iki hesap sandbox) |
| Konum iğnesi | ✅ `.env`'de `KLINIK_KONUM` doldurulunca çalışır |
| Panel yeni tasarım + Takvim + Fiyat/Kampanya | ✅ |
| Bilgi tabanı (ekle/düzenle) | ✅ panelde, **yalnız yönetici** |
| İyileştirme öneri paneli | ✅ panelde `/iyilestirme`, salt-okunur, yalnız yönetici |
| Demo verisi (DemoDent) | ✅ `scripts/demo-veri.py`, tekrar çalıştırılabilir |
| Composio (Takvim + Gmail) | ✅ anahtar geçerli, Gmail + Calendar ACTIVE |
| Google Takvim | ✅ randevu → etkinlik, hekim davetli, iptalde silinir |
| Doktora WhatsApp bildirimi | ⛔ **varsayılan kapalı** (`DOKTORA_BILDIRIM=0`) — hekim takvimde görüyor |
| WhatsApp QR | ✅ okutuldu, hat 905323314569 |
| VPS | ✅ canlı: demoklinik.botfusions.com (Coolify) |

## Sırada ne var

1. **Müşteri kurulumunda kliniğin KENDİ Google hesabını bağla.** KARAR
   (2026-08-14): **her CRM kurulumuna bir Gmail açılacak** — kliniğin kendi
   (ücretsiz) Gmail'i Composio'ya OAuth ile bağlanır, randevular o takvime
   düşer; `TAKVIM_KULLANCI` env'i o bağlantının connected account user_id'si
   olur. Gmail'in kendisi kodda KULLANILMIYOR (uyarılar Telegram'da) — hesap
   yalnız Takvim için. Composio'ya müşteri üyeliği açılmaz: vendor'un tek
   Composio projesinde her klinik ayrı connected account. Şu an bağlı hesap
   `cenk.tokgoz@gmail.com` — demoda böyle kalmalı (kurucu randevuları canlı
   görüyor), gerçek geçişte swap.
2. **Instagram: pilot için entegrasyon YOK — müşteri IG profiline WhatsApp
   linki koyar** (`https://wa.me/<klinik numarası>`, kullanıcı kararı
   2026-08-14: "ig ye whatsapp linki koysun müşteri"). Hasta IG'den
   WhatsApp'a geçer, ajan zaten orada. Sıfır kurulum, Composio'da yer yemez.
   IG DM kanalı (`app/instagram.py`) ürünün içinde duruyor, sonraya:
   açılırsa Composio'ya MÜŞTERİ üyeliği açılmaz — vendor'un tek Composio
   hesabında müşteri OAuth linkiyle kendi hesabını bağlar, connected account
   ID'si `INSTAGRAM_KULLANCI` env'ine yazılır (takvimle aynı desen:
   `TAKVIM_KULLANCI`). Composio'daki iki IG hesabı sandbox
   (`is_composio_managed: true`). IG Business/Creator + bağlı Facebook
   Sayfası şart; kanal yalnız bilgilendirme, randevu açmaz.
3. **Demo günü.** `scripts/demo-veri.py <telefon> <eposta>` (e-posta = demoyu
   yapanın Google hesabı, tüm demo hekimlerine yazılır → randevu onun takvimine
   düşer). Senaryo: "İmplant için randevu almak istiyorum" → ajan Dr. Deniz
   Kaya'yı önerir, 2-3 saat sunar, randevu açar → panelde "Planlandı" + Google
   Takvim'de etkinlik.
4. **Yönetici ikinci parolası + 5 denemede kilit — ✅ YAZILDI (2026-08-15,
   deploy edilmeyi bekliyor).**
   - **Giriş kilidi:** `kullanici_dogrula` içinde (tek boğaz — ana giriş ve
     ikinci parola aynı yoldan). 5 hatalı deneme → 15 dakika süreli kilit
     (`kullanicilar.basarisiz_deneme` + `kilit_bitis`; süre
     `KULLANICI_KILIT_DAKIKA` ile ezilir). Kilitliyken DOĞRU parola da
     `HesapKilitli` fırlatır, ekran "hesap kilitli" der. Başarılı giriş
     sayacı sıfırlar. Pasif kullanıcı sayacı artırmaz.
   - **İkinci parola:** oturum çerezine imzalı `y` damgası (epoch). Girişte
     admin rolüne otomatik verilir (parola az önce doğrulandı); `yonetici`
     bağımlılığı damga süresi dolmuşsa `/yonetici-kilit` parola ekranına
     atlar, doğru parola damgayı `YONETICI_DAMGA_DAKIKA` (varsayılan 30) dk
     daha uzatır. Resepsiyonda açık ekran 30 dk sonra fiyat değiştiremez.
     Demo izleyicisi damgadan muaf (GET'leri zaten açık).
   - **`scripts/parola-sifirla.py <adı> <yeni parola>`:** parolayı değiştirir,
     kilidi/sayacı açar, `islem_kaydi`'na "vendor sıfırladı (sunucudan)"
     düşer. `docker exec <konteyner> python scripts/parola-sifirla.py ...`.
   - Testler: `test_kullanici.py` 50 yeşil (11 yeni). Tam takımda 13 hata
     VAR ama HEPsi bu değişiklikten önce de vardı: 4'ü demo-yönlendirme
     drift'i (89c35f7, testler `/giris` bekliyor), 9'u saate bağımlı test
     (akşam koşulunca 18:00 kapanışına takılıyor).
5. **Demo için salt-okunur panel girişi.** ✅ YAZILDI VE CANLIDA (2026-08-14,
   `89c35f7`, 369 test yeşil, 11'i yeni). Detay yukarıda "2026-08-14"
   bölümünde — link, kararlar, kill-switch ve deploy-unutmaması orada.
6. *(sonraya)* İptalden sonra yeniden randevu teklifi — `GELISIM-PLANI.md`.
7. *(sonraya)* Meta reklam modülü — PRD Faz 8.
8. **Ölçek yolu olarak Unipile (karar: 2026-08-15, kullanıcı onayı).**
   Tek birleşik mesajlaşma API'si: WhatsApp + Instagram + Telegram +
   LinkedIn + Gmail/Outlook + takvimler, hepsinde gerçek zamanlı webhook
   (`new_message`) — Composio'nun IG trigger'ı yokluğu ve openwa self-host
   derdi ikisi de kalkar. Fiyat: min €49/ay (10 hesap), sonrası hesap başı
   €5, 7 gün ücretsiz deneme, kullanım bazlı ücret yok. WhatsApp tarafı
   resmi Cloud API DEĞİL (session-based) — ban riski openwa ile aynı sınıf,
   bakımı Unipile'da. **Karar: 3+ müşteri olunca değerlendirilir** —
   alternatif Meta Graph API webhooks (bedava ama App Review + webhook
   altyapısını kendimiz yazarız). Denemeyle WhatsApp+IG bir haftada
   test edilir, `openwa` konteyneri kaldırılır. MCP sunucuları
   (`developer.unipile.com/mcp`) yalnız dokümantasyon erişimi, botla ilgisi yok.
   Bugün elleşilmiyor: mevcut yığın çalışıyor, aylık gider €0.
   **GÜNCELLEME (2026-08-15): karar öne alındı — kuruluyor, ödeme planına
   geçilecek (kullanıcı kararı: "ödEyeceğiz, pazartesi kuralım").**
   **GÜNCELLEME (2026-08-18): kurulum 2026-08-19 sabahına alındı —
   Instagram orada bağlanacak.** Deneme dönüştürme/kaçırma yok; IG vitrini
   piyasa günü Unipile'da açılır. Ana demo (WhatsApp+panel) Unipile'dan
   bağımsız, Unipile gitse de akmaya devam eder. Kurulum sırası:
   1) Unipile hesabı + ödeme, 2) IG hesabını bağla (account_id gelir),
   3) `UNIPILE_*` env'leri + `/webhook/unipile` rotası (Composio yolu durur,
   env ile seçilir), 4) WhatsApp openwa'da kalır.

9. **İnsan devri (Human Handover) — ✅ YAZILDI (2026-08-16, PRD:
   `16-08-2026-PRD-insan-devri.md`) ve 2026-08-18'de canlıda uçtan uca
   test edildi (5/5, bkz. en üst bölüm).**
   Hasta "yetkiliyle görüşmek istiyorum" deyince ajan susar, konuşmayı
   personel devralır. Kanal-bağımsız (`app/devri.py:gonder` — bugün yalnız
   WhatsApp), kelime listesi `kural.py:devir_istedi_mi` (LLM yok; kısa
   "insan"/"human" tek başına YOK — "insan gibi konuşuyorsun" tetiklemez).
   `kisiler.insan_devri_at` tek kolon: NULL = asistan cevaplar; dolu = susar.
   Kolon aynı zamanda K1 sayacı — personel panelden mesaj atınca now()
   tazelenir; 2 saat cevapsız kalınca `devri.nobetci` (doktor supervisor'ına
   kayıtlı, `DEVRI_NOBETCISI=0` ile kapanır, saat `DEVRI_OTOMATIK_SAAT`)
   devri düşürüp hastaya bilgi mesajı yollar, asistan döner. K2: mesai
   dışı devir talebine "pazartesi 09:00'den itibaren" eki (`ayarlar`
   tablosundan). Panel: hasta sayfasında cevap kutusu + Devral/Devri bitir
   düğmeleri + "İnsan devrede" rozeti; ana sayfada bekleyen devir sayacı.
   Telegram bildirimi BİLİNÇLİ YOK (kullanıcı kararı 2026-08-16): Telegram
   yalnız vendor'a giden teknik kanaldır (sağlık uyarıları, haftalık rapor),
   klinik işine karışmaz. PRD 4.6'daki Telegram maddesi bu kararla düşüldü.
   Rotalar: `POST /hastalar/{id}/mesaj|devri-baslat|devri-bitir`.
   Not: panel personeli gönderdiği mesaj "giden" kaydolur; ajan ile
   personel mesajı tabloda ayrılmaz (PRD şemayı tek kolonla sınırladı) —
   ayrım gerekirse ileride `kaynak` kolonu eklenir. Testler:
   `tests/test_devri.py` 15 yeşil (T1-T8 + K1/K2).

## Çalıştırma

```bash
docker compose up -d
set -a && source .env && set +a
.venv/bin/uvicorn app.main:app --port 8000
```

Panel `http://localhost:8000` · geliştirme girişi: `admin` / `.env`'deki `PANEL_PAROLA`
OpenWA dashboard `http://localhost:2785`

```bash
.venv/bin/python -m pytest        # 369 test, hiçbiri LLM çağırmaz (conftest anahtarları siler)
```

## Bilinmesi gerekenler

**Testler ayrı veritabanı kullanır** (`klinik_crm_test`). Bu kasıtlı: `conftest`
TRUNCATE atıyor, canlıya yönelseydi bir `pytest` komutu hasta kayıtlarını silerdi.
Başka bir makinede ilk koşudan önce:
`docker compose exec postgres createdb -U klinik klinik_crm_test`

**Hatırlatma nöbetçisi varsayılan olarak açık.** QR okutulunca gerçek hastalara
mesaj gitmeye başlar. Test ederken `.env`'e `HATIRLATMA_NOBETCISI=0`.

**Fiyatın tek kaynağı `hizmetler` tablosu.** `bilgi_tabani`'nda "fiyatlar"
kategorisi yok — iki kaynak olsaydı ajan hangi fiyatı söyleyeceğini bilemezdi.
Eski kurulumda bir kez `scripts/fiyat-goc.py` çalıştırılmalı.

**Kampanya duyuru göndermez**, yalnız cevaptaki fiyata yansır.
`test_kampanya_gonderim_yapmaz` bunu denetler — toplu mesaj yasağının kardeşi.

**Ajan konu dışına çıkmaz.** `SOUL.md` § Konu kilidi: klinikle ilgisi olmayan
soruda sabit ret cümlesi. Konu **içi** listesi de orada yazılı (otopark, ödeme,
ulaşım dahil) — kapsamı daraltırken hastanın bilmeye hakkı olan şeyleri kesme.
Bilgi tabanında olmayan klinik sorusu ret değil, "personelimiz size dönecek".

**Instagram randevu açmaz, hatırlatma göndermez.** Kapsam bilinçli dar; nedeni
`app/instagram.py` başındaki açıklamada ve README § Instagram kanalı'nda.
`test_bu_kanaldan_randevu_olusmaz` bunu her koşuda denetler. Kanal `.env`'de
`INSTAGRAM_KULLANICI` boşken tamamen kapalıdır.

**Toplu mesaj mimari olarak yasak.** Detay `README.md` § Toplu mesaj yasağı.
`test_toplu_gonderim_fonksiyonu_yok` bu kuralı her koşuda denetler — kasıtlıdır,
"gereksiz" diye silinmemeli.

**Hermes CLI tamamen kaldırıldı.** `app/ajan.py` artık `hermes -z` subprocess'i
çağırmıyor — kendi yazdığımız, framework'süz bir tool-calling döngüsü
doğrudan `/chat/completions`'a `tools=[...]` ile gidiyor (bkz. aşağıdaki iki
madde). `hermes-home/` klasöründe yalnız `SOUL.md` kaldı (ajanın kimliği);
`config.yaml` ve `skills/` silindi, artık gerekmiyorlar. `HERMES_HOME` env
değişkeni de kalktı.

**Ekonomik hedef: "100 mesajın 100'ü LLM'ye" değil.** `app/kural.py` hafif
yoldan da önce çalışan, tamamen LLM'siz bir katman: (1) bilgi tabanındaki bir
başlıkla `difflib.SequenceMatcher` ile net eşleşen soru (fiyat, çalışma saati,
adres) doğrudan cevaplanır, eşik `KURAL_BENZERLIK_ESIGI` (varsayılan 0.72);
(2) hatırlatmaya tek kelimelik "evet"/"iptal" cevabı, hastanın **tam bir**
bekleyen randevusu varsa, `araclar.arac_calistir` üzerinden aynı `/api/*`
uçlarını çağırarak LLM'siz onaylanır/iptal edilir. Belirsiz her durum (0 ya
da 2+ randevu, tanınmayan kelime, randevu sinyali taşıyan mesaj) `None`
döner ve sıradaki katmana (hafif yol, sonra tam ajan) düşer — üç katman da
"şüphede LLM'e" yönünde.

**Bilgi soruları için üç katman, en ucuzdan en pahalıya.** Sıralama
`app/main.py`'de: kural katmanı (LLM'siz) → hafif yol (araçsız ucuz LLM,
`app/hafif.py`) → tam ajan (tool-calling, `app/ajan.py`). Hafif yolun üç
kapısı (mesajdaki randevu sinyali, geçmişte randevu konuşulmuş olması,
modelin kendi `[RANDEVU]` işareti) değişmedi — hâlâ "şüphede tam ajana" yönünde.
API hatası olursa sessizce bir sonraki katmana düşer, hasta farkı görmez.
`.env`'de `HAFIF_YOL=0` ile hafif yol tamamen kapatılır.

**Sinyal listesinde `saat` ve `gün` bilerek yok.** "Çalışma saatleriniz nedir"
tam da hafif yolda (ya da artık kural katmanında) kalmasını istediğimiz soru.
Randevu bağlamı kelime listesiyle değil, geçmiş kapısıyla yakalanıyor.
Listeyi genişletirken bunu boz.

**Ajanın kabuk yetkisi yok.** Randevu işlemleri `app/araclar.py`'deki 7 araçla
sınırlı, tam ajan (`app/ajan.py`) bunları in-process Python fonksiyonu olarak
çağırıyor — MCP/JSON-RPC protokolü yok, ayrı bir subprocess/sunucu yok.
Araçlar mevcut `/api/*` uçlarını çağırıyor, iş mantığı orada; araç katmanı
yalnız aktarıyor. `tests/test_araclar.py` liste genişlemesini ve modülde
`subprocess`/`os.system`/`open(` gibi kabuk/dosya erişimi izlerinin olmadığını
denetliyor.

**Google Takvim davetli modeliyle çalışır.** Etkinlik kliniğin bağlı Google
hesabının takvimine yazılır, hekimin e-postası (`doktorlar.eposta`) **davetli**
olarak eklenir — hekim randevuyu kendi telefonundaki takvimde, kendi rengiyle
görür, hiçbir kurulum yapmaz. Ayrı takvim + ACL yolu seçilmedi çünkü Composio'nun
Takvim araçlarında `colorId` alanı YOK (2026-08-11'de dört araçta doğrulandı),
yani "her hekime bir Google rengi" planı zaten yapılamıyordu. Kanca
`crm.randevu_olustur`/`randevu_iptal` içinde, çağıranlarda değil: randevu iki
yoldan açılıyor (ajan + panel), ikisi de takvime düşmeli. `TAKVIM_KULLANICI` ya da
`COMPOSIO_API_KEY` boşsa takvim tamamen sessizdir. **Takvim hatası randevuyu
düşürmez**, yalnız log'a uyarı düşer. `google_event_id`'nin dolu olması yazmanın,
boşalması silmenin başarılı olduğunun kanıtıdır — kod başarısızlıkta alanı
değiştirmiyor.

**Doktora WhatsApp bildirimi artık varsayılan KAPALI.** Kullanıcının kararı: hekim
randevuyu takvimde görüyor, WhatsApp bildirimi istenmedi. `doktorlar.telefon`
panelde yalnız klinik kaydı; o alana numara yazmak mesaj göndermeye başlatmaz.
Açmak isteyen `.env`'e `DOKTORA_BILDIRIM=1` yazar. Kod ve KVKK kuralı duruyor:

**Doktora bildirim tek alıcı, panelden ayarlanmaz.** `app/bildirim.py` sabit
kural: yeni randevu → doktorun (telefonu kayıtlıysa) WhatsApp'ına haber gider.
Mesaj metninde hastanın serbest metin notu (`randevular.notlar`) hiç yok —
kilit ekranında görünebileceği için KVKK gereği çıkarıldı. `test_bildirim.py`
bunu ve tek-alıcı kısıtını denetliyor. `doktorlar.telefon` kolonu bu iş için
sonradan eklendi (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`).

**Durum etiketleri panelde relabel, DB'de değil.** `bekliyor/onayli/iptal`
DB'de aynı kalıyor; panelde "Planlandı/Teyit Edildi/İptal Edildi" görünüyor
(`durum_etiketi` Jinja filtresi, `app/main.py`). Daha ince durum (Teyit
Bekliyor, Geldi, Gelmedi) istenirse gerçek bir migration gerekir — kullanıcı
demo için bunu bilinçli olarak ertelendi dedi.

**Postgres 5434'te.** 5432/5433 makinede başka projelerde dolu.

**Python 3.13 gerekli** (kodda `X | None` var). Sistem `python3`'ü 3.9.

## Verilmiş kararlar — yeniden tartışılmayacak

| Karar | Gerekçe |
|---|---|
| `referans/crm-main.zip` (trycompai/crm) **kullanılmıyor** | B2B satış CRM'i; deal/pipeline domaini randevuya uymuyor, içinde ikinci bir ajan (Vercel eve) var, Vercel'e bağımlı. Kullanıcı onayladı. |
| WhatsApp = OpenWA + whatsapp-web.js | Baileys'ten düşük ban riski; webhook mimarisi her mesajı deterministik kaydediyor |
| Test ZAI/GLM, canlı OpenAI gpt-5.6-luna | Kullanıcının kararı; `.env`'de iki satır |
| Panel = FastAPI + HTMX tek servis | Ajan zaten Python (kendi in-process döngümüz); tek venv, tek systemd birimi |
| Hasta verisi kendi Postgres'imizde | KVKK; Composio'ya yalnız takvim/mail verisi gider |
| Grafiklerde tek hue (mavi) | Hepsi büyüklük gösteriyor, kimlik değil |

## Mimarinin kritik noktaları

**Çakışma doktor bazında.** İki hekim aynı saatte iki hastaya bakabilir, aynı hekim
bakamaz (`doktor_id IS NOT DISTINCT FROM`). Doktor tanımlı değilse sistem tek
hekimli klinik gibi çalışır — bu geriye uyumluluk kasıtlı.

**Ajan doktor seçmez.** "Farketmez" diyen hastada `doktor_id` gönderilmez, sistem
o saatte en az yüklü hekime dağıtır. Seçim kararlıdır (eşitlikte ada göre), ajan
iki kez sorunca fikir değiştirmez.

**Konuşma geçmişinin tek kaynağı Postgres.** Ajan her çağrıda son 10 görüşmeyi
mesaj geçmişine (`role: user/assistant`) koyar; kendi bir oturum/hafıza
mekanizması yok. İki yerde state tutmamak için.

**Ajanın söyleyebileceği her şey `.hermes.md`'de.** `bilgi_tabani` tablosundan
üretilir, panelden kaydedilince anında geçerli olur (restart gerekmez).

**İki ayrı yetki.** Panel cookie'si (personel) ve `X-Ic-Anahtar` (ajanın CRM'e
yazması). Biri diğerini açmaz — yönetici oturumu bile iç API'yi açmıyor.

## Dosya haritası

```
app/main.py       webhook + panel + iç API
app/crm.py        kişi, görüşme, randevu, doktor (çakışma kuralları burada)
app/kb.py         bilgi tabanı → .hermes.md
egitim/           ajan eğitim merkezi — vendor konsolu (yazarak-eğit + site kazıma + KB düzenle)
                  `uvicorn egitim.sunucu:app --port 8001`; müşteri paneli yalnız yazarak-eğit'i
                  çağırır (app/main.py `/egitim`). URL/tarama + KB düzenleme vendor'da.
app/kural.py      LLM'siz kural katmanı (bilgi tabanı eşleşmesi + hatırlatma cevabı)
app/hafif.py      bilgi soruları için araçsız, ucuz LLM çağrısı
app/ajan.py       tam ajan — tool-calling döngüsü (Hermes yok)
app/araclar.py    ajanın 7 randevu aracı, in-process (eski scripts/klinik-mcp.py)
app/openwa.py     WhatsApp istemcisi + HMAC doğrulama
app/hatirlatma.py randevu hatırlatmaları + giden mesaj kilitleri
app/instagram.py  Instagram DM — yalnız bilgilendirme, yoklamalı
app/hizmet.py     fiyat listesi + kampanyalar (gönderim YOK)
app/static/       panel.css, panel.js (tema + mobil çekmece)
app/kullanici.py  kullanıcılar, parolalar, işlem izi
app/saglik.py     bağlantı nöbetçisi (Composio + WhatsApp)
app/iyilestirme.py  salt-okunur öneri taraması (bkz. aşağı) — panelde /iyilestirme
app/bildirim.py   doktora yeni randevu bildirimi (WhatsApp, tek alıcı, VARSAYILAN KAPALI)
app/gtakvim.py    Google Takvim — randevu → etkinlik, hekim davetli, iptalde silinir
hermes-home/SOUL.md  ajanın kimliği (bu klasöre özel)
tests/            369 test, LLM'siz
scripts/          kurulum, vps-deploy, systemd, nginx, yedekleme
scripts/demo-veri.py  satış demosu için DemoDent verisi (idempotent)
```

## Son doğrulama — Hermes kaldırma + kural katmanı (2026-08-06)

Bu doğrulama pytest üzerinden yapıldı, canlı WhatsApp turu **denenmedi** —
bir sonraki oturum QR okutulduktan sonra en az bir gerçek mesajla üç katmanı
(kural → hafif → tam ajan) canlıda doğrulamalı.

- 323 test yeşil (291 eskisi + `test_araclar.py`, `test_kural.py`, `test_ajan.py`,
  `test_iyilestirme.py`, `test_bildirim.py`, `test_panel.py`'ye eklenen 2 rota testi)
- `scripts/demo-veri.py` gerçek test DB'sinde iki kez çalıştırıldı: ilk seferde
  4 doktor + 4 hizmet + 3 bilgi kaydı eklendi, ikinci seferde hepsi "zaten var"
  diyerek atlandı (idempotent doğrulandı)
- `app.main` gerçek env değişkenleriyle sorunsuz import ediliyor
- `test_bu_kanaldan_randevu_olusmaz`, `test_toplu_gonderim_fonksiyonu_yok`,
  `test_kampanya_gonderim_yapmaz` gibi mimari kısıt testleri hâlâ geçiyor —
  Hermes kaldırma bu sınırları bozmadı
- Tool-calling döngüsü sahte `httpx.post` ile test edildi: tool_call → tool
  sonucu → düz metin akışı doğru, `AJAN_MAX_TUR` aşılınca `CevapUretilemedi`
  fırlatıyor (sonsuz döngü koruması)
- Kural katmanı testleri: tam/yazım-hatalı eşleşme LLM'siz cevaplanıyor,
  alakasız/uzun/randevu-sinyalli mesaj `None` dönüp bir sonraki katmana düşüyor;
  hatırlatma evet/iptal yalnız tam bir bekleyen randevu varken LLM'siz işleniyor
- İyileştirme paneli: gerçek veriyle `/iyilestirme` render edildi (TestClient),
  bilgi tabanı boşluğu ve tekrarlanan soru satırları doğru göründü; sayfa
  yönetici → 200, personel → 403

## Önceki doğrulama — Hermes'li dönem (2026-08-06, canlı denendi)

- Ajan kabuksuz çalışıyor: doktor seçimi, uygunluk, randevu yazma ve iptal
  `terminal` kapalıyken MCP araçlarıyla yürüdü
- Hafif yol: çalışma saati, implant süresi ve otopark soruları 2.210 token'da
  doğru cevaplandı; konu dışı soru orada da reddedildi, "randevu almak
  istiyorum" tam ajana devredildi
- Panel 9 sayfa 200 dönüyor, rol ayrımı tutuyor (personel → 403)
- Fiyat/kampanya panelden kaydedilince ajan yeni fiyatı söylüyor
- Ajan konu dışı soruya sabit ret cümlesi veriyor, konu içi soruyu cevaplıyor
- Ajan bilgi tabanından cevap veriyor, teşhis/ilaç sorularını reddediyor
- Aynı saate 3 hasta → 3 farklı hekim; 4. → "müsait doktor yok"
- Randevu açılınca 24s + 1s hatırlatma planlanıyor; iptalde düşüyor
- Başkasının numarasıyla iptal denemesi → 403
