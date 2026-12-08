import streamlit as st
import sqlite3
import pandas as pd
import hashlib
import secrets
import jwt
from datetime import datetime, timedelta

# ---------------- CONFIGURATION ----------------

st.set_page_config(
    page_title="Smart Inventory System",
    page_icon="📦",
    layout="wide"
)

SECRET_KEY = "change-this-to-your-own-secret-key"
DB_NAME = "inventory.db"

# ---------------- DATABASE ----------------

def connect():
    return sqlite3.connect(DB_NAME)

def create_tables():
    conn = connect()
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT,
        sku TEXT,
        category TEXT,
        price REAL,
        stock INTEGER,
        min_stock INTEGER,
        UNIQUE(user_id, sku)
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS transactions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        product_id INTEGER,
        transaction_type TEXT,
        quantity INTEGER,
        supplier TEXT,
        date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()

create_tables()

# ---------------- PASSWORD SECURITY ----------------

def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        100000
    ).hex()

    return salt + ":" + hashed

def verify_password(password, stored):
    salt, old_hash = stored.split(":")

    return hash_password(password, salt) == stored

# ---------------- JWT AUTHENTICATION ----------------

def generate_token(user_id):
    payload = {
        "user_id": user_id,
        "exp": datetime.utcnow() + timedelta(hours=2)
    }

    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

def get_user():
    token = st.session_state.get("token")

    if not token:
        return None

    try:
        data = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=["HS256"]
        )
        return data["user_id"]

    except jwt.InvalidTokenError:
        st.session_state.token = None
        return None

# ---------------- LOGIN / REGISTER ----------------

def authentication():

    st.title("📦 Smart Inventory Management")
    st.write("Welcome! Please Login or Create Account.")

    choice = st.radio(
        "Select Option",
        ["Login", "Register"],
        horizontal=True
    )

    if choice == "Register":

        st.subheader("Create Account")

        name = st.text_input("Full Name")
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")

        if st.button("Register", use_container_width=True):

            if not name.strip() or not email.strip() or not password:
                st.error("Please fill all fields.")

            elif len(password) < 8:
                st.error("Password must contain at least 8 characters.")

            else:
                conn = connect()
                c = conn.cursor()

                try:
                    c.execute(
                        "INSERT INTO users(name,email,password) VALUES(?,?,?)",
                        (name.strip(), email.strip().lower(),
                         hash_password(password))
                    )

                    conn.commit()
                    st.success("Account created! Please login.")

                except sqlite3.IntegrityError:
                    st.error("Email already registered.")

                finally:
                    conn.close()

    else:

        st.subheader("Login")

        email = st.text_input("Email Address")
        password = st.text_input("Password", type="password")

        if st.button("Login", use_container_width=True):

            conn = connect()
            c = conn.cursor()

            c.execute(
                "SELECT id,password FROM users WHERE email=?",
                (email.strip().lower(),)
            )

            user = c.fetchone()
            conn.close()

            if user and verify_password(password, user[1]):

                st.session_state.token = generate_token(user[0])
                st.rerun()

            else:
                st.error("Invalid email or password.")

# ---------------- MAIN APPLICATION ----------------

