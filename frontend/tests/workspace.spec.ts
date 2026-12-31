import { test, expect, type Page } from '@playwright/test';

async function signIn(page: Page, role = 'ADMIN') {
  const user = { role, username: 'fixture', full_name: 'Sample User' };
  const daily = Array.from({ length: 30 }, (_, i) => ({
    date: '2026-11-' + String(i + 1).padStart(2, '0'),
    revenue: String([800, 4850, 1960, 0, 1020, 7300, 880, 120, 2890, 5220][i % 10]),
    expense: String([0, 1250, 0, 80, 720, 50, 1850, 900, 0, 420][i % 10]),
  }));
  const responses: Record<string, unknown> = {
    'auth/login': { access_token: 'fixture', user },
    'auth/me': user,
    members: { items: [], total: 0, pages: 0 },
    'reports/income-statement': {
      daily,
      start_date: '2026-11-01',
      end_date: '2026-11-30',
      total_revenue: '75120.00',
      total_expense: '15810.00',
      net_surplus: '59310.00',
    },
    'reports/trial-balance': { is_balanced: false },
    'bank/suspense': [],
    'approvals/requests': [{ current_status: 'PENDING_L1' }],
    expenses: { items: [] },
    funds: ['Operating fund', 'Member savings', 'Capital projects'].map((name, i) => ({
      id: String(i),
      name,
      is_active: true,
      current_balance: ['25200.00', '118200.00', '75410.00'][i],
    })),
    transactions: [
      {
        id: '1',
        entry_date: '2026-12-22',
        source_type: 'CONTRIBUTION',
        description: 'December deposit',
        total_amount: '350.00',
        lines: [
          { id: 'line', account_name: 'Operating income', debit_amount: '0.00', credit_amount: '50.00' },
        ],
      },
    ],
  };
  await page.route('**/api/v1/**', (route) => {
    const key = new URL(route.request().url()).pathname.slice('/api/v1/'.length);
    return key in responses
      ? route.fulfill({ json: responses[key] })
      : route.fulfill({ status: 503, json: {} });
  });
  await page.goto('/login');
  await expect(page.locator('#password')).toHaveValue('');
  await page.locator('#username').fill('fixture');
  await page.locator('#password').fill('fixture');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
}

test('overview, journal inspection and session cleanup', async ({ page }, info) => {
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  await expect(page.getByText('Active members').locator('strong')).toHaveText('0');
  await expect(page.getByText('December deposit')).toBeVisible();
  await page.mouse.move(0, 0);
  await page.screenshot({ animations: 'disabled', path: info.outputPath('overview.png') });
  await page.getByText('December deposit').click();
  await expect(page.getByRole('dialog')).toContainText('Operating income');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Sign Out' }).click();
  await expect(page.locator('#username')).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem('coop_token'))).toBeNull();
});

test('sign-in at desktop and mobile sizes', async ({ page }, info) => {
  await page.goto('/login');
  await expect(page.getByText('Welcome back')).toBeVisible();
  await page.mouse.move(0, 0);
  await page.screenshot({ animations: 'disabled', path: info.outputPath('login.png') });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.mouse.move(0, 0);
  await page.screenshot({ animations: 'disabled', path: info.outputPath('mobile.png') });
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390);
  await page.getByRole('button', { name: 'አማርኛ' }).click();
  await expect(page.getByText('እንኳን ደህና መጡ')).toBeVisible();
});

test('member profile outage never renders sample holdings', async ({ page }) => {
  const directory: string[] = [];
  page.on('request', (r) => {
    if (r.url().includes('/api/v1/members')) directory.push(r.url());
  });
  await signIn(page, 'MEMBER');
  await expect(page.getByText(/Member profile unavailable/)).toBeVisible();
  await expect(page.getByText(/60,000/)).toHaveCount(0);
  expect(directory).toHaveLength(0);
});

test('mobile navigation and account settings', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  await page.getByRole('button', { name: 'Account security' }).click();
  await expect(page.getByRole('dialog')).toContainText('Set up authenticator');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /toggle sidebar/i }).click();
  await expect(page.getByRole('link', { name: 'Members', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('aside')).not.toBeVisible();
});

