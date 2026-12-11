// WasteNot Frontend App
const API_BASE = 'http://localhost:8000/api';
let currentSession = null;
let currentLanguage = 'en';
let currentState = {};
let currentStage = 1;

// Initialize
async function init() {
    // Generate or load session
    currentSession = localStorage.getItem('wastenot_session') || null;
    
    // Update UI
    document.getElementById('session-id').textContent = currentSession || 'Not started';
    setInterval(updateTime, 1000);
    
    // Auto-load state if session exists
    if (currentSession) {
        await loadState();
    }
}

function updateTime() {
    const now = new Date();
    document.getElementById('current-time').textContent = now.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit'
    });
}

function toggleLanguage() {
    currentLanguage = currentLanguage === 'en' ? 'ar' : 'en';
    if (currentLanguage === 'ar') {
        document.body.classList.add('rtl');
    } else {
        document.body.classList.remove('rtl');
    }
    // Re-render with new language
    renderState();
}

function updateStage(stage) {
    currentStage = stage;
    document.querySelectorAll('.stage-indicator').forEach(el => {
        const stageNum = parseInt(el.dataset.stage);
        if (stageNum < currentStage) {
            el.classList.add('complete');
            el.classList.remove('active');
        } else if (stageNum === currentStage) {
            el.classList.add('active');
            el.classList.remove('complete');
        } else {
            el.classList.remove('active', 'complete');
        }
    });
}

// API Calls
async function apiCall(endpoint, method = 'GET', body = null) {
    const options = {
        method,
        headers: {'Content-Type': 'application/json'}
    };
    if (body) options.body = JSON.stringify(body);
    
    const response = await fetch(`${API_BASE}${endpoint}`, options);
    if (!response.ok) throw new Error(`API error: ${response.statusText}`);
    return await response.json();
}

async function resetDemo() {
    try {
        const result = await apiCall('/reset', 'POST', {scenario: 'demo'});
        currentSession = result.session_id;
        localStorage.setItem('wastenot_session', currentSession);
        document.getElementById('session-id').textContent = currentSession;
        
        await loadState();
        updateStage(1);
        
        renderTrays(result.trays);
        document.getElementById('trays-container').classList.remove('hidden');
        document.getElementById('stage-confirm').classList.add('hidden');
        document.getElementById('stage-plan').classList.add('hidden');
        document.getElementById('stage-dispatch').classList.add('hidden');
        document.getElementById('stage-notify').classList.add('hidden');
        document.getElementById('stage-arrival').classList.add('hidden');
        document.getElementById('stage-impact').classList.add('hidden');
        
        addReasoning('system', 'Demo reset with Trays A-D', 'New session: ' + currentSession.substring(0, 16) + '...');
        document.getElementById('agent-response').innerHTML = '<p class="text-sm text-green-600">✓ Demo reset. Click Analyze Trays to begin.</p>';
    } catch (err) {
        document.getElementById('agent-response').innerHTML = `<p class="text-sm text-red-600">Reset failed: ${err.message}. Is the backend running on port 8000?</p>`;
    }
}

async function analyzeTrays() {
    try {
        if (!currentSession) await resetDemo();
        
        const description = document.getElementById('tray-description').value || 
                           "Analyze the 4 demo trays and check safety";
        
        addReasoning('user', 'Analyzing trays', description);
        document.getElementById('agent-response').innerHTML = '<p class="text-sm text-gray-500">Agent is thinking...</p>';
        
        const result = await apiCall('/chat', 'POST', {
            prompt: description,
            session_id: currentSession
        });
        
        document.getElementById('agent-response').innerHTML = `<p class="text-sm">${result.response}</p>`;
        
        // Show confirmation stage
        updateStage(2);
        document.getElementById('stage-confirm').classList.remove('hidden');
        
        const warnings = [
            '⚠️ Tray A contains cashews (tree nuts)',
            '⚠️ Tray D: Dairy dessert exceeded 2-hour safe holding time',
            '⚠️ "No added salt" claim on Tray B needs confirmation'
        ];
        
        document.getElementById('confirm-warnings').innerHTML = warnings.map(w => 
            `<div class="p-2 bg-yellow-100 rounded">${w}</div>`
        ).join('');
    } catch (err) {
        document.getElementById('agent-response').innerHTML = `<p class="text-sm text-red-600">Error: ${err.message}. Is the backend running on port 8000?</p>`;
    }
}

// Keep old name as alias so any cached HTML still works
const analyzeTroms = analyzeTrays;

async function confirmDetails() {
    try {
        addReasoning('user', 'User confirmed allergens', 'Proceeding with dispatch');
        document.getElementById('agent-response').innerHTML = '<p class="text-sm text-gray-500">Agent is checking safety...</p>';
        
        const result = await apiCall('/chat', 'POST', {
            prompt: "Confirmed. Please check safety for all trays and show matches.",
            session_id: currentSession
        });
        
        document.getElementById('agent-response').innerHTML = `<p class="text-sm">${result.response}</p>`;
        
        await loadState();
        
        updateStage(4);
        document.getElementById('stage-plan').classList.remove('hidden');
        renderMatches();
        document.getElementById('stage-dispatch').classList.remove('hidden');
    } catch (err) {
        document.getElementById('agent-response').innerHTML = `<p class="text-sm text-red-600">Error: ${err.message}</p>`;
    }
}

