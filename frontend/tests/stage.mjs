// Run only with the disposable PostgreSQL workspace fixture.
import { randomUUID } from 'node:crypto';
import { chromium } from '@playwright/test';
const origin = process.env.DRILL_ORIGIN || 'http://127.0.0.1:47591';
if (!/^http:\/\/127\.0\.0\.1:4759[12]$/.test(origin) || process.env.COOP_DISPOSABLE !== 'yes')
  throw Error('Requires disposable workspace');

const browser = await chromium.launch({ channel: 'chrome' });
const errors = [];
try {
  const page = await browser.newPage();
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + new URL(r.url()).pathname);
  });
  await page.goto(origin + '/login');
  await page.fill('#username', 'admin');
  await page.fill('#password', process.env.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.waitForURL('**/dashboard', { timeout: 8000 });
  const auth = await page.evaluate(() => sessionStorage.getItem('coop_token'));
  const request = async (method, path, params = {}, allowed = [200, 201]) => {
    const result = await page.request.fetch(origin + '/api/v1/' + path, {
      method,
      headers: { Authorization: 'Bearer ' + auth },
      ...params,
    });
    if (!allowed.includes(result.status()))
      throw Error(path + ' ' + result.status() + ' ' + (await result.text()).slice(0, 320));
    return result;
  };
  const post = async (path, data) => (await request('POST', path, { data })).json();
  const id = Date.now().toString();
  const date = '2026-12-17';
  const bank = await post('bank/accounts', {
    account_number: id,
    bank_name: 'Stage Bank',
    account_holder: 'Test Cooperative',
    branch: 'Central',
  });
  const file = {
    name: 'credits.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from('date,reference,amount\n' + date + ',DRILL' + id + ',350.00\n'),
  };
  const batch = await (
    await request('POST', 'bank/batches/upload', { multipart: { bank_account_id: bank.id, file } })
  ).json();
  const suggestions = await post('bank/batches/' + batch.id + '/match');
  if (suggestions.length !== 1) throw Error('Bank review');
  await post('bank/imports/'+suggestions[0].line_id+'/park');
  await request('POST','bank/imports/'+suggestions[0].line_id+'/park',{},[409,422]);
  const meeting = await post('governance/meetings', {
    meeting_number: id,
    meeting_date: date,
    meeting_type: 'REGULAR_BOARD',
    location: 'Test hall',
    total_eligible_members: 8,
    members_present_count: 7,
    agenda: 'Invoice review',
    meeting_minutes: 'Reviewed invoice',
    presided_by: 'Test Chair',
  });
  const payload = 'Synthetic minutes ' + id;
  const doc = await (
    await request('POST', 'vault/upload', {
      multipart: {
        entity_type: 'MEETING_MINUTES',
        entity_id: meeting.id,
        file: { name: 'minutes.txt', mimeType: 'text/plain', buffer: Buffer.from(payload) },
      },
    })
  ).json();
  if ((await (await request('GET', 'vault/' + doc.id + '/download')).text()) !== payload)
    throw Error('Vault mismatch');
  const period = 'reviews?period=2026-12';
  const checklist = (await (await request('GET', period)).json()).items.find(
    (t) => t.key === 'close/2026-12/audit',
  );
  const results = await Promise.all(
    [1, 2].map(() =>
      request(
        'PUT',
        period,
        {
          data: {
            key: checklist.key,
            version: checklist.version,
            complete: true,
            evidence: 'vault/' + doc.id,
          },
        },
        [200, 409],
      ),
    ),
  );
  if (results.filter((r) => r.status() === 200).length !== 1) throw Error('Concurrent review conflict');
  const property = await post('properties', { name: 'Stage Centre ' + id, total_units: 1 });
  const unit = await post('properties/' + property.id + '/units', {
    unit_number: '101',
    monthly_rent: '500.00',
  });
  const lease = await post('leases', {
    rental_unit_id: unit.id,
    tenant_name: 'Stage Tenant',
    tenant_phone: '+251900000001',
    monthly_rent: '500.00',
    deposit_amount: '200.00',
    lease_start: date,
  });
  await post('leases/' + lease.id + '/security-deposit', {
    bank_account_id: bank.id,
    payment_date: date,
    bank_reference: 'DEP' + id,
  });
  const invoice = await post(
    'leases/' + lease.id + '/invoices/generate?period_label=2026-12&due_date=' + date,
  );
  const payment = {
    amount: '100.00',
    bank_reference: 'RENT' + id,
    bank_account_id: bank.id,
    payment_date: date,
  };
  const retries = await Promise.all(
    [1, 2].map(() =>
      request('POST', 'leases/invoices/' + invoice.id + '/pay', { data: payment }, [200, 422, 409]),
    ),
  );
  const history = await (await request('GET', 'leases/' + lease.id + '/invoices')).json();
  if (retries.filter((r) => r.status() === 200).length !== 1 || Number(history[0].paid_amount) !== 100)
    throw Error('Duplicate rent payment');
  console.log(
    'Verified bank, vault, review conflict, lease, deposit, invoice and concurrent payment retry',
  );
  const statement = await (await request('GET', 'reports/income-statement')).json();
  if (statement.total_revenue !== '100.00' || statement.daily.length !== 1 ||
      statement.daily[0].date !== date || statement.daily[0].revenue !== '100.00')
    throw Error('Rent receipt must appear once on its posting date');
  await page.getByLabel('Income period').selectOption('7');
  await page.getByLabel('Income period').selectOption('0');
  await page.getByRole('slider', { name: 'Running totals' }).waitFor({ timeout: 10000 });
  await page.getByRole('button', { name: 'View data' }).click();
  await page.locator('.period-table tr').filter({ hasText: date }).filter({ hasText: '100.00' }).waitFor();
  console.log('Verified daily revenue and dashboard data table against rent payment');
  const board = await (await request('GET','executive/report?start='+date+'&end='+date)).json();
  if(!board.balanced || board.summary['Closing cash'] !== '650.00'||board.summary['Net result']!=='100.00')throw Error(JSON.stringify(board.summary));
  const entries=await (await request('GET','executive/entries?account=4020&end='+date)).json();
  const trace=await (await request('GET','executive/trace/'+entries[0].id)).json();
  if(trace.lines.length!==2 || !trace.evidence.length)throw Error('Missing rent trace');
  const state=await (await request('GET','executive/state')).json();
  if(!state.archive.some(a=>a.key.startsWith('Week/'))||!state.archive.some(a=>a.key.startsWith('Month/')))throw Error('Archive worker unavailable');
  await post('executive/propose/'+state.version,{...state.rules,name:'Wanza rehearsal'});
  await page.goto(origin+'/executive',{waitUntil:'networkidle'});
  for(const tab of ['Trace','Exceptions','Members','Settlements','Rules','Simulator']){
    await page.locator('nav.book-nav').getByRole('button',{name:tab,exact:true}).click();
    await page.waitForLoadState('networkidle');
    await page.locator('.board-book .desk-panel').first().waitFor({timeout:6000});
  }
  await page.getByRole('button',{name:'Run scenario'}).click();
  await page.getByText('440400.00',{exact:true}).first().waitFor({timeout:8000});
  console.log('Verified executive tabs, weekly and monthly archives, policy proposal and 12-month simulation')
  await page.goto(origin+'/enterprise',{waitUntil:'networkidle'});
  await page.getByText('650.00',{exact:true}).first().waitFor({timeout:8000});
  for(const name of ['Register','Sites','Replay','Operations','Assignments','Scenarios']){
    await page.locator('nav.book-nav').getByRole('button',{name,exact:true}).click();
  }
  await page.getByRole('button',{name:'Run scenarios',exact:true}).click();
  await page.getByText('Median · ETB',{exact:true}).waitFor({timeout:8000});
  console.log('Verified enterprise cash, navigation and collection scenarios');
  for(const role of ['OFFICER','TREASURER']){
    const username='stage'+role.toLowerCase();
    const password=randomUUID()+'y7!Q';
    await post('users',{username,password,role,full_name:'Stage '+role,email:username+'@example.org'});
    const desk=await browser.newPage();
    desk.setDefaultTimeout(10000);
    await desk.goto(origin+'/login');
    await desk.fill('#username',username);
    await desk.fill('#password',password);
    await desk.getByRole('button',{name:'Sign in',exact:true}).click();
    await desk.waitForURL('**/dashboard');
    await desk.goto(origin+'/enterprise');
    await desk.locator('nav.book-nav').getByRole('button',{name:'Register',exact:true}).click();
    if(role==='OFFICER'){
      await desk.getByText(/Read an invoice/).click();
  const png = await desk.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 800;
    canvas.height = 300;
    const ctx = canvas.getContext('2d')!;
    ctx.fillStyle = 'white';
    ctx.fillRect(0,0,800,300);
    ctx.fillStyle = 'black';
    ctx.font = '48px Arial';
    ctx.fillText('Invoice 765432',50,100);
    ctx.fillText('Total ETB 125.00',50,200);
    return canvas.toDataURL().split(',')[1];
  });
      await desk.getByLabel('Invoice file').setInputFiles({name:'receipt.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
      await desk.waitForFunction(() => document.querySelector('textarea[aria-label="Invoice text"]')?.value.includes('765432'), null, {timeout:30000});
      console.log('Verified local invoice recognition behind nginx');
      await desk.getByLabel('Reference',{exact:true}).fill('OFF-001');
      await desk.fill('input[name=description]','Office supplies');
      await desk.fill('input[name=amount]','25.05');
      await desk.fill('input[name=due]',await desk.locator('input[name=effective]').inputValue());
      await desk.getByRole('button',{name:'Submit',exact:true}).click();
      await desk.locator('summary').filter({hasText:'Pending · Bill OFF-001'}).waitFor();
    }else{
      await desk.locator('summary').filter({hasText:'Pending · Bill OFF-001'}).click();
      await desk.fill('input[name=reason]','Checked invoice and delivery');
      await desk.selectOption('select[name=approve]','true');
      await desk.getByRole('button',{name:'Record decision',exact:true}).click();
      await desk.locator('summary').filter({hasText:'Approved · Bill OFF-001'}).waitFor();
    }
    await desk.close();
  }
  const outlook=await (await request('GET','enterprise/outlook')).json();
  if(outlook.payable!=='25.05'||outlook.headroom!=='624.95')throw Error('Trade ledger mismatch');
  console.log('Verified officer proposal, treasurer approval and cash after obligations');
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 930 });
    await page.evaluate(
      (theme) => localStorage.setItem('coop_theme', theme),
      width === 390 ? 'dark' : 'light',
    );
    for (const slug of 'dashboard executive enterprise members approvals contributions bank-reconciliation properties leases projects expenses funds reports governance audit-logs settings'.split(
      ' ',
    )) {
      await page.goto(origin + '/' + slug, { waitUntil: 'networkidle' });
      const info = await page.evaluate(() => [
        document.querySelector('main h1')?.innerText,
        document.querySelector('main')?.scrollWidth - document.querySelector('main')?.clientWidth,
        document.documentElement.scrollWidth - innerWidth,
      ]);
      console.log(width, slug, info);
      if (!info[0] || info[1] > 2 || info[2] > 2 || new URL(page.url()).pathname !== '/' + slug)
        errors.push(width + ' ' + slug);
      await page.screenshot({ path: '../frontend/test-results/stage/' + width + '-' + slug + '.png' });
    }
  }
} finally {
  await browser.close();
  console.log(errors);
  if (errors.length) process.exitCode = 1;
}
