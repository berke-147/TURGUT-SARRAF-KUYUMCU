/*
 * Piyasa Durumu kartlarını sayfayı yeniden yüklemeden günceller.
 * store/views.py -> rates_api uç noktasını periyodik olarak çağırır.
 *
 * Not: Bu sadece EKRANI veritabanındaki en güncel değerle senkron tutar.
 * Değerlerin gerçekten tazelenmesi için "python manage.py update_rates"
 * komutunun sunucu tarafında düzenli aralıklarla çalışması gerekir.
 */
(function () {
  var REFRESH_MS = 10000; // ana sayfa kartları 10 saniyede bir güncellenir

  /*
   * Sunucu yükünü azaltmak için: sekme arka plandayken (görünmüyorken)
   * istek atılmaz; sekmeye geri dönülünce hemen bir kez tazelenir.
   * board.js, market-detail.js ve converter.js de bunu kullanır.
   */
  window.turgutPeriyodikCalistir = function (fn, ms) {
    fn();
    setInterval(function () { if (!document.hidden) fn(); }, ms);
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) fn();
    });
  };

  /*
   * Ortak yardımcı (board.js, market-detail.js, converter.js de kullanır):
   * API'den gelen kalemlerde HAS'ın "stale" (bayat) bayrağına bakıp
   * sayfadaki [data-stale-warning] uyarısını gösterir/gizler. Kaynağın
   * kendi saatini (source_updated_at) Date olarak döndürür (yoksa null).
   */
  function kaynakSaatiniBul(items) {
    var has = null;
    for (var i = 0; i < items.length; i++) {
      if (items[i].code === 'HAS') { has = items[i]; break; }
    }
    var bayat = has ? !!has.stale : false;
    var zaman = has && has.source_updated_at ? new Date(has.source_updated_at) : null;
    return { bayat: bayat, zaman: zaman };
  }

  // Saatler her zaman Türkiye saatiyle gösterilir (ziyaretçi yurt dışında olsa bile).
  window.turgutSaatYaz = function (tarih) {
    if (!tarih) return '--:--:--';
    return tarih.toLocaleTimeString('tr-TR', { timeZone: 'Europe/Istanbul' });
  };

  window.turgutKaynakSaati = function (item) {
    if (!item || !item.source_updated_at) return '--:--:--';
    return window.turgutSaatYaz(new Date(item.source_updated_at));
  };

  window.turgutBayatVeriKontrol = function (items) {
    var durum = kaynakSaatiniBul(items || []);
    document.querySelectorAll('[data-stale-warning]').forEach(function (el) {
      el.hidden = !durum.bayat;
      var saatEl = el.querySelector('[data-stale-time]');
      if (saatEl && durum.zaman) {
        saatEl.textContent = durum.zaman.toLocaleString('tr-TR', {
          day: '2-digit', month: '2-digit', year: 'numeric',
          hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Istanbul',
        });
      }
    });
    return durum;
  };

  document.addEventListener('DOMContentLoaded', function () {
    var grid = document.getElementById('rate-grid');
    if (!grid) return;
    // /piyasa-durumu/ sayfasındaki koyu tema pano board.js tarafından yönetilir.
    if (grid.classList.contains('price-board')) return;

    var ratesUrl = grid.getAttribute('data-rates-url');
    if (!ratesUrl) return;

    var note = document.getElementById('rate-updated-note');

    function formatTL(value) {
      var num = parseFloat(value);
      if (isNaN(num)) return value;
      return num.toLocaleString('tr-TR', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + ' TL';
    }

    function refreshRates() {
      fetch(ratesUrl, { cache: 'no-store' })
        .then(function (response) {
          if (!response.ok) throw new Error('İstek başarısız: ' + response.status);
          return response.json();
        })
        .then(function (items) {
          items.forEach(function (item) {
            var card = grid.querySelector('[data-code="' + item.code + '"]');
            if (!card) return;

            var priceEl = card.querySelector('[data-field="price"]');
            var buyEl = card.querySelector('[data-field="buy"]');
            var changeEl = card.querySelector('[data-field="change"]');

            if (priceEl) priceEl.textContent = formatTL(item.final_sell_price);
            if (buyEl) buyEl.textContent = 'Alış: ' + formatTL(item.buy_price);

            if (changeEl) {
              var pct = parseFloat(item.change_percent);
              if (isNaN(pct)) pct = 0;
              var sign = pct > 0 ? '+' : '';
              changeEl.textContent = sign + pct.toFixed(2) + '%';
              changeEl.classList.remove('up', 'down');
              if (pct > 0) changeEl.classList.add('up');
              else if (pct < 0) changeEl.classList.add('down');
            }
          });

          // "Son güncelleme" = kaynağın fiyatı yayınladığı saat (tarayıcının
          // saati değil) - veri donarsa bu saat de donar, uyarı da çıkar.
          var durum = window.turgutBayatVeriKontrol(items);
          if (note) {
            note.textContent = 'Son güncelleme: ' + window.turgutSaatYaz(durum.zaman);
          }
        })
        .catch(function (err) {
          console.error('Kur verisi güncellenemedi:', err);
        });
    }

    window.turgutPeriyodikCalistir(refreshRates, REFRESH_MS);
  });
})();
