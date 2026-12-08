"""
Yüklenen görselleri küçültme yardımcıları.

1) Yeni yüklenen ürün/haber/blog görselleri kaydedilirken en uzun kenarı
   MAKS_KENAR pikseli geçmeyecek şekilde küçültülür (telefondan çekilmiş
   5-10 MB'lık fotoğraflar sunucuda yer kaplamasın, sayfa yavaşlamasın).
2) Listelerde/kartlarda kullanılan küçük kopyalar (thumbnail) ilk ihtiyaç
   anında media/kucuk/<genişlik>/ altına bir kez üretilir, sonra hep o
   dosya kullanılır. Eski yüklenmiş görseller için de otomatik çalışır.

Herhangi bir hata (bozuk dosya, izin sorunu) sayfayı ASLA bozmaz; o durumda
orijinal görsel kullanılır.
"""
import logging
import os

from django.conf import settings

logger = logging.getLogger(__name__)

MAKS_KENAR = 1600
JPEG_KALITE = 82


def _pil():
    from PIL import Image, ImageOps
    return Image, ImageOps


def _kaydet(img, yol, bicim):
    if bicim == 'JPEG' and img.mode not in ('RGB', 'L'):
        img = img.convert('RGB')
    secenekler = {'optimize': True}
    if bicim == 'JPEG':
        secenekler.update(quality=JPEG_KALITE, progressive=True)
    elif bicim == 'WEBP':
        secenekler.update(quality=JPEG_KALITE)
    img.save(yol, bicim, **secenekler)


def yukleneni_kucult(dosya_alani):
    """
    Model kaydedildikten sonra çağrılır: görsel MAKS_KENAR'dan büyükse
    yerinde küçültülür. Zaten küçükse dokunulmaz.
    """
    if not dosya_alani:
        return
    try:
        yol = dosya_alani.path
    except (NotImplementedError, ValueError):
        return
    try:
        Image, ImageOps = _pil()
        with Image.open(yol) as img:
            bicim = img.format or 'JPEG'
            if max(img.size) <= MAKS_KENAR:
                return
            img = ImageOps.exif_transpose(img)
            img.thumbnail((MAKS_KENAR, MAKS_KENAR))
            _kaydet(img, yol, bicim)
    except Exception:
        logger.warning("Görsel küçültülemedi: %s", yol, exc_info=True)


def kucuk_kopya(dosya_alani, genislik):
    """
    Görselin en fazla `genislik` piksel genişliğinde bir kopyasını üretir
    (yoksa) ve (url, genişlik, yükseklik) döndürür. Hata olursa orijinal
    görselin url'si, ölçü bilgisi olmadan döner.
    """
    if not dosya_alani:
        return None, None, None
    try:
        orijinal_url = dosya_alani.url
    except ValueError:
        return None, None, None

    try:
        kaynak = dosya_alani.path
        goreli = dosya_alani.name.replace('\\', '/')
        kok, uzanti = os.path.splitext(goreli)
        if uzanti.lower() not in ('.jpg', '.jpeg', '.png', '.webp'):
            return orijinal_url, None, None
        hedef_goreli = f"kucuk/{genislik}/{kok}{uzanti.lower()}"
        hedef = os.path.join(settings.MEDIA_ROOT, hedef_goreli)

        Image, ImageOps = _pil()
        if not os.path.exists(hedef) or os.path.getmtime(hedef) < os.path.getmtime(kaynak):
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            with Image.open(kaynak) as img:
                bicim = img.format or 'JPEG'
                img = ImageOps.exif_transpose(img)
                if img.width > genislik:
                    oran = genislik / img.width
                    img = img.resize((genislik, max(1, round(img.height * oran))), Image.LANCZOS)
                _kaydet(img, hedef, bicim)
        with Image.open(hedef) as kucuk:
            g, y = kucuk.size
        return settings.MEDIA_URL + hedef_goreli, g, y
    except Exception:
        logger.warning("Küçük görsel üretilemedi: %s", getattr(dosya_alani, 'name', ''), exc_info=True)
        return orijinal_url, None, None
