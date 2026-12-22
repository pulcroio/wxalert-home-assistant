# WxAlert for Home Assistant

Built by [Pulcro.io](https://pulcro.io/).

See the [changelog](CHANGELOG.md) for release notes.

The integration code is licensed under [Apache 2.0](LICENSE). See [NOTICE](NOTICE) for the branding terms and [WxAlert Software License and Branding](https://wxalert.pulcro.io/license) for the hosted service terms.

Section 7 of Apache 2.0 provides the integration as is, without express or implied warranties, except where applicable law requires otherwise or a warranty is agreed to in writing. Home Assistant needs an active internet connection to set up WxAlert and receive live alerts. Pulcro.io provides the hosted service on a best-effort basis, as is and as available, without express or implied warranties to the fullest extent permitted by law. See the [WxAlert Terms of Service](https://wxalert.pulcro.io/terms).

WxAlert streams site-scoped weather alerts into Home Assistant and provides automation triggers and a simulation action.

<!-- ha-marketplace:exclude-start -->
## Install WxAlert

[![Open in Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=pulcroio&repository=wxalert-home-assistant&category=integration)

You can install WxAlert directly from this public repository while catalog review is pending. After installation, follow [Setup and device ownership](#setup-and-device-ownership) to activate WxAlert and choose your alerts.

### Home Assistant 2026.11 or newer

1. Click **Open in Home Assistant** above, or go to **Settings → Marketplace → Add from link** and enter `pulcroio/wxalert-home-assistant`.
2. If prompted, connect your GitHub account. Home Assistant requires this connection to add a custom repository. It only reads public repository information. If you prefer to skip the GitHub connection, use [Manual installation](#manual-installation).
3. Select **Add** to add the repository. If Home Assistant asks for a type, select **Integration**. Open **WxAlert** and select **Install**.
4. Follow the WxAlert setup prompts. If Home Assistant asks you to restart, restart it. To open setup yourself, go to **Settings → Devices & services → Add integration** and select **WxAlert**.

[Home Assistant Marketplace instructions](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)

### Home Assistant 2024.4.1 through 2026.10 with HACS

1. Click **Open in Home Assistant** above, or open **HACS → ⋮ → Custom repositories** and enter the URL of this GitHub repository. Select **Integration** and then **Add**.
2. Open **WxAlert** in HACS, select **Download**, and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and select **WxAlert**.

[HACS custom repository instructions](https://hacs.dev/docs/faq/custom_repositories/)

### Manual installation

Manual installation requires file access to your Home Assistant configuration directory. The oldest verified version is Home Assistant 2023.6.0 with Python 3.11.

1. On this GitHub page, select **Code → Download ZIP** and extract the archive.
2. Copy the entire `custom_components/wxalert` folder from the archive into `custom_components` next to your Home Assistant `configuration.yaml`. Create `custom_components` if needed. The resulting path should be `custom_components/wxalert/manifest.json`, relative to your configuration directory.
3. Restart Home Assistant, go to **Settings → Devices & services → Add integration**, and select **WxAlert**.

<!-- ha-marketplace:exclude-end -->

## Setup and device ownership

1. Enter an existing subscriber key or choose to sign in or create a WxAlert account.
2. For account setup, open the activation link. It fills in the pairing code and, when available, latitude and longitude from your configured Home location. After signing in and accepting the Terms, confirm the read-only Home Assistant location or enter a location if none was provided, then submit your request to WxAlert. On versions that support background setup checks, Home Assistant keeps the approval instructions visible, checks every five seconds while the window is open, and opens alert selection after approval. During temporary failures it records the support code in **Settings → System → Logs** and backs off up to one minute. Select **Next** after approval if your version uses the manual setup form. If you close the window or restart Home Assistant, choose account setup again to resume.
3. Confirm the site's authorized zones and select the alert types to receive. Change those choices later from the integration's configuration menu.

Disabling or removing the integration leaves the installation linked to your WxAlert account. To release a linked installation, use **WxAlert → Settings** or release it from your WxAlert account.

See [WxAlert setup error codes](SETUP_ERRORS.md) for the code shown in your Home Assistant setup dialog.

## Alert selection

Open **WxAlert** from the Home Assistant sidebar, or go directly to `/wxalert` on your Home Assistant instance. Administrators can search by alert name or supported code, review selected types, and save changes. **Test alert** sends a test for an enabled alert type. To detach an installation, use **Settings**. For an installation-bound key, WxAlert confirms release before Home Assistant removes the entry.

Select the alert types under Warnings, Watches, Advisories, and Other. The [NWS alert-type catalog](https://api.weather.gov/alerts/types) contained 111 types when this release was built. Home Assistant saves the selections for this installation. The live gateway carries operational alerts for the installation's coverage.

New installations get a starter selection for their location in any of the 50 states. Where WxAlert can identify the public forecast zone, the selection accounts for ocean coastlines and Great Lakes shores. For example, coastal Florida adds storm surge and coastal flooding, inland Florida keeps hurricane and tropical storm alerts, and Great Lakes shore zones add lakeshore flooding. If the forecast zone is unavailable or the zone types conflict within one state, WxAlert uses that state's profile. Unknown or multi-state coverage uses national defaults.

Existing installations keep their saved selections. In **Alert types**, local recommendations appear first in each group. **Add recommended alerts** adds to your current choices and takes effect when you select **Save settings**. Every installation can browse and select from the full catalog.

Each installation uses its authorized WxAlert coverage for one site. For alerts with a polygon, WxAlert checks the approved location locally. Changing alert selections takes effect without replaying alerts already in progress.

If your site moves, update **Home** in Home Assistant and open **WxAlert → Settings → Update site location**. Confirm the displayed coordinates. WxAlert checks coverage on the server and restarts the live feed for the confirmed location. The page displays a banner with the outcome. Automatic account grants can update coverage this way. Contact WxAlert support for manually scoped or legacy keys.

## Now, dashboards, and history

For the quickest setup, open **WxAlert → Now** and select **Turn on notifications**. When an enabled alert starts, it appears in Home Assistant’s notification bell. Use **Send a test alert**, leave the status on **Started**, and look for the test notification there. You can turn notifications off on the same page. Phone notifications and device actions use Home Assistant automations.

**Now** shows active and scheduled alerts for the selected types at your site. It shows the feed status and the time Home Assistant last received a complete snapshot. The feed may stay connected for a long time between changes. When delivery is interrupted, the page labels previously received alerts as last known.

Find the **Current alerts** and **Feed status** entities under the **WxAlert** device. Add either entity to a dashboard or use it in a template. Current alerts counts active alerts. Its `scheduled_count` attribute counts upcoming alerts and its `alerts` list includes each incident's ID, alert type, name, status, effective times, hazard icon and suggested foreground and background colors. The count is unavailable during an interruption or until a complete update arrives. A warning uses muted red, a watch uses yellow, and an advisory uses blue.

The **Current alerts** entity shows a hazard glyph when all active alerts share one phenomenon. Use the Markdown card below for a separate glyph beside every active and scheduled alert. Check the entity IDs under the WxAlert device before copying it.

```yaml
type: markdown
title: Weather alerts for this site
content: |
  {% if not is_state('sensor.wxalert_feed_status', 'current') %}
    WxAlert feed status: {{ states('sensor.wxalert_feed_status') }}
  {% else %}
    {% for alert in state_attr('sensor.wxalert_current_alerts', 'alerts') or [] %}
    - <ha-icon icon="{{ alert.icon | default('mdi:weather-cloudy-alert', true) }}"></ha-icon> **{{ alert.name }}** · {{ alert.status | title }}
    {% else %}
    No active or scheduled alerts for your selected types.
    {% endfor %}
  {% endif %}
```

**History** stores the last 100 live alert changes that this installation received for selected types, including whether an alert was cancelled or expired. History stays on Home Assistant across restarts. Simulations and the initial snapshot do not add history entries. Removing the installation removes its local WxAlert history.

The **Current alerts** sensor exposes `in_warning_state` and `in_watch_state`. Both can be true at the same time, in either automation mode. They reflect enabled alerts that are currently active at the site. The sensor is unavailable while the feed cannot confirm current conditions.

`nws_color` and `nws_rgb_color` on **Current alerts** contain the [official weather.gov hazard map color](https://www.weather.gov/help-map/) for the highest-priority active alert. They are empty when there is no active alert. The same fields are available for every alert in the sensor's `alerts` list and for the alert that fired an automation in `trigger.event.data`. For example, after a **Started** trigger, pass the event's RGB list directly to a color-capable light:

```yaml
action: light.turn_on
target:
  entity_id: light.weather_indicator
data:
  rgb_color: "{{ trigger.event.data.nws_rgb_color }}"
```

## Automation lifecycle

In **WxAlert → Settings → Automation mode**, choose one mode for the installation and select **Save automation mode**. Home Assistant continues tracking every selected alert for the Now and History views. Saving a mode applies to future transitions.

In the automation editor, select **Add trigger → By target → Services → WxAlert → WxAlert weather alert**. Choose an alert type and status. Earlier Home Assistant versions show the corresponding alert and status under the WxAlert device. The same trigger follows the selected mode, including in previously saved automations. **Highest active alert** is the default. Explicitly saved mode preferences are preserved.

**Individual alert** statuses follow each alert's own timing:

- **Scheduled** fires when an alert with a future effective time first covers the site.
- **Started** fires when the alert first takes effect at the site, including an alert that expands into the site.
- **Ended** fires when a previously scheduled or active alert is cancelled or expires. An alert with remaining active coverage at the site keeps going.

**Highest active alert** offers **Started** and **Ended**. Started fires when the alert becomes highest. When the current highest alert ends, its Ended trigger fires and the next-highest active alert fires Started with its original expiry. That promotion has a reason of `fallback`.

In Highest active alert mode, **Fire Ended when a higher-priority alert takes over** is on by default. With it on, a Tornado Warning taking over from a Tornado Watch fires Watch Ended and then Warning Started. Turn it off to fire only Warning Started during that takeover. When a highest alert actually ends, Ended still fires before Started for the next active alert.

Automation templates can read the alert type, reason, incident ID and any available effective times from `trigger.event.data`. Continuations, corrections and ordinary extensions update coverage quietly. The first connection and a reconnect after an expired checkpoint start quietly. When the checkpoint is still valid, WxAlert reconciles changes after a brief disconnect. Incomplete data or a network failure alone cannot trigger Ended.

WxAlert stores the most recent 2,048 delivered incident and lifecycle pairs locally across normal Home Assistant restarts. A repeated feed event does not run an already-delivered lifecycle again. A still-active alert that the gateway selects for catch-up can run if its Started action was missed. Intentional Highest active alert handoffs and manual simulations still run.

### Home Assistant Core logs

WxAlert logs when an enabled alert starts or ends at the installation's site. Home Assistant adds the date and time. Weather warnings log at ERROR, watches at WARNING, and advisories and other alerts at INFO. Manual simulations log at INFO and carry a `[Test]` label. For example, the log might say `A Tornado Warning has been issued for this area.` or `A Tornado Warning has been concluded for this area.`

Home Assistant's default log level includes weather warnings and watches. To also see INFO messages across restarts, set the WxAlert logger in `configuration.yaml` as follows.

```yaml
logger:
  logs:
    custom_components.wxalert.runtime: info
```

On Home Assistant OS, follow the Core logs with `ha core logs --follow` from the Terminal & SSH app. See [Home Assistant Logger](https://www.home-assistant.io/integrations/logger/) for viewing logs and changing the level on a running system.

## Simulation

Use **Test alert** in WxAlert or **WxAlert: Simulate alert** under Developer Tools → Actions (called Services on older releases). Choose an enabled alert type and status. Individual alerts supports Scheduled, Started, and Ended. Highest active alert supports Started and Ended. The test runs the selected mode’s matching automations and carries `simulated: true` in the trigger event. Live alert tracking continues independently of the test.

## Forecast zone data

WxAlert uses a bundled lookup derived from the April 16, 2026 [NWS public forecast zones](https://www.weather.gov/gis/PublicZones) and [coastal marine zones](https://www.weather.gov/gis/MarineZones) to recommend alerts for coastal and Great Lakes locations. Alert delivery uses site coverage and the issuer's alert footprint.

## Compatibility testing

The local release tests use simulated WxAlert responses to verify setup, WebSocket reconnection, site matching, automation triggers, simulation, and alert replay after startup automations are attached.

| Home Assistant | Passed | Skipped |
| --- | ---: | ---: |
| 2026.12.0 | 43 | 0 |
| 2026.10.0 | 43 | 0 |
| 2024.4.1 | 42 | 1 |
| 2023.6.0 | 39 | 4 |

The skipped tests cover features unavailable in the Home Assistant version under test.
