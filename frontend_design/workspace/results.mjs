export function columnNames(rows, columns) {
  if (columns?.length) return columns.map(String);
  const first = rows?.[0];
  return Array.isArray(first) ? first.map((_, i) => `col_${i + 1}`) : Object.keys(first ?? {});
}

export function valueAt(row, name, index) {
  return Array.isArray(row) ? row[index] : Object.hasOwn(row ?? {}, name) ? row[name] : undefined;
}

export function displayValue(value) {
  if (value === null) return 'NULL';
  if (value === undefined) return '—';
  if (value === '') return "''";
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

// Quote every CSV cell and prevent spreadsheet apps from treating text as a formula.
// Preserve native negative numbers. TSV is for pasting, so normalize line breaks and tabs.
function field(value, delimiter) {
  let text = value === '' ? '' : displayValue(value);
  if (typeof value === 'string' && /^(?:[\t\r\n]|[\s\u0000-\u001f]*[=+\-@＝＋－＠])/u.test(value)) {
    text = "'" + text;
  }
  return delimiter === '\t' ? text.replace(/[\t\r\n]/g, ' ') : '"' + text.replace(/"/g, '""') + '"';
}

export function serializeRows(rows, headers, delimiter = ',') {
  const line = cells => cells.map(value => field(value, delimiter)).join(delimiter);
  return [line(headers), ...rows.map(row =>
    line(headers.map((name, i) => valueAt(row, name, i))))].join('\r\n');
}
