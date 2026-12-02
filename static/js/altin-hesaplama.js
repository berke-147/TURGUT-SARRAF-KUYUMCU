/*
 * Altın hesaplama (sepet) aracı.
 * Her satır: altın türü + miktar. Sarrafiye kalemleri adetle, "GR:<milyem>"
 * seçenekleri gramla hesaplanır (has altın fiyatı x milyem x gram).
 * Başlangıç fiyatları sayfaya gömülüdür (#hesap-baslangic); sayfa açıkken
 * /api/kurlar/ üzerinden 30 saniyede bir güncellenir.
 */
(function () {
  document.addEventListener('DOMContentLoaded', function () {
    var kutu = document.getElementById('altin-hesap');
    if (!kutu) return;

    var satirlar = document.getElementById('hesap-satirlar');
    var sablon = document.getElementById('hesap-satir-sablon');
    var toplamAlis = document.getElementById('hesap-toplam-alis');
    var toplamSatis = document.getElementById('hesap-toplam-satis');
    var not = document.getElementById('hesap-not');
    var fiyatlar = {};
    var sayac = 0;

    try {
      fiyatlar = JSON.parse(document.getElementById('hesap-baslangic').textContent);
    } catch (e) { fiyatlar = {}; }

    function tl(sayi) {
      return sayi.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' TL';
    }

    function birimFiyat(tur) {
      if (tur.indexOf('GR:') === 0) {
        var has = fiyatlar.HAS;
        if (!has) return null;
        var milyem = parseFloat(tur.slice(3));
        return { buy: parseFloat(has.buy) * milyem, sell: parseFloat(has.sell) * milyem };
      }
      var k = fiyatlar[tur];
      return k ? { buy: parseFloat(k.buy), sell: parseFloat(k.sell) } : null;
    }

    function hesapla() {
      var alis = 0, satis = 0;
      satirlar.querySelectorAll('.hesap-satir').forEach(function (satir) {
        var tur = satir.querySelector('.hesap-tur').value;
        var miktar = parseFloat(String(satir.querySelector('.hesap-miktar').value).replace(',', '.'));
        satir.querySelector('.hesap-birim').textContent = tur.indexOf('GR:') === 0 ? 'gram' : 'adet';
        var f = birimFiyat(tur);
        var tutarEl = satir.querySelector('.hesap-satir-tutar');
        if (!f || isNaN(miktar) || miktar < 0) { tutarEl.textContent = '-'; return; }
        alis += f.buy * miktar;
        satis += f.sell * miktar;
        tutarEl.textContent = tl(f.buy * miktar);
      });
      toplamAlis.textContent = tl(alis);
      toplamSatis.textContent = tl(satis);
    }

    function satirEkle(tur, miktar) {
      var parca = sablon.content.cloneNode(true);
      var satir = parca.querySelector('.hesap-satir');
      sayac += 1;
      ['tur', 'miktar'].forEach(function (ad) {
        var etiket = satir.querySelector('[data-for="' + ad + '"]');
        var alan = satir.querySelector('.hesap-' + ad);
        alan.id = 'hesap-' + ad + '-' + sayac;
        etiket.setAttribute('for', alan.id);
      });
      if (tur) satir.querySelector('.hesap-tur').value = tur;
      if (miktar) satir.querySelector('.hesap-miktar').value = miktar;
      satirlar.appendChild(parca);
      hesapla();
    }

    satirlar.addEventListener('input', hesapla);
    satirlar.addEventListener('change', hesapla);
    satirlar.addEventListener('click', function (e) {
      if (!e.target.classList.contains('hesap-sil')) return;
      e.target.closest('.hesap-satir').remove();
      hesapla();
    });
    document.getElementById('hesap-satir-ekle').addEventListener('click', function () { satirEkle(); });

    // Örnek başlangıç: 1 çeyrek + 10 gram 22 ayar bilezik
    if (fiyatlar.CEYREK) satirEkle('CEYREK', 1);
    if (fiyatlar.HAS) satirEkle('GR:0.916', 10);
    if (!satirlar.children.length) satirEkle();

    function guncelle() {
      if (document.hidden) return;
      fetch(kutu.getAttribute('data-rates-url'), { headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (veri) {
          if (!veri) return;
          veri.forEach(function (k) {
            if (k.code === 'TRY' || k.code === 'ONSUSD') return;
            fiyatlar[k.code] = { buy: k.buy_price, sell: k.final_sell_price };
          });
          hesapla();
          not.textContent = 'Fiyatlar güncellendi: ' + new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
        })
        .catch(function () {});
    }
    setInterval(guncelle, 30000);
  });
})();
