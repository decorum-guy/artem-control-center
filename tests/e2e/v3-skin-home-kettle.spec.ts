import { expect, test } from "@playwright/test";

test("V3 Home packs the next strip below the kettle and keeps both kettle targets", async ({ page }) => {
  test.skip(process.env.VITE_V3_VISUAL_SKIN !== "true" || process.env.VITE_V2_VISUAL_SHELL !== "true", "Requires the V3 Home grid.");
  await page.emulateMedia({ reducedMotion: "reduce" });
  let stale = false;
  await page.route("**/api/v1/snapshot*", async route => {
    const response = await route.fetch();
    const snapshot = await response.json();
    const living = snapshot.services.find((service: { id: string }) => service.id === "living-room-light-strip");
    living.enabled = true;
    snapshot.services.push({
      ...living, id: "bedroom-ble-light-strip", title: "Лента в спальне", actions: [],
      data: { provider: "ble", available: false, state: "unknown" }
    });
    if (stale) {
      const kettle = snapshot.services.find((service: { id: string }) => service.id === "kettle");
      Object.assign(kettle, { source: "stale", health: "stale" });
    }
    await route.fulfill({ response, json: snapshot });
  });
  for (const viewport of [{ width: 1280, height: 720 }, { width: 720, height: 1280 }]) {
    await page.setViewportSize(viewport);
    for (stale of [false, true]) {
      await page.goto("/home?scenario=home-climate-healthy");
      const grid = page.getByTestId("home-primary-grid");
      const kettle = grid.getByTestId("kettle-control");
      const next = grid.getByRole("region", { name: viewport.width > viewport.height ? "Лента в спальне" : "Лента в зале" });
      await expect(next).toBeVisible();
      await expect(kettle.locator(".kettle-control__notice")).toHaveCount(stale ? 1 : 0);
      const kettleBox = (await kettle.boundingBox())!;
      const nextBox = (await next.boundingBox())!;
      expect(Math.abs(nextBox.x - kettleBox.x)).toBeLessThan(1);
      const gap = nextBox.y - (kettleBox.y + kettleBox.height);
      expect(gap).toBeGreaterThanOrEqual(10);
      expect(gap).toBeLessThanOrEqual(14);
      const buttons = await kettle.getByRole("button").evaluateAll(elements => elements.map(element => element.getBoundingClientRect().height));
      expect(buttons).toHaveLength(2);
      expect(buttons.every(height => height >= 48)).toBe(true);
    }
  }
});
