"""
Canlı altın, gümüş kuru çekme mantığı.

Hem "python manage.py update_rates" (tek seferlik) hem de
"python manage.py update_rates_loop" (sürekli arka plan döngüsü)
komutları bu modüldeki update_all_rates() fonksiyonunu kullanır.

VERİ KAYNAKLARI (öncelik sırasıyla):

1. canlidoviz.com/altin-fiyatlari/kapali-carsi (ÖNCELİKLİ, Kapalı Çarşı
   fiyatları). Bu RESMİ BİR API DEĞİL — genel/ücretsiz görüntülenen sayfa
   üzerinden okunuyor (scrape). Bu sayfanın sunucudan gelen HTML'i canlı
   fiyatı ve her satırın "son güncelleme" saatini içeriyor (Aralık 2026'da
   kontrol edildi). Sayfa yapısı değişirse veya erişilemezse otomatik olarak
   aşağıdaki yedek yönteme düşer, site ASLA çökmez; ama kaynak saati
   güncellenmediği için sitede "fiyatlar güncel değil" uyarısı çıkar.

   NOT: Eskiden dovizgrafik.com/altin kullanılıyordu. O sayfanın HTML'i
   BAYAT bir tablo içeriyor (canlı fiyatlar sonradan JavaScript/socket ile
   geliyor), bu yüzden sitede günlerce eski fiyat görünüyordu.

2. Yedek (fallback) - API key gerektirmeyen ücretsiz kaynaklar:
   - https://api.gold-api.com/price/XAU              -> 1 ons altının USD fiyatı
   - https://api.gold-api.com/price/XAG              -> 1 ons gümüşün USD fiyatı
   - https://api.exchangerate-api.com/v4/latest/USD  -> USD bazlı kur (sadece
     dolar bazlı hesaplarda TL karşılığı bulmak için, döviz kalemi olarak
     sitede gösterilmez)
   Bu yöntemde çeyrek/yarım/tam/ata/cumhuriyet/gremse gibi sikkelerin fiyatı,
   içerdiği has altına TİPİK bir piyasa primi eklenerek YAKLAŞIK hesaplanır
   (gerçek günlük prim değildir).

ÇARPAN (yüzde DEĞİL):
   Her kalemin "Satış Çarpanı" alanı (admin veya panelden girilir) HER ZAMAN
   korunur ve ham/çekilen fiyatla DOĞRUDAN çarpılır (final_sell_price =
   sell_price * sell_multiplier). Bu fonksiyonlar kur güncellerken bu alana
   ASLA dokunmaz (yalnızca ilk kayıt oluşturulurken sikkeler için tipik bir
   başlangıç çarpanı önerilir). Yani panelden bir çarpan girdiğinde, sonraki
   otomatik güncellemelerde sıfırlanmaz. Aynı mantıkla, robot bir kaydın
   "name" (görünen ad) alanına da SADECE kayıt ilk kez oluşturulurken
   dokunur - panelden verdiğin isim asla otomatik geri değişmez.

SEÇİME BAĞLI TAKİP (is_tracked):
   AVAILABLE_SOURCE_ITEMS listesindeki HAS dışındaki hiçbir kalem, panelden
   ("Kaynak Kalemleri Seç" ekranı) açıkça seçilmeden veritabanında kayıt
   OLUŞTURULMAZ. update_all_rates() her kalem için önce is_tracked(code) ile
   veritabanında zaten bir kayıt olup olmadığını kontrol eder; kayıt yoksa o
   kalemi hiç çekmez/oluşturmaz. Panelden bir kalem seçildiğinde satır hemen
   oluşturulur ve BİR SONRAKİ otomatik güncelleme turunda (birkaç saniye
   içinde) fiyatı çekilmeye başlar. Seçim kaldırılırsa (panelden silinirse)
   robot bir daha o kalemi hiç güncellemez.
"""
import datetime
import decimal
import re
import logging

import requests
from django.utils import timezone

from .models import FinancialData, FiyatAlarmi, PriceAlert, RateSnapshot

logger = logging.getLogger(__name__)

