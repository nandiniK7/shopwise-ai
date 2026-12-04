# Demo catalogue (seed data)

**Everything in this folder is DEMO data.** The providers are fictional shops
(`DemoMart (demo)`, `SampleBazaar (demo)`, `QuickCart Demo (demo)`), every price is
illustrative, and nothing here comes from, or claims to come from, a real retailer.
ShopWise has no live retailer integrations in the MVP (PRD §6, ADR-012).

Brand and product names are real grocery brands so that matching can be exercised
realistically; their prices, availability and pack ranges here are invented.

| File | Contents |
|---|---|
| `categories.json` | Two-level category tree; child slugs match the parser's category hints |
| `brands.json` | Brands and spelling aliases (the parser and matcher read these from the database) |
| `providers.json` | Fictional providers and a demo price factor per provider |
| `product_families.json` | Product families with pack sizes and an illustrative base price per kg / litre / piece |

`app/providers/seed.py` expands each family into one product per pack size and derives a
deterministic demo price per provider (pack-size discount, provider factor, small stable
variation), MRP, and availability. All arithmetic is `Decimal`.

```bash
cd backend
python -m uv run python -m app.maintenance seed-catalogue     # idempotent: safe to re-run
```

Every product and offer is stored with `data_source = 'seed'`, and the UI labels every
such price "Demo price".
