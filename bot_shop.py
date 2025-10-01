from telebot import TeleBot, types
import sqlite3, math
from datetime import datetime
from config import API

bot = TeleBot(API)

# ---- ایجاد پایگاه داده ----
db = sqlite3.connect('shop.db')
cur = db.cursor()

# جدول کاربران
cur.execute("""
CREATE TABLE IF NOT EXISTS users(
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    phone TEXT,
    address TEXT
);
""")

# جدول محصولات
cur.execute("""
CREATE TABLE IF NOT EXISTS products(
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    description TEXT,
    price REAL NOT NULL,
    stock INTEGER DEFAULT 0
);
""")

# جدول سبد خرید
cur.execute("""
CREATE TABLE IF NOT EXISTS cart (
    cart_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product_id INTEGER,
    quantity INTEGER DEFAULT 1,
    FOREIGN KEY(user_id) REFERENCES users(user_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id)
);
""")

# جدول سفارشات
cur.execute("""
CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    total_price REAL,
    status TEXT DEFAULT 'pending',
    coupon_code TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(user_id)
);
""")

# جدول آیتم‌های سفارش
cur.execute("""
CREATE TABLE IF NOT EXISTS order_items (
    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER,
    product_id INTEGER,
    quantity INTEGER,
    price REAL,
    FOREIGN KEY(order_id) REFERENCES orders(order_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id)
);
""")

# جدول کوپن‌ها
cur.execute("""
CREATE TABLE IF NOT EXISTS coupons (
    coupon_id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    discount_type TEXT NOT NULL,
    discount_value REAL NOT NULL,
    expire_date TEXT NOT NULL,
    usage_limit INTEGER DEFAULT 1,
    used_count INTEGER DEFAULT 0
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS support_messages(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    message TEXT,
    reply TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
""")


db.commit()
db.close()

# ----------------------------
# دیکشنری موقت برای کوپن‌ها
user_coupons = {}

# دیکشنری موقت برای ثبت نام
dic = {}

# ----------------------------
# استارت ربات
@bot.message_handler(commands=['start'])
def welcome(message):
    bot.send_message(message.chat.id,'سلام! این یک ربات فروشگاهی است.')
    
    db = sqlite3.connect('shop.db')
    cur = db.cursor()
    
    cur.execute('SELECT * FROM users WHERE user_id = ? ', (message.chat.id,))
    if not cur.fetchone():
        markup = types.InlineKeyboardMarkup()
        btn = types.InlineKeyboardButton('ثبت نام', callback_data='sign_up')
        markup.add(btn)
        bot.send_message(message.chat.id,'ابتدا باید در ربات ثبت نام کنید', reply_markup=markup)
        db.close()
        return
    
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add('🛍 محصولات','🛒 سبد خرید','🎟 کوپن تخفیف','ℹ️ پشتیبانی')
    bot.send_message(message.chat.id,'به منوی اصلی خوش آمدید 🛒', reply_markup=markup)
    db.close()

# ----------------------------
# ثبت نام کاربر
def process_name(message):
    user_id = message.chat.id
    dic[user_id] = {"name": message.text}
    msg = bot.send_message(user_id, "شماره تلفن خود را وارد کنید 📱:")
    bot.register_next_step_handler(msg, process_phone)

def process_phone(message):
    user_id = message.chat.id
    dic[user_id]["phone"] = message.text
    msg = bot.send_message(user_id, "آدرس خود را وارد کنید 🏠:")
    bot.register_next_step_handler(msg, process_address)

def process_address(message):
    user_id = message.chat.id
    name = dic[user_id]["name"]
    phone = dic[user_id]["phone"]
    address = message.text
    
    db = sqlite3.connect('shop.db')
    cur = db.cursor()
    cur.execute(
        "INSERT OR REPLACE INTO users (user_id, name, phone, address) VALUES (?, ?, ?, ?)",
        (user_id, name, phone, address)
    )
    db.commit()
    db.close()
    
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add('🛍 محصولات','🛒 سبد خرید','🎟 کوپن تخفیف','📦 سفارش‌ها','ℹ️ پشتیبانی')
    bot.send_message(user_id,"✅ ثبت‌نام شما با موفقیت انجام شد!\nبه منوی اصلی خوش آمدید 🛒", reply_markup=markup)

# ----------------------------
# هندلر اینلاین برای ثبت نام
@bot.callback_query_handler(func=lambda call: call.data == 'sign_up')
def signup(call):
    bot.answer_callback_query(call.id, 'بیاید ثبت نام کنید ✍️')
    msg = bot.send_message(call.message.chat.id, 'لطفا نام خود را وارد کنید:')
    bot.register_next_step_handler(msg, process_name)

