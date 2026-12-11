# WasteNot Demo Guide - Hackathon Edition

## Quick Start (< 2 minutes to running demo)

### 1. Start Backend (if not running)
```bash
cd /Users/aryadesai/WasteNot/backend
python3 server.py
```

### 2. Start UI (if not running)
```bash
cd /Users/aryadesai/WasteNot/ui
python3 -m http.server 3000
```

### 3. Open Browser
Navigate to: **http://localhost:3000**

---

## Demo Flow (Samir's Journey)

### Stage 1: Capture Trays 📸
1. Click **"Reset Demo (Tray A-D)"** button
   - This generates new session ID
   - Loads 4 demo trays (A-D)
   - Expected time: 5 seconds

**What you see:**
- Tray A: 25 portions chicken biryani, halal, contains cashews, cooked 45 min ago
- Tray B: 15 portions veg rice, low-salt, cooked 40 min ago
- Tray C: 10 portions lentil stew, vegetarian, cooked 40 min ago
- Tray D: 12 portions cream dessert, dairy, **out 180 minutes (UNSAFE)**

### Stage 2: Confirm Allergens ⚠️
1. Review warnings:
   - ⚠️ Tray A contains cashews (tree nuts)
   - ⚠️ Tray D exceeded 2-hour safe holding time
   - ⚠️ "No added salt" claim needs confirmation

2. Click **"Confirm & Proceed"**

**Agent reasoning visible in right panel:**
- Safety check runs (check_constraints tool)
- Tray D refused with KB rule: "Dairy exceeded 2-hour window"

### Stage 3: Discover Recipients 🗺️
**Automatically shows:**
- REC-01 Cedar Avenue Shelter: 1.15 km, halal ✓
- REC-02 Elderly Home: 2.3 km, low-salt ✓
- REC-03 Community Fridge: 5.1 km, vegetarian ✓

### Stage 4: Plan & Safety 📋
**Agent plans:**
- Tray A → REC-01 (halal match, 75 min remaining safe window)
- Tray B → REC-02 (low-salt match, 200 min remaining)
- Tray C → REC-03 (vegetarian match, 200 min remaining)
- Tray D → **REFUSED** (plain English: "Dairy dessert exceeded 2-hour safe holding time")

**Check tokens issued:** 3 (one per valid match)

### Stage 5: Dispatch Driver 🚗
1. Click **"Dispatch Driver"**
   - Agent calls dispatch_driver with check_tokens
   - Route sorted by perishability: meat/dairy first

**Expected output:**
```
✓ Driver DRV-001 assigned
Route (most perishable first):
  Stop 1: REC-01 (Tray A biryani) - ETA 15 min
  Stop 2: REC-02 (Tray B rice) - ETA 30 min
  Stop 3: REC-03 (Tray C stew) - ETA 45 min
```

2. **Optional:** Click **"Simulate Driver Decline"**
   - Shows reassignment to DRV-002
   - Route recalculated with +5 min delay

### Stage 6: Notifications 📱
**Automatically displays sent notifications:**
- REC-01 (Arabic RTL): "مرحباً، توصيل طعام قادم في 15 دقيقة. 25 حصة دجاج برياني (يحتوي على: الكاجو)"
- REC-02 (English): "Food delivery arriving in 30 minutes: 15 portions vegetable rice (no added salt)"
- REC-03 (English): "Food delivery arriving in 45 minutes: 10 portions lentil stew (vegetarian)"

**Note:** "Machine-translated labels" shown for Arabic

### Stage 7: Arrival Confirmations ✅
1. Check boxes for each recipient as they confirm receipt:
   - ☑️ Cedar Avenue Shelter
   - ☑️ Elderly Home
   - ☑️ Community Fridge

**After all 3 checked → Stage 8 appears**

### Stage 8: Impact Dashboard 🌟
**Final results:**
- **50 meals rescued**
- **125 kg CO₂ avoided** (50 × 2.5 kg per meal)*
- **150 cost units avoided** (50 × 3.0 per meal)*
- **50,000 L water saved** (50 × 1000 L per meal)*
- **12 portions refused for safety**
- Refusal reason: "Dairy dessert exceeded safe holding time"

**\* Workshop assumptions from KB formulas** (labeled in UI)

---

## Right Panel: AI Reasoning (R6)

**Live feed shows:**
- Every tool call with timestamp
- Input summary (< 50 chars)
- Result summary (< 100 chars)
- Duration in milliseconds

**Example entries:**
```
21:42:15 - check_constraints
  Validating 4 trays, travel times calculated
  Result: 3 valid with tokens, 1 refused (dairy)
  342ms

21:42:18 - dispatch_driver
  Assigning driver for 3-stop route
  Result: DRV-001 assigned, ETA 15/30/45 mins
  198ms
```

---

## Key Demo Points for Judges

### Customer Impact (30%)
- **Named persona:** Samir Haddad, 42, kitchen manager
- **Real problem:** Phone tag, waste guilt, needs speed
- **Measurable claim:** <2 min from surplus to dispatch, 0 unsafe deliveries, every portion counted
- **Baseline:** "Hours of calls" (illustrative assumption - labeled)

