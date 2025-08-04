# app.py
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import os
from io import StringIO
from io import BytesIO
import csv

app = Flask(__name__)
app.secret_key = 'supersecretkey'

# DB connection
def get_db():
    os.makedirs('database', exist_ok=True)
    conn = sqlite3.connect('database/finsave.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT
    )''')
    cur.execute('''CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount REAL,
    category TEXT,
    type TEXT,
    date TEXT,
    note TEXT,
    tag TEXT
)''')



    try:
        cur.execute('ALTER TABLE transactions ADD COLUMN tag TEXT')
    except sqlite3.OperationalError:
        pass

    cur.execute('''CREATE TABLE IF NOT EXISTS budgets (
        user_id INTEGER PRIMARY KEY,
        amount REAL
    )''')

    conn.commit()
    conn.close()

init_db()

# Routes
@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, password))
            conn.commit()
            flash('Registration successful! Please login.')
            return redirect(url_for('login'))
        except:
            flash('Username already exists!')
            return redirect(url_for('register'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            return redirect(url_for('dashboard'))
        flash('Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db()
    user_id = session['user_id']
    from_date = request.form.get('from_date') or None
    to_date = request.form.get('to_date') or None

    if from_date and to_date:
        transactions = conn.execute('''SELECT * FROM transactions WHERE user_id = ? 
                                       AND date BETWEEN ? AND ? ORDER BY date DESC''',
                                       (user_id, from_date, to_date)).fetchall()
        income = conn.execute('''SELECT SUM(amount) FROM transactions WHERE user_id = ? 
                                 AND type = "income" AND date BETWEEN ? AND ?''',
                                 (user_id, from_date, to_date)).fetchone()[0] or 0
        expense = conn.execute('''SELECT SUM(amount) FROM transactions WHERE user_id = ? 
                                  AND type = "expense" AND date BETWEEN ? AND ?''',
                                  (user_id, from_date, to_date)).fetchone()[0] or 0
        filter_range = f"{from_date} to {to_date}"
    else:
        # Default to current month
        month = datetime.now().strftime('%Y-%m')
        transactions = conn.execute('''SELECT * FROM transactions WHERE user_id = ? 
                                       AND strftime('%Y-%m', date) = ? ORDER BY date DESC''',
                                       (user_id, month)).fetchall()
        income = conn.execute('''SELECT SUM(amount) FROM transactions WHERE user_id = ? 
                                 AND type = "income" AND strftime('%Y-%m', date) = ?''',
                                 (user_id, month)).fetchone()[0] or 0
        expense = conn.execute('''SELECT SUM(amount) FROM transactions WHERE user_id = ? 
                                  AND type = "expense" AND strftime('%Y-%m', date) = ?''',
                                  (user_id, month)).fetchone()[0] or 0
        filter_range = f"{month}"

    budget = conn.execute('SELECT amount FROM budgets WHERE user_id = ?', (user_id,)).fetchone()
    return render_template('dashboard.html', transactions=transactions, income=income, expense=expense,
                           budget=budget['amount'] if budget else 0, filter_range=filter_range)


@app.route('/add', methods=['GET', 'POST'])
def add_transaction():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        try:
            user_id = session['user_id']
            amount = float(request.form['amount'])
            category = request.form['category']
            ttype = request.form['type']
            date = request.form['date']
            note = request.form.get('note', '')
            tag = request.form.get('tag', '')

            conn = get_db()
            conn.execute('''
                INSERT INTO transactions (user_id, amount, category, type, date, note, tag)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (user_id, amount, category, ttype, date, note, tag))
            conn.commit()
            conn.close()

            print("✅ Transaction saved successfully.")
            return redirect(url_for('dashboard'))

        except Exception as e:
            import traceback
            traceback.print_exc()
            return f"<h3>❌ Error while saving transaction: {e}</h3>"

    return render_template('add_transaction.html')



@app.route('/budget', methods=['GET', 'POST'])
def set_budget():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_db()
    user_id = session['user_id']
    if request.method == 'POST':
        amount = float(request.form['amount'])
        if conn.execute('SELECT * FROM budgets WHERE user_id = ?', (user_id,)).fetchone():
            conn.execute('UPDATE budgets SET amount = ? WHERE user_id = ?', (amount, user_id))
        else:
            conn.execute('INSERT INTO budgets (user_id, amount) VALUES (?, ?)', (user_id, amount))
        conn.commit()
        return redirect(url_for('dashboard'))
    current_budget = conn.execute('SELECT amount FROM budgets WHERE user_id = ?', (user_id,)).fetchone()
    return render_template('set_budget.html', budget=current_budget['amount'] if current_budget else 0)

@app.route('/charts', methods=['GET', 'POST'])
def charts():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    selected_month = request.form.get('month') if request.method == 'POST' else datetime.now().strftime('%Y-%m')
    return render_template('charts.html', selected_month=selected_month)


@app.route('/chart-data')
def chart_data():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db()
    user_id = session['user_id']
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')

    if from_date and to_date:
        data = conn.execute('''SELECT category, SUM(amount) as total FROM transactions
                               WHERE user_id = ? AND type = "expense"
                               AND date BETWEEN ? AND ? GROUP BY category''',
                               (user_id, from_date, to_date)).fetchall()
    else:
        # default to current month
        month = datetime.now().strftime('%Y-%m')
        data = conn.execute('''SELECT category, SUM(amount) as total FROM transactions
                               WHERE user_id = ? AND type = "expense"
                               AND strftime('%Y-%m', date) = ?
                               GROUP BY category''',
                               (user_id, month)).fetchall()

    categories = [row['category'] for row in data]
    totals = [row['total'] for row in data]
    return jsonify({"labels": categories, "data": totals})


@app.route('/export')
def export():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    user_id = session['user_id']
    transactions = conn.execute('SELECT * FROM transactions WHERE user_id = ?', (user_id,)).fetchall()

    # Write CSV content to text buffer
    csv_text = StringIO()
    writer = csv.writer(csv_text)
    writer.writerow(['Date', 'Type', 'Category', 'Amount', 'Note', 'Tag'])

    for t in transactions:
        writer.writerow([t['date'], t['type'], t['category'], t['amount'], t['note'], t['tag']])

    # Encode text buffer to binary buffer
    csv_bytes = BytesIO()
    csv_bytes.write(csv_text.getvalue().encode('utf-8'))
    csv_bytes.seek(0)

    return send_file(
        csv_bytes,
        mimetype='text/csv',
        download_name='transactions.csv',
        as_attachment=True
    )

if __name__ == '__main__':
    app.run(debug=True)
