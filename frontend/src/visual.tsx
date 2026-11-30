import React, { useId } from "react";

export function StratumMark({
  size = 30
}: {
  size?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M5 15 24 5 43 15 24 25 5 15Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path
        d="M5 24 24 34 43 24M5 33 24 43 43 33"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <circle cx="24" cy="25" r="1.7"
        fill="currentColor"/>
    </svg>
  );
}

export function Architecture({
  compact = false
}: {
  compact?: boolean;
}) {
  const id = useId().replaceAll(":", "");

  return (
    <div className={
      compact ? "architecture compact" : "architecture"
    }>
      <svg
        viewBox="0 0 520 340"
        fill="none"
        aria-hidden="true"
      >
        <defs>
          <pattern
            id={`grid-${id}`}
            width="28"
            height="28"
            patternUnits="userSpaceOnUse"
          >
            <path d="M28 0H0V28"
              stroke="currentColor"
              strokeOpacity=".065"
              strokeWidth=".6"/>
          </pattern>

          <radialGradient id={`fade-${id}`}>
            <stop offset="0" stopColor="white"/>
            <stop offset="1" stopColor="black"/>
          </radialGradient>

          <mask id={`mask-${id}`}>
            <rect width="520" height="340"
              fill={`url(#fade-${id})`}/>
          </mask>
        </defs>

        <rect width="520" height="340"
          fill={`url(#grid-${id})`}
          mask={`url(#mask-${id})`}/>

        <g className="architecture-guide">
          <path d="M260 12V322M48 170H472"
            stroke="currentColor"
            strokeOpacity=".12"
            strokeDasharray="3 8"/>

          <ellipse
            cx="260" cy="177" rx="196" ry="124"
            stroke="currentColor"
            strokeOpacity=".12"
            strokeDasharray="2 7"
          />

          <ellipse
            cx="260" cy="177" rx="227" ry="151"
            stroke="currentColor"
            strokeOpacity=".06"
          />
        </g>

        {[4, 3, 2, 1, 0].map(i => (
          <g
            className="architecture-layer"
            key={i}
            style={{
              animationDelay: `${i * -0.55}s`
            }}
          >
            <path
              d={`M260 ${40+i*32}
                  L421 ${105+i*32}
                  L260 ${170+i*32}
                  L99 ${105+i*32}Z`}
              fill="#111112"
              fillOpacity=".95"
              stroke="currentColor"
              strokeOpacity={.82-i*.12}
              strokeWidth=".85"
            />

            <path
              d={`M99 ${105+i*32}
                  L260 ${170+i*32}
                  L421 ${105+i*32}`}
              stroke="currentColor"
              strokeOpacity={.7-i*.1}
              strokeWidth="1.15"
            />

            <circle
              cx="260"
              cy={170+i*32}
              r="2.2"
              fill="currentColor"
              opacity={.9-i*.12}
            />

            <path
              d={`M421 ${105+i*32}
                  H455`}
              stroke="currentColor"
              strokeOpacity=".18"
            />

            <text
              x="466"
              y={108+i*32}
              fill="currentColor"
              opacity=".55"
              fontSize="9"
              fontFamily="monospace"
            >
              0{i+1}
            </text>
          </g>
        ))}

        <path
          className="architecture-signal"
          d="M260 20V105L421 170L260 235V320"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeDasharray="4 170"
          opacity=".75"
        />

        <g fontFamily="monospace" fontSize="9"
          fill="currentColor" opacity=".38">
          <text x="25" y="25">STR / AXONOMETRIC</text>
          <text x="25" y="325">SYSTEM ARCHITECTURE</text>
          <text x="420" y="325">FIG. 01</text>
        </g>
      </svg>
    </div>
  );
}

export function WorkspaceHero({
  username,
  operational
}: {
  username?: string;
  operational?: string;
}) {
  return (
    <section className="workspace-hero">
      <div className="hero-content">
        <div className="eyebrow">
          STRATUM / ENGINEERING ENVIRONMENT
        </div>

        <h1>
          From source<br/>
          <span>to system.</span>
        </h1>

        <p>
          Independent infrastructure.
          Complete engineering ownership.
        </p>

        <div className="hero-meta">
          <span>
            INSTANCE / LOCAL
          </span>

          {username && (
            <span>WORKSPACE / {username}</span>
          )}

          <span className="hero-health">
            <i className={
              operational === "operational"
                ? "signal healthy"
                : "signal"
            }/>
            {operational || "Awaiting health"}
          </span>
        </div>
      </div>

      <Architecture compact/>
    </section>
  );
}

export function ExecutionPath() {
  const stages = [
    ["01", "Source"],
    ["02", "Inspect"],
    ["03", "Execute"],
    ["04", "Package"],
    ["05", "Deliver"]
  ];

  return (
    <section className="execution-path">
      <div className="execution-caption">
        <span>DELIVERY ARCHITECTURE</span>
        <span>WORKFLOW MODEL / 05 STAGES</span>
      </div>

      <div className="execution-stages">
        {stages.map(([number, name]) => (
          <div className="execution-stage" key={number}>
            <div className="stage-marker">
              <span>{number}</span>
            </div>
            <span>{name}</span>
          </div>
        ))}
      </div>

      <div className="execution-footnote">
        Reference workflow · Individual runs show actual execution states.
      </div>
    </section>
  );
}
