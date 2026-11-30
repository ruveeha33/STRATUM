import React, {
  useEffect,
  useMemo,
  useState,
  useRef
} from "react";

import {
  GitBranch,
  GitCommitHorizontal,
  Activity,
  ShieldCheck,
  Package,
  Rocket,
  Search,
  ChevronUp,
  ChevronDown,
  ArrowUpRight,
  RefreshCw,
  Copy,
  X
} from "lucide-react";

import hljs from "highlight.js/lib/core";

import python from "highlight.js/lib/languages/python";
import javascript from "highlight.js/lib/languages/javascript";
import typescript from "highlight.js/lib/languages/typescript";
import json from "highlight.js/lib/languages/json";
import yaml from "highlight.js/lib/languages/yaml";
import bash from "highlight.js/lib/languages/bash";
import xml from "highlight.js/lib/languages/xml";
import css from "highlight.js/lib/languages/css";
import sql from "highlight.js/lib/languages/sql";
import markdown from "highlight.js/lib/languages/markdown";

import { api } from "./api";

hljs.registerLanguage("python", python);
hljs.registerLanguage("javascript", javascript);
hljs.registerLanguage("typescript", typescript);
hljs.registerLanguage("json", json);
hljs.registerLanguage("yaml", yaml);
hljs.registerLanguage("bash", bash);
hljs.registerLanguage("xml", xml);
hljs.registerLanguage("css", css);
hljs.registerLanguage("sql", sql);
hljs.registerLanguage("markdown", markdown);

type Row = Record<string, any>;

function tone(status?: string) {
  if ([
    "passed", "deployed", "verified", "operational"
  ].includes(status || "")) return "success";

  if ([
    "failed", "blocked", "error"
  ].includes(status || "")) return "failure";

  if ([
    "running", "queued", "verifying", "pending"
  ].includes(status || "")) return "active";

  return "neutral";
}

function shortSha(value?: string) {
  return value ? value.slice(0, 8) : "—";
}

