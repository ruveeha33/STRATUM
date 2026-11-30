import { MotionEngine } from "./motion";
import { House as HomeIcon } from "lucide-react";
import { Landing } from "./landing";
import { useDialogFocus } from "./focus";
import React, {
  useEffect,
  useState,
  useCallback,
  ReactNode
} from "react";

import { createRoot } from "react-dom/client";

import {
  Layers3, LayoutDashboard, FolderGit2,
  GitBranch, GitCommitHorizontal, GitPullRequest,
  Activity, ShieldCheck, Rocket, Package,
  Settings, CircleDot, Users, Search, Plus,
  ChevronRight, ChevronDown, ArrowUpRight,
  ArrowLeft, RefreshCw, LogOut, Folder,
  FileCode, Terminal, CheckCircle2, XCircle,
  Clock3, LockKeyhole, Copy, Download,
  X, Menu, Command, Server, Fingerprint
} from "lucide-react";

import { api, setToken, download, restoreToken } from "./api";
import "./style.css";
import "./premium.css";
import "@fontsource-variable/inter";
import "@fontsource/jetbrains-mono/400.css";
import "./dynamic.css";
import "./motion.css";
import {
  RepositoryTopology,
  IntelligentCode,
  usePointerMotion
} from "./dynamic";
import {
  StratumMark, Architecture,
  WorkspaceHero, ExecutionPath
} from "./visual";
import {
  RepositoryActions, IssueControls, PullControls,
  MemberControl, BranchProtection, ReleaseVerify,
  GitToken
} from "./actions";

type Row = Record<string, any>;

type Repository = {
  id: number;
  owner: string;
  name: string;
  description?: string;
  role?: string;
  created_at?: string;
};

type Identity = {
  id: number;
  username: string;
};

const engineering = [
  { name: "Code", icon: FolderGit2 },
  { name: "Commits", icon: GitCommitHorizontal },
  { name: "Pipelines", icon: Activity },
  { name: "Releases", icon: Package },
  { name: "Deployments", icon: Rocket },
  { name: "Security", icon: ShieldCheck },
  { name: "Issues", icon: CircleDot },
  { name: "Pull requests", icon: GitPullRequest },
  { name: "Members", icon: Users }
];

function date(value?: string) {
  if (!value) return "—";

  const parsed = new Date(value);

  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit"
      });
}

function repositoryPath(repo: Repository) {
  return `/repositories/${encodeURIComponent(repo.owner)}/${encodeURIComponent(repo.name)}`;
}

function Status({ value }: { value?: string }) {
  const status = value || "unknown";

  const tone = [
    "passed", "deployed", "operational",
    "verified", "approved", "merged"
  ].includes(status)
    ? "positive"
    : [
        "failed", "blocked", "error",
        "critical", "high", "changes_requested", "degraded"
      ].includes(status)
      ? "negative"
      : [
          "queued", "pending", "running",
          "verifying", "medium", "incomplete"
        ].includes(status)
        ? "pending"
        : "neutral";

  return (
    <span className={`status ${tone} ${status}`}>
      <span className="status-dot"/>
      {status.replaceAll("_", " ")}
    </span>
  );
}

function Logo() {
  return (
    <div className="brand">
      <StratumMark size={29}/>
      <span>STRATUM<span className="brand-period">.</span></span>
    </div>
  );
}

function Empty({
  title,
  description
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="empty">
      <Layers3 size={26} strokeWidth={1}/>
      <h3>{title}</h3>
      <p>{description}</p>
    </div>
  );
}

function Loading() {
  return <div className="loading" role="status"><span/>Retrieving live data…</div>;
}

function ErrorText({ message }: { message: string }) {
  return message
    ? <div className="error" role="alert">{message}</div>
    : null;
}

function Heading({
  eyebrow,
  title,
  description,
  children
}: {
  eyebrow: string;
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      <div className="heading-actions">{children}</div>
    </header>
  );
}

function useData<T>(
  path: string | null,
  interval = 0
) {
  const [snapshot, setSnapshot] = useState<{
    path: string | null;
    value: T;
  } | null>(null);

  const data = snapshot?.path === path
    ? snapshot?.value ?? null
    : null;
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);

  const refresh = useCallback(
    () => setRevision(v => v + 1),
    []
  );

  useEffect(() => {
    if (!path) {
      setSnapshot(null);
      setError("");
      setLoading(false);
      return;
    }

    let alive = true;
    let busy = false;
    const controller = new AbortController();

    setLoading(true);
    setError("");

    async function load() {
      if (busy || !alive) return;
      busy = true;

      try {
        const result = await api<T>(
          path!, "GET", undefined, controller.signal
        );

        if (alive) {
          setSnapshot({path, value: result});
          setError("");
        }
      } catch (e) {
        if (alive) setError((e as Error).message);
      } finally {
        busy = false;
        if (alive) setLoading(false);
      }
    }

    void load();

    const timer = interval
      ? window.setInterval(load, interval)
      : undefined;

    return () => {
      alive = false;
      controller.abort();
      if (timer) clearInterval(timer);
    };
  }, [path, interval, revision]);

  return { data, error, loading, refresh };
}

function Modal({
  title,
  children,
  close
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  useDialogFocus();

  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (event.key === "Escape") close();
    }

    window.addEventListener("keydown", key);

    return () => window.removeEventListener("keydown", key);
  }, [close]);

  return (
    <div className="overlay" onMouseDown={e => {
      if (e.target === e.currentTarget) close();
    }}>
      <section className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-heading">
          <h2>{title}</h2>
          <button className="icon-button" onClick={close} aria-label="Close">
            <X size={18}/>
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}

