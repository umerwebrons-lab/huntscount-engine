import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { SESSION_COOKIE, apiUrl, isSameOrigin } from "@/lib/server";

const refuse = (status: number, detail: string) => NextResponse.json({ detail }, { status });

export async function POST(request: Request) {
  if (!isSameOrigin(request)) return refuse(403, "Cross-site request refused.");
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  if (!body || (body.mode !== "login" && body.mode !== "register")) {
    return refuse(400, "Unknown request.");
  }
  const { mode, ...credentials } = body;
  const response = await fetch(apiUrl(`auth/dev/${mode}`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(credentials),
    cache: "no-store",
  }).catch(() => null);
  if (!response) return refuse(502, "The API is not reachable.");
  const data = await response.json();
  if (!response.ok) return NextResponse.json(data, { status: response.status });
  (await cookies()).set(SESSION_COOKIE, data.token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 8 * 60 * 60,
  });
  return NextResponse.json({ ok: true });
}

export async function DELETE(request: Request) {
  if (!isSameOrigin(request)) return refuse(403, "Cross-site request refused.");
  (await cookies()).delete(SESSION_COOKIE);
  return NextResponse.json({ ok: true });
}
