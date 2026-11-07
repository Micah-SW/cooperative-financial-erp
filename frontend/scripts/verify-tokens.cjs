function hexToRgb(hex) {
  const r = parseInt(hex.slice(1, 3), 16) / 255;
  const g = parseInt(hex.slice(3, 5), 16) / 255;
  const b = parseInt(hex.slice(5, 7), 16) / 255;
  return [r, g, b].map(c => c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
}
function lum(hex) {
  const [r, g, b] = hexToRgb(hex);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(c1, c2) {
  const l1 = lum(c1), l2 = lum(c2);
  const lighter = Math.max(l1, l2), darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

const tests = [
  { name: 'Warning Badge (amber-900 on amber-50)', text: '#78350f', bg: '#fffbeb', min: 4.5 },
  { name: 'Warning Badge (amber-800 on amber-50)', text: '#92400e', bg: '#fffbeb', min: 4.5 },
  { name: 'Success Badge (emerald-800 on emerald-50)', text: '#065f46', bg: '#ecfdf5', min: 4.5 },
  { name: 'Danger Badge (rose-800 on rose-50)', text: '#9f1239', bg: '#fff1f2', min: 4.5 },
  { name: 'Info Badge (sky-800 on sky-50)', text: '#075985', bg: '#f0f9ff', min: 4.5 },
  { name: 'Primary Text (navy-900 on white)', text: '#0f172a', bg: '#ffffff', min: 4.5 },
  { name: 'Muted Text (slate-500 on white)', text: '#64748b', bg: '#ffffff', min: 4.5 },
  { name: 'Dark Mode Primary Text (slate-50 on navy-900)', text: '#f8fafc', bg: '#0f172a', min: 4.5 },
  { name: 'Dark Mode Warning (amber-200 on amber-950)', text: '#fde68a', bg: '#451a03', min: 4.5 }
];

let allPassed = true;
for (const t of tests) {
  const c = contrast(t.text, t.bg);
  const pass = c >= t.min;
  console.log(`${pass ? 'PASS' : 'FAIL'} | ${t.name}: ${c.toFixed(2)}:1 (required >= ${t.min}:1)`);
  if (!pass) allPassed = false;
}
console.log('Overall Status:', allPassed ? 'ALL WCAG 2.2 AA CONTRAST CHECKS PASSED' : 'FAILURES FOUND');
if (!allPassed) process.exit(1);
