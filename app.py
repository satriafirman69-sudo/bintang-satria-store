from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime, timedelta, timezone
import sqlite3
import jwt
from dotenv import load_dotenv
import os

load_dotenv()

app = Flask(__name__)

# KONFIGURASI ENVIRONMENT VARIABLE
app.secret_key = os.getenv("SECRET_KEY")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 1

DATABASE = os.getenv("DATABASE", "users.db")

# DECORATOR TOKEN JWT
def token_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get("Authorization")

        if not auth_header or not auth_header.startswith("Bearer "):
            return {"message": "Token tidak ditemukan."}, 401

        token = auth_header.split(" ", 1)[1]

        try:
            data = jwt.decode(
                token,
                JWT_SECRET_KEY,
                algorithms=[JWT_ALGORITHM]
            )

            current_user = data["username"]

        except jwt.ExpiredSignatureError:
            return {"message": "Token sudah kedaluwarsa."}, 401

        except jwt.InvalidTokenError:
            return {"message": "Token tidak valid."}, 401

        return f(current_user, *args, **kwargs)

    return decorated_function

# KONFIGURASI DATABASE
DATABASE = "users.db"


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# MEMBUAT TABEL PENGGUNA
def init_db():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    # Membuat akun admin awal jika belum tersedia
    admin = conn.execute(
        "SELECT * FROM users WHERE username = ?",
        ("admin",)
    ).fetchone()

    if admin is None:
        conn.execute(
            """
            INSERT INTO users (username, password, role)
            VALUES (?, ?, ?)
            """,
            (
                "admin",
                generate_password_hash("admin123"),
                "admin"
            )
        )

    conn.commit()
    conn.close()
    
    # INISIALISASI DATABASE
init_db()

# DECORATOR LOGIN REQUIRED
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "username" not in session:
            flash("Silakan login terlebih dahulu.", "error")
            return redirect(url_for("login"))

        return f(*args, **kwargs)

    return decorated_function


# DECORATOR ROLE REQUIRED
def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "username" not in session:
                flash("Silakan login terlebih dahulu.", "error")
                return redirect(url_for("login"))

            if session.get("role") != role:
                flash("Kamu tidak memiliki akses.", "error")
                return redirect(url_for("home"))

            return f(*args, **kwargs)

        return decorated_function

    return decorator


PRODUCTS = [
    {"id": 1, "name": "Headphone Wireless", "category": "Elektronik",
     "price": 185000, "emoji": "🎧",
     "description": "Headphone nyaman untuk musik dan belajar."},
    {"id": 2, "name": "Smartwatch Sport", "category": "Elektronik",
     "price": 275000, "emoji": "⌚",
     "description": "Jam tangan modern untuk aktivitas sehari-hari."},
    {"id": 3, "name": "Tas Casual", "category": "Fashion",
     "price": 150000, "emoji": "🎒",
     "description": "Tas praktis untuk kuliah dan bepergian."},
    {"id": 4, "name": "Sepatu Sneakers", "category": "Fashion",
     "price": 320000, "emoji": "👟",
     "description": "Sepatu santai dengan desain kekinian."},
    {"id": 5, "name": "Botol Minum", "category": "Aksesori",
     "price": 45000, "emoji": "🥤",
     "description": "Botol minum untuk menemani aktivitas."},
    {"id": 6, "name": "Lampu Meja", "category": "Aksesori",
     "price": 95000, "emoji": "💡",
     "description": "Lampu meja untuk belajar dan bekerja."}
]


@app.template_filter("rupiah")
def rupiah(value):
    return "Rp{:,.0f}".format(value).replace(",", ".")


@app.context_processor
def cart_counter():
    return {"cart_count": sum(session.get("cart", {}).values())}


def get_cart():
    cart_data = session.get("cart", {})
    items = []

    for product in PRODUCTS:
        quantity = cart_data.get(str(product["id"]), 0)

        if quantity > 0:
            item = product.copy()
            item["quantity"] = quantity
            item["subtotal"] = product["price"] * quantity
            items.append(item)

    return items


@app.route("/")
def home():
    return render_template("home.html", products=PRODUCTS[:3])


# LOGIN

# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            cart_data = session.get("cart", {})

            session.clear()
            session["cart"] = cart_data
            session["username"] = user["username"]
            session["role"] = user["role"]

            flash("Login berhasil!", "success")
            return redirect(url_for("home"))

        flash("Username atau password salah.", "error")

    return render_template("login.html")


# REGISTRASI
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(username) < 3:
            flash("Username minimal 3 karakter.", "error")

        elif len(password) < 8:
            flash("Password minimal 8 karakter.", "error")

        elif password != confirm_password:
            flash("Konfirmasi password tidak cocok.", "error")

        else:
            conn = get_db_connection()

            existing_user = conn.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,)
            ).fetchone()

            if existing_user:
                flash("Username sudah digunakan.", "error")
            else:
                hashed_password = generate_password_hash(password)

                conn.execute(
                    """
                    INSERT INTO users (username, password, role)
                    VALUES (?, ?, ?)
                    """,
                    (username, hashed_password, "pelanggan")
                )

                conn.commit()
                flash("Registrasi berhasil! Silakan login.", "success")
                conn.close()

                return redirect(url_for("login"))

            conn.close()

    return render_template("register.html")


# API LOGIN JWT
@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}

    username = data.get("username", "").strip()
    password = data.get("password", "")

    conn = get_db_connection()

    user = conn.execute(
        "SELECT * FROM users WHERE username = ?",
        (username,)
    ).fetchone()

    conn.close()

    if not user or not check_password_hash(user["password"], password):
        return {"message": "Username atau password salah."}, 401

    payload = {
        "username": user["username"],
        "role": user["role"],
        "exp": datetime.now(timezone.utc)
               + timedelta(hours=JWT_EXPIRATION_HOURS)
    }

    token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )

    return {
        "message": "Login API berhasil.",
        "token": token,
        "token_type": "Bearer",
        "expires_in": 3600
    }, 200


# API PROFIL DILINDUNGI JWT
@app.route("/api/profile", methods=["GET"])
@token_required
def api_profile(current_user):

    conn = get_db_connection()

    user = conn.execute(
        "SELECT username, role FROM users WHERE username = ?",
        (current_user,)
    ).fetchone()

    conn.close()

    if not user:
        return {"message": "Pengguna tidak ditemukan."}, 404

    return {
        "message": "Berhasil mengakses API profil.",
        "user": {
            "username": user["username"],
            "role": user["role"]
        }
    }, 200


# LOGOUT
@app.route("/logout")
def logout():
    session.pop("username", None)
    session.pop("role", None)

    flash("Kamu berhasil logout.", "success")
    return redirect(url_for("home"))


@app.route("/produk")
def products():
    keyword = request.args.get("q", "").strip().lower()

    filtered = [
        p for p in PRODUCTS
        if keyword in p["name"].lower()
        or keyword in p["category"].lower()
    ]

    return render_template(
        "products.html", products=filtered, keyword=keyword
    )


@app.route("/tambah/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    product = next(
        (p for p in PRODUCTS if p["id"] == product_id), None
    )

    if not product:
        flash("Produk tidak ditemukan.", "error")
        return redirect(url_for("products"))

    cart_data = session.get("cart", {})
    key = str(product_id)
    cart_data[key] = cart_data.get(key, 0) + 1
    session["cart"] = cart_data

    flash("Produk berhasil ditambahkan ke keranjang.", "success")
    return redirect(request.referrer or url_for("products"))


@app.route("/keranjang")
def cart():
    items = get_cart()
    total = sum(item["subtotal"] for item in items)

    return render_template("cart.html", items=items, total=total)


@app.route("/hapus/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart_data = session.get("cart", {})
    cart_data.pop(str(product_id), None)
    session["cart"] = cart_data

    flash("Produk berhasil dihapus.", "success")
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    items = get_cart()
    total = sum(item["subtotal"] for item in items)

    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        email = request.form.get("email", "").strip()
        alamat = request.form.get("alamat", "").strip()

        if not items:
            flash("Keranjang masih kosong.", "error")
            return redirect(url_for("products"))

        if not nama or not email or not alamat:
            flash("Semua kolom wajib diisi.", "error")
        else:
            session["cart"] = {}
            flash(
                f"Pesanan demo berhasil dibuat atas nama {nama}.",
                "success"
            )
            return redirect(url_for("home"))

    return render_template(
        "checkout.html", items=items, total=total
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
