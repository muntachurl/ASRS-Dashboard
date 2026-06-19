import sqlite3
import pandas as pd
import os
import random
from datetime import datetime, timedelta

DB_FILE = 'asrs.db'
CSV_FILE = '../archive/all_medicine_and_drug_price_data(20k)_Bangladesh.csv'

def init_db():
    print("Initializing Database...")
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    cursor.execute('DROP TABLE IF EXISTS inventory')
    cursor.execute('DROP TABLE IF EXISTS medicines')
    cursor.execute('DROP TABLE IF EXISTS jobs')
    cursor.execute('DROP TABLE IF EXISTS orders')
    cursor.execute('DROP TABLE IF EXISTS order_items')
    cursor.execute('DROP TABLE IF EXISTS users')

    cursor.execute('''
        CREATE TABLE medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medicine_name TEXT,
            category_name TEXT,
            generic_name TEXT,
            strength TEXT,
            manufacturer_name TEXT
        )
    ''')

    cursor.execute('''
        CREATE TABLE inventory (
            x INTEGER,
            y INTEGER,
            medicine_id INTEGER,
            quantity INTEGER,
            expiry_date DATE,
            demand_score INTEGER DEFAULT 0,
            PRIMARY KEY (x, y),
            FOREIGN KEY (medicine_id) REFERENCES medicines (id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_type TEXT,
            target_x INTEGER,
            target_y INTEGER,
            status TEXT DEFAULT 'Pending',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT,
            status TEXT DEFAULT 'Pending',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER,
            medicine_id INTEGER,
            quantity INTEGER,
            FOREIGN KEY (order_id) REFERENCES orders (id),
            FOREIGN KEY (medicine_id) REFERENCES medicines (id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT
        )
    ''')

    print("Tables created. Seeding data...")

    # Seed Admin User
    cursor.execute("INSERT INTO users (username, password, role) VALUES ('admin', 'admin', 'Pharmacist')")
    cursor.execute("INSERT INTO users (username, password, role) VALUES ('tech', 'tech', 'Technician')")

    if os.path.exists(CSV_FILE):
        try:
            df = pd.read_csv(CSV_FILE)
            df = df[['medicine_name', 'category_name', 'generic_name', 'strength', 'manufacturer_name']].fillna('')
            df.to_sql('medicines', conn, if_exists='append', index=False)
            print(f"Successfully seeded {len(df)} medicines into the database.")
        except Exception as e:
            print(f"Error seeding database: {e}")
    else:
        print(f"CSV file not found at {CSV_FILE}")

    # Generate some realistic mock data for Analytics and Testing
    print("Seeding grid inventory with demand data...")
    inventory_data = []
    today = datetime.now()
    
    # We will populate 40 slots out of 256
    used_slots = set()
    for _ in range(40):
        while True:
            x = random.randint(1, 16)
            y = random.randint(1, 16)
            if (x, y) not in used_slots:
                used_slots.add((x, y))
                break
        
        medicine_id = random.randint(1, 19000)
        quantity = random.randint(0, 100)
        
        # Mix of expired, expiring soon, and good dates
        days_offset = random.randint(-10, 365)
        expiry_date = (today + timedelta(days=days_offset)).strftime('%Y-%m-%d')
        
        # High demand for some, low for others
        demand_score = random.randint(0, 50) 
        
        inventory_data.append((x, y, medicine_id, quantity, expiry_date, demand_score))
        
    cursor.executemany('''
        INSERT INTO inventory (x, y, medicine_id, quantity, expiry_date, demand_score)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', inventory_data)

    conn.commit()
    conn.close()
    print("Database initialized successfully.")

if __name__ == '__main__':
    init_db()
