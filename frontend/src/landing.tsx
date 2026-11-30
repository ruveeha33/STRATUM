import React, {
  useEffect,
  useRef,
  useState
} from "react";

import {
  ArrowUpRight,
  ArrowDown,
  ArrowRight,
  GitBranch,
  GitCommitHorizontal,
  ShieldCheck,
  Terminal,
  Package,
  Rocket,
  GitPullRequest,
  LockKeyhole,
  Layers3,
  Menu,
  X
} from "lucide-react";

import { StratumMark } from "./visual";
import "./landing.css";
import "./interactive.css";


function AmbientArchitecture() {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;

    const ctx = element.getContext("2d");
    if (!ctx) return;

    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    );

    let width = 0;
    let height = 0;
    let frame = 0;
    let visible = true;

    let targetX = 0;
    let targetY = 0;
    let pointerX = 0;
    let pointerY = 0;

    function resize() {
      if (!element || !ctx) return;

      width = element.clientWidth;
      height = element.clientHeight;

      const ratio = Math.min(
        window.devicePixelRatio || 1, 2
      );

      element.width = width * ratio;
      element.height = height * ratio;

      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);

      if (reduced.matches) draw(0);
    }

    function pointer(event: PointerEvent) {
      if (!element || reduced.matches) return;

      const rect = element.getBoundingClientRect();

      targetX = Math.max(-1, Math.min(1,
        (event.clientX - rect.left - width / 2)
        / (width / 2)
      ));

      targetY = Math.max(-1, Math.min(1,
        (event.clientY - rect.top - height / 2)
        / (height / 2)
      ));
    }

    function draw(time: number) {
      if (!ctx) return;

      ctx.clearRect(0, 0, width, height);

      pointerX += (targetX - pointerX) * .035;
      pointerY += (targetY - pointerY) * .035;

      ctx.lineWidth = .65;

      // Technical drafting grid.
      ctx.strokeStyle = "rgba(220,220,220,.035)";

      for (let x = 0; x < width; x += 38) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
        ctx.stroke();
      }

      for (let y = 0; y < height; y += 38) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      }

      const size = Math.min(width * .36, 510);
      const spacing = Math.min(height * .055, 43);

      const centerX = width * .5;
      const centerY = height * .29;

      // Floating axonometric planes.
      for (let layer = 8; layer >= 0; layer--) {
        const drift = reduced.matches
          ? 0
          : Math.sin(time * .00065 + layer * .45) * 9;

        const x =
          centerX + pointerX * (layer + 1) * 5;

        const y =
          centerY + layer * spacing
          + drift + pointerY * layer * 3;

        const points = [
          [x, y - size * .44],
          [x + size, y],
          [x, y + size * .44],
          [x - size, y]
        ];

        ctx.beginPath();

        points.forEach(([px, py], index) => {
          if (index === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });

        ctx.closePath();

        ctx.fillStyle = "rgba(15,15,16,.42)";
        ctx.fill();

        ctx.strokeStyle =
          `rgba(200,200,195,${.11 + layer * .018})`;

        ctx.stroke();

        // Structural subdivisions.
        for (let division = 1; division < 7; division++) {
          const p = division / 7;

          ctx.beginPath();

          ctx.moveTo(
            points[0][0] + (points[1][0]-points[0][0])*p,
            points[0][1] + (points[1][1]-points[0][1])*p
          );

          ctx.lineTo(
            points[3][0] + (points[2][0]-points[3][0])*p,
            points[3][1] + (points[2][1]-points[3][1])*p
          );

          ctx.strokeStyle = "rgba(220,220,220,.045)";
          ctx.stroke();
        }

        ctx.fillStyle = "rgba(225,225,220,.65)";
        ctx.fillRect(x - 1, y + size * .44 - 1, 2, 2);

        if (width > 700) {
          ctx.font = "9px monospace";
          ctx.fillStyle = "rgba(200,200,195,.35)";
          ctx.fillText(
            `STR / 0${layer+1}`,
            x + size + 18, y + 3
          );
        }
      }

      // Ambient particles: decorative, not telemetry.
      for (let index = 0; index < 100; index++) {
        const x = (
          Math.sin(index * 91.71) * .5 + .5
        ) * width;

        const y = (
          Math.cos(index * 34.27) * .5 + .5
        ) * height;

        const opacity = reduced.matches
          ? .18
          : .08 + (
            Math.sin(time * .0013 + index) + 1
          ) * .12;

        ctx.fillStyle = `rgba(230,230,225,${opacity})`;

        ctx.fillRect(
          x + pointerX * 19,
          y + pointerY * 19,
          1.3, 1.3
        );
      }

      // Subtle crosshair.
      ctx.strokeStyle = "rgba(220,220,220,.12)";

      ctx.beginPath();
      ctx.moveTo(centerX, 20);
      ctx.lineTo(centerX, height - 20);
      ctx.stroke();

      if (visible && !reduced.matches) {
        frame = requestAnimationFrame(draw);
      }
    }

    const observer = new ResizeObserver(resize);
    observer.observe(element);

    const intersection = new IntersectionObserver(
      entries => {
        visible = entries[0].isIntersecting;
        cancelAnimationFrame(frame);

        if (visible) {
          frame = requestAnimationFrame(draw);
        }
      }
    );

    intersection.observe(element);

    function motionChanged() {
      cancelAnimationFrame(frame);
      if (visible) frame = requestAnimationFrame(draw);
    }

    reduced.addEventListener("change", motionChanged);

    window.addEventListener(
      "pointermove", pointer, { passive: true }
    );

    resize();
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      intersection.disconnect();
      reduced.removeEventListener("change", motionChanged);
      window.removeEventListener("pointermove", pointer);
    };
  }, []);

  return (
    <canvas
      ref={canvas}
      className="landing-architecture"
      aria-hidden="true"
    />
  );
}


