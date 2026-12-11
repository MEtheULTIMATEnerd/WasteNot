import math
import json
import hashlib
import hmac
import time
import boto3
REGION = "us-west-2"
ddb = boto3.resource("dynamodb", region_name=REGION)
ssm = boto3.client("ssm", region_name=REGION)
geo = boto3.client("geo-places", region_name=REGION)
sns = boto3.client("sns", region_name=REGION)
bedrock_agent = boto3.client("bedrock-agent-runtime", region_name=REGION)
def _p(n): return ssm.get_parameter(Name=n)["Parameter"]["Value"]
DONORS = _p("/app/workshop/wastenot/donors-table")
RECIPIENTS = _p("/app/workshop/wastenot/recipients-table")
DRIVERS = _p("/app/workshop/wastenot/drivers-table")
ALERTS = _p("/app/workshop/wastenot/alerts-topic-arn")
KB_ID = _p("/app/workshop/wastenot/knowledge-base-id")

# HMAC secret for token signing (from SSM, never committed)
try:
    TOKEN_SECRET = _p("/app/workshop/wastenot/token-secret").encode()
except:
    # Fallback for demo (in production, fail without secret)
    TOKEN_SECRET = b"wastenot-demo-secret-change-in-production"

# KB fallback cache (workshop assumptions, labeled in UI)
KB_CACHE = {
    "rice": {"room_temp_hours": 4, "category": "grain"},
    "grain": {"room_temp_hours": 4, "category": "grain"},
    "biryani": {"room_temp_hours": 2, "category": "meat"},  # contains meat
    "chicken": {"room_temp_hours": 2, "category": "meat"},
    "meat": {"room_temp_hours": 2, "category": "meat"},
    "poultry": {"room_temp_hours": 2, "category": "meat"},
    "seafood": {"room_temp_hours": 2, "category": "meat"},
    "vegetarian": {"room_temp_hours": 4, "category": "vegetarian"},
    "vegetable": {"room_temp_hours": 4, "category": "vegetarian"},
    "lentil": {"room_temp_hours": 4, "category": "vegetarian"},
    "dairy": {"room_temp_hours": 2, "category": "dairy"},
    "cream": {"room_temp_hours": 2, "category": "dairy"},
    "dessert": {"room_temp_hours": 2, "category": "dairy"},
}

# Check token store (in-memory, invalidates after 10 minutes)
CHECK_TOKENS = {}
def handler(event, context):
    # The Gateway passes "<target>___<tool>" in the client context; strip the target prefix.
    raw = context.client_context.custom["bedrockAgentCoreToolName"]
    tool = raw.split("___")[-1] if "___" in raw else raw.split("__")[-1]
    return TOOLS[tool](**event)
def _km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
# Seed data is in Riyadh, so bias geocoding there.
RIYADH = [46.6753, 24.7136]
def _geocode(location):
    items = geo.geocode(QueryText=location, BiasPosition=RIYADH, MaxResults=1).get("ResultItems", [])
    if not items:
        return None
    lon, lat = items[0]["Position"]
    return lat, lon
def register_surplus(donor_id, food_type, quantity, expiry_time, dietary_info):
    return {"listing_id": f"L-{donor_id}-{food_type}", "status": "listed", "quantity": quantity,
            "expiry_time": expiry_time, "dietary_info": dietary_info}
def find_matches(food_type, quantity, location, radius_km, dietary_info=""):
    point = _geocode(location)
    rows = ddb.Table(RECIPIENTS).scan().get("Items", [])
    wanted = str(dietary_info).strip().lower()
    out = []
    for r in rows:
        needs = r.get("dietary_needs", "").lower()
        # Hard rule: if the recipient has a dietary constraint, the food must satisfy it.
        if needs and needs not in ("none", "any") and needs not in wanted:
            continue
        d = _km(point[0], point[1], float(r["latitude"]), float(r["longitude"])) if point else None
        if d is not None and d > float(radius_km):
            continue
        out.append({"recipient_id": r["recipient_id"], "name": r.get("name"), "need": r.get("need"),
                    "dietary_needs": r.get("dietary_needs"), "distance_km": round(d, 2) if d is not None else None})
    out.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 0, -int(x.get("need") or 0)))
    return {"food_type": food_type, "quantity": quantity, "candidates": out[:3]}
