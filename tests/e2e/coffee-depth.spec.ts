import { test, expect } from "@playwright/test";

test.skip(process.env.VITE_V3_VISUAL_SKIN !== "true" || process.env.VITE_V2_VISUAL_SHELL !== "true"
  || process.env.VITE_OVERVIEW_V2_ENABLED !== "true", "Requires the V3 overview fixture profile");

test("only the ready photo floats and the platform stays fixed", async ({ page }) => {
  test.setTimeout(90000);
  for (const width of [1280, 720]) {
    await page.setViewportSize({ width, height: 2000 - width });
    for (const theme of ["day", "night"]) {
      for (const [scenario, stage, motion] of [
        ["coffee-ready", "ready", "full"], ["coffee-off", "off", "full"],
        ["coffee-warming", "warming", "full"], ["ha-offline-policy-available", "unavailable", "full"],
        ["coffee-ready", "ready", "reduced"], ["coffee-ready", "ready", "battery-saving"]
      ]) {
        await page.goto(`/overview?theme=${theme}&scenario=${scenario}&motion=${motion}`);
        const tile = page.locator(".coffee-panel--overview").first();
        await expect(tile).toHaveAttribute("data-stage", stage);
        const assembly = tile.locator(".cc-coffee-motion");
        await expect(assembly).toBeVisible();
        const floor = tile.locator("canvas.coffee-floor");
        await expect(floor).toHaveAttribute("aria-hidden", "true");
        await expect.poll(() => floor.evaluate((node: HTMLCanvasElement) => {
          const dial = node.parentElement!.querySelector(".cc-coffee-dial")!;
          const ring = dial.querySelector(".cc-gauge-value") ?? dial.querySelector("circle")!;
          const pixel = document.createElement("canvas").getContext("2d")!;
          pixel.fillStyle = getComputedStyle(ring).stroke;
          pixel.fillRect(0, 0, 1, 1);
          const [r, g, b] = pixel.getImageData(0, 0, 1, 1).data;
          const data = node.getContext("2d")!.getImageData(0, 0, node.width, node.height).data;
          let matching = 0;
          for (let i = 0; i < data.length; i += 4) {
            if (data[i + 3] > 35 && Math.max(Math.abs(r - data[i]), Math.abs(g - data[i + 1]), Math.abs(b - data[i + 2])) < 10) matching++;
          }
          return matching;
        })).toBeGreaterThan(100);
        const floats = stage === "ready" && motion === "full";
        const active = () => assembly.evaluate(node => node.getAnimations({ subtree: true })
          .filter(animation => animation instanceof CSSAnimation && animation.animationName === "cc-coffee-float").length);
        await expect.poll(active).toBe(floats ? 1 : 0);
        if (!floats) continue;
        // Measure the idle loop after the one-time phase transition has settled.
        await assembly.evaluate(node => Promise.all(node.getAnimations({ subtree: true })
          .filter(animation => animation instanceof CSSTransition || (animation instanceof CSSAnimation && animation.animationName === "cc-coffee-lift")).map(animation => animation.finished)));
        await page.evaluate(() => document.fonts.ready.then(() => undefined));
        const range = await assembly.evaluate(async node => {
          const image = node.querySelector("img")!;
          const top: number[] = [], base: number[] = [];
          const start = performance.now();
          while (performance.now() - start < 2800) {
            await new Promise(resolve => requestAnimationFrame(resolve));
            top.push(image.getBoundingClientRect().top);
            const box = node.getBoundingClientRect();
            const offset = parseFloat(getComputedStyle(node, "::before").top);
            base.push(box.top + offset * box.height / (node as HTMLElement).offsetHeight);
          }
          return [top, base].map(values => Math.max(...values) - Math.min(...values));
        });
        expect(range[0]).toBeGreaterThan(0.7);
        expect(range[0]).toBeLessThan(5);
        expect(range[1]).toBeLessThan(.1);
        await page.emulateMedia({ reducedMotion: "reduce" });
        await expect.poll(active).toBe(0);
        await page.emulateMedia({ reducedMotion: "no-preference" });
      }
    }
  }
});
