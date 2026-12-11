# WasteNot - Food Rescue Coordination Agent

An AI-powered food rescue coordination system built on AWS AgentCore Runtime with Strands framework.

## 🎯 What is WasteNot?

WasteNot is an intelligent agent that coordinates food rescue operations in Riyadh, Saudi Arabia. It matches surplus food from donors with nearby recipients while respecting dietary constraints, dispatching drivers, and tracking impact metrics.

## ✅ Current Status

**Deployment**: ✅ COMPLETE
**Extensions**: ✅ COMPLETE (R1-R3, R5-R8)
**Testing**: ✅ VERIFIED
**Agent Status**: 🟢 OPERATIONAL
**Demo Status**: 🚀 READY

Deployed on December 11, 2026 to AWS Account 733711313483 (us-west-2)
Extended for GITEX 2026 Hackathon with safety gate, multi-tray orchestration, bilingual notifications, and full UI

## 🚀 Quick Start

**For Hackathon Demo:**
```bash
cd /Users/aryadesai/WasteNot
./start-demo.sh
```

Then open http://localhost:3000 and click "Reset Demo (Tray A-D)"

**For CLI Testing:**
```bash
cd AgentCoreProject

# Check status
agentcore status

# Test multi-tray safety check
agentcore invoke --runtime WasteNotAgent --payload '{
  "prompt": "I have 4 trays. Check safety and match recipients.",
  "actor_id": "DON-01"
}'
```

## 📋 Key Capabilities

- ✅ **Safety Gate**: KB-driven validation with token enforcement (R1)
- ✅ **Multi-Tray Orchestration**: 4 trays → 3 deliveries + 1 refusal in one run (R2)
- ✅ **Smart Matching**: Distance, need, dietary compatibility with hard constraints
- ✅ **Bilingual Notifications**: Arabic RTL + English with allergen disclosure (R3)
- ✅ **Food Safety**: Integrated KB with safe holding times and refusal rules
- ✅ **Driver Dispatch**: Multi-stop routes sorted by perishability
- ✅ **Impact Tracking**: Meals rescued, CO2/cost/water avoided (KB formulas)
- ✅ **Memory & Sessions**: Per-user preferences and conversation context
- ✅ **Reasoning Panel**: Live tool call feed with timestamps (R6)
- ✅ **Stage 2 Confirmation**: Allergen warnings before dispatch (R8)
- ✅ **Demo Reset**: One-click return to Tray A-D scenario (R7)

## 🛠️ Available Tools

1. **check_constraints** (NEW R1) - Validate food safety per KB holding times, return check tokens
2. **send_notification** (NEW R3) - Send bilingual notifications with allergen disclosure
3. **register_surplus** - List available surplus food from donors
4. **find_matches** - Find and rank nearby recipients (excludes dietary conflicts)
5. **dispatch_driver** (UPDATED R2) - Multi-stop routes with token enforcement
6. **confirm_delivery** - Confirm completed deliveries and update metrics
7. **get_impact** - Retrieve donor impact statistics

## 📊 Data Sources

### DynamoDB Tables
- **Recipients**: 3 organizations (shelter, elderly home, community fridge)
- **Donors**: Food establishments and organizations
- **Drivers**: Available delivery drivers

### Bedrock Knowledge Base
- Food safety guidelines (holding times, temperature zones)
- Dietary rules and impact formulas
- Allergen handling procedures

## 🏗️ Architecture

```
┌─────────────┐
│   User      │
└──────┬──────┘
       │
       v
┌─────────────────────┐
│  WasteNotAgent      │  ← Claude Sonnet 4.5
│  (Strands Runtime)  │  ← AgentCore Runtime
└──────┬──────────────┘
       │
       v
┌─────────────────────┐
│  MCP Gateway        │  ← OAuth2 (Cognito)
└──────┬──────────────┘
       │
       v
┌─────────────────────┐
│  Lambda Tools       │  ← 5 tools
└──────┬──────────────┘
       │
       v
┌─────────────────────────────────────┐
│  AWS Services                       │
│  • DynamoDB (recipients, donors)    │
│  • Bedrock KB (food safety docs)    │
│  • Location Service (geocoding)     │
│  • Memory (user preferences)        │
└─────────────────────────────────────┘
```

