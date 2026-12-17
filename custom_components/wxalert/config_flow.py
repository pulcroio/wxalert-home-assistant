"""Home Assistant setup and alert selection."""

from __future__ import annotations

import logging
from asyncio import Task, sleep
from inspect import signature
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from . import PANEL_STATE
from .alerts import ordered_alert_groups, regional_defaults
from .compat import validation
from .installation import installation_proof
from .setup_api import ACTIVATION_URL, DOMAIN, Connection, SetupApi, SetupError
from .transport import async_get_clientsession

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigFlowResult

CONF_API_KEY = "api_key"
APPROVAL_POLL_SECONDS = 5
APPROVAL_RETRY_MIN_SECONDS = 5
APPROVAL_RATE_LIMIT_SECONDS = 30
APPROVAL_RETRY_MAX_SECONDS = 60
APPROVAL_RETRY_CODES = {
    "dns_failed": "WXA-101",
    "tls_failed": "WXA-102",
    "request_timeout": "WXA-103",
    "cannot_connect": "WXA-104",
    "gateway_unavailable": "WXA-105",
    "service_unavailable": "WXA-106",
    "try_later": "WXA-107",
    "invalid_response": "WXA-108",
    "server_error": "WXA-110",
}
SUPPORTS_PROGRESS_TASK = "progress_task" in signature(ConfigFlow.async_show_progress).parameters
_LOGGER = logging.getLogger(__name__)


def _alert_schema(preferences: dict[str, Any], recommended=None) -> validation.Schema:
    return validation.Schema({
        validation.Required(group, default=preferences.get(group, [])): SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=alert.selection_id, label=alert.name)
                    for alert in alerts
                ],
                multiple=True,
                mode=SelectSelectorMode.LIST,
            )
        )
        for group, alerts in ordered_alert_groups(recommended or preferences).items()
    })