const stages = [
  {
    name: "Source",
    icon: GitBranch,
    title: "Your code. Your infrastructure.",
    text: "Host private Git repositories, browse committed source and collaborate without depending on an external Git hosting platform.",
    terminal: [
      "$ git remote add origin <stratum-url>",
      "$ git push -u origin main",
      "Repository receives committed source",
      "Push event triggers workflow evaluation"
    ]
  },
  {
    name: "Inspect",
    icon: ShieldCheck,
    title: "Security is part of the system.",
    text: "Inspect committed source for credential patterns, evaluate supported dependencies against published advisories and generate a software bill of materials.",
    terminal: [
      "Read committed source tree",
      "Inspect credential patterns",
      "Evaluate dependency manifests",
      "Apply mandatory security gates"
    ]
  },
  {
    name: "Execute",
    icon: Terminal,
    title: "Every commit becomes a process.",
    text: "Execute version-controlled build and test workflows inside resource-limited Docker environments, with recorded execution output and explicit results.",
    terminal: [
      "Resolve workflow from commit",
      "Prepare isolated execution environment",
      "Run configured build and test steps",
      "Record execution results"
    ]
  },
  {
    name: "Package",
    icon: Package,
    title: "Deliver verifiable artifacts.",
    text: "Preserve successful release artifacts, associate them with their originating commit and verify their SHA-256 integrity.",
    terminal: [
      "Collect successful release artifact",
      "Calculate SHA-256 digest",
      "Associate artifact with pipeline run",
      "Store release for authenticated access"
    ]
  },
  {
    name: "Deliver",
    icon: Rocket,
    title: "Promote with confidence.",
    text: "Validate candidate static deployments before activating them. Preserve the previous active deployment when candidate verification fails.",
    terminal: [
      "Extract candidate application",
      "Verify candidate health response",
      "Validate application content",
      "Activate verified deployment"
    ]
  }
];



const workflowOutputs = [
  {
    status: "Commit accepted",
    detail: "main / workflow queued",
    lines: [
      "Repository received source",
      "Branch: main",
      "Pipeline evaluation: queued"
    ]
  },
  {
    status: "Security passed",
    detail: "Example clean source inspection",
    lines: [
      "Credential findings: 0",
      "Known dependency advisories: 0",
      "Execution gate: permitted"
    ]
  },
  {
    status: "Execution passed",
    detail: "Isolated Docker execution",
    lines: [
      "Build: PASSED / exit 0",
      "Tests: PASSED / exit 0",
      "Package stage: PASSED"
    ]
  },
  {
    status: "Artifact verified",
    detail: "Release integrity confirmed",
    lines: [
      "Artifact: application.tar.gz",
      "SHA-256 verification: passed",
      "Release: available"
    ]
  },
  {
    status: "Deployment healthy",
    detail: "Staging application activated",
    lines: [
      "GET /health.json: HTTP 200",
      "Candidate health: verified",
      "Active environment: staging"
    ]
  }
];

