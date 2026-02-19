"""SAP Business One Service Layer integration for mobile inventory sync."""
import logging
import uuid
import httpx
from datetime import datetime, timezone
from typing import Optional

from core.config import SAP_SERVICE_LAYER_URL, SAP_COMPANY_DB, SAP_USER, SAP_PASSWORD
from core.database import db

logger = logging.getLogger(__name__)

# Session cookie maintained across requests
_session_cookie: Optional[str] = None


async def _login() -> bool:
    """Authenticate with SAP Service Layer and store session cookie."""
    global _session_cookie

    if not SAP_SERVICE_LAYER_URL or not SAP_USER:
        logger.warning("SAP credentials not configured")
        return False

    url = f"{SAP_SERVICE_LAYER_URL}/Login"
    payload = {
        "CompanyDB": SAP_COMPANY_DB,
        "UserName": SAP_USER,
        "Password": SAP_PASSWORD,
    }

    try:
        async with httpx.AsyncClient(verify=False, timeout=30) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                # SAP returns session in B1SESSION cookie
                _session_cookie = resp.cookies.get("B1SESSION")
                if not _session_cookie:
                    # Also check response body
                    data = resp.json()
                    _session_cookie = data.get("SessionId")
                logger.info("SAP Service Layer login successful")
                return True
            else:
                logger.error(f"SAP login failed: {resp.status_code} {resp.text[:300]}")
                return False
    except Exception as e:
        logger.error(f"SAP login error: {e}")
        return False


async def _get(endpoint: str, params: dict = None) -> Optional[dict]:
    """Make authenticated GET request to SAP Service Layer."""
    global _session_cookie

    if not _session_cookie:
        if not await _login():
            return None

    url = f"{SAP_SERVICE_LAYER_URL}/{endpoint}"
    headers = {"Cookie": f"B1SESSION={_session_cookie}", "Prefer": "odata.maxpagesize=500"}

    try:
        async with httpx.AsyncClient(verify=False, timeout=60) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 401:
                # Session expired, re-login
                if await _login():
                    headers["Cookie"] = f"B1SESSION={_session_cookie}"
                    resp = await client.get(url, params=params, headers=headers)
                else:
                    return None
            if resp.status_code == 200:
                return resp.json()
            else:
                logger.error(f"SAP GET {endpoint} failed: {resp.status_code} {resp.text[:300]}")
                return None
    except Exception as e:
        logger.error(f"SAP GET error: {e}")
        return None


async def fetch_serial_numbers_from_sap() -> dict:
    """Fetch current in-stock serial numbers from SAP B1.
    Maps: WhsCode -> Store Code, ItemName -> Model, MnfSerial -> IMEI.
    Returns dict with success count, errors, and items."""

    result = {"success": [], "errors": [], "total": 0}

    if not SAP_SERVICE_LAYER_URL:
        result["errors"].append({"error": "SAP Service Layer URL not configured"})
        return result

    # Query SerialNumberDetails for in-stock serials
    # SAP B1 Service Layer entity: SerialNumberDetails
    # Filter: Status = 'tYES' (in stock) — adjust based on actual SAP schema
    # Fields: MnfSerial (IMEI), ItemName, WhsCode
    data = await _get(
        "SerialNumberDetails",
        {"$select": "MnfSerial,ItemName,ItemCode,WhsCode", "$filter": "Status eq 'tYES'"},
    )

    if not data:
        # Try alternative query via SQL view if entity not available
        logger.info("Trying alternative SAP query via SQLQueries...")
        data = await _get(
            "SQLQueries('getSerialStock')/List",
        )

    if not data:
        result["errors"].append({"error": "Failed to fetch data from SAP Service Layer. Check connectivity and credentials."})
        return result

    items = data.get("value", [])
    result["total"] = len(items)

    for item in items:
        whs_code = item.get("WhsCode", "")
        item_name = item.get("ItemName", "")
        mnf_serial = item.get("MnfSerial", "")

        if not whs_code or not mnf_serial:
            result["errors"].append({
                "whsCode": whs_code,
                "error": "Missing WhsCode or MnfSerial",
            })
            continue

        result["success"].append({
            "storeId": whs_code,
            "modelName": item_name,
            "serialNumber": mnf_serial,
        })

    logger.info(f"SAP fetch complete: {len(result['success'])} items, {len(result['errors'])} errors")
    return result


async def sync_sap_inventory() -> dict:
    """Full sync: fetch from SAP, insert into mobile_inventory, generate audit tasks."""
    from routes.audit import generate_mobile_audit_tasks

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Fetch from SAP
    sap_data = await fetch_serial_numbers_from_sap()
    if not sap_data["success"]:
        return {
            "success": False,
            "message": "No data fetched from SAP",
            "errors": sap_data["errors"],
            "itemsSynced": 0,
        }

    # Clear today's inventory for a fresh sync
    deleted = await db.mobile_inventory.delete_many({"uploadDate": today, "source": "sap"})
    logger.info(f"Cleared {deleted.deleted_count} existing SAP inventory items for {today}")

    # Insert new items
    inserted = 0
    for item in sap_data["success"]:
        await db.mobile_inventory.insert_one({
            "id": str(uuid.uuid4()),
            "storeId": item["storeId"],
            "modelName": item["modelName"],
            "serialNumber": item["serialNumber"],
            "uploadDate": today,
            "source": "sap",
            "createdAt": datetime.now(timezone.utc).isoformat(),
        })
        inserted += 1

    # Generate audit tasks
    await generate_mobile_audit_tasks(today)
    logger.info(f"SAP sync complete: {inserted} items inserted, audit tasks generated")

    return {
        "success": True,
        "message": f"Synced {inserted} items from SAP and generated audit tasks",
        "itemsSynced": inserted,
        "errors": sap_data["errors"],
        "date": today,
    }


async def test_sap_connection() -> dict:
    """Test SAP Service Layer connectivity and login."""
    if not SAP_SERVICE_LAYER_URL:
        return {"connected": False, "error": "SAP Service Layer URL not configured"}

    try:
        async with httpx.AsyncClient(verify=False, timeout=15) as client:
            resp = await client.post(
                f"{SAP_SERVICE_LAYER_URL}/Login",
                json={
                    "CompanyDB": SAP_COMPANY_DB,
                    "UserName": SAP_USER,
                    "Password": SAP_PASSWORD,
                },
            )
            if resp.status_code == 200:
                return {"connected": True, "message": "SAP Service Layer connection successful", "database": SAP_COMPANY_DB}
            else:
                return {"connected": False, "error": f"Login failed: HTTP {resp.status_code}", "detail": resp.text[:200]}
    except httpx.ConnectError:
        return {"connected": False, "error": "Cannot reach SAP server. Ensure the server is accessible from the cloud."}
    except httpx.ConnectTimeout:
        return {"connected": False, "error": "Connection timed out. SAP server may not be reachable from the cloud."}
    except Exception as e:
        return {"connected": False, "error": str(e)}
