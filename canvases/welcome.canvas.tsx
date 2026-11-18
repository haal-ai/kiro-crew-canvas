import { H1, Text, Card, CardHeader, CardBody, Table, Stat, Pill, Callout, Row, Stack, Divider, useCanvasState, useHostTheme } from "crew/canvas"

export default function Demo() {
  const t = useHostTheme()
  const [count, setCount] = useCanvasState("clicks", 0)
  const rows = [
    { part: "Component surface", how: "crew/canvas — 22 primitives defined in ui/index.mjs", where: "this app" },
    { part: "TSX compile", how: "esbuild-wasm, in your browser", where: "the canvas frame" },
    { part: "Render", how: "React mounted in a sandboxed iframe", where: "the canvas frame" },
    { part: "Interaction state", how: "useCanvasState — a JSON sidecar on disk", where: "the app backend" },
    { part: "Theme", how: "follows the dashboard, or forced dark / light", where: "the panel header" },
  ]
  return (
    <Stack gap={14}>
      <H1>Canvas is live</H1>
      <Text tone="muted">
        One self-contained React file, compiled in your browser and mounted beside the chat.
        Every component it imports is defined in this app — nothing is downloaded at render time
        except React and the compiler itself.
      </Text>

      <Row gap={16}>
        <Stat label="Interactive state" value={String(count)} />
        <button
          onClick={() => setCount(count + 1)}
          style={{ alignSelf: "end", background: t.accent.control, color: t.text.onAccent, border: "none", padding: "6px 14px", borderRadius: 9999, fontSize: 12, cursor: "pointer" }}
        >
          Click ({count})
        </button>
      </Row>
      <Callout>State survives a reload — click a few times, then reopen this canvas.</Callout>

      <Divider />

      <Card>
        <CardHeader>
          How a canvas runs <Pill>no build step</Pill>
        </CardHeader>
        <CardBody>
          <Table
            columns={[
              { key: "part", header: "Part" },
              { key: "how", header: "How it works" },
              { key: "where", header: "Lives in", align: "right" },
            ]}
            rows={rows}
          />
        </CardBody>
      </Card>
    </Stack>
  )
}
