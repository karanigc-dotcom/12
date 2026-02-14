"""Database utility functions with retry logic for reliability."""
import asyncio
import logging
from functools import wraps
from typing import TypeVar, Callable, Any
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError, AutoReconnect

logger = logging.getLogger(__name__)

T = TypeVar('T')


async def retry_db_operation(
    operation: Callable[[], T],
    max_retries: int = 3,
    delay: float = 0.5,
    backoff: float = 2.0
) -> T:
    """
    Retry a database operation with exponential backoff.
    
    Args:
        operation: Async function to execute
        max_retries: Maximum number of retry attempts
        delay: Initial delay between retries (seconds)
        backoff: Multiplier for delay after each retry
    
    Returns:
        Result of the operation
    
    Raises:
        The last exception if all retries fail
    """
    last_exception = None
    current_delay = delay
    
    for attempt in range(max_retries + 1):
        try:
            return await operation()
        except (ConnectionFailure, ServerSelectionTimeoutError, AutoReconnect) as e:
            last_exception = e
            if attempt < max_retries:
                logger.warning(
                    f"Database operation failed (attempt {attempt + 1}/{max_retries + 1}): {e}. "
                    f"Retrying in {current_delay:.1f}s..."
                )
                await asyncio.sleep(current_delay)
                current_delay *= backoff
            else:
                logger.error(f"Database operation failed after {max_retries + 1} attempts: {e}")
    
    raise last_exception


def with_db_retry(max_retries: int = 3, delay: float = 0.5, backoff: float = 2.0):
    """
    Decorator to add retry logic to async database operations.
    
    Usage:
        @with_db_retry(max_retries=3)
        async def my_db_function():
            return await db.collection.find_one(...)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await retry_db_operation(
                lambda: func(*args, **kwargs),
                max_retries=max_retries,
                delay=delay,
                backoff=backoff
            )
        return wrapper
    return decorator
