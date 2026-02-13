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

async def seed_admin():
    existing = await db.users.find_one({'email': 'admin@retailflow.com'})
    
    if existing:
        print('Admin user already exists')
        return
    
    admin_user = {
        'id': str(uuid.uuid4()),
        'email': 'admin@retailflow.com',
        'password': hash_password('admin123'),
        'role': 'admin',
        'storeId': None,
        'storeName': None,
        'assignedStores': [],
        'createdAt': datetime.now(timezone.utc).isoformat()
    }
    
    await db.users.insert_one(admin_user)
    print('Admin user created successfully')
    print('Email: admin@retailflow.com')
    print('Password: admin123')

if __name__ == '__main__':
    asyncio.run(seed_admin())
    client.close()
