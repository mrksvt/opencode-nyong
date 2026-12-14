#!/usr/bin/env node
/**
 * Screenshot a page at the design frame's CSS size, for `compare_design`.
 *
 * Usage:
 *   node shot.mjs --url http://localhost:3000/ --width 1440 --height 900 --out /tmp/shot.png
 *   node shot.mjs --url … --width 390 --height 844 --out … --wait 800 --full-page
 *   node shot.mjs --url … --width 1440 --height 900 --out … --selector "#main"
 *
 * Prints one JSON line: {out, width, height, mode, bytes}.
 * Requires a browser: either the `playwright` package resolvable from the current project,
 * or the Playwright CLI (`npx playwright`), which is used as a fallback.
 */

import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

function parseArgs(argv) {
  const args = { wait: 300, dpr: 1, fullPage: false, selector: null };
  for (let i = 0; i < argv.length; i += 1) {
    const flag = argv[i];
    const value = () => {
      i += 1;
      if (i >= argv.length) throw new Error(`${flag} needs a value`);
      return argv[i];
    };
    switch (flag) {
      case "--url": args.url = value(); break;
      case "--width": args.width = Number(value()); break;
      case "--height": args.height = Number(value()); break;
      case "--out": args.out = value(); break;
      case "--wait": args.wait = Number(value()); break;
      case "--dpr": args.dpr = Number(value()); break;
      case "--selector": args.selector = value(); break;
      case "--full-page": args.fullPage = true; break;
      case "-h":
      case "--help":
        console.log(fs.readFileSync(new URL(import.meta.url), "utf8").split("\n").slice(2, 12).join("\n"));
        process.exit(0);
        break;
      default:
        throw new Error(`unknown flag: ${flag}`);
    }
  }
  if (!args.url || !args.out) throw new Error("--url and --out are required");
  args.width = args.width || 1440;
  args.height = args.height || 900;
  return args;
}

function resolvePlaywright() {
  const require = createRequire(import.meta.url);
  const roots = [process.cwd(), path.dirname(process.cwd()), "/home/mrksvt/Documents/Kuliah/RPL"];
  const candidates = ["playwright", "playwright-core", "@playwright/test"];
  for (const name of candidates) {
    try {
      return require.resolve(name);
    } catch {
      /* keep looking */
    }
    for (const root of roots) {
      try {
        return require.resolve(name, { paths: [root] });
      } catch {
        /* keep looking */
      }
    }
  }
  return null;
}

async function shootWithModule(args, modulePath) {
  const { chromium } = await import(modulePath.startsWith("/") ? `file://${modulePath}` : modulePath);
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({
      viewport: { width: args.width, height: args.height },
      deviceScaleFactor: args.dpr,
    });
    const page = await context.newPage();
    await page.goto(args.url, { waitUntil: "networkidle", timeout: 60_000 }).catch(() =>
      page.goto(args.url, { waitUntil: "load", timeout: 60_000 }),
    );
    if (args.wait) await page.waitForTimeout(args.wait);
    const target = args.selector ? page.locator(args.selector) : page;
    await target.screenshot({ path: args.out, fullPage: args.fullPage });
  } finally {
    await browser.close();
  }
  return "module";
}

function shootWithCli(args) {
  const cli = ["--yes", "playwright", "screenshot", `--viewport-size=${args.width},${args.height}`];
  if (args.fullPage) cli.push("--full-page");
  if (args.wait) cli.push(`--wait-for-timeout=${args.wait}`);
  if (args.selector) cli.push(`--wait-for-selector=${args.selector}`);
  cli.push(args.url, args.out);
  execFileSync("npx", cli, { stdio: ["ignore", "ignore", "inherit"], timeout: 180_000 });
  return "cli";
}

const args = parseArgs(process.argv.slice(2));
fs.mkdirSync(path.dirname(path.resolve(args.out)), { recursive: true });

const modulePath = resolvePlaywright();
const mode = modulePath ? await shootWithModule(args, modulePath) : shootWithCli(args);
const bytes = fs.statSync(args.out).size;
if (bytes === 0) throw new Error(`empty screenshot: ${args.out}`);
console.log(JSON.stringify({ out: args.out, width: args.width, height: args.height, mode, bytes }));