test('two-step challenge preserves username and accepts a code', async ({ page }) => {
  await page.route('**/api/v1/auth/login', (route) =>
    route.fulfill({ status: 401, json: { detail: { error_code: 'MFA_REQUIRED' } } }),
  );
  await page.goto('/login');
  await page.locator('#username').fill('fixture');
  await page.locator('#password').fill('fixture');
  await page.locator('.enter').click();
  await expect(page.locator('#factor')).toBeFocused();
  await expect(page.locator('#username')).toHaveValue('fixture');
  await page.locator('#factor').fill('123456');
  await page.locator('.enter').click();
  await expect(page.getByRole('alert')).toContainText('Check your code');
});

test('directory export collects all pages and quotes text', async ({ page }) => {
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  const records = Array.from({ length: 101 }, (_, i) => ({
    id: String(i),
    member_number: 'MEM-' + i,
    full_name: 'Test Member ' + i,
    phone: '+251900000001',
    date_joined: '2024-02-01',
    current_share_count: 0,
    current_share_value: '0.00',
    status: 'ACTIVE',
  }));
  const pages: number[] = [];
  await page.route('**/api/v1/members?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const size = Number(params.get('per_page'));
    const number = Number(params.get('page') || 1);
    if (size === 100) pages.push(number);
    return route.fulfill({
      json: {
        items: records.slice((number - 1) * size, number * size),
        page: number,
        pages: Math.ceil(101 / size),
        total: 101,
        per_page: size,
      },
    });
  });
  await page.getByRole('link', { name: 'Members', exact: true }).click();
  await expect(page.getByText('Test Member 0', { exact: true })).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export member directory to CSV' }).click();
  const { readFile } = await import('node:fs/promises');
  const csv = await readFile(await (await download).path(), 'utf8');
  expect(csv).toContain('Test Member 100');
  expect(csv).toContain("'+251900000001");
  expect(pages).toEqual([1, 2]);
});

test('chart supports keyboard, exact amounts, dark mode and phone layout', async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem('coop_theme', 'dark'));
  await signIn(page, 'TREASURER');
  const plot = page.getByRole('slider');
  await expect(plot).toBeVisible();
  await page.mouse.move(0, 0);
  await page.screenshot({ animations: 'disabled', path: info.outputPath('treasury.png') });
  await plot.focus();
  await plot.press('ArrowRight');
  await expect(plot).toHaveAttribute('aria-valuetext', /5,650.00/);
  await page.getByRole('button', { name: 'By period' }).click();
  await page.getByRole('button', { name: 'View data' }).click();
  await expect(page.locator('.period-table')).toContainText('4,850.00');
  await page.getByRole('button', { name: 'View chart' }).click();
  await page.setViewportSize({ width: 390, height: 884 });
  await page.mouse.move(0, 0);
  await page.screenshot({ animations: 'disabled', path: info.outputPath('phone.png') });
  await expect(page.locator('main')).toHaveJSProperty('scrollWidth', 390);
});
test('viewer dashboard only requests permitted registers', async ({ page }) => {
  const restricted: string[] = [];
  page.on('request', (r) => {
    if (/api\/v1\/(reports|transactions|bank|approvals)/.test(r.url())) restricted.push(r.url());
  });
  await signIn(page, 'VIEWER');
  await expect(page.getByText('Operating fund')).toBeVisible();
  await expect(page.getByText('Portfolio overview')).toBeVisible();
  await expect(page.getByRole('slider')).toHaveCount(0);
  expect(restricted).toEqual([]);
});

test('statement drill-down retains the selected range', async ({ page }) => {
  await signIn(page);
  const request = page.waitForRequest((r) =>
    r.url().includes('reports/income-statement?start_date=2026-11-01&end_date=2026-11-30'),
  );
  await page.locator('.plot-foot a').click();
  await request;
  await expect(page.getByText('Statement of Financial Operations', { exact: false })).toBeVisible();
  await expect(page.getByRole('slider')).toBeVisible();
});