function InteractiveWorkflow() {
  const [active, setActive] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!playing) return;

    const timer = window.setInterval(() => {
      setProgress(value => Math.min(100, value + 2));
    }, 85);

    return () => clearInterval(timer);
  }, [playing, active]);

  useEffect(() => {
    if (!playing || progress < 100) return;

    if (active === stages.length - 1) {
      setPlaying(false);
      setFinished(true);
      return;
    }

    setActive(value => value + 1);
    setProgress(0);
  }, [playing, progress, active]);

  const stage = stages[active];
  const output = workflowOutputs[active];
  const [finished, setFinished] = useState(false);
  const [showApp, setShowApp] = useState(false);

  return (
    <div className="landing-workflow">
      <div className="demo-header">
        <span>STRATUM / INTERACTIVE WORKFLOW</span>
        <span>PRODUCT DEMONSTRATION</span>
      </div>

      <div className="demo-stages">
        {stages.map((item, index) => {
          const Icon = item.icon;

          return (
            <button
              key={item.name}
              className={
                index === active
                  ? "demo-stage active"
                  : "demo-stage"
              }
              aria-pressed={index === active}
              onClick={() => {
                setPlaying(false);
                setFinished(false);
                setShowApp(false);
                setActive(index);
                setProgress(0);
              }}
            >
              <span>0{index + 1}</span>
              <Icon size={25} strokeWidth={1.3}/>
              <strong>{item.name}</strong>
            </button>
          );
        })}
      </div>

      <div className="demo-content" key={active}>
        <div className="demo-explanation">
          <div className="landing-kicker">
            PROCESS / 0{active + 1}
          </div>

          <h3>{stage.title}</h3>
          <p>{stage.text}</p>

          <button
            className="landing-outline"
            onClick={() => {
              if (playing) {
                setPlaying(false);
              } else {
                setActive(0);
                setProgress(0);
                setFinished(false);
                setShowApp(false);
                setPlaying(true);
              }
            }}
          >
            {playing ? "Pause demonstration" : "Run demonstration"}
            <ArrowRight size={15}/>
          </button>
        </div>

        <div className="demo-terminal">
          <div className="terminal-bar">
            <span>
              <i/><i/><i/>
            </span>
            <span>WORKFLOW MODEL</span>
          </div>

          <div className="terminal-output">
            {stage.terminal.filter((_, index) =>
              !playing ||
              progress >= index * 18
            ).map((line, index) => (
              <div
                key={line}
                style={{animationDelay: `${index * .12}s`}}
              >
                <span>{String(index+1).padStart(2,"0")}</span>
                {line}
              </div>
            ))}
          </div>

          <div className="demo-progress">
            <i style={{
              width: finished
                ? "100%"
                : playing ? `${progress}%` : "0%"
            }}/>
          </div>
        </div>
      </div>

      {(!playing || progress >= 76) && (
        <div className="workflow-result" key={"output-" + active}>
          <div className="result-header">
            <span>OUTPUT / 0{active + 1}</span>
            <span className="result-status">
              <i/> {output.status.toUpperCase()}
            </span>
          </div>

          <div className="result-body">
            <div>
              <h3>{output.status}.</h3>
              <p>{output.detail}</p>
            </div>

            <div className="result-records">
              {output.lines.map(line => (
                <div key={line}>
                  <ShieldCheck size={13}/>
                  {line}
                </div>
              ))}
            </div>
          </div>

          {active === 4 && (
            <div className="delivery-preview">
              <div className="delivery-browser">
                <span><i/><i/><i/></span>
                <code>STRATUM / APPLICATION PREVIEW</code>
                <span>EXAMPLE</span>
              </div>

              <div className="delivery-app">
                <StratumMark size={48}/>
                <div className="landing-kicker">
                  SUCCESSFUL DELIVERY MODEL
                </div>
                <h3>Hello from STRATUM.</h3>
                <p>
                  Your source has reached its destination.
                  This is an illustrative application preview.
                </p>

                <button
                  className="landing-outline"
                  aria-expanded={showApp}
                  onClick={() => setShowApp(value => !value)}
                >
                  {showApp ? "Hide health response" : "View health response"}
                  <ArrowUpRight size={15}/>
                </button>

                {showApp && (
                  <pre className="delivery-health">
                    {JSON.stringify({status: "ok"}, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="demo-disclaimer">
        Illustrative workflow demonstration.
        Actual pipeline results are available inside your workspace.
      </div>
    </div>
  );
}


function scrollToSection(id: string) {
  const target = document.getElementById(id);

  target?.scrollIntoView({
    behavior: window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches ? "instant" : "smooth"
  });
}


export function Landing({
  enter
}: {
  enter: () => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [menu, setMenu] = useState(false);
  const [scroll, setScroll] = useState(0);
  const [activeFeature, setActiveFeature] = useState("");
  const [activeAssurance, setActiveAssurance] = useState("01");

  const featureDetails: Record<string, {
    title: string;
    description: string;
    evidence: string[];
  }> = {
    "01": {
      title: "Native source control",
      description: "Work directly with private Git repositories using standard Git clients and authenticated transport.",
      evidence: [
        "git clone <repository-url>",
        "git checkout -b feature/update",
        "git push -u origin feature/update",
        "Explore branches, commits and source files"
      ]
    },
    "02": {
      title: "Version-controlled execution",
      description: "Push events trigger workflows defined in .stratum/pipeline.yml. Execution uses resource-limited Docker environments.",
      evidence: [
        "Source inspection",
        "Dependency inspection",
        "Build and test execution",
        "Recorded exit codes and release artifacts"
      ]
    },
    "03": {
      title: "Mandatory security gates",
      description: "Inspect committed source and supported dependency manifests before allowing workflow execution.",
      evidence: [
        "Credential pattern detection",
        "OSV vulnerability advisories",
        "CycloneDX SBOM generation",
        "Block releases when inspection fails"
      ]
    },
    "04": {
      title: "Controlled collaboration",
      description: "Manage repository access, engineering discussions and commit-bound code reviews.",
      evidence: [
        "Owner / Writer / Reader roles",
        "Issues and comments",
        "Pull requests and independent approvals",
        "Protected branch enforcement"
      ]
    }
  };

  const assuranceDetails: Record<string, {
    title: string;
    description: string;
    control: string;
    result: string;
  }> = {
    "01": {
      title: "Identity and access",
      description: "Authenticated users access repositories according to their assigned permissions.",
      control: "Password hashing, expiring access tokens and role-based authorization",
      result: "Unauthorized repository operations are denied"
    },
    "02": {
      title: "Committed source inspection",
      description: "The source scanner examines committed files for supported credential patterns before execution.",
      control: "Mandatory source security gate",
      result: "Detected credential patterns block workflow execution"
    },
    "03": {
      title: "Software supply chain",
      description: "Supported pinned dependencies are checked against published OSV vulnerability advisories.",
      control: "Dependency inspection and downloadable SBOM",
      result: "Vulnerable or incompletely inspected dependencies block execution"
    },
    "04": {
      title: "Independent code review",
      description: "Reviews are tied to exact source and target commits. Protected branches reject direct pushes.",
      control: "Commit-bound approvals and server-enforced merge conditions",
      result: "Only eligible reviewed changes can be merged"
    },
    "05": {
      title: "Verified software delivery",
      description: "Release artifacts are associated with their originating commit and checked for integrity.",
      control: "SHA-256 verification and candidate deployment health checks",
      result: "Unhealthy candidates cannot replace the previous active application"
    }
  };

  useEffect(() => {
    let frame = 0;

    function update() {
      cancelAnimationFrame(frame);

      frame = requestAnimationFrame(() => {
        const range =
          document.documentElement.scrollHeight
          - window.innerHeight;

        setScroll(
          range > 0
            ? Math.min(100, window.scrollY / range * 100)
            : 0
        );
      });
    }

    window.addEventListener(
      "scroll", update, { passive: true }
    );

    update();

    const observer = new IntersectionObserver(
      entries => {
        entries.forEach(entry => {
          if (entry.isIntersecting) {
            entry.target.classList.add("revealed");
            observer.unobserve(entry.target);
          }
        });
      },
      {threshold: .12}
    );

    const nodes =
      root.current?.querySelectorAll("[data-reveal]");

    nodes?.forEach(node => observer.observe(node));

    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", update);
    };
  }, []);

  const capabilities = [
    {
      number: "01",
      title: "Independent Git infrastructure.",
      text: "Private repositories. Native Git transport. Commit history, branch exploration and source intelligence.",
      icon: GitCommitHorizontal
    },
    {
      number: "02",
      title: "Execution without dependency.",
      text: "Version-controlled pipelines, isolated Docker execution and recorded build and test outcomes.",
      icon: Terminal
    },
    {
      number: "03",
      title: "Security, embedded.",
      text: "Credential inspection, dependency advisories, security gates and downloadable SBOMs.",
      icon: ShieldCheck
    },
    {
      number: "04",
      title: "Engineering together.",
      text: "Repository roles, issues, pull requests, commit-bound reviews and protected branches.",
      icon: GitPullRequest
    }
  ];

  return (
    <div className="stratum-landing" ref={root}>

      <div className="landing-scroll-progress"
        style={{width: `${scroll}%`}}/>

      <header className="landing-nav">
        <button className="landing-brand"
          onClick={() => scrollToSection("stratum-home")}>
          <StratumMark size={29}/>
          <span>STRATUM.</span>
        </button>

        <nav className={menu
          ? "landing-links open"
          : "landing-links"}>
          {[
            ["Platform", "platform"],
            ["Infrastructure", "infrastructure"],
            ["Security", "security"]
          ].map(([name, id]) => (
            <button key={id} onClick={() => {
              setMenu(false);
              scrollToSection(id);
            }}>{name}</button>
          ))}
        </nav>

        <div className="landing-nav-actions">
          <button className="landing-enter"
            onClick={enter}>
            Enter workspace
            <ArrowUpRight size={15}/>
          </button>

          <button
            className="landing-menu"
            aria-label="Toggle navigation"
            aria-expanded={menu}
            onClick={() => setMenu(value => !value)}
          >
            {menu ? <X size={22}/> : <Menu size={22}/>}
          </button>
        </div>
      </header>

      <section className="landing-hero" id="stratum-home">
        <AmbientArchitecture/>
        <div className="landing-hero-veil"/>

        <div className="landing-hero-content">
          <div className="landing-kicker hero-kicker">
            <span className="landing-orbit-dot"/>
            INDEPENDENT SOFTWARE ENGINEERING INFRASTRUCTURE
          </div>

          <h1>
            <span>Build beyond</span>
            <span className="hero-secondary">
              boundaries.
            </span>
          </h1>

          <p>
            The integrated engineering platform for
            source control, secure execution and
            independent software delivery.
          </p>

          <div className="landing-cta-group">
            <button className="landing-primary"
              onClick={enter}>
              Launch workspace
              <ArrowUpRight size={18}/>
            </button>

            <button className="landing-outline"
              onClick={() => scrollToSection("platform")}>
              Explore platform
              <ArrowDown size={16}/>
            </button>
          </div>
        </div>

        <div className="landing-hero-footer">
          <span>STR / SYSTEMS ARCHITECTURE</span>

          <button onClick={() => scrollToSection("platform")}
            aria-label="Explore platform">
            <ArrowDown size={18}/>
          </button>

          <span>SELF-HOSTED / PRIVATE</span>
        </div>
      </section>

      <div className="landing-capability-strip">
        {[
          "NATIVE GIT",
          "CI/CD",
          "DEVSECOPS",
          "COLLABORATION",
          "CONTINUOUS DELIVERY"
        ].map(label => (
          <span key={label}>
            <i/>{label}
          </span>
        ))}
      </div>

      <section className="landing-section"
        id="platform">

        <div className="landing-section-label" data-reveal>
          <span>01 / PLATFORM</span>
          <span>THE ENGINEERING LIFECYCLE</span>
        </div>

        <div className="landing-section-intro" data-reveal>
          <h2>
            From the first commit.<br/>
            <span>To the final deployment.</span>
          </h2>

          <p>
            One connected environment for the complete
            software engineering lifecycle.
            No fragmented workflows.
          </p>
        </div>

        <div data-reveal>
          <InteractiveWorkflow/>
        </div>
      </section>

      <section className="landing-section"
        id="infrastructure">

        <div className="landing-section-label" data-reveal>
          <span>02 / INFRASTRUCTURE</span>
          <span>ENGINEERED FOR CONTROL</span>
        </div>

        <div className="landing-section-intro" data-reveal>
          <h2>
            Your infrastructure.<br/>
            <span>Your rules.</span>
          </h2>

          <p>
            Purpose-built systems working together
            across development, verification and delivery.
          </p>
        </div>

        <div className="landing-feature-list">
          {capabilities.map(item => {
            const Icon = item.icon;

            return (
              <article className="landing-feature"
                key={item.number} data-reveal>
                <span className="feature-number">
                  / {item.number}
                </span>

                <Icon size={33} strokeWidth={1.1}/>

                <h3>{item.title}</h3>

                <p>{item.text}</p>

                <button
                  type="button"
                  className="feature-interaction"
                  aria-label={"Explore " + item.title}
                  aria-expanded={activeFeature === item.number}
                  onClick={() => setActiveFeature(value =>
                    value === item.number ? "" : item.number
                  )}
                >
                  <ArrowUpRight size={20}
                    className="feature-arrow"/>
                </button>

                {activeFeature === item.number && (
                  <div className="feature-expanded">
                    <div className="landing-kicker">
                      SYSTEM / {item.number}
                    </div>
                    <h3>{featureDetails[item.number].title}</h3>
                    <p>{featureDetails[item.number].description}</p>

                    <div className="feature-evidence">
                      {featureDetails[item.number].evidence.map(line => (
                        <div key={line}>
                          <i/>{line}
                        </div>
                      ))}
                    </div>

                    <button
                      className="landing-outline"
                      onClick={enter}
                    >
                      Open workspace
                      <ArrowUpRight size={14}/>
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      </section>

      <section className="landing-section security-section"
        id="security">

        <div className="landing-section-label" data-reveal>
          <span>03 / ASSURANCE</span>
          <span>SECURITY BY DESIGN</span>
        </div>

        <div className="security-layout" data-reveal>
          <div>
            <div className="landing-kicker">
              TRUST IS ENGINEERED
            </div>

            <h2>
              Confidence<br/>
              <span>before delivery.</span>
            </h2>

            <p>
              Build security into the engineering process
              with source inspection, dependency checks,
              independent reviews and protected merges.
            </p>
          </div>

          <div className="assurance-visual"
            aria-label="Conceptual security control layers">

            {[
              ["01", "Identity", LockKeyhole],
              ["02", "Source inspection", GitBranch],
              ["03", "Dependency assurance", Package],
              ["04", "Independent review", GitPullRequest],
              ["05", "Verified delivery", ShieldCheck]
            ].map(([number, label, Component]) => {
              const Icon = Component as typeof ShieldCheck;

              return (
                <button
                  type="button"
                  className={"assurance-layer" +
                    (activeAssurance === String(number)
                      ? " selected" : "")}
                  key={String(number)}
                  aria-pressed={activeAssurance === String(number)}
                  onClick={() => setActiveAssurance(String(number))}
                >
                  <span>{String(number)}</span>
                  <Icon size={21} strokeWidth={1.3}/>
                  <strong>{String(label)}</strong>
                  <i/>
                </button>
              );
            })}

            <div
              className="assurance-inspector"
              key={activeAssurance}
              aria-live="polite"
            >
              <div className="landing-kicker">
                CONTROL / {activeAssurance}
              </div>

              <h3>{assuranceDetails[activeAssurance].title}</h3>
              <p>{assuranceDetails[activeAssurance].description}</p>

              <div className="assurance-control">
                <span>ENFORCEMENT</span>
                <strong>
                  {assuranceDetails[activeAssurance].control}
                </strong>
              </div>

              <div className="assurance-control">
                <span>EXPECTED RESULT</span>
                <strong>
                  {assuranceDetails[activeAssurance].result}
                </strong>
              </div>

              <button className="landing-outline" onClick={enter}>
                Explore workspace
                <ArrowUpRight size={14}/>
              </button>
            </div>

            <div className="assurance-caption">
              CONTROL ARCHITECTURE / CONCEPTUAL MODEL
            </div>
          </div>
        </div>
      </section>

      <section className="landing-final" data-reveal>
        <div className="final-mark">
          <StratumMark size={80}/>
        </div>

        <div className="landing-kicker">
          YOUR NEXT SYSTEM STARTS HERE
        </div>

        <h2>
          Own what<br/>
          <span>you build.</span>
        </h2>

        <button className="landing-primary"
          onClick={enter}>
          Enter STRATUM
          <ArrowUpRight size={18}/>
        </button>

        <p>Independent. Self-hosted. Engineering-first.</p>
      </section>

      <footer className="landing-footer">
        <div className="landing-brand">
          <StratumMark size={24}/>
          <span>STRATUM.</span>
        </div>

        <span>
          Independent software engineering infrastructure
        </span>

        <span>LOCAL EDITION / 01</span>
      </footer>
    </div>
  );
}
