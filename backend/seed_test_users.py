import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import bcrypt
import uuid
from datetime import datetime, timezone
import os
from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

async def seed_test_data():
    # Create Retail Head
    retail_head_existing = await db.users.find_one({'email': 'head@retailflow.com'})
    retail_head_id = None

    if not retail_head_existing:
        retail_head_id = str(uuid.uuid4())
        retail_head = {
            'id': retail_head_id,
            'email': 'head@retailflow.com',
            'password': hash_password('head123'),
            'role': 'head',
            'storeId': None,
            'storeName': None,
            'assignedStores': ['STR001'],
            'createdAt': datetime.now(timezone.utc).isoformat()
        }
        await db.users.insert_one(retail_head)
        print('✓ Retail Head created: head@retailflow.com / head123')
    else:
        retail_head_id = retail_head_existing['id']
        print('✓ Retail Head already exists')

    # Create Store
    store_existing = await db.stores.find_one({'storeId': 'STR001'})

    if not store_existing:
        store = {
            'id': str(uuid.uuid4()),
            'storeId': 'STR001',
            'name': 'Downtown Store',
            'retailHeadId': retail_head_id,
            'retailHeadName': 'head@retailflow.com',
            'createdAt': datetime.now(timezone.utc).isoformat()
        }
        await db.stores.insert_one(store)
        print('✓ Store created: Downtown Store (STR001)')
    else:
        print('✓ Store already exists')

    # Create Store Manager
    manager_existing = await db.users.find_one({'email': 'manager@retailflow.com'})

    if not manager_existing:
        manager = {
            'id': str(uuid.uuid4()),
            'email': 'manager@retailflow.com',
            'password': hash_password('manager123'),
            'role': 'manager',
            'storeId': 'STR001',
            'storeName': 'Downtown Store',
            'assignedStores': [],
            'createdAt': datetime.now(timezone.utc).isoformat()
        }
        await db.users.insert_one(manager)
        print('✓ Store Manager created: manager@retailflow.com / manager123')
    else:
        print('✓ Store Manager already exists')

    # Create Task Templates
    task1_existing = await db.task_templates.find_one({'title': 'Window Display Setup'})

    if not task1_existing:
        task1 = {
            'id': str(uuid.uuid4()),
            'title': 'Window Display Setup',
            'description': 'Set up the window display with new seasonal collection',
            'requiresImages': True,
            'maxImages': 3,
            'hasDeadline': True,
            'deadlineTime': '10:00',
            'createdAt': datetime.now(timezone.utc).isoformat()
        }
        await db.task_templates.insert_one(task1)
        print('✓ Task template created: Window Display Setup')

    task2_existing = await db.task_templates.find_one({'title': 'Store Cleanliness Check'})

    if not task2_existing:
        task2 = {
            'id': str(uuid.uuid4()),
            'title': 'Store Cleanliness Check',
            'description': 'Check and document store cleanliness standards',
            'requiresImages': True,
            'maxImages': 2,
            'hasDeadline': False,
            'deadlineTime': None,
            'createdAt': datetime.now(timezone.utc).isoformat()
        }
        await db.task_templates.insert_one(task2)
        print('✓ Task template created: Store Cleanliness Check')

    # Create Promoter Incharge (operational role used by payout tests)
    incharge_existing = await db.users.find_one({'email': 'incharge1@vp.com'})
    if not incharge_existing:
        incharge = {
            'id': str(uuid.uuid4()),
            'email': 'incharge1@vp.com',
            'password': hash_password('incharge123'),
            'role': 'promoter_incharge',
            'storeId': None,
            'storeName': None,
            'assignedStores': [],
            'createdAt': datetime.now(timezone.utc).isoformat()
        }
        await db.users.insert_one(incharge)
        print('✓ Promoter Incharge created: incharge1@vp.com / incharge123')
    else:
        print('✓ Promoter Incharge already exists')

    # Create Promoter user + matching promoter doc (RKVPS25 — used by payout
    # AND sales-ingest tests; login code follows the SAP-export convention).
    # Always upsert the password so a half-created user (created by a test
    # fixture that didn't set a password) gets fixed on the next run.
    promoter_email = 'rkvps25@vp.com'
    promo_user = await db.users.find_one({'email': promoter_email})
    if not promo_user:
        promo_user_id = str(uuid.uuid4())
        promo_id = str(uuid.uuid4())
        await db.users.insert_one({
            'id': promo_user_id,
            'email': promoter_email,
            'password': hash_password('promo123'),
            'role': 'promoter',
            'storeId': 'STR001',
            'storeName': 'Downtown Store',
            'promoterId': promo_id,
            'assignedStores': [],
            'createdAt': datetime.now(timezone.utc).isoformat(),
        })
        await db.promoters.insert_one({
            'id': promo_id,
            'userId': promo_user_id,
            'email': promoter_email,
            'name': 'RKV Promoter Test',
            'mobile': '9999999999',
            'storeId': 'STR001',
            'storeName': 'Downtown Store',
            'category': 'Retail',
            'brand': 'Samsung',
            'status': 'active',
            'createdAt': datetime.now(timezone.utc).isoformat(),
        })
        print('✓ Promoter created: rkvps25@vp.com / promo123 (Login ID: RKVPS25)')
    else:
        # Idempotency: heal a half-created user that has no password.
        if not promo_user.get('password'):
            await db.users.update_one(
                {'email': promoter_email},
                {'$set': {
                    'password': hash_password('promo123'),
                    'role': 'promoter',
                    'storeId': promo_user.get('storeId') or 'STR001',
                }},
            )
            print('✓ Promoter healed: password reset for rkvps25@vp.com')
        else:
            print('✓ Promoter already exists')

    print('\n=== Test Accounts ===')
    print('Admin: admin@retailflow.com / admin123')
    print('Retail Head: head@retailflow.com / head123')
    print('Store Manager: manager@retailflow.com / manager123')
    print('Promoter Incharge: incharge1@vp.com / incharge123')
    print('Promoter: rkvps25@vp.com / promo123 (Login ID: RKVPS25)')
    print('\n=== Store ===')
    print('Store: Downtown Store (STR001)')
    print('Assigned to: head@retailflow.com')
    print('Manager: manager@retailflow.com')

if __name__ == '__main__':
    asyncio.run(seed_test_data())
    client.close()
