// Optional browser regression. All HTTP responses are intercepted synthetic data.
"use strict";
const {chromium} = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const read = file => fs.readFileSync(path.resolve(__dirname, "../..", file), "utf8");
const manifest = JSON.parse(read("tests/fixtures/findings/manifest-1.2.0.json"));
const catalog = JSON.parse(read("etc/module-catalog.json"));
const selectable = catalog.modules.filter(m => m.selectable).map(m => m.name);
const complete = {available:true,ready:true,dependencies:{
  required:["jq","timeout","tar","gzip"].map(name => ({name,available:true})),
  optional:["whatweb","nmap"].map(name => ({name,available:true})),
},capabilities:{platform:{supported:true}, privileges:{raw_socket_available:false}}};
const entries = Array.from({length:10000}, (_,i) => ({
  run_id: i === 6 ? "A".repeat(128) : "BILAN_" + (10000 - i),
  created_at:manifest.created_at, profile:"fast", status:"partial",
  finding_count:2, module_count:6, success_count:1, skipped_count:5,
}));
const preview = Object.fromEntries(["targets","asset_addresses","hostnames","evidence_paths"].map(k =>
  [k,{count:1,values:["Élément fictif"],truncated:false}]));
const snapshot = {
  status:complete, modules:{...catalog,available:true}, state:"ready",
  history:{available:true,runs:[]}, latest:{latest:null},
};
const errors = [], plans = [], details = [];
const images = process.env.AUDIT_SUITE_SCREENSHOTS;
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
function detail(id) {
  const row = entries.find(r => r.run_id === id);
  if (row === entries[1] || row === entries[2]) return {
    found:true, detail_source:"history", run:row,
    detail_error:row === entries[1] ? "manifest_missing" : "invalid_manifest",
  };
  const run = {...manifest, run_id:id};
  if (row === entries[3]) {
    run.summary = {...run.summary,findings:{total_count:0}};
    run.findings = [];
  }
  if (row === entries[4]) {
    run.findings = [run.findings[1]];
    run.summary = {...run.summary,findings:{total_count:1}};
  }
  return {found:true, detail_source:"manifest", run, export_review:preview,
    reports:["private","shareable"].map(kind => ({
      kind, available:true, url:"/api/report?" + new URLSearchParams({kind, run_id:id}),
    }))};
}
(async () => {
  const b = await chromium.launch({channel:process.env.CHROME_CHANNEL || "chrome",
    args:["--disable-background-networking"]});
  try {
    const p = await b.newPage({locale:"fr-FR", colorScheme:"light", serviceWorkers:"block",
      timezoneId:"Europe/Paris", viewport:{width:1366,height:850}});
    p.setDefaultTimeout(5000);
    p.on("pageerror", e => errors.push(e.message));
    await p.route("**/*", async r => {
      const u = new URL(r.request().url()), q = u.searchParams;
      assert.equal(u.origin,"http://127.0.0.1:8765");
      const file = {"/":"index.html","/app.js":"app.js","/styles.css":"styles.css"}[u.pathname];
      if (file) return r.fulfill({body:read("web/" + file),contentType:
        {"index.html":"text/html; charset=utf-8","app.js":"application/javascript; charset=utf-8","styles.css":"text/css"}[file]});
      if (u.pathname === "/api/snapshot") return r.fulfill({json:snapshot});
      if (u.pathname === "/api/plan") {
        const plan = Object.fromEntries(q);
        plans.push(plan);
        if (plan.run_id === "REFUSE") return r.fulfill({status:400,json:{error:"command_failed"}});
        if (plan.run_id === "LENT") await pause(450);
        return r.fulfill({json:{...plan,targets:plan.targets.split(","),
          selected_modules:plan.categories === "all" ? selectable : plan.categories.split(",")}}).catch(() => {});
      }
      if (u.pathname === "/api/run") {
        details.push(q.get("run_id"));
        return r.fulfill({json:detail(q.get("run_id"))});
      }
      if (u.pathname === "/api/history") {
        assert.equal(q.get("cursor"), "PAGE2");
        return r.fulfill({json:{runs:entries.slice(50,100), has_more:false}});
      }
      throw Error("Unexpected request " + u.pathname);
    });
    const text = sel => p.locator(sel).innerText();
    const seen = async (sel,s) => p.locator(sel).filter({hasText:s}).first().waitFor();
    const shot = async name => {
      if (images) {
        fs.mkdirSync(images,{recursive:true});
        await p.screenshot({path:path.join(images, name + ".png"),fullPage:true});
      }
    };
    await p.goto("http://127.0.0.1:8765/");
    await seen("#base-summary","Socle présent");
    await shot("01-Accueil");
    await p.click("#sample");
    await seen("#example-run","Sauvegarde à vérifier");
    await p.click("#example-run .finding summary");
    await shot("02-Exemple");
    await p.click("nav a[href='#preparer']");
    await p.click("#preview");
    assert.equal(await p.evaluate(() => document.activeElement.id),"plan-targets");
    await p.fill("#plan-targets","127.0.0.1, 127.0.0.2");
    await p.click("#preview");
    assert.equal(plans.length,0);
    await seen("#modules-error","Cochez");
    assert.equal(await p.locator(".option input:visible").count(),6);
    await p.locator("#module-options input").first().check();
    await p.click("#preview");
    await seen("#plan-heading","2 cibles");
    assert.equal(plans[0].categories,selectable[0]);
    assert.equal(plans[0].run_id,undefined);
    await p.fill("#plan-name","REFUSE");
    await p.click("#preview");
    await seen("#plan-hint","refusé");
    await p.click("#refresh");
    await seen("#status","actualisées");
    assert.equal(await p.locator("#module-options input:checked").count(),1);
    await p.fill("#plan-name","LENT");
    await p.click("#preview");
    await p.fill("#plan-name","RAPIDE");
    await p.selectOption("#plan-categories-mode","all");
    await p.click("#preview");
    await seen("#plan-summary","RAPIDE");
    await pause(520);
    assert.match(await text("#plan-summary"),/RAPIDE/);
    assert.equal(plans.at(-1).categories,"all");
    await shot("03-Apercu");
    snapshot.status = {...complete,ready:false, dependencies:{required:[{name:"jq",available:false}],optional:[]}};
    snapshot.history = {available:true,runs:entries.slice(0,50),next_cursor:"PAGE2",has_more:true,
      degraded:true,error_count:3,degradation:{invalid_run_id_count:1}};
    snapshot.latest.latest = entries[0];
    snapshot.state = "blocked";
    await p.click("nav a[href='#accueil']");
    await p.click("#refresh");
    await seen("#base-summary","Socle à vérifier");
    assert.equal(details.length,0);
    await p.click("#last");
    await seen("#run-detail","5,3 sur 10");
    assert.equal(await p.locator(".history-item").count(),50);
    await seen("#results-alert","1 identifiant");
    assert.equal(await p.locator(".report-link[href]").count(),0);
    assert.equal(await p.locator("#export-review-confirm").isVisible(),false);
    await p.click(".sensitive-preview summary");
    await p.check("#export-review-confirm");
    assert.equal(await p.locator(".report-link[href]").count(),2);
    await p.click(".sensitive-preview summary");
    const list = p.locator(".history-item");
    const first = await list.first().elementHandle();
    for (const [i,msg] of [[1,"absente"],[2,"illisible"],[3,"Aucun constat enregistré"],[4,"Aucune action prioritaire"]]) {
      await list.nth(i).focus();
      await p.keyboard.press("Enter");
      await seen("#run-detail",msg);
      assert.equal(await list.nth(i).evaluate(e => e === document.activeElement),true);
      if (i < 3) assert.match(await text("#run-detail"),/2 constats enregistrés/);
    }
    await p.keyboard.press("Tab");
    assert.equal(await list.nth(5).evaluate(e => e === document.activeElement),true);
    await p.click("#more");
    await list.nth(99).waitFor();
    assert.equal(await first.evaluate(e => e.isConnected),true);
    const timings = await p.evaluate(() => {
      const rows = [...document.querySelectorAll(".history-item")];
      return Array.from({length:30},(_,i) => {
        const start = performance.now();
        rows[i].click();
        void rows[i].offsetHeight;
        return performance.now() - start;
      }).sort((a,b) => a-b);
    });
    assert.ok(timings[28] < 50);
    await list.nth(6).click();
    await seen("#run-detail","A".repeat(128));
    for (const width of [320,390,768,1366]) {
      await p.setViewportSize({width,height:840});
      await p.emulateMedia({colorScheme:width === 390 ? "dark" : "light"});
      for (const section of ["resultats","installation","preparer","accueil","exemple"]) {
        await p.evaluate(s => {location.hash = s;}, section);
        await p.locator("#"+section).waitFor();
        const size = await p.evaluate(() => document.documentElement.scrollWidth);
        assert.equal(size,width,section + " overflow at " + width);
        if (width === 390 && section === "exemple") await shot("04-Mobile");
      }
    }
    snapshot.status = {available:false};
    snapshot.history = {available:false,runs:[]};
    snapshot.modules.available = false;
    await p.click("#refresh");
    await p.click("nav a[href='#accueil']");
    await seen("#base-summary","indisponible");
    await seen("#history-summary","indisponible");
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({chrome:b.version(),plans:plans.length,widths:[320,390,768,1366],
      pageSize:50,selectionP95:timings[28],errors}));
  } finally { await b.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
