export type Role = "owner" | "admin" | "researcher" | "viewer";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly requestId?: string,
  ) {
    super(message);
  }
}

type Options = { method?: string; body?: unknown; orgId?: string };

export async function request<T>(url: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.orgId) headers["X-Org-Id"] = options.orgId;
  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const field = data.errors?.[0];
    const message = field ? `${field.field}: ${field.message}` : (data.detail ?? "Request failed.");
    throw new ApiError(response.status, message, data.request_id);
  }
  return data as T;
}

export const api = <T>(path: string, options?: Options) =>
  request<T>(`/api/proxy/${path}`, options);
