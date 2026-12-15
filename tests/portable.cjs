// Compile the example, approve the reviewed bytes, then use the *same ZIP* under
// three isolated web roots. Never serve the review, source, or private draft.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {execFileSync, spawn, spawnSync} = require('node:child_process');
const {pathToFileURL} = require('node:url');
const fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const root=path.resolve(__dirname,'..'), scratch=fs.mkdtempSync(path.join(os.tmpdir(),'site-test-'));
const loc=(...parts)=>path.join(scratch,...parts);
const cli=(name,...args)=>JSON.parse(execFileSync('python3',[path.join(root,'scripts',name+'.py'),...args],{encoding:'utf8'}));
const servers=[];
function serve(folder) {
  const server=spawn('python3',['-u','-m','http.server','0','--bind','127.0.0.1','--directory',folder]);
  servers.push(server);
  return new Promise((resolve,reject) => {
    server.on('error',reject);
    server.on('exit',()=>reject(new Error('local server did not start')));
    server.stdout.once('data',s=>resolve('http://127.0.0.1:'+String(s).match(/port (\d+)/)[1]));
  });
}
(async()=>{
  let browser;
  try {
    const site=loc('workshop');
    fs.cpSync(path.join(root,'examples/workshop'),site,{recursive:true});
    fs.writeFileSync(loc('workshop','internal-notes.html'),'not for the public');
    const args=[site,'--project','tea','--json'];
    const strict=spawnSync('python3',[path.join(root,'scripts/pages.py'),...args],{encoding:'utf8'});
    assert.equal(strict.status,1);
    assert.equal(JSON.parse(strict.stdout).status,'blocked');
    const first=cli('pages',...args,'--portable','--out',loc('v1'));
    assert.equal(first.edits.length,7);
    assert.equal(first.files.length,4);
    fs.appendFileSync(loc('workshop','assets','theme.css'),'body{color:rgb(34,34,99)}');
    const second=cli('pages',...args,'--portable','--out',loc('v2'),'--compare',loc('v1','manifest.json'));
    assert.deepEqual(second.delta.changed,['assets/theme.css']);
    assert.deepEqual(second.delta.review_pages,['agenda/index.html','index.html']);
    browser=await chromium.launch({executablePath:process.env.CHROMIUM || undefined});
    const page=await browser.newPage({viewport:{width:360,height:812}});
    page.setDefaultTimeout(6000);
    const remote=[], problems=[];
    page.on('request',r=>{if(!/^(file:|http:\/\/127\.0\.0\.1:)/.test(r.url())) remote.push(r.url())});
    page.on('response',r=>{if(r.status()>=400) problems.push(r.url())});
    page.on('pageerror',e=>problems.push(String(e)));
    await page.goto(pathToFileURL(loc('v2','review.html')).href);
    assert.match(await page.innerText('body'),/建议重点复测 · 2/);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const digest=await page.locator('#fingerprint').innerText();
    assert.equal(digest,second.fingerprint);
    if(process.env.PACKET_PNG) await page.screenshot({path:process.env.PACKET_PNG,fullPage:true});
    const receipt=cli('bundle',loc('v2'),'--out',loc('site.zip'),'--expect',digest);
    assert.equal(receipt.uploaded,false);
    assert.equal(receipt.files,4);
    console.log('PASS scenario 1: strict blocked → 7 changes → v2 shared CSS flags both pages → 360px review → fingerprint → 4-file ZIP');
    for(const [n,prefix] of ['', 'tea/', 'moved/workshop/'].entries()) {
      const folder=loc('public'+n);
      execFileSync('python3',['-m','zipfile','-e',loc('site.zip'),path.join(folder,prefix)]);
      const base=await serve(folder)+'/'+prefix;
      for(const width of [360,1240]) {
        await page.setViewportSize({width,height:820});
        await page.goto(base);
        for (const step of ['','agenda/#delivery']) {
          assert.equal(page.url(),base+step);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
          assert.equal(await page.locator('header img').evaluate(e=>e.naturalWidth),48);
          assert.equal(await page.locator('body').evaluate(e=>getComputedStyle(e).color),'rgb(34, 34, 99)');
          const paint=await page.locator('main').evaluate(e=>getComputedStyle(e).backgroundImage);
          assert.ok(paint.includes(base+'assets/mark.svg'));
          if (step) assert.match(await page.innerText(':target'),/带走网站包/);
          if(process.env.SITE_PNG && width===1240 && n===1 && !step) await page.screenshot({path:process.env.SITE_PNG});
          await page.locator('a').click();
        }
        assert.equal(page.url(),base);
      }
      for (const name of ['internal-notes.html','review.html','manifest.json'])
        assert.equal((await page.request.get(base+name)).status(),404);
    }
    assert.deepEqual(problems,[]);
    assert.deepEqual(remote,[]);
    console.log('PASS scenario 2: same ZIP at /, /tea/, /moved/workshop/ × 360 and 1240px → images, CSS, agenda anchor and home; no remote requests, no drafts');
  } finally {
    if(browser) await browser.close();
    for(const server of servers) server.kill();
    fs.rmSync(scratch,{recursive:true,force:true});
  }
})().catch(err=>{console.error(err);process.exitCode=1});