function Auth({ login }: { login: (user: Identity) => void }) {
  const [register, setRegister] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);

    try {
      if (register) {
        await api("/auth/register", "POST", {
          username, password
        });
      }

      const session = await api("/auth/login", "POST", {
        username, password
      });

      setToken(session.access_token);

      const identity = await api<Identity>("/auth/me");

      login(identity);
    } catch (e) {
      setToken("");
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-screen">
      <div className="auth-art">
        <Logo/>
        <Architecture/>
        <div className="auth-statement">
          <div className="eyebrow">Independent infrastructure</div>
          <h1>Build with<br/>intention.</h1>
          <p>Own your source. Own your infrastructure.</p>
        </div>
        <div className="auth-footer">STRATUM SYSTEMS / LOCAL INSTANCE</div>
      </div>

      <div className="auth-panel">
        <form className="auth-form" onSubmit={submit}>
          <div className="eyebrow">Secure workspace</div>
          <h2>{register ? "Create your account." : "Welcome back."}</h2>
          <p>{register
            ? "Establish your engineering identity."
            : "Access your independent engineering workspace."}</p>

          <label>Username</label>
          <input
            required
            minLength={3}
            maxLength={40}
            autoComplete="username"
            value={username}
            onChange={e => setUsername(e.target.value)}
            placeholder="your-username"
          />

          <label>Password</label>
          <input
            required
            minLength={register ? 12 : 1}
            maxLength={128}
            autoComplete={register ? "new-password" : "current-password"}
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            placeholder="Enter your password"
          />

          <ErrorText message={error}/>

          <button className="primary" disabled={busy}>
            {busy ? "Authenticating…" : register ? "Create account" : "Sign in"}
            <ArrowUpRight size={16}/>
          </button>

          <button type="button" className="text-button" onClick={() => {
            setRegister(!register);
            setError("");
          }}>
            {register ? "Already registered? Sign in" : "New workspace? Create an account"}
          </button>

          <div className="auth-notice">
            <LockKeyhole size={13}/>
            Private, self-hosted engineering infrastructure
          </div>
        </form>
      </div>
    </div>
  );
}

function RepoCard({
  repo,
  open
}: {
  repo: Repository;
  open: () => void;
}) {
  return (
    <button className="repo-card" onClick={open}>
      <div className="repo-card-top">
        <FolderGit2 size={21} strokeWidth={1.5}/>
        <ArrowUpRight size={16}/>
      </div>
      <div className="eyebrow">{repo.owner}</div>
      <h3>{repo.name}</h3>
      <p>{repo.description || "No description provided."}</p>
      <div className="repo-card-footer">
        <span><LockKeyhole size={12}/>Private</span>
        <span>{repo.role || "owner"}</span>
      </div>
    </button>
  );
}

