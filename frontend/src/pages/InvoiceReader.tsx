import { useState } from 'react';

function cents(s: string) {
  if (!/^\d{1,12}(?:\.\d{1,2})?$/.test(s))
    throw Error('Use non-negative ETB amounts with up to two decimal places.');
  const [whole, fraction = ''] = s.split('.');
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'));
}
function extract(text: string) {
  if (text.length > 250000 || /<!DOCTYPE|<!ENTITY/i.test(text))
    throw Error('Choose plain text or an invoice XML without document declarations.');
  if (!text.trimStart().startsWith('<')) {
    const reference = text.match(/(?:invoice|bill)\s*(?:no\.?|number|#)?\s*[:#]?\s*([\w./-]+)/i)?.[1];
    const totals = Array.from(
      text.matchAll(
        /(?:^|\n)[ \t]*(?:grand[ \t]+)?total[ \t]*:?[ \t]*(?:ETB|Birr)?[ \t]*([\d,.]+)[ \t]*(?:ETB|Birr)?[ \t]*\r?$/gim,
      ),
    );
    if (
      !reference ||
      totals.length !== 1 ||
      !/^(?:\d+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.\d{1,2})?$/.test(totals[0][1])
    )
      throw Error('Identify a single invoice reference and a single line labelled Total.');
    const amount = totals[0][1].split(',').join('');
    cents(amount);
    return { reference, amount, summary: 'Plain text · confirm currency, tax and vendor manually.' };
  }
  const xml = new DOMParser().parseFromString(text, 'application/xml');
  const root = xml.documentElement;
  if (
    root.localName !== 'Invoice' ||
    root.namespaceURI !== 'urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'
  )
    throw Error('Expected a UBL Invoice 2 document.');
  const child = (node: Element, k: string) => {
    const found = Array.from(node.children).filter((x) => x.localName === k);
    if (found.length !== 1) throw Error('Missing or ambiguous ' + k);
    return found[0];
  };
  const value = (node: Element, k: string) => child(node, k).textContent?.trim() || '';
  const money = (node: Element, k: string) => {
    const el = child(node, k);
    if (el.getAttribute('currencyID') !== 'ETB') throw Error('Expected ETB ' + k);
    return cents(value(node, k));
  };
  const reference = value(root, 'ID'),
    issued = value(root, 'IssueDate');
  if (value(root, 'DocumentCurrencyCode') !== 'ETB' || !/^\d{4}-\d\d-\d\d$/.test(issued))
    throw Error('Check currency and invoice date.');
  const total = child(root, 'LegalMonetaryTotal');
  const lines = Array.from(root.children).filter((x) => x.localName === 'InvoiceLine');
  if (
    !lines.length ||
    lines.reduce((s, x) => s + money(x, 'LineExtensionAmount'), 0n) !==
      money(total, 'LineExtensionAmount')
  )
    throw Error('Invoice line totals do not reconcile.');
  if (money(total, 'PayableAmount') !== money(total, 'TaxInclusiveAmount'))
    throw Error('Review prepayments, adjustments or rounding manually.');
  return {
    reference,
    amount: value(total, 'PayableAmount'),
    summary:
      issued + ' · ' + lines.length + ' lines reconciled · ETB. Verify taxes and vendor independently.',
  };
}
export default function InvoiceReader({
  fill,
  refs,
}: {
  fill: (v: { reference: string; amount: string }) => void;
  refs: string[];
}) {
  const [text, set] = useState('');
  const [note, show] = useState('');
  function read() {
    try {
      const x = extract(text);
      if (!/^[a-zA-Z0-9][a-zA-Z0-9._/-]{1,59}$/.test(x.reference) || cents(x.amount) <= 0n)
        throw Error('Check the document number and total.');
      if (refs.includes(x.reference.toUpperCase()))
        throw Error('This reference already exists in the register.');
      fill({ reference: x.reference, amount: x.amount });
      show(x.summary);
    } catch (e) {
      fill({ reference: '', amount: '' });
      show(e instanceof Error ? e.message : 'Review document manually.');
    }
  }
  return (
    <details>
      <summary>Read an invoice · UBL XML or pasted text</summary>
      <p>
        Local processing only. Check the reference and amount against the original before submitting.
      </p>
      <input
        aria-label="Invoice file"
        type="file"
        accept=".xml,.txt"
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (f) {
            set('');
            if (f.size > 250000) {
              show('File too large. Limit 250 KB.');
              return;
            }
            set(await f.text());
            show('');
          }
        }}
      />
      <textarea
        aria-label="Invoice text"
        className="w-full p-3 border rounded-lg bg-transparent"
        value={text}
        maxLength={250000}
        onChange={(e) => {
          set(e.target.value);
          show('');
        }}
      />
      <div className="book-tools">
        <button type="button" disabled={!text} onClick={read}>
          Check and fill draft
        </button>
      </div>
      <p role="status">{note}</p>
    </details>
  );
}