def main_app(user_id):

    st.sidebar.title("📦 Inventory System")

    menu = st.sidebar.radio(
        "Navigation",
        [
            "Dashboard",
            "Products",
            "Purchase",
            "Sales",
            "Suppliers",
            "Low Stock",
            "Reports"
        ]
    )

    if st.sidebar.button("Logout"):
        st.session_state.token = None
        st.rerun()

    conn = connect()

    # ---------------- DASHBOARD ----------------

    if menu == "Dashboard":

        st.title("📊 Dashboard")
        st.write("Inventory Overview")

        c = conn.cursor()

        c.execute(
            "SELECT COUNT(*), COALESCE(SUM(stock),0) FROM products WHERE user_id=?",
            (user_id,)
        )

        total_products, total_stock = c.fetchone()

        c.execute(
            "SELECT COUNT(*) FROM products WHERE user_id=? AND stock<=min_stock",
            (user_id,)
        )

        low_stock = c.fetchone()[0]

        c.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id=? AND transaction_type='Sale'",
            (user_id,)
        )

        total_sales = c.fetchone()[0]

        a, b, d, e = st.columns(4)

        a.metric("Total Products", total_products)
        b.metric("Total Stock", total_stock)
        d.metric("Low Stock Items", low_stock)
        e.metric("Sales Transactions", total_sales)

        st.subheader("Recent Transactions")

        df = pd.read_sql_query("""
        SELECT p.name, t.transaction_type,
        t.quantity, t.supplier, t.date
        FROM transactions t
        JOIN products p ON t.product_id=p.id
        WHERE t.user_id=?
        ORDER BY t.id DESC LIMIT 10
        """, conn, params=(user_id,))

        st.dataframe(df, use_container_width=True)

    # ---------------- PRODUCTS ----------------

    elif menu == "Products":

        st.title("🛍️ Product Management")

        with st.form("add_product"):

            st.subheader("Add New Product")

            name = st.text_input("Product Name")
            sku = st.text_input("Product Code")
            category = st.text_input("Category")
            price = st.number_input("Price", min_value=0.01)
            stock = st.number_input("Opening Stock", min_value=0, step=1)
            minimum = st.number_input("Minimum Stock", min_value=0, step=1)

            submit = st.form_submit_button("Add Product")

            if submit:

                if name.strip() and sku.strip():

                    try:
                        conn.execute("""
                        INSERT INTO products
                        (user_id,name,sku,category,price,stock,min_stock)
                        VALUES(?,?,?,?,?,?,?)
                        """, (
                            user_id, name.strip(), sku.strip(),
                            category, price, stock, minimum
                        ))

                        conn.commit()
                        st.success("Product added successfully!")
                        st.rerun()

                    except sqlite3.IntegrityError:
                        st.error("Product code already exists.")

                else:
                    st.error("Enter product name and code.")

        st.subheader("All Products")

        df = pd.read_sql_query(
            "SELECT * FROM products WHERE user_id=?",
            conn, params=(user_id,)
        )

        st.dataframe(df, use_container_width=True)

        if not df.empty:

            st.subheader("Edit / Delete Product")

            product_id = st.selectbox(
                "Select Product",
                df["id"].tolist()
            )

            product = df[df["id"] == product_id].iloc[0]

            with st.form("update_product"):

                new_name = st.text_input(
                    "Product Name", value=product["name"]
                )

                new_category = st.text_input(
                    "Category", value=product["category"] or ""
                )

                new_price = st.number_input(
                    "Price", min_value=0.01,
                    value=float(product["price"])
                )

                new_min = st.number_input(
                    "Minimum Stock", min_value=0,
                    value=int(product["min_stock"])
                )

                update = st.form_submit_button("Update Product")

                if update:

                    conn.execute("""
                    UPDATE products
                    SET name=?,category=?,price=?,min_stock=?
                    WHERE id=? AND user_id=?
                    """, (
                        new_name, new_category, new_price,
                        new_min, product_id, user_id
                    ))

                    conn.commit()
                    st.success("Product updated!")
                    st.rerun()

            if st.button("Delete Product"):

                conn.execute("""
                DELETE FROM transactions
                WHERE product_id=? AND user_id=?
                """, (product_id, user_id))

                conn.execute("""
                DELETE FROM products
                WHERE id=? AND user_id=?
                """, (product_id, user_id))

                conn.commit()
                st.success("Product deleted!")
                st.rerun()

    # ---------------- PURCHASE ----------------

    elif menu == "Purchase":

        st.title("📥 Purchase Management")

        df = pd.read_sql_query(
            "SELECT id,name,stock FROM products WHERE user_id=?",
            conn, params=(user_id,)
        )

        if not df.empty:

            product_id = st.selectbox(
                "Select Product",
                df["id"].tolist(),
                format_func=lambda x: df[df.id == x]["name"].iloc[0]
            )

            quantity = st.number_input(
                "Purchase Quantity", min_value=1, step=1
            )

            supplier = st.text_input("Supplier Name")

            if st.button("Confirm Purchase"):

                try:
                    conn.execute("BEGIN")

                    conn.execute("""
                    UPDATE products SET stock=stock+?
                    WHERE id=? AND user_id=?
                    """, (quantity, product_id, user_id))

                    conn.execute("""
                    INSERT INTO transactions
                    (user_id,product_id,transaction_type,quantity,supplier)
                    VALUES(?,?,?,?,?)
                    """, (
                        user_id, product_id, "Purchase",
                        quantity, supplier
                    ))

                    conn.commit()
                    st.success("Purchase recorded!")
                    st.rerun()

                except Exception:
                    conn.rollback()
                    st.error("Purchase could not be recorded.")

        else:
            st.info("Add products first.")

    # ---------------- SALES ----------------

    elif menu == "Sales":

        st.title("📤 Sales Management")

        df = pd.read_sql_query(
            "SELECT id,name,stock FROM products WHERE user_id=?",
            conn, params=(user_id,)
        )

        if not df.empty:

            product_id = st.selectbox(
                "Select Product",
                df["id"].tolist(),
                format_func=lambda x: df[df.id == x]["name"].iloc[0]
            )

            available = int(
                df[df.id == product_id]["stock"].iloc[0]
            )

            st.info(f"Available Stock: {available}")

            quantity = st.number_input(
                "Sale Quantity", min_value=1, step=1
            )

            if st.button("Confirm Sale"):

                try:
                    conn.execute("BEGIN IMMEDIATE")

                    c = conn.execute("""
                    UPDATE products
                    SET stock=stock-?
                    WHERE id=? AND user_id=? AND stock>=?
                    """, (quantity, product_id, user_id, quantity))

                    if c.rowcount == 0:
                        conn.rollback()
                        st.error("Insufficient stock!")
                    else:

                        conn.execute("""
                        INSERT INTO transactions
                        (user_id,product_id,transaction_type,quantity)
                        VALUES(?,?,?,?)
                        """, (
                            user_id, product_id,
                            "Sale", quantity
                        ))

                        conn.commit()
                        st.success("Sale recorded successfully!")
                        st.rerun()

                except Exception:
                    conn.rollback()
                    st.error("Sale could not be recorded.")

        else:
            st.info("Add products first.")

    # ---------------- SUPPLIERS ----------------

    elif menu == "Suppliers":

        st.title("🚚 Supplier Information")

        st.write(
            "Enter supplier information when recording purchases. "
            "Supplier names are available in transaction history."
        )

        df = pd.read_sql_query("""
        SELECT DISTINCT supplier
        FROM transactions
        WHERE user_id=? AND supplier IS NOT NULL
        AND supplier!=''
        """, conn, params=(user_id,))

        st.dataframe(df, use_container_width=True)

    # ---------------- LOW STOCK ----------------

    elif menu == "Low Stock":

        st.title("⚠️ Low Stock Alerts")

        df = pd.read_sql_query("""
        SELECT name,category,stock,min_stock
        FROM products
        WHERE user_id=? AND stock<=min_stock
        """, conn, params=(user_id,))

        if not df.empty:
            st.warning("Some products need restocking!")
            st.dataframe(df, use_container_width=True)
        else:
            st.success("All products have sufficient stock!")

    # ---------------- REPORTS ----------------

    elif menu == "Reports":

        st.title("📈 Inventory Reports")

        df = pd.read_sql_query("""
        SELECT p.name,p.category,p.stock,
        COALESCE(SUM(CASE
            WHEN t.transaction_type='Purchase'
            THEN t.quantity ELSE 0 END),0) AS purchases,
        COALESCE(SUM(CASE
            WHEN t.transaction_type='Sale'
            THEN t.quantity ELSE 0 END),0) AS sales
        FROM products p
        LEFT JOIN transactions t
        ON p.id=t.product_id AND t.user_id=?
        WHERE p.user_id=?
        GROUP BY p.id
        """, conn, params=(user_id,user_id))

        st.dataframe(df, use_container_width=True)

        st.download_button(
            "📥 Download CSV Report",
            df.to_csv(index=False),
            "inventory_report.csv",
            "text/csv"
        )

    conn.close()

# ---------------- APPLICATION START ----------------

user_id = get_user()

if user_id is None:
    authentication()
else:
    main_app(user_id)