function Overview({
  repos,
  open
}: {
  repos: Repository[];
  open: (repo: Repository) => void;
}) {
  const { data, loading, error } = useData<Row>(
    "/account/overview", 5000
  );

  const health = useData<Row>("/health", 10000);

  const metrics = [
    ["Owned repositories", data?.repositories, FolderGit2],
    [
      "Pipeline success",
      data?.pipeline_success_rate == null
        ? "—"
        : `${data.pipeline_success_rate}%`,
      Activity
    ],
    ["Release artifacts", data?.releases, Package],
    ["Active deployments", data?.active_deployments, Rocket]
  ] as const;

  const status = data?.pipeline_status || {};
  const total = data?.pipelines || 0;

  return (
    <>
      <WorkspaceHero operational={health.data?.status}/>

      <div className="intelligence-heading">
        <span>01 / WORKSPACE INTELLIGENCE</span>
        <Status value={health.data?.status || "unknown"}/>
      </div>

      <ErrorText message={error}/>
      <ErrorText message={health.error}/>

      <div className="metrics">
        {metrics.map(([name, value, Icon]) => (
          <article className="metric" key={name}>
            <div className="metric-label">
              {name}<Icon size={15}/>
            </div>
            <div className="metric-value">
              {loading && !data ? "—" : value ?? "—"}
            </div>
            <div className="micro">ACCOUNT-SCOPED</div>
          </article>
        ))}
      </div>

      <ExecutionPath/>

      <div className="intelligence-heading">
        <span>02 / OPERATIONAL INTELLIGENCE</span>
        <span>LIVE API</span>
      </div>

      <div className="overview-grid">
        <section className="panel">
          <div className="panel-header">
            <div><div className="eyebrow">Execution intelligence</div><h3>Pipeline activity</h3></div>
            <Activity size={19}/>
          </div>

          <div className="pipeline-total">{data?.pipelines ?? "—"}</div>
          <p className="muted small">Recorded pipeline runs</p>

          <div className="distribution">
            {["passed", "failed", "running", "queued", "cancelled"].map(s => (
              <div key={s} className={`segment ${s}`} style={{
                width: total ? `${(status[s] || 0) / total * 100}%` : "0%"
              }}/>
            ))}
          </div>

          <div className="distribution-labels">
            {["passed", "failed", "running", "queued", "cancelled"].map(s => (
              <div key={s}>
                <Status value={s}/>
                <strong>{data ? status[s] || 0 : "—"}</strong>
              </div>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="panel-header">
            <div><div className="eyebrow">Infrastructure</div><h3>System health</h3></div>
            <Server size={19}/>
          </div>

          {health.loading && <Loading/>}

          {Object.entries(health.data?.services || {}).map(([key, value]) => (
            <div className="health-row" key={key}>
              <span>{key}</span>
              <Status value={
                typeof value === "string"
                  ? value
                  : value === true ? "operational"
                    : value === false ? "degraded" : "unknown"
              }/>
            </div>
          ))}

          <div className="panel-footnote">
            Status reported by the platform health API.
          </div>
        </section>
      </div>

      <section className="section">
        <div className="section-title">
          <h2>Repository directory.</h2>
          <span className="muted small">{repos.length} accessible</span>
        </div>

        {repos.length === 0
          ? <Empty title="Your workspace is empty."
              description="Create your first repository to start building."/>
          : <div className="repo-grid">
              {repos.slice(0, 6).map(repo => (
                <RepoCard key={repo.id} repo={repo} open={() => open(repo)}/>
              ))}
            </div>}
      </section>
    </>
  );
}

function CreateRepository({
  close,
  created
}: {
  close: () => void;
  created: (repo: Repository) => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <Modal title="Create repository" close={close}>
      <form className="form" onSubmit={async e => {
        e.preventDefault();
        setBusy(true);
        setError("");

        try {
          const repo = await api<Repository>(
            "/repositories", "POST", { name, description }
          );

          created(repo);
        } catch (e) {
          setError((e as Error).message);
        } finally {
          setBusy(false);
        }
      }}>
        <label>Repository name</label>
        <input
          autoFocus
          required
          pattern={"[a-z0-9][a-z0-9_\\-]{0,79}"}
          maxLength={80}
          value={name}
          onChange={e => setName(e.target.value)}
          placeholder="my-project"
        />
        <label>Description</label>
        <textarea maxLength={1000} value={description}
          onChange={e => setDescription(e.target.value)}/>
        <div className="notice"><LockKeyhole size={14}/>Repository visibility: private</div>
        <ErrorText message={error}/>
        <button className="primary" disabled={busy}>
          {busy ? "Creating…" : "Create repository"}<Plus size={16}/>
        </button>
      </form>
    </Modal>
  );
}

function CodeExplorer({ repo }: { repo: Repository }) {
  const base = repositoryPath(repo);
  const details = useData<Row>(base, 5000);
  const branches = useData<Row[]>(base + "/branches", 10000);

  const [ref, setRef] = useState("HEAD");
  const [path, setPath] = useState("");
  const [file, setFile] = useState("");
  const [copied, setCopied] = useState(false);

  const tree = useData<Row>(
    details.data && !details.data.empty
      ? base + `/tree?ref=${encodeURIComponent(ref)}&path=${encodeURIComponent(path)}`
      : null,
    5000
  );

  const content = useData<Row>(
    file
      ? base + `/file?ref=${encodeURIComponent(ref)}&path=${encodeURIComponent(file)}`
      : null,
    5000
  );

  const clone = `http://127.0.0.1:8765/git/${repo.owner}/${repo.name}.git`;

  return (
    <>
      <div className="toolbar">
        <div className="inline">
          <GitBranch size={15}/>
          <select value={ref} onChange={e => {
            setRef(e.target.value);
            setFile("");
            setPath("");
          }}>
            <option value="HEAD">Default branch</option>
            {branches.data?.map(b => (
              <option key={b.name} value={`refs/heads/${b.name}`}>{b.name}</option>
            ))}
          </select>
        </div>

        <button className="secondary" onClick={async () => {
          try {
            await navigator.clipboard.writeText(clone);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          } catch {
            window.prompt("Clone URL", clone);
          }
        }}>
          <Copy size={14}/>{copied ? "Copied" : "Clone URL"}
        </button>

        <button className="icon-button" onClick={() => {
          details.refresh();
          branches.refresh();
          tree.refresh();
          content.refresh();
        }} aria-label="Refresh repository">
          <RefreshCw size={15}/>
        </button>
      </div>

      <ErrorText message={details.error || branches.error}/>

      {details.loading && <Loading/>}

      {details.data?.empty ? (
        <section className="panel">
          <div className="eyebrow">Initialize your source</div>
          <h2>Ready for your first push.</h2>
          <p className="muted">Use your STRATUM username and an active access token for Git authentication.</p>
          <pre className="code">{`git init -b main
git add .
git commit -m "Initial commit"
git remote add origin ${clone}
git push -u origin main`}</pre>
        </section>
      ) : (
        <div className="panel flush">
          <div className="file-breadcrumb">
            <button onClick={() => {
              setPath("");
              setFile("");
            }}>{repo.name}</button>

            {(file || path).split("/").filter(Boolean).map((part, i, parts) => (
              <React.Fragment key={i}>
                <ChevronRight size={13}/>
                <button onClick={() => {
                  if (file && i === parts.length - 1) return;
                  setFile("");
                  setPath(parts.slice(0, i + 1).join("/"));
                }}>{part}</button>
              </React.Fragment>
            ))}
          </div>

          {file ? (
            <>
              <div className="toolbar compact">
                <button className="secondary" onClick={() => setFile("")}>
                  <ArrowLeft size={14}/>Back to directory
                </button>
                <span className="muted small">
                  {content.data?.size ?? "—"} bytes
                </span>
              </div>

              <ErrorText message={content.error}/>

              {content.loading ? <Loading/> : (
                <IntelligentCode
                  key={`${ref}:${file}`}
                  path={file}
                  content={
                    content.data?.encoding === "base64"
                      ? "Binary file preview unavailable."
                      : String(content.data?.content ?? "")
                  }
                />
              )}
            </>
          ) : (
            <>
              <ErrorText message={tree.error}/>
              {tree.loading && <Loading/>}

              {path && (
                <button className="file-row" onClick={() => {
                  setPath(path.split("/").slice(0, -1).join("/"));
                }}>
                  <Folder size={16}/>..
                </button>
              )}

              {tree.data?.entries?.map((item: Row) => (
                <button className="file-row" key={item.name} onClick={() => {
                  const next = [path, item.name].filter(Boolean).join("/");
                  if (item.kind === "tree" || item.type === "tree") {
                    setPath(next);
                  } else {
                    setFile(next);
                  }
                }}>
                  {item.kind === "tree" || item.type === "tree"
                    ? <Folder size={16}/>
                    : <FileCode size={16}/>}
                  <span>{item.name}</span>
                  <ChevronRight size={13} className="row-arrow"/>
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </>
  );
}

type Column = {
  label: string;
  render: (row: Row) => ReactNode;
};

function DataTable({
  rows,
  columns,
  open
}: {
  rows: Row[];
  columns: Column[];
  open?: (row: Row) => void;
}) {
  if (!rows.length) {
    return <Empty title="No records yet." description="New activity will appear here automatically."/>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map(c => <th key={c.label}>{c.label}</th>)}
            {open && <th/>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id ?? r.sha ?? r.number ?? i}>
              {columns.map((c, columnIndex) => (
                <td key={c.label}>
                  {open && columnIndex === 0 ? (
                    <button
                      type="button"
                      className="record-title-link"
                      onClick={() => open(r)}
                    >
                      {c.render(r)}
                    </button>
                  ) : c.render(r)}
                </td>
              ))}
              {open && <td>
                <button className="icon-button" onClick={() => open(r)} aria-label={`Open record ${i + 1}`}>
                  <ChevronRight size={15}/>
                </button>
              </td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PipelineGraph({ steps }: { steps: Row[] }) {
  return (
    <div className="pipeline-graph">
      {steps.map((step, i) => (
        <React.Fragment key={step.id ?? i}>
          {i > 0 && <div className="pipeline-connector"/>}
          <div className="pipeline-node">
            {step.status === "passed"
              ? <CheckCircle2 size={20} className="positive"/>
              : step.status === "failed"
              ? <XCircle size={20} className="negative"/>
              : <Clock3 size={20} className="pending"/>}
            <strong>{step.name}</strong>
            <Status value={step.status}/>
          </div>
        </React.Fragment>
      ))}
    </div>
  );
}

function PipelineDetails({ base, id }: { base: string; id: number }) {
  const { data, loading, error } = useData<Row>(
    `${base}/pipelines/${id}`, 3000
  );

  const source = useData<Row>(`${base}/security/${id}`, 3000);
  const supply = useData<Row>(`${base}/supply-chain/${id}`, 3000);

  return (
    <div className="detail-stack">
      <ErrorText message={error}/>
      {loading && <Loading/>}

      {data && (
        <>
          <div className="inline spread">
            <h3>{data.workflow_name}</h3>
            <Status value={data.status}/>
          </div>
          <div className="mono muted small">{data.commit_sha}</div>

          <div className="gate-grid">
            <div className="gate">
              <ShieldCheck size={16}/>
              <span>Source security</span>
              <Status value={source.data?.status || "unknown"}/>
            </div>
            <div className="gate">
              <Package size={16}/>
              <span>Supply chain</span>
              <Status value={supply.data?.status || "unknown"}/>
            </div>
          </div>

          {data.error && <ErrorText message={data.error}/>}

          <PipelineGraph steps={data.steps || []}/>

          {(data.steps || []).map((step: Row) => (
            <details className="log-step" key={step.id}>
              <summary>
                <Terminal size={15}/>
                {step.name}
                <Status value={step.status}/>
              </summary>
              <pre className="code">{step.output || "No output recorded."}</pre>
            </details>
          ))}
        </>
      )}
    </div>
  );
}

function Security({ base }: { base: string }) {
  const [type, setType] = useState("security");
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState("");

  const reports = useData<Row[]>(`${base}/${type}`, 5000);

  const report = useData<Row>(
    selected !== null ? `${base}/${type}/${selected}` : null
  );

  return (
    <>
      <div className="toolbar">
        <button className={type === "security" ? "primary" : "secondary"} onClick={() => {
          setType("security"); setSelected(null); setError("");
        }}>Source security</button>

        <button className={type === "supply-chain" ? "primary" : "secondary"} onClick={() => {
          setType("supply-chain"); setSelected(null); setError("");
        }}>Supply chain</button>
      </div>

      <ErrorText message={reports.error}/>

      {reports.loading ? <Loading/> : (
        <DataTable rows={reports.data || []}
          columns={[
            { label: "Pipeline", render: r => `#${r.run_id}` },
            { label: "Status", render: r => <Status value={r.status}/> },
            {
              label: "Findings",
              render: r => r.finding_count ?? r.vulnerability_count ?? 0
            },
            { label: "Scanned", render: r => date(r.created_at) }
          ]}
          open={r => setSelected(r.run_id)}
        />
      )}

      {selected !== null && (
        <Modal title={`Security report #${selected}`} close={() => setSelected(null)}>
          <ErrorText message={report.error || error}/>
          {report.loading && <Loading/>}

          {report.data && (
            <div className="detail-stack">
              <Status value={report.data.status}/>
              <div className="mono small muted">{report.data.commit_sha}</div>

              {report.data.error && <ErrorText message={report.data.error}/>}

              {type === "supply-chain" && (
                <button className="secondary" onClick={() => {
                  download(`${base}/supply-chain/${selected}/sbom`, `sbom-${selected}.json`)
                    .catch(e => setError(e.message));
                }}><Download size={14}/>Download CycloneDX SBOM</button>
              )}

              <p className="small muted">
                {type === "security"
                  ? "Credential pattern inspection of the committed source."
                  : "Known advisories for supported committed manifests. Not a complete runtime inventory."}
              </p>

              {!(report.data.findings || []).length && (
                <Empty title="No findings recorded." description="Review scan status and coverage before interpreting this result."/>
              )}

              {(report.data.findings || []).map((f: Row, i: number) => (
                <div className="finding" key={i}>
                  <div className="inline spread">
                    <span className="mono small">{f.rule_id || f.id}</span>
                    <Status value={f.severity}/>
                  </div>
                  <h3>{f.title || f.summary}</h3>
                  <p className="muted small">
                    {f.path ? `${f.path}:${f.line}` : `${f.package}@${f.version}`}
                  </p>
                  <p>{f.remediation}</p>
                  {f.id && <a target="_blank" rel="noreferrer"
                    href={`https://osv.dev/vulnerability/${encodeURIComponent(f.id)}`}>
                    View published advisory <ArrowUpRight size={12}/>
                  </a>}
                </div>
              ))}
            </div>
          )}
        </Modal>
      )}
    </>
  );
}

function RepositoryView({
  repo,
  tab,
  setTab
}: {
  repo: Repository;
  tab: string;
  setTab: (tab: string) => void;
}) {
  const base = repositoryPath(repo);

  const endpoints: Record<string, string> = {
    Commits: "/commits",
    Pipelines: "/pipelines",
    Releases: "/releases",
    Deployments: "/deployments",
    Issues: "/issues",
    "Pull requests": "/pulls",
    Members: "/members"
  };

  const records = useData<Row[]>(
    endpoints[tab] ? base + endpoints[tab] : null,
    5000
  );

  const [selected, setSelected] = useState<Row | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setSelected(null);
    setError("");
  }, [tab, repo.id]);

  const detailPath = selected && tab !== "Pipelines"
    ? tab === "Commits"
      ? `${base}/commits/${selected.sha}/diff`
      : tab === "Issues"
        ? `${base}/issues/${selected.number}`
        : tab === "Pull requests"
          ? `${base}/pulls/${selected.number}`
          : null
    : null;

  const detail = useData<Row>(
    detailPath,
    tab === "Pull requests" || tab === "Issues"
      ? 5000
      : 0
  );

  const columns: Record<string, Column[]> = {
    Commits: [
      { label: "Commit", render: r => r.message },
      { label: "Author", render: r => r.author },
      { label: "SHA", render: r => <code>{r.short_sha || r.sha?.slice(0, 8)}</code> },
      { label: "Date", render: r => date(r.date) }
    ],
    Pipelines: [
      { label: "Workflow", render: r => <strong>{r.workflow_name}</strong> },
      { label: "Branch", render: r => r.branch },
      { label: "Run", render: r => `#${r.id}` },
      { label: "Status", render: r => <Status value={r.status}/> },
      { label: "Created", render: r => date(r.created_at) }
    ],
    Releases: [
      { label: "Release", render: r => r.version },
      { label: "Artifact", render: r => r.filename },
      { label: "Bytes", render: r => r.size_bytes },
      { label: "Integrity", render: r =>
        <ReleaseVerify base={base} artifact={r}/>
      },
      { label: "Download", render: r => (
        <button className="secondary" onClick={() => {
          download(`${base}/releases/${r.id}/download`, r.filename)
            .catch(e => setError(e.message));
        }}><Download size={13}/>Download</button>
      )}
    ],
    Deployments: [
      { label: "Environment", render: r => r.environment },
      { label: "Deployment", render: r => `#${r.id}` },
      { label: "Status", render: r => <Status value={r.status}/> },
      { label: "Active", render: r => r.active ? "Yes" : "No" },
      { label: "Application", render: r => r.active ? (
        <a target="_blank" rel="noreferrer"
          href={`http://127.0.0.1:8766/apps/${repo.id}/${encodeURIComponent(r.environment)}/`}>
          Open <ArrowUpRight size={13}/>
        </a>
      ) : "—" }
    ],
    Issues: [
      { label: "Issue", render: r => `#${r.number} ${r.title}` },
      { label: "Status", render: r => <Status value={r.status}/> },
      { label: "Priority", render: r => <Status value={r.priority}/> },
      { label: "Assignee", render: r => r.assignee || "Unassigned" }
    ],
    "Pull requests": [
      { label: "Pull request", render: r => `#${r.number} ${r.title}` },
      { label: "Branches", render: r => `${r.source_branch} → ${r.target_branch}` },
      { label: "Status", render: r => <Status value={r.status}/> },
      { label: "Author", render: r => r.author }
    ],
    Members: [
      { label: "Member", render: r => r.username },
      { label: "Role", render: r =>
        repo.role === "owner"
          ? <MemberControl
              base={base}
              member={r}
              refresh={records.refresh}
            />
          : r.role
      },
      { label: "Joined", render: r => date(r.created_at) }
    ]
  };

  return (
    <>
      <Heading eyebrow={`Repositories / ${repo.owner}`}
        title={repo.name}
        description={repo.description || "Private engineering repository."}>
        <span className="notice"><LockKeyhole size={13}/>Private</span>
        <span className="notice">{repo.role || "owner"}</span>
      </Heading>

      <nav className="repo-tabs">
        {engineering.map(({ name, icon: Icon }) => (
          <button key={name}
            className={tab === name ? "active" : ""}
            onClick={() => setTab(name)}>
            <Icon size={15}/>{name}
          </button>
        ))}
      </nav>

      {tab === "Code" && (
        <>
          <RepositoryTopology
            key={`topology-${repo.id}`}
            base={base}
            name={repo.name}
            navigate={setTab}
          />
          <CodeExplorer key={repo.id} repo={repo}/>
          <BranchProtection
            base={base}
            role={repo.role || "reader"}
          />
        </>
      )}
      {tab === "Security" && <Security base={base}/>}

      {endpoints[tab] && (
        <>
          <div className="section-title">
            <h2>{tab}</h2>
            <div className="inline wrap">
              <RepositoryActions
                key={`${repo.id}-${tab}`}
                base={base}
                tab={tab}
                role={repo.role || "reader"}
                refresh={records.refresh}
              />
              <button className="secondary" onClick={records.refresh}>
                <RefreshCw size={14}/>Refresh
              </button>
            </div>
          </div>

          <ErrorText message={records.error || error}/>

          {records.loading && !records.data ? <Loading/> : (
            <DataTable rows={records.data || []}
              columns={columns[tab]}
              open={["Commits", "Pipelines", "Issues", "Pull requests"].includes(tab)
                ? setSelected : undefined}
            />
          )}
        </>
      )}

      {selected && (
        <Modal title={`${tab} / ${selected.number ?? selected.id ?? selected.short_sha}`}
          close={() => setSelected(null)}>
          {tab === "Pipelines" ? (
            <PipelineDetails base={base} id={selected.id}/>
          ) : (
            <>
              <ErrorText message={detail.error}/>
              {detail.loading && !detail.data && <Loading/>}
              {detail.data && (
                <div className="detail-stack">
                  {tab === "Commits" ? (
                    <pre className="code">{detail.data.diff}</pre>
                  ) : (
                    <>
                      <h3>{detail.data.title}</h3>
                      <Status value={detail.data.status}/>
                      <p>{detail.data.description || "No description."}</p>
                      {detail.data.verification && (
                        <section className="panel">
                          <h3>Merge verification</h3>
                          <Status value={detail.data.verification.mergeable ? "passed" : "blocked"}/>
                          {(detail.data.verification.blocking_reasons || []).map((reason: string) => (
                            <p className="muted small" key={reason}>{reason}</p>
                          ))}
                        </section>
                      )}
                      {(detail.data.comments || []).map((comment: Row) => (
                        <section className="finding" key={comment.id}>
                          <strong>{comment.author}</strong>
                          <p>{comment.body}</p>
                        </section>
                      ))}

                      {tab === "Issues" && (
                        <IssueControls
                          base={base}
                          issue={detail.data}
                          role={repo.role || "reader"}
                          refresh={() => {
                            detail.refresh();
                            records.refresh();
                          }}
                        />
                      )}

                      {tab === "Pull requests" && (
                        <PullControls
                          base={base}
                          pull={detail.data}
                          role={repo.role || "reader"}
                          refresh={() => {
                            detail.refresh();
                            records.refresh();
                          }}
                        />
                      )}
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </Modal>
      )}
    </>
  );
}

function Account({ user }: { user: Identity }) {
  const sessions = useData<Row[]>("/account/sessions");
  const audit = useData<Row[]>("/account/audit", 10000);
  const integrity = useData<Row>("/account/audit/verify", 10000);
  const [error, setError] = useState("");

  return (
    <>
      <Heading eyebrow="Identity / Settings" title="Your account."
        description={`Authenticated as ${user.username}`}/>

      <ErrorText message={error || sessions.error || audit.error || integrity.error}/>

      <GitToken username={user.username} refresh={sessions.refresh}/>

      <section className="section">
        <div className="section-title">
          <h2>Active sessions</h2>
        </div>

        <DataTable rows={sessions.data || []} columns={[
          { label: "Session", render: r => `#${r.id}${r.current ? " · Current" : ""}` },
          { label: "Created", render: r => date(r.created_at) },
          { label: "Expires", render: r => date(r.expires_at) },
          { label: "Action", render: r => r.current ? "Current session" : (
            <button className="secondary" onClick={async () => {
              if (!confirm("Revoke this access token?")) return;

              try {
                await api(`/account/sessions/${r.id}`, "DELETE");
                sessions.refresh();
                audit.refresh();
                integrity.refresh();
              } catch (e) {
                setError((e as Error).message);
              }
            }}>Revoke</button>
          )}
        ]}/>
      </section>

      <section className="section">
        <div className="section-title">
          <h2><Fingerprint size={20}/>Audit integrity</h2>
          <Status value={integrity.data?.integrity || "unknown"}/>
        </div>

        <div className="panel">
          <div className="metric-value">{integrity.data?.verified_events ?? "—"}</div>
          <p className="muted">Cryptographically verified audit events</p>
          <div className="mono small break">{integrity.data?.head_hash}</div>
        </div>
      </section>

      <section className="section">
        <div className="section-title"><h2>Activity history</h2></div>
        <DataTable rows={audit.data || []} columns={[
          { label: "Event", render: r => r.event_type },
          { label: "Operation", render: r => r.payload?.method },
          { label: "Response", render: r => r.payload?.status_code },
          { label: "Date", render: r => date(r.created_at) }
        ]}/>
      </section>
    </>
  );
}

function App() {
  usePointerMotion();

  const [restoring, setRestoring] = useState(true);
  const [user, setUser] = useState<Identity | null>(null);
  const [page, setPage] = useState("Overview");
  const [repo, setRepo] = useState<Repository | null>(null);

  const [pendingRepository, setPendingRepository] =
    useState<Repository | null>(null);
  const [tab, setTab] = useState("Code");
  const [create, setCreate] = useState(false);
  const [palette, setPalette] = useState(false);
  const [search, setSearch] = useState("");
  const [repoSearch, setRepoSearch] = useState("");
  const [mobile, setMobile] = useState(false);

  const repos = useData<Repository[]>(
    user ? "/repositories" : null,
    10000
  );

  const reset = useCallback(() => {
    setToken("");
    window.history.replaceState(
      null, "", window.location.pathname + "#/overview"
    );
    setUser(null);
    setRepo(null);
    setSearch("");
    setRepoSearch("");
    setPendingRepository(null);
    setMobile(false);
    setPage("Overview");
    setPalette(false);
    setCreate(false);
  }, []);

  useEffect(() => {
    window.addEventListener("stratum:unauthorized", reset);
    return () => window.removeEventListener("stratum:unauthorized", reset);
  }, [reset]);

  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (user) {
          setPalette(v => !v);
          setSearch("");
        }
      }
    }

    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [user]);

  useEffect(() => {
    let alive = true;

    async function restore() {
      try {
        if (restoreToken()) {
          const identity = await api<Identity>("/auth/me");
          if (alive) setUser(identity);
        }
      } catch {
        if (alive) setToken("");
      } finally {
        if (alive) setRestoring(false);
      }
    }

    void restore();

    return () => { alive = false; };
  }, []);

  // Restore navigation from hash routes.
  useEffect(() => {
    if (!user) return;

    function readRoute() {
      const hash = window.location.hash.slice(1);

      const parts = hash.split("/").filter(Boolean);

      if (parts[0] === "account") {
        setRepo(null);
        setPage("Account");
        return;
      }

      if (parts[0] === "repositories" && parts.length === 1) {
        setRepo(null);
        setPage("Repositories");
        return;
      }

      if (parts[0] === "repository" && parts.length >= 3) {
        if (!repos.data) return;

        try {
          const owner = decodeURIComponent(parts[1]);
          const name = decodeURIComponent(parts[2]);

          const listed = repos.data.find(r =>
            r.owner === owner && r.name === name
          );

          const found = listed || (
            pendingRepository?.owner === owner &&
            pendingRepository?.name === name
              ? pendingRepository
              : undefined
          );

          if (
            listed &&
            pendingRepository?.id === listed.id
          ) {
            setPendingRepository(null);
          }

          if (found) {
            setRepo(found);
            setPage("Repository");

            const requestedTab = decodeURIComponent(
              parts[3] || "Code"
            );

            setTab(
              engineering.some(t => t.name === requestedTab)
                ? requestedTab : "Code"
            );

            return;
          }
        } catch {}
      }

      setRepo(null);
      setPage("Overview");
    }

    readRoute();

    window.addEventListener("hashchange", readRoute);

    return () =>
      window.removeEventListener("hashchange", readRoute);
  }, [user, repos.data, pendingRepository]);

  function changeTab(next: string) {
    setTab(next);

    if (repo) {
      const route =
        "#/repository/" +
        encodeURIComponent(repo.owner) + "/" +
        encodeURIComponent(repo.name) + "/" +
        encodeURIComponent(next);

      window.location.hash = route;
    }
  }

  function navigate(next: string) {
    window.location.hash =
      next === "Account"
        ? "/account"
        : next === "Repositories"
          ? "/repositories"
          : "/overview";
    setRepo(null);
    setPage(next);
    setPalette(false);
    setMobile(false);
  }

  function openRepository(next: Repository) {
    window.location.hash =
      "/repository/" +
      encodeURIComponent(next.owner) + "/" +
      encodeURIComponent(next.name) + "/Code";

    setRepo(next);
    setPage("Repository");
    setTab("Code");
    setPalette(false);
    setMobile(false);
  }

  if (restoring) return (
    <div className="boot-screen">
      <StratumMark size={56}/>
      <div className="boot-line"><i/></div>
      <div className="eyebrow">Establishing secure workspace</div>
    </div>
  );

  if (!user) return <Auth login={setUser}/>;

  const navigation = [
    { name: "Overview", icon: LayoutDashboard },
    { name: "Repositories", icon: FolderGit2 },
    { name: "Account", icon: Settings }
  ];

  const commands = [
    ...navigation.map(n => ({
      label: n.name,
      action: () => navigate(n.name)
    })),
    {
      label: "Create repository",
      action: () => { setPalette(false); setCreate(true); }
    },
    ...(repos.data || []).map(r => ({
      label: `${r.owner}/${r.name}`,
      action: () => openRepository(r)
    }))
  ].filter(c => c.label.toLowerCase().includes(search.toLowerCase()));

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobile ? "mobile-open" : ""}`}>
        <Logo/>

        <button
          className="sidebar-home"
          onClick={() => {
            window.location.hash = "/";
          }}
        >
          <HomeIcon size={17}/>
          Home
          <ArrowUpRight size={13}/>
        </button>

        <div className="workspace">
          <div className="avatar">{user.username.slice(0, 2).toUpperCase()}</div>
          <div><strong>{user.username}</strong><small>Personal workspace</small></div>
          <ChevronDown size={13}/>
        </div>

        <div className="nav-label">Workspace</div>
        <nav className="nav">
          {navigation.map(({ name, icon: Icon }) => (
            <button key={name}
              className={page === name ? "selected" : ""}
              onClick={() => navigate(name)}>
              <Icon size={17}/>{name}
            </button>
          ))}
        </nav>

        {repo && (
          <>
            <div className="nav-label">Engineering</div>
            <nav className="nav">
              {engineering.map(({ name, icon: Icon }) => (
                <button key={name}
                  className={tab === name ? "selected" : ""}
                  onClick={() => {
                    changeTab(name);
                    setMobile(false);
                  }}>
                  <Icon size={16}/>{name}
                </button>
              ))}
            </nav>
          </>
        )}

        <div className="sidebar-bottom">
          <div className="local-label"><span className="status-dot"/>Local instance</div>
          <button className="text-button" onClick={async () => {
            try {
              await api("/auth/logout", "POST", {});
            } catch {
              window.alert(
                "Local session cleared. Server-side token revocation " +
                "could not be confirmed."
              );
            } finally {
              reset();
            }
          }}><LogOut size={15}/>Sign out</button>
          <div className="micro">STRATUM / 0.1.0</div>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <button className="icon-button mobile-toggle" onClick={() => setMobile(!mobile)}
            aria-label="Toggle navigation"><Menu size={20}/></button>

          <button
            className="icon-button topbar-home"
            aria-label="Return to STRATUM home"
            onClick={() => {
              window.location.hash = "/";
            }}
          >
            <HomeIcon size={17}/>
          </button>

          <div className="breadcrumbs">
            <span>Workspace</span><ChevronRight size={13}/>
            <span>{repo ? repo.name : page}</span>
          </div>

          <div className="topbar-actions">
            <button className="search-trigger" onClick={() => {
              setSearch(""); setPalette(true);
            }}>
              <Search size={15}/><span>Search anything</span><kbd>Ctrl K</kbd>
            </button>

            <button className="primary compact-button" onClick={() => setCreate(true)}>
              <Plus size={15}/><span>New repository</span>
            </button>
          </div>
        </div>

        <div className="page" key={repo ? `repo-${repo.id}` : page}>
          <ErrorText message={repos.error}/>

          {page === "Overview" && <Overview repos={repos.data || []} open={openRepository}/>}

          {page === "Repositories" && (
            <>
              <Heading eyebrow="Workspace / Source"
                title="Your repositories."
                description="Private, independent version control.">
                <button className="primary" onClick={() => setCreate(true)}><Plus size={15}/>New repository</button>
              </Heading>

              <div className="toolbar">
                <input placeholder="Find a repository…" value={repoSearch}
                  onChange={e => setRepoSearch(e.target.value)}/>
              </div>

              {repos.loading && !repos.data ? <Loading/> : (
                <div className="repo-grid">
                  {(repos.data || []).filter(r =>
                    `${r.owner}/${r.name}`.toLowerCase().includes(repoSearch.toLowerCase())
                  ).map(r => (
                    <RepoCard key={r.id} repo={r} open={() => openRepository(r)}/>
                  ))}
                </div>
              )}

              {!repos.loading && !(repos.data || []).length && (
                <Empty title="No repositories yet." description="Create a repository to begin."/>
              )}
            </>
          )}

          {page === "Repository" && repo && (
            <RepositoryView
              key={`${repo.id}:${tab}`}
              repo={repo}
              tab={tab}
              setTab={changeTab}
            />
          )}

          {page === "Account" && <Account user={user}/>}

          <footer className="page-footer">
            <span>STRATUM — Independent engineering infrastructure</span>
            <span>Self-hosted / Private</span>
          </footer>
        </div>
      </main>

      {create && (
        <CreateRepository close={() => setCreate(false)} created={r => {
          setCreate(false);
          repos.refresh();
          const createdRepository: Repository = {
            ...r,
            owner: r.owner || user.username,
            role: "owner"
          };

          setPendingRepository(createdRepository);
          openRepository(createdRepository);
        }}/>
      )}

      {palette && (
        <Modal title="Command palette" close={() => setPalette(false)}>
          <div className="palette-search">
            <Search size={18}/>
            <input autoFocus placeholder="Where do you want to go?"
              value={search} onChange={e => setSearch(e.target.value)}
              onKeyDown={e => {
                if (e.key === "Enter" && commands[0]) commands[0].action();
              }}/>
          </div>
          <div className="command-results">
            {commands.map(c => (
              <button key={c.label} onClick={c.action}>
                <Command size={15}/>{c.label}<ChevronRight size={14}/>
              </button>
            ))}
            {!commands.length && <p className="muted">No matching commands.</p>}
          </div>
        </Modal>
      )}
    </div>
  );
}


function PlatformRoot() {
  function isLanding() {
    const route = window.location.hash;
    return route === ""
      || route === "#"
      || route === "#/"
      || route === "#/home";
  }

  const [landing, setLanding] = useState(isLanding);

  useEffect(() => {
    function routeChanged() {
      setLanding(isLanding());
      window.scrollTo(0, 0);
    }

    window.addEventListener("hashchange", routeChanged);

    return () => {
      window.removeEventListener(
        "hashchange", routeChanged
      );
    };
  }, []);

  function enter() {
    window.location.hash = "/overview";
    setLanding(false);
    window.scrollTo(0, 0);
  }

  function home() {
    window.location.hash = "/";
    setLanding(true);
    window.scrollTo(0, 0);
  }

  if (landing) {
    return <Landing enter={enter}/>;
  }

  return (
    <>
      <App/>
      <button
        className="workspace-home-link"
        onClick={home}
      >
        <HomeIcon size={15}/>
        <span>Home</span>
        <span aria-hidden="true" style={{marginLeft: "auto"}}>↗</span>
      </button>
    </>
  );
}

createRoot(
  document.getElementById("root")!
).render(
      <>
        <MotionEngine/>
        <PlatformRoot/>
      </>
    );