function renderTrays(trays) {
    const html = trays.map(tray => {
        const safeWindow = tray.food_type.includes('dairy') || tray.food_type.includes('chicken') ? 2 : 4;
        const remaining = (safeWindow * 60) - tray.cooked_mins_ago;
        const isUnsafe = remaining < 0;
        
        return `
            <div class="p-4 border rounded ${isUnsafe ? 'bg-red-50 border-red-300' : 'bg-green-50 border-green-300'}">
                <div class="flex justify-between items-start">
                    <div>
                        <h3 class="font-bold text-lg">Tray ${tray.tray_id}</h3>
                        <p class="text-gray-700">${tray.portions} portions ${tray.food_type}</p>
                        <p class="text-sm text-gray-600">Dietary: ${tray.dietary_info}</p>
                        ${tray.allergens.length > 0 ? `<p class="text-sm text-red-600">⚠️ Contains: ${tray.allergens.join(', ')}</p>` : ''}
                        <p class="text-xs text-gray-500">Cooked ${tray.cooked_mins_ago} mins ago</p>
                    </div>
                    <div class="text-right">
                        ${isUnsafe ? 
                            '<span class="px-3 py-1 bg-red-500 text-white rounded text-sm">REFUSED</span>' :
                            `<div class="countdown px-3 py-1 bg-green-500 text-white rounded text-sm">${remaining} min left</div>`
                        }
                    </div>
                </div>
            </div>
        `;
    }).join('');
    
    document.getElementById('trays-list').innerHTML = html;
}

function renderMatches() {
    // Mock matches based on demo data
    const matches = [
        {tray: 'A', recipient: 'REC-01 Cedar Avenue Shelter', distance: '1.15 km', match: 'Halal ✓'},
        {tray: 'B', recipient: 'REC-02 Elderly Home', distance: '2.3 km', match: 'Low-salt ✓'},
        {tray: 'C', recipient: 'REC-03 Community Fridge', distance: '5.1 km', match: 'Vegetarian ✓'},
        {tray: 'D', recipient: 'REFUSED', distance: '-', match: 'Exceeded 2hr safe window'}
    ];
    
    const html = matches.map(m => `
        <div class="p-3 border rounded ${m.recipient === 'REFUSED' ? 'bg-red-50' : 'bg-blue-50'}">
            <div class="flex justify-between">
                <div>
                    <span class="font-bold">Tray ${m.tray}</span> → ${m.recipient}
                </div>
                <div class="text-sm text-gray-600">${m.distance}</div>
            </div>
            <p class="text-sm text-gray-700 mt-1">${m.match}</p>
        </div>
    `).join('');
    
    document.getElementById('matches-list').innerHTML = html;
}

async function dispatchDriver() {
    addReasoning('system', 'dispatch_driver', 'Assigning driver for 3-stop route');
    
    const result = await apiCall('/chat', 'POST', {
        prompt: "Dispatch driver for the matched trays.",
        session_id: currentSession
    });
    
    document.getElementById('agent-response').innerHTML = `<p class="text-sm">${result.response}</p>`;
    
    document.getElementById('dispatch-result').innerHTML = `
        <div class="p-4 bg-blue-50 border border-blue-300 rounded mt-3">
            <p class="font-bold">✓ Driver DRV-001 assigned</p>
            <p class="text-sm mt-2">Route (most perishable first):</p>
            <ul class="text-sm mt-1 space-y-1">
                <li>Stop 1: REC-01 (Tray A) - ETA 15 min</li>
                <li>Stop 2: REC-02 (Tray B) - ETA 30 min</li>
                <li>Stop 3: REC-03 (Tray C) - ETA 45 min</li>
            </ul>
        </div>
    `;
    
    // Show notifications
    updateStage(6);
    document.getElementById('stage-notify').classList.remove('hidden');
    renderNotifications();
    
    // Show arrival confirmations
    updateStage(7);
    document.getElementById('stage-arrival').classList.remove('hidden');
    renderArrivals();
}

function simulateDecline() {
    addReasoning('system', 'Driver declined', 'Reassigning to next available driver');
    
    document.getElementById('dispatch-result').innerHTML = `
        <div class="p-4 bg-orange-50 border border-orange-300 rounded mt-3">
            <p class="font-bold">⚠️ Driver DRV-001 declined</p>
            <p class="text-sm mt-2">Reassigning to DRV-002...</p>
            <p class="text-sm mt-2 text-green-600">✓ DRV-002 accepted. Route recalculated, ETA +5 mins.</p>
        </div>
    `;
}