for (const [role, heading, firstTask, path] of [
  ['CASHIER', 'Collections desk', 'Unmatched deposits', '/contributions'],
  ['OFFICER', 'Member operations', 'Active members', '/members'],
  ['AUDITOR', 'Audit overview', 'Trial balance', '/audit-logs'],
]) {
  test(role + ' opens with its priority workflow', async ({ page }) => {
    await page.setViewportSize({ width: 1024, height: 768 });
    await signIn(page, role);
    await expect(page.locator('main h1')).toHaveText(heading);
    await expect(page.locator('.operations a').first()).toContainText(firstTask);
    await expect(page.locator('.overview-tools a')).toHaveAttribute('href', path);
    await expect(page.getByRole('slider')).toBeVisible();
    if (role === 'CASHIER')
      await expect(page.locator('.operations a[href="/approvals"]')).toHaveCount(0);
    expect(await page.locator('main').evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
  });
}

test('empty periods and negative balances do not produce misleading charts', async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole('slider')).toBeVisible();
  await page.route('**/api/v1/funds', (route) =>
    route.fulfill({
      json: [
        { id: '1', name: 'Reserve', is_active: true, current_balance: '-12.00' },
        { id: '2', name: 'Operating', is_active: true, current_balance: '95.00' },
      ],
    }),
  );
  await page.route('**/api/v1/reports/income-statement*', (route) =>
    route.fulfill({
      json: { daily: [], total_revenue: '0.00', total_expense: '0.00', net_surplus: '0.00' },
    }),
  );
  await page.getByLabel('Income period').selectOption('7');
  await expect(page.getByText('No revenue or expenses recorded in this period')).toBeVisible();
  await expect(page.locator('.fund-list')).toContainText('Reserve');
  await expect(page.locator('.fund-ring')).toHaveCount(0);
  await expect(page.getByRole('slider')).toHaveCount(0);
});

test('marble finish follows theme and remembers the classic alternative', async ({ page }, info) => {
  await signIn(page);
  await expect(page.getByText('Review imbalance')).toBeVisible();
  const finish = page.getByRole('button', { name: 'Marble finish' });
  const workspace = page.locator('.workspace');
  await expect(finish).toHaveAttribute('aria-pressed', 'true');
  await expect(workspace).toHaveCSS('background-image', /carrara\.webp/);
  await page.getByRole('button', { name: /Switch to Light theme/i }).click();
  await page.getByRole('button', { name: /Switch to Dark theme/i }).click();
  await expect(workspace).toHaveCSS('background-image', /noir\.webp/);
  await page.evaluate(async () => {
    const image = new Image();
    image.src = '/noir.webp';
    await image.decode();
  });
  await page.mouse.move(0, 0);
  await page.screenshot({ animations: 'disabled', path: info.outputPath('overview-dark.png') });
  await finish.click();
  await expect(workspace).toHaveAttribute('data-finish', 'classic');
  await page.reload();
  await expect(finish).toHaveAttribute('aria-pressed', 'false');
  await finish.click();
  for (const width of [320, 360, 390, 768, 1024]) {
    await page.setViewportSize({ width, height: 840 });
    const header = page.locator('header').first();
    expect(await header.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  }
});


test('treasurer reviews a cash line and releases a mistaken match with evidence', async ({ page }) => {
  await signIn(page, 'TREASURER');
  await expect(page.getByText('December deposit').first()).toBeVisible();
  const history: Record<string, string>[] = [];
  await page.route('**/api/v1/enterprise/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname.endsWith('/review')) {
      const payload = request.postDataJSON();
      history.push({ ...payload, reviewer: 'treasurer', journal: 'J01', id: 'R' + history.length });
      return route.fulfill({ json: {} });
    }
    const linked = history.length === 1;
    const row = {
      day: '2026-12-01', cashier: 'cashier-id', id: 'movement', kind: 'Received',
      reference: 'AB', amount: '15.50', expected: '25.50', variance: '0',
      review: { history, status: linked ? 'Matched' : 'Unmatched',
        available: linked ? [] : [{line:'L02',journal:'J02',description:'First part',amount:'10.00',number:1},
          {line:'L03',journal:'J03',description:'Second part',amount:'5.50',number:1}],
        choices: linked ? [] : [{ line: 'L01', journal: 'J01', description: 'Cash deposit', number: 1 }] },
    };
    const json = url.pathname.endsWith('/drawer') ? [row] :
      { alerts: [], matches: [], history: {}, tasks: [], people: [] };
    return route.fulfill({ json });
  });
  await page.route('**/api/v1/enterprise', route => route.fulfill({ json: {} }));
  await page.goto('/enterprise');
  await page.getByRole('button', { name: 'Drawer', exact: true }).click();
  await page.getByLabel('Cash line for AB').selectOption('L01');
  await page.getByLabel('Evidence reference').fill('Receipt AB');
  await page.getByRole('button', { name: 'Match cash line' }).click();
  await expect(page.getByText('Matched', { exact: true })).toBeVisible();
  await page.getByLabel('Correction reason').fill('Incorrect receipt');
  await page.getByRole('button', { name: 'Release match' }).click();
  await page.getByText('Review history (2)').click();
  await expect(page.getByText(/Incorrect receipt/)).toBeVisible();
  expect(history[1]).toMatchObject({ action: 'release', line: 'L01', previous: 'R0' });
  await page.getByText('Split or group cash movements').click();
  for (const box of await page.getByRole('checkbox').all()) await box.check();
  await page.getByLabel('Group evidence').fill('Split receipt');
  await page.getByRole('button',{name:'Match group'}).click();
  await expect.poll(()=>history.length).toBe(3);
  expect(history[2]).toMatchObject({line:'L02',additional_lines:['L03'],previous:'R1'});
});


