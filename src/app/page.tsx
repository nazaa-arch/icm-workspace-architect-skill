"use client";

import { useMemo, useState } from "react";
import {
  ContextTier,
  PresetKey,
  TIER_LABELS,
  WorkspacePlan,
  getPresetPlan,
  renderMermaidGraph,
  renderRootContextMarkdown,
  validateAndAnalyze,
} from "../lib/icm";

export default function PlannerPage() {
  const [preset, setPreset] = useState<PresetKey>("nextjs-fullstack");
  const [plan, setPlan] = useState<WorkspacePlan>(() =>
    getPresetPlan("nextjs-fullstack")
  );
  const [newNodeTitle, setNewNodeTitle] = useState("");
  const [newNodeTier, setNewNodeTier] = useState<ContextTier>("domain");
  const [newNodeTokens, setNewNodeTokens] = useState(600);
  const [copyStatus, setCopyStatus] = useState("");

  const report = useMemo(() => validateAndAnalyze(plan), [plan]);
  const rootContext = useMemo(
    () => renderRootContextMarkdown(plan, report),
    [plan, report]
  );
  const mermaidGraph = useMemo(() => renderMermaidGraph(plan), [plan]);

  function handlePresetChange(nextPreset: PresetKey) {
    setPreset(nextPreset);
    setPlan(getPresetPlan(nextPreset));
    setCopyStatus("");
  }

  function handleToggleStageContext(stageId: string, nodeId: string) {
    setPlan((prev) => ({
      ...prev,
      stages: prev.stages.map((stage) => {
        if (stage.id !== stageId) return stage;
        const exists = stage.context_refs.includes(nodeId);
        return {
          ...stage,
          context_refs: exists
            ? stage.context_refs.filter((ref) => ref !== nodeId)
            : [...stage.context_refs, nodeId],
        };
      }),
    }));
  }

  function handleAddNode(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = newNodeTitle.trim();
    if (!trimmed) return;
    const slug = trimmed
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
    const id = `${newNodeTier}-${slug || "node"}-${plan.nodes.length + 1}`;
    setPlan((prev) => ({
      ...prev,
      nodes: [
        ...prev.nodes,
        {
          id,
          title: trimmed,
          tier: newNodeTier,
          path: `docs/${slug || "context"}.md`,
          summary: `Custom ${newNodeTier} context node added in planner.`,
          estimated_tokens: Math.max(50, Number(newNodeTokens) || 400),
          required: true,
          tags: [newNodeTier],
        },
      ],
    }));
    setNewNodeTitle("");
  }

  async function handleCopy(label: string, content: string) {
    try {
      await navigator.clipboard.writeText(content);
      setCopyStatus(`${label} copied to clipboard.`);
    } catch {
      setCopyStatus(`Could not access clipboard for ${label}.`);
    }
  }

  return (
    <div className="page-shell">
      <a href="#planner-main" className="skip-link">
        Skip to planner
      </a>

      <header className="site-header">
        <div>
          <h1 id="planner-title">ICM Workspace Architect</h1>
          <p className="subtitle">
            Design context-first coding workflows before writing code. Scope
            each execution stage to prevent context rot and token overflow.
          </p>
        </div>

        <div className="toolbar">
          <div className="field-group">
            <label htmlFor="preset-select" className="field-label">
              Architecture Preset
            </label>
            <select
              id="preset-select"
              className="control"
              value={preset}
              onChange={(e) => handlePresetChange(e.target.value as PresetKey)}
            >
              <option value="nextjs-fullstack">nextjs-fullstack</option>
              <option value="python-cli">python-cli</option>
              <option value="agent-skill">agent-skill</option>
            </select>
          </div>

          <button
            type="button"
            className="btn btn-primary"
            onClick={() =>
              handleCopy("icm-plan.json", JSON.stringify(plan, null, 2))
            }
          >
            Copy icm-plan.json
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => handleCopy("CONTEXT.md", rootContext)}
          >
            Copy CONTEXT.md
          </button>
        </div>
      </header>

      <main id="planner-main" tabIndex={-1}>
        <section aria-label="Workspace health metrics" className="kpi-grid">
          <div className="card">
            <p className="kpi-label">Validation Status</p>
            <p
              className={`kpi-value ${report.valid ? "status-ok" : "status-err"}`}
            >
              {report.valid ? "VALID" : "INVALID"}
            </p>
          </div>
          <div className="card">
            <p className="kpi-label">Readiness Score</p>
            <p className="kpi-value">{report.readiness_score}/100</p>
          </div>
          <div className="card">
            <p className="kpi-label">Context Isolation Ratio</p>
            <p className="kpi-value">
              {(report.isolation_ratio * 100).toFixed(1)}%
            </p>
          </div>
          <div className="card">
            <p className="kpi-label">Avg Stage Footprint</p>
            <p className="kpi-value">
              {report.avg_stage_tokens} / {report.total_corpus_tokens} tok
            </p>
          </div>
        </section>

        <div className="main-grid">
          <section className="card" aria-labelledby="nodes-heading">
            <h2 id="nodes-heading">Context Layers ({plan.nodes.length})</h2>
            <table className="data-table">
              <caption>
                Layered context nodes registered for {plan.name}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Node</th>
                  <th scope="col">Tier</th>
                  <th scope="col">Tokens</th>
                </tr>
              </thead>
              <tbody>
                {plan.nodes.map((node) => (
                  <tr key={node.id}>
                    <td>
                      <strong>{node.title}</strong>
                      <br />
                      <code>{node.path}</code>
                    </td>
                    <td>{TIER_LABELS[node.tier]}</td>
                    <td>{node.estimated_tokens}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <form
              onSubmit={handleAddNode}
              style={{ marginBlockStart: "1rem" }}
              aria-label="Add context node"
            >
              <h3>Add Context Node</h3>
              <div className="toolbar">
                <div className="field-group">
                  <label htmlFor="node-title" className="field-label">
                    Title
                  </label>
                  <input
                    id="node-title"
                    type="text"
                    className="control"
                    value={newNodeTitle}
                    onChange={(e) => setNewNodeTitle(e.target.value)}
                    placeholder="e.g. Auth Middleware Contract"
                    required
                  />
                </div>
                <div className="field-group">
                  <label htmlFor="node-tier" className="field-label">
                    Tier
                  </label>
                  <select
                    id="node-tier"
                    className="control"
                    value={newNodeTier}
                    onChange={(e) =>
                      setNewNodeTier(e.target.value as ContextTier)
                    }
                  >
                    <option value="system">L0 system</option>
                    <option value="domain">L1 domain</option>
                    <option value="workflow">L2 workflow</option>
                    <option value="task">L3 task</option>
                  </select>
                </div>
                <div className="field-group">
                  <label htmlFor="node-tokens" className="field-label">
                    Est. Tokens
                  </label>
                  <input
                    id="node-tokens"
                    type="number"
                    min={50}
                    step={50}
                    className="control"
                    value={newNodeTokens}
                    onChange={(e) => setNewNodeTokens(Number(e.target.value))}
                  />
                </div>
                <button type="submit" className="btn btn-primary">
                  Add Node
                </button>
              </div>
            </form>
          </section>

          <section className="card" aria-labelledby="stages-heading">
            <h2 id="stages-heading">
              Stage Context Routing ({plan.stages.length})
            </h2>
            <p className="subtitle" style={{ marginBlockEnd: "0.75rem" }}>
              Execution Order:{" "}
              <code>
                {report.execution_order.length > 0
                  ? report.execution_order.join(" -> ")
                  : "Cycle detected"}
              </code>
            </p>
            <ul className="stage-list">
              {plan.stages.map((stage) => {
                const metric = report.stage_metrics.find(
                  (m) => m.stage_id === stage.id
                );
                const overBudget =
                  metric && metric.loaded_tokens > metric.token_budget;
                return (
                  <li key={stage.id} className="stage-item">
                    <strong>{stage.name}</strong> (<code>{stage.id}</code>)
                    <p
                      className={overBudget ? "status-err" : ""}
                      style={{ marginBlock: "0.25rem" }}
                    >
                      Budget: {metric?.loaded_tokens ?? 0} /{" "}
                      {stage.token_budget} tokens ({metric?.utilization_pct ?? 0}
                      %)
                    </p>
                    <div className="chip-group">
                      {plan.nodes.map((node) => {
                        const checked = stage.context_refs.includes(node.id);
                        return (
                          <label key={node.id} className="chip-toggle">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                handleToggleStageContext(stage.id, node.id)
                              }
                            />
                            <span>{node.id}</span>
                          </label>
                        );
                      })}
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>

        <div className="main-grid">
          <section className="card" aria-labelledby="issues-heading">
            <h2 id="issues-heading">
              Diagnostics ({report.issues.length})
            </h2>
            {report.issues.length === 0 ? (
              <p className="status-ok">
                Zero issues detected. Workspace context boundaries are clean.
              </p>
            ) : (
              <ul>
                {report.issues.map((issue, idx) => (
                  <li
                    key={`${issue.code}-${idx}`}
                    className={
                      issue.severity === "error" ? "status-err" : "status-warn"
                    }
                  >
                    <strong>[{issue.severity.toUpperCase()}]</strong>{" "}
                    <code>{issue.code}</code>: {issue.message}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card" aria-labelledby="mermaid-heading">
            <h2 id="mermaid-heading">Mermaid Dependency Graph</h2>
            <pre className="code-block">{mermaidGraph}</pre>
          </section>
        </div>

        <p role="status" aria-live="polite" className="sr-status">
          {copyStatus}
        </p>
      </main>
    </div>
  );
}
