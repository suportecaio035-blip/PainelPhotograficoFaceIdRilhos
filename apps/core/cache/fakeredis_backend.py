"""
FakeRedis Cache Backend for Django
===================================
Uses fakeredis as a drop-in replacement for Redis in development/testing.
Works with django_ratelimit which requires a shared cache backend.
"""
import fakeredis
from django.core.cache.backends.base import BaseCache


class FakeRedisCache(BaseCache):
    """Cache backend using fakeredis (in-memory Redis implementation)."""

    def __init__(self, location, params):
        # Create a shared FakeRedis instance
        # Use a module-level singleton to share across processes/threads
        self._fake_redis = get_fake_redis_instance()

        # Call parent init
        super().__init__(params)

    def add(self, key, value, timeout=300, version=None):
        """Add a value to the cache only if the key doesn't exist."""
        key = self.make_key(key, version=version)
        # fakeredis doesn't support nx parameter, use SETNX + EXPIRE
        result = self._fake_redis.setnx(key, value)
        if result:
            if timeout:
                self._fake_redis.expire(key, timeout)
        return result

    def get(self, key, default=None, version=None):
        """Get a value from the cache."""
        key = self.make_key(key, version=version)
        value = self._fake_redis.get(key)
        if value is None:
            return default
        return value

    def set(self, key, value, timeout=300, version=None):
        """Set a value in the cache."""
        key = self.make_key(key, version=version)
        self._fake_redis.set(key, value, ex=timeout)

    def delete(self, key, version=None):
        """Delete a value from the cache."""
        key = self.make_key(key, version=version)
        self._fake_redis.delete(key)

    def clear(self):
        """Clear all cache values."""
        self._fake_redis.flushall()

    def incr(self, key, delta=1, version=None):
        """Increment a value in the cache."""
        key = self.make_key(key, version=version)
        # Ensure key exists and is an integer
        current = self._fake_redis.get(key)
        if current is None:
            self._fake_redis.set(key, delta)
            return delta
        try:
            return self._fake_redis.incrby(key, delta)
        except Exception:
            # If not an integer, set to delta
            self._fake_redis.set(key, delta)
            return delta

    def decr(self, key, delta=1, version=None):
        """Decrement a value in the cache."""
        return self.incr(key, -delta, version)


# Module-level singleton for sharing across cache instances
_fake_redis_instance = None


def get_fake_redis_instance():
    """Get or create the shared FakeRedis instance."""
    global _fake_redis_instance
    if _fake_redis_instance is None:
        _fake_redis_instance = fakeredis.FakeRedis(decode_responses=True)
    return _fake_redis_instance


def reset_fake_redis():
    """Reset the shared FakeRedis instance (for testing)."""
    global _fake_redis_instance
    if _fake_redis_instance is not None:
        _fake_redis_instance.flushall()
    _fake_redis_instance = None