# Sample files

Made-up suppliers, numbers and prices. **Never put a real supplier invoice here.**

| File | What it shows |
|---|---|
| `invoice_hebrew.pdf` | Hebrew tax invoice, prices before VAT, a delivery charge |
| `invoice_photo.jpg` | Tilted "phone photo" with Italian names, prices including VAT, a magnum and a general discount |

The `.json` next to each file is a correct reading of it (`ExtractedInvoice`). Tests use it as the
fake AI's answer, and the optional live test compares the real AI with it.

Re-create the files with `docker compose exec api python fixtures/make_samples.py`.

`pos_sales.csv` is a made-up POS export with title lines, a glass, a refund, a food item, a bad date and a total row.
