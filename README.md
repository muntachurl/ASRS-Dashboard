# Cartesian Gantry ASRS Pharmacy Dashboard

This is a full-stack Flask application designed to control a hardware Cartesian Gantry Automated Storage and Retrieval System (ASRS) for a pharmacy. 

## Project Structure
- `app.py`: The main Flask server. Handles REST APIs, WebSockets (`flask-socketio`), and Database connections.
- `hardware.py`: The bridge script designed to communicate with the physical Cartesian Gantry via serial (`pyserial`). Uses mock simulation mode if no hardware is detected.
- `asrs.db`: The SQLite database containing tables for `medicines` (the master catalog of available drugs in Bangladesh), `inventory` (live tracking of the 16x16 grid), and `orders`.
- `static/`: Contains the frontend UI layer.
  - `admin.html`: The Pharmacist Dashboard (Orders, Gantry Storage, Analytics, Hardware Logs).
  - `customer.html`: The storefront for customers to place orders.
  - `login.html`: Role-based authentication gate.
  - `script.js`: Handles API calls, WebSocket events, and Chart.js rendering.
  - `style.css`: A comprehensive Neumorphic (Soft UI) design system.

## Key Features & Business Logic
1. **FEFO Enforcement**: When fulfilling orders, the system forces First-Expire-First-Out logic. It will span multiple slots if needed to satisfy an order quantity, and will safely abort/block any attempts to retrieve expired medicines.
2. **Auto-Ejection Sorting**: The system features Analytics and Sorting calculations. Running the sorting algorithm will immediately instruct the hardware to eject any expired stock into the disposal bin, and then optimize the remaining high-demand stock by moving them to the front slots.
3. **OCR Integration Ready**: The Admin storage interface utilizes specialized HTML `<datalist>` inputs for "Type" and "Dosage", allowing external OCR camera scripts to scrape text from medicine boxes and directly inject the values into the DOM.
4. **Hardware Concurrency**: `hardware.py` executes all movement jobs in a background daemon thread so it never freezes the Flask server, communicating its live status back to the frontend terminal via WebSockets.

## Setup
1. Install dependencies: `pip install -r requirements.txt`
2. Run the server: `python app.py`
3. Access at: `http://127.0.0.1:5000`
