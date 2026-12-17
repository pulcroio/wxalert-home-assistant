"""Home Assistant schema compatibility."""

from homeassistant.const import MAJOR_VERSION, MINOR_VERSION

if (MAJOR_VERSION, MINOR_VERSION) >= (2026, 9):
    import probatio as validation
else:
    import voluptuous as validation

__all__ = ["validation"]