class WxAlertConfigFlow(ConfigFlow, domain=DOMAIN):
    """Connect one WxAlert site to this Home Assistant installation."""

    def __init__(self) -> None:
        self._api: SetupApi | None = None
        self._code: str | None = None
        self._connection: Connection | None = None
        self._approval_task: Task[Connection | str] | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Allow users to change alert selections later."""
        _, recommended = regional_defaults(config_entry.data["zones"])
        return WxAlertOptionsFlow(dict(config_entry.options), recommended)

    async def _async_setup_api(self) -> SetupApi:
        if self._api is None:
            proof = await installation_proof(self.hass, create=True)
            assert proof is not None
            self._api = SetupApi(async_get_clientsession(self.hass), proof)
        return self._api

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Offer setup with an existing key or a WxAlert account."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self.async_show_menu(
            step_id="user",
            menu_options=["pairing", "api_key"],
            description_placeholders={"pulcro_url": "https://pulcro.io/"},
        )

    async def async_step_api_key(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Validate an existing subscriber key."""
        errors = {}
        if user_input is not None:
            api = await self._async_setup_api()
            try:
                self._connection = await api.claim(user_input[CONF_API_KEY].strip())
            except SetupError as error:
                errors["base"] = error.args[0]
            else:
                return await self.async_step_alerts()
        return self.async_show_form(
            step_id="api_key",
            data_schema=validation.Schema({
                validation.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }),
            errors=errors,
        )

    async def async_step_pairing(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Start or resume the server-side approval request."""
        api = await self._async_setup_api()
        try:
            self._code = await api.begin_pairing()
        except SetupError as error:
            return self.async_show_form(
                step_id="pairing",
                data_schema=validation.Schema({}),
                errors={"base": error.args[0]},
                last_step=False,
            )
        if SUPPORTS_PROGRESS_TASK:
            return await self.async_step_wait_for_approval()
        return await self.async_step_pairing_status()

    def _pairing_placeholders(self) -> dict[str, str]:
        assert self._code is not None
        fields = {"code": self._code}
        latitude, longitude = self.hass.config.latitude, self.hass.config.longitude
        if (
            type(latitude) in (int, float)
            and type(longitude) in (int, float)
            and -90 <= latitude <= 90
            and -180 <= longitude <= 180
            and (latitude, longitude) != (0, 0)
        ):
            fields.update(lat=str(latitude), lon=str(longitude))
        return {"url": f"{ACTIVATION_URL}#{urlencode(fields)}", "code": self._code}

    async def _async_poll_approval(self) -> Connection | str:
        """Keep one progress task alive until approval or a terminal result."""
        api = await self._async_setup_api()
        retry_delay = 0
        last_retry_code = None
        while True:
            try:
                return await api.redeem_pairing()
            except SetupError as error:
                reason = error.args[0]
            retry_code = APPROVAL_RETRY_CODES.get(reason)
            if retry_code:
                minimum = APPROVAL_RATE_LIMIT_SECONDS if reason == "try_later" else APPROVAL_RETRY_MIN_SECONDS
                retry_delay = min(APPROVAL_RETRY_MAX_SECONDS, max(minimum, retry_delay * 2))
                delay = retry_delay
                if retry_code != last_retry_code:
                    _LOGGER.warning("WxAlert approval check failed (%s). Retrying in the background.", retry_code)
            elif reason in ("awaiting_account", "pending_approval"):
                retry_delay = 0
                delay = APPROVAL_POLL_SECONDS
            else:
                return reason
            last_retry_code = retry_code
            await sleep(delay)

    async def async_step_wait_for_approval(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Keep the activation link open while Home Assistant polls for approval."""
        if self._approval_task is None:
            self._approval_task = self.hass.async_create_background_task(
                self._async_poll_approval(), "WxAlert approval"
            )
        elif self._approval_task.done():
            return self.async_show_progress_done(next_step_id="pairing_result")
        return self.async_show_progress(
            step_id="wait_for_approval",
            progress_action="waiting_for_approval",
            description_placeholders=self._pairing_placeholders(),
            progress_task=self._approval_task,
        )

    async def async_step_pairing_result(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Advance automatically or return to the manual check after polling."""
        assert self._approval_task is not None
        result = self._approval_task.result()
        self._approval_task = None
        if isinstance(result, Connection):
            self._connection = result
            return await self.async_step_alerts()
        if result in ("denied", "expired"):
            return self.async_abort(reason=result)
        return self._pairing_form({"base": result})

    async def async_step_pairing_status(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display the account link and check when the user submits the form."""
        assert self._code is not None
        errors = {}
        if user_input is not None:
            api = await self._async_setup_api()
            try:
                self._connection = await api.redeem_pairing()
            except SetupError as error:
                reason = error.args[0]
                if reason in ("denied", "expired"):
                    return self.async_abort(reason=reason)
                errors["base"] = reason
            else:
                return await self.async_step_alerts()
        return self._pairing_form(errors)

    def _pairing_form(self, errors: dict[str, str]) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="pairing_status",
            data_schema=validation.Schema({}),
            errors=errors,
            description_placeholders=self._pairing_placeholders(),
            last_step=False,
        )

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Save one site's coverage and its selected alert types."""
        assert self._connection is not None
        _, recommended = regional_defaults(self._connection.zones)
        use_panel = user_input is None and "frontend" in self.hass.config.components
        if use_panel:
            user_input = recommended
        if user_input is not None:
            description = {}
            if use_panel:
                description["description"] = (
                    "settings_page_lease" if self._connection.binding == "session_lease" else "settings_page"
                )
            data = {
                CONF_API_KEY: self._connection.api_key,
                "zones": list(self._connection.zones),
                "binding": self._connection.binding,
            }
            if self._connection.site_coordinates is not None:
                data["site_coordinates"] = list(self._connection.site_coordinates)
            return self.async_create_entry(
                title="WxAlert",
                data=data,
                options=user_input,
                **description,
            )
        step = "alerts_lease" if self._connection.binding == "session_lease" else "alerts"
        return self.async_show_form(
            step_id=step,
            data_schema=_alert_schema(recommended),
        )

    async def async_step_alerts_lease(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show legacy session binding status during alert selection."""
        return await self.async_step_alerts(user_input)


class WxAlertOptionsFlow(OptionsFlow):
    """Update the selected alert types."""

    def __init__(self, preferences: dict[str, Any], recommended: dict[str, list[str]]) -> None:
        self._preferences = preferences
        self._recommended = recommended

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="", data=self._preferences if PANEL_STATE in self.hass.data else {**self._preferences, **user_input}
            )
        if PANEL_STATE in self.hass.data:
            return self.async_show_form(step_id="settings_page", data_schema=validation.Schema({}))
        return self.async_show_form(
            step_id="init",
            data_schema=_alert_schema(self._preferences, self._recommended),
        )

    async def async_step_settings_page(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_init(user_input)