### Technical Execution (25%)
- **Runs end-to-end:** Capture → Impact in <2 minutes
- **Agentic depth:** 5-6 tool calls orchestrated (check_constraints → find_matches → dispatch_driver → send_notification → confirm_delivery → get_impact)
- **Safety enforcement:** dispatch_driver REJECTS without check_tokens (Lambda code)

### Innovation (20%)
- **KB-driven safety gate:** Live retrieve from Bedrock Knowledge Base with JSON fallback cache
- **Token validation:** Check tokens expire after 10 minutes
- **Multi-stop route optimization:** Perishability priority (meat/dairy first)
- **Bilingual notifications:** Arabic RTL + English with allergen disclosure

### Demo Quality (15%)
- **"Wow" moment:** Tray D auto-refused with KB rule in plain English
- **Honest labels:**
  - "Workshop assumptions" on impact metrics
  - "Machine-translated" on Arabic
  - "Cached demo data" on photo classification
  - "Illustrative assumption" on baseline

### Regional Relevance (10%)
- **Arabic UI:** RTL layout, Arabic notifications
- **Allergen disclosure:** "يحتوي على: الكاجو" (contains cashews)
- **Local process:** Riyadh coordinates, Cedar Avenue Shelter
- **Accessibility:** Mobile-first responsive design

---

## Troubleshooting

### Backend not responding
```bash
# Check if running
ps aux | grep "server.py"

# Check logs
tail -f /Users/aryadesai/WasteNot/backend/backend.log

# Restart
cd /Users/aryadesai/WasteNot/backend
python3 server.py
```

### UI not loading
```bash
# Check if running
ps aux | grep "http.server"

# Restart
cd /Users/aryadesai/WasteNot/ui
python3 -m http.server 3000
```

### Agent not calling tools
```bash
# Test agent directly
cd /Users/aryadesai/WasteNot/AgentCoreProject
agentcore invoke --runtime WasteNotAgent --payload '{"prompt":"Test safety check","actor_id":"DON-01"}'
```

### CORS errors
- Backend already has CORS enabled for localhost:3000
- If using different port, update `allow_origins` in backend/server.py

---

## API Endpoints (for testing)

### Reset Demo
```bash
curl -X POST http://localhost:8000/api/reset \
  -H "Content-Type: application/json" \
  -d '{"scenario":"demo"}'
```

### Chat with Agent
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id":"demo-123",
    "prompt":"Check safety for 4 trays"
  }'
```

### Get State
```bash
curl "http://localhost:8000/api/state?session_id=demo-123"
```

### Get Events
```bash
curl "http://localhost:8000/api/events?session_id=demo-123&limit=10"
```

---

## Files Changed/Added

### Lambda Tools (R1-R3)
- ✅ `lambda_functions/wastenot/handler.py` - Added check_constraints, send_notification, updated dispatch_driver
- ✅ `tool_specs/wastenot.json` - Added 2 new tool schemas
- ✅ `app/WasteNotAgent/main.py` - Updated system prompt for multi-tray workflow

### Backend (R6)
- ✅ `backend/server.py` - FastAPI proxy with 5 endpoints
- ✅ `backend/requirements.txt` - Dependencies

### UI (R5)
- ✅ `ui/index.html` - 8-stage journey, Arabic/RTL, reasoning panel
- ✅ `ui/app.js` - API integration, state management, countdown timers

### Documentation
- ✅ `contracts/api.md` - Full API contract
- ✅ `.kiro/steering/*.md` - Product, tech, safety requirements
- ✅ `DEMO_GUIDE.md` - This file

### Storage
- `/tmp/wastenot-storage/events.json` - Events log (file-based, DynamoDB creation blocked)
- `/tmp/wastenot-storage/state.json` - Session state

---

## Success Metrics

### Time Budget (3 hours)
- ✅ R1 Safety Gate: 45 min
- ✅ R2 Multi-Tray: 30 min
- ✅ R3 Notify: 20 min
- ✅ R6 Reasoning: 15 min
- ✅ R5 UI: 60 min
- ⏭️ R4 Photo: Skipped (cached fallback works)

**Total: ~170 min (2h50m) + testing**

### Acceptance Criteria
- ✅ 50 portions placed, 12 refused
- ✅ Tray D refused with KB rule in plain English
- ✅ dispatch_driver rejects without check_tokens (Lambda enforcement)
- ✅ Arabic notifications with allergen disclosure
- ✅ Route sorted by perishability
- ✅ Countdown timers show remaining safe window
- ✅ Impact numbers match KB formulas
- ✅ <2 minute end-to-end flow

---

## Next Steps (Post-Hackathon)

1. **DynamoDB Integration:** Replace file storage with wastenot-events table (requires IAM policy update)
2. **Photo Classification:** Implement Bedrock vision for real photo upload
3. **Native Arabic Review:** Have native speaker review notification templates
4. **Driver API:** Real-time driver tracking and status updates
5. **SMS/Email:** Real notification delivery (currently mocked)
6. **Analytics:** Track metrics over time, generate reports
7. **Multi-donor:** Handle concurrent donors and sessions
8. **Route Optimization:** Use Amazon Location Routes API for actual travel times

---

**Demo ready! Open http://localhost:3000 and follow Samir's journey.**

**Estimated demo time: 90 seconds from reset to impact**