# Fiyat geçmişi örnekleme aralığı: bir kalem için EN FAZLA bu sıklıkta
# geçmiş satırı yazılır (robot 3 sn'de bir dönse bile). Grafik için 5 dk
# çözünürlük fazlasıyla yeterli, veritabanı da şişmez.
GECMIS_ARALIGI = datetime.timedelta(minutes=5)

# Bu süreden eski geçmiş kayıtları otomatik silinir.
GECMIS_SAKLAMA = datetime.timedelta(days=90)

# Gerçekleşmeyen ziyaretçi fiyat alarmları bu süreden sonra silinir.
ALARM_SAKLAMA = datetime.timedelta(days=183)

# Fiyat dedektörü eşiği: son uyarıdan bu yana birikimli değişim bu yüzdeyi
# aşarsa panel kullanıcısına yeni bir uyarı (PriceAlert) düşer.
UYARI_ESIGI_YUZDE = decimal.Decimal("1.0")


def _degisimi_denetle(code, name, sell_price):
    """
    Dedektör: kalemin fiyatı, SON UYARIDAKİ fiyata göre (hiç uyarı yoksa
    günün açılış referansına göre) %1 veya daha fazla değiştiyse yeni bir
    PriceAlert oluşturur. Böylece her %1'lik birikimli hareket TEK uyarı
    üretir - 3 saniyede bir dönen robot uyarı yağmuruna sebep olmaz.
    Hata olursa sessizce geçer: dedektör, kur güncellemesini asla aksatmamalı.
    """
    try:
        son_uyari = (
            PriceAlert.objects.filter(code=code)
            .values('new_price', 'created_at')
            .first()  # ordering = ['-created_at'] -> en yenisi
        )

        if son_uyari is not None:
            referans = son_uyari['new_price']
        else:
            kayit = (
                FinancialData.objects.filter(code=code)
                .values_list('previous_sell_price', flat=True)
                .first()
            )
            referans = kayit

        if not referans or referans <= 0:
            return

        degisim = ((sell_price - referans) / referans) * decimal.Decimal("100")
        if abs(degisim) < UYARI_ESIGI_YUZDE:
            return

        PriceAlert.objects.create(
            code=code,
            name=name,
            old_price=referans,
            new_price=sell_price,
            change_percent=round(degisim, 2),
        )
    except Exception:
        pass


def _alarm_epostasi_gonder(alarm):
    from django.conf import settings
    from django.core.mail import send_mail

    if not alarm.email or not getattr(settings, 'EMAIL_HOST', ''):
        return False
    try:
        send_mail(
            f"Fiyat alarmınız: {alarm.name}",
            alarm.bildirim_metni() + "\n\nTurgut Sarraf Kuyumculuk\n" + getattr(settings, 'SITE_DOMAIN', ''),
            None,
            [alarm.email],
        )
        return True
    except Exception:
        logger.warning("Fiyat alarmı e-postası gönderilemedi (alarm #%s)", alarm.pk, exc_info=True)
        return False


def fiyat_alarmlarini_denetle(kalem):
    """
    Bu kalem için bekleyen ziyaretçi alarmlarından koşulu sağlananları
    tetikler. Karşılaştırma sitede görünen (çarpanlı) satış fiyatıyla yapılır.
    Hata olursa sessizce geçer: alarmlar kur güncellemesini asla aksatmamalı.
    """
    try:
        fiyat = kalem.final_sell_price
        if not fiyat or fiyat <= 0:
            return
        bekleyenler = FiyatAlarmi.objects.filter(code=kalem.code, tetiklendi_at__isnull=True)
        tetiklenecekler = [a for a in bekleyenler if a.kosul_saglandi_mi(fiyat)]
        simdi = timezone.now()
        for alarm in tetiklenecekler:
            alarm.tetiklendi_at = simdi
            alarm.tetiklenen_fiyat = round(fiyat, 2)
            alarm.eposta_gonderildi = _alarm_epostasi_gonder(alarm)
            alarm.save(update_fields=['tetiklendi_at', 'tetiklenen_fiyat', 'eposta_gonderildi'])
    except Exception:
        logger.warning("Fiyat alarmları denetlenemedi (%s)", getattr(kalem, 'code', '?'), exc_info=True)


