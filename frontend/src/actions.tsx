import { useDialogFocus } from "./focus";
import React, { useEffect, useState } from "react";

import {
  Plus, X, GitMerge, GitPullRequest,
  ShieldCheck, ShieldOff, Check,
  MessageSquare, UserPlus, Trash2,
  KeyRound, Copy, RefreshCw
} from "lucide-react";

import { api } from "./api";

type Row = Record<string, any>;

type Props = {
  base: string;
  tab: string;
  role: string;
  refresh: () => void;
};

function ErrorMessage({ error }: { error: string }) {
  return error
    ? <div className="error" role="alert">{error}</div>
    : null;
}

function Dialog({
  title, children, close
}: {
  title: string;
  children: React.ReactNode;
  close: () => void;
}) {
  useDialogFocus();

  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") close();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [close]);

  return (
    <div className="overlay" onMouseDown={e => {
      if (e.target === e.currentTarget) close();
    }}>
      <section
        className="modal action-modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="modal-heading">
          <h2>{title}</h2>
          <button
            className="icon-button"
            onClick={close}
            aria-label="Close"
          ><X size={18}/></button>
        </div>
        {children}
      </section>
    </div>
  );
}

function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<void>) {
    if (busy) return;

    setError("");
    setBusy(true);

    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, run };
}

export function RepositoryActions({
  base, tab, role, refresh
}: Props) {
  const [dialog, setDialog] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [username, setUsername] = useState("");
  const [memberRole, setMemberRole] = useState("writer");
  const [source, setSource] = useState("");
  const [target, setTarget] = useState("main");
  const [branches, setBranches] = useState<Row[]>([]);

  const action = useAction();
  const [branchError, setBranchError] = useState("");

  const writable = role === "owner" || role === "writer";
  const owner = role === "owner";

  function open(kind: string) {
    setDialog(kind);
    setBranches([]);
    setBranchError("");
    setTitle("");
    setDescription("");
    setUsername("");
    setPriority("medium");
    setMemberRole("writer");
    setSource("");
    setTarget("main");
  }

  useEffect(() => {
    if (dialog !== "pull") return;

    let alive = true;

    api<Row[]>(base + "/branches")
      .then(result => {
        if (!alive) return;

        setBranches(result);

        const defaultTarget =
          result.find(b => b.name === "main")?.name
          || result[0]?.name || "";

        setTarget(defaultTarget);

        setSource(
          result.find(b => b.name !== defaultTarget)?.name
          || ""
        );
      })
      .catch(error => {
        if (alive) {
          setBranches([]);
          setBranchError(error.message);
        }
      });

    return () => { alive = false; };
  }, [dialog, base]);

  function complete() {
    setDialog("");
    refresh();
  }

  return (
    <>
      <div className="inline action-buttons">
        {writable && tab === "Issues" && (
          <button className="primary" onClick={() => open("issue")}>
            <Plus size={15}/>New issue
          </button>
        )}

        {writable && tab === "Pull requests" && (
          <button className="primary" onClick={() => open("pull")}>
            <GitPullRequest size={15}/>New pull request
          </button>
        )}

        {owner && tab === "Members" && (
          <button className="primary" onClick={() => open("member")}>
            <UserPlus size={15}/>Add collaborator
          </button>
        )}
      </div>

      {dialog && (
        <Dialog
          title={
            dialog === "issue" ? "Create issue"
            : dialog === "pull" ? "Open pull request"
            : "Add collaborator"
          }
          close={() => setDialog("")}
        >
          <form className="form" onSubmit={e => {
            e.preventDefault();

            void action.run(async () => {
              if (dialog === "issue") {
                await api(base + "/issues", "POST", {
                  title, description, priority
                });
              }

              if (dialog === "pull") {
                await api(base + "/pulls", "POST", {
                  title,
                  description,
                  source_branch: source,
                  target_branch: target
                });
              }

              if (dialog === "member") {
                await api(base + "/members", "POST", {
                  username, role: memberRole
                });
              }

              complete();
            });
          }}>
            {dialog === "member" ? (
              <>
                <label>Registered username</label>
                <input
                  autoFocus
                  required
                  minLength={3}
                  maxLength={40}
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                />

                <label>Repository permission</label>
                <select value={memberRole}
                  onChange={e => setMemberRole(e.target.value)}>
                  <option value="writer">Writer</option>
                  <option value="reader">Reader</option>
                </select>

                <div className="notice">
                  Access is granted immediately to this account.
                </div>
              </>
            ) : (
              <>
                <label>Title</label>
                <input
                  autoFocus
                  required
                  maxLength={200}
                  value={title}
                  onChange={e => setTitle(e.target.value)}
                />

                <label>Description</label>
                <textarea
                  maxLength={20000}
                  value={description}
                  onChange={e => setDescription(e.target.value)}
                />

                {dialog === "issue" && (
                  <>
                    <label>Priority</label>
                    <select value={priority}
                      onChange={e => setPriority(e.target.value)}>
                      {["low", "medium", "high", "critical"].map(p => (
                        <option key={p}>{p}</option>
                      ))}
                    </select>
                  </>
                )}

                {dialog === "pull" && (
                  <>
                    <label>Source branch</label>
                    <select required value={source}
                      onChange={e => setSource(e.target.value)}>
                      <option value="">Select branch</option>
                      {branches.map(b => (
                        <option key={b.name}>{b.name}</option>
                      ))}
                    </select>

                    <label>Target branch</label>
                    <select required value={target}
                      onChange={e => setTarget(e.target.value)}>
                      {branches.map(b => (
                        <option key={b.name}>{b.name}</option>
                      ))}
                    </select>

                    {branches.length < 2 && (
                      <div className="notice">
                        Two existing Git branches are required.
                      </div>
                    )}
                  </>
                )}
              </>
            )}

            <ErrorMessage error={action.error || branchError}/>

            <button
              className="primary"
              disabled={
                action.busy ||
                (dialog === "pull" &&
                  (!source || !target || source === target))
              }
            >
              {action.busy ? "Submitting…" : "Confirm"}
              <Check size={15}/>
            </button>
          </form>
        </Dialog>
      )}
    </>
  );
}

