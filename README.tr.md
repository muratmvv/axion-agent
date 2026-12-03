# Axion

**Axion, kullanıcının kendi bilgisayarında çalışması hedeflenen yerel öncelikli bir AI agent projesidir.** Uzun vadeli hedef; kodlama, web ve derin araştırma, dosyalar, veri analizi, tarayıcı ve masaüstü işleri ile bağlı uygulamalarda kullanıcı görevlerini yerine getirmesidir. Model yerel çalıştığında zorunlu token başı API ücreti yoktur; bilgisayar donanımı, depolama ve elektrik gerekir.

Bu depo ilk çalışma dilimini içerir, tamamlanmış genel amaçlı agent değildir. Mevcut sürüm; yerel Transformers/PEFT model yükleme yolu, isteğe bağlı Ollama arka ucu, çok turlu yerel sohbet, loopback ile sınırlı Türkçe/İngilizce web arayüzü, sınırlı araç döngüsü, izinli çalışma alanında dosya okuma/yazma, hesaplama, izole Docker ortamında onaylı Python çalıştırma, onaylı web araması, HTTPS sayfa okuma ve en fazla dört farklı HTTPS kaynağını okuyabilen onaylı araştırma akışı sağlar.

## Model hakkında

Kaggle not defteri `unsloth/Qwen2.5-14B-Instruct-bnb-4bit` tabanına LoRA/QLoRA ince ayarı yapıyor. Axion ağırlığı tek başına 14B model değil, adapter'dır. Hugging Face model kartı adapter metadata'sında doğrulanan temel modelle eşleşecek şekilde güncellendi. Adapter temel modeliyle Kaggle'da yüklendi ve kısa testte `2 + 2` için `4` yanıtı verdi. Bu yalnızca yükleme ve temel üretim testidir; araç kullanımı, GGUF dışa aktarımı ve geniş görev başarımı henüz doğrulanmadı. Detaylar için [model kaynağı ve yayın kapıları](docs/MODEL_PROVENANCE.md).

## Hızlı başlangıç

Python 3.10+, uyumlu NVIDIA GPU ve CUDA destekli PyTorch gerekir. `local-model` kurulumu PyTorch 2.6+, Transformers 5.20.2+ ve bitsandbytes 0.46.1+ ister. 14B model çok bellek ve depolama kullanır.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[local-model]'
export AXION_WORKSPACE="$PWD/axion_workspace"
axion "Çalışma alanımdaki Markdown dosyalarını özetle ve dosya adlarını belirt."
```

Yerel web arayüzü için `axion --web` çalıştırıp aynı bilgisayarda `http://127.0.0.1:8765` adresini açın. Sunucu yerel ağda başka cihazlara açılmaz.

İlk çalıştırmada model dosyaları Hugging Face'ten indirilir. Bu, model ağırlıklarının cihaza gelmesidir; görev istemleri bu indirmeye eklenmez. Model önbelleğe alındıktan sonra `AXION_OFFLINE=1` ayarı Hub indirmelerini kapatır.

## Veri ve gizlilik

Kaynak kod [MIT lisanslıdır](LICENSE). Model adapter'ı ve temel model farklı varlıklardır; model kartındaki ve kaynaklardaki lisans bildirimlerini de kontrol edin.

- Model çıkarımı yereldir; bu uygulamada bulut modeline otomatik geçiş yoktur.
- Web araması yalnızca kullanıcı onaylarsa çalışır ve onay ekranında gönderilecek sorgu gösterilir.
- `deep_research` arama sorgusu ve her HTTPS sayfası için ayrı onay alır; başlıkları ve kaynak adreslerini modelin kaynaklı sentezine verir.
- Web sayfası okuma isteklerinde tam HTTPS adresi onaydan önce gösterilir; yerel IP adresleri engellenir ve yönlendirmeler otomatik izlenmez.
- Rapor yazmadan önce dosyanın yolu ve tamamı kullanıcıya gösterilir; mevcut raporun üzerine yazılmaz.
- Kod/metin dosyası değişikliğinden önce tam fark (diff) gösterilir ve kullanıcı onayı olmadan uygulanmaz.
- Python kodu yalnızca önceden yerelde bulunan `python:3.12-alpine` Docker imajında; ağ kapalı, ana makine klasörleri bağlanmamış ve kaynak sınırları açıkken çalıştırılır. Kullanıcı en fazla beş çalışma alanı dosyasını seçebilir; yol, boyut ve SHA-256 özeti gösterilir, içerik dışarı gönderilmeden yerel sandbox'a kopyalanır. Docker yoksa ana makinede çalıştırmaya geri dönmez.
- İsteğe bağlı web arayüzü yalnızca `127.0.0.1` üzerinde dinler; eylem isteklerinde aynı kaynak ve süreç başına token kontrolü kullanır.
- Dosyalar yalnızca `AXION_WORKSPACE` içinde okunabilir. Kısıtlanmamış Python veya kabuk komutu çalıştırma kapalıdır.
- İlk model indirmesinde Hugging Face'e indirme isteği gider; çevrimiçi arama ise onaylanınca DuckDuckGo'ya sorgu gönderir.

## Şu an eksik olanlar

Tarayıcı otomasyonu ve masaüstü kontrolü, geniş uygulama bağlantıları, kalıcı oturum/bellek yönetimi, cilalı masaüstü kurulum paketleri ve geniş görev değerlendirmeleri henüz bu sürümde yoktur. Yerel web sohbeti tam tarayıcı otomasyonu değildir. Bunlar tamamlanıp sınanmadan Axion bu işlevlere sahipmiş gibi sunulmamalıdır. Ürün yönü için [ürün özeti](../axion_product_brief.md), veri ve lisans kaynakları için [model kökeni](docs/MODEL_PROVENANCE.md) dosyasına bakın.

Sohbet geçmişi varsayılan olarak yalnızca Axion süreci çalıştığı sürece bellekte tutulur. Kalıcı görev izleri kapalıdır; `AXION_SAVE_RUNS=1` ile açılırsa istemler, model yanıtları ve araç verileri çalışma alanındaki `axion_runs/` klasörüne yazılır.

Çalışma zamanı kontrolleri `PYTHONPATH=src python -m unittest discover -s tests -v` ile; küçük yerel araç seçimi değerlendirmesi ise `PYTHONPATH=src python scripts/evaluate_tool_use.py` ile çalıştırılır. Bu altı örnekli ölçüm kapsamlı yetenek veya güvenlik kanıtı değildir.
