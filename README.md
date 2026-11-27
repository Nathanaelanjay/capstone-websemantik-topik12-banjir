# Tahap 1 — Sistem Inferensi Mitigasi Risiko Bencana Banjir & Rute Evakuasi (Topik 12)

SDG 11 (Target 11.5) & SDG 13 (Target 13.1) · Studi kasus Jabodetabek · IN264 Web Semantik

## Isi paket
| Folder/file | Isi |
|---|---|
| `ontology/ontology_tbox.ttl` | T-Box Turtle: 53 kelas (single root `ex:EntitasMitigasiBanjir`), 37 object property, 32 datatype property, 31 `rdfs:subPropertyOf`, 447 `ex:search_terms` |
| `ontology/swrl_rules_rancangan.txt` | Rancangan aturan inferensi R1–R8 (diimplementasikan di Tahap 4) |
| `data/structured/*.csv` | 11 tabel A-Box terstruktur |
| `data/unstructured/korpus_teks.jsonl` + `txt/` | 16 dokumen (4 regulasi + 12 berita/laporan) untuk NER & SBERT di Tahap 2 |
| `scripts/validate_tbox.py` | Validator sintaks & logika V01–V14 |
| `scripts/gen_taxonomy_dot.py` | Membangkitkan diagram taksonomi dari TTL |
| `diagrams/` | `taksonomi_kelas.png/svg/dot`, `arsitektur.png/svg/dot` |

## Menjalankan validator
```bash
cd scripts
pip install rdflib          # opsional; tanpa rdflib dipakai parser bawaan
python validate_tbox.py ../ontology/ontology_tbox.ttl
```
Diagram ulang: `python gen_taxonomy_dot.py ../ontology/ontology_tbox.ttl ../diagrams/taksonomi_kelas.dot && dot -Tpng ../diagrams/taksonomi_kelas.dot -o ../diagrams/taksonomi_kelas.png`

## Kamus data — catatan penting
- Setiap CSV memiliki kolom `status_data`: **faktual** (dari sumber publik, URL di kolom `sumber`) atau **simulasi** (dibuat tim untuk menguji aturan inferensi).
- Data simulasi: `indeks_ancaman/kerentanan/kapasitas` (wilayah.csv), `kapasitas_jiwa` (lokasi_pengungsian.csv), seluruh `rute_evakuasi.csv`, sebagian `ruas_jalan.csv`, dan 3 lokasi pengungsian berlabel "(simulasi)".
- Koordinat 4 pos pantau bertanda `perkiraan-perlu-verifikasi`; relasi `sungai_dilalui` dan `pos_pantau_referensi` per kelurahan adalah pemetaan tim yang perlu diverifikasi dengan peta BPBD.
- Ambang siaga pos pantau mengikuti kriteria Dinas PU DKI (dikutip Bisnis.com, 2014); verifikasi dengan ambang terbaru BPBD/Dinas SDA DKI sebelum Tahap 4.
- `bacaan_tma.csv` menyimpan `status_dilaporkan` apa adanya; beberapa tidak cocok dengan ambang (mis. PA Karet 530 cm dilaporkan Siaga 4). Ini disengaja sebagai bukti ambiguitas; reasoner menghitung ulang status dari angka.
- Teks berita di korpus adalah parafrase tim (bukan salinan artikel); teks regulasi dikutip langsung.