export function IssueControls({
  base, issue, role, refresh
}: {
  base: string;
  issue: Row;
  role: string;
  refresh: () => void;
}) {
  const [comment, setComment] = useState("");
  const [members, setMembers] = useState<Row[]>([]);
  const action = useAction();

  useEffect(() => {
    let alive = true;

    api<Row[]>(base + "/members")
      .then(result => {
        if (alive) setMembers(result);
      })
      .catch(() => {});

    return () => { alive = false; };
  }, [base]);

  if (role !== "owner" && role !== "writer") return null;

  const path = `${base}/issues/${issue.number}`;

  function update(data: Row) {
    void action.run(async () => {
      await api(path, "PATCH", data);
      refresh();
    });
  }

  return (
    <section className="action-section">
      <div className="eyebrow">Issue management</div>

      <div className="control-grid">
        <div>
          <label>Priority</label>
          <select
            disabled={action.busy}
            value={issue.priority}
            onChange={e => update({priority: e.target.value})}
          >
            {["low", "medium", "high", "critical"].map(p => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </div>

        <div>
          <label>Assignee</label>
          <select
            disabled={action.busy}
            value={issue.assignee_id ?? ""}
            onChange={e => update({
              assignee_id: e.target.value
                ? Number(e.target.value)
                : null
            })}
          >
            <option value="">Unassigned</option>

            {members.filter(m => m.role !== "reader").map(m => (
              <option key={m.user_id} value={m.user_id}>
                {m.username}
              </option>
            ))}
          </select>
        </div>
      </div>

      <form className="form" onSubmit={e => {
        e.preventDefault();

        void action.run(async () => {
          await api(path + "/comments", "POST", {
            body: comment
          });

          setComment("");
          refresh();
        });
      }}>
        <label>Add comment</label>

        <textarea
          required
          maxLength={10000}
          value={comment}
          onChange={e => setComment(e.target.value)}
          placeholder="Contribute to the discussion…"
        />

        <button
          className="secondary"
          disabled={action.busy || !comment.trim()}
        >
          <MessageSquare size={14}/>Post comment
        </button>
      </form>

      <button className="secondary" disabled={action.busy}
        onClick={() => update({
          status: issue.status === "open" ? "closed" : "open"
        })}>
        {issue.status === "open" ? "Close issue" : "Reopen issue"}
      </button>

      <ErrorMessage error={action.error}/>
    </section>
  );
}

export function PullControls({
  base, pull, role, refresh
}: {
  base: string;
  pull: Row;
  role: string;
  refresh: () => void;
}) {
  const [diff, setDiff] = useState<Row | null>(null);
  const [body, setBody] = useState("");
  const [diffError, setDiffError] = useState("");
  const [mergeNotice, setMergeNotice] = useState("");
  const action = useAction();

  const verification = pull.verification;
  const path = `${base}/pulls/${pull.number}`;

  const writable =
    role === "owner" || role === "writer";

  useEffect(() => {
    if (pull.status !== "open") return;

    let alive = true;

    setDiff(null);
    setDiffError("");

    api<Row>(path + "/diff")
      .then(result => {
        if (alive) setDiff(result);
      })
      .catch(e => {
        if (alive) setDiffError(e.message);
      });

    return () => { alive = false; };

  }, [
    path,
    pull.status,
    verification?.source_sha,
    verification?.target_sha
  ]);

  const currentDiff = Boolean(
    diff && verification &&
    diff.source_sha === verification.source_sha &&
    diff.target_sha === verification.target_sha &&
    !diff.truncated
  );

  function review(decision: string) {
    if (!currentDiff || !diff) return;

    void action.run(async () => {
      await api(path + "/reviews", "POST", {
        decision,
        source_sha: diff.source_sha,
        target_sha: diff.target_sha,
        body
      });

      setBody("");
      refresh();
    });
  }

  if (pull.status !== "open") {
    return (
      <div className="action-section">
        {pull.merged_sha && (
          <>
            <div className="eyebrow">Merged commit</div>
            <code className="break">{pull.merged_sha}</code>
          </>
        )}
        {mergeNotice && <p className="notice">{mergeNotice}</p>}
      </div>
    );
  }

  return (
    <section className="action-section">
      <div className="inline spread">
        <div className="eyebrow">Code comparison</div>
        <button className="icon-button" onClick={refresh}
          aria-label="Refresh pull request">
          <RefreshCw size={15}/>
        </button>
      </div>

      <div className="inline small mono">
        {pull.source_branch} → {pull.target_branch}
      </div>

      <ErrorMessage error={diffError}/>

      {diff ? (
        <div className="diff-view">
          {String(diff.diff).split("\n").map((line, i) => (
            <div key={i} className={
              line.startsWith("+") && !line.startsWith("+++")
                ? "diff-add"
                : line.startsWith("-") && !line.startsWith("---")
                  ? "diff-remove"
                  : line.startsWith("@@")
                    ? "diff-context"
                    : ""
            }>{line || " "}</div>
          ))}
        </div>
      ) : (
        <p className="muted small">Retrieving comparison…</p>
      )}

      {diff?.truncated && (
        <div className="error">
          Diff exceeds the preview limit. Review controls are
          disabled to avoid approving an incomplete comparison.
        </div>
      )}

      <div className="control-grid">
        <div className="gate">
          <span>Independent approvals</span>
          <strong>{verification?.approval_count ?? "—"}</strong>
        </div>

        <div className="gate">
          <span>CI and security</span>
          <strong className={
            verification?.quality_passed ? "positive" : "muted"
          }>
            {verification?.quality_passed ? "Passed" : "Not satisfied"}
          </strong>
        </div>
      </div>

      {(verification?.reviews || []).map((review: Row) => (
        <div className="finding" key={review.id}>
          <div className="inline spread">
            <strong>{review.reviewer}</strong>
            <span className={
              review.current ? "small" : "small muted"
            }>
              {review.current
                ? review.decision.replaceAll("_", " ")
                : "Outdated review"}
            </span>
          </div>
          {review.body && <p>{review.body}</p>}
        </div>
      ))}

      {writable && (
        <>
          <label>Review notes</label>
          <textarea
            maxLength={10000}
            value={body}
            onChange={e => setBody(e.target.value)}
            placeholder="Explain your review…"
          />

          <div className="inline wrap">
            <button className="secondary"
              disabled={action.busy || !currentDiff}
              onClick={() => review("approved")}>
              <Check size={15}/>Approve
            </button>

            <button className="secondary"
              disabled={action.busy || !currentDiff}
              onClick={() => review("changes_requested")}>
              Request changes
            </button>
          </div>
        </>
      )}

      {role === "owner" && (
        <button
          className="primary"
          disabled={action.busy || !verification?.mergeable}
          onClick={() => {
            if (!confirm("Merge this reviewed commit into the target branch?")) return;

            void action.run(async () => {
              const result = await api<Row>(
                path + "/merge", "POST"
              );

              setMergeNotice(
                result.enqueue_error ||
                (result.pipeline_id
                  ? `Merged. Target pipeline #${result.pipeline_id} queued.`
                  : "Merged. No new target pipeline was queued.")
              );

              refresh();
            });
          }}
        >
          <GitMerge size={16}/>Merge pull request
        </button>
      )}

      {writable && (
        <button
          className="secondary"
          disabled={action.busy}
          onClick={() => {
            if (!confirm("Close this pull request without merging?")) return;

            void action.run(async () => {
              await api(path + "/close", "POST");
              refresh();
            });
          }}
        >Close pull request</button>
      )}

      <ErrorMessage error={action.error}/>

      <p className="small muted">
        Reviews apply to the exact displayed commits.
        The server independently enforces all merge conditions.
      </p>
    </section>
  );
}

export function MemberControl({
  base, member, refresh
}: {
  base: string;
  member: Row;
  refresh: () => void;
}) {
  const action = useAction();

  if (member.role === "owner") return <span>Owner</span>;

  return (
    <div>
      <div className="inline">
        <select
          aria-label={`Permission for ${member.username}`}
          disabled={action.busy}
          value={member.role}
          onChange={e => {
            const role = e.target.value;

            void action.run(async () => {
              await api(base + "/members", "POST", {
                username: member.username, role
              });
              refresh();
            });
          }}
        >
          <option value="writer">Writer</option>
          <option value="reader">Reader</option>
        </select>

        <button
          className="icon-button"
          disabled={action.busy}
          aria-label={`Remove ${member.username}`}
          onClick={() => {
            if (!confirm(`Revoke access for ${member.username}?`)) return;

            void action.run(async () => {
              await api(
                base + "/members/" + member.user_id,
                "DELETE"
              );

              refresh();
            });
          }}
        ><Trash2 size={15}/></button>
      </div>

      <ErrorMessage error={action.error}/>
    </div>
  );
}

export function BranchProtection({
  base, role
}: {
  base: string;
  role: string;
}) {
  const [branches, setBranches] = useState<Row[]>([]);
  const [protectedBranches, setProtected] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const action = useAction();

  async function load() {
    try {
      const [all, protectedList] = await Promise.all([
        api<Row[]>(base + "/branches"),
        api<Row[]>(base + "/protected-branches")
      ]);

      setBranches(all);
      setProtected(protectedList.map(b => b.branch));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [base]);

  return (
    <section className="section">
      <div className="section-title">
        <h2><ShieldCheck size={18}/>Branch protection</h2>

        <button className="secondary" onClick={() => void load()}>
          <RefreshCw size={14}/>Refresh
        </button>
      </div>

      <div className="panel">
        <ErrorMessage error={error || action.error}/>

        {loading ? (
          <p className="muted small">Loading branch policies…</p>
        ) : !branches.length ? (
          <p className="muted small">Push your first Git branch to configure protection.</p>
        ) : branches.map(branch => {
          const locked = protectedBranches.includes(branch.name);

          return (
            <div className="health-row" key={branch.name}>
              <span className="mono">{branch.name}</span>

              <div className="inline">
                <span className={
                  locked ? "positive small" : "muted small"
                }>
                  {locked ? "Protected" : "Unprotected"}
                </span>

                {role === "owner" && (
                  <button
                    className="secondary"
                    disabled={action.busy}
                    onClick={() => {
                      if (locked && !confirm(
                        `Allow direct pushes to ${branch.name}?`
                      )) return;

                      void action.run(async () => {
                        if (locked) {
                          await api(
                            base + "/protected-branches/" +
                            encodeURIComponent(branch.name),
                            "DELETE"
                          );
                        } else {
                          await api(
                            base + "/protected-branches",
                            "POST",
                            {branch: branch.name}
                          );
                        }

                        await load();
                      });
                    }}
                  >
                    {locked
                      ? <ShieldOff size={14}/>
                      : <ShieldCheck size={14}/>}
                    {locked ? "Unprotect" : "Protect"}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function ReleaseVerify({
  base, artifact
}: {
  base: string;
  artifact: Row;
}) {
  const [result, setResult] = useState<Row | null>(null);
  const action = useAction();

  return (
    <div className="detail-stack">
      <button className="secondary"
        disabled={action.busy}
        onClick={() => void action.run(async () => {
          setResult(await api<Row>(
            `${base}/releases/${artifact.id}/verify`
          ));
        })}>
        <ShieldCheck size={14}/>
        {action.busy ? "Verifying…" : "Verify SHA-256"}
      </button>

      {result && (
        <span className={
          result.integrity === "verified"
            ? "positive small"
            : "negative small"
        }>
          {result.integrity}
        </span>
      )}

      <ErrorMessage error={action.error}/>
    </div>
  );
}

export function GitToken({
  username,
  refresh
}: {
  username: string;
  refresh: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [token, setNewToken] = useState("");
  const [copied, setCopied] = useState(false);
  const action = useAction();

  function close() {
    if (action.busy) return;
    setPassword("");
    setNewToken("");
    setCopied(false);
    setOpen(false);
  }

  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <div className="eyebrow">Developer credentials</div>
          <h3>Git access token</h3>
        </div>
        <KeyRound size={20}/>
      </div>

      <p className="muted small">
        Create a separate access token for native Git authentication.
        Tokens expire after 24 hours and can be revoked in your sessions.
      </p>

      <button className="secondary token-button"
        onClick={() => setOpen(true)}>
        <KeyRound size={14}/>Generate access token
      </button>

      {open && (
        <Dialog title="Git authentication" close={close}>
          {!token ? (
            <form className="form" onSubmit={e => {
              e.preventDefault();

              void action.run(async () => {
                const response = await fetch("/api/v1/auth/login", {
                  method: "POST",
                  headers: {
                    "Content-Type": "application/json"
                  },
                  body: JSON.stringify({username, password}),
                  cache: "no-store"
                });

                if (!response.ok) {
                  throw new Error(
                    `Authentication failed (${response.status})`
                  );
                }

                const result = await response.json();

                if (!result.access_token) {
                  throw new Error("Access token missing");
                }

                setNewToken(result.access_token);
                setPassword("");
                refresh();
              });
            }}>
              <label>Confirm your account password</label>
              <input
                type="password"
                autoComplete="current-password"
                required
                autoFocus
                maxLength={128}
                value={password}
                onChange={e => setPassword(e.target.value)}
              />

              <ErrorMessage error={action.error}/>

              <button className="primary" disabled={action.busy}>
                {action.busy ? "Generating…" : "Generate token"}
              </button>
            </form>
          ) : (
            <div className="form">
              <div className="notice">
                Copy this token now. It will not be displayed again
                after closing this dialog.
              </div>

              <input readOnly value={token}
                aria-label="Generated Git access token"/>

              <button className="primary"
                disabled={action.busy}
                onClick={() => {
                void action.run(async () => {
                  await navigator.clipboard.writeText(token);
                  setCopied(true);
                });
              }}>
                <Copy size={14}/>{copied ? "Copied" : "Copy token"}
              </button>

              <ErrorMessage error={action.error}/>

              <p className="small muted">
                Use {username} as the Git username and this token
                as the password. Do not commit it or share it.
              </p>
            </div>
          )}
        </Dialog>
      )}
    </section>
  );
}