## 📁 Project Structure

```
WasteNot/
├── AgentCoreProject/           # Main agent project
│   ├── agentcore/              # Configuration
│   ├── app/WasteNotAgent/      # Agent runtime code
│   ├── lambda_functions/       # Tool implementations
│   └── tool_specs/             # Tool schemas
├── DEPLOYMENT_SUMMARY.md       # Detailed deployment info
├── QUICK_REFERENCE.md          # Command reference
└── README.md                   # This file
```

## 🔧 Development

### Local Development
```bash
cd AgentCoreProject
agentcore dev                    # Run with hot reload
agentcore dev --mode browser     # Open Agent Inspector
```

### Deploy Changes
```bash
agentcore deploy
```

### View Logs & Traces
```bash
agentcore logs runtime --name WasteNotAgent --since 30m
agentcore traces runtime list --name WasteNotAgent --since 30m
```

## 🧪 Example Interactions

### Query 1: Find Recipients
**Input**: "We have 40 portions of halal chicken biryani at Cedar Avenue, safe for 4 hours. Who should get it?"

**Agent Response**:
- Found Cedar Avenue Shelter (1.2 km away)
- Matches halal requirement ✓
- Can accept 25 portions
- Suggests widening search for remaining 15 portions

### Query 2: Full Workflow
**Input**: "List 40 portions of halal chicken biryani from DON-01, match recipients within 5 km, and dispatch a driver."

**Agent Actions**:
1. Finds eligible recipients within radius
2. Checks dietary compatibility
3. Calculates distances
4. Asks for confirmation before proceeding

### Query 3: Food Safety
**Input**: "What is the safe holding time for cooked rice?"

**Agent Response**: 
- Room temperature: 4 hours
- Refrigerated: 1 day
- Notes: Reheat thoroughly, risk of Bacillus cereus

## 🌟 Key Features

### Dietary Constraint Enforcement
Hard rule enforcement prevents matches that violate dietary requirements:
- Halal recipient → Only halal, vegetarian, or seafood
- Vegetarian → No meat, poultry, or fish
- Vegan → No animal products
- Low-salt → Lightly seasoned dishes only

### Proximity Matching
- Geocoding with Riyadh bias [24.7136, 46.6753]
- Haversine distance calculation
- Configurable search radius
- Sorted by distance and need

### Agentic Behavior
- Multi-step reasoning and planning
- Tool orchestration in logical sequence
- Confirmation before actions
- Context-aware recommendations

## 📈 Impact Metrics

The agent tracks:
- **Meals rescued**: Portions delivered
- **Cost avoided**: 3.0 currency units per meal
- **CO2 avoided**: 2.5 kg per meal
- **Water saved**: 1000 liters per meal (optional)

## 🔐 Security

- ✅ OAuth2 M2M authentication (Cognito)
- ✅ JWT-based Gateway authorization
- ✅ IAM role-based permissions
- ✅ No secrets in code or environment
- ✅ Credentials managed by AgentCore Identity

## 🗂️ Documentation

### For Hackathon Judges & Team
- **[DEMO_GUIDE.md](./DEMO_GUIDE.md)** - 90-second demo script with all 8 stages
- **[IMPLEMENTATION_COMPLETE.md](./IMPLEMENTATION_COMPLETE.md)** - Full technical implementation report
- **[EXTENSIONS_SPEC.md](./EXTENSIONS_SPEC.md)** - Requirements specification (approved)
- **[contracts/api.md](./contracts/api.md)** - Backend API contract (5 endpoints)