def _gecmisi_kaydet(code, buy_price, sell_price):
    """
    Kalemin fiyat geçmişine (grafik verisi) örnek yazar - ama son örnekten
    bu yana GECMIS_ARALIGI geçmediyse hiçbir şey yapmaz. Arada bir de eski
    kayıtları temizler. Hata olursa sessizce geçer: geçmiş kaydı, kur
    güncellemesinin kendisini ASLA aksatmamalı.
    """
    try:
        simdi = timezone.now()
        son = (
            RateSnapshot.objects.filter(code=code)
            .values_list('created_at', flat=True)
            .first()  # ordering = ['-created_at'] -> en yenisi
        )
        if son is not None and (simdi - son) < GECMIS_ARALIGI:
            return

        RateSnapshot.objects.create(code=code, buy_price=buy_price, sell_price=sell_price)

        # Temizlik: eski kayıtları sil (her örnek yazımında çalışsa da
        # 5 dakikada bir küçük bir delete sorgusudur, yük oluşturmaz).
        RateSnapshot.objects.filter(created_at__lt=simdi - GECMIS_SAKLAMA).delete()

        # KVKK: gerçekleşmeyen ziyaretçi alarmları 6 ay, gerçekleşip haber
        # tetiklenenler 30 gün sonra silinir (bkz. KVKK Aydınlatma Metni).
        FiyatAlarmi.objects.filter(tetiklendi_at__isnull=True, created_at__lt=simdi - ALARM_SAKLAMA).delete()
        FiyatAlarmi.objects.filter(tetiklendi_at__lt=simdi - datetime.timedelta(days=30)).delete()
    except Exception:
        pass

METAL_API_URL = "https://api.gold-api.com/price/{symbol}"
FX_API_URL = "https://api.exchangerate-api.com/v4/latest/USD"
SOURCE_URL = "https://canlidoviz.com/altin-fiyatlari/kapali-carsi"

GRAM_PER_OUNCE = decimal.Decimal("31.1034768")

# Piyasa alış/satış arasında gerçek bankalardaki gibi küçük bir makas
# bırakmak için kullanılan yaklaşık oran (sadece scrape başarısız olursa kullanılır).
BUY_SPREAD = decimal.Decimal("0.995")

# Ayar -> milyem (saflık) oranı. Product modelindeki milyem_oranlari ile aynı.
MILYEM_ORANLARI = {
    24: decimal.Decimal("1.000"),
    22: decimal.Decimal("0.916"),
    14: decimal.Decimal("0.585"),
    8: decimal.Decimal("0.333"),
}

# Gram bazlı altın kalemleri: kod -> (görünen ad, ayar)
GRAM_GOLD_ITEMS = {
    "HAS": ("Has Altın (24 Ayar Gram)", 24),
    "GRAM22": ("22 Ayar Gram Altın", 22),
    "GRAM14": ("14 Ayar Gram Altın", 14),
    "GRAM8": ("8 Ayar Gram Altın", 8),
}

# Sikke/ölçü bazlı altın kalemleri: kod -> (görünen ad, brüt gramaj, ayar, varsayılan çarpan)
# Bu varsayılan ÇARPANLAR (yüzde DEĞİL) SADECE kaynak siteden gerçek veri
# çekilemediğinde (yedek moda düşüldüğünde) kullanılır. Örn: 1.06 = ham
# hesaba %6 tipik piyasa primi eklenir.
COIN_GOLD_ITEMS = {
    "CEYREK": ("Çeyrek Altın", decimal.Decimal("1.75"), 22, decimal.Decimal("1.06")),
    "YARIM": ("Yarım Altın", decimal.Decimal("3.50"), 22, decimal.Decimal("1.05")),
    "TAM": ("Tam Altın", decimal.Decimal("7.00"), 22, decimal.Decimal("1.04")),
    "ATA": ("Ata Altın (Ata Lira)", decimal.Decimal("7.216"), 22, decimal.Decimal("1.07")),
    "CUMHURIYET": ("Cumhuriyet Altını", decimal.Decimal("7.00"), 22, decimal.Decimal("1.05")),
    "GREMSE": ("Gremse Altın", decimal.Decimal("3.60"), 22, decimal.Decimal("1.05")),
}

