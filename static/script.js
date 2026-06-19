let userRole = null;
let chartsInitialized = false;

document.addEventListener('DOMContentLoaded', async () => {
    // Determine which page we are on
    if(document.getElementById('user-role-display')) {
        // Admin page
        await checkAuth();
        initGrid();
        fetchInventory();
        setupAdminAutocomplete();
        setupWebSockets();
        fetchPendingOrders();
    }
});

// Auth
async function checkAuth() {
    const res = await fetch('/api/auth/me');
    const data = await res.json();
    if(data.logged_in) {
        userRole = data.role;
        document.getElementById('user-role-display').innerText = `Role: ${userRole}`;
    } else {
        window.location.href = '/login';
    }
}

// WebSockets
function setupWebSockets() {
    const socket = io();
    
    socket.on('connect', () => {
        appendLog('Connected to ASRS Main Server.');
    });

    socket.on('hardware_update', (data) => {
        appendLog(data.log);
    });

    socket.on('new_order', (data) => {
        appendLog(`🔔 New Order received from ${data.customer_name} (Order #${data.order_id})`);
        fetchPendingOrders(); // Refresh orders list
    });
}

function appendLog(msg) {
    const terminal = document.getElementById('hardware-terminal');
    if(!terminal) return;
    const line = document.createElement('div');
    line.className = 'terminal-line';
    const time = new Date().toLocaleTimeString();
    line.innerText = `[${time}] ${msg}`;
    terminal.appendChild(line);
    terminal.scrollTop = terminal.scrollHeight;
}

// Tabs
function switchTab(tabId) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.style.display = 'none');
    
    event.target.classList.add('active');
    document.getElementById(`${tabId}-tab`).style.display = 'block';

    if (tabId === 'analytics' && !chartsInitialized) {
        loadAnalytics();
        chartsInitialized = true;
    }
}

// Grid
function initGrid() {
    const grid = document.getElementById('storage-grid');
    grid.innerHTML = '';
    for (let y = 1; y <= 16; y++) {
        for (let x = 1; x <= 16; x++) {
            const cell = document.createElement('div');
            cell.className = 'grid-cell';
            cell.id = `cell-${x}-${y}`;
            cell.setAttribute('data-info', `Slot: (${x}, ${y}) - Empty`);
            
            cell.onclick = () => {
                const sx = document.getElementById('store-x');
                if(sx) {
                    sx.value = x;
                    document.getElementById('store-y').value = y;
                }
            };
            grid.appendChild(cell);
        }
    }
}

async function fetchInventory() {
    const res = await fetch('/api/inventory');
    const data = await res.json();
    
    initGrid();
    const alerts = [];
    const today = new Date();
    const twentyDaysFromNow = new Date();
    twentyDaysFromNow.setDate(today.getDate() + 20);

    data.forEach(item => {
        const cell = document.getElementById(`cell-${item.x}-${item.y}`);
        if (cell) {
            let cellClass = 'occupied';
            let expiryDate = new Date(item.expiry_date);

            if (item.expiry_date && expiryDate <= today) {
                cellClass = 'danger';
                alerts.push({ type: 'danger', msg: `EXPIRED: ${item.medicine_name} at (${item.x},${item.y}).` });
            } else if (item.expiry_date && expiryDate <= twentyDaysFromNow) {
                cellClass = 'warning';
                alerts.push({ type: 'warning', msg: `Expiring Soon: ${item.medicine_name} at (${item.x},${item.y})` });
            }

            if (item.quantity === 0) {
                cellClass = 'danger';
            } else if (item.quantity < 10 && cellClass !== 'danger') {
                cellClass = 'warning';
                alerts.push({ type: 'warning', msg: `Low Stock (${item.quantity} left): ${item.medicine_name}` });
            }

            cell.classList.add(cellClass);
            cell.setAttribute('data-info', `${item.medicine_name} | Qty: ${item.quantity} | Exp: ${item.expiry_date || 'N/A'}`);
        }
    });

    renderAlerts(alerts);
}