for (const role of ['ADMIN','OFFICER']) {
  test('enterprise setup actions for ' + role, async ({page}) => {
    await signIn(page,role);
    await expect(page.getByText('December deposit').first()).toBeVisible();
    await page.route('**/api/v1/enterprise', route => route.fulfill({ json: {banks:[{id:'1',label:'Bank'}]} }));
    await page.route('**/api/v1/enterprise/**', route => route.fulfill({json:{alerts:[],matches:[],history:{},tasks:[],people:[]}}));
    const sent: Record<string,string>[] = [];
    await page.route('**/api/v1/onboarding**', route => {
      if (route.request().method() === 'POST') {
        sent.push(route.request().postDataJSON());
        return route.fulfill({json:{count:2,total:'10'}});
      }
      return route.fulfill({json:{requests:[],routes:{},batches:[],categories:[],owners:{},
        permissions:role==='ADMIN'?[{target:'abc',username:'Cash desk',capability:'cash.record'}]:[]}});
    });
    await page.route('**/api/v1/onboarding/**', route => {
      if(route.request().method() === 'POST') sent.push(route.request().postDataJSON());
      return route.fulfill({json:{items:[],units:[],decisions:[],count:2,total:'10'}});
    });
    await page.goto('/enterprise');
    await page.getByRole('button',{name:'Setup',exact:true}).click();
    if (role === 'ADMIN') {
      await page.getByText(/Cash desk ·/).click();
      await page.getByLabel('Reason for cash.record').fill('Ticket 001');
      await page.getByRole('button',{name:'Restrict',exact:true}).click();
      await expect(page.getByText('Access control updated.')).toBeVisible();
      expect(sent[0]).toMatchObject({action:'restrict',target:'abc',capability:'cash.record'});
    } else {
      await page.getByLabel('Record type').selectOption('journal');
      await page.getByLabel('Batch reference').fill('GL01');
      await page.getByRole('combobox',{name:'Bank',exact:true}).selectOption('1');
      await page.getByLabel('Source total',{exact:false}).fill('10');
      await page.getByLabel('Journal data').fill('reference,date,description,account,debit,credit\nAA,2025-01-01,Rent,1010,10,0\nAA,2025-01-01,Rent,4020,0,10');
      await page.getByRole('button',{name:'Validate batch'}).click();
      await page.getByRole('button',{name:'Submit for review'}).click();
      await expect(page.getByText('Saved for review.')).toBeVisible();
      expect(sent.map(x=>x.preview)).toEqual([true,false]);
      expect(sent[1].mode).toBe('journal');
    }
  });
}


