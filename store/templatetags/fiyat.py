"""
Fiyatları Türkçe biçimde göstermek için şablon filtresi.

    {% load fiyat %}
    {{ urun.hesapla_fiyat|tl }}      -> 112.798,58
    {{ veri.final_sell_price|tl:0 }} -> 6.075

Django'nun kendi yerelleştirmesi binlik ayracı koymuyor ve Decimal'leri
4 ondalıkla ("6075,2500") gösteriyordu; bu filtre her zaman sabit sayıda
ondalık ve nokta binlik ayracı kullanır.
"""
import decimal

from django import template

register = template.Library()


@register.filter
def tl(deger, ondalik=2):
    if deger in (None, ''):
        return '-'
    try:
        sayi = decimal.Decimal(str(deger))
        ondalik = int(ondalik)
    except (decimal.InvalidOperation, ValueError, TypeError):
        return deger
    metin = f"{sayi:,.{ondalik}f}"  # 112,798.58
    return metin.replace(",", "X").replace(".", ",").replace("X", ".")