# Sadece kaynak siteden canlı çekilebilen, fallback formülü OLMAYAN kalemler.
# Kaynağa erişilemezse bu turda GÜNCELLENMEZ, son bilinen fiyat sitede
# kalmaya devam eder. ("5'li Ata" canlidoviz kapalı çarşı tablosunda yok,
# bu yüzden seçili olsa bile artık güncellenmez.)
EXTRA_SOURCE_ONLY_ITEMS = {
    "GRAMKC": "Gram Altın (Kapalı Çarşı)",
    "ESKICEYREK": "Eski Çeyrek Altın",
    "ESKIYARIM": "Eski Yarım Altın",
    "ESKITAM": "Eski Tam Altın",
    "ESKIATA": "Eski Ata Altın",
    "ESKIGREMSE": "Eski Gremse Altın",
    "ATA5": "5'li Ata",
}

# Panelde "Kaynak Kalemleri Seç" ekranında admin'e sunulan TÜM seçenekler.
# kaynak='canli' -> canlidoviz.com kapalı çarşı tablosundan CANLI çekilir.
# kaynak='hesap' -> Has altının (HAS) üzerinden ORANLA hesaplanır,
#                   kaynak sitede doğrudan ayrı bir satırı yoktur.
# kaynak='yok'   -> Yeni kaynakta karşılığı yok, otomatik güncellenmez.
# HAS listenin dışında tutulur çünkü zorunludur (bkz. CORE_CODES) - panelde
# seçim dışı, her zaman otomatik takip edilir.
AVAILABLE_SOURCE_ITEMS = [
    ("GRAMKC", "Gram Altın (Kapalı Çarşı)", "canli"),
    ("GRAM22", "22 Ayar Altın", "canli"),
    ("GRAM14", "14 Ayar Altın", "canli"),
    ("GRAM8", "8 Ayar Gram Altın", "hesap"),
    ("CEYREK", "Çeyrek Altın", "canli"),
    ("ESKICEYREK", "Eski Çeyrek Altın", "canli"),
    ("YARIM", "Yarım Altın", "canli"),
    ("ESKIYARIM", "Eski Yarım Altın", "canli"),
    ("TAM", "Tam Altın", "canli"),
    ("ESKITAM", "Eski Tam Altın", "canli"),
    ("ATA", "Ata Altın (Ata Lira)", "canli"),
    ("ESKIATA", "Eski Ata Altın", "canli"),
    ("ATA5", "5'li Ata", "yok"),
    ("CUMHURIYET", "Cumhuriyet Altını", "canli"),
    ("GREMSE", "Gremse Altın", "canli"),
    ("ESKIGREMSE", "Eski Gremse Altın", "canli"),
    ("ONS", "Ons Altın (TL)", "hesap"),
    ("ONSUSD", "Ons Altın (USD)", "canli"),
    ("GUMUS", "Gram Gümüş", "canli"),
]

# HAS (Gram Altın), diğer tüm hesaplamaların temeli olduğu için panelde
# seçim dışıdır - her zaman otomatik takip edilir/oluşturulur.
CORE_CODES = {"HAS"}

# canlidoviz.com kapalı çarşı tablosundaki satırlar <tr data-code="..."> ile
# işaretli. Bu sözlük onların kodunu bizim kodlarımıza eşler.
# Not: Ata ve Cumhuriyet altını aynı fiyatla işlem görür; kaynakta tek bir
# "Ata Altın" satırı var, ikisine de aynı fiyat yazılır.
SOURCE_CODE_MAP = {
    "XHGLD": ["HAS"],
    "GAU": ["GRAMKC"],
    "22": ["GRAM22"],
    "14": ["GRAM14"],
    "C": ["CEYREK"],
    "CE": ["ESKICEYREK"],
    "Y": ["YARIM"],
    "YE": ["ESKIYARIM"],
    "T": ["TAM"],
    "TE": ["ESKITAM"],
    "ATA": ["ATA", "CUMHURIYET"],
    "ATAE": ["ESKIATA"],
    "GR": ["GREMSE"],
    "GRE": ["ESKIGREMSE"],
    "GAG": ["GUMUS"],
}

_ROW_RE = re.compile(r'<tr\b[^>]*\bdata-code="([^"]+)"[^>]*>(.*?)</tr>', re.IGNORECASE | re.DOTALL)
_ANY_ROW_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
_FIELD_RE_TEMPLATE = r'<span[^>]*\bdt="{}"[^>]*>\s*([^<]*?)\s*</span>'
_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


