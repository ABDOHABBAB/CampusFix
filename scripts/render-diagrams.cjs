const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require(process.env.CAMPUSFIX_PLAYWRIGHT || "playwright");

async function render() {
  const dir = "docs/diagrams";
  const browser = await chromium.launch({ executablePath: process.env.CAMPUSFIX_BROWSER, args: ["--no-sandbox"] });
  try {
    const page = await browser.newPage({ viewport: { width: 2600, height: 2200 }, deviceScaleFactor: 1 });
    await page.setContent('<main id="diagram" style="display:inline-block;padding:24px;background:white"></main>');
    await page.addScriptTag({ path: path.resolve(process.env.CAMPUSFIX_MERMAID) });
    await page.evaluate(() => mermaid.initialize({ startOnLoad: false, theme: "neutral",
      flowchart: { useMaxWidth: false }, class: { useMaxWidth: false }, er: { useMaxWidth: false },
      sequence: { useMaxWidth: false }, state: { useMaxWidth: false } }));
    const output = path.join(dir, "rendered");
    fs.mkdirSync(output, { recursive: true });
    for (const file of fs.readdirSync(dir).filter(name => name.endsWith(".mmd"))) {
      const source = fs.readFileSync(path.join(dir, file), "utf-8");
      const svg = await page.evaluate(async ([name, content]) => {
        const result = await mermaid.render(name, content);
        document.querySelector("#diagram").innerHTML = result.svg;
        return result.svg;
      }, ["campus-" + path.parse(file).name, source]);
      fs.writeFileSync(path.join(output, file.replace(".mmd", ".svg")), svg);
      await page.locator("#diagram").screenshot({ path: path.join(output, file.replace(".mmd", ".png")) });
    }
  } finally {
    await browser.close();
  }
}

render().catch(error => { console.error(error); process.exitCode = 1; });
