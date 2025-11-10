
import os, random, textwrap
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from PIL import Image, ImageDraw, ImageFont

# ---------------------- Config ----------------------
APP_NAME = "GlowAura"
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "shop.db")
STATIC_DIR = os.path.join(BASE_DIR, "static")
IMG_DIR = os.path.join(STATIC_DIR, "images", "products")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

os.makedirs(IMG_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {"png","jpg","jpeg","webp"}

# ---------------------- Models ----------------------
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    email = Column(String, unique=True)
    password_hash = Column(String)
    role = Column(String, default="customer")

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    brand = Column(String)
    category = Column(String)
    price = Column(Integer)
    stock = Column(Integer)
    image_url = Column(Text)
    description = Column(Text)
    cost_price = Column(Integer)

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer)
    total_amount = Column(Integer)
    status = Column(String)
    order_date = Column(DateTime, default=datetime.utcnow)
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    product_id = Column(Integer)
    qty = Column(Integer)
    price = Column(Integer)
    order = relationship("Order", back_populates="items")

class Shipment(Base):
    __tablename__ = "shipments"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, unique=True)
    status = Column(String)  # pending, shipped, delivered
    shipped_at = Column(DateTime)
    delivered_at = Column(DateTime)

# ---------------------- App/DB ----------------------
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "glowaura_secret")

# Database configuration: prefer DATABASE_URL (Postgres on PaaS) and fall back to local SQLite
DB_URL = os.getenv("DATABASE_URL") or os.getenv("SQLALCHEMY_DATABASE_URI")
if DB_URL:
  # Normalize older postgres scheme (some providers return postgres://)
  if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql://", 1)
  # If running on a managed PaaS (Render/Railway/Heroku) they'll provide DATABASE_URL
  # Use pool_pre_ping to avoid stale connections in managed environments.
  engine = create_engine(DB_URL, pool_pre_ping=True)
else:
  # Windows-safe sqlite URL for local development
  engine = create_engine("sqlite:///" + DB_PATH.replace("\\\\", "/"), connect_args={"check_same_thread": False})

Base.metadata.create_all(engine)
SessionLocal = scoped_session(sessionmaker(bind=engine))

