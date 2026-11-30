let accessToken = "";

const SESSION_KEY = "stratum.session.v3";

export function setToken(token: string) {
  accessToken = token;

  try {
    if (token) {
      sessionStorage.setItem(SESSION_KEY, token);
    } else {
      sessionStorage.removeItem(SESSION_KEY);
    }
  } catch {
    // Authentication remains available in memory.
  }
}

export function restoreToken(): boolean {
  try {
    accessToken = sessionStorage.getItem(SESSION_KEY) || "";
    return Boolean(accessToken);
  } catch {
    return false;
  }
}

export async function api<T = any>(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json"
  };

  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  if (data !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`/api/v1${path}`, {
    method,
    headers,
    signal,
    cache: "no-store",
    body: data === undefined
      ? undefined
      : JSON.stringify(data)
  });

  if (path === "/health" && response.status === 503) {
    return await response.json() as T;
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;

    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (body.detail) {
        message = JSON.stringify(body.detail);
      }
    } catch {}

    if (response.status === 401 && accessToken) {
      window.dispatchEvent(
        new Event("stratum:unauthorized")
      );
    }

    throw new Error(message);
  }

  const body = await response.text();

  if (!body.trim()) {
    return undefined as T;
  }

  try {
    return JSON.parse(body) as T;
  } catch {
    throw new Error("Invalid response from the STRATUM API");
  }
}

export async function download(
  path: string,
  filename: string
) {
  const response = await fetch(`/api/v1${path}`, {
    headers: {
      Authorization: `Bearer ${accessToken}`
    },
    cache: "no-store"
  });

  if (!response.ok) {
    if (response.status === 401 && accessToken) {
      window.dispatchEvent(
        new Event("stratum:unauthorized")
      );
    }

    throw new Error(`Download failed (${response.status})`);
  }

  const objectURL = URL.createObjectURL(
    await response.blob()
  );

  const anchor = document.createElement("a");
  anchor.href = objectURL;
  anchor.download = filename;
  anchor.click();

  setTimeout(() => URL.revokeObjectURL(objectURL), 1000);
}
