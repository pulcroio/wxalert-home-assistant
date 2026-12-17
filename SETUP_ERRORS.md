# WxAlert setup error codes

The Home Assistant integration shows these codes during account pairing and subscriber key setup starting with version 0.1.6. Include the code, local time and time zone, Home Assistant version, integration version, and setup step when contacting support. Keep pairing codes, subscriber keys, installation proofs, and activation links private.

| Code | Meaning | What to check |
| --- | --- | --- |
| `WXA-101` | Home Assistant could not resolve the WxAlert hostname. | Check the DNS server configured for Home Assistant and resolve `api.wxalert.pulcro.io` from its network. |
| `WXA-102` | HTTPS negotiation or certificate verification failed. | Check the system clock, trusted certificates and any HTTPS inspection between Home Assistant and WxAlert. |
| `WXA-103` | The HTTPS request timed out. | Retry and record the time if it repeats. Check whether the activation page and approval endpoint are reachable from Home Assistant. |
| `WXA-104` | The connection could not open or dropped before the response finished. | Check outbound TCP port 443, the Home Assistant network, and any firewall or proxy. |
| `WXA-105` | The gateway returned HTTP 502 or 504. | Retry. If it persists, send the time to WxAlert support so it can check upstream gateway logs. |
| `WXA-106` | The setup service returned HTTP 503. | Retry shortly and report repeated failures to WxAlert support. |
| `WXA-107` | The server rate-limited the request with HTTP 429. | Wait at least 30 seconds before another manual attempt. |
| `WXA-108` | The successful HTTP response could not be decoded or did not contain the required setup fields. | Report the code and the setup step to WxAlert support. |
| `WXA-109` | The endpoint returned an unexpected HTTP status, such as a redirect. | Check any captive portal or proxy. Share the HTTP status if available. |
| `WXA-110` | The server returned another HTTP 5xx error. | Share the failure time and the HTTP status if available. |
| `WXA-201` | The subscriber key or installation proof could not be verified. | If entering a key, verify that it is a WxAlert subscriber key. For account setup, reopen the flow and contact support if the error repeats. |
| `WXA-202` | The installation has no active entitlement or lacks access. | Confirm that WxAlert approved the installation and that its entitlement is active. |
| `WXA-203` | The setup endpoint was unavailable at this URL and returned HTTP 404. | Confirm that the integration is current. Report repeated failures to support. |
| `WXA-204` | The key is already in use by another installation. | Release the previous installation from the WxAlert account before setting up the new one. |
| `WXA-205` | The pairing or credential expired. | Reopen account setup for a fresh pairing code, or verify the subscriber key. |
| `WXA-206` | WxAlert declined the access request. | Contact WxAlert support about the request. |
| `WXA-207` | In version 0.1.6, the automatic approval check reached its time limit. | Select **Next** after approval, or upgrade for continued checks while the window is open. |

Waiting for account sign-in or manual approval is a normal setup status. IPv6 is optional. An IPv4-only installation can check connectivity with `curl -4`; an IPv6-only probe failing on that LAN is expected.

Starting with 0.1.9, the automatic approval window keeps the same instructions visible until approval or a terminal error. Temporary failures are recorded with their support code in **Settings → System → Logs**. Approval checks run every five seconds when the service is reachable, back off up to one minute during temporary failures, and wait at least 30 seconds after a rate limit. Closing the window stops checks.

To capture an unexpected HTTP status, use Home Assistant debug logging for `custom_components.wxalert.setup_api` while reproducing setup. The integration records the setup route and HTTP status without logging request headers, body, or credentials.
