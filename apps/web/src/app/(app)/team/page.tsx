"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api, type Role } from "@/lib/client";

type Member = { user_id: string; email: string; name: string; role: Role };
type Invitation = { id: string; email: string; role: Role; expires_at: string };
type Audit = { id: string; action: string; created_at: string };

export default function Team() {
  const { org, role, me } = useWorkspace();
  const isAdmin = role === "owner" || role === "admin";
  const assignable: Role[] =
    role === "owner" ? ["owner", "admin", "researcher", "viewer"] : ["researcher", "viewer"];

  const [members, setMembers] = useState<Member[] | null>(null);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [log, setLog] = useState<Audit[]>([]);
  const [error, setError] = useState<ApiError | null>(null);
  const [link, setLink] = useState("");

  const load = useCallback(async () => {
    const orgId = org.id;
    try {
      const [m, i, a] = await Promise.all([
        api<Member[]>("members", { orgId }),
        isAdmin ? api<Invitation[]>("invitations", { orgId }) : [],
        isAdmin ? api<Audit[]>("audit-log?limit=20", { orgId }) : [],
      ]);
      setMembers(m);
      setInvitations(i);
      setLog(a);
    } catch (e) {
      setError(e as ApiError);
    }
  }, [org.id, isAdmin]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  async function act(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e as ApiError);
    }
    await load();
  }

  async function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    setLink("");
    await act(async () => {
      const created = await api<{ token: string }>("invitations", {
        method: "POST",
        body,
        orgId: org.id,
      });
      // The token travels in the URL fragment, which servers never receive or log.
      setLink(`${location.origin}/invite#org=${org.id}&token=${created.token}`);
      form.reset();
    });
  }

  function remove(member: Member) {
    const leaving = member.user_id === me.id;
    if (!confirm(leaving ? "Leave this workspace?" : `Remove ${member.email}?`)) return;
    void act(async () => {
      await api(`members/${member.user_id}`, { method: "DELETE", orgId: org.id });
      if (leaving) {
        localStorage.removeItem("hs-org");
        location.reload();
      }
    });
  }

  if (!members) {
    return error ? <ErrorState message={error.message} onRetry={load} /> : <Loading />;
  }

  return (
    <div className="max-w-4xl space-y-6">
      <h1 className="text-2xl font-semibold">Team</h1>
      {error && <ErrorState message={error.message} requestId={error.requestId} />}

      <section className="panel overflow-x-auto">
        <h2 className="mb-2 font-semibold">Members</h2>
        <table className="w-full text-left">
          <thead className="muted text-sm">
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => {
              const manageable =
                role === "owner" || (role === "admin" && assignable.includes(m.role));
              return (
                <tr key={m.user_id}>
                  <td className="py-1 pr-3 break-all">{m.name}</td>
                  <td className="pr-3 break-all">{m.email}</td>
                  <td>
                    {manageable ? (
                      <select
                        aria-label={`Role for ${m.email}`}
                        className="field min-w-36"
                        value={m.role}
                        onChange={(e) => {
                          const next = e.target.value;
                          void act(() =>
                            api(`members/${m.user_id}`, {
                              method: "PATCH",
                              body: { role: next },
                              orgId: org.id,
                            }),
                          );
                        }}
                      >
                        {assignable.map((r) => (
                          <option key={r}>{r}</option>
                        ))}
                      </select>
                    ) : (
                      m.role
                    )}
                  </td>
                  <td className="text-right">
                    {(manageable || m.user_id === me.id) && (
                      <button type="button" className="btn" onClick={() => remove(m)}>
                        {m.user_id === me.id ? "Leave" : "Remove"}
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      {isAdmin && (
        <>
          <section className="panel space-y-3">
            <h2 className="font-semibold">Invite someone</h2>
            <form onSubmit={invite} className="flex flex-wrap items-end gap-3">
              <label className="grow">
                Email
                <input name="email" type="email" required className="field mt-1" />
              </label>
              <label>
                Role
                <select name="role" className="field mt-1" defaultValue="researcher">
                  {assignable.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </label>
              <button className="btn btn-primary">Create invitation</button>
            </form>
            {link && (
              <p className="break-all">
                Email is not set up yet, so send this link yourself. It is shown once:{" "}
                <code>{link}</code>
              </p>
            )}
            {invitations.map((i) => (
              <div key={i.id} className="flex items-center justify-between gap-3">
                <span>
                  {i.email} Â· {i.role} Â· expires {new Date(i.expires_at).toLocaleDateString()}
                </span>
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    act(() => api(`invitations/${i.id}`, { method: "DELETE", orgId: org.id }))
                  }
                >
                  Revoke
                </button>
              </div>
            ))}
          </section>

          <section className="panel">
            <h2 className="mb-2 font-semibold">Recent activity</h2>
            <ul className="text-sm">
              {log.map((entry) => (
                <li key={entry.id}>
                  <span className="muted">{new Date(entry.created_at).toLocaleString()}</span>{" "}
                  {entry.action}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