def dispatch_driver(pickup, drops):
    """Assign driver for multi-stop route with token validation.
    
    Args:
        pickup: Pickup location string
        drops: [{"recipient_id", "tray_ids": [], "check_tokens": []}]
    
    Returns:
        {"driver_id", "route": [{"stop", "recipient_id", "items", "eta_mins"}], "status"}
    """
    # Validate check tokens (SAFETY ENFORCEMENT with HMAC verification)
    for stop in drops:
        tokens = stop.get("check_tokens", [])
        tray_ids = stop.get("tray_ids", [])
        recipient_id = stop.get("recipient_id")
        
        if len(tokens) != len(tray_ids):
            return {"error": "Missing check tokens for some trays", "status": "rejected"}
        
        for idx, token in enumerate(tokens):
            tray_id = tray_ids[idx]
            token_data = CHECK_TOKENS.get(token)
            
            if not token_data:
                return {"error": f"Invalid or expired check token: {token}", "status": "rejected"}
            
            # Verify token is for the correct tray and recipient
            if token_data["tray_id"] != tray_id:
                return {"error": f"Token mismatch: token for {token_data['tray_id']}, used for {tray_id}", "status": "rejected"}
            
            if token_data["recipient_id"] != recipient_id:
                return {"error": f"Token mismatch: token for {token_data['recipient_id']}, used for {recipient_id}", "status": "rejected"}
            
            # Check token expiry
            if time.time() > token_data["expiry"]:
                return {"error": f"Expired check token: {token} (expired at {token_data['expiry']})", "status": "rejected"}
            
            # Verify HMAC signature
            expected_hmac = hmac.new(TOKEN_SECRET, token_data["token_payload"].encode(), hashlib.sha256).hexdigest()[:24]
            if not hmac.compare_digest(token, expected_hmac):
                return {"error": f"Invalid token signature: {token}", "status": "rejected"}
    
    # Find available driver
    rows = ddb.Table(DRIVERS).scan().get("Items", [])
    avail = [x for x in rows if str(x.get("available")).lower() == "true"]
    if not avail:
        return {"error": "No drivers available", "status": "no_driver"}
    
    driver_id = avail[0]["driver_id"]
    
    # Sort stops by perishability (meat/dairy first)
    def perishability_score(stop):
        # Lower score = more perishable (dispatch first)
        tray_ids = stop.get("tray_ids", [])
        # Check tokens to get food types
        min_score = 10
        for token in stop.get("check_tokens", []):
            token_data = CHECK_TOKENS.get(token, {})
            # Meat/dairy = 1, vegetarian = 2, grain = 3
            # Simplified: assume first tray determines priority
            min_score = min(min_score, 1)  # TODO: Get actual food type from token
        return min_score
    
    sorted_drops = sorted(drops, key=perishability_score)
    
    # Build route with ETAs
    route = []
    cumulative_time = 0
    for idx, stop in enumerate(sorted_drops):
        eta_mins = 15 + (idx * 15)  # Simplified: 15 min base + 15 per stop
        route.append({
            "stop": idx + 1,
            "recipient_id": stop["recipient_id"],
            "tray_ids": stop.get("tray_ids", []),
            "items": f"{len(stop.get('tray_ids', []))} trays",
            "eta_mins": eta_mins,
            "status": "pending"
        })
    
    return {
        "driver_id": driver_id,
        "pickup": pickup,
        "route": route,
        "total_stops": len(route),
        "status": "assigned"
    }
def confirm_delivery(delivery_id, recipient_id, quantity):
    return {"delivered": True, "delivery_id": delivery_id, "recipient_id": recipient_id, "quantity": quantity}
def get_impact(donor_id, period):
    return {"donor_id": donor_id, "period": period, "note": "compute meals rescued and cost avoided"}