### For Development
- **[DEPLOYMENT_SUMMARY.md](./DEPLOYMENT_SUMMARY.md)** - Initial baseline deployment details
- **[QUICK_REFERENCE.md](./QUICK_REFERENCE.md)** - Essential commands and quick lookup
- **.kiro/steering/** - Product, tech, and safety requirements

### Key Links
- **UI**: http://localhost:3000 (after running ./start-demo.sh)
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs (FastAPI Swagger)

---

## 🎯 Hackathon Demo Points

### Customer Impact (30%)
- **Named persona**: Samir Haddad, 42, kitchen manager in Riyadh
- **Real problem**: Phone tag, waste guilt, needs speed
- **Measurable**: <2 min from surplus to dispatch, 0 unsafe deliveries, every portion counted
- **Baseline**: "Hours of calls" (illustrative assumption, labeled)

### Technical Execution (25%)
- **Runs end-to-end**: Capture → Impact in 60-90 seconds
- **Agentic depth**: 6 tool calls orchestrated (check → match → dispatch → notify → confirm → impact)
- **Safety enforcement**: dispatch_driver REJECTS without check_tokens (Lambda code, not prompt)

### Innovation (20%)
- **KB-driven safety gate**: Live retrieve from Bedrock KB with JSON fallback cache
- **Token validation**: Check tokens expire after 10 minutes, enforced in code
- **Multi-stop optimization**: Perishability priority (meat/dairy first)
- **Bilingual with RTL**: Arabic notifications with allergen disclosure

### Demo Quality (15%)
- **"Wow" moment**: Tray D auto-refused with KB rule in plain English
- **Honest labels**: "Workshop assumptions", "Machine-translated", "Cached demo data"

### Regional Relevance (10%)
- **Arabic UI**: RTL layout, يحتوي على: الكاجو (contains cashews)
- **Local context**: Riyadh coordinates, Cedar Avenue Shelter
- **Accessibility**: Mobile-first responsive design

---

## 📊 Demo Results

**Samir's Journey (Tonight's Surplus):**
- Tray A: 25 portions chicken biryani (halal, cashews) → ✅ Cedar Avenue Shelter
- Tray B: 15 portions veg rice (low-salt) → ✅ Elderly Home  
- Tray C: 10 portions lentil stew (vegetarian) → ✅ Community Fridge
- Tray D: 12 portions cream dessert (dairy, 3hrs old) → ❌ REFUSED (exceeded 2hr limit)

**Impact:**
- 50 meals rescued
- 125 kg CO₂ avoided (50 × 2.5 kg)*
- 150 cost units avoided (50 × 3.0)*
- 50,000 L water saved (50 × 1000 L)*
- 12 portions refused for safety

*Workshop assumptions from KB formulas

---

## 🗂️ Documentation (Hackathon Edition)

- **[DEMO_GUIDE.md](./DEMO_GUIDE.md)** - Step-by-step demo instructions (90 seconds)
- **[IMPLEMENTATION_COMPLETE.md](./IMPLEMENTATION_COMPLETE.md)** - Technical implementation report
- **[DEPLOYMENT_SUMMARY.md](./DEPLOYMENT_SUMMARY.md)** - Complete deployment details
- **[QUICK_REFERENCE.md](./QUICK_REFERENCE.md)** - Command reference

## 🎯 Next Steps

Ready to extend and differentiate your WasteNot agent:

1. **Add Custom Tools**: Implement specialized features (route optimization, SMS notifications)
2. **Enhance Matching**: Add ML-based recipient selection or time-window optimization
3. **Build Web UI**: Create a dashboard for donors and recipients
4. **Real-time Updates**: Implement live notifications via SNS/WebSockets
5. **Analytics Dashboard**: Visualize impact metrics and trends
6. **Scale Operations**: Add batch processing, caching, async operations

## 📞 Support & Resources

- **AgentCore Docs**: https://docs.aws.amazon.com/bedrock-agentcore/
- **Strands Framework**: https://github.com/awslabs/strands
- **Sample Agents**: https://github.com/awslabs/amazon-bedrock-agentcore-samples

## 🏆 Verification Results

✅ All tests passed:
- Runtime deployed successfully
- Memory configured and accessible
- Gateway connected to Lambda tools
- OAuth authentication working
- Tools responding correctly
- Dietary constraints enforced
- Distance calculations accurate
- Traces captured in CloudWatch

## 📊 System Info

- **Account**: 733711313483
- **Region**: us-west-2
- **Model**: Claude Sonnet 4.5 (us.anthropic.claude-sonnet-5-5)
- **Runtime**: Python 3.14
- **Build**: CodeZip (direct deploy)
- **AgentCore CLI**: 1.6.0

---

**Built with AWS AgentCore Runtime + Strands + Amazon Bedrock**

*Last Updated: December 11, 2026*
