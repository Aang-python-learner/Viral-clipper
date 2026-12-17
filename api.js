export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function readError(res) {
  try {
    const body = await res.json();
    const d = body.detail;
    if (typeof d === "string") return d;
    if (d && d.message) return d.message;
    if (Array.isArray(d) && d[0]?.msg) return d[0].msg;
  } catch {}
  return `Request failed (${res.status}).`;
}

export async function getHealth() {
  const res = await fetch(`${API}/api/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function getJob(id) {
  const res = await fetch(`${API}/api/jobs/${id}`, { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

// XHR instead of fetch so large uploads can report progress.
export function createJob(formData, onUploadProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API}/api/jobs`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onUploadProgress?.(e.loaded / e.total);
    xhr.onerror = () => reject(new Error("Can't reach the server. Is the backend running on " + API + "?"));
    xhr.onload = () => {
      let body = {};
      try { body = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status >= 200 && xhr.status < 300) return resolve(body);
      const d = body.detail;
      reject(new Error((d && d.message) || (typeof d === "string" ? d : `Upload failed (${xhr.status}).`)));
    };
    xhr.send(formData);
  });
}

export const fileUrl = (jobId, name, download = false) =>
  `${API}/api/jobs/${jobId}/files/${name}${download ? "?download=true" : ""}`;
