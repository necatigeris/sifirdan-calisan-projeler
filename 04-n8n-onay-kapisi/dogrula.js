// Gelen isteği kontrol et: eksik alan, uzunluk, yasaklı ifade, tekrar
const b = $json.body || {};
const hatalar = [];
const id = String(b.id ?? '').trim();
const baslik = String(b.baslik ?? '').trim();
const metin = String(b.metin ?? '').trim();

if (!id) hatalar.push('id zorunlu');
if (baslik.length < 3 || baslik.length > 120) hatalar.push('baslik 3-120 karakter olmalı');
if (metin.length < 10 || metin.length > 2000) hatalar.push('metin 10-2000 karakter olmalı');

const yasakli = ['şifre', 'kredi kartı', 'iban'];
// Türkçede 'I' küçülünce 'ı' olur: IBAN → ıban. Karşılaştırmadan önce ı'yı i yap.
const kucult = s => s.toLocaleLowerCase('tr').replace(/ı/g, 'i');
const tum = kucult(baslik + ' ' + metin);
for (const w of yasakli) if (tum.includes(kucult(w))) hatalar.push('yasaklı ifade: ' + w);

// Aynı id ikinci kez gelirse işleme alma (akış aktifken kalıcı)
const veri = $getWorkflowStaticData('global');
veri.islenen = veri.islenen || [];
let durum = hatalar.length ? 'hata' : 'gecerli';
if (durum === 'gecerli' && veri.islenen.includes(id)) durum = 'tekrar';
if (durum === 'gecerli') veri.islenen = [...veri.islenen, id].slice(-500);

return { json: { durum, hatalar, id, baslik, metin } };
