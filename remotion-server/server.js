import express from "express";
import os from "node:os";
import path from "node:path";
import fs from "node:fs/promises";
import { timingSafeEqual } from "node:crypto";
import { bundle } from "@remotion/bundler";
import { selectComposition, renderMedia } from "@remotion/renderer";

const app = express();
app.use(express.json({ limit: "1mb" }));

const PORT = Number(process.env.PORT || 10000);
const OUT = process.env.RENDER_DIR || os.tmpdir();
const BROWSER = process.env.PUPPETEER_EXECUTABLE_PATH || "/usr/bin/chromium";
const API_TOKEN = process.env.RENDER_API_TOKEN || "";
let serveUrlPromise;
let rendering = false;

const tokenMatches = (received) => {
  if (!API_TOKEN || !received) return false;
  const a = Buffer.from(API_TOKEN);
  const b = Buffer.from(received);
  return a.length === b.length && timingSafeEqual(a, b);
};

app.get("/", (_req, res) => res.json({
  ok: true,
  service: "Remotion Render API",
  endpoints: ["GET /health", "GET /status", "POST /render"]
}));
app.get("/health", (_req, res) => res.json({ ok: true, service: "remotion-render-server" }));
app.get("/status", (_req, res) => res.json({ ok: true, rendering, renderer: "Remotion 4" }));

app.get("/demo-status", async (_req, res) => {
  try {
    const file = path.join(OUT, "remotion-smoke-demo.mp4");
    const stat = await fs.stat(file);
    return res.json({ ok: true, ready: stat.size > 10000, file: "/demo.mp4", bytes: stat.size });
  } catch {
    return res.status(202).json({ ok: true, ready: false, rendering, message: "Smoke render is not ready yet" });
  }
});
app.get("/demo.mp4", async (_req, res) => {
  const file = path.join(OUT, "remotion-smoke-demo.mp4");
  try {
    await fs.access(file);
    return res.type("mp4").sendFile(file);
  } catch {
    return res.status(404).json({ ok: false, error: "Demo render is not ready yet" });
  }
});

app.post("/render", async (req, res) => {
  const authorization = req.get("authorization") || "";
  const receivedToken = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  if (!tokenMatches(receivedToken)) {
    return res.status(401).json({ ok: false, error: "Missing or invalid API token" });
  }
  if (rendering) return res.status(409).json({ ok: false, error: "A render is already running" });

  const {
    title = "Hello from Remotion",
    subtitle = "Your render server is ready",
    background = "#101827",
    width = 1080,
    height = 1920,
    fps = 30,
    durationInFrames = 150
  } = req.body || {};

  if (
    typeof title !== "string" || title.length > 120 ||
    typeof subtitle !== "string" || subtitle.length > 240 ||
    typeof background !== "string" || !/^#[0-9a-fA-F]{6}$/.test(background) ||
    !Number.isInteger(width) || !Number.isInteger(height) ||
    !Number.isInteger(fps) || !Number.isInteger(durationInFrames) ||
    width < 16 || height < 16 || width > 1920 || height > 1920 ||
    fps < 1 || fps > 60 || durationInFrames < 1 || durationInFrames > 1800
  ) {
    return res.status(400).json({ ok: false, error: "Invalid render settings. Max duration is 60 seconds; dimensions max 1920px." });
  }

  rendering = true;
  const started = Date.now();
  const file = `remotion-${Date.now()}.mp4`;
  const outputLocation = path.join(OUT, file);
  const inputProps = { title, subtitle, background };
  const chromiumOptions = { flags: { "no-sandbox": true, "disable-setuid-sandbox": true } };

  try {
    await fs.mkdir(OUT, { recursive: true });
    serveUrlPromise ||= bundle({ entryPoint: path.join(process.cwd(), "src/index.jsx"), onProgress: (progress) => console.log("WEBPACK_BUNDLE_PROGRESS", progress) });
    const serveUrl = await serveUrlPromise;

    const composition = await selectComposition({
      serveUrl,
      id: "Main",
      inputProps,
      browserExecutable: BROWSER,
      chromiumOptions
    });

    await renderMedia({
      composition: { ...composition, width, height, fps, durationInFrames },
      serveUrl,
      codec: "h264",
      outputLocation,
      inputProps,
      browserExecutable: BROWSER,
      chromiumOptions,
      logLevel: "info"
    });

    await new Promise((resolve, reject) => {
      res.download(outputLocation, file, (error) => error ? reject(error) : resolve());
    });
  } catch (error) {
    console.error("Render failed:", error);
    if (!res.headersSent) res.status(500).json({ ok: false, error: error?.message || "Render failed" });
    else res.destroy(error);
  } finally {
    await fs.rm(outputLocation, { force: true }).catch(() => {});
    rendering = false;
    console.log("Render completed in ms:", Date.now() - started);
  }
});

async function createSmokeDemo() {
  const outputLocation = path.join(OUT, "remotion-smoke-demo.mp4");
  try {
    await fs.access(outputLocation);
    console.log("SMOKE_RENDER_ALREADY_PRESENT");
    return;
  } catch {}
  if (rendering) return;
  rendering = true;
  console.log("SMOKE_RENDER_START");
  try {
    await fs.mkdir(OUT, { recursive: true });
    const serveUrl = await (serveUrlPromise ||= bundle({ entryPoint: path.join(process.cwd(), "src/index.jsx"), onProgress: (progress) => console.log("WEBPACK_BUNDLE_PROGRESS", progress) }));
    console.log("SMOKE_BUNDLE_READY");
    const inputProps = {
      title: "REMOTION IS WORKING",
      subtitle: "1080 x 1920  |  MP4 RENDER TEST",
      background: "#101827"
    };
    const chromiumOptions = { flags: { "no-sandbox": true, "disable-setuid-sandbox": true } };
    const composition = await selectComposition({
      serveUrl,
      id: "Main",
      inputProps,
      browserExecutable: BROWSER,
      chromiumOptions
    });
    console.log("SMOKE_COMPOSITION_READY");
    console.log("SMOKE_RENDER_MEDIA_START");
    await renderMedia({
      composition: { ...composition, width: 1080, height: 1920, fps: 30, durationInFrames: 90 },
      serveUrl,
      codec: "h264",
      outputLocation,
      inputProps,
      browserExecutable: BROWSER,
      chromiumOptions,
      logLevel: "info"
    });
    const stat = await fs.stat(outputLocation);
    console.log("SMOKE_RENDER_OK", JSON.stringify({ bytes: stat.size, width: 1080, height: 1920, fps: 30, frames: 90 }));
  } catch (error) {
    console.error("SMOKE_RENDER_FAILED", error);
    await fs.rm(outputLocation, { force: true }).catch(() => {});
  } finally {
    rendering = false;
  }
}

app.listen(PORT, "0.0.0.0", () => {
  console.log(`Remotion API listening on ${PORT}`);
  console.log("GENERATE_DEMO: startup render is enabled");
  void createSmokeDemo();
});
