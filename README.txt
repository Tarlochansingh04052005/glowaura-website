
# GlowAura — Final One-File Build

## Quickstart
```bash
python -m venv venv
venv\Scripts\activate   # Windows
# source venv/bin/activate  # macOS/Linux

pip install -r requirements.txt
python glow_all_in_one.py
```
Open http://127.0.0.1:5000

**Admin login:** admin@glow.com / admin123

## Highlights
- 220+ seeded products with **unique** auto‑generated images + neat descriptions
- Customer homepage with brand/category/new/bestseller/budget/staff-picks sections
- Shop with search + brand/category filters
- Product pages, Cart, Checkout (simulated UPI)
- Orders page: shows line items + shipment status
- Admin Dashboard: KPIs, 7 charts (revenue/category/brand, units by category, orders per day, sales 30d, category share, top products, weekday revenue), recent orders
- Admin Orders: mark Shipped/Delivered, Clear all orders, Export orders CSV
- Admin Products: full CRUD + image upload + regenerate all images
- Windows‑safe SQLite
- Clean dark luxury UI (colors unchanged)
