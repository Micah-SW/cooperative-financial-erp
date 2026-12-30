/** Quote user-entered cells and keep spreadsheet programs from evaluating them. */
export function csvText(value?: string | null) {
  const text = value ?? '';
  const literal = /^\s*[=+@-]/.test(text) ? "'" + text : text;
  return '"' + literal.replace(/"/g, '""') + '"';
}
