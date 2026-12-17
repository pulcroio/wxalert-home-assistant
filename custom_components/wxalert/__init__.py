"""WxAlert setup and preferences for Home Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers import config_validation as cv

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

DOMAIN = "wxalert"
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)
PANEL_STATE = "wxalert_settings_panel"
UNLINKED = "installation_released"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the simulation action and, when configured, the settings page."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED

    from .runtime import register_simulation

    async def register_settings(_event=None):
        if "frontend" in hass.config.components:
            from .panel import register_panel

            await register_panel(hass)

    register_simulation(hass)
    if "frontend" in hass.config.components:
        await register_settings()
    elif not hass.is_running:
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, register_settings)
    return True


def _entry_success() -> bool | None:
    from homeassistant.const import MAJOR_VERSION, MINOR_VERSION

    # Older Core versions require a boolean to mark the entry as loaded or unloaded.
    return True if (MAJOR_VERSION, MINOR_VERSION) < (2026, 11) else None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool | None:
    """Load the approved configuration for this installation."""
    if entry.data.get(UNLINKED):
        return _entry_success()
    from .runtime import start_entry

    await start_entry(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    return _entry_success()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool | None:
    """Unload local configuration while preserving the server binding."""
    if runtime := hass.data.get(DOMAIN, {}).get(entry.entry_id):
        if not await hass.config_entries.async_unload_platforms(entry, ["sensor"]):
            return False
        hass.data[DOMAIN].pop(entry.entry_id)
        await runtime.stop()
    return _entry_success()


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete local alert history and stream state when its installation is removed."""
    from .runtime import history_store, refresh_trigger_choices, stream_state_store

    await history_store(hass, entry).async_remove()
    await stream_state_store(hass, entry).async_remove()
    await refresh_trigger_choices(hass)
