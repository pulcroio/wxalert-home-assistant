"""Storage for the installation proof shared by setup and alert delivery."""

import re
from secrets import token_hex

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .setup_api import DOMAIN


async def installation_proof(hass: HomeAssistant, *, create: bool = False) -> str | None:
    store = Store(hass, 1, f"{DOMAIN}.installation", private=True, atomic_writes=True)
    identity = await store.async_load()
    if identity is None and create:
        identity = {"proof": f"wxs_{token_hex(16)}.{token_hex(32)}"}
        await store.async_save(identity)
    return identity["proof"] if identity else None


async def installation_id(hass: HomeAssistant) -> str | None:
    """Return the server's public installation ID without its private verifier."""
    proof = await installation_proof(hass)
    match = re.fullmatch(r"wxs_([0-9a-f]{32})\.[0-9a-f]{64}", proof or "")
    return match[1] if match else None
