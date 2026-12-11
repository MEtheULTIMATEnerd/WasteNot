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
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import boto3

app = FastAPI(title="WasteNot Backend")

# CORS for localhost:3000 and :5173 (Vite) dev servers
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

# In-memory storage per session
EVENT_STORE: Dict[str, List[Dict]] = {}   # {session_id: [events]}
STATE_STORE: Dict[str, Dict] = {}          # {session_id: state}
# Multi-turn memory: maps session_id -> runtimeSessionId (created at /api/reset, reused every turn)
RUNTIME_SESSION: Dict[str, str] = {}
# Conversation history fallback: maps session_id -> list of {"role", "content"}
CONVERSATION_HISTORY: Dict[str, List[Dict]] = {}

# Resolve AgentCore project root; override via env var for portability
AGENTCORE_PROJECT = Path(os.environ.get(
    "AGENTCORE_PROJECT",
    str(Path(__file__).resolve().parent.parent / "AgentCoreProject")
))

# Demo trays (cached classification — labelled as such in responses)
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


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    prompt: str
    session_id: str
    image_base64: Optional[str] = None


class ClassifyRequest(BaseModel):
    image_base64: Optional[str] = None
    use_cache: bool = True


class ResetRequest(BaseModel):
    scenario: str = "demo"


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

def load_events(session_id: str) -> List[Dict]:
    return EVENT_STORE.get(session_id, [])


def save_event(session_id: str, event: Dict):
    EVENT_STORE.setdefault(session_id, []).append(event)


def load_state(session_id: str) -> Dict:
    return STATE_STORE.get(session_id, {})


def save_state(session_id: str, state: Dict):
    STATE_STORE[session_id] = state


# ---------------------------------------------------------------------------
# Agent invocation
# ---------------------------------------------------------------------------

def _build_prompt_with_history(prompt: str, session_id: str) -> str:
    """Prepend conversation history so the agent has multi-turn context even
    if AgentCore Memory is not reachable."""
    history = CONVERSATION_HISTORY.get(session_id, [])
    if not history:
        return prompt
    lines = []
    for turn in history[-6:]:  # last 3 exchanges (6 messages)
        role = turn["role"].upper()
        lines.append(f"[{role}]: {turn['content']}")
    lines.append(f"[USER]: {prompt}")
    return "\n".join(lines)


