import assert from "node:assert/strict";
import { chromium } from "playwright";

const site = "https://harder.dev";
const worker = new URL(process.env.PUBLIC_AI_WORKER_URL);
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  let releaseResponse;
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.origin === worker.origin && url.pathname === "/github-releases") {
      releaseResponse = response;
    }
  });
  await page.route("https://www.googletagmanager.com/**", (route) => route.abort());
  for (const [path, heading] of [
    ["/", "Open source projects"],
    ["/open-source", "Featured projects"],
    ["/signals", "Automated release feed"]
  ]) {
    const result = await page.goto(site + path, { waitUntil: "domcontentloaded" });
    assert(result?.ok(), `${path} returned HTTP ${result?.status()}`);
    await page.getByRole("heading", { name: heading, exact: true }).waitFor();
    console.log(`${path} returned HTTP ${result.status()} and rendered "${heading}"`);
  }

  await page.locator(".hybrid-feed").scrollIntoViewIfNeeded();
  const release = page.getByRole("link", { name: "View GitHub release", exact: true }).first();
  await release.waitFor({ timeout: 75_000 });
  assert(releaseResponse?.ok(), `GitHub releases endpoint returned HTTP ${releaseResponse?.status()}`);
  const { items } = await releaseResponse.json();
  const releaseUrls = new Set(
    (items ?? []).filter((item) => item.kind === "github-release").map((item) => item.url)
  );
  assert(releaseUrls.size > 0, "The Worker returned no GitHub releases");
  const href = await release.getAttribute("href");
  assert(releaseUrls.has(href), `Signals rendered an unexpected GitHub release URL: ${href}`);
  console.log(`Signals rendered a current Worker release: ${href}`);
} finally {
  await browser.close();
}
