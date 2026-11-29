# Wall-display view

A read-only view of one shared canvas for screens that have no dashboard session,
such as a team wall display or a kiosk browser.

Set `CANVAS_DISPLAY_KEY` in the gateway environment to the key your displays use,
restart the gateway, and point the display at
`GET /api/apps/canvas/display/<name>?key=<key>`. A signed-in user needs no key.

The JSON response has `name`, `source`, `data` (saved interaction state or `null`)
and `refreshedAt`, sent with `Cache-Control: no-store`. Only shared canvases are
served: account-owned (`account~`) canvases return 404, and names go through the
same containment check as every other Canvas route. There is no write route.
