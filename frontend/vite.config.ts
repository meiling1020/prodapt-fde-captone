import { readFileSync } from "node:fs"
import { Agent } from "node:https"
import { defineConfig } from "vite"

// The build needs no keys. Only the loopback development server reads the local certificate.
export default defineConfig(({ command }) => {
  if (command === "build") return {}
  const dir = process.env.COPILOT_TLS_DIR || "../.runtime"
  const cert = readFileSync(dir + "/local.crt")
  const key = readFileSync(dir + "/local.key")
  return {
    server: {
      host: "127.0.0.1", port: 5173, strictPort: true, https: { cert, key },
      cors: false,
      proxy: {
        "/api/": {
          // Preserve Host and Origin so FastAPI checks the same origin the browser sees.
          target: "https://127.0.0.1:" + (process.env.COPILOT_API_PORT || "8765"),
          agent: new Agent({ ca: cert }),
          changeOrigin: false,
          rewrite: (path: string) => path.slice(4),
        },
      },
    },
  }
})