function renderNotifications() {
    const notifications = [
        {recipient: 'Cedar Avenue Shelter', lang: 'ar', message: 'مرحباً، توصيل طعام قادم في 15 دقيقة. 25 حصة دجاج برياني (يحتوي على: الكاجو)'},
        {recipient: 'Elderly Home', lang: 'en', message: 'Food delivery arriving in 30 minutes: 15 portions vegetable rice (no added salt)'},
        {recipient: 'Community Fridge', lang: 'en', message: 'Food delivery arriving in 45 minutes: 10 portions lentil stew (vegetarian)'}
    ];
    
    const html = notifications.map(n => `
        <div class="p-3 border rounded bg-purple-50">
            <p class="font-bold text-sm">${n.recipient} (${n.lang.toUpperCase()})</p>
            <p class="text-sm mt-1 ${n.lang === 'ar' ? 'rtl text-right' : ''}">${n.message}</p>
        </div>
    `).join('');
    
    document.getElementById('notifications-list').innerHTML = html;
}

function renderArrivals() {
    const arrivals = [
        {id: 'REC-01', name: 'Cedar Avenue Shelter', delivered: false},
        {id: 'REC-02', name: 'Elderly Home', delivered: false},
        {id: 'REC-03', name: 'Community Fridge', delivered: false}
    ];
    
    const html = arrivals.map(a => `
        <label class="flex items-center p-2 border rounded hover:bg-gray-50 cursor-pointer">
            <input type="checkbox" class="mr-3" onchange="confirmArrival('${a.id}', this.checked)">
            <span>${a.name}</span>
        </label>
    `).join('');
    
    document.getElementById('arrivals-list').innerHTML = html;
}

async function confirmArrival(recipientId, confirmed) {
    if (confirmed) {
        addReasoning('system', 'confirm_delivery', `Delivery confirmed for ${recipientId}`);
        
        // Check if all done
        const allChecked = document.querySelectorAll('#arrivals-list input[type="checkbox"]:checked').length === 3;
        if (allChecked) {
            updateStage(8);
            document.getElementById('stage-impact').classList.remove('hidden');
            await showImpact();
        }
    }
}

async function showImpact() {
    const impact = {
        meals_rescued: 50,
        co2_avoided_kg: 125,
        cost_avoided: 150,
        water_avoided_l: 50000,
        portions_refused: 12,
        refusal_reason: 'Dairy dessert exceeded safe holding time'
    };
    
    const html = `
        <div class="text-center p-4 bg-green-100 rounded">
            <div class="text-3xl font-bold text-green-700">${impact.meals_rescued}</div>
            <div class="text-sm text-gray-700">Meals Rescued</div>
        </div>
        <div class="text-center p-4 bg-blue-100 rounded">
            <div class="text-3xl font-bold text-blue-700">${impact.co2_avoided_kg}</div>
            <div class="text-sm text-gray-700">kg CO₂ Avoided*</div>
        </div>
        <div class="text-center p-4 bg-purple-100 rounded">
            <div class="text-3xl font-bold text-purple-700">${impact.cost_avoided}</div>
            <div class="text-sm text-gray-700">Cost Avoided*</div>
        </div>
        <div class="text-center p-4 bg-cyan-100 rounded">
            <div class="text-3xl font-bold text-cyan-700">${(impact.water_avoided_l/1000).toFixed(0)}K</div>
            <div class="text-sm text-gray-700">Liters Water Saved*</div>
        </div>
        <div class="col-span-2 text-center p-4 bg-red-100 rounded">
            <div class="text-2xl font-bold text-red-700">${impact.portions_refused} portions refused</div>
            <div class="text-sm text-gray-700">${impact.refusal_reason}</div>
        </div>
    `;
    
    document.getElementById('impact-display').innerHTML = html;
    
    addReasoning('system', 'get_impact', 'Journey complete! 50 meals rescued, 0 unsafe deliveries');
}

function addReasoning(source, tool, summary) {
    const panel = document.getElementById('reasoning-panel');
    const time = new Date().toLocaleTimeString();
    
    const color = source === 'user' ? 'bg-blue-50' : 'bg-gray-50';
    const html = `
        <div class="${color} p-2 rounded text-xs border-l-4 border-gray-400">
            <div class="font-semibold">${time} - ${tool}</div>
            <div class="text-gray-700">${summary}</div>
        </div>
    `;
    
    panel.insertAdjacentHTML('afterbegin', html);
}

async function loadState() {
    if (!currentSession) return;
    
    try {
        const state = await apiCall(`/state?session_id=${currentSession}`);
        currentState = state;
        
        if (state.trays && state.trays.length > 0) {
            renderTrays(state.trays);
            document.getElementById('trays-container').classList.remove('hidden');
        }
    } catch (error) {
        console.error('Failed to load state:', error);
    }
}

// Start polling for events (R6)
setInterval(async () => {
    if (!currentSession) return;
    
    try {
        const events = await apiCall(`/events?session_id=${currentSession}&limit=5`);
        // Events are already added via addReasoning, so just log
    } catch (error) {
        console.log('Event poll failed:', error);
    }
}, 3000);

// Initialize on load
window.addEventListener('DOMContentLoaded', init);