def get_db():
    return SessionLocal()

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please login to continue.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id") or session.get("role") != "admin":
            flash("Admin access required.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper

@app.context_processor
def inject_user():
    return {"user_name": session.get("user_name"), "role": session.get("role")}

# ---------------------- Templates & Assets ----------------------
TEMPLATES = {
"base.html": """<!doctype html>
<html>
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>www.glowaura.com</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/static/styles.css">
  <script defer src="https://cdn.jsdelivr.net/npm/chart.js"></script>
</head>
<body>
  <div class="nav">
    <div class="container row" style="justify-content:space-between">
      <div class="row">
        <a class="brand" href="/">www.glowaura.com</a>
        <a href="/shop">Shop</a>
      </div>
      <div class="row">
        {% if session.get('user_id') %}
          <span class="muted">Hi, {{ user_name }}</span>
          {% if session.get('role') == 'admin' %}<a class="btn btn-ghost" href="{{ url_for('admin_home') }}">Admin</a><a class="btn btn-ghost" href="{{ url_for('admin_orders') }}">Admin Orders</a>{% endif %}
          <a class="btn btn-ghost" href="{{ url_for('orders') }}">Orders</a>
          <a class="btn btn-ghost" href="{{ url_for('logout') }}">Logout</a>
        {% else %}
          <a class="btn btn-ghost" href="{{ url_for('login') }}">Login</a>
          <a class="btn btn-ghost" href="{{ url_for('register') }}">Register</a>
        {% endif %}
        <a class="btn btn-pink" href="{{ url_for('cart') }}">Cart</a>
      </div>
    </div>
  </div>
  <div class="container">
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}{% for cat,msg in messages %}<div class="card">{{ msg }}</div>{% endfor %}{% endif %}
    {% endwith %}
    {% block body %}{% endblock %}
    <div class="footer">© 2025 GlowAura • Luxury beauty, delivered</div>
  </div>
</body>
</html>""",
"index.html": """{% extends "base.html" %}{% block body %}
<section class="hero">
  <div class="hero-inner">
    <div class="kicker">Welcome to GlowAura</div>
    <h1>Discover your next obsession</h1>
    <p class="muted">Shop by brand, explore new arrivals, and browse top categories at a glance.</p>
    <div class="row" style="margin-top:14px">
      <a href="{{ url_for('shop') }}" class="btn btn-pink">Browse All Products</a>
      <a href="{{ url_for('cart') }}" class="btn btn-ghost">View Cart</a>
    </div>
  </div>
</section>
<h3 style="margin:8px 0">Shop by Brand</h3>
<div class="card">
  <div class="row" style="gap:8px;flex-wrap:wrap">
    {% set brands = [] %}
    {% for p in products %}{% if p.brand not in brands %}{% set _ = brands.append(p.brand) %}{% endif %}{% endfor %}
    {% for b in brands[:10] %}<a class="btn btn-ghost" href="{{ url_for('shop') }}?brand={{ b|urlencode }}">{{ b }}</a>{% endfor %}
  </div>
</div>
<h3 style="margin:8px 0">New Arrivals</h3>
<div class="grid grid-4">
  {% for p in (products|sort(attribute='id', reverse=True))[:8] %}
  <div class="product"><img src="{{ p.image_url }}" alt="{{ p.name }}" style="width:100%;height:180px;object-fit:cover"><div style="padding:12px"><div class="muted" style="font-size:12px">{{ p.brand }} • {{ p.category }}</div><div style="margin:6px 0;font-weight:700">{{ p.name }}</div><div class="row" style="justify-content:space-between"><div style="font-weight:800">₹{{ p.price }}</div><div><a class="btn btn-ghost" href="{{ url_for('product', id=p.id) }}">View</a><a class="btn btn-pink" href="{{ url_for('add', id=p.id) }}">Add</a></div></div></div></div>
  {% endfor %}
</div>
<h3 style="margin:16px 0">Top Categories</h3>
<div class="grid grid-4">
  {% set cats = [] %}{% for p in products %}{% if p.category not in cats %}{% set _ = cats.append(p.category) %}{% endif %}{% endfor %}
  {% for c in cats[:8] %}<div class="card"><div class="row" style="justify-content:space-between"><div style="font-weight:700">{{ c }}</div><a class="btn btn-pink" href="{{ url_for('shop') }}?category={{ c|urlencode }}">Shop</a></div></div>{% endfor %}
</div>
<h3 style="margin:16px 0">Bestsellers</h3>
<div class="grid grid-4">
  {% for p in (products|sort(attribute='price', reverse=True))[:8] %}
  <div class="product"><img src="{{ p.image_url }}" alt="{{ p.name }}" style="width:100%;height:180px;object-fit:cover"><div style="padding:12px"><div class="muted" style="font-size:12px">{{ p.brand }} • {{ p.category }}</div><div style="margin:6px 0;font-weight:700">{{ p.name }}</div><div class="row" style="justify-content:space-between"><div style="font-weight:800">₹{{ p.price }}</div><div><a class="btn btn-ghost" href="{{ url_for('product', id=p.id) }}">View</a><a class="btn btn-pink" href="{{ url_for('add', id=p.id) }}">Add</a></div></div></div></div>
  {% endfor %}
</div>
<h3 style="margin:16px 0">Budget Finds (₹999 & below)</h3>
<div class="grid grid-4">
  {% for p in products if p.price <= 999 %}{% if loop.index0 < 8 %}
  <div class="product"><img src="{{ p.image_url }}" alt="{{ p.name }}" style="width:100%;height:180px;object-fit:cover"><div style="padding:12px"><div class="muted" style="font-size:12px">{{ p.brand }} • {{ p.category }}</div><div style="margin:6px 0;font-weight:700">{{ p.name }}</div><div class="row" style="justify-content:space-between"><div style="font-weight:800">₹{{ p.price }}</div><a class="btn btn-pink" href="{{ url_for('add', id=p.id) }}">Add</a></div></div></div></div>
  {% endif %}{% endfor %}
</div>
<h3 style="margin:16px 0">Staff Picks</h3>
{% set n = products|length %}{% set step = (n // 8) + 1 %}
<div class="grid grid-4">
  {% for p in (products|sort(attribute='name'))[::step][:8] %}
  <div class="product"><img src="{{ p.image_url }}" alt="{{ p.name }}" style="width:100%;height:180px;object-fit:cover"><div style="padding:12px"><div class="muted" style="font-size:12px">{{ p.brand }} • {{ p.category }}</div><div style="margin:6px 0;font-weight:700">{{ p.name }}</div><div class="row" style="justify-content:space-between"><div style="font-weight:800">₹{{ p.price }}</div><a class="btn btn-pink" href="{{ url_for('add', id=p.id) }}">Add</a></div></div></div></div>
  {% endfor %}
</div>
{% endblock %}""",
"shop.html": """{% extends "base.html" %}{% block body %}
<section class="hero"><div class="hero-inner"><div class="kicker">New • Curated Beauty</div><h1>Shop Products</h1><p class="muted">Discover premium Indian favourites and global icons — makeup, skincare, haircare, fragrance and more.</p></div></section>
<div class="card" style="margin:16px 0">
  <form method="get" class="row" style="gap:8px">
    <input class="input" type="text" name="q" placeholder="Search by name or brand" value="{{ q or '' }}">
    <select name="category" class="input" style="max-width:220px">
      <option value="">All categories</option>
      {% for c in cats %}<option value="{{ c }}" {% if active_cat==c %}selected{% endif %}>{{ c }}</option>{% endfor %}
    </select>
    <select name="brand" class="input" style="max-width:220px">
      <option value="">All brands</option>
      {% for b in brands %}<option value="{{ b }}" {% if active_brand==b %}selected{% endif %}>{{ b }}</option>{% endfor %}
    </select>
    <button class="btn btn-pink" type="submit">Apply</button>
    <a class="btn btn-ghost" href="{{ url_for('shop') }}">Reset</a>
  </form>
</div>
<div class="grid grid-4">
  {% for p in products %}
  <div class="product">
    <img src="{{ p.image_url or '/static/images/placeholder.png' }}" alt="{{ p.name }}" style="width:100%;height:180px;object-fit:cover">
    <div style="padding:12px">
      <div class="muted" style="font-size:12px">{{ p.brand }} • {{ p.category }}</div>
      <div style="margin:6px 0;font-weight:700">{{ p.name }}</div>
      <div class="row" style="justify-content:space-between"><div style="font-weight:800">₹{{ p.price }}</div><div><a class="btn btn-ghost" href="{{ url_for('product', id=p.id) }}">View</a><a class="btn btn-pink" href="{{ url_for('add', id=p.id) }}">Add</a></div></div>
    </div>
  </div>
  {% endfor %}
</div>
{% endblock %}""",
"product.html": """{% extends "base.html" %}{% block body %}
<div class="grid" style="grid-template-columns:1.1fr .9fr;gap:24px">
  <div class="card"><img src="{{ product.image_url or '/static/images/placeholder.png' }}" alt="{{ product.name }}" style="width:100%;height:420px;object-fit:cover;border-radius:12px"></div>
  <div class="card">
    <div class="kicker">{{ product.brand }} • {{ product.category }}</div>
    <h2 style="margin:8px 0 6px">{{ product.name }}</h2>
    <div class="muted" style="margin-bottom:10px">{{ product.description or 'Premium beauty, curated for you.' }}</div>
    <div class="row" style="justify-content:space-between;align-items:center;margin-top:6px">
      <div style="font-size:28px;font-weight:800">₹{{ product.price }}</div>
      <a class="btn btn-pink" href="{{ url_for('add', id=product.id) }}">Add to Cart</a>
    </div>
  </div>
</div>
{% endblock %}""",
"cart.html": """{% extends "base.html" %}{% block body %}
<h2>Your Cart</h2>
{% if items %}
  <div class="card">
  {% for it in items %}
    <div class="row" style="justify-content:space-between;border-bottom:1px solid rgba(255,255,255,.06);padding:8px 0">
      <div>{{ it.product.name }} <span class="muted">× {{ it.qty }}</span></div>
      <div>₹{{ it.line_total }}</div>
    </div>
  {% endfor %}
    <div class="row" style="justify-content:space-between;font-weight:800">
      <div>Total</div><div>₹{{ total }}</div>
    </div>
  </div>
  <div class="row" style="margin-top:12px">
    <a class="btn btn-ghost" href="{{ url_for('shop') }}">Continue shopping</a>
    <a class="btn btn-pink" href="{{ url_for('checkout') }}">Pay (Simulated UPI)</a>
  </div>
{% else %}
  <div class="card">Your cart is empty. <a href="{{ url_for('shop') }}">Shop best-sellers</a></div>
{% endif %}
{% endblock %}""",
"orders.html": """{% extends "base.html" %}{% block body %}
<h2>Your Orders</h2>
<div class="grid">
  {% for row in orders %}
  <div class="card">
    <div class="row" style="justify-content:space-between">
      <div>#{{ row.order.id }} — ₹{{ row.order.total_amount }}</div>
      <div class="muted">{{ row.order.order_date.strftime('%Y-%m-%d %H:%M') }}</div>
    </div>
    <div class="muted" style="margin:6px 0">Delivery status: <b>{{ row.ship_status|capitalize }}</b></div>
  </div>
  {% else %}<div class="card">No orders yet.</div>{% endfor %}
</div>
{% endblock %}""",
"login.html": """{% extends "base.html" %}{% block body %}
<div class="container" style="max-width:520px">
  <h2>Welcome Back</h2>
  <p class="muted">Login to continue your GlowAura experience.</p>
  <form method="post" class="card" style="display:flex;flex-direction:column;gap:12px">
    <label>Email</label><input class="input" type="email" name="email" placeholder="you@example.com" required>
    <label>Password</label><input class="input" type="password" name="pwd" placeholder="••••••••" required minlength="6">
    <div class="row" style="justify-content:space-between;margin-top:6px">
      <a href="{{ url_for('register') }}">Create an account</a>
      <button class="btn btn-pink" type="submit">Login</button>
    </div>
  </form>
</div>
{% endblock %}""",
"register.html": """{% extends "base.html" %}{% block body %}
<div class="container" style="max-width:520px">
  <h2>Create Account</h2>
  <p class="muted">Join GlowAura for faster checkout and order tracking.</p>
  <form method="post" class="card" style="display:flex;flex-direction:column;gap:12px">
    <label>Name</label><input class="input" type="text" name="name" placeholder="Full name" required>
    <label>Email</label><input class="input" type="email" name="email" placeholder="you@example.com" required>
    <label>Password</label><input class="input" type="password" name="pwd" placeholder="Create a strong password" required minlength="6">
    <div class="row" style="justify-content:space-between;margin-top:6px">
      <a href="{{ url_for('login') }}">Already have an account?</a>
      <button class="btn btn-pink" type="submit">Sign up</button>
    </div>
  </form>
</div>
{% endblock %}""",
"admin.html": """{% extends "base.html" %}{% block body %}
<section class="hero">
  <div class="hero-inner">
    <div class="kicker">Admin • Business</div>
    <h1>Admin Dashboard</h1>
    <p class="muted">Sales performance, inventory, and quick insights.</p>
  </div>
</section>
<div class="grid grid-4" style="margin:16px 0">
  <div class="card"><div class="muted">Total Revenue</div><div class="kpi">₹{{ revenue }}</div></div>
  <div class="card"><div class="muted">Orders</div><div class="kpi">{{ orders_count }}</div></div>
  <div class="card"><div class="muted">Units Sold</div><div class="kpi">{{ units_sold }}</div></div>
  <div class="card"><div class="muted">Avg. Order Value</div><div class="kpi">₹{{ avg_order }}</div></div>
</div>
<div class="grid grid-4" style="margin:16px 0">
  <div class="card"><div class="muted">Profit (est.)</div><div class="kpi">₹{{ profit }}</div></div>
</div>

<!-- Admin quick product portal -->
<div class="card" style="margin:12px 0;">
  <div style="display:flex;justify-content:space-between;align-items:center">
    <div>
      <div class="kicker">Admin Tools</div>
      <div class="muted" style="margin-top:6px">Quick add products, or open full product manager.</div>
    </div>
    <div class="row">
      <a class="btn btn-ghost" href="{{ url_for('admin_products') }}">Open Product Manager</a>
    </div>
  </div>
  <form method="post" action="{{ url_for('admin_products_quick_add') }}" style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
    <input class="input" name="name" placeholder="Product name (required)" required style="flex:1;min-width:160px">
    <input class="input" name="brand" placeholder="Brand" style="width:140px">
    <input class="input" name="category" placeholder="Category" style="width:140px">
    <input class="input" name="price" placeholder="Price" type="number" min="0" style="width:120px">
    <input class="input" name="stock" placeholder="Stock" type="number" min="0" style="width:100px">
    <button class="btn btn-pink" type="submit">+ Quick Add</button>
  </form>
</div>
</div>
<h3 style="margin:16px 0">Overview</h3>
<div class="grid-charts" style="margin:16px 0">
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">1</div><div class="chart-title">Revenue by Category</div></div>
    <canvas id="revChart" height="80"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">2</div><div class="chart-title">Sales — Last 30 days</div></div>
    <canvas id="salesChart" height="80"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">3</div><div class="chart-title">Revenue by Brand</div></div>
    <canvas id="brandChart" height="80"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">4</div><div class="chart-title">Units Sold by Category</div></div>
    <canvas id="unitsChart" height="80"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">5</div><div class="chart-title">Orders per Day</div></div>
    <canvas id="ordersChart" height="80"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">6</div><div class="chart-title">Category Mix</div></div>
    <canvas id="catPie" height="80"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">7</div><div class="chart-title">Top 10 Products</div></div>
    <canvas id="topProducts" height="120"></canvas>
  </div>
  <div class="card compact">
    <div class="chart-head"><div class="chart-badge">8</div><div class="chart-title">Revenue by Weekday</div></div>
    <canvas id="weekday" height="80"></canvas>
  </div>
</div>

<h3 style="margin:16px 0">Recent Orders</h3>
<div class="card">
  <div class="grid" style="grid-template-columns:1fr 1fr 1fr 1fr;gap:12px">
    <div class="muted">Order #</div><div class="muted">Amount</div><div class="muted">Items</div><div class="muted">Date</div>
    {% for r in recent_orders %}<div>#{{ r.id }}</div><div>₹{{ r.amount }}</div><div>{{ r.items }}</div><div>{{ r.date }}</div>{% endfor %}
  </div>
</div>

<div class="row" style="margin:18px 0; gap:10px">
  <form method="post" action="{{ url_for('admin_clear_orders') }}" onsubmit="return confirm('Delete ALL orders permanently?')">
    <button class="btn btn-ghost" type="submit">🗑️ Clear Orders</button>
  </form>
  <form method="post" action="{{ url_for('admin_regen_images') }}" onsubmit="return confirm('Regenerate images for ALL products?')">
    <button class="btn btn-ghost" type="submit">🎨 Regenerate Product Images</button>
  </form>
    <form method="post" action="{{ url_for('admin_import_real_images') }}" onsubmit="return confirm('Import real photos from static/real_images and map to products?')">
      <button class="btn btn-ghost" type="submit">🖼️ Import Real Photos</button>
    </form>
  <a class="btn btn-pink" href="{{ url_for('admin_export_orders_csv') }}">⬇️ Export Orders CSV</a>
</div>

<script>
document.addEventListener('DOMContentLoaded', function(){
  const ctx = document.getElementById('revChart').getContext('2d');
  const data = { labels: {{ rev_by_cat | map(attribute='category') | list | tojson }}, datasets: [{ label:'Revenue (₹)', data: {{ rev_by_cat | map(attribute='revenue') | list | tojson }} }] };
  new Chart(ctx, {type:'bar', data, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true}}}});

  const ctx2 = document.getElementById('salesChart').getContext('2d');
  const ds = {{ sales_series | tojson }};
  new Chart(ctx2, {type:'line', data:{labels: ds.map(i=>i.day), datasets:[{label:'Revenue', data: ds.map(i=>i.revenue)}]}, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true}}}});

  const ctxB = document.getElementById('brandChart').getContext('2d');
  const byBrand = {{ rev_by_brand | tojson }};
  new Chart(ctxB, {type:'bar', data:{labels: byBrand.map(i=>i.brand), datasets:[{label:'Revenue (₹)', data: byBrand.map(i=>i.revenue)}]}, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true}}}});

  const ctxU = document.getElementById('unitsChart').getContext('2d');
  const unitsByCat = {{ units_by_cat | tojson }};
  new Chart(ctxU, {type:'bar', data:{labels: unitsByCat.map(i=>i.category), datasets:[{label:'Units', data: unitsByCat.map(i=>i.units)}]}, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true, ticks:{stepSize:1}}}}});

  const ctxO = document.getElementById('ordersChart').getContext('2d');
  const ordersSeries = {{ orders_series | tojson }};
  new Chart(ctxO, {type:'line', data:{labels: ordersSeries.map(i=>i.day), datasets:[{label:'Orders', data: ordersSeries.map(i=>i.count)}]}, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true, ticks:{stepSize:1}}}}});

  // Category share
  const catCtx = document.getElementById('catPie').getContext('2d');
  new Chart(catCtx, {type:'doughnut', data:{labels: {{ rev_by_cat | map(attribute='category') | list | tojson }}, datasets:[{label:'Revenue', data: {{ rev_by_cat | map(attribute='revenue') | list | tojson }} }]}, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{position:'bottom'}}}});

  // Top products
  const topCtx = document.getElementById('topProducts').getContext('2d');
  const tops = {{ top_products | tojson }};
  new Chart(topCtx, {type:'bar', data:{labels: tops.map(t=>t.name), datasets:[{label:'Revenue (₹)', data: tops.map(t=>t.revenue)}]}, options:{responsive:true, maintainAspectRatio:false, indexAxis:'y', plugins:{legend:{display:false}}, scales:{x:{beginAtZero:true}}}});

  // Weekday revenue
  const wdCtx = document.getElementById('weekday').getContext('2d');
  new Chart(wdCtx, {type:'line', data:{labels: {{ weekday_labels | tojson }}, datasets:[{label:'Revenue', data: {{ weekday_rev | tojson }} }]}, options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true}}}});
});
</script>
{% endblock %}""",
"admin_products.html": """{% extends "base.html" %}{% block body %}
<section class="hero"><div class="hero-inner"><div class="kicker">Admin • Catalog</div><h1>Manage Products</h1><p class="muted">Create, edit, and remove products. Upload photos and update inventory.</p></div></section>
<div class="card" style="margin:16px 0">
  <form method="get" class="row" style="gap:8px">
    <input class="input" type="text" name="q" placeholder="Search name, brand, category" value="{{ q or '' }}">
    <button class="btn btn-pink">Search</button>
    <a class="btn btn-ghost" href="{{ url_for('admin_products_new') }}">+ New Product</a>
    <a class="btn btn-ghost" href="{{ url_for('admin_home') }}">Back to Admin Dashboard</a>
  </form>
</div>
<div class="grid grid-4">
{% for p in products %}
  <div class="product">
    <img src="{{ p.image_url or '/static/images/placeholder.png' }}" alt="{{ p.name }}" style="width:100%;height:160px;object-fit:cover">
    <div style="padding:12px">
      <div class="muted" style="font-size:12px">{{ p.brand }} • {{ p.category }}</div>
      <div style="margin:6px 0;font-weight:700">{{ p.name }}</div>
      <div class="row" style="justify-content:space-between"><div>₹{{ p.price }}</div><div class="muted">Stock: {{ p.stock }}</div></div>
      <div class="row" style="justify-content:space-between;margin-top:8px">
        <a class="btn btn-ghost" href="{{ url_for('admin_products_edit', pid=p.id) }}">Edit</a>
        <form method="post" action="{{ url_for('admin_products_delete', pid=p.id) }}" onsubmit="return confirm('Delete this product?')">
          <button class="btn btn-pink" type="submit">Delete</button>
        </form>
      </div>
    </div>
  </div>
{% else %}<div class="card">No products found.</div>{% endfor %}
</div>
{% endblock %}""",
"admin_product_form.html": """{% extends "base.html" %}{% block body %}
<div class="container" style="max-width:720px">
  <h2>{{ 'New Product' if mode=='new' else 'Edit Product' }}</h2>
  <form method="post" enctype="multipart/form-data" class="card" style="display:flex;flex-direction:column;gap:12px">
    <label>Name</label><input class="input" type="text" name="name" value="{{ product.name if product else '' }}" required>
    <div class="grid" style="grid-template-columns:1fr 1fr;gap:12px">
      <div><label>Brand</label><input class="input" type="text" name="brand" value="{{ product.brand if product else '' }}"></div>
      <div><label>Category</label><input class="input" type="text" name="category" value="{{ product.category if product else '' }}"></div>
    </div>
    <div class="grid" style="grid-template-columns:1fr 1fr;gap:12px">
      <div><label>Price (₹)</label><input class="input" type="number" min="0" step="1" name="price" value="{{ product.price if product else 0 }}"></div>
      <div><label>Stock</label><input class="input" type="number" min="0" step="1" name="stock" value="{{ product.stock if product else 0 }}"></div>
    </div>
    <label>Description</label><textarea class="input" name="description" rows="5">{{ product.description if product else '' }}</textarea>
    <label>Photo (png/jpg/webp)</label><input class="input" type="file" name="image" accept=".png,.jpg,.jpeg,.webp">
    {% if product and product.image_url %}
      <div class="card"><div class="muted">Current Photo</div><img src="{{ product.image_url }}" alt="" style="width:100%;height:200px;object-fit:cover;border-radius:8px;margin-top:6px"></div>
    {% endif %}
    <div class="row" style="justify-content:space-between;margin-top:6px">
      <a class="btn btn-ghost" href="{{ url_for('admin_products') }}">Cancel</a>
      <button class="btn btn-pink" type="submit">{{ 'Create' if mode=='new' else 'Save changes' }}</button>
    </div>
  </form>
</div>
{% endblock %}""",
"admin_orders.html": """{% extends "base.html" %}{% block body %}
<section class="hero"><div class="hero-inner"><div class="kicker">Admin • Orders</div><h1>Manage Orders</h1></div></section>
<div class="grid">
  {% for row in orders %}
  <div class="card">
    <div class="row" style="justify-content:space-between">
      <div>#{{ row.order.id }} — ₹{{ row.order.total_amount }} <span class="muted">({{ row.ship_status }})</span></div>
      <div class="muted">{{ row.order.order_date.strftime('%Y-%m-%d %H:%M') }}</div>
    </div>
    <div class="muted">Customer: {{ row.user.name }} — {{ row.user.email }}</div>
    <div class="row" style="gap:8px;margin-top:8px">
      <form method="post" action="{{ url_for('admin_mark_shipped', oid=row.order.id) }}"><button class="btn btn-ghost" type="submit">Mark Shipped</button></form>
      <form method="post" action="{{ url_for('admin_mark_delivered', oid=row.order.id) }}"><button class="btn btn-pink" type="submit">Mark Delivered</button></form>
    </div>
  </div>
  {% else %}<div class="card">No orders found.</div>{% endfor %}
</div>
{% endblock %}"""
}

STYLES = """:root{--bg:#0f0f12;--panel:#17171b;--ink:#e7e7ea;--muted:#a2a2aa;--pink:#ff2e86;--pink-soft:#ff7ab6}
*{box-sizing:border-box} body{background:var(--bg);color:var(--ink);font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;margin:0}
a{color:var(--pink);text-decoration:none} a:hover{opacity:.9}
.nav{position:sticky;top:0;background:rgba(0,0,0,.55);backdrop-filter:blur(8px);border-bottom:1px solid rgba(255,255,255,.06)}
.container{max-width:1100px;margin:0 auto;padding:18px 22px}
.brand{color:var(--pink);font-weight:800;letter-spacing:.5px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.input{width:420px;max-width:100%;padding:10px 12px;border-radius:10px;background:#131317;color:var(--ink);border:1px solid rgba(255,255,255,.08)}
.btn{display:inline-flex;align-items:center;justify-content:center;border-radius:999px;padding:10px 16px;font-weight:600;cursor:pointer}
.btn-pink{background:var(--pink);color:#fff}.btn-ghost{background:transparent;color:var(--ink);border:1px solid rgba(255,255,255,.12)}
.card{background:linear-gradient(180deg,rgba(255,255,255,.04),rgba(255,255,255,.02));border:1px solid rgba(255,255,255,.06);border-radius:16px;padding:16px;box-shadow:0 10px 30px rgba(0,0,0,.25);margin-bottom:12px}
.grid{display:grid;gap:16px}.grid-4{grid-template-columns:repeat(4,minmax(0,1fr))}
.product{background:#121217;border:1px solid rgba(255,255,255,.06);border-radius:14px;overflow:hidden;transition:.18s}
.product:hover{transform:translateY(-3px)}
.kicker{color:var(--pink-soft);font-weight:800;font-size:12px;letter-spacing:.3px}
.hero .hero-inner{padding:20px 0}
.footer{opacity:.6;margin:24px 0;font-size:12px}
.kpi{font-size:28px;font-weight:800;margin-top:8px}
"""

# Compact dashboard helpers
STYLES += """
.card.compact{padding:10px;margin-bottom:10px;border-radius:12px}
.grid-charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.card .kicker{font-size:11px}
/* Chart header and numbered badge */
.chart-head{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.chart-badge{background:var(--pink);color:#fff;width:28px;height:28px;border-radius:6px;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:13px}
.chart-title{font-size:12px;font-weight:800;color:var(--pink-soft)}
/* Ensure uniform chart card size and canvas sizing */
.card.compact{width:600px;height:400px;max-width:100%;box-sizing:border-box}
.card.compact canvas{width:100% !important;height:calc(100% - 40px) !important;display:block}
/* Responsive breakpoints for tablets and phones */
@media (max-width: 800px) {
  .grid-4{grid-template-columns:repeat(2,1fr)}
  .grid-charts{grid-template-columns:repeat(1,1fr)}
  .card.compact{height:360px}
  .card.compact canvas{height:calc(100% - 44px) !important}
  .input{width:100%}
  .container{padding:12px}
  .kpi{font-size:22px}
}

@media (max-width: 480px) {
  .grid-4{grid-template-columns:repeat(1,1fr)}
  .grid-charts{grid-template-columns:repeat(1,1fr)}
  .card.compact{height:300px;padding:8px}
  .card.compact canvas{height:calc(100% - 40px) !important}
  .hero .hero-inner{padding:12px 0}
  .product img{height:120px !important}
  .brand{font-size:16px}
  .nav .container{padding:10px}
  .row{gap:8px}
}
"""

# Write templates and static
for name, content in TEMPLATES.items():
    with open(os.path.join(TEMPLATES_DIR, name), "w", encoding="utf-8") as f:
        f.write(content)
with open(os.path.join(STATIC_DIR, "styles.css"), "w", encoding="utf-8") as f:
    f.write(STYLES)

# ---------------------- Image generation (unique) ----------------------
def _hash_color(seed_text):
    import hashlib
    h = hashlib.sha256(seed_text.encode()).hexdigest()
    r = int(h[0:2],16); g = int(h[2:4],16); b = int(h[4:6],16)
    r = int(120 + (r/255)*120); g = int(120 + (g/255)*120); b = int(120 + (b/255)*120)
    return (r%255, g%255, b%255)

def _shape_kind(idx):
    kinds = ["bottle","jar","tube","compact","dropper","flacon","pump"]
    return kinds[idx % len(kinds)]

def gen_img(pid, name, brand, category):
    seed_text = f"{pid}-{brand}-{category}-{name}"
    bg = _hash_color(seed_text + "bg")
    accent = _hash_color(seed_text + "accent")
    accent2 = _hash_color(seed_text + "accent2")
    w,h=720,720
    img = Image.new("RGB",(w,h),bg)
    d = ImageDraw.Draw(img)

    import math
    if (pid % 3)==0:
        for y in range(0, h, 8):
            d.line([(0,y),(w,y)], fill=(max(0,bg[0]-12), max(0,bg[1]-12), max(0,bg[2]-12)))
    elif (pid % 3)==1:
        for i in range(0, max(w,h), 20):
            d.ellipse([w/2-i, h/2-i, w/2+i, h/2+i], outline=(accent), width=2)
    else:
        for x in range(0, w, 8):
            d.line([(x,0),(x,h)], fill=(max(0,bg[0]-18), max(0,bg[1]-18), max(0,bg[2]-18)))

    kind = _shape_kind(pid)
    cx,cy=w//2,int(h*0.47)
    if kind in ("bottle","pump","flacon"):
        bw,bh = 220, 360
        body=[cx-bw//2, cy-bh//2, cx+bw//2, cy+bh//2]
        d.rounded_rectangle(body, radius=26, fill=(245,245,248), outline=accent, width=8)
        cap=[cx-bw//3, body[1]-50, cx+bw//3, body[1]-4]
        d.rounded_rectangle(cap, radius=10, fill=accent, outline=(245,245,248), width=3)
    elif kind in ("tube","dropper"):
        bw,bh = 200, 380
        body=[cx-bw//2, cy-bh//2, cx+bw//2, cy+bh//2]
        d.rounded_rectangle(body, radius=36, fill=(248,248,250), outline=accent2, width=8)
        tip=[cx-16, body[1]-50, cx+16, body[1]-10]
        d.rounded_rectangle(tip, radius=6, fill=accent2)
    elif kind == "compact":
        r=180
        d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=(248,248,252), outline=accent, width=10)
        d.ellipse([cx-r+18, cy-r+18, cx+r-18, cy+r-18], fill=accent2)
    else:  # jar
        bw,bh = 260, 220
        body=[cx-bw//2, cy-bh//2+60, cx+bw//2, cy+bh//2+60]
        d.rounded_rectangle(body, radius=22, fill=(246,246,250), outline=accent, width=8)
        lid=[body[0]+12, body[1]-40, body[2]-12, body[1]]
        d.rounded_rectangle(lid, radius=12, fill=accent)

    try:
        font_b = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        font_s = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    except:
        font_b = font_s = None
    label = (brand or "GlowAura").upper()
    sub = category or "BEAUTY"
    if font_b:
        bbox = d.textbbox((0,0), label, font=font_b); tw=bbox[2]-bbox[0]
        d.text((cx-tw/2, int(h*0.12)), label, fill=(255,255,255), font=font_b)
        bbox = d.textbbox((0,0), sub, font=font_s or font_b); tw=bbox[2]-bbox[0]
        d.text((cx-tw/2, int(h*0.12)+40), sub, fill=(235,235,240), font=font_s or font_b)

    para = textwrap.fill(name, 22)
    d.text((36, h-110), para, fill=(230,230,238))

    out = os.path.join(IMG_DIR, f"{pid}.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    return f"/static/images/products/{pid}.png"

def _assign_stock_images_if_any(db):
    src_dir = os.path.join(STATIC_DIR, "source_images")
    if not os.path.isdir(src_dir):
        return 0
    files = [f for f in os.listdir(src_dir) if f.lower().endswith((".png",".jpg",".jpeg",".webp"))]
    if not files:
        return 0
    used = 0
    files.sort()
    products = db.query(Product).order_by(Product.id.asc()).all()
    for idx, p in enumerate(products):
        fname = files[idx % len(files)]
        src = os.path.join(src_dir, fname)
        ext = os.path.splitext(fname)[1].lower().lstrip(".")
        rel = f"/static/images/products/{p.id}.{ext}"
        dst = os.path.join(BASE_DIR, rel.lstrip("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            from shutil import copyfile
            copyfile(src, dst)
            p.image_url = rel
            used += 1
        except Exception:
            pass
    db.commit()
    return used


def assign_images_from_dir(db, src_dir):
    """Assign images from a directory to products.

    Matching strategy (in order):
    - If filename contains an integer that matches a product id -> assign to that product
    - If filename contains a product name token or brand token (case-insensitive) -> assign
    - Remaining images will be assigned to products without images (in id order)

    Returns number of images assigned.
    """
    if not os.path.isdir(src_dir):
        return 0
    files = [f for f in os.listdir(src_dir) if f.lower().endswith(tuple(ext for ext in ALLOWED_EXTENSIONS))]
    if not files:
        return 0
    from shutil import copyfile
    products = db.query(Product).order_by(Product.id.asc()).all()
    prod_by_id = {p.id: p for p in products}
    assigned = set()
    used = 0

    # helper to save file to product id
    def _save_for(pid, src_fname):
        nonlocal used
        p = prod_by_id.get(pid)
        if not p:
            return False
        ext = os.path.splitext(src_fname)[1].lower().lstrip('.')
        rel = f"/static/images/products/{pid}.{ext}"
        src = os.path.join(src_dir, src_fname)
        dst = os.path.join(BASE_DIR, rel.lstrip('/'))
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            copyfile(src, dst)
            p.image_url = rel
            used += 1
            assigned.add(pid)
            return True
        except Exception:
            return False

    # First pass: look for explicit id in filename
    for fname in sorted(files):
        name = os.path.splitext(fname)[0]
        parts = [p for p in name.replace('_',' ').replace('-', ' ').split() if p]
        for part in parts:
            if part.isdigit():
                pid = int(part)
                if pid in prod_by_id and pid not in assigned:
                    _save_for(pid, fname)
                    break

    # Second pass: try match by brand or name tokens
    lower_index = {}
    for p in products:
        key = f"{(p.brand or '').lower()} {(p.name or '').lower()} {str(p.id)}"
        lower_index[p.id] = key

    for fname in sorted(files):
        name = os.path.splitext(fname)[0].lower()
        # skip if already used by id match
        matched = False
        for pid in list(assigned):
            # ensure the same file isn't reused
            # if file already moved for this pid, continue
            pass
        for pid, key in lower_index.items():
            if pid in assigned:
                continue
            # match if any token from filename appears in product brand/name
            tokens = [t for t in name.replace('_',' ').replace('-', ' ').split() if t]
            for t in tokens:
                if len(t) < 3:
                    continue
                if t in key:
                    if _save_for(pid, fname):
                        matched = True
                        break
            if matched:
                break

    # Final pass: assign remaining files to products without images
    remaining_files = [f for f in sorted(files)]
    # remove files that were copied by checking destination existence
    remaining_files = [f for f in remaining_files if not any(str(p.id) in f and p.id in assigned for p in products)]

    for p in products:
        if p.id in assigned:
            continue
        if not remaining_files:
            break
        fname = remaining_files.pop(0)
        _save_for(p.id, fname)

    db.commit()
    return used

# ---------------------- Seed data + images ----------------------
def gen_desc(name, brand, category):
    base = {
        "Shampoo": "Sulfate-free shampoo that gently cleanses while preserving natural moisture.",
        "Conditioner": "Lightweight conditioner that detangles instantly and boosts shine.",
        "Lipstick": "Creamy, high‑pigment lipstick with a comfortable satin finish.",
        "Perfume": "Elegant eau de parfum with layered notes for all‑day wear.",
        "Serum": "Fast‑absorbing face serum to brighten and visibly smooth texture.",
        "Hair Oil": "Lightweight hair oil that tames flyaways and adds mirror shine.",
        "Body Mist": "Refreshing body mist that adds a veil of fragrance and hydration.",
        "Sunscreen": "Non‑greasy SPF with zero white cast for daily broad‑spectrum protection.",
        "Moisturizer": "Cushiony moisturizer for long‑lasting hydration and dewy finish.",
        "Concealer": "Breathable, crease‑resistant concealer that looks like real skin.",
        "Foundation": "Buildable foundation that evens tone with a natural finish.",
        "Face Wash": "Gentle gel cleanser that removes impurities without stripping."
    }.get(category, "Premium, everyday essential crafted for performance and comfort.")
    callouts = ["Dermatologically tested","Cruelty‑free","Suitable for all skin types","Paraben & SLS free","Made for the Indian climate"]
    extras = " • ".join(random.sample(callouts, 3))
    return f"{name} by {brand}. {base} Key benefits: {extras}."

def ensure_admin_and_seed():
    db = get_db()
    Base.metadata.create_all(bind=engine)
    # admin
    admin = db.query(User).filter_by(email="admin@glow.com").first()
    if not admin:
        db.add(User(name="Admin", email="admin@glow.com", password_hash=generate_password_hash("admin123"), role="admin"))
        db.commit()
    # products
    brands = ["GlowAura","Nykaa","Maybelline","Lakme","Revlon","Mamaearth","Loreal","Plum","Mac","Bobbi Brown","Huda Beauty","Kay Beauty","Forest Essentials","Dot & Key"]
    categories = ["Lipstick","Shampoo","Conditioner","Serum","Moisturizer","Foundation","Concealer","Perfume","Face Wash","Sunscreen","Hair Oil","Body Mist","Blush"]
    total = db.query(Product).count()
    target = 220
    if total < target:
        for i in range(target - total):
            b = random.choice(brands); c = random.choice(categories)
            name = f"{b} {c} {random.randint(100,999)}"
            price = random.randint(299, 2999)
            stock = random.randint(5, 120)
            desc = gen_desc(name, b, c)
            p = Product(name=name, brand=b, category=c, price=price, stock=stock, description=desc, cost_price=int(price*0.6))
            db.add(p); db.flush()
            p.image_url = gen_img(p.id, name, b, c)
        db.commit()
    # Map user-provided stock images if any
    try:
        _assign_stock_images_if_any(db)
    except Exception:
        pass
    db.close()

ensure_admin_and_seed()

# ---------------------- Routes ----------------------
@app.route("/")
def index():
    db = get_db()
    products = db.query(Product).all()
    return render_template("index.html", products=products)

@app.route("/shop")
def shop():
    db = get_db()
    q = request.args.get("q","").strip()
    cat = request.args.get("category","").strip()
    brand = request.args.get("brand","").strip()
    query = db.query(Product)
    if cat:
        query = query.filter(Product.category == cat)
    if brand:
        query = query.filter(Product.brand == brand)
    if q:
        like = f"%{q}%"
        query = query.filter((Product.name.ilike(like)) | (Product.brand.ilike(like)))
    products = query.order_by(Product.id.desc()).all()
    cats = sorted({p.category for p in db.query(Product).all()})
    brands = sorted({p.brand for p in db.query(Product).all()})
    return render_template("shop.html", products=products, cats=cats, brands=brands, q=q, active_cat=cat, active_brand=brand)

@app.route("/product/<int:id>")
def product(id):
    db = get_db()
    p = db.query(Product).get(id)
    if not p:
        flash("Product not found.", "error")
        return redirect(url_for("shop"))
    return render_template("product.html", product=p)

@app.route("/add/<int:id>")
def add(id):
    db = get_db()
    p = db.query(Product).get(id)
    if not p:
        flash("Product not found.", "error")
        return redirect(url_for("shop"))
    cart = session.get("cart", {})
    cart[str(id)] = cart.get(str(id), 0) + 1
    session["cart"] = cart
    flash(f"Added {p.name} to cart.", "success")
    return redirect(request.referrer or url_for("shop"))

@app.route("/cart")
def cart():
    db = get_db()
    cart = session.get("cart", {})
    items = []; total = 0
    for sid, qty in cart.items():
        p = db.query(Product).get(int(sid))
        if p:
            line = {"product": p, "qty": qty, "line_total": p.price * qty}
            total += line["line_total"]; items.append(line)
    return render_template("cart.html", items=items, total=total)

@app.route("/remove/<int:id>")
def remove(id):
    cart = session.get("cart", {})
    if str(id) in cart: del cart[str(id)]
    session["cart"] = cart
    return redirect(url_for("cart"))

@app.route("/checkout")
@login_required
def checkout():
    db = get_db()
    cart = session.get("cart", {})
    if not cart:
        flash("Your cart is empty.", "error")
        return redirect(url_for("shop"))
    order = Order(user_id=session["user_id"], total_amount=0, status="paid", order_date=datetime.utcnow())
    db.add(order); db.flush()
    total = 0
    for sid, qty in cart.items():
        p = db.query(Product).get(int(sid))
        if not p: continue
        db.add(OrderItem(order_id=order.id, product_id=p.id, qty=qty, price=p.price))
        total += p.price * qty
        if p.stock is not None: p.stock = max(0, p.stock - qty)
    order.total_amount = total
    ship = db.query(Shipment).filter_by(order_id=order.id).first()
    if not ship:
        db.add(Shipment(order_id=order.id, status="pending"))
    db.commit()
    session["cart"] = {}
    flash("Payment simulated via UPI. Order placed!", "success")
    return redirect(url_for("orders"))

@app.route("/orders")
@login_required
def orders():
    db = get_db()
    user_id = session["user_id"]
    ords = db.query(Order).filter_by(user_id=user_id).order_by(Order.order_date.desc()).all()
    data = []
    for o in ords:
        items = []
        for it in o.items:
            p = db.query(Product).get(int(it.product_id)) if it.product_id else None
            items.append({'name': p.name if p else f'Product #{it.product_id}', 'qty': it.qty, 'price': it.price, 'line_total': it.price * it.qty})
        ship = db.query(Shipment).filter_by(order_id=o.id).first()
        ship_status = ship.status if ship else "pending"
        data.append({'order': o, 'item_list': items, 'ship_status': ship_status})
    return render_template("orders.html", orders=data)

# ---------- Auth ----------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        db = get_db()
        email = request.form["email"].strip().lower()
        pwd = request.form["pwd"]
        u = db.query(User).filter_by(email=email).first()
        if not u or not check_password_hash(u.password_hash, pwd):
            flash("Invalid credentials.", "error"); return redirect(url_for("login"))
        session["user_id"] = u.id; session["user_name"] = u.name; session["role"] = u.role or "customer"
        flash(f"Welcome back, {u.name}!", "success")
        return redirect(url_for("index"))
    return render_template("login.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        db = get_db()
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        pwd = request.form["pwd"]
        if db.query(User).filter_by(email=email).first():
            flash("Email already registered.", "error"); return redirect(url_for("register"))
        db.add(User(name=name, email=email, password_hash=generate_password_hash(pwd), role="customer"))
        db.commit(); flash("Account created! Please login.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear(); flash("Logged out.", "success")
    return redirect(url_for("index"))

# ---------- Admin ----------
@app.route("/admin")
@admin_required
def admin_home():
    db = get_db()
    revenue = db.query(func.coalesce(func.sum(Order.total_amount), 0)).scalar() or 0
    orders_count = db.query(func.count(Order.id)).scalar() or 0
    avg_order = round((revenue / orders_count), 2) if orders_count else 0
    units_sold = db.query(func.coalesce(func.sum(OrderItem.qty), 0)).scalar() or 0
    profit_rows = db.query(func.coalesce(func.sum((OrderItem.price - func.coalesce(Product.cost_price, 0)) * OrderItem.qty), 0))\
        .join(Product, Product.id == OrderItem.product_id).all()
    profit = int(profit_rows[0][0]) if profit_rows else 0

    rows = db.query(Product.category, func.coalesce(func.sum(OrderItem.qty * OrderItem.price), 0))\
             .join(OrderItem, OrderItem.product_id == Product.id)\
             .group_by(Product.category).all()
    rev_by_cat = [{"category": c or "Uncategorized", "revenue": float(r)} for c, r in rows]

    since = datetime.utcnow() - timedelta(days=30)
    series_rows = db.query(func.date(Order.order_date), func.coalesce(func.sum(Order.total_amount), 0))\
                    .filter(Order.order_date >= since)\
                    .group_by(func.date(Order.order_date))\
                    .order_by(func.date(Order.order_date)).all()
    sales_series = [{"day": str(d), "revenue": float(v)} for d, v in series_rows]

    low = db.query(Product).filter(Product.stock != None, Product.stock <= 5).all()
    inv = db.query(Product).order_by((Product.stock == None), Product.stock.asc()).limit(20).all()

    rows_b = db.query(Product.brand, func.coalesce(func.sum(OrderItem.qty * OrderItem.price), 0))\
              .join(OrderItem, OrderItem.product_id == Product.id)\
              .group_by(Product.brand).all()
    rev_by_brand = [{"brand": b or "Unknown", "revenue": float(v)} for b, v in rows_b]

    rows_u = db.query(Product.category, func.coalesce(func.sum(OrderItem.qty), 0))\
              .join(OrderItem, OrderItem.product_id == Product.id)\
              .group_by(Product.category).all()
    units_by_cat = [{"category": c or "Uncategorized", "units": int(v)} for c, v in rows_u]

    rows_o = db.query(func.date(Order.order_date), func.count(Order.id))\
               .filter(Order.order_date >= since)\
               .group_by(func.date(Order.order_date))\
               .order_by(func.date(Order.order_date)).all()
    orders_series = [{"day": str(d), "count": int(v)} for d, v in rows_o]

    weekday_rows = db.query(func.strftime('%w', Order.order_date), func.coalesce(func.sum(Order.total_amount), 0))\
                     .group_by(func.strftime('%w', Order.order_date)).all()
    weekday_map = {int(k): float(v) for k, v in weekday_rows if k is not None}
    weekday_labels = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"]
    weekday_rev = [weekday_map.get(i, 0.0) for i in range(7)]

    top_rows = db.query(Product.name, func.coalesce(func.sum(OrderItem.qty * OrderItem.price), 0))\
                 .join(OrderItem, OrderItem.product_id == Product.id)\
                 .group_by(Product.id)\
                 .order_by(func.sum(OrderItem.qty * OrderItem.price).desc())\
                 .limit(10).all()
    top_products = [{"name": n, "revenue": float(v)} for n, v in top_rows]

    recent = db.query(Order).order_by(Order.order_date.desc()).limit(10).all()
    recent_orders = []
    for o in recent:
        item_count = sum(it.qty for it in (o.items or []))
        recent_orders.append({"id": o.id, "amount": int(o.total_amount or 0), "date": o.order_date.strftime("%Y-%m-%d %H:%M"), "items": item_count})

    return render_template("admin.html",
        revenue=int(revenue), orders_count=int(orders_count), avg_order=avg_order, units_sold=int(units_sold),
        profit=int(profit), rev_by_cat=rev_by_cat, sales_series=sales_series, low=low, inv=inv,
        rev_by_brand=rev_by_brand, units_by_cat=units_by_cat, orders_series=orders_series,
        weekday_labels=weekday_labels, weekday_rev=weekday_rev, top_products=top_products,
        recent_orders=recent_orders)

@app.route("/admin/orders")
@admin_required
def admin_orders():
    db = get_db()
    ords = db.query(Order).order_by(Order.order_date.desc()).all()
    data = []
    for o in ords:
        user = db.query(User).get(o.user_id)
        ship = db.query(Shipment).filter_by(order_id=o.id).first()
        status = ship.status if ship else "pending"
        data.append({'order': o, 'user': user, 'ship_status': status})
    return render_template("admin_orders.html", orders=data)

@app.route("/admin/orders/<int:oid>/ship", methods=["POST"])
@admin_required
def admin_mark_shipped(oid):
    db = get_db()
    ship = db.query(Shipment).filter_by(order_id=oid).first()
    if not ship:
        ship = Shipment(order_id=oid, status="shipped", shipped_at=datetime.utcnow())
        db.add(ship)
    else:
        ship.status = "shipped"; ship.shipped_at = datetime.utcnow()
    db.commit()
    flash("Order marked as shipped.", "success")
    return redirect(url_for("admin_orders"))

@app.route("/admin/orders/<int:oid>/deliver", methods=["POST"])
@admin_required
def admin_mark_delivered(oid):
    db = get_db()
    ship = db.query(Shipment).filter_by(order_id=oid).first()
    if not ship:
        ship = Shipment(order_id=oid, status="delivered", delivered_at=datetime.utcnow())
        db.add(ship)
    else:
        ship.status = "delivered"; ship.delivered_at = datetime.utcnow()
    db.commit()
    flash("Order marked as delivered.", "success")
    return redirect(url_for("admin_orders"))

@app.route("/admin/orders/clear", methods=["POST"])
@admin_required
def admin_clear_orders():
    db = get_db()
    db.query(OrderItem).delete()
    db.query(Order).delete()
    db.query(Shipment).delete()
    db.commit()
    flash("All orders cleared.", "success")
    return redirect(url_for("admin_home"))

@app.route("/admin/export/orders.csv")
@admin_required
def admin_export_orders_csv():
    db = get_db()
    rows = db.query(Order).order_by(Order.order_date.desc()).all()
    out = ["order_id,user_id,amount,status,order_date,item_count"]
    for o in rows:
        cnt = sum((it.qty or 0) for it in (o.items or []))
        out.append(f"{o.id},{o.user_id},{int(o.total_amount or 0)},{o.status},{o.order_date.isoformat()},{cnt}")
    csv = "\n".join(out)
    return Response(csv, mimetype="text/csv", headers={"Content-Disposition":"attachment; filename=orders.csv"})

@app.route("/admin/tools/regenerate-images", methods=["POST"])
@admin_required
def admin_regen_images():
    db = get_db()
    prods = db.query(Product).all()
    for p in prods:
        p.image_url = gen_img(p.id, p.name, p.brand or "", p.category or "")
    db.commit()
    flash("Regenerated unique images for all products.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/tools/import-real-images", methods=["POST"])
@admin_required
def admin_import_real_images():
    db = get_db()
    src = os.path.join(STATIC_DIR, "real_images")
    if not os.path.isdir(src):
        flash("No 'static/real_images' folder found. Place your photos there and try again.", "error")
        return redirect(url_for("admin_products"))
    count = assign_images_from_dir(db, src)
    flash(f"Imported {count} images from real_images.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/products/quick_add", methods=["POST"]) 
@admin_required
def admin_products_quick_add():
  db = get_db()
  name = (request.form.get("name") or "").strip()
  if not name:
    flash("Product name is required.", "error")
    return redirect(url_for("admin_home"))
  brand = (request.form.get("brand") or "").strip()
  category = (request.form.get("category") or "").strip()
  try:
    price = int(request.form.get("price") or 0)
  except Exception:
    price = 0
  try:
    stock = int(request.form.get("stock") or 0)
  except Exception:
    stock = 0
  p = Product(name=name, brand=brand, category=category, price=price, stock=stock, description="", cost_price=int(price*0.6))
  db.add(p); db.flush()
  p.image_url = gen_img(p.id, p.name, p.brand or "", p.category or "")
  db.commit()
  flash(f"Created product #{p.id}: {p.name}", "success")
  return redirect(url_for("admin_home"))

# ---------- Admin Product CRUD ----------
@app.route("/admin/products")
@admin_required
def admin_products():
    db = get_db()
    q = request.args.get("q","").strip()
    query = db.query(Product)
    if q:
        like = f"%{q}%"
        query = query.filter((Product.name.ilike(like)) | (Product.brand.ilike(like)) | (Product.category.ilike(like)))
    products = query.order_by(Product.id.desc()).all()
    return render_template("admin_products.html", products=products, q=q)

@app.route("/admin/products/new", methods=["GET","POST"])
@admin_required
def admin_products_new():
    db = get_db()
    if request.method == "POST":
        name = request.form["name"].strip()
        brand = request.form.get("brand","").strip()
        category = request.form.get("category","").strip()
        price = int(request.form.get("price","0") or 0)
        stock = int(request.form.get("stock","0") or 0)
        description = request.form.get("description","").strip()
        p = Product(name=name, brand=brand, category=category, price=price, stock=stock, description=description, cost_price=int(price*0.6))
        db.add(p); db.commit()
        file = request.files.get("image")
        if file and '.' in file.filename:
            fn = secure_filename(file.filename); ext = fn.rsplit(".",1)[1].lower()
            if ext in {"png","jpg","jpeg","webp"}:
                rel = f"/static/images/products/{p.id}.{ext}"
                abs_path = os.path.join(BASE_DIR, rel.lstrip("/")); os.makedirs(os.path.dirname(abs_path), exist_ok=True)
                file.save(abs_path); p.image_url = rel; db.commit()
        if not p.image_url:
            p.image_url = gen_img(p.id, p.name, p.brand or "", p.category or ""); db.commit()
        flash("Product created.", "success"); return redirect(url_for("admin_products"))
    return render_template("admin_product_form.html", mode="new", product=None)

@app.route("/admin/products/<int:pid>/edit", methods=["GET","POST"])
@admin_required
def admin_products_edit(pid):
    db = get_db()
    p = db.query(Product).get(pid)
    if not p: flash("Product not found.", "error"); return redirect(url_for("admin_products"))
    if request.method == "POST":
        p.name = request.form["name"].strip()
        p.brand = request.form.get("brand","").strip()
        p.category = request.form.get("category","").strip()
        p.price = int(request.form.get("price","0") or 0)
        p.stock = int(request.form.get("stock","0") or 0)
        p.description = request.form.get("description","").strip()
        file = request.files.get("image")
        if file and '.' in file.filename:
            fn = secure_filename(file.filename); ext = fn.rsplit(".",1)[1].lower()
            if ext in {"png","jpg","jpeg","webp"}:
                rel = f"/static/images/products/{p.id}.{ext}"
                abs_path = os.path.join(BASE_DIR, rel.lstrip("/")); os.makedirs(os.path.dirname(abs_path), exist_ok=True)
                file.save(abs_path); p.image_url = rel
        db.commit(); flash("Product updated.", "success"); return redirect(url_for("admin_products"))
    return render_template("admin_product_form.html", mode="edit", product=p)

@app.route("/admin/products/<int:pid>/delete", methods=["POST"])
@admin_required
def admin_products_delete(pid):
    db = get_db()
    p = db.query(Product).get(pid)
    if not p: flash("Product not found.", "error"); return redirect(url_for("admin_products"))
    db.delete(p); db.commit(); flash("Product deleted.", "success")
    return redirect(url_for("admin_products"))

@app.after_request
def nocache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp

if __name__ == "__main__":
    print(f"{APP_NAME} running. Admin login: admin@glow.com / admin123")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