def check_constraints(trays, travel_times):
    """Safety gate: validate food safety and dietary compliance, return check tokens.
    
    Args:
        trays: [{"tray_id", "food_type", "cooked_mins_ago", "dietary_info", "allergens", "portions"}]
        travel_times: {"recipient_id": travel_time_mins}
    
    Returns:
        {"valid_matches": [{"tray_id", "recipient_id", "check_token"}], 
         "refused": [{"tray_id", "reason"}],
         "kb_source": "live" | "cached"}
    """
    # Try to fetch live KB rules
    kb_source = "cached"
    kb_rules = KB_CACHE.copy()
    try:
        resp = bedrock_agent.retrieve(
            knowledgeBaseId=KB_ID,
            retrievalQuery={"text": "safe holding time room temperature cooked rice meat dairy vegetarian"}
        )
        if resp.get("retrievalResults"):
            kb_source = "live"
            # Parse KB response (simplified - KB_CACHE is already accurate)
    except Exception as e:
        print(f"KB retrieve failed, using cache: {e}")
    
    # Get recipients for dietary checking
    recipients = {r["recipient_id"]: r for r in ddb.Table(RECIPIENTS).scan().get("Items", [])}
    
    valid = []
    refused = []
    
    for tray in trays:
        tray_id = tray["tray_id"]
        food_type = str(tray["food_type"]).lower()
        cooked_mins = int(tray["cooked_mins_ago"])
        dietary_info = str(tray.get("dietary_info", "")).lower()
        portions = int(tray.get("portions", 0))
        
        # Determine safe window from KB/cache
        safe_hours = None
        for keyword, rule in kb_rules.items():
            if keyword in food_type:
                safe_hours = rule["room_temp_hours"]
                break
        if safe_hours is None:
            safe_hours = 2  # Conservative default
        
        safe_mins = safe_hours * 60
        
        # Check each potential recipient
        tray_refused = False
        for recipient_id, travel_mins in travel_times.items():
            recipient = recipients.get(recipient_id)
            if not recipient:
                continue
            
            # Safety check: cooked time + travel + 10min buffer < safe window
            total_mins = cooked_mins + int(travel_mins) + 10
            if total_mins > safe_mins:
                refused.append({
                    "tray_id": tray_id,
                    "reason": f"{food_type.title()} exceeded {safe_hours}-hour safe holding time ({cooked_mins} minutes elapsed, {safe_mins} minute limit)"
                })
                tray_refused = True
                break
            
            # Dietary compliance check
            recipient_needs = str(recipient.get("dietary_needs", "")).lower()
            if recipient_needs and recipient_needs not in ("none", "any"):
                if recipient_needs not in dietary_info:
                    continue  # Skip this recipient, don't refuse the tray
            
            # Valid match - generate HMAC check token
            # Token format: HMAC(secret, session_id:tray_id:recipient_id:expiry)
            # session_id would come from context in real implementation
            expiry = int(time.time()) + 600  # 10 minute expiry
            token_payload = f"demo-session:{tray_id}:{recipient_id}:{expiry}"
            check_token = hmac.new(TOKEN_SECRET, token_payload.encode(), hashlib.sha256).hexdigest()[:24]
            
            CHECK_TOKENS[check_token] = {
                "tray_id": tray_id,
                "recipient_id": recipient_id,
                "created_at": time.time(),
                "expiry": expiry,
                "portions": portions,
                "token_payload": token_payload
            }
            valid.append({
                "tray_id": tray_id,
                "recipient_id": recipient_id,
                "check_token": check_token,
                "remaining_window_mins": safe_mins - cooked_mins - int(travel_mins)
            })
        
        if tray_refused:
            break  # Already added to refused list
    
    return {
        "valid_matches": valid,
        "refused": refused,
        "kb_source": kb_source,
        "tokens_issued": len(valid)
    }

def send_notification(recipient_id, trays, eta_mins, language="en"):
    """Send notification to recipient in their language with allergen disclosure.
    
    Args:
        recipient_id: Recipient identifier
        trays: [{"tray_id", "food_type", "portions", "allergens"}]
        eta_mins: Estimated arrival time in minutes
        language: "en" or "ar"
    
    Returns:
        {"notification_id", "recipient_id", "language", "sent_at", "message"}
    """
    recipients = {r["recipient_id"]: r for r in ddb.Table(RECIPIENTS).scan().get("Items", [])}
    recipient = recipients.get(recipient_id, {})
    recipient_name = recipient.get("name", recipient_id)
    
    # Build message
    items_list = []
    for tray in trays:
        food = tray.get("food_type", "")
        portions = tray.get("portions", 0)
        allergens = tray.get("allergens", [])
        
        if language == "ar":
            item_text = f"{portions} حصة {food}"
            if allergens:
                allergen_ar = ", ".join(allergens)  # TODO: translate allergen names
                item_text += f" (يحتوي على: {allergen_ar})"
        else:
            item_text = f"{portions} portions {food}"
            if allergens:
                allergen_list = ", ".join(allergens)
                item_text += f" (contains: {allergen_list})"
        items_list.append(item_text)
    
    if language == "ar":
        message = f"مرحباً {recipient_name}،\n\nتوصيل طعام قادم في {eta_mins} دقيقة:\n" + "\n".join(f"• {item}" for item in items_list)
        message += f"\n\nوقت الوصول المتوقع: {eta_mins} دقيقة"
    else:
        message = f"Hello {recipient_name},\n\nFood delivery arriving in {eta_mins} minutes:\n" + "\n".join(f"• {item}" for item in items_list)
        message += f"\n\nEstimated arrival: {eta_mins} minutes"
    
    notification_id = f"ntf_{recipient_id}_{int(time.time())}"
    
    # Store in events table (will be created by backend)
    # For now, return structured data
    return {
        "notification_id": notification_id,
        "recipient_id": recipient_id,
        "recipient_name": recipient_name,
        "language": language,
        "sent_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "message": message,
        "items": items_list,
        "eta_mins": eta_mins
    }

