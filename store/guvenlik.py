"""
Basit, ek paket gerektirmeyen kötüye kullanım korumaları:
- Panel girişinde hatalı deneme sınırı (kaba kuvvet / şifre tahmini)
- İletişim formunda IP başına mesaj sınırı

Sayaçlar Django önbelleğinde (settings.CACHES - dosya tabanlı) tutulur,
böylece sunucudaki birden fazla Python süreci aynı sayacı görür.
"""
from django.core.cache import cache


def istemci_ip(request):
    """Ziyaretçinin IP adresi (cPanel/Passenger'da REMOTE_ADDR gerçek IP'dir)."""
    return request.META.get('REMOTE_ADDR', '') or 'bilinmiyor'


def sayac(anahtar):
    return cache.get(anahtar, 0)


def sayac_artir(anahtar, sure_saniye):
    """Sayacı 1 artırır; ilk artışta süre başlar, süre dolunca sıfırlanır."""
    if cache.add(anahtar, 1, sure_saniye):
        return 1
    try:
        return cache.incr(anahtar)
    except ValueError:  # bu arada süresi dolduysa
        cache.set(anahtar, 1, sure_saniye)
        return 1


def sayac_sifirla(anahtar):
    cache.delete(anahtar)
