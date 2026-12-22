# WxAlert for Home Assistant changelog

## 0.1.1

### Added

- The **Current alerts** sensor exposes `in_warning_state` and `in_watch_state` for enabled alerts active at the installation. Both can be true when a watch and warning overlap.
- Use `nws_color` (hex) and `nws_rgb_color` (a list of three integers) to use the [official NWS hazard map colors](https://www.weather.gov/help-map/) in dashboards, templates, and color-capable lights. The sensor reports the highest-priority active alert's color. Individual alert entries and automation trigger data expose each alert's own color.

### Fixed

- WxAlert remembers recently delivered alert IDs and lifecycle stages across normal Home Assistant restarts, suppressing duplicate automation runs when the feed reconnects. Catch-up can still run an eligible missed alert. Intentional Highest active alert handoffs and manual tests continue to work.

### Upgrading

- Existing automations, selected alert types, and automation mode carry forward. The new sensor attributes are available after Home Assistant loads the updated integration.