# ----------------------------
# نمایش محصولات
def show_products(message, page=1):
    db = sqlite3.connect("shop.db")
    cur = db.cursor()

    cur.execute("SELECT COUNT(*) FROM products")
    total_products = cur.fetchone()[0]
    page_size = 5
    total_pages = max(1, math.ceil(total_products / page_size))
    offset = (page - 1) * page_size

    cur.execute("SELECT product_id, name, price FROM products LIMIT ? OFFSET ?", (page_size, offset))
    products = cur.fetchall()
    db.close()

    text = f"📦 لیست محصولات (صفحه {page}/{total_pages}):\n\n"
    markup = types.InlineKeyboardMarkup()
    for pid, name, price in products:
        text += f"🔹 {name} - {price} تومان\n"
        markup.add(types.InlineKeyboardButton(f"➕ افزودن {name}", callback_data=f"add_{pid}"))

    nav = []
    if page > 1:
        nav.append(types.InlineKeyboardButton("◀️ قبلی", callback_data=f"page_{page-1}"))
    if page < total_pages:
        nav.append(types.InlineKeyboardButton("▶️ بعدی", callback_data=f"page_{page+1}"))
    if nav:
        markup.row(*nav)

    bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "🛍 محصولات")
def handle_show_products(message):
    show_products(message, 1)

@bot.callback_query_handler(func=lambda call: call.data.startswith("page_"))
def paginate(call):
    page = int(call.data.split("_")[1])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_products(call.message, page)

# -----پشتیبانی بات

@bot.message_handler(func=lambda m: m.text == "ℹ️ پشتیبانی")
def support_start(message):
    bot.send_message(message.chat.id, "✍️ لطفا پیام خود را بنویسید، تیم پشتیبانی پاسخ خواهد داد.")
    bot.register_next_step_handler(message, save_support_message)

def save_support_message(message):
    user_id = message.chat.id
    user_msg = message.text

    db = sqlite3.connect("shop.db")
    cur = db.cursor()
    cur.execute("INSERT INTO support_messages (user_id, message) VALUES (?, ?)", (user_id, user_msg))
    db.commit()
    db.close()

    # ارسال پیام به ادمین
    admin_id = message.chat.id  # 👈 آیدی عددی تلگرام ادمین
    bot.send_message(admin_id, f"📩 پیام جدید از کاربر {user_id}:\n\n{user_msg}")

    bot.send_message(user_id, "✅ پیام شما به پشتیبانی ارسال شد. به زودی پاسخ دریافت خواهید کرد.")
    
@bot.message_handler(commands=['reply'])
def reply_to_user(message):
    try:
        # فرمت دستور: /reply user_id جواب
        parts = message.text.split(" ", 2)
        user_id = int(parts[1])
        reply_text = parts[2]

        db = sqlite3.connect("shop.db")
        cur = db.cursor()
        cur.execute("""
            UPDATE support_messages
            SET reply = ?
            WHERE user_id = ?
            ORDER BY id DESC LIMIT 1
        """, (reply_text, user_id))
        db.commit()
        db.close()

        bot.send_message(user_id, f"💬 پاسخ پشتیبانی:\n{reply_text}")
        bot.send_message(message.chat.id, "✅ پاسخ شما برای کاربر ارسال شد.")

    except Exception as e:
        bot.send_message(message.chat.id, f"❌ خطا در ارسال پاسخ: {e}")




