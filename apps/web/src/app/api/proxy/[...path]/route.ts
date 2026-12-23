import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { SESSION_COOKIE, apiUrl, isSameOrigin, proxyPath } from "@/lib/server";

type Context = { params: Promise<{ path: string[] }> };

async function forward(request: Request, { params }: Context) {
  const path = proxyPath((await params).path);
  if (path === null) return NextResponse.json({ detail: "Not found." }, { status: 404 });
  if (request.method !== "GET" && !isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request refused." }, { status: 403 });
  }
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return NextResponse.json({ detail: "Sign in to continue." }, { status: 401 });

  const headers = new Headers({ Authorization: `Bearer ${token}` });
  for (const name of ["content-type", "x-org-id", "last-event-id", "idempotency-key"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const response = await fetch(apiUrl(path) + new URL(request.url).search, {
    method: request.method,
    headers,
    body: request.method === "GET" ? undefined : await request.text(),
    cache: "no-store",
    // When the browser goes away, so does the request to the API.
    signal: request.signal,
  }).catch(() => null);
  if (!response) return NextResponse.json({ detail: "The API is not reachable." }, { status: 502 });
  if (response.ok && response.headers.get("content-type")?.startsWith("text/event-stream")) {
    // A stream of events is passed on as it arrives, never collected first.
    return new NextResponse(response.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  }
  const passed = new Headers({
    "Content-Type": response.headers.get("content-type") ?? "application/json",
  });
  // A file to save keeps its name, and is never kept by a cache.
  const disposition = response.headers.get("content-disposition");
  if (disposition) {
    passed.set("Content-Disposition", disposition);
    passed.set("Cache-Control", "no-store");
  }
  // Passed on as bytes, so that nothing in the body is decoded and changed on the way.
  return new NextResponse(response.status === 204 ? null : await response.arrayBuffer(), {
    status: response.status,
    headers: passed,
  });
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
