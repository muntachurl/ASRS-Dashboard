import sqlite3
from flask import Flask, request, jsonify, send_from_directory, session, redirect, url_for
from flask_socketio import SocketIO
from datetime import datetime
from hardware import ASRSHardware

import os

app = Flask(__name__, static_folder='static')
app.secret_key = 'super_secret_key_for_fypd' # In production, use environment variable
socketio = SocketIO(app, cors_allowed_origins="*")

# Make the database path absolute so it works perfectly on BOTH localhost and PythonAnywhere
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, 'asrs.db')

hardware = ASRSHardware(socketio=socketio)

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

# --- Routing ---

@app.route('/')
def index():
    return redirect('/customer')

@app.route('/customer')
def serve_customer():
    return send_from_directory(app.static_folder, 'customer.html')

@app.route('/admin')
def serve_admin():
    if 'user_id' not in session:
        return redirect('/login')
    return send_from_directory(app.static_folder, 'admin.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return send_from_directory(app.static_folder, 'login.html')
    
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE username=? AND password=?', (username, password)).fetchone()
    conn.close()
    
    if user:
        session['user_id'] = user['id']
        session['role'] = user['role']
        return jsonify({"status": "success", "role": user['role']})
    return jsonify({"status": "error", "message": "Invalid credentials"}), 401

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory(app.static_folder, path)

# --- APIs ---

@app.route('/api/auth/me', methods=['GET'])
def get_me():
    if 'user_id' in session:
        return jsonify({"logged_in": True, "role": session['role']})
    return jsonify({"logged_in": False})

@app.route('/api/inventory', methods=['GET'])
def get_inventory():
    conn = get_db_connection()
    inventory = conn.execute('''
        SELECT i.x, i.y, i.quantity, i.expiry_date, i.demand_score,
               m.medicine_name, m.generic_name, m.strength, m.manufacturer_name
        FROM inventory i
        JOIN medicines m ON i.medicine_id = m.id
    ''').fetchall()
    conn.close()
    return jsonify([dict(row) for row in inventory])

@app.route('/api/search', methods=['GET'])
def search():
    q = request.args.get('q', '')
    if len(q) < 2: return jsonify([])
    conn = get_db_connection()
    medicines = conn.execute('''
        SELECT * FROM medicines 
        WHERE medicine_name LIKE ? OR generic_name LIKE ? 
        LIMIT 10
    ''', (f'{q}%', f'{q}%')).fetchall()
    conn.close()
    return jsonify([dict(row) for row in medicines])

@app.route('/api/orders/create', methods=['POST'])
def create_order():
    data = request.json
    customer_name = data.get('customer_name', 'Guest')
    items = data.get('items', [])
    
    if not items:
        return jsonify({"status": "error", "message": "No items in order"}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Inventory Validation
    today = datetime.now().strftime('%Y-%m-%d')
    for item in items:
        available = conn.execute('''
            SELECT SUM(quantity) as total 
            FROM inventory 
            WHERE medicine_id = ? AND quantity > 0 AND (expiry_date > ? OR expiry_date = '')
        ''', (item['medicine_id'], today)).fetchone()['total']
        
        if not available or available < item['quantity']:
            conn.close()
            return jsonify({"status": "error", "message": "One or more items are currently unavailable in the requested quantities."}), 400
            
    cursor.execute('INSERT INTO orders (customer_name) VALUES (?)', (customer_name,))
    order_id = cursor.lastrowid
    
    for item in items:
        cursor.execute('INSERT INTO order_items (order_id, medicine_id, quantity) VALUES (?, ?, ?)',
                      (order_id, item['medicine_id'], item['quantity']))
                      
    conn.commit()
    conn.close()
    
    # Notify admin dashboard
    socketio.emit('new_order', {'order_id': order_id, 'customer_name': customer_name})
    return jsonify({"status": "success", "order_id": order_id})

@app.route('/api/orders/pending', methods=['GET'])
def get_pending_orders():
    if 'user_id' not in session: return jsonify([]), 401
    conn = get_db_connection()
    orders = conn.execute("SELECT * FROM orders WHERE status='Pending' ORDER BY timestamp ASC").fetchall()
    
    result = []
    for o in orders:
        items = conn.execute('''
            SELECT oi.quantity, m.medicine_name 
            FROM order_items oi
            JOIN medicines m ON oi.medicine_id = m.id
            WHERE oi.order_id = ?
        ''', (o['id'],)).fetchall()
        
        order_dict = dict(o)
        order_dict['items'] = [dict(i) for i in items]
        result.append(order_dict)
        
    conn.close()
    return jsonify(result)

@app.route('/api/orders/past', methods=['GET'])
def get_past_orders():
    if 'user_id' not in session: return jsonify([]), 401
    conn = get_db_connection()
    orders = conn.execute("SELECT * FROM orders WHERE status='Fulfilled' ORDER BY timestamp DESC LIMIT 50").fetchall()
    
    result = []
    for o in orders:
        items = conn.execute('''
            SELECT oi.quantity, m.medicine_name 
            FROM order_items oi
            JOIN medicines m ON oi.medicine_id = m.id
            WHERE oi.order_id = ?
        ''', (o['id'],)).fetchall()
        
        order_dict = dict(o)
        order_dict['items'] = [dict(i) for i in items]
        result.append(order_dict)
        
    conn.close()
    return jsonify(result)

@app.route('/api/orders/fulfill/<int:order_id>', methods=['POST'])
def fulfill_order(order_id):
    if session.get('role') != 'Pharmacist':
        return jsonify({"status": "error", "message": "Only Pharmacists can fulfill orders."}), 403
        
    conn = get_db_connection()
    items = conn.execute('SELECT medicine_id, quantity FROM order_items WHERE order_id=?', (order_id,)).fetchall()
    
    today = datetime.now().strftime('%Y-%m-%d')
    updates = []
    hardware_jobs = []
    
    for item in items:
        needed_qty = item['quantity']
        
        # Fetch valid stock ordered by expiry_date ASC (FEFO)
        batches = conn.execute('''
            SELECT x, y, quantity, demand_score, expiry_date 
            FROM inventory 
            WHERE medicine_id=? AND quantity > 0 AND (expiry_date > ? OR expiry_date = '')
            ORDER BY CASE WHEN expiry_date = '' THEN 1 ELSE 0 END, expiry_date ASC
        ''', (item['medicine_id'], today)).fetchall()
        
        for batch in batches:
            if needed_qty <= 0:
                break
                
            take_qty = min(needed_qty, batch['quantity'])
            needed_qty -= take_qty
            
            new_qty = batch['quantity'] - take_qty
            new_demand = batch['demand_score'] + 1
            
            updates.append((new_qty, new_demand, batch['x'], batch['y']))
            hardware_jobs.append(('Retrieve', batch['x'], batch['y']))
            
        if needed_qty > 0:
            conn.close()
            return jsonify({"status": "error", "message": "Insufficient valid stock to fulfill order."}), 400
            
    # Apply updates if all items are fully satisfied
    for u in updates:
        conn.execute('UPDATE inventory SET quantity=?, demand_score=? WHERE x=? AND y=?', u)
        
    for job in hardware_jobs:
        hardware.execute_job(job[0], job[1], job[2])
            
    conn.execute("UPDATE orders SET status='Fulfilled' WHERE id=?", (order_id,))
    conn.commit()
    conn.close()
    
    return jsonify({"status": "success", "message": "Order fulfilled. Gantry activated."})

@app.route('/api/store', methods=['POST'])
def store_medicine():
    if session.get('role') != 'Pharmacist': return jsonify({"status": "error", "message": "Unauthorized"}), 403
    data = request.json
    x, y, med_id, qty, exp = data.get('x'), data.get('y'), data.get('medicine_id'), data.get('quantity'), data.get('expiry_date')
    
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO inventory (x, y, medicine_id, quantity, expiry_date, demand_score)
        VALUES (?, ?, ?, ?, ?, 0)
        ON CONFLICT(x, y) DO UPDATE SET medicine_id=excluded.medicine_id, quantity=excluded.quantity, expiry_date=excluded.expiry_date
    ''', (x, y, med_id, qty, exp))
    conn.commit()
    conn.close()
    
    hardware.execute_job('Store', x, y)
    return jsonify({"status": "success", "message": "Store job initiated."})

@app.route('/api/inventory/locations/<int:med_id>', methods=['GET'])
def get_inventory_locations(med_id):
    if session.get('role') != 'Pharmacist': return jsonify([]), 403
    conn = get_db_connection()
    locations = conn.execute('''
        SELECT x, y, quantity, expiry_date 
        FROM inventory 
        WHERE medicine_id = ? AND quantity > 0
    ''', (med_id,)).fetchall()
    conn.close()
    return jsonify([dict(row) for row in locations])

@app.route('/api/analytics', methods=['GET'])
def get_analytics():
    conn = get_db_connection()
    # 1. Capacity
    occupied = conn.execute('SELECT COUNT(*) as count FROM inventory WHERE quantity > 0').fetchone()['count']
    total_slots = 256
    capacity = {
        "occupied": occupied,
        "empty": total_slots - occupied
    }
    
    # 2. Top Demand
    top_demand = conn.execute('''
        SELECT m.medicine_name, i.demand_score 
        FROM inventory i 
        JOIN medicines m ON i.medicine_id = m.id 
        ORDER BY i.demand_score DESC LIMIT 5
    ''').fetchall()
    
    conn.close()
    return jsonify({
        "capacity": capacity,
        "top_demand": [dict(row) for row in top_demand]
    })

@app.route('/api/suggest-sorting', methods=['GET'])
def suggest_sorting():
    strategy = request.args.get('strategy', 'demand')
    today = datetime.now().strftime('%Y-%m-%d')
    conn = get_db_connection()
    
    # 1. ALWAYS Find expired items
    expired = conn.execute('''
        SELECT i.x, i.y, m.medicine_name, i.expiry_date 
        FROM inventory i JOIN medicines m ON i.medicine_id = m.id
        WHERE i.expiry_date != '' AND i.expiry_date <= ? AND i.quantity > 0
    ''', (today,)).fetchall()
    
    suggestions = [f"[EXPIRED] Eject and dispose of {row['medicine_name']} from Slot ({row['x']},{row['y']}) (Expired: {row['expiry_date']})." for row in expired]
    
    if strategy == 'demand':
        # Suggest moving highest demand unexpired to front
        top_items = conn.execute('''
            SELECT i.x, i.y, m.medicine_name, i.demand_score 
            FROM inventory i JOIN medicines m ON i.medicine_id = m.id
            WHERE i.demand_score > 0 AND (i.x > 3 OR i.y > 3) AND (i.expiry_date > ? OR i.expiry_date = '') AND i.quantity > 0
            ORDER BY i.demand_score DESC LIMIT 3
        ''', (today,)).fetchall()
        
        suggestions.extend([f"[OPTIMIZE] Move {row['medicine_name']} from ({row['x']},{row['y']}) to front slots due to high demand ({row['demand_score']})." for row in top_items])
    else:
        # FEFO unexpired
        expiring_items = conn.execute('''
            SELECT i.x, i.y, m.medicine_name, i.expiry_date 
            FROM inventory i JOIN medicines m ON i.medicine_id = m.id
            WHERE i.expiry_date != '' AND i.expiry_date > ? AND (i.x > 3 OR i.y > 3) AND i.quantity > 0
            ORDER BY i.expiry_date ASC LIMIT 3
        ''', (today,)).fetchall()
        
        suggestions.extend([f"[FEFO] Move {row['medicine_name']} from ({row['x']},{row['y']}) to front slots due to imminent expiry ({row['expiry_date']})." for row in expiring_items])
        
    conn.close()
    return jsonify({"suggestions": suggestions})

@app.route('/api/execute-sorting', methods=['POST'])
def execute_sorting():
    if session.get('role') != 'Pharmacist':
        return jsonify({"status": "error", "message": "Only Pharmacists can execute sorting tasks."}), 403
        
    today = datetime.now().strftime('%Y-%m-%d')
    conn = get_db_connection()
    
    # Eject expired items
    expired = conn.execute('SELECT x, y, medicine_id FROM inventory WHERE expiry_date != "" AND expiry_date <= ? AND quantity > 0', (today,)).fetchall()
    
    for row in expired:
        conn.execute('UPDATE inventory SET quantity=0 WHERE x=? AND y=?', (row['x'], row['y']))
        hardware.execute_job('Eject_Expired', row['x'], row['y'])
        
    conn.commit()
    conn.close()
    
    return jsonify({"status": "success", "message": f"Sorting executed. Ejected {len(expired)} expired batches."})

if __name__ == '__main__':
    socketio.run(app, debug=True, port=5000, allow_unsafe_werkzeug=True)
