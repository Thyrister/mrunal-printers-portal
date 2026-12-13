/**
 * Mrunal Printers - Google Form order bridge.
 *
 * Paste this into Extensions > Apps Script of the form's response spreadsheet,
 * then deploy it as a web app (see the setup steps in the chat).
 *
 * The portal backend calls this web app to:
 *   action=lookup  find the order-form submissions for a 10-digit phone number
 *                  (phone=...) or for a customer / company name (name=...)
 *   action=file    fetch one artwork file from a submission, base64 encoded
 *
 * Every request must carry the shared TOKEN below. Keep the token equal to
 * GOOGLE_FORMS_SCRIPT_TOKEN in backend/.env.
 */

const SPREADSHEET_ID = '1H4IOWhkCUhg_QK60nQtAJ2mlgj9yG_QnmKkYMMqOxgQ';
// Paste the same value as GOOGLE_FORMS_SCRIPT_TOKEN. Do not commit the real token.
const TOKEN = '';
const MAX_FILE_BYTES = 10 * 1024 * 1024;

// Accepted column headings, first match wins. Google Forms uses the question
// title as the header, so a small wording difference must still be recognised.
const HEADER_ALIASES = {
  timestamp: ['timestamp'],
  name: ['customer name', 'party name', 'client name', 'your name', 'full name', 'name of customer'],
  company: ['company name', 'firm name', 'company', 'firm', 'organisation', 'organization'],
  phone: ['phone number', 'phone', 'mobile number', 'mobile', 'contact number'],
  jobName: ['job name', 'jobname'],
  jobSize: ['job size', 'printing size', 'size'],
  qty: ['job qty', 'job quantity', 'order qty', 'order quantity', 'quantity', 'qty'],
  gsm: ['paper gsm', 'gsm'],
  artwork: ['artwork', 'job sample', 'sample', 'image', 'file upload', 'upload'],
};

function doGet(e) {
  const params = (e && e.parameter) || {};
  if (params.token !== TOKEN) {
    return respond({ error: 'unauthorized' });
  }
  try {
    if (params.action === 'lookup') {
      if (params.name) {
        return respond(lookupSubmissions({ name: params.name }));
      }
      return respond(lookupSubmissions({ phone: params.phone || '' }));
    }
    if (params.action === 'file') {
      return respond(fetchArtwork(params.file_id || ''));
    }
    return respond({ error: 'unknown action' });
  } catch (err) {
    return respond({ error: String(err && err.message ? err.message : err) });
  }
}

