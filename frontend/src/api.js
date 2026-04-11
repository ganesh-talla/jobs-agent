const apiBase = "";

function headers(extra = {}) {
  const h = { ...extra };
  const token = window.localStorage.getItem("jobs_agent_api_token");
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

export async function scoreJob(id) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/score`, {
    method: "POST",
    headers: headers(),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function tailorJob(id) {
  const res = await fetch(`${apiBase}/api/jobs/${id}/tailor`, {
    method: "POST",
    headers: headers(),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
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
