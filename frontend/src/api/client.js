const TOKEN_STORAGE_KEY = "babylist_parent_token";

export function resolveApiBase(env = import.meta.env) {
  const explicitUrl = env?.VITE_API_BASE_URL?.trim();
  if (explicitUrl) {
    return explicitUrl.replace(/\/+$/, "");
  }
  return "";
}

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request(path, { method = "GET", body, auth = false, isFormData = false } = {}) {
  const headers = {};
  if (!isFormData && body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  const response = await fetch(`${resolveApiBase()}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
  });

  if (response.status === 204) {
    return null;
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  }

  if (!response.ok) {
    if (response.status === 401 && auth) {
      setStoredToken("");
    }
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((err) => err.msg || String(err)).join(", ")
      : detail || `Request failed (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  return data;
}

export const api = {
  getSettings: () => request("/api/settings", { auth: true }),
  updateSettings: (payload) =>
    request("/api/settings", { method: "PUT", body: payload, auth: true }),
  regenerateShareLink: () =>
    request("/api/settings/regenerate-share-link", { method: "POST", auth: true }),

  getAuthStatus: () => request("/api/auth/status"),
  requestCode: (email, mode) =>
    request("/api/auth/request-code", { method: "POST", body: { email, mode } }),
  verifyCode: (email, code) =>
    request("/api/auth/verify-code", { method: "POST", body: { email, code } }),
  getMe: () => request("/api/auth/me", { auth: true }),
  getParents: () => request("/api/auth/parents", { auth: true }),
  addParent: (email) =>
    request("/api/auth/parents", { method: "POST", body: { email }, auth: true }),
  removeParent: (parentId) =>
    request(`/api/auth/parents/${parentId}`, { method: "DELETE", auth: true }),

  getItems: () => request("/api/items", { auth: true }),
  previewLink: (url) =>
    request("/api/items/preview", { method: "POST", body: { url }, auth: true }),
  uploadImage: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/items/upload-image", {
      method: "POST",
      body: formData,
      auth: true,
      isFormData: true,
    });
  },
  createItem: (payload) =>
    request("/api/items", { method: "POST", body: payload, auth: true }),
  updateItem: (itemId, payload) =>
    request(`/api/items/${itemId}`, { method: "PUT", body: payload, auth: true }),
  deleteItem: (itemId) =>
    request(`/api/items/${itemId}`, { method: "DELETE", auth: true }),
  unreserveItem: (itemId) =>
    request(`/api/items/${itemId}/unreserve`, { method: "POST", auth: true }),

  getPublicWishlist: (shareId) =>
    request(`/api/b/${encodeURIComponent(shareId)}`),
  reservePublicItem: (shareId, itemId, payload) =>
    request(`/api/b/${encodeURIComponent(shareId)}/items/${itemId}/reserve`, {
      method: "POST",
      body: payload,
    }),
};
