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
    
    print('\n=== Test Accounts ===')
    print('Admin: admin@retailflow.com / admin123')
    print('Retail Head: head@retailflow.com / head123')
    print('Store Manager: manager@retailflow.com / manager123')
    print('\n=== Store ===')
    print('Store: Downtown Store (STR001)')
    print('Assigned to: head@retailflow.com')
    print('Manager: manager@retailflow.com')

if __name__ == '__main__':
    asyncio.run(seed_test_data())
    client.close()