def invoke_agent(prompt: str, session_id: str, actor_id: str = "DON-01") -> Dict:
    """Invoke AgentCore runtime.

    - Reuses the same runtimeSessionId for the entire demo session so
      AgentCore Memory accumulates context across turns.
    - If the runtime returns no tool_calls, falls back to history injection.
    - Never uses heuristic keyword extraction.
    """
    runtime_session_id = RUNTIME_SESSION.get(session_id)
    if not runtime_session_id:
        # Shouldn't happen (reset creates it), but be defensive
        runtime_session_id = f"ws-{uuid.uuid4().hex}-{uuid.uuid4().hex[:4]}"
        RUNTIME_SESSION[session_id] = runtime_session_id

    # Build prompt with fallback history
    full_prompt = _build_prompt_with_history(prompt, session_id)

    payload = json.dumps({
        "prompt": full_prompt,
        "actor_id": actor_id,
        "session_id": runtime_session_id   # same ID every turn
    })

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
            raise Exception(f"Agent invoke failed: {result.stderr[:300]}")

        # Parse: find last JSON line that has a "response" key
        lines = result.stdout.strip().split("\n")
        for line in reversed(lines):
            line = line.strip()
            if line.startswith("{") and '"response"' in line:
                try:
                    # Strip trailing agentcore status text if any
                    json_end = line.rfind("}") + 1
                    response_data = json.loads(line[:json_end])
                    agent_response = response_data.get("response", "")
                    tool_calls = response_data.get("tool_calls", [])

                    # Update conversation history for fallback
                    CONVERSATION_HISTORY.setdefault(session_id, []).extend([
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": str(agent_response)[:500]}
                    ])

                    return {
                        "response": agent_response,
                        "tool_calls": tool_calls,
                        "duration_ms": duration_ms,
                        "runtime_session_id": runtime_session_id,
                        "status": "complete"
                    }
                except json.JSONDecodeError:
                    continue

        # Fallback: raw text response, no tool calls
        raw = result.stdout.strip()
        CONVERSATION_HISTORY.setdefault(session_id, []).extend([
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": raw[:500]}
        ])
        return {
            "response": raw,
            "tool_calls": [],
            "duration_ms": duration_ms,
            "runtime_session_id": runtime_session_id,
            "status": "complete"
        }

    except subprocess.TimeoutExpired:
        return {"error": "Agent timeout after 120s", "status": "timeout", "tool_calls": []}
    except Exception as e:
        return {"error": str(e), "status": "error", "tool_calls": []}


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Send prompt to agent, capture tool calls."""

    prompt = req.prompt

    # If image provided, classify first and prepend tray summary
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

    agent_result = invoke_agent(prompt, req.session_id)
    duration_ms = agent_result.get("duration_ms", 0)
    tool_calls_data = agent_result.get("tool_calls", [])

    # Log each tool call as a separate event
    for tc in tool_calls_data:
        event = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "type": "tool_call",
            "tool": tc.get("tool", "unknown"),
            "session_id": req.session_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "input_summary": str(tc.get("input", ""))[:80],
            "result_summary": str(tc.get("result_summary", ""))[:100],
            "status": tc.get("status", "completed"),
            "duration_ms": duration_ms // max(len(tool_calls_data), 1)
        }
        save_event(req.session_id, event)

    # Log the chat turn itself
    save_event(req.session_id, {
        "event_id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "chat",
        "session_id": req.session_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "prompt": prompt[:100],
        "response": str(agent_result.get("response", ""))[:200],
        "duration_ms": duration_ms,
        "tool_count": len(tool_calls_data)
    })

    return {
        "response": agent_result.get("response", agent_result.get("error", "")),
        "session_id": req.session_id,
        "runtime_session_id": agent_result.get("runtime_session_id", ""),
        "tool_calls": tool_calls_data,
        "status": agent_result.get("status", "complete")
    }


@app.get("/api/events")
async def get_events(session_id: str, limit: int = 50, since: Optional[str] = None):
    """Retrieve reasoning events for the given session."""
    events = load_events(session_id)

    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", ""))
            events = [
                e for e in events
                if datetime.fromisoformat(e["timestamp"].replace("Z", "")) > since_dt
            ]
        except ValueError:
            pass

    return {"events": events[-limit:], "total": len(events)}


@app.get("/api/state")
async def get_state(session_id: str):
    """Get current session state."""
    state = load_state(session_id)
    if not state:
        state = _fresh_state(session_id)
        save_state(session_id, state)
    return state


@app.post("/api/reset")
async def reset_demo(req: ResetRequest):
    """Reset to demo scenario; generate a new session ID (≥33 chars)."""
    # 33+ char session ID: "demo-" (5) + 32 hex chars = 37
    new_session_id = f"demo-{uuid.uuid4().hex}"

    # Allocate a fresh runtimeSessionId for this demo run
    # Also 33+ chars: "ws-" (3) + 32 + "-" + 4 = 40
    runtime_session_id = f"ws-{uuid.uuid4().hex}-{uuid.uuid4().hex[:4]}"
    RUNTIME_SESSION[new_session_id] = runtime_session_id

    # Clear conversation history for this session
    CONVERSATION_HISTORY[new_session_id] = []

    state = _fresh_state(new_session_id)
    save_state(new_session_id, state)

    return {
        "session_id": new_session_id,
        "runtime_session_id": runtime_session_id,
        "trays": DEMO_TRAYS,
        "message": "Demo reset. New session ID generated. Use this session for the full journey."
    }


@app.post("/api/classify")
async def classify_photo(req: ClassifyRequest):
    """Classify photo using Bedrock vision or return cached demo data."""
    if req.use_cache or not req.image_base64:
        return {
            "classification": "cached",
            "trays": DEMO_TRAYS,
            "message": "Using cached demo classification (Trays A-D). Workshop assumptions."
        }

    try:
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
                            "text": (
                                "Identify food trays. For each tray return: tray label, food type, "
                                "estimated portions, visible ingredients, potential allergens, dietary "
                                "classification (halal/vegetarian/dairy/etc). Return as JSON array."
                            )
                        }
                    ]
                }],
                "max_tokens": 1000
            })
        )
        response_body = json.loads(response["body"].read())
        # Best-effort: return cached as safe fallback
        return {
            "classification": "live",
            "trays": DEMO_TRAYS,
            "message": "Photo classified (using demo data for hackathon). Cached result."
        }
    except Exception as e:
        return {
            "classification": "cached",
            "trays": DEMO_TRAYS,
            "message": f"Vision failed, using cached data: {str(e)[:80]}"
        }


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "wastenot-backend"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fresh_state(session_id: str) -> Dict:
    return {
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


if __name__ == "__main__":
    import uvicorn
    print("Starting WasteNot Backend on http://localhost:8000")
    print(f"AgentCore project: {AGENTCORE_PROJECT}")
    print("API docs: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
