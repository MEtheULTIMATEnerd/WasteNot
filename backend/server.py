#!/usr/bin/env python3
"""
WasteNot Backend Proxy
Handles chat, events, state, reset, and photo classification
"""
import json
import subprocess
import time
import uuid
import base64
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import boto3

app = FastAPI(title="WasteNot Backend")

# CORS for localhost:3000 React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# AWS clients
bedrock_runtime = boto3.client("bedrock-runtime", region_name="us-west-2")
ddb = boto3.resource("dynamodb", region_name="us-west-2")

# In-memory storage (Lambda cannot share files with backend)
EVENT_STORE = {}  # {session_id: [events]}
STATE_STORE = {}  # {session_id: state}

AGENTCORE_PROJECT = Path("/Users/aryadesai/WasteNot/AgentCoreProject")

# Demo trays (cached classification)
DEMO_TRAYS = [
    {
        "tray_id": "A",
        "food_type": "chicken biryani",
        "portions": 25,
        "dietary_info": "halal",
        "allergens": ["cashews"],
        "cooked_mins_ago": 45,
        "classification": "cached_demo_data"
    },
    {
        "tray_id": "B",
        "food_type": "steamed vegetable rice",
        "portions": 15,
        "dietary_info": "low-salt",
        "allergens": [],
        "cooked_mins_ago": 40,
        "classification": "cached_demo_data"
    },
    {
        "tray_id": "C",
        "food_type": "lentil and vegetable stew",
        "portions": 10,
        "dietary_info": "vegetarian",
        "allergens": [],
        "cooked_mins_ago": 40,
        "classification": "cached_demo_data"
    },
    {
        "tray_id": "D",
        "food_type": "cream-based dessert",
        "portions": 12,
        "dietary_info": "dairy",
        "allergens": ["milk"],
        "cooked_mins_ago": 180,
        "classification": "cached_demo_data"
    }
]


# Pydantic models
class ChatRequest(BaseModel):
    prompt: str
    session_id: str
    image_base64: str = None


class ClassifyRequest(BaseModel):
    image_base64: str = None
    use_cache: bool = True


class ResetRequest(BaseModel):
    scenario: str = "demo"


# Storage helpers (in-memory per session)
def load_events(session_id: str = None) -> List[Dict]:
    if session_id:
        return EVENT_STORE.get(session_id, [])
    # Return all events
    all_events = []
    for events in EVENT_STORE.values():
        all_events.extend(events)
    return all_events


def save_event(session_id: str, event: Dict):
    if session_id not in EVENT_STORE:
        EVENT_STORE[session_id] = []
    EVENT_STORE[session_id].append(event)


def load_state(session_id: str) -> Dict:
    return STATE_STORE.get(session_id, {})


def save_state(session_id: str, state: Dict):
    STATE_STORE[session_id] = state


def invoke_agent(prompt: str, session_id: str, actor_id: str = "DON-01") -> Dict:
    """Invoke AgentCore runtime and capture response with tool calls"""
    payload = json.dumps({"prompt": prompt, "actor_id": actor_id, "session_id": session_id})
    
    cmd = [
        "agentcore", "invoke",
        "--runtime", "WasteNotAgent",
        "--payload", payload
    ]
    
    start_time = time.time()
    try:
        result = subprocess.run(
            cmd,
            cwd=str(AGENTCORE_PROJECT),
            capture_output=True,
            text=True,
            timeout=120
        )
        duration_ms = int((time.time() - start_time) * 1000)
        
        if result.returncode != 0:
            raise Exception(f"Agent invoke failed: {result.stderr}")
        
        # Parse output - last JSON object before status info
        lines = result.stdout.strip().split("\n")
        for line in reversed(lines):
            if line.startswith("{") and "response" in line:
                try:
                    response_data = json.loads(line.split("status=")[0])
                    return {
                        "response": response_data.get("response", ""),
                        "tool_calls": response_data.get("tool_calls", []),
                        "duration_ms": duration_ms,
                        "status": "complete"
                    }
                except json.JSONDecodeError:
                    continue
        
        # Fallback: treat whole output as response
        return {
            "response": result.stdout.strip(),
            "tool_calls": [],
            "duration_ms": duration_ms,
            "status": "complete"
        }
    except subprocess.TimeoutExpired:
        return {"error": "Agent timeout", "status": "timeout", "tool_calls": []}
    except Exception as e:
        return {"error": str(e), "status": "error", "tool_calls": []}


# API Endpoints