def _alan(row_html, alan_adi):
    """Satırdaki <span dt="alan_adi">DEĞER</span> metnini döndürür (yoksa None)."""
    m = re.search(_FIELD_RE_TEMPLATE.format(re.escape(alan_adi)), row_html, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _onceki_kapanis(row_html):
    """
    Kaynağın kendi 'önceki kapanış' fiyatı: değişim hücresindeki
    <span cp="6.046,11" dt="change"> etiketinin cp özniteliği. canlidoviz'in
    gösterdiği % değişim de buna göre hesaplanır.
    """
    for etiket in re.findall(r"<span\b[^>]*>", row_html, re.IGNORECASE):
        if re.search(r'\bdt="change"', etiket, re.IGNORECASE):
            m = re.search(r'\bcp="([^"]+)"', etiket, re.IGNORECASE)
            return _parse_price_text(m.group(1)) if m else None
    return None


def _parse_price_text(text):
    """'6.216,27' -> Decimal('6216.27') ; '6216.27' -> Decimal('6216.27') ; '%0,35' -> None"""
    if not text:
        return None
    text = text.strip()
    if not re.fullmatch(r"[\d.,]+", text):
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        value = decimal.Decimal(text)
        return value if value > 0 else None
    except decimal.InvalidOperation:
        return None


def _parse_source_time(text, simdi=None):
    """
    Kaynaktaki '15:19:49' saatini bugünün tarihiyle birleştirip (Türkiye
    saati) zaman damgasına çevirir. Saat şu andan ileride görünüyorsa
    (gece yarısını geçmişsek) dünkü saat kabul edilir.
    """
    if not text:
        return None
    m = _TIME_RE.match(text.strip())
    if not m:
        return None
    simdi = timezone.localtime(simdi or timezone.now())
    try:
        zaman = simdi.replace(
            hour=int(m.group(1)), minute=int(m.group(2)),
            second=int(m.group(3) or 0), microsecond=0,
        )
    except ValueError:
        return None
    if zaman - simdi > datetime.timedelta(minutes=5):
        zaman -= datetime.timedelta(days=1)
    return zaman


def parse_source_html(html_text, simdi=None):
    """
    canlidoviz.com kapalı çarşı sayfasının HTML'inden fiyatları çıkarır.

    Dönüş: {'HAS': (alis, satis, kaynak_zamani, onceki_kapanis), ...}
    kaynak_zamani, kaynağın o satır için yazdığı son güncelleme saatidir;
    onceki_kapanis, kaynağın % değişimi hesapladığı dünkü kapanış satış
    fiyatıdır (bulunamazsa ikisi de None).
    """
    sonuc = {}

    for kaynak_kodu, row_html in _ROW_RE.findall(html_text):
        hedefler = SOURCE_CODE_MAP.get(kaynak_kodu.strip())
        if not hedefler:
            continue
        alis = _parse_price_text(_alan(row_html, "bA"))
        satis = _parse_price_text(_alan(row_html, "amount"))
        if not (alis and satis):
            continue
        zaman = _parse_source_time(_alan(row_html, "lastUpdate"), simdi)
        onceki = _onceki_kapanis(row_html)
        for kod in hedefler:
            sonuc.setdefault(kod, (alis, satis, zaman, onceki))

    # ONS $ satırının data-code'u yok; ons-altin linkini içeren satırdan okunur.
    # Tek fiyat yayınlanıyor, alış = satış kabul edilir.
    for row_html in _ANY_ROW_RE.findall(html_text):
        if "/altin-fiyatlari/ons-altin" not in row_html:
            continue
        fiyat = _parse_price_text(_alan(row_html, "amount"))
        if fiyat:
            # Bu satırda saat yazmıyor; aynı sayfadaki has altının saati kullanılır.
            zaman = _parse_source_time(_alan(row_html, "lastUpdate"), simdi)
            if zaman is None and "HAS" in sonuc:
                zaman = sonuc["HAS"][2]
            sonuc["ONSUSD"] = (fiyat, fiyat, zaman, _onceki_kapanis(row_html))
        break

    return sonuc


def fetch_source_prices():
    """
    canlidoviz.com kapalı çarşı sayfasını indirip parse_source_html ile
    okur. RESMİ BİR API DEĞİLDİR — sayfa görünümü değişirse boş sözlük
    döndürebilir; çağıran taraf (update_all_rates) bunu yedek hesaplamayla
    telafi eder.
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        ),
        "Accept-Language": "tr-TR,tr;q=0.9",
        "Cache-Control": "no-cache",
    }
    response = requests.get(SOURCE_URL, headers=headers, timeout=10)
    response.raise_for_status()
    return parse_source_html(response.text)


def fetch_fx_rates():
    """USD için TL karşılığını döndürür (sadece HAS/gümüş fallback hesabında kullanılır)."""
    response = requests.get(FX_API_URL, timeout=10)
    response.raise_for_status()
    data = response.json()
    rates = data["rates"]
    return {"USD": decimal.Decimal(str(rates["TRY"]))}


def fetch_metal_ounce_usd(symbol):
    """Verilen değerli metalin (XAU/XAG) 1 ons'unun HAM USD fiyatını döndürür."""
    response = requests.get(METAL_API_URL.format(symbol=symbol), timeout=10)
    response.raise_for_status()
    data = response.json()
    return decimal.Decimal(str(data["price"]))


def ounce_usd_to_gram_try(ons_usd, usd_try):
    """Ons başına USD fiyatından, gram başına TL fiyatına çevirir."""
    gram_usd = ons_usd / GRAM_PER_OUNCE
    return gram_usd * usd_try


def is_tracked(code):
    """
    Bu kod için veritabanında zaten bir FinancialData kaydı var mı?
    Panelden ("Kaynak Kalemleri Seç") açıkça seçilmemiş/oluşturulmamış
    kalemler için robot HİÇBİR ZAMAN otomatik kayıt oluşturmaz - sadece
    zaten var olan kayıtları günceller.
    """
    return FinancialData.objects.filter(code=code).exists()


def upsert(code, name, sell_price, log, buy_price=None, default_multiplier=None, source_time=None,
           previous_close=None):
    """
    ÖNEMLİ: Bu fonksiyon kayıt oluşturulurken (created=True) hariç ASLA
    sell_multiplier, name (görünen ad), is_visible veya display_order
    alanlarına dokunmaz. Panelden/admin'den girilen bu değerler kalıcıdır —
    her kur güncellemesinde (scrape ya da yedek hesap fark etmeksizin)
    korunur. default_multiplier sadece kayıt ilk kez oluşturuluyorsa ya da
    çarpan hâlâ dokunulmamış varsayılan 1 ise, başlangıç için tipik bir
    değer önerir.

    % DEĞİŞİM REFERANSI (previous_sell_price): Borsa panolarındaki "Fark"
    sütunu gibi, bir ÖNCEKİ GÜNÜN SON FİYATINA göre hesaplanır — son 3
    saniyedeki tik'e göre DEĞİL. Yani previous_sell_price gün içinde SADECE
    günün ilk güncellemesinde değişir (dünkü son fiyat = bugünün referansı)
    ve o günün geri kalanında sabit kalır. Böylece %değişim, gün boyunca
    tutarlı ve anlamlı kalır (kaynağın "kapanış fiyatı" kavramı olmadığı
    için, önceki günün son bilinen fiyatı en yakın karşılığıdır).
    """
    sell_price = round(sell_price, 4)
    buy_price = round(buy_price, 4) if buy_price is not None else round(sell_price * BUY_SPREAD, 4)

    mevcut = (
        FinancialData.objects.filter(code=code)
        .values("sell_price", "updated_at")
        .first()
    )

    # NOT: "name" burada BİLEREK defaults'a eklenmiyor - sadece aşağıda
    # created=True olduğunda bir kere yazılıyor. Böylece panelden bir
    # kaleme verdiğin isim, robotun bir sonraki turunda geri değişmez.
    defaults = {
        "sell_price": sell_price,
        "buy_price": buy_price,
    }
    # Kaynağın kendi "son güncelleme" saati. SADECE canlı kaynaktan okunan
    # fiyatlarda yazılır; yedek hesaplamada eski değer kalır, böylece site
    # verinin canlı olmadığını anlayıp ziyaretçiye uyarı gösterebilir.
    if source_time is not None:
        defaults["source_updated_at"] = source_time

    bugun = timezone.localtime(timezone.now()).date()

    if previous_close is not None and previous_close > 0:
        # Kaynak kendi dünkü kapanışını veriyorsa DOĞRUDAN onu kullan: sitede
        # görünen % değişim kaynaktakiyle birebir aynı olur. (Kendi tuttuğumuz
        # "dünkü son fiyat" kaynak değişince ya da robot gece çalışmayınca
        # yanlış kalabiliyordu - ör. gümüş +%10 görünmesi.)
        defaults["previous_sell_price"] = round(previous_close, 4)
    elif mevcut is None:
        # İlk kayıt: referans fiyat kendisi olsun, değişim %0 gösterilsin.
        defaults["previous_sell_price"] = sell_price
    else:
        kayit_gunu = timezone.localtime(mevcut["updated_at"]).date()
        if kayit_gunu < bugun:
            # Bugünün İLK güncellemesi: dünkü SON fiyat, bugünün sabit
            # referansı (kapanış fiyatı yerine) olarak kaydediliyor.
            defaults["previous_sell_price"] = mevcut["sell_price"]
        # else: aynı gün içindeyiz — previous_sell_price'a HİÇ dokunma,
        # gün başında ayarlanan referans günün sonuna kadar sabit kalsın.

    obj, created = FinancialData.objects.update_or_create(
        code=code,
        defaults=defaults,
    )

    if created:
        obj.name = name
        obj.save(update_fields=["name"])

    if default_multiplier is not None and (created or obj.sell_multiplier == 1):
        # Kayıt ilk kez oluşturuluyorsa YA DA çarpan hâlâ dokunulmamış
        # varsayılan 1 ise, tipik piyasa çarpanını başlangıç değeri olarak
        # yaz. Panelden bir değer girildikten sonra bir daha buradan değiştirilmez.
        obj.sell_multiplier = default_multiplier
        obj.save(update_fields=["sell_multiplier"])

    # Grafik için fiyat geçmişi örneği (en fazla 5 dk'da bir yazılır).
    _gecmisi_kaydet(code, buy_price, sell_price)

    # Dedektör: %1'lik birikimli değişimde panel kullanıcısına uyarı düşer.
    if not created:
        _degisimi_denetle(code, obj.name, sell_price)

    # Ziyaretçilerin kurduğu fiyat alarmları (sitedeki çarpanlı satış fiyatına göre).
    fiyat_alarmlarini_denetle(obj)

    durum = "oluşturuldu" if created else "güncellendi"
    log(f"  - {code} {durum}: {sell_price} TL")


def update_all_rates(log=print):
    """
    Tüm altın ve gümüş kurlarını çekip veritabanını günceller. Önce
    canlidoviz.com'dan gerçek Kapalı Çarşı verisini dener; bulamadığı
    kalemler için gold-api.com + exchangerate-api.com'dan hesaplanan yaklaşık
    değere otomatik olarak döner. Ağ hatası olursa exception fırlatır (çağıran
    taraf yakalamalı).
    """
    scraped = {}
    try:
        scraped = fetch_source_prices()
        log(f"canlidoviz.com verisi: {len(scraped)} kalem bulundu.")
    except Exception as exc:
        log(f"canlidoviz.com'dan veri çekilemedi ({exc}), yedek hesaplamaya geçiliyor.")

    fx_rates = fetch_fx_rates()
    usd_try = fx_rates["USD"]

    # Has altın gram fiyatı (diğer tüm gram hesaplarının temeli) - HER ZAMAN
    # takip edilir, panelden seçilmesi gerekmez (bkz. CORE_CODES).
    if "HAS" in scraped:
        alis, satis, zaman, onceki = scraped["HAS"]
        gram_has_try = satis
        has_zaman = zaman
        has_onceki = onceki
        upsert("HAS", GRAM_GOLD_ITEMS["HAS"][0], satis, log, buy_price=alis, source_time=zaman, previous_close=onceki)
    else:
        xau_ons_usd = fetch_metal_ounce_usd("XAU")
        gram_has_try = ounce_usd_to_gram_try(xau_ons_usd, usd_try)
        has_zaman = None  # yedek hesap: canlı değil, kaynak saati yazılmaz
        has_onceki = None
        upsert("HAS", GRAM_GOLD_ITEMS["HAS"][0], gram_has_try, log)

    # --- AŞAĞIDAKİLERİN HEPSİ SEÇİME BAĞLI ---
    # Her biri SADECE panelden ("Kaynak Kalemleri Seç") daha önce seçilmiş,
    # yani veritabanında zaten bir kaydı varsa güncellenir (bkz. is_tracked).
    # Seçilmemiş bir kalem için robot hiçbir zaman otomatik kayıt oluşturmaz.

    # Diğer gram bazlı altınlar (22-14 kaynak siteden, 8 ayar hesaplanan)
    for code, (name, ayar) in GRAM_GOLD_ITEMS.items():
        if code == "HAS" or not is_tracked(code):
            continue
        if code in scraped:
            alis, satis, zaman, onceki = scraped[code]
            upsert(code, name, satis, log, buy_price=alis, source_time=zaman, previous_close=onceki)
        else:
            carpan = MILYEM_ORANLARI[ayar]
            upsert(code, name, gram_has_try * carpan, log, source_time=has_zaman,
                   previous_close=has_onceki * carpan if has_onceki else None)

    # Sikke/ölçü bazlı altınlar (kaynak siteden çekilebilenler + fallback formülü olanlar)
    for code, (name, gramaj, ayar, default_multiplier) in COIN_GOLD_ITEMS.items():
        if not is_tracked(code):
            continue
        if code in scraped:
            alis, satis, zaman, onceki = scraped[code]
            upsert(code, name, satis, log, buy_price=alis, source_time=zaman, previous_close=onceki)
        else:
            carpan = MILYEM_ORANLARI[ayar]
            upsert(code, name, gram_has_try * carpan * gramaj, log, default_multiplier=default_multiplier)

    # "Eski Çeyrek", "Eski Yarım", "Gram Altın (KÇ)" ve "5'li Ata" gibi kalemler - SADECE kaynak siteden canlı
    # çekilebilir, fallback formülü yok. Kaynağa erişilemezse bu turda
    # güncellenmezler (son bilinen fiyat sitede kalmaya devam eder).
    for code, name in EXTRA_SOURCE_ONLY_ITEMS.items():
        if not is_tracked(code):
            continue
        if code in scraped:
            alis, satis, zaman, onceki = scraped[code]
            upsert(code, name, satis, log, buy_price=alis, source_time=zaman, previous_close=onceki)
        else:
            log(f"  - {code}: kaynak siteden veri gelmedi, bu turda güncellenmedi.")

    # Ons altın (TL) - kendi hesabımız, has altından türetilir. Kaynak sitede
    # ayrı bir "Ons Altın (TL)" satırı olmadığı için HER ZAMAN hesaplanarak yazılır.
    if is_tracked("ONS"):
        ons_try = gram_has_try * GRAM_PER_OUNCE
        upsert("ONS", "Ons Altın (TL)", ons_try, log, source_time=has_zaman,
               previous_close=has_onceki * GRAM_PER_OUNCE if has_onceki else None)

    # Ons altın (USD) - Piyasa Durumu başlığındaki hızlı özet için
    if is_tracked("ONSUSD"):
        if "ONSUSD" in scraped:
            alis, satis, zaman, onceki = scraped["ONSUSD"]
            upsert("ONSUSD", "Ons Altın (USD)", satis, log, buy_price=alis, source_time=zaman, previous_close=onceki)
        else:
            xau_ons_usd = fetch_metal_ounce_usd("XAU")
            upsert("ONSUSD", "Ons Altın (USD)", xau_ons_usd, log)

    # Gram gümüş
    if is_tracked("GUMUS"):
        if "GUMUS" in scraped:
            alis, satis, zaman, onceki = scraped["GUMUS"]
            upsert("GUMUS", "Gram Gümüş", satis, log, buy_price=alis, source_time=zaman, previous_close=onceki)
        else:
            xag_ons_usd = fetch_metal_ounce_usd("XAG")
            gram_gumus_try = ounce_usd_to_gram_try(xag_ons_usd, usd_try)
            upsert("GUMUS", "Gram Gümüş", gram_gumus_try, log)
