from dotenv import load_dotenv
import os
import redis

load_dotenv("app/.env", override=True)
url = os.getenv("REDIS_URL", "").strip().strip('"')

print("URL format valid:", url.startswith("rediss://"))

r = redis.from_url(url, socket_connect_timeout=10)
print("Redis connection:", r.ping())