@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Send prompt to agent, capture tool calls"""
    
    # If image provided, classify first
    prompt = req.prompt
    if req.image_base64:
        classify_result = await classify_photo(ClassifyRequest(
            image_base64=req.image_base64,
            use_cache=True
        ))
        trays_text = "\n".join([
            f"Tray {t['tray_id']}: {t['portions']} portions {t['food_type']}, "
            f"dietary: {t['dietary_info']}, allergens: {','.join(t['allergens']) if t['allergens'] else 'none'}, "
            f"cooked {t['cooked_mins_ago']} minutes ago"
            for t in classify_result["trays"]
        ])
        prompt = f"I have these trays:\n{trays_text}\n\n{prompt}"
    
    # Invoke agent
    start_ts = time.time()
    agent_result = invoke_agent(prompt, req.session_id)
    duration_ms = int((time.time() - start_ts) * 1000)
    
    # Extract real tool calls from agent response
    tool_calls_data = agent_result.get("tool_calls", [])
    
    # Log each tool call as separate event
    for tc in tool_calls_data:
        event = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "type": "tool_call",
            "tool": tc.get("tool", "unknown"),
            "session_id": req.session_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "input_summary": tc.get("input", "")[:80],
            "result_summary": tc.get("result_summary", "")[:100],
            "status": tc.get("status", "completed"),
            "duration_ms": duration_ms // max(len(tool_calls_data), 1)
        }
        save_event(req.session_id, event)
    
    # Log chat event
    chat_event = {
        "event_id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "chat",
        "session_id": req.session_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "prompt": prompt[:100],
        "response": str(agent_result.get("response", ""))[:200],
        "duration_ms": duration_ms,
        "tool_count": len(tool_calls_data)
    }
    save_event(req.session_id, chat_event)
    
    return {
        "response": agent_result.get("response", ""),
        "session_id": req.session_id,
        "tool_calls": tool_calls_data,
        "status": "complete"
    }


@app.get("/api/events")
async def get_events(session_id: str, limit: int = 50, since: str = None):
    """Retrieve reasoning events for session"""
    events = load_events(session_id)
    
    if since:
        since_dt = datetime.fromisoformat(since.replace("Z", ""))
        events = [e for e in events if datetime.fromisoformat(e["timestamp"].replace("Z", "")) > since_dt]
    
    events = events[-limit:]  # Last N events
    
    return {
        "events": events,
        "total": len(events)
    }


@app.get("/api/state")
async def get_state(session_id: str):
    """Get current session state"""
    state = load_state(session_id)
    
    if not state:
        # Initialize with demo trays
        state = {
            "session_id": session_id,
            "trays": DEMO_TRAYS.copy(),
            "matches": [],
            "dispatch": {},
            "notifications": [],
            "deliveries": [],
            "impact": {
                "meals_rescued": 0,
                "co2_avoided_kg": 0,
                "cost_avoided": 0,
                "water_avoided_l": 0,
                "portions_refused": 0,
                "refusal_reasons": []
            }
        }
        save_state(session_id, state)
    
    return state


@app.post("/api/reset")
async def reset_demo(req: ResetRequest):
    """Reset to demo scenario with new session ID"""
    new_session_id = f"demo-{uuid.uuid4().hex[:8]}"
    
    # Clear old events (optional - keep for now)
    # Initialize new state
    state = {
        "session_id": new_session_id,
        "trays": DEMO_TRAYS.copy(),
        "matches": [],
        "dispatch": {},
        "notifications": [],
        "deliveries": [],
        "impact": {
            "meals_rescued": 0,
            "co2_avoided_kg": 0,
            "cost_avoided": 0,
            "water_avoided_l": 0,
            "portions_refused": 0,
            "refusal_reasons": []
        }
    }
    save_state(new_session_id, state)
    
    return {
        "session_id": new_session_id,
        "trays": DEMO_TRAYS,
        "message": "Demo reset. New session ID generated."
    }


@app.post("/api/classify")
async def classify_photo(req: ClassifyRequest):
    """Classify photo or return cached demo data"""
    
    if req.use_cache or not req.image_base64:
        return {
            "classification": "cached",
            "trays": DEMO_TRAYS,
            "message": "Using cached demo classification (Trays A-D). Machine-translated labels."
        }
    
    # TODO: Implement Bedrock vision call for real photo
    try:
        # Claude 3 Sonnet with vision
        response = bedrock_runtime.invoke_model(
            modelId="anthropic.claude-3-sonnet-20240229-v1:0",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": req.image_base64
                            }
                        },
                        {
                            "type": "text",
                            "text": "Identify food trays. For each tray return: tray label, food type, estimated portions, visible ingredients, potential allergens, dietary classification (halal/vegetarian/dairy/etc). Return as JSON array."
                        }
                    ]
                }],
                "max_tokens": 1000
            })
        )
        
        response_body = json.loads(response["body"].read())
        # Parse vision response
        # Simplified: return cached for now
        return {
            "classification": "live",
            "trays": DEMO_TRAYS,
            "message": "Photo classified (using demo data for hackathon)"
        }
    except Exception as e:
        return {
            "classification": "cached",
            "trays": DEMO_TRAYS,
            "message": f"Vision failed, using cache: {str(e)}"
        }


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "wastenot-backend"}


if __name__ == "__main__":
    import uvicorn
    print("Starting WasteNot Backend on http://localhost:8000")
    print("API docs: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