function relativeTime(value?: string) {
  if (!value) return "—";

  const seconds = Math.max(
    0,
    Math.floor(
      (Date.now() - new Date(value).getTime()) / 1000
    )
  );

  if (!Number.isFinite(seconds)) return "—";
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds/60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds/3600)}h ago`;

  return `${Math.floor(seconds/86400)}d ago`;
}

function useTopology(base: string) {
  const [data, setData] = useState<{
    pipelines: Row[];
    releases: Row[];
    deployments: Row[];
    security: Row[];
    supply: Row[];
  } | null>(null);

  const [error, setError] = useState("");
  const [updated, setUpdated] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let alive = true;
    let busy = false;

    const controller = new AbortController();

    async function load() {
      if (busy || !alive) return;
      busy = true;

      try {
        const [pipelines, releases, deployments, security, supply] =
          await Promise.all([
            api<Row[]>(base + "/pipelines", "GET", undefined, controller.signal),
            api<Row[]>(base + "/releases", "GET", undefined, controller.signal),
            api<Row[]>(base + "/deployments", "GET", undefined, controller.signal),
            api<Row[]>(base + "/security", "GET", undefined, controller.signal),
            api<Row[]>(base + "/supply-chain", "GET", undefined, controller.signal)
          ]);

        if (alive) {
          setData({
            pipelines,
            releases,
            deployments,
            security,
            supply
          });

          setUpdated(new Date().toISOString());
          setError("");
        }
      } catch (e) {
        if (alive) setError((e as Error).message);
      } finally {
        busy = false;
      }
    }

    void load();

    const timer = window.setInterval(load, 4000);

    return () => {
      alive = false;
      controller.abort();
      clearInterval(timer);
    };
  }, [base, revision]);

  return {
    data,
    error,
    updated,
    refresh: () => setRevision(v => v + 1)
  };
}

export function RepositoryTopology({
  base,
  name,
  navigate
}: {
  base: string;
  name: string;
  navigate: (tab: string) => void;
}) {
  const topology = useTopology(base);

  const [selectedRun, setSelectedRun] = useState<number | null>(null);
  const [activeNode, setActiveNode] = useState("pipeline");

  const runs = topology.data?.pipelines || [];

  const run = runs.find(r => r.id === selectedRun) || runs[0];

  const release = topology.data?.releases.find(
    r => r.run_id === run?.id
  );

  const deployment = topology.data?.deployments.find(
    r => r.run_id === run?.id
  );

  const sourceScan = topology.data?.security.find(
    r => r.run_id === run?.id
  );

  const supplyScan = topology.data?.supply.find(
    r => r.run_id === run?.id
  );

  const scanStatus =
    sourceScan?.status === "blocked" ||
    sourceScan?.status === "error" ||
    supplyScan?.status === "blocked" ||
    supplyScan?.status === "error"
      ? "blocked"
      : sourceScan?.status === "passed" &&
        supplyScan?.status === "passed"
        ? "passed"
        : "not recorded";

  const nodes = [
    {
      id: "source",
      name: "Source",
      icon: GitCommitHorizontal,
      value: run ? shortSha(run.commit_sha) : name,
      status: run ? "committed" : "repository",
      tab: "Code"
    },
    {
      id: "security",
      name: "Security",
      icon: ShieldCheck,
      value: run ? scanStatus : "No scan",
      status: scanStatus,
      tab: "Security"
    },
    {
      id: "pipeline",
      name: "Execution",
      icon: Activity,
      value: run ? `Run #${run.id}` : "No run",
      status: run?.status || "not recorded",
      tab: "Pipelines"
    },
    {
      id: "release",
      name: "Artifact",
      icon: Package,
      value: release?.version || "No artifact",
      status: release ? "available" : "not recorded",
      tab: "Releases"
    },
    {
      id: "deployment",
      name: "Delivery",
      icon: Rocket,
      value: deployment?.environment || "No deployment",
      status: deployment?.status || "not recorded",
      tab: "Deployments"
    }
  ];

  const active = nodes.find(n => n.id === activeNode)!;

  const inFlight = Boolean(
    run && ["running", "queued"].includes(run.status)
  );

  return (
    <section className="system-topology">
      <header className="topology-header">
        <div>
          <div className="eyebrow">Connected engineering</div>
          <h2>Delivery topology.</h2>
        </div>

        <div className="topology-tools">
          <span className="sync-state">
            <i className={
              topology.error ? "sync-dot failure" : "sync-dot"
            }/>
            {topology.error
              ? "SYNC ERROR"
              : topology.updated
                ? "SYNCED"
                : "CONNECTING"}
          </span>

          <button
            className="icon-button"
            onClick={topology.refresh}
            aria-label="Refresh delivery topology"
          >
            <RefreshCw size={14}/>
          </button>
        </div>
      </header>

      {topology.error && (
        <div className="error" role="alert">
          {topology.error}
          {topology.data && " Showing last successful snapshot."}
        </div>
      )}

      <div className="topology-run-selector">
        <span className="inline small muted">
          <GitBranch size={14}/>
          {run?.branch || "No pipeline branch"}
        </span>

        <select
          aria-label="Pipeline run for topology"
          value={run?.id ?? ""}
          onChange={e => setSelectedRun(Number(e.target.value))}
          disabled={!runs.length}
        >
          {!runs.length && <option value="">No runs available</option>}
          {runs.map(r => (
            <option value={r.id} key={r.id}>
              Run #{r.id} · {r.workflow_name}
            </option>
          ))}
        </select>
      </div>

      <div className="topology-scroll">
        <div className="topology-canvas">
          <div className="topology-grid"/>

          <div className="topology-nodes">
            {nodes.map((node, index) => {
              const Icon = node.icon;

              return (
                <React.Fragment key={node.id}>
                  {index > 0 && (
                    <div className={
                      `topology-edge ${
                        inFlight && index <= 2
                          ? "flowing"
                          : ""
                      }`
                    }>
                      <i/>
                    </div>
                  )}

                  <button
                    className={
                      `topology-node ${tone(node.status)} ${
                        activeNode === node.id ? "chosen" : ""
                      }`
                    }
                    aria-pressed={activeNode === node.id}
                    onClick={() => setActiveNode(node.id)}
                  >
                    <span className="node-index">0{index + 1}</span>

                    <Icon size={24} strokeWidth={1.25}/>

                    <strong>{node.name}</strong>

                    <span className="node-value">{node.value}</span>

                    <span className="node-status">
                      <i/>
                      {node.status}
                    </span>
                  </button>
                </React.Fragment>
              );
            })}
          </div>
        </div>
      </div>

      <div className="topology-inspector">
        <div>
          <div className="eyebrow">
            Selected component / {active.name}
          </div>
          <strong>{active.value}</strong>
          <span className="small muted">
            {active.status}
            {topology.updated &&
              ` · refreshed ${relativeTime(topology.updated)}`}
          </span>
        </div>

        <button className="secondary"
          onClick={() => navigate(active.tab)}>
          Inspect {active.name}
          <ArrowUpRight size={14}/>
        </button>
      </div>

      <div className="topology-footer">
        Actual records linked by pipeline run ID.
        Refresh interval: 4 seconds.
      </div>
    </section>
  );
}

const languageMap: Record<string,string> = {
  py: "python",
  js: "javascript",
  jsx: "javascript",
  ts: "typescript",
  tsx: "typescript",
  json: "json",
  yml: "yaml",
  yaml: "yaml",
  sh: "bash",
  bash: "bash",
  html: "xml",
  xml: "xml",
  svg: "xml",
  css: "css",
  sql: "sql",
  md: "markdown"
};

