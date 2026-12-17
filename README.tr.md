# deli

**deli** ile tek bir URL’yi, bir hedef listesini, Postman koleksiyonunu veya JMeter planını test edin. Yükü web portalından ayarlayın, yanıt sürelerini canlı izleyin ve sonuçları çevrimdışı açılan HTML raporunda inceleyin. Aynı test motorunu terminalden ve CI işlerinde de kullanabilirsiniz.

[Türkçe](README.tr.md) · [English](README.md) · [AppImage](#taşınabilir-linux-appimage) · [Hızlı başlangıç](#hızlı-başlangıç) · [CLI](#cli-referansı)

![Türkçe test merkezi, üç yerel URL için özel yük profili ve canlı ölçümler](docs/screenshots/portal-tr.png)

## Özellikler

| İşlem | Seçenekler |
|---|---|
| Hedef seçme | Tek URL, satır başına bir adres içeren TXT dosyası, Postman v2.1 veya JMeter JMX |
| İstek hazırlama | HTTP yöntemi, başlıklar, sorgu, gövde, kimlik doğrulama, CSV veya JSON verisi |
| Yanıt doğrulama | HTTP durum kodu, metin ve JSON alanları, P95, P99 ve hata oranı eşikleri |
| Yükü yönetme | Dokuz yük profili, sürüklenebilir aşamalar ve kademeli stres testleri |
| Sonuçları inceleme | Canlı grafikler, iki testi karşılaştırma, HTML, JSON, JUnit XML ve CSV |
| Tekrarlama | Yerel projeler, zamanlama, CI örnekleri ve isteğe bağlı Slack, Teams veya e-posta bildirimleri |

## Yasal ve sorumlu kullanım

**Yalnızca yasal hedeflerde kullanın.** Yük veya stres testlerini **yalnızca** sahibi olduğunuz veya sahibinden **açık yazılı izin** aldığınız sistemler, API'ler veya kaynaklara karşı çalıştırın. İzinsiz test, bilgisayar suistimali yasalarına (örn. ulusal karşılıklar), kullanım koşullarına aykırılık ve hizmet reddi / kötüye kullanım sayılabilir.

- **Sorumluluk:** Bu aracı nerede ve nasıl kullandığınızdan yalnızca siz sorumlusunuz. Geliştiriciler ve katkıda bulunanlar, kötüye kullanım, zarar veya hukuki sonuçlar için hiçbir sorumluluk kabul etmez.
- **Yasal zorunluluklar:** Yetkili olduğunuz ülkedeki tüm geçerli yasalara (ceza, hukuk, sözleşme) uyun. Üçüncü taraf veya canlı sistemleri test etmeden önce yazılı izin alın. İzin verilmeyen sistemlere kullanılamazlık veya zarar vermeyin.
- **Uyarı:** Araç yüksek istek hacmi üretebilir. İzinsiz kullanım (örn. yetkisiz sistemlere karşı) hukuki işlem, hesap kapatma veya tazminat sorumluluğuna yol açabilir. Yalnızca meşru kapasite planlama, performans doğrulama ve yetkili penetrasyon testi için kullanın.
- **Garanti yok:** Yazılım "olduğu gibi" sunulur; garanti verilmez. Bkz. [Lisans](LICENSE).

---

## Taşınabilir Linux AppImage

Hazır `.AppImage` dosyasını aynı işlemci mimarisine sahip, glibc kullanan bir Linux bilgisayara kopyalayın. Python, çalışma bağımlılıkları, portal ve çevrimdışı rapor grafikleri pakete dahildir. Portal için sistemde bir web tarayıcısı gerekir. FUSE kullanılamıyorsa paket kendini geçici bir dizine çıkarır.

```bash
chmod +x deli-1.0.0-x86_64.AppImage
./deli-1.0.0-x86_64.AppImage           # Web portalı
./deli-1.0.0-x86_64.AppImage --help    # CLI seçenekleri
```

Çalıştırma izni verdikten sonra dosyayı çift tıklayarak da açabilirsiniz. Aşağıdaki komutlarda `deli` yerine AppImage yolunu kullanın. CLI dosya yolları komutu verdiğiniz dizine göredir.

Portal projeleri, zamanlamalar ve raporlar varsayılan olarak `~/.local/share/deli/webgui/` altında tutulur. `XDG_DATA_HOME` veya `DELI_WORKSPACE` tanımlıysa bu konum değişir. Verileri de taşımak için uygulama kapalıyken çalışma dizininin tamamını kopyalayın. Örneğin USB bellekteki çalışma alanını `DELI_WORKSPACE="$PWD/veriler" ./deli-1.0.0-x86_64.AppImage` ile açabilirsiniz. Mevcut projeler ve test geçmişi derlemeye dahil edilmez.

### AppImage oluşturma

Linux x86_64 veya aarch64 üzerinde proje kökünden `make appimage` ya da `./scripts/build-appimage.sh` çalıştırın. Her mimari için o mimaride derleyin. Derleme makinesinde Bash, uv, curl, tar, temel GNU araçları, C derleyicisi ve ilk derlemede internet erişimi gerekir. Betik taşınabilir CPython 3.13 ve uygulama bağımlılıklarını hazırlar, uruntime dosyasının SHA-256 özetini doğrular ve açılışı sınar.

```bash
make appimage
(cd dist && sha256sum -c deli-*.AppImage.sha256)
```

`dist/` dizinindeki tek `.AppImage` dosyasını dağıtmanız yeterlidir. Yanındaki `.sha256` dosyası aktarım sonrası doğrulama içindir.

## Kaynaktan çalıştırma gereksinimleri

- Python 3.11+
- Postman Collection v2.1 (JSON dışa aktarma) — yalnızca `-c` kullanıldığında

---

## Kurulum

```bash
# Proje kökünden
pip install -e .

# Veya requirements ile
pip install -r requirements.txt && pip install -e .

# Sanal ortam kullanarak (önerilen)
python3 -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows
pip install -e .
```

---

## Web portalı ve doğrudan URL testi

```bash
deli --webgui
```

Portal tarayıcıda açılır. Gerekirse terminaldeki `http://127.0.0.1:…` adresini açın. Portal yalnızca bu bilgisayarda dinler. Kapatmak için terminalde Ctrl+C kullanın.

- Üst çubuktaki **🇹🇷 TR** ve **🇬🇧 EN** düğmeleriyle test sürerken de dil değiştirebilirsiniz. Raporlar seçtiğiniz dilde açılır.
- **URL** sekmesinde HTTP veya HTTPS adresini girin. Yerel bir deneme için **Yerel örneği yükle** ve ardından **Testi başlat** seçeneğini kullanın.
- **Postman** ve **JMeter** sekmelerinde koleksiyon veya JMX dosyası seçin. Değişkenleri her satıra bir `ANAHTAR=değer` gelecek şekilde yazın. Postman ortam dosyası da yükleyebilirsiniz.
- Yük ve stres testlerini formdan veya YAML ile yapılandırın. Dosya hedeflerinde **Doğrulama** seçeneği beş kullanıcıyla birer tur çalışır. Portal aynı anda bir test çalıştırır. Canlı ölçümlerde stres testinin istek toplamı tüm aşamaları, hız, hata oranı ve P95 ise güncel aşamayı kapsar.
- **Raporlar** ekranında portal geçmişini arayın, etkileşimli HTML raporunu açın veya HTML, JSON ve JUnit XML dosyalarını indirin. Yük ve doğrulama testlerinde ham örnekler de bulunur. Karşılaştırma, CSV ve yazdırma seçenekleri HTML raporundadır.

Kaydedilmeyen proje dosyaları geçicidir. Raporlar çalışma dizininde `reports/webgui/` altında her test için ayrı kaydedilir. Raporlar hedef bilgileri içerebilir. Yalnızca güvendiğiniz dosyaları ve test izniniz olan hedefleri kullanın.

Tek bir URL için CLI üzerinden GET yük testi de çalıştırabilirsiniz. Postman, JMeter veya YAML dosyası gerekmez.

```bash
deli --url http://127.0.0.1:8080/health --users 2 --duration 10 -o health.html
```

### Dosyadan birden fazla URL yükleme

**URL → URL listesi yükle** ile [örnek dosya](examples/targets.txt) biçiminde bir UTF-8 TXT dosyası seçin. Her satıra bir HTTP veya HTTPS adresi yazın. Boş satırlar ve `#` ile başlayan yorumlar atlanır. Geçersiz satırlar düzeltilmeden test başlamaz. **Kaldır** ile tek URL girişine dönebilirsiniz.

Her sanal kullanıcı bir turda tüm adresleri dosya sırasıyla ziyaret eder. Tekrarlanan satırlar korunur. Süre sınırı dolarsa son tur yarıda kalabilir. Yöntem, gövde, başlıklar ve kimlik bilgileri tüm hedefler için ortaktır. Kimlik doğrulama kullanmadan önce listedeki tüm adresleri kontrol edin. Dosya, projeyi kaydettiğinizde projenin parçası olur.

```bash
deli --url-file examples/targets.txt --users 2 --iterations 1 --duration 30
```

## HTTP editörü ve veriyle test

**HTTP isteği ve kimlik doğrulama** bölümünde yöntemi, gövdeyi, satır başına bir başlığı ve sorgu parametrelerini düzenleyin. **Veri ve yanıt kontrolleri** bölümünden UTF-8 CSV veya nesne dizisi içeren JSON seçebilirsiniz. Sütun adlarını `{{id}}` biçiminde kullanın. JMeter değişkenleri `${id}` biçimini de destekler. Her sanal kullanıcı yeni tura başladığında paylaşılan listeden sıradaki satırı alır. Son satırdan sonra başa dönülür.

```bash
deli --url http://127.0.0.1:8080/items --method POST \
  --header 'Content-Type: application/json' --query 'lang=tr' \
  --body '{"id":{{id}}}' --data-file items.csv \
  --expect-status 201 --expect-text created --expect-json 'result.active=true' \
  --users 2 --iterations 1 --fail-on-error
```

`items.csv` dosyasının ilk satırına `id`, sonraki satırlara birer sayı yazın. Metin yerleştirme ham olarak yapılır. JSON değerlerinin tırnaklarına dikkat edin. `--expect-json` tekrar edilebilir ve `data.0.name="demo"` gibi yolları destekler. Belirlenen durum kodu varsayılan 200–399 aralığının yerini alır. Yanıt kontrolleri plandaki her isteğe uygulanır.

URL modunda `--auth bearer|basic|api-key|oauth2` ile `--secret-env DELI_SECRET_API` kullanabilirsiniz. Basic ve OAuth için `--auth-user`, OAuth 2.0 istemci kimlik bilgileri akışı için ayrıca `--token-url` ve gerekirse `--scope` verin. API anahtarının varsayılan başlığı `X-API-Key`, değiştirmek için `--api-key-header` kullanın. Doğrudan `--auth-secret` komut geçmişinde görünebilir. Kayıtlı projelerde ortam değişkeni kullanın.

### Yük profilleri ve analiz

| Senaryo | Davranış |
|---|---|
| `step` | `--step-seconds` aralıklarla `--step-users` kadar artar, `--users` sınırında kalır. |
| `wave` | Bir kullanıcı ile üst sınır arasında gidip gelir. Yarım dalganın süresini `--step-seconds` belirler. |
| `soak` | Seçilen kullanıcı sayısını uzun bir `--duration` boyunca korur. |
| `recovery` | Sürenin ilk %25’inde bir kullanıcı, %25–65 arasında tam yük, ardından bir kullanıcı çalışır. İlk hatasız saniyede P95 başlangıçtaki en yüksek saniyelik P95’in %110'una düştüğünde toparlanma kaydedilir. Yetersiz veride değer boş kalır. |
| `rps` | `--rps` toplam istek başlatma hızını hedefler. Kullanıcı sayısı ve gecikme ulaşılabilir hızı sınırlar. |
| `custom` | `--stages '5:1,10:3,5:1'` sırasıyla 5, 10 ve 5 saniyelik aşamalar oluşturur. Portalda sütunları sürükleyin. Süre ve en yüksek kullanıcı sayısı aşamalardan hesaplanır. |

YAML karşılıkları `step_seconds`, `step_users`, `rps` ve `stages`. Değişken aşamalarda `iterations: 0` kullanın. **Raporlar** ekranında iki yük veya iki stres raporunu karşılaştırabilirsiniz. **Analiz** başarı oranını, gecikmeyi ve eşik aşımlarını özetler. **Sil** seçeneğinden sonra aynı satırda **Kalıcı olarak sil** veya **Vazgeç** düğmesine basın. Proje ve plan korunur.

**Raporlar** ekranında önceki ve sonraki testi seçip **Karşılaştır** düğmesine basın. Bu örnekte süre ve kullanıcı sayısı değişti. Bir kod değişikliğinin etkisini ölçmek için iki çalışmada da aynı hedef listesini ve yük profilini kullanın.

![Yerel test geçmişinde iki çalışmanın istek hızı, hata oranı ve gecikme karşılaştırması](docs/screenshots/history-tr.png)

### Projeler, zamanlama ve CI/CD

Formda proje adını yazıp **Kaydet** düğmesine basın. **Projeler** ekranında düzenleme, çalıştırma, JSON indirme ve zamanlama seçenekleri bulunur. Normal test yüklemeleri geçicidir. Kaydedilen projelerde form ve dosya içerikleri yerel SQLite veritabanında açık metin olarak saklanır. Başlık, URL, ortam dosyası veya veri satırlarına gizli bilgi koymayın. Projeyi güncellemek bekleyen planlarını kaldırır. Kayıtlar varsayılan olarak `reports/webgui/` altındadır. Farklı bir dizin için `DELI_WORKSPACE` tanımlayın.

```bash
deli workspace save health examples/ci/project.json
deli workspace list
deli workspace run health
deli workspace history
deli workspace compare onceki.json sonraki.json
deli workspace schedule health 2030-01-01T10:00 --period 86400
deli workspace scheduler
```

Yerel saat kullanılır. `--period` verilmezse test bir kez çalışır. Tekrar seçenekleri saniye cinsinden 3600, 86400 ve 604800. Portal veya CLI zamanlayıcısının açık olması gerekir. Kaçırılan tekrarlar ilk fırsatta tek çalışmaya indirilir. `deli workspace cancel ID` planı iptal eder. `deli workspace delete TEST_ID` raporu onaysız siler.

**Bildirimler ve CI/CD** seçeneklerinin etkinleşmesi için portalı açmadan önce `DELI_SLACK_URL`, `DELI_TEAMS_URL` veya e-posta için `DELI_SMTP_HOST`, `DELI_SMTP_FROM`, `DELI_SMTP_TO` tanımlayın. SMTP, STARTTLS ve varsayılan olarak 587 numaralı portu kullanır. Gerekirse `DELI_SMTP_PORT`, `DELI_SMTP_USER`, `DELI_SMTP_PASSWORD` tanımlayın. CLI örneği `--notify slack,teams,email`. Kanalları açıkça seçtiğinizde raporun sayısal özeti gönderilir. Bildirim hatası test sonucunu değiştirmez.

[GitHub Actions](examples/ci/github-actions.yml) ve [GitLab CI](examples/ci/gitlab-ci.yml) şablonlarında önce kendi test servisinizi başlatın. [Örnek proje](examples/ci/project.json) yerel `/health` yolunu bekler. `fail` etkin olduğunda başarısız yük veya stres kontrolü çıkış kodu 2 üretir. CI çıktısına yalnızca gereken raporları ekleyin.

## Hızlı başlangıç

1. AppImage dosyasını açın veya kurulumdan sonra `deli --webgui` çalıştırın.
2. **Yerel örneği yükle** düğmesine basın. Portal kendi bilgisayarınızdaki `127.0.0.1` adresini ve o oturuma ait portu doldurur.
3. **Testi başlat** ile iki sanal kullanıcıyı 10 saniye çalıştırın. **Raporu aç** ile sonuçları inceleyin.

Üstteki ekran görüntüsünü yeniden oluşturmak için örnek adresi üç satır halinde `demo.txt` dosyasına yazın. Her satırda `/demo` yolunun sonuna sırasıyla `?item=1`, `?item=2` ve `?item=3` ekleyin. **URL listesi yükle** ile dosyayı seçin. **Özel profil** alanına `2:1,2:3,2:5,2:2,2:4,2:6,2:2,3:1` yazın. Her çift, aşamanın saniye cinsinden süresini ve sanal kullanıcı sayısını belirler.

### Postman collection ile yük testi

API akışınız Postman'de tanımlıysa collection'ı YAML config ile birlikte verin:

```bash
deli -c path/to/collection.json -f config.yaml -o report.html
```

`{{base_url}}` gibi değişkenleri dosyayı düzenlemeden geçersiz kılmak için `-e` kullanın. Çok sayıda değişken için Postman Environment dosyası yükleyin (`-E`); `-e` dosyadaki değerleri geçersiz kılar.

### Postman olmadan tek URL (`-m`)

Yalnızca bir endpoint'i test etmek için:

```bash
deli -m https://api.example.com/health -f config.yaml -o report.html
```

`-f` olmadan da çalıştırabilirsiniz (varsayılan: 10 kullanıcı, 60 sn, `constant`):

```bash
deli -m https://httpbin.org/get -o report.html --users 100 --duration 30 --scenario gradual --ramp-up 10
```

### Collection doğrulama (`--smoke-test`)

Tam yük testinden önce collection ve ortam değişkenlerinin doğru çözüldüğünü doğrulayın:

```bash
deli -c collection.json -E staging.postman_environment.json --smoke-test -o smoke_report.html
```

5 kullanıcı, kullanıcı başına bir iterasyon — hızlı bağlantı ve yanıt kontrolü.

### Stres testi (`-s`)

SLA eşiği aşılana kadar fazlı ramp ile kapasite sınırını bulun:

```bash
deli -s -f stress_config.yaml -c collection.json -o stress_report.html
```

### Önerilen test akışı

| Adım | Amaç | Örnek |
|------|------|-------|
| 1. Smoke | Endpoint'lerin yanıt verdiğini doğrula | `deli -c collection.json --smoke-test -o smoke.html` |
| 2. Baseline | Normal trafik altında performans ölç | `deli -f examples/config_load_baseline.yaml -c collection.json -o baseline.html` |
| 3. Spike / soak | Ani yük ve dayanıklılık | `deli -f examples/config_spike.yaml -c collection.json -o spike.html` |
| 4. Stres | Kapasite sınırını bul | `deli -s -f stress_config.yaml -c collection.json -o stress.html` |

Hazır config'ler için [examples/](examples/) dizinine ve [examples/README.md](examples/README.md) dosyasına bakın.

---

## CLI referansı

| Seçenek | Kısa | Açıklama |
|--------|------|----------|
| **--collection** | **-c** | Postman Collection v2.1 JSON |
| **--jmeter** | **-j** | JMeter JMX |
| **--config** | **-f** | YAML config yolu (yük testinde isteğe bağlı: atlanıp --users, --duration vb. kullanılabilir; stres testinde zorunlu) |
| **--output** | **-o** | Rapor çıktı yolu (dosya veya dizin). Varsayılan: `report.html` (yük) veya `stress_report.html` (stres) |
| **--env** | **-e** | Collection ortam değişkeni: `KEY=VALUE`. Tekrarlanabilir. Environment dosyasını geçersiz kılar. Yalnızca `-c` ile |
| **--environment** | **-E** | Postman Environment JSON yolu. `-c` ile kullanılır; `-e` dosya değerlerini geçersiz kılar |
| **--webgui** | | Yerel web portalını açar. Tek başına kullanın. |
| **--url**, **--manual-url** | **-m** | Tek bir HTTP veya HTTPS adresi |
| **--url-file** | | Her satırda bir URL bulunan UTF-8 dosyası |
| **--method**, **--header**, **--query**, **--body** | | HTTP isteğini düzenle. Varsayılan yöntem GET. |
| **--auth**, **--secret-env** | | Kimlik doğrulama türü ve gizli değeri içeren ortam değişkeni |
| **--data-file** | | Her turda bir CSV satırı veya JSON nesnesi kullan |
| **--expect-status**, **--expect-text**, **--expect-json** | | Yanıtı doğrula |
| **--notify** | | Bildirim kanalları, örneğin `slack,email` |
| **--stress** | **-s** | Stres testi için `-f` ile YAML dosyasını belirt |
| **--smoke-test** | | Postman veya JMeter planını beş kullanıcıyla bir tur doğrula |
| **--no-live** | | Canlı Rich panelini kapatır (headless; CI/Docker için uygun) |
| **--junit** | | JUnit XML raporunu da PATH'e yazar (CI: Jenkins, GitLab vb.) |
| **--json** | | JSON raporunu da PATH'e yazar (makine okunabilir metrikler) |
| **--fail-on-error** | | Başarısız yük veya stres kontrolünde raporları yazdıktan sonra 2 koduyla çık |
| **--version** | **-v** | Sürümü gösterir ve çıkar |

**Config geçersiz kılmaları** (`-f` YAML'daki değerleri verildiğinde geçersiz kılar):

| Seçenek | Açıklama |
|--------|----------|
| **--users** | Sanal kullanıcı sayısı |
| **--duration** | Test süresi (saniye) |
| **--ramp-up** | Ramp-up süresi (saniye) |
| **--scenario** | `constant`, `gradual`, `spike`, `step`, `wave`, `soak`, `recovery`, `rps`, `custom` |
| **--think-time** | İstekler arası bekleme (ms) |
| **--iterations** | Kullanıcı başına döngü (0 = süreye göre) |
| **--spike-users**, **--spike-duration** | Spike senaryosunda ek kullanıcı ve süre |
| **--sla-p95**, **--sla-p99**, **--sla-error-rate** | SLA eşikleri |

---

## Kullanım örnekleri

Aşağıdaki bölümler yaygın görevleri uçtan uca açıklar: komutun ne yaptığı, ne zaman kullanılacağı ve raporda nelere bakılacağı.

### 1. Postman collection ile yük testi (temel)

**Ne zaman:** API akışınız Postman'de tanımlı ve collection'daki tüm isteklere karşı tekrarlanabilir yük uygulamak istiyorsunuz.

**Temel çalıştırma** — config kullanıcı, süre ve senaryoyu belirler; varsayılan çıktı bulunduğunuz dizinde `report.html`:

```bash
deli -c path/to/collection.json -f config.yaml
```

**Belirli rapor dosyası:**

```bash
deli -c path/to/collection.json -f config.yaml -o report.html
```

**Rapor dizini** — `-o` bir klasöre işaret ederse `deli` içinde `report.html` oluşturur (tarihli çalıştırmalar için uygun):

```bash
deli -c path/to/collection.json -f config.yaml -o ./reports/2026-06-17/
```

**Boşluk içeren yol** — collection yolunu tırnak içine alın:

```bash
deli -c "/home/user/Downloads/My API.postman_collection.json" -f config.yaml -o report.html
```

**Depodaki örnek** — kendi collection'ınız olmadan denemek için:

```bash
deli -c examples/sample_collection.json -f examples/config_smoke.yaml -o report_smoke.html --no-live
```

**Raporda kontrol edilecekler:** Test Kararı (SLA varsa geçti/kaldı), zaman içinde TPS, P95/P99 gecikme, endpoint tablosu (P95 sütununa tıklayarak en yavaş rotaları bulun), SLA ihlal listesi.

---

### 2. Ortam değişkenleri (`-e`) ve environment dosyası (`-E`)

**Ne zaman:** Collection `{{base_url}}`, `{{api_key}}` gibi Postman değişkenleri kullanıyor ve her çalıştırmada farklı hedefe yönlendirmek istiyorsunuz.

**Tek değişken:**

```bash
deli -c collection.json -f config.yaml -e base_url=https://api.example.com -o report.html
```

**Birden fazla değişken:**

```bash
deli -c collection.json -f config.yaml \
  -e base_url=https://staging.example.com \
  -e api_key=secret123 \
  -e timeout=5000 \
  -o report.html
```

**Postman Environment dosyası** — dışa aktarılmış ortam dosyasındaki tüm değişkenleri yükleyin; belirli anahtarları `-e` ile geçersiz kılın:

```bash
deli -c collection.json \
  -E staging.postman_environment.json \
  -e base_url=https://hotfix.example.com \
  -f config.yaml \
  -o report.html
```

**Not:** `-e` ile verilen gizliler işlem listelerinde görünebilir; üretim pipeline'larında kısıtlı izinli environment dosyalarını tercih edin.

---

### 3. Collection smoke testi (`--smoke-test`)

**Ne zaman:** Collection dışa aktarıldıktan sonra, ortam değişkenleri değiştiğinde veya uzun soak testinden önce — tüm isteklerin çözüldüğünü ve yanıt döndüğünü hızlıca doğrulamak için.

```bash
deli -c collection.json -E staging.postman_environment.json --smoke-test -o smoke_report.html
```

5 sanal kullanıcı, kullanıcı başına bir iterasyon. Hatalar terminalde ve `smoke_report.html` içinde hemen görünür. CI ile birlikte:

```bash
deli -c collection.json --smoke-test -o smoke_report.html --junit ci/smoke.xml --no-live
```

---

### 4. Config geçersiz kılmaları (komut satırı)

**Ne zaman:** Paylaşılan bir YAML config'iniz var ancak tek bir çalıştırma için kullanıcı sayısı, süre veya senaryoyu dosyayı kopyalamadan değiştirmek istiyorsunuz.

CLI bayrakları `-f` YAML'daki eşleşen anahtarları geçersiz kılar. Staging'de tek seferlik 80 kullanıcı örneği:

```bash
deli -m https://api.example.com/health -f config.yaml -o report.html --users 80 --no-live
```

**Süreyi 2 dakikaya çıkarma:**

```bash
deli -c collection.json -f config.yaml -o report.html --duration 120 --no-live
```

**Kademeli ramp senaryosu:**

```bash
deli -m https://httpbin.org/get -f config.yaml -o report.html --scenario gradual --ramp-up 30 --no-live
```

**Config dosyası olmadan** — tüm parametreler komut satırında (varsayılan: 10 kullanıcı, 60 sn, `constant`):

```bash
deli -m https://httpbin.org/get -o report.html --users 5 --duration 10 --no-live
deli -c collection.json -o report.html --users 20 --duration 30 --scenario gradual --ramp-up 15 --no-live
```

**SLA komut satırından:**

```bash
deli -c collection.json -f config.yaml -o report.html \
  --sla-p95 400 --sla-p99 800 --sla-error-rate 0.5
```

---

### 5. Headless mod (`--no-live`)

**Ne zaman:** CI runner, Docker, cron veya TTY olmayan ortamlar. Canlı Rich paneli kapatılır; metrikler saniyede bir stdout'a yazılır.

```bash
deli -c collection.json -f config.yaml -o report.html --no-live
```

Tipik CI adımı:

```bash
deli -c collection.json -f examples/config_smoke.yaml \
  -o report.html \
  --junit test-results/deli.xml \
  --json test-results/deli.json \
  --no-live
```

JUnit SLA ihlallerini başarısız test olarak işaretler; JSON özel kapılar veya panolar için kullanılabilir.

---

### 6. Yük senaryoları (config)

Her senaryo farklı bir performans sorusunu yanıtlar. Tekrarlanabilir çalıştırmalar için senaryo başına ayrı YAML dosyası kullanın.

#### Sabit yük (constant)

**Soru:** Sistem sabit eşzamanlılık altında nasıl davranıyor?

```yaml
# config_constant.yaml
users: 20
ramp_up_seconds: 5
duration_seconds: 120
iterations: 0
think_time_ms: 100
scenario: constant
```

```bash
deli -c collection.json -f config_constant.yaml -o report_constant.html
```

#### Kademeli ramp (gradual)

**Soru:** Trafik yumuşak artırıldığında başlangıçta gecikme sıçraması oluyor mu?

```yaml
# config_gradual.yaml
users: 50
ramp_up_seconds: 60
duration_seconds: 180
iterations: 0
think_time_ms: 50
scenario: gradual
```

```bash
deli -c collection.json -f config_gradual.yaml -o report_gradual.html
```

#### Spike

**Soru:** Ani trafik artışında (flaş satış, viral olay) ne oluyor ve sistem toparlanıyor mu?

```yaml
# config_spike.yaml
users: 10
ramp_up_seconds: 20
duration_seconds: 120
think_time_ms: 100
scenario: spike
spike_users: 40
spike_duration_seconds: 15
```

```bash
deli -c collection.json -f config_spike.yaml -o report_spike.html
```

Spike penceresinde etkin eşzamanlılık `users + spike_users` (bu örnekte 50).

#### SLA doğrulama

**Soru:** Çalıştırma SLO'larımızı karşıladı mı? İhlaller rapor kararında listelenir.

```yaml
# config_with_sla.yaml
users: 30
ramp_up_seconds: 10
duration_seconds: 60
think_time_ms: 100
scenario: constant
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
```

```bash
deli -c collection.json -f config_with_sla.yaml -o report_sla.html
```

#### `examples/` dizinindeki hazır config'ler

| Dosya | Amaç |
|-------|------|
| `config_smoke.yaml` | Minimal yük; deploy sonrası hızlı kontrol |
| `config_load_baseline.yaml` | Normal beklenen trafik; regresyon tabanı |
| `config_load_stress.yaml` | Kapasiteye doğru ağır sabit yük |
| `config_spike.yaml` | Ani trafik artışı |
| `config_soak.yaml` | Uzun dayanıklılık; sızıntı ve bozulma |
| `config_ramp_gradual.yaml` | 0'dan hedef kullanıcıya yumuşak ramp |

```bash
deli -f examples/config_load_baseline.yaml -c examples/sample_collection.json -o report_baseline.html --no-live
```

Detaylı tablo ve komutlar için [examples/README.md](examples/README.md) dosyasına bakın.

---

### 7. Manuel URL modu (`-m`) — Postman kullanmadan tek URL

**Ne zaman:** Hızlı sağlık kontrolü veya tek endpoint verim testi; Postman collection tutmaya gerek yok.

```bash
deli -m https://api.example.com/health -f config.yaml -o report.html
```

**Aynı hostta farklı path:**

```bash
deli -m https://api.example.com/v1/users -f config.yaml -o report_manual.html
```

**Headless tek URL benchmark:**

```bash
deli -m https://httpbin.org/get -f config.yaml -o report.html --no-live
```

Her çalışmada `-m`, `--url-file`, `-c` veya `-j` seçeneklerinden birini kullanın.

---

### 8. Stres testi (`-s`) — Ayrı mod, ayrı config

**Ne zaman:** Maksimum sürdürülebilir yükü veya gecikme/hata SLO'larının aşıldığı noktayı bulmak gerekiyor. Stres modu yük testinden ayrıdır: farklı config şeması, fazlı ramp, ihlalde otomatik durma.

Stres testi için **`-s`** ve **stres'e özel YAML** gerekir. Hedef **`-c`** (Postman) veya **`-m`** (manuel URL) ile verilir.

**Postman hedefi:**

```bash
deli -s -f stress_config.yaml -c collection.json -o stress_report.html
```

**Manuel URL hedefi:**

```bash
deli -s -f stress_config.yaml -m https://api.example.com/health -o stress_report.html
```

**Çıktı dizini:**

```bash
deli -s -f stress_config.yaml -c collection.json -o ./stress_results/
```

**Headless stres çalıştırması:**

```bash
deli -s -f stress_config.yaml -c collection.json -o stress_report.html --no-live
```

**Stres raporunda ek KPI'lar:** Kırılma Noktası, Maksimum Sürdürülebilir Yük, faz sonuçları tablosu.

---

### 9. Stres senaryoları

**Linear overload** — Kullanıcı sayısı kademeli artar; SLA aşılınca test durur. P95 veya hata oranının bozulduğu yük seviyesini bulur.

```yaml
# stress_linear.yaml
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
sla_timeout_rate_pct: 5.0
initial_users: 5
step_users: 5
step_interval_seconds: 30
max_users: 200
think_time_ms: 0
scenario: linear_overload
```

```bash
deli -s -f stress_linear.yaml -c collection.json -o stress_linear.html
```

**Spike stress** — `spike_hold_seconds` boyunca yüksek eşzamanlılık; ani yük patlaması davranışını test eder.

```yaml
# stress_spike.yaml
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
initial_users: 5
step_users: 5
step_interval_seconds: 30
max_users: 100
scenario: spike_stress
spike_users: 80
spike_hold_seconds: 45
```

```bash
deli -s -f stress_spike.yaml -c collection.json -o stress_spike.html
```

**Soak + stress** — Önce düşük yükte uzun süre (`soak_users`, `soak_duration_seconds`), sonra kademeli artış; bellek sızıntısı gibi sorunları aşırı yüklemeden önce yakalar.

```yaml
# stress_soak.yaml
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
initial_users: 10
step_users: 10
step_interval_seconds: 30
max_users: 150
scenario: soak_stress
soak_users: 20
soak_duration_seconds: 120
```

```bash
deli -s -f stress_soak.yaml -c collection.json -o stress_soak.html
```

---

### 10. Sürüm

**Örnek:** Sürüm bilgisi.

```bash
deli -v
# veya
deli --version
```

---

### 11. Docker örnekleri

**Build:**

```bash
docker build -t deli .
```

Konteyner root olmayan kullanıcıyla çalışır. Raporu host'ta almak için bağlanan dizine **mutlak** çıktı yolu verin: örn. `-v $(pwd):/data` ve `-o /data/report.html`. Bağlanan dizine yazabilmek için **`--user $(id -u):$(id -g)`** kullanın; aksi halde "Permission denied" alabilirsiniz.

**Örnek — raporu host'un mevcut dizinine yaz:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd):/data deli \
  -m https://httpbin.org/get \
  -f /app/examples/config.yaml \
  -o /data/report.html \
  --no-live
# => report.html mevcut dizinde
```

**Yük testi — kendi config ve collection (mount):**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd):/data -v $(pwd)/reports:/tmp deli \
  -c /data/collection.json \
  -f /data/config.yaml \
  -o /tmp/report.html \
  --no-live
# => reports/report.html
```

**Yük testi — yerleşik examples, çıktı /tmp:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd)/reports:/tmp deli \
  -m https://httpbin.org/get \
  -f /app/examples/config.yaml \
  -o /tmp/report.html \
  --no-live
```

**Stres testi — yerleşik examples:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd)/reports:/tmp deli \
  -s -m https://httpbin.org/get \
  -f /app/examples/stress_config.yaml \
  -o /tmp/stress_report.html \
  --no-live
```

**Docker — config geçersiz kılmaları:** Komut satırından config değerlerini geçersiz kılmak için `--user $(id -u):$(id -g)` ve bir dizin mount'u kullanın; rapor host'ta oluşur. Örnek: `--users 50 --duration 20`, `--scenario gradual --ramp-up 10`, `--sla-p95 400 --sla-p99 800 --sla-error-rate 1.0`.

---

### 12. Tam yük config örneği

```yaml
# config.yaml — yük testi
users: 25
ramp_up_seconds: 15
duration_seconds: 300
iterations: 0
think_time_ms: 200
scenario: gradual

# Spike (yalnızca scenario: spike ise)
spike_users: 50
spike_duration_seconds: 20

# SLA (rapor ihlal listesi)
sla_p95_ms: 400
sla_p99_ms: 800
sla_error_rate_pct: 0.5
```

---

### 13. Tam stres config örneği

```yaml
# stress_config.yaml — stres testi (-s)
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
sla_timeout_rate_pct: 5.0
initial_users: 5
step_users: 5
step_interval_seconds: 30
max_users: 200
think_time_ms: 0
scenario: linear_overload

# spike_stress için
spike_users: 60
spike_hold_seconds: 30

# soak_stress için
soak_users: 15
soak_duration_seconds: 90
```

---

## Konfigürasyon referansı

### Yük testi config (-s olmadan kullanılır)

| Anahtar | Açıklama | Varsayılan |
|---------|----------|------------|
| users | Sanal kullanıcı sayısı | 10 |
| ramp_up_seconds | Ramp-up süresi (gradual senaryo) | 10 |
| duration_seconds | Test süresi (saniye) | 60 |
| iterations | 0 = süreye göre; >0 = kullanıcı başına N döngü | 0 |
| think_time_ms | İstekler arası gecikme (ms) | 0 |
| scenario | constant \| gradual \| spike | constant |
| spike_users | Spike sırasında ek kullanıcı | 0 |
| spike_duration_seconds | Spike faz süresi | 0 |
| sla_p95_ms | SLA P95 (ms); ihlalleri raporla | - |
| sla_p99_ms | SLA P99 (ms) | - |
| sla_error_rate_pct | SLA max hata % | - |

### Stres testi config (-s ile kullanılır)

| Anahtar | Açıklama | Örnek |
|---------|----------|-------|
| sla_p95_ms | P95 eşiği (ms); aşılınca dur | 500 |
| sla_p99_ms | P99 eşiği (ms) | 1000 |
| sla_error_rate_pct | Max hata %; aşılınca dur | 1.0 |
| sla_timeout_rate_pct | Max timeout % | 5.0 |
| initial_users | Başlangıç eşzamanlı kullanıcı | 5 |
| step_users | Her fazda eklenen kullanıcı | 5 |
| step_interval_seconds | Faz başına süre (saniye) | 30 |
| max_users | Kullanıcı üst sınırı | 200 |
| scenario | linear_overload \| spike_stress \| soak_stress | linear_overload |
| spike_users, spike_hold_seconds | Spike fazı (spike_stress) | 50, 30 |
| soak_users, soak_duration_seconds | Soak fazı (soak_stress) | 10, 60 |

---

## Parametre referansı (detaylı)

Her seçenek ve config anahtarının ne anlama geldiği, neden kullanılacağı ve gerektiğinde uyarılar aşağıda özetlenir. **Hatırlatma:** Parametreler yük yoğunluğunu ve hedefi belirler; yalnızca sahibi olduğunuz veya test için açık yetkiniz olan sistemlerde kullanın. Bkz. [Yasal ve sorumlu kullanım](#yasal-ve-sorumlu-kullanım).

### CLI seçenekleri

| Seçenek | Anlamı | Neden kullanılır | Uyarılar / notlar |
|--------|--------|------------------|-------------------|
| **--collection** (-c) | Postman Collection v2.1 JSON dosya yolu. Tekrarlanacak HTTP isteklerini tanımlar. | API akışınız Postman'de tanımlıysa; -m kullanılmıyorsa yük testinde zorunlu; hedef Postman ise stres testinde zorunlu. | Dosya geçerli v2.1 JSON olmalı. |
| **--config** (-f) | YAML config yolu (yük veya stres parametreleri). | Tekrarlanabilir çalıştırma, paylaşılan config; yük testinde isteğe bağlı (sadece CLI geçersiz kılmaları kullanılabilir); **stres testinde zorunlu**. | Stres testi her zaman -f gerektirir. |
| **--output** (-o) | HTML raporunun (ve isteğe bağlı JUnit/JSON) yazılacağı yer. | Sonuçları saklamak veya CI için. Varsayılan: `report.html` (yük) veya `stress_report.html` (stres). | Yol bir dizinse, rapor dosyası o dizin içinde varsayılan adla oluşturulur. |
| **--env** (-e) | Collection değişkeni geçersiz kılma: `KEY=VALUE`. Tekrarlanabilir. | Collection'ı düzenlemeden farklı ortamlara (örn. `base_url`) yönlendirmek. Yalnızca `-c` ile. | `-e` içindeki gizliler işlem listelerinde görünebilir; hassas veri için ortam dosyaları tercih edin. |
| **--environment** (-E) | Postman Environment JSON dosya yolu. | Çok sayıda `{{variable}}` içeren collection'larda ortamı tek dosyadan yüklemek. | `-c` ile birlikte kullanılır; `-e` dosyadaki değerleri geçersiz kılar. |
| **--url**, **--manual-url** (-m) | Tek hedef URL | GET yük veya stres testi | `-c` ve `-j` ile birlikte kullanılamaz. |
| **--stress** (-s) | Stres testi modunu aç (SLA ihlaline kadar fazlı ramp). | Kırılma noktası ve maksimum sürdürülebilir yükü bulmak. `-f` stress config'e işaret etmeli; hedef `-c` veya `-m` ile. | Stres testleri yüksek yük üretir; yetkilendirmeden emin olun. |
| **--smoke-test** | 5 kullanıcı, bir iterasyonluk doğrulama testi. | Collection/ortam değişikliği sonrası hızlı bağlantı kontrolü; ağır testten önce. | Tam yük testi değildir; yalnızca temel doğrulama için. |
| **--no-live** | Canlı Rich panelini kapat. | TTY olmayan CI, Docker veya script ortamları. | TTY yoksa saniyede bir satır metrik yazılır. |
| **--junit** PATH | JUnit XML raporunu da yaz. | CI entegrasyonu (Jenkins, GitLab vb.); SLA ihlalleri başarısız test olarak görünür. | PATH yazılabilir olmalı. |
| **--json** PATH | JSON metriklerini de yaz. | Özel pipeline veya panolar için makine okunabilir metrikler. | PATH yazılabilir olmalı. |
| **--version** (-v) | Sürümü yazdır ve çık. | Script veya destek. | — |

### Config geçersiz kılmaları (CLI)

| Seçenek | Anlamı | Neden kullanılır | Uyarılar / notlar |
|--------|--------|------------------|-------------------|
| **--users** | Sanal (eşzamanlı) kullanıcı sayısı. | YAML düzenlemeden hızlı değişiklik. | **Çok yüksek değerler hedefi veya kendi makinenizi aşırı yükleyebilir; yalnızca yetkili hedeflerde kullanın.** |
| **--duration** | Test süresi (saniye). | Çalışmayı kısaltmak veya uzatmak. | Uzun süre + yüksek kullanıcı = sürekli yüksek yük; izin aldığınızdan emin olun. |
| **--ramp-up** | Ramp-up süresi (saniye); tam kullanıcı sayısına ulaşma veya başlangıç ramp süresi. | Daha yumuşak başlangıç, soğuk başlangıç spike'ı azaltma. | Çok kısa ramp başlangıçta trafik spike'ına yol açabilir. |
| **--scenario** | Yük deseni: `constant`, `gradual`, `spike`, `step`, `wave`, `soak`, `recovery`, `rps`, `custom`. | constant = sabit; gradual = ramp sonra tut; spike = ortada ani artış. | spike anlamlı olması için --spike-users ve --spike-duration gerekir. |
| **--think-time** | Kullanıcı başına istekler arası gecikme (ms). | Gerçekçi "düşünme süresi" simülasyonu. | 0 = maksimum istek hızı; 0 yalnızca yetkili sistemlerde ham verim testi için kullanın. |
| **--iterations** | 0 = süreye göre; >0 = kullanıcı başına N döngü sonra dur. | Kullanıcı başına sabit iş yükü. | >0 iken tüm kullanıcılar N döngüyü bitirince test biter (duration'tan önce olabilir). |
| **--spike-users**, **--spike-duration** | Spike sırasında ek kullanıcı ve süre (spike senaryosu). | Flaş satış veya viral trafik simülasyonu. | Yalnızca senaryo spike iken kullanılır. |
| **--sla-p95**, **--sla-p99**, **--sla-error-rate** | SLA eşikleri (ms veya %). | Yük testinde: ihlalleri raporla; stres testinde: aşılınca dur. | SLO veya sözleşmenize uygun değerler verin. |

### Yük testi config (YAML anahtarları)

| Anahtar | Anlamı | Neden kullanılır | Uyarılar / notlar |
|---------|--------|------------------|-------------------|
| **users** | Eşzamanlı sanal kullanıcı sayısı. | Yük yoğunluğunun ana kolu. Varsayılan 10. | **Yüksek değerler yükü artırır; yalnızca test yetkiniz olan sistemlerde kullanın.** |
| **ramp_up_seconds** | Tam kullanıcı sayısına ulaşma süresi (gradual) veya başlangıç ramp. | Soğuk başlangıç spike'ı azaltma; gradual senaryoda ramp süresi. | Çok düşük değer ani başlangıç spike'ına yol açabilir. |
| **duration_seconds** | Toplam test süresi (saniye). | Yükü ne kadar süre sürdüreceğiniz. Varsayılan 60. | Uzun süre + çok kullanıcı = ağır test; yetkilendirme gerekir. |
| **iterations** | 0 = süreye göre; >0 = kullanıcı başına N döngü sonra dur. | Kullanıcı başına sabit iş yükü. Varsayılan 0. | >0 ise tüm kullanıcılar N döngüyü bitirince test biter (duration'tan önce olabilir). |
| **think_time_ms** | Kullanıcı başına istekler arası bekleme (ms). | Kullanıcı "düşünme süresi" simülasyonu; yüksek = düşük istek hızı. Varsayılan 0. | 0 = maksimum verim; yükü artırır. |
| **scenario** | `constant` \| `gradual` \| `spike`. constant = baştan tüm kullanıcılar; gradual = doğrusal ramp sonra tut; spike = taban + ortada ani artış. | Gerçek senaryoya uygun desen (sabit, ramp, spike). | spike için spike_users ve spike_duration_seconds gerekir. |
| **spike_users**, **spike_duration_seconds** | Spike sırasında ek kullanıcı ve spike penceresi (yalnızca spike senaryosu). | Ani artış ve toparlanma testi (örn. flaş satış). | Senaryo spike değilse yok sayılır. |
| **sla_p95_ms**, **sla_p99_ms**, **sla_error_rate_pct** | İsteğe bağlı. Yük testinde: raporda ihlaller listelenir; stres testinde: aşılınca dur. | Kabul edilebilir gecikme ve hata oranı; SLO'ları zorunlu kılmak. | Verilmezse raporda SLA kontrolü yapılmaz. |

### Stres testi config (YAML anahtarları)

| Anahtar | Anlamı | Neden kullanılır | Uyarılar / notlar |
|---------|--------|------------------|-------------------|
| **sla_p95_ms**, **sla_p99_ms**, **sla_error_rate_pct**, **sla_timeout_rate_pct** | Eşikler; herhangi biri aşılınca stres testi **durur**. | SLO altında maksimum yükü bulmak; kırılma noktasını tespit. | Zorunlu; SLO'nuza uygun değerler seçin. |
| **initial_users**, **step_users**, **step_interval_seconds**, **max_users** | Fazlı ramp: initial_users'tan başla, her step_interval_seconds'ta step_users ekle, max_users'a kadar. | Doğrusal aşırı yükleme: yük artarken sistemin nasıl bozulduğunu görmek. | **SLA ihlali veya max_users'a ulaşana kadar yükü artırır; yalnızca yetkili hedeflerde kullanın.** |
| **scenario** | `linear_overload` \| `spike_stress` \| `soak_stress`. | linear = ramp; spike = ani yüksek yük; soak = taban sonra ramp. | spike_stress spike_users, spike_hold_seconds; soak_stress soak_users, soak_duration_seconds kullanır. |
| **spike_users**, **spike_hold_seconds** | spike_stress için: ek kullanıcı ve tutma süresi. | Ani trafik spike'ı testi. | Yalnızca senaryo spike_stress iken kullanılır. |
| **soak_users**, **soak_duration_seconds** | soak_stress için: taban yük ve soak süresi (ramp öncesi). | Önce sürdürülen taban, sonra stres. | Yalnızca senaryo soak_stress iken kullanılır. |
| **think_time_ms** | İstekler arası gecikme (ms). | Düşük = yüksek istek hızı. Varsayılan 0. | 0 = maksimum yük. |

---

## Raporlar

Yerel örnekte üç URL aynı `/demo` yolunu farklı sorgularla çağırdı. Rapor bunları tek satırda topladı. Bu çalışmada 453 isteğin tamamı başarılı oldu ve P95 gecikmesi 12,06 ms ölçüldü. Bu değerler yalnızca gösterilen çalışmaya aittir.

![Koyu temada yerel yük testi raporu, istek hızı grafiği ve başarı oranı](docs/screenshots/report-tr.png)

Kurulumdan sonra proje kökünde `python examples/preview.py` çalıştırarak ağ isteği göndermeden iki örnek rapor oluşturabilirsiniz. `reports/demo/load.html` dosyasını açıp **Testleri karşılaştır** ile `reports/demo/baseline.json` dosyasını seçin. `reports/demo/stress.html` örneğinde bir eşiğin aşıldığı aşamayı inceleyebilirsiniz.

HTML raporları çevrimdışı çalışır. Türkçe veya İngilizce görüntüleyebilir, koyu temaya geçebilir ve grafiklerde istek hızı, gecikme ve hata oranı arasında geçiş yapabilirsiniz. Tablo başlıklarına tıklayarak sıralayın. **Dışa aktar** menüsünden tüm filtrelenmiş satırları CSV olarak veya test özetini JSON olarak indirin. PDF için yazdırma seçeneğini kullanın.

- **Yük testi** raporunda aynı yöntem ve URL yoluna ait istekler sorgu parametrelerinden bağımsız olarak gruplanır. Başarı için en az bir istek kaydedilmeli, tüm istekler başarılı olmalı ve tanımlı SLA eşikleri aşılmamalıdır. Ctrl+C ile durdurulan testlerin kısmi sonuçları işaretlenir.
- **Stres testi** raporu, eşiği geçen ilk yük seviyesini ve eşikleri aşmadan tamamlanan en yüksek kullanıcı sayısını gösterir. Her aşamada veri olmalı ve aşamanın eşikleri karşılanmalıdır. İzin verilen hata oranı içindeki istek hataları tek başına testi başarısız kılmaz.
- **Karşılaştırma** aynı test türünden bir özet JSON dosyasını tarayıcıda yerel olarak okur. Kartlar önceki değere göre değişimi gösterir. Hata oranı farkı yüzde puanı cinsindendir. Önceki değer sıfırsa mutlak fark kullanılır.
- **Ham veriler** yük raporunun yanındaki `*_raw.json` dosyasındadır. İndirme bağlantısı için iki dosyayı birlikte taşıyın. Zaman grafiği ve histogram en son saklanan örneklere dayanır. Toplamlar ve uç nokta istatistikleri tüm testi kapsar. URL kullanıcı bilgisi, sorgu ve parça bölümleri kaldırılır. Paylaşmadan önce istek adlarını, yolları ve hata mesajlarını kontrol edin.

`--json summary.json` ve `--junit results.xml` seçenekleri CI çıktıları üretir. `--fail-on-error` ile yük veya stres kontrolü başarısız olursa raporlar yazıldıktan sonra çıkış kodu `2` olur. Varsayılan davranış korunur. Çalıştırma hataları ve başarısız smoke testleri `1`, kesilen yük testleri `130` döndürür.

**Günlük:** `DELI_LOG_LEVEL` (örn. `DEBUG`, `INFO`) ve isteğe bağlı `DELI_LOG_FORMAT=json` ile yapılandırılabilir.


---

## Geliştirici

- **E-posta**: [cumakurt@gmail.com](mailto:cumakurt@gmail.com)
- **LinkedIn**: [cuma-kurt-34414917](https://www.linkedin.com/in/cuma-kurt-34414917/)
- **GitHub**: [cumakurt](https://github.com/cumakurt)

---

## Lisans

GNU General Public License v3.0 veya sonrası (GPL-3.0-or-later). Tam metin için [LICENSE](LICENSE) dosyasına bakın.