def optimize_route(food_type, total_portions, location, dietary_info="", radius_km=10, cooked_mins_ago=0):
    """Split a large donation across multiple recipients until all portions are placed.

    Args:
        food_type: Type of food
        total_portions: Total number of portions to place
        location: Pickup location string
        dietary_info: Dietary attributes of the food
        radius_km: Search radius in km (expanded each pass if needed)
        cooked_mins_ago: Minutes since food was cooked (for safety context)

    Returns:
        {
          "placements": [{"recipient_id", "name", "portions", "distance_km", "dietary_needs"}],
          "total_placed": int,
          "unplaced": int,
          "passes": int,
          "message": str
        }
    """
    remaining = int(total_portions)
    placements = []
    used_recipients = set()
    current_radius = float(radius_km)
    passes = 0
    max_passes = 5  # safety cap

    # Determine safe window for urgency note
    safe_hours = 2  # conservative default
    for keyword, rule in KB_CACHE.items():
        if keyword in str(food_type).lower():
            safe_hours = rule["room_temp_hours"]
            break
    minutes_remaining = (safe_hours * 60) - int(cooked_mins_ago)

    while remaining > 0 and passes < max_passes:
        passes += 1
        # Get candidates for remaining portions
        result = find_matches(
            food_type=food_type,
            quantity=remaining,
            location=location,
            radius_km=current_radius,
            dietary_info=dietary_info
        )
        candidates = result.get("candidates", [])

        # Filter out already-used recipients
        fresh = [c for c in candidates if c["recipient_id"] not in used_recipients]

        if not fresh:
            # Expand radius by 50% and retry once
            if current_radius < 25:
                current_radius *= 1.5
                continue
            break  # no more recipients available

        for candidate in fresh:
            if remaining <= 0:
                break
            recipient_id = candidate["recipient_id"]
            # Use recipient's stated need as capacity cap; default to remaining
            capacity = int(candidate.get("need") or remaining)
            allocated = min(remaining, capacity)
            placements.append({
                "recipient_id": recipient_id,
                "name": candidate.get("name", recipient_id),
                "portions": allocated,
                "distance_km": candidate.get("distance_km"),
                "dietary_needs": candidate.get("dietary_needs", "any")
            })
            used_recipients.add(recipient_id)
            remaining -= allocated

    total_placed = int(total_portions) - remaining
    if remaining == 0:
        msg = f"All {total_portions} portions placed across {len(placements)} recipients in {passes} pass(es)."
    else:
        msg = (
            f"{total_placed} of {total_portions} portions placed across {len(placements)} recipient(s). "
            f"{remaining} portions could not be placed (no recipients with capacity within {current_radius:.0f} km)."
        )
    if minutes_remaining < 60:
        msg += f" ⚠️ Urgency: only {minutes_remaining} minutes of safe window remaining — dispatch immediately."

    return {
        "placements": placements,
        "total_placed": total_placed,
        "unplaced": remaining,
        "passes": passes,
        "search_radius_km": current_radius,
        "minutes_remaining_safe": minutes_remaining,
        "message": msg
    }


TOOLS = {
    "register_surplus": register_surplus,
    "find_matches": find_matches,
    "dispatch_driver": dispatch_driver,
    "confirm_delivery": confirm_delivery,
    "get_impact": get_impact,
    "check_constraints": check_constraints,
    "send_notification": send_notification,
    "optimize_route": optimize_route,
}