test('project stress comparison and release evidence entry', async ({page}) => {
  await signIn(page);
  await expect(page.getByText('December deposit').first()).toBeVisible();
  await page.route('**/api/v1/enterprise', route => route.fulfill({json:{ops:{}}}));
  await page.route('**/api/v1/enterprise/**', route => route.fulfill({json:{alerts:[],matches:[],history:{},tasks:[],people:[]}}));
  await page.route('**/api/v1/enterprise/operations', route => route.fulfill({json:{journals:1}}));
  await page.route('**/api/v1/field/compare', route => route.fulfill({json:{
    earliest:3, breach:13, median:'100', p05:'-10', first:'2026-11-01', path:[['2026-11-01','10','-10','-20']]
  }}));
  await page.route('**/api/v1/onboarding/health', route => route.fulfill({json:{events:[], assurance:{day:'2026-11-01'}}}));
  const sent: Record<string,string>[] = [];
  await page.route('**/api/v1/onboarding/release/pilot-1', route => {
    if (route.request().method()==='POST') sent.push(route.request().postDataJSON());
    return route.fulfill({json:{submitter:true, gates:{'Accounting tie-out':[]}}});
  });
  await page.goto('/enterprise');
  await page.getByRole('button',{name:'Scenarios',exact:true}).click();
  await page.getByRole('button',{name:'Compare cash paths'}).click();
  await expect(page.getByText(/Earliest payment.*week 3/)).toBeVisible();
  await page.getByLabel('Payment week').fill('2');
  await expect(page.getByText(/Earliest payment/)).toHaveCount(0);
  await page.getByRole('button',{name:'Operations',exact:true}).click();
  await page.getByLabel('Build and deployment ID').fill('pilot-1');
  await page.getByRole('button',{name:'Open review'}).click();
  await page.getByText(/Accounting tie-out/).click();
  await page.getByLabel('Evidence reference or review reason').fill('Ticket 432');
  await page.getByRole('combobox',{name:'Action',exact:true}).selectOption('Submit');
  await page.getByRole('button',{name:'Record decision'}).click();
  await expect.poll(()=>sent.length).toBe(1);
  expect(sent[0]).toMatchObject({action:'Submit',reference:'Ticket 432',gate:'Accounting tie-out'});
});


