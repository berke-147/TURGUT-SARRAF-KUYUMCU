"""
Görselleri küçültülmüş, tembel yüklenen (lazy) <img> etiketi olarak basar.

    {% load gorsel %}
    {% kucuk_img urun.kapak_gorseli 600 urun.name %}
    {% kucuk_img haber.image 800 haber.title sinif="..." oncelikli=True %}

oncelikli=True: sayfanın üstündeki ana görsel için (lazy yüklenmez).
"""
from django import template
from django.utils.html import format_html

from ..gorsel_isleme import kucuk_kopya

register = template.Library()


@register.simple_tag
def kucuk_img(dosya_alani, genislik, alt='', sinif='', oncelikli=False, kimlik=''):
    url, g, y = kucuk_kopya(dosya_alani, int(genislik))
    if not url:
        return ''
    oznitelikler = format_html('src="{}" alt="{}"', url, alt)
    if g and y:
        oznitelikler += format_html(' width="{}" height="{}"', g, y)
    if sinif:
        oznitelikler += format_html(' class="{}"', sinif)
    if kimlik:
        oznitelikler += format_html(' id="{}"', kimlik)
    if oncelikli:
        oznitelikler += format_html(' fetchpriority="high"')
    else:
        oznitelikler += format_html(' loading="lazy" decoding="async"')
    return format_html('<img {}>', oznitelikler)


@register.simple_tag
def kucuk_url(dosya_alani, genislik):
    url, _, _ = kucuk_kopya(dosya_alani, int(genislik))
    return url or ''