export function IntelligentCode({
  content,
  path
}: {
  content: string;
  path: string;
}) {
  const [query, setQuery] = useState("");
  const [position, setPosition] = useState(0);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  const language =
    languageMap[path.split(".").pop()?.toLowerCase() || ""];

  const lines = useMemo(() => content.split("\n"), [content]);

  const tooLarge = content.length > 250000 || lines.length > 15000;

  const highlighted = useMemo(() => {
    if (!language || tooLarge) return null;

    return hljs.highlight(content, {
      language,
      ignoreIllegals: true
    }).value;
  }, [content, language, tooLarge]);

  const matches = useMemo(() => {
    if (!query.trim()) return [];

    const needle = query.toLowerCase();

    return lines.reduce<number[]>((result, line, index) => {
      if (line.toLowerCase().includes(needle)) {
        result.push(index);
      }

      return result;
    }, []);
  }, [query, lines]);

  useEffect(() => {
    setPosition(0);
  }, [query, content]);

  useEffect(() => {
    if (!matches.length) return;

    const index = matches[position % matches.length];

    scrollRef.current
      ?.querySelector(`[data-line="${index}"]`)
      ?.scrollIntoView({
        block: "center",
        behavior: "auto"
      });
  }, [position, matches]);

  const visibleLines = tooLarge
    ? lines.slice(0, 15000)
    : lines;

  return (
    <div className="intelligent-code">
      <div className="code-commandbar">
        <span className="mono small">
          {language || "plain text"}
          <span className="muted"> / {lines.length} lines</span>
        </span>

        <div className="code-search">
          <Search size={13}/>

          <input
            aria-label="Search current file"
            placeholder="Find in file"
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={e => {
              if (e.key === "Enter" && matches.length) {
                setPosition(p =>
                  (p + 1) % matches.length
                );
              }

              if (e.key === "Escape") setQuery("");
            }}
          />

          {query && (
            <>
              <span className="small muted">
                {matches.length
                  ? `${position % matches.length + 1}/${matches.length}`
                  : "0"}
              </span>

              <button
                className="icon-button"
                aria-label="Previous matching line"
                disabled={!matches.length}
                onClick={() => setPosition(p =>
                  (p - 1 + matches.length) % matches.length
                )}
              ><ChevronUp size={14}/></button>

              <button
                className="icon-button"
                aria-label="Next matching line"
                disabled={!matches.length}
                onClick={() => setPosition(p =>
                  (p + 1) % matches.length
                )}
              ><ChevronDown size={14}/></button>

              <button
                className="icon-button"
                aria-label="Clear search"
                onClick={() => setQuery("")}
              ><X size={13}/></button>
            </>
          )}
        </div>

        <button
          className="secondary"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(content);
              setCopied(true);
              setCopyError("");
              setTimeout(() => setCopied(false), 1500);
            } catch {
              setCopyError("Clipboard access unavailable");
            }
          }}
        >
          <Copy size={13}/>
          {copied ? "Copied" : "Copy"}
        </button>
      </div>

      {copyError && <div className="error">{copyError}</div>}

      {tooLarge && (
        <div className="code-notice">
          Large file: syntax highlighting disabled.
          Preview limited to 15,000 lines.
        </div>
      )}

      <div className="code-viewport" ref={scrollRef}>
        {!query && highlighted !== null ? (
          <div className="highlighted-source">
            <pre className="code-gutter">
              {lines.map((_, i) => i + 1).join("\n")}
            </pre>

            <pre className="code-body">
              <code dangerouslySetInnerHTML={{
                __html: highlighted
              }}/>
            </pre>
          </div>
        ) : (
          <div className="plain-source">
            {visibleLines.map((line, index) => {
              const match = Boolean(
                query && line.toLowerCase()
                  .includes(query.toLowerCase())
              );

              const current =
                matches.length > 0 &&
                matches[position % matches.length] === index;

              return (
                <div
                  data-line={index}
                  key={index}
                  className={
                    `intelligent-line ${
                      current ? "current-match"
                        : match ? "matching-line" : ""
                    }`
                  }
                >
                  <span className="line-number">{index + 1}</span>
                  <span>{line || " "}</span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {query && tooLarge && matches.some(i => i >= 15000) && (
        <div className="code-notice">
          Some matching lines are beyond the preview limit.
        </div>
      )}
    </div>
  );
}

export function usePointerMotion() {
  useEffect(() => {
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    );

    let frame = 0;

    function pointer(e: PointerEvent) {
      if (reduced.matches) return;

      const x = e.clientX;
      const y = e.clientY;

      cancelAnimationFrame(frame);

      frame = requestAnimationFrame(() => {
        document.documentElement.style.setProperty(
          "--pointer-x", `${x}px`
        );

        document.documentElement.style.setProperty(
          "--pointer-y", `${y}px`
        );
      });
    }

    window.addEventListener("pointermove", pointer, {
      passive: true
    });

    return () => {
      window.removeEventListener("pointermove", pointer);
      cancelAnimationFrame(frame);
    };
  }, []);
}