function respond(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function normalizePhone(raw) {
  const digits = String(raw || '').replace(/\D/g, '');
  return digits.length > 10 ? digits.slice(-10) : digits;
}

function readResponses() {
  const sheets = SpreadsheetApp.openById(SPREADSHEET_ID).getSheets();
  const sheet = sheets.find((s) => s.getName().indexOf('Form Responses') === 0) || sheets[0];
  const values = sheet.getDataRange().getValues();
  return { headers: values[0] || [], rows: values.slice(1) };
}

function findColumn(headers, aliases) {
  const names = headers.map((h) => String(h).trim().toLowerCase());
  for (var a = 0; a < aliases.length; a++) {
    var exact = names.indexOf(aliases[a]);
    if (exact >= 0) return exact;
  }
  for (var b = 0; b < aliases.length; b++) {
    var partial = names.findIndex(function (n) { return n.indexOf(aliases[b]) >= 0; });
    if (partial >= 0) return partial;
  }
  return -1;
}

function cell(row, idx) {
  return idx >= 0 ? row[idx] : '';
}

function textOrNull(v) {
  const s = v === '' || v === null || v === undefined ? '' : String(v).trim();
  return s === '' ? null : s;
}

function parseQty(v) {
  if (typeof v === 'number') return isNaN(v) ? null : Math.round(v);
  const n = parseFloat(String(v === undefined || v === null ? '' : v).replace(/,/g, ''));
  return isNaN(n) ? null : Math.round(n);
}

// Forms stores each upload as a Drive link such as https://drive.google.com/open?id=FILE_ID.
// Several files in one answer are separated by commas.
function artworkIdsFromCell(value) {
  const re = /(?:[?&]id=|\/d\/)([-\w]{10,})/g;
  const ids = [];
  let m;
  while ((m = re.exec(String(value || ''))) !== null) {
    ids.push(m[1]);
  }
  return ids;
}

function allArtworkIds(headers, rows) {
  const idx = findColumn(headers, HEADER_ALIASES.artwork);
  if (idx < 0) return [];
  const ids = [];
  rows.forEach((row) => artworkIdsFromCell(row[idx]).forEach((id) => ids.push(id)));
  return ids;
}

function fileSummary(id) {
  try {
    const file = DriveApp.getFileById(id);
    return { file_id: id, name: file.getName(), size: file.getSize(), mime: file.getMimeType() };
  } catch (err) {
    return { file_id: id, name: id, size: 0, mime: '' };
  }
}

// Find submissions either by a 10-digit phone number ({phone}) or by a name
// ({name}) that is part of the customer name or the company name, ignoring case.
function lookupSubmissions(query) {
  const byName = query.name !== undefined;
  const phone = byName ? '' : normalizePhone(query.phone);
  const needle = byName ? String(query.name).trim().toLowerCase() : '';
  if (byName && needle.length < 2) {
    return { error: 'name must be at least 2 characters' };
  }
  if (!byName && phone.length !== 10) {
    return { error: 'phone must be 10 digits' };
  }

  const { headers, rows } = readResponses();
  const phoneIdx = findColumn(headers, HEADER_ALIASES.phone);
  const nameIdx = findColumn(headers, HEADER_ALIASES.name);
  const companyIdx = findColumn(headers, HEADER_ALIASES.company);
  if (!byName && phoneIdx < 0) {
    return { error: 'no phone column found', columns: headers.map(String) };
  }
  if (byName && nameIdx < 0 && companyIdx < 0) {
    return { error: 'no name or company column found', columns: headers.map(String) };
  }
  const timestampIdx = findColumn(headers, HEADER_ALIASES.timestamp);
  const jobNameIdx = findColumn(headers, HEADER_ALIASES.jobName);
  const jobSizeIdx = findColumn(headers, HEADER_ALIASES.jobSize);
  const qtyIdx = findColumn(headers, HEADER_ALIASES.qty);
  const gsmIdx = findColumn(headers, HEADER_ALIASES.gsm);
  const artworkIdx = findColumn(headers, HEADER_ALIASES.artwork);

  const submissions = [];
  rows.forEach((row, i) => {
    if (byName) {
      const haystack = (String(cell(row, nameIdx)) + ' ' + String(cell(row, companyIdx))).toLowerCase();
      if (haystack.indexOf(needle) < 0) return;
    } else if (normalizePhone(row[phoneIdx]) !== phone) {
      return;
    }
    const ts = cell(row, timestampIdx);
    submissions.push({
      row: i + 2, // 1-based sheet row, header is row 1
      submitted_at: ts instanceof Date ? ts.toISOString() : null,
      name: textOrNull(cell(row, nameIdx)),
      company: textOrNull(cell(row, companyIdx)),
      phone: normalizePhone(cell(row, phoneIdx)) || null,
      job_name: textOrNull(cell(row, jobNameIdx)),
      job_size: textOrNull(cell(row, jobSizeIdx)),
      qty: parseQty(cell(row, qtyIdx)),
      gsm: parseQty(cell(row, gsmIdx)),
      artwork: artworkIdsFromCell(cell(row, artworkIdx)).map(fileSummary),
    });
  });

  // Latest first. ISO timestamps sort correctly as strings; the row number breaks ties.
  submissions.sort((a, b) => {
    const byTime = (b.submitted_at || '').localeCompare(a.submitted_at || '');
    return byTime !== 0 ? byTime : b.row - a.row;
  });
  return {
    columns: headers.map(String),
    matched: { name: nameIdx, company: companyIdx, qty: qtyIdx, gsm: gsmIdx, job_name: jobNameIdx, job_size: jobSizeIdx, artwork: artworkIdx },
    submissions: submissions,
  };
}

function fetchArtwork(fileId) {
  if (!fileId) {
    return { error: 'file_id is required' };
  }
  // Only serve files that were uploaded through the order form.
  const { headers, rows } = readResponses();
  if (allArtworkIds(headers, rows).indexOf(fileId) === -1) {
    return { error: 'file is not part of the order form responses' };
  }

  const file = DriveApp.getFileById(fileId);
  if (file.getSize() > MAX_FILE_BYTES) {
    return { error: 'file is larger than 10 MB' };
  }
  const blob = file.getBlob();
  const bytes = blob.getBytes();
  return {
    file_id: fileId,
    name: file.getName(),
    mime: blob.getContentType(),
    size: bytes.length,
    data: Utilities.base64Encode(bytes),
  };
}