test('invoice image stays local and requires explicit draft review', async ({page}) => {
  await signIn(page,'OFFICER');
  await expect(page.getByText('December deposit').first()).toBeVisible();
  await page.route('**/api/v1/enterprise', route => route.fulfill({json:{rows:[],agenda:[],today:'2026-01-01',banks:[]}}));
  await page.route('**/api/v1/enterprise/**', route => route.fulfill({json:{alerts:[],matches:[],history:{},tasks:[],people:[]}}));
  await page.goto('/enterprise');
  await page.getByRole('button',{name:'Register',exact:true}).click();
  await page.getByText(/Read an invoice/).click();
  const png = await page.evaluate(() => {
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
  const unexpected:string[] = [];
  page.on('request', r => {
    if (r.method() === 'POST' || (r.url().startsWith('http') && new URL(r.url()).origin !== new URL(page.url()).origin)) unexpected.push(r.url());
  });
  await page.getByLabel('Invoice file').setInputFiles({name:'sample.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
  await expect(page.getByLabel('Invoice text')).toHaveValue(/765432/,{timeout:18000});
  await expect(page.locator('input[name="reference"]')).toHaveValue('');
  await page.getByText('Check and fill draft').click();
  await expect(page.locator('input[name="reference"]')).toHaveValue('765432');
  await expect(page.locator('input[name="amount"]')).toHaveValue('125.00');
  await page.getByLabel('Invoice text').fill('bad input');
  await expect(page.locator('input[name="reference"]')).toHaveValue('');
  expect(unexpected).toEqual([]);
});


test('statement totals, account comparison and historical replay', async ({page}) => {
  await signIn(page,'OFFICER');
  await expect(page.getByText('December deposit').first()).toBeVisible();
  await page.route('**/api/v1/enterprise', route => route.fulfill({json:{rows:[],agenda:[],today:'2026-12-31',banks:[]}}));
  await page.route('**/api/v1/enterprise/**', route => route.fulfill({
    json: route.request().url().endsWith('/history') ? [] : {alerts:[],matches:[],history:{},tasks:[],people:[]}
  }));
  await page.route('**/api/v1/field/timeline', route => route.fulfill({json:[]}));
  await page.route('**/api/v1/field/statements', route => route.fulfill({json:{
    day:'2026-12-31',groups:[{party:'Partner 01',reference:'R1',side:'Customer',charged:'200',paid:'50',balance:'150',
      aging:['0','150','0','0','0'],items:[{reference:'R1',date:'2026-11-02',due:'2026-12-12',amount:'200',
        paid:'50',balance:'150',settlements:[['P1','2026-12-15','50']]}]}]
  }}));
  await page.route('**/api/v1/field/replay', route => route.fulfill({json:{
    ...route.request().postDataJSON(),rows:[['1010','Cash','ASSET','100','110','10']],differences:['0','0']
  }}));
  await page.route('**/api/v1/field/report', route => route.fulfill({json:{
    from:'2026-10',to:'2026-11',summary:route.request().postDataJSON().text+' · ETB 120.00',balanced:true,lines:[]
  }}));
  await page.goto('/enterprise');
  const tab = (name:string) => page.locator('nav.book-nav').getByRole('button',{name,exact:true}).click();
  await tab('Register');
  await page.getByText('Customer and supplier statements').click();
  await page.getByLabel('Statement for').selectOption('R1');
  await expect(page.getByText(/Outstanding 150.00/)).toBeVisible();
  await expect(page.getByText(/P1 · 2026-12-15/)).toBeVisible();
  await tab('Replay');
  await page.getByLabel('First day-end').fill('2026-11-30');
  await page.getByRole('button',{name:'Compare balances'}).click();
  await expect(page.getByText(/recorded · ETB/)).toBeVisible();
  await page.getByLabel('Basis').selectOption('restated');
  await expect(page.getByText(/recorded · ETB/)).toHaveCount(0);
  await tab('Reports');
  await page.getByRole('button',{name:'Explain expenses last month'}).click();
  await page.getByRole('button',{name:'Run report'}).click();
  await expect(page.getByText('Explain expenses last month · ETB 120.00')).toBeVisible();
});


test('admin configures an ordered nonfinancial review from setup', async ({page}) => {
  await signIn(page);
  await expect(page.getByText('December deposit').first()).toBeVisible();
  await page.route('**/api/v1/enterprise', route => route.fulfill({json:{banks:[]}}));
  await page.route('**/api/v1/enterprise/**', route => route.fulfill({json:{alerts:[],matches:[],history:{},tasks:[],people:[]}}));
  await page.route('**/api/v1/onboarding**', route => route.fulfill({json:{requests:[],routes:{},batches:[],categories:[],owners:{},permissions:[]}}));
  await page.route('**/api/v1/onboarding/**', route => route.fulfill({json:{slots:[],items:[],units:[],decisions:[]}}));
  await page.route('**/api/v1/field/stages', route => route.fulfill({json:{names:{a:'First person',b:'Second person'},items:[],templates:[]}}));
  const sent:unknown[] = [];
  await page.route('**/api/v1/field/stages/template', route => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({json:{id:'fixture'}});
  });
  await page.goto('/enterprise');
  await page.getByRole('button',{name:'Setup',exact:true}).click();
  await page.getByText('Operational review workflows').click();
  await page.getByLabel('Workflow name').fill('Equipment inspection');
  await page.getByLabel('Stage 1',{exact:true}).fill('Inspect');
  await page.getByLabel('Stage 2',{exact:true}).fill('Verify');
  await page.getByRole('combobox',{name:'Reviewer 1',exact:true}).selectOption('a');
  await page.getByRole('combobox',{name:'Reviewer 2',exact:true}).selectOption('b');
  await page.getByRole('button',{name:'Save workflow'}).click();
  await expect(page.getByText('Review register updated.')).toBeVisible();
  expect(sent).toEqual([{title:'Equipment inspection', stages:[
    {title:'Inspect',owner:'a',days:'3'}, {title:'Verify',owner:'b',days:'3'}
  ]}]);
});
