from flask import Flask, render_template, request, redirect, session, jsonify
import pandas as pd
import pyodbc
from datetime import datetime, date, timedelta
from config import UserConfig

app = Flask(__name__)
app.secret_key = "supersecretkey_123"

def _to_float(value):
    """Convert value to float, returning 0.0 if None or invalid."""
    if value is None:
        return 0.0
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0

def _build_conn_string(server, database, user, password, port=1433):
    return (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={server},{port};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password};"
        "TrustServerCertificate=yes;"
    )

def try_login_sql(server, database, user, password, port=1433):
    conn_string = _build_conn_string(server, database, user, password, port)
    try:
        with pyodbc.connect(conn_string, timeout=4) as conn:
            # success if connection opens
            return True
    except Exception:
        return False
    
def get_connection():
    server = session.get('server')
    database = session.get('database')
    username = session.get('username')
    password = session.get('password')
    port = session.get('port', '1433')

    if not all([server, database, username, password]):
        raise RuntimeError('Database credentials missing in session')

    conn_string = _build_conn_string(server, database, username, password, port)
    return pyodbc.connect(conn_string)

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        # store credentials in a config object as requested by provided code
        UserConfig.server = request.form.get('server')
        UserConfig.database = request.form.get('database')
        UserConfig.username = request.form.get('username')
        UserConfig.password = request.form.get('password')
        UserConfig.port = request.form.get('port', '1433')

        try:
            # validate by opening a short-lived connection
            with pyodbc.connect(UserConfig.get_connection_string(), timeout=4):
                session['logged_in'] = True
                return redirect('/dashboard')
        except Exception as e:
            # show error on login page
            return render_template('login.html', error=str(e))

    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'logged_in' not in session:
        return redirect('/')

    selected_year = request.args.get("year", None)

    try:
        with pyodbc.connect(UserConfig.get_connection_string()) as conn:
            # --- Ambil semua tahun yang tersedia ---
            df_years = pd.read_sql("""
                SELECT DISTINCT YEAR(tanggal) AS tahun
                FROM dbo.mon_t_penjualan_all
                ORDER BY tahun DESC
            """, conn)

            available_years = df_years['tahun'].tolist()

            # Jika user belum pilih → pakai tahun terbaru
            if not selected_year:
                selected_year = available_years[0]

            selected_year = int(selected_year)

            # --- Ambil data view untuk tahun tertentu ---
            df = pd.read_sql(
                f"SELECT * FROM dbo.mon_t_penjualan_all WHERE YEAR(tanggal) = {selected_year}",
                conn
            )

        # PERCANTIK DATAFRAME
        df['tanggal'] = pd.to_datetime(df['tanggal'], errors='coerce')
        df['Total'] = pd.to_numeric(df['Total'], errors='coerce').fillna(0)     

        # -------------------------
        # SUMMARY metrics
        # -------------------------
        total_penjualan = df['Total'].sum()
        jumlah_nota = df['No. Transaksi'].nunique()

        # -------------------------
        # TOP 10 DIVISI
        # -------------------------
        df_divisi = (
            df.groupby('Divisi')['Total']
              .sum()
              .sort_values(ascending=False)
              .head(10)
              .reset_index()
              .to_dict(orient='records')
        )

        # -------------------------
        # TOP 10 CUSTOMER
        # -------------------------
        df_customers = (
            df.groupby('Customer')['Total']
              .sum()
              .sort_values(ascending=False)
              .head(10)
              .reset_index()
              .to_dict(orient='records')
        )

    except Exception as e:
        print("Error dashboard:", e)
        return redirect('/')

    return render_template(
        "dashboard.html",
        total_penjualan=total_penjualan,
        jumlah_nota=jumlah_nota,
        df_divisi=df_divisi,
        df_customers=df_customers,
        available_years=available_years,
        selected_year=selected_year,
        now=datetime.now()
    )


# ---------------------------------------------------------
# API: sales trend (last 30 days)
# ---------------------------------------------------------
@app.route('/api/sales_trend')
def api_sales_trend():
    if not session.get("logged_in"):
        return jsonify({"error": "not authenticated"}), 401

    selected_year = request.args.get("year", datetime.now().year)

    try:
        with pyodbc.connect(UserConfig.get_connection_string()) as conn:
            df = pd.read_sql(
                f"SELECT * FROM dbo.mon_t_penjualan_all WHERE YEAR(tanggal) = {selected_year}",
                conn
            )

        df['tanggal'] = pd.to_datetime(df['tanggal'], errors='coerce')
        df['Total'] = pd.to_numeric(df['Total'], errors='coerce').fillna(0)

        daily = df.groupby(df['tanggal'].dt.date)['Total'].sum()

        # buat range tanggal per tahun
        start = date(int(selected_year), 1, 1)
        end = date(int(selected_year), 12, 31)
        dates = pd.date_range(start, end)

        labels = dates.date.astype(str).tolist()
        data = [float(daily.get(d.date(), 0)) for d in dates]

        return jsonify({"labels": labels, "data": data})

    except Exception as e:
        print("Trend error:", e)
        return jsonify({"error": "failed"}), 500



@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True)