# -----------------------
# افزودن محصول به سبد خرید
@bot.callback_query_handler(func=lambda call: call.data.startswith("add_"))
def add_to_cart(call):
    product_id = int(call.data.split("_")[1])
    user_id = call.message.chat.id

    db = sqlite3.connect("shop.db")
    cur = db.cursor()

    cur.execute("SELECT stock FROM products WHERE product_id = ?", (product_id,))
    row = cur.fetchone()
    if not row:
        db.close()
        bot.answer_callback_query(call.id, "محصول پیدا نشد.", show_alert=True)
        return
    stock = row[0]

    cur.execute("SELECT quantity FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    row = cur.fetchone()
    if row:
        qty = row[0]
        if qty + 1 > stock:
            bot.answer_callback_query(call.id, "❌ موجودی کافی نیست.", show_alert=True)
            db.close()
            return
        cur.execute("UPDATE cart SET quantity = quantity + 1 WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    else:
        if stock < 1:
            bot.answer_callback_query(call.id, "❌ موجودی کافی نیست.", show_alert=True)
            db.close()
            return
        cur.execute("INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, ?)", (user_id, product_id, 1))

    db.commit()
    db.close()
    bot.answer_callback_query(call.id, "✅ محصول به سبد اضافه شد.")

# ----------------------------
# نمایش و مدیریت سبد خرید
def show_cart(message):
    user_id = message.chat.id
    db = sqlite3.connect("shop.db")
    cur = db.cursor()

    cur.execute("""
        SELECT p.name, p.price, c.quantity, c.product_id
        FROM cart c
        JOIN products p ON c.product_id = p.product_id
        WHERE c.user_id = ?
    """, (user_id,))
    items = cur.fetchall()
    db.close()

    if not items:
        bot.send_message(user_id, "🛒 سبد خرید شما خالی است.")
        return

    total_price = sum(price * qty for _, price, qty, _ in items)
    final_price = total_price

    if user_id in user_coupons:
        _, final_price = user_coupons[user_id]

    text = "🛒 سبد خرید شما:\n\n"
    markup = types.InlineKeyboardMarkup()
    for name, price, qty, pid in items:
        total = price * qty
        text += f"🔹 {name} | {price} تومان × {qty} = {total} تومان\n"
        markup.add(types.InlineKeyboardButton(f"❌ حذف {name}", callback_data=f"remove_{pid}"))

    if user_id in user_coupons:
        text += f"\n💰 مجموع قبل از تخفیف: {total_price} تومان"
        text += f"\n💳 مبلغ پس از تخفیف کوپن: {final_price} تومان"
    else:
        text += f"\n💰 مجموع: {total_price} تومان"

    markup.add(types.InlineKeyboardButton("✅ ثبت سفارش", callback_data="checkout"))
    bot.send_message(user_id, text, reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "🛒 سبد خرید")
def handle_show_cart(message):
    show_cart(message)

@bot.callback_query_handler(func=lambda call: call.data.startswith("remove_"))
def remove_from_cart(call):
    user_id = call.message.chat.id
    product_id = int(call.data.split("_")[1])

    db = sqlite3.connect("shop.db")
    cur = db.cursor()
    cur.execute("DELETE FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    db.commit()
    db.close()

    bot.answer_callback_query(call.id, "❌ محصول از سبد خرید حذف شد")
    show_cart(call.message)

# ----------------------------
# کوپن تخفیف
def validate_coupon(code, total_price):
    db = sqlite3.connect("shop.db")
    cur = db.cursor()
    cur.execute("SELECT discount_type, discount_value, expire_date, usage_limit, used_count FROM coupons WHERE code = ?", (code,))
    row = cur.fetchone()
    db.close()

    if not row:
        return False, "❌ کد تخفیف نامعتبر است.", total_price

    dtype, value, expire, limit, used = row

    today = datetime.now().date()
    if datetime.strptime(expire, "%Y-%m-%d").date() < today:
        return False, "❌ این کوپن منقضی شده است.", total_price
    if used >= limit:
        return False, "❌ این کوپن به سقف استفاده رسیده است.", total_price

    if dtype == "percent":
        discount = int(total_price * value / 100)
    else:
        discount = value

    final_price = max(total_price - discount, 0)
    return True, f"✅ کوپن اعمال شد! تخفیف: {discount} تومان\n💰 مبلغ نهایی: {final_price} تومان", final_price

@bot.message_handler(func=lambda m: m.text == "🎟 کوپن تخفیف")
def ask_coupon(message):
    msg = bot.send_message(message.chat.id, "🎟 لطفاً کد کوپن خود را وارد کنید:")
    bot.register_next_step_handler(msg, apply_coupon)

def apply_coupon(message):
    user_id = message.chat.id
    code = message.text.strip()

    db = sqlite3.connect("shop.db")
    cur = db.cursor()
    cur.execute("""
        SELECT p.price, c.quantity 
        FROM cart c
        JOIN products p ON c.product_id = p.product_id
        WHERE c.user_id = ?
    """, (user_id,))
    items = cur.fetchall()
    db.close()

    if not items:
        bot.send_message(user_id, "❌ سبد خرید شما خالی است.")
        return

    total_price = sum(price * qty for price, qty in items)
    ok, msg_text, final_price = validate_coupon(code, total_price)
    bot.send_message(user_id, msg_text)

    if ok:
        user_coupons[user_id] = (code, final_price)

# ----------------------------
# ثبت سفارش
def process_checkout(user_id):
    db = sqlite3.connect("shop.db")
    cur = db.cursor()

    cur.execute("""
        SELECT p.product_id, p.name, p.price, c.quantity
        FROM cart c
        JOIN products p ON c.product_id = p.product_id
        WHERE c.user_id = ?
    """, (user_id,))
    items = cur.fetchall()

    if not items:
        db.close()
        return "❌ سبد خرید شما خالی است!"

    total_price = sum(price * qty for _, _, price, qty in items)
    final_price = total_price
    applied_coupon = None

    if user_id in user_coupons:
        code, final_price = user_coupons[user_id]
        applied_coupon = code
        db2 = sqlite3.connect("shop.db")
        cur2 = db2.cursor()
        cur2.execute("UPDATE coupons SET used_count = used_count + 1 WHERE code = ?", (code,))
        db2.commit()
        db2.close()
        del user_coupons[user_id]

    cur.execute("""
        INSERT INTO orders (user_id, total_price, status, coupon_code)
        VALUES (?, ?, 'pending', ?)
    """, (user_id, final_price, applied_coupon))

    order_id = cur.lastrowid

    for pid, name, price, qty in items:
        cur.execute("""
            INSERT INTO order_items (order_id, product_id, quantity, price)
            VALUES (?, ?, ?, ?)
        """, (order_id, pid, qty, price))

    cur.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))

    db.commit()
    db.close()

    return f"✅ سفارش شما با موفقیت ثبت شد!\n💰 مبلغ کل: {final_price} تومان\n📦 وضعیت: در انتظار پرداخت"

@bot.callback_query_handler(func=lambda call: call.data == "checkout")
def inline_checkout(call):
    user_id = call.message.chat.id
    result = process_checkout(user_id)
    bot.send_message(user_id, result)

# ----------------------------
bot.infinity_polling()
