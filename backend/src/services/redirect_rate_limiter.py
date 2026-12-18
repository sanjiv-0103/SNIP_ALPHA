import hashlib
import os
import secrets
from redis import Redis

_REDIRECT_RATE_LIMIT = 300
_RATE_LIMIT_WINDOW_MS = 60_000
_REDIRECT_RATE_LIMIT_SCRIPT = """
local key = KEYS[1]
local window_ms = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local member = ARGV[3]
local time = redis.call("TIME")
local now = time[1] * 1000 + math.floor(time[2] / 1000)

redis.call("ZREMRANGEBYSCORE", key, "-inf", now - window_ms)
local count = redis.call("ZCARD", key)
if count >= limit then
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local retry_after = math.ceil((oldest[2] + window_ms - now) / 1000)
    return {0, count, retry_after}
end

redis.call("ZADD", key, now, member)
redis.call("PEXPIRE", key, window_ms)
return {1, count + 1, 0}
"""
redis_client = Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    decode_responses=True
)
def _rate_limit_key(ip_address):
    ip_hash = hashlib.sha256(ip_address.encode("utf-8")).hexdigest()
    return f"snip:redirect-rate-limit:{ip_hash}"
def check_redirect_rate_limit(ip_address):
    result = redis_client.eval(
        _REDIRECT_RATE_LIMIT_SCRIPT,
        1,
        _rate_limit_key(ip_address),
        _RATE_LIMIT_WINDOW_MS,
        _REDIRECT_RATE_LIMIT,
        secrets.token_hex(16)
    )
    allowed, _, retry_after = result
    return bool(allowed), int(retry_after)