from motor.motor_asyncio import AsyncIOMotorClient

import config

_client = AsyncIOMotorClient(config.MONGO_URI)
db = _client[config.DB_NAME]

files = db.files
users = db.users
tokens = db.tokens
jreq = db.join_requests
deletes = db.deletes
state = db.state
stats = db.stats
cfg_col = db.settings
batches = db.batches


async def init_indexes():
    await tokens.create_index("at", expireAfterSeconds=86400)
    await jreq.create_index("at", expireAfterSeconds=60 * 60 * 24 * 30)
    await jreq.create_index([("chat_id", 1), ("user_id", 1)], unique=True)
    await state.create_index("at", expireAfterSeconds=900)
    await files.create_index("at")
    await deletes.create_index("at")
    await batches.create_index("at", expireAfterSeconds=86400)
