"""
Her sayfada (base.html içinde) kullanılabilecek SEO/pazarlama ayarlarını
şablonlara taşır. Bu sayede her view fonksiyonuna tek tek context eklemek
gerekmez - settings.py'deki değerler otomatik olarak her template'te
{{ ga4_measurement_id }}, {{ business_name }} gibi hazır gelir.
"""
import logging

from django.conf import settings
from django.db import DatabaseError

logger = logging.getLogger(__name__)


def _site_ayarlari():
    """
    Panelden düzenlenen site ayarları. Veritabanı tablosu henüz yoksa
    (ör. canlıda migrate çalışmadan kod güncellendiyse) site ÇÖKMEZ,
    varsayılan değerlerle (kaydedilmemiş boş bir nesneyle) devam eder.
    """
    from .models import SiteAyarlari
    try:
        return SiteAyarlari.al()
    except DatabaseError:
        logger.warning("Site ayarları okunamadı (migrate çalıştırıldı mı?)", exc_info=True)
        return SiteAyarlari()


def seo_settings(request):
    return {
        'site_domain': getattr(settings, 'SITE_DOMAIN', ''),
        'ga4_measurement_id': getattr(settings, 'GA4_MEASUREMENT_ID', ''),
        'google_site_verification': getattr(settings, 'GOOGLE_SITE_VERIFICATION', ''),
        'business_name': getattr(settings, 'BUSINESS_NAME', ''),
        'business_phone': getattr(settings, 'BUSINESS_PHONE', ''),
        'business_street_address': getattr(settings, 'BUSINESS_STREET_ADDRESS', ''),
        'business_city': getattr(settings, 'BUSINESS_CITY', ''),
        'business_postal_code': getattr(settings, 'BUSINESS_POSTAL_CODE', ''),
        'business_latitude': getattr(settings, 'BUSINESS_LATITUDE', ''),
        'business_longitude': getattr(settings, 'BUSINESS_LONGITUDE', ''),
        'business_maps_url': (
            f"https://www.google.com/maps/search/?api=1&query="
            f"{getattr(settings, 'BUSINESS_LATITUDE', '')},{getattr(settings, 'BUSINESS_LONGITUDE', '')}"
        ),
        'whatsapp_number': getattr(settings, 'WHATSAPP_NUMBER', ''),
        'yasal_metin_tarihi': getattr(settings, 'YASAL_METIN_TARIHI', ''),
        'kvkk_iletisim_eposta': getattr(settings, 'KVKK_ILETISIM_EPOSTA', ''),
        'site_ayarlari': _site_ayarlari(),
    }
