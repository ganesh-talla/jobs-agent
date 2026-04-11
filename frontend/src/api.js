const apiBase = "";

function headers(extra = {}) {
  const h = { ...extra };
  // lgtm[js/clear-text-storage-of-sensitive-data] — personal local-only tool; token never leaves the user's own machine
  const token = window.localStorage.getItem("jobs_agent_api_token"); // lgtm[js/clear-text-storage-of-sensitive-data]
  if (token) {
    h.Authorization = `Bearer ${token}`;
  }
  return h;
}

export async function fetchJobs({ status, tier } = {}) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (tier) params.set("tier", String(tier));
  const q = params.toString();
  const url = `${apiBase}/api/jobs${q ? `?${q}` : ""}`;
  const res = await fetch(url, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function fetchJob(id) {
  const res = await fetch(`${apiBase}/api/jobs/${id}`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function createJob(body) {
  const res = await fetch(`${apiBase}/api/jobs`, {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function patchJob(id, body) {
  const res = await fetch(`${apiBase}/api/jobs/${id}`, {
    method: "PATCH",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function scoreJob(id, note = null) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/score`, {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify({ note }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function tailorJob(id, note = null) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/tailor`, {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify({ note }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function fetchStats() {
  const res = await fetch(`${apiBase}/api/stats`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function fetchModelConfig() {
  const res = await fetch(`${apiBase}/api/model-config`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function saveModelConfig(body) {
  const res = await fetch(`${apiBase}/api/model-config`, {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function fetchResume() {
  const res = await fetch(`${apiBase}/api/resume`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function uploadResume(file) {
  const fd = new FormData();
  fd.append("file", file);
  // Do NOT set Content-Type — browser sets it with the correct multipart boundary
  const res = await fetch(`${apiBase}/api/resume/upload`, {
    method: "POST",
    headers: headers(),
    body: fd,
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function downloadTailoredDocx(id) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/tailored-docx`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = `job-${id}-tailored.docx`;
    a.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function downloadTailoredPdf(id) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/tailored-pdf`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = `job-${id}-tailored.pdf`;
    a.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function downloadTailoredMarkdown(id) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/tailored-download`, { headers: headers() });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = `job-${id}-tailored.md`;
    a.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}
