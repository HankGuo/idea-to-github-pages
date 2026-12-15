// Optional browser test. Supply playwright via NODE_PATH or a local dev install.
const { chromium } = require('playwright');
const fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const {execFileSync, spawn} = require('node:child_process');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'project-pages-'));
  let server, browser;
  try {
    const site = path.join(dir,'site'), packet = path.join(dir,'check');
    fs.mkdirSync(site);
    fs.writeFileSync(path.join(site,'index.html'), '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="./theme.css"><a href="./details.html#book">View offer</a>');
    fs.writeFileSync(path.join(site,'theme.css'),'a{color:rgb(20,85,53)}');
    fs.writeFileSync(path.join(site,'details.html'),'<h1 id="book">Book a session</h1>');
    fs.writeFileSync(path.join(site,'notes.html'),'private');
    execFileSync('python3',[path.resolve(__dirname,'../scripts/pages.py'),site,'--project','tea','--out',packet]);
    browser = await chromium.launch({executablePath:process.env.CHROMIUM || undefined});
    const page = await browser.newPage({viewport: {width:390,height:820}});
    await page.goto(pathToFileURL(path.join(packet,'review.html')).href);
    assert.equal(await page.locator('h1').innerText(),'等待人工确认');
    assert.equal(await page.locator('section').filter({hasText:'静态引用'}).locator('li').count(),3);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if (process.env.PREVIEW_PNG) await page.screenshot({path:process.env.PREVIEW_PNG});
    server = spawn('python3',['-u','-m','http.server','0','--bind','127.0.0.1','--directory',path.join(packet,'preview')]);
    const port = await new Promise((resolve,reject)=>{
      server.on('exit',()=>reject(new Error('preview failed')));
      server.stdout.once('data',d=>resolve(String(d).match(/port (\d+)/)[1]));
    });
    const base = 'http://127.0.0.1:'+port+'/tea/';
    await page.goto(base);
    assert.equal(await page.locator('a').evaluate(a=>getComputedStyle(a).color),'rgb(20, 85, 53)');
    await page.locator('a').click();
    assert.equal(await page.locator('h1:target').innerText(),'Book a session');
    assert.equal((await page.request.get(base+'notes.html')).status(),404);
    console.log('PASS: mobile review → local /tea/ → CSS → linked page → private notes omitted');
  } finally {
    if(server) server.kill();
    if(browser) await browser.close();
    fs.rmSync(dir,{recursive:true,force:true});
  }
})().catch(err=>{console.error(err);process.exitCode=1});