function renderAlerts(alerts) {
    const container = document.getElementById('alerts-container');
    container.innerHTML = '';
    
    if (alerts.length === 0) {
        container.innerHTML = '<p class="text-muted" style="padding: 1rem;">System optimal. No warnings.</p>';
        return;
    }

    alerts.forEach(alert => {
        const div = document.createElement('div');
        div.className = `neu-well`;
        div.style.marginBottom = '12px';
        div.style.borderLeft = `4px solid ${alert.type === 'danger' ? 'var(--danger)' : 'var(--warning)'}`;
        div.innerHTML = `<strong>${alert.type.toUpperCase()}</strong><br><span style="font-size:0.85rem">${alert.msg}</span>`;
        container.appendChild(div);
    });
}

// Autocomplete Admin
function setupAdminAutocomplete() {
    const input = document.getElementById('admin-search');
    const resultsBox = document.getElementById('admin-search-results');
    let timeout = null;

    if(!input) return;

    input.addEventListener('input', () => {
        document.getElementById('existing-batches-info').style.display = 'none';
        document.getElementById('selected-med-id').value = '';
        document.getElementById('store-type').value = '';
        document.getElementById('store-dosage').value = '';
        
        clearTimeout(timeout);
        timeout = setTimeout(async () => {
            const q = input.value;
            if (q.length < 2) {
                resultsBox.style.display = 'none';
                return;
            }

            const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
            const results = await res.json();
            
            resultsBox.innerHTML = '';
            if (results.length > 0) {
                results.forEach(med => {
                    const item = document.createElement('div');
                    item.style.padding = '12px 20px';
                    item.style.cursor = 'pointer';
                    item.style.borderBottom = '1px solid rgba(0,0,0,0.05)';
                    item.innerHTML = `<strong>${med.medicine_name}</strong> <span class="text-muted" style="font-size:0.85rem">(${med.strength})</span> <br> <span class="text-muted" style="font-size:0.8rem">${med.generic_name} | ${med.manufacturer_name}</span>`;
                    
                    item.onmouseenter = () => item.style.background = 'rgba(108, 99, 255, 0.1)';
                    item.onmouseleave = () => item.style.background = 'transparent';

                    item.onclick = () => {
                        input.value = med.medicine_name;
                        document.getElementById('selected-med-id').value = med.id;
                        
                        const categoryField = document.getElementById('store-type');
                        if (categoryField) categoryField.value = med.category_name || '';
                        
                        const dosageField = document.getElementById('store-dosage');
                        if (dosageField) dosageField.value = med.strength || '';
                        
                        resultsBox.style.display = 'none';
                        fetchExistingBatches(med.id);
                    };
                    resultsBox.appendChild(item);
                });
                resultsBox.style.display = 'block';
            }
        }, 600);
    });
    
    document.addEventListener('click', (e) => {
        if (!input.contains(e.target) && !resultsBox.contains(e.target)) {
            resultsBox.style.display = 'none';
        }
    });
}

async function fetchExistingBatches(medId) {
    const res = await fetch(`/api/inventory/locations/${medId}`);
    const data = await res.json();
    const infoDiv = document.getElementById('existing-batches-info');
    
    if (data.length > 0) {
        let msg = `<strong>Current inventory for this medicine:</strong><br>`;
        data.forEach(b => {
            msg += `- Slot (${b.x}, ${b.y}) | Qty: ${b.quantity} | Exp: ${b.expiry_date || 'N/A'}<br>`;
        });
        infoDiv.innerHTML = msg;
        infoDiv.style.display = 'block';
    } else {
        infoDiv.innerHTML = '<em>This medicine is not currently stored in the gantry.</em>';
        infoDiv.style.display = 'block';
    }
}

// Store Medicine
async function storeMedicine() {
    if(userRole !== 'Pharmacist') {
        alert("Only Pharmacists can execute store jobs.");
        return;
    }

    const medId = document.getElementById('selected-med-id').value;
    const x = document.getElementById('store-x').value;
    const y = document.getElementById('store-y').value;
    const qty = document.getElementById('store-qty').value;
    const expiry = document.getElementById('store-expiry').value;

    if (!medId || !x || !y || !qty || !expiry) {
        alert("Please fill all fields.");
        return;
    }

    const res = await fetch('/api/store', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            medicine_id: parseInt(medId), x: parseInt(x), y: parseInt(y), 
            quantity: parseInt(qty), expiry_date: expiry
        })
    });
    
    if(res.ok) {
        document.getElementById('store-x').value = '';
        document.getElementById('store-y').value = '';
        document.getElementById('store-qty').value = '';
        document.getElementById('admin-search').value = '';
        document.getElementById('store-type').value = '';
        document.getElementById('store-dosage').value = '';
        document.getElementById('existing-batches-info').style.display = 'none';
        setTimeout(fetchInventory, 2000); // give hardware time
    } else {
        alert("Failed to store.");
    }
}

// Orders
async function fetchPendingOrders() {
    const res = await fetch('/api/orders/pending');
    if(res.status === 401) return;
    const orders = await res.json();
    
    const container = document.getElementById('orders-container');
    const badge = document.getElementById('orders-badge');
    container.innerHTML = '';
    
    if(orders.length > 0) {
        badge.style.display = 'inline-block';
        badge.innerText = orders.length;
    } else {
        badge.style.display = 'none';
        container.innerHTML = '<p class="text-muted" style="padding:1rem;">No pending orders.</p>';
        return;
    }

    orders.forEach(order => {
        const div = document.createElement('div');
        div.className = 'neu-well';
        div.style.marginBottom = '1rem';
        
        let itemsHtml = order.items.map(i => `<li>${i.quantity}x ${i.medicine_name}</li>`).join('');
        
        div.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <div>
                    <strong>Order #${order.id}</strong> - ${order.customer_name}<br>
                    <span style="font-size:0.8rem" class="text-muted">${order.timestamp}</span>
                </div>
                <button class="neu-btn neu-btn-primary" onclick="fulfillOrder(${order.id})">Fulfill</button>
            </div>
            <ul style="margin-top:1rem; margin-left:1.5rem; font-size:0.9rem;">
                ${itemsHtml}
            </ul>
        `;
        container.appendChild(div);
    });
    
    fetchPastOrders();
}

async function fetchPastOrders() {
    const res = await fetch('/api/orders/past');
    if(res.status === 401) return;
    const orders = await res.json();
    
    const container = document.getElementById('past-orders-container');
    container.innerHTML = '';
    
    if(orders.length === 0) {
        container.innerHTML = '<p class="text-muted" style="padding:1rem;">No past orders.</p>';
        return;
    }

    orders.forEach(order => {
        const div = document.createElement('div');
        div.className = 'neu-well';
        div.style.marginBottom = '1rem';
        div.style.background = 'transparent';
        div.style.boxShadow = 'none';
        div.style.border = '1px solid rgba(0,0,0,0.05)';
        
        let itemsHtml = order.items.map(i => `<li>${i.quantity}x ${i.medicine_name}</li>`).join('');
        
        div.innerHTML = `
            <div>
                <strong>Order #${order.id}</strong> - ${order.customer_name}<br>
                <span style="font-size:0.8rem" class="text-muted">${order.timestamp} - Fulfilled</span>
            </div>
            <ul style="margin-top:0.5rem; margin-left:1.5rem; font-size:0.85rem; color: var(--text-muted);">
                ${itemsHtml}
            </ul>
        `;
        container.appendChild(div);
    });
}

async function fulfillOrder(orderId) {
    if(userRole !== 'Pharmacist') {
        alert("Only Pharmacists can fulfill orders (Regulatory Requirement).");
        return;
    }

    const res = await fetch(`/api/orders/fulfill/${orderId}`, { method: 'POST' });
    const data = await res.json();
    
    if(res.ok) {
        fetchPendingOrders();
        setTimeout(fetchInventory, 3000);
    } else {
        alert(data.message);
    }
}

// Analytics
let capChart, demChart;
async function loadAnalytics() {
    const res = await fetch('/api/analytics');
    const data = await res.json();

    if (capChart) capChart.destroy();
    if (demChart) demChart.destroy();

    const ctxCap = document.getElementById('capacityChart').getContext('2d');
    capChart = new Chart(ctxCap, {
        type: 'doughnut',
        data: {
            labels: ['Occupied', 'Empty'],
            datasets: [{
                data: [data.capacity.occupied, data.capacity.empty],
                backgroundColor: ['#6C63FF', '#E0E5EC'],
                borderWidth: 2,
                borderColor: '#E0E5EC'
            }]
        },
        options: { cutout: '70%', plugins: { legend: { position: 'bottom' } } }
    });

    const ctxDem = document.getElementById('demandChart').getContext('2d');
    const labels = data.top_demand.map(d => d.medicine_name.substring(0, 10));
    const vals = data.top_demand.map(d => d.demand_score);

    demChart = new Chart(ctxDem, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Retrievals',
                data: vals,
                backgroundColor: '#38B2AC',
                borderRadius: 4
            }]
        },
        options: {
            scales: { y: { beginAtZero: true } },
            plugins: { legend: { display: false } }
        }
    });
}

async function fetchSuggestions() {
    const strategy = document.getElementById('sort-strategy').value;
    const res = await fetch(`/api/suggest-sorting?strategy=${strategy}`);
    const data = await res.json();

    const box = document.getElementById('suggestions-box');
    const ul = document.getElementById('suggestions-list');
    ul.innerHTML = '';
    
    if(data.suggestions.length > 0) {
        data.suggestions.forEach(s => {
            const li = document.createElement('li');
            li.innerText = s;
            ul.appendChild(li);
        });
        box.style.display = 'block';
    } else {
        alert("Inventory is already optimally sorted.");
    }
}

async function executeSorting() {
    const res = await fetch('/api/execute-sorting', { method: 'POST' });
    const data = await res.json();
    
    if (res.ok) {
        document.getElementById('suggestions-box').style.display = 'none';
        alert(data.message);
        fetchInventory(); // refresh grid
    } else {
        alert(data.message || "Failed to execute sorting.");
    }
}

async function showAnalyticsDetail(type) {
    const section = document.getElementById('analytics-detail-section');
    const title = document.getElementById('analytics-detail-title');
    const content = document.getElementById('analytics-detail-content');
    
    section.style.display = 'block';
    content.innerHTML = '<p class="text-muted" style="padding: 1rem;">Loading...</p>';
    
    // We fetch the full inventory as it contains all current stock and their demand scores
    const res = await fetch('/api/inventory');
    const data = await res.json();
    
    let html = '';
    
    if (type === 'capacity') {
        title.innerText = "Detailed View: Current Stock";
        const stocked = data.filter(i => i.quantity > 0);
        
        if (stocked.length === 0) {
            html = '<p class="text-muted" style="padding: 1rem;">No items currently in stock.</p>';
        } else {
            stocked.forEach(item => {
                html += `
                <div class="neu-list-item" style="padding: 12px; margin-bottom: 8px;">
                    <div>
                        <strong>${item.medicine_name}</strong> <span class="text-muted" style="font-size: 0.85rem;">(${item.strength})</span>
                    </div>
                    <div style="text-align: right; font-size: 0.85rem;">
                        <span class="badge">Qty: ${item.quantity}</span><br>
                        <span class="text-muted">Slot: (${item.x}, ${item.y})</span>
                    </div>
                </div>`;
            });
        }
    } else if (type === 'demand') {
        title.innerText = "Detailed View: Demand Ranking";
        const sorted = [...data].sort((a,b) => b.demand_score - a.demand_score).filter(i => i.demand_score > 0);
        
        if (sorted.length === 0) {
            html = '<p class="text-muted" style="padding: 1rem;">No demand data available yet.</p>';
        } else {
            sorted.forEach((item, index) => {
                html += `
                <div class="neu-list-item" style="padding: 12px; margin-bottom: 8px;">
                    <div>
                        <strong>#${index+1} ${item.medicine_name}</strong> <span class="text-muted" style="font-size: 0.85rem;">(${item.strength})</span>
                    </div>
                    <div style="text-align: right; font-size: 0.85rem;">
                        <strong style="color: var(--accent);">${item.demand_score} Retrievals</strong><br>
                        <span class="text-muted">Currently at Slot (${item.x}, ${item.y})</span>
                    </div>
                </div>`;
            });
        }
    }
    
    content.innerHTML = html;
}
