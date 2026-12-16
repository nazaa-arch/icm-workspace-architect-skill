export type ContextTier = "system" | "domain" | "workflow" | "task";

export const VALID_TIERS: readonly ContextTier[] = [
  "system",
  "domain",
  "workflow",
  "task",
];

export const TIER_LABELS: Record<ContextTier, string> = {
  system: "L0 System Charter",
  domain: "L1 Domain Contracts",
  workflow: "L2 Stage Workflows",
  task: "L3 Task Context",
};

export interface ContextNode {
  id: string;
  title: string;
  tier: ContextTier;
  path: string;
  summary: string;
  estimated_tokens: number;
  required: boolean;
  tags: string[];
}

export interface WorkflowStage {
  id: string;
  name: string;
  objective: string;
  depends_on: string[];
  context_refs: string[];
  exclude_globs: string[];
  entry_criteria: string[];
  exit_artifacts: string[];
  verification_cmd: string;
  token_budget: number;
}

export interface WorkspacePlan {
  name: string;
  description: string;
  architecture_style: string;
  max_stage_tokens: number;
  nodes: ContextNode[];
  stages: WorkflowStage[];
  metadata?: Record<string, string>;
}

export interface ValidationIssue {
  severity: "error" | "warning" | "info";
  code: string;
  message: string;
  target_id?: string;
}

export interface StageMetrics {
  stage_id: string;
  stage_name: string;
  loaded_tokens: number;
  token_budget: number;
  utilization_pct: number;
  context_refs_count: number;
  has_verification: boolean;
}

export interface HealthReport {
  valid: boolean;
  readiness_score: number;
  total_nodes: number;
  total_stages: number;
  total_corpus_tokens: number;
  avg_stage_tokens: number;
  isolation_ratio: number;
  execution_order: string[];
  stage_metrics: StageMetrics[];
  issues: ValidationIssue[];
}

export type PresetKey = "nextjs-fullstack" | "python-cli" | "agent-skill";

export function estimateTokens(text: string): number {
  const stripped = text.trim();
  if (!stripped) return 0;
  const charEst = stripped.length / 4;
  const wordEst = stripped.split(/\s+/).length * 1.3;
  return Math.max(1, Math.round((charEst + wordEst) / 2));
}

export function topologicalSortStages(stages: WorkflowStage[]): {
  order: string[];
  hasCycle: boolean;
} {
  const stageIds = stages.map((s) => s.id);
  const stageSet = new Set(stageIds);
  const inDegree = new Map<string, number>(stageIds.map((id) => [id, 0]));
  const dependents = new Map<string, string[]>(stageIds.map((id) => [id, []]));

  for (const stage of stages) {
    const seen = new Set<string>();
    for (const dep of stage.depends_on) {
      if (stageSet.has(dep) && !seen.has(dep)) {
        seen.add(dep);
        dependents.get(dep)?.push(stage.id);
        inDegree.set(stage.id, (inDegree.get(stage.id) ?? 0) + 1);
      }
    }
  }

  const queue: string[] = stageIds.filter((id) => (inDegree.get(id) ?? 0) === 0);
  const order: string[] = [];

  while (queue.length > 0) {
    const current = queue.shift()!;
    order.push(current);
    for (const next of dependents.get(current) ?? []) {
      const nextDegree = (inDegree.get(next) ?? 0) - 1;
      inDegree.set(next, nextDegree);
      if (nextDegree === 0) queue.push(next);
    }
  }

  return {
    order: order.length === stageIds.length ? order : [],
    hasCycle: order.length !== stageIds.length,
  };
}

export function validateAndAnalyze(plan: WorkspacePlan): HealthReport {
  const issues: ValidationIssue[] = [];

  if (!plan.name.trim()) {
    issues.push({
      severity: "error",
      code: "ERR_EMPTY_PLAN_NAME",
      message: "Workspace plan name must not be empty.",
    });
  }

  if (plan.nodes.length === 0 || plan.stages.length === 0) {
    issues.push({
      severity: "error",
      code: "ERR_EMPTY_PLAN",
      message:
        "Workspace plan must define at least one context node and one workflow stage.",
    });
  }

  const nodeMap = new Map<string, ContextNode>();
  for (const node of plan.nodes) {
    if (nodeMap.has(node.id)) {
      issues.push({
        severity: "error",
        code: "ERR_DUPLICATE_NODE_ID",
        message: `Duplicate context node ID '${node.id}'.`,
        target_id: node.id,
      });
    } else {
      nodeMap.set(node.id, node);
    }

    if (!VALID_TIERS.includes(node.tier)) {
      issues.push({
        severity: "error",
        code: "ERR_INVALID_TIER",
        message: `Context node '${node.id}' has invalid tier '${node.tier}'.`,
        target_id: node.id,
      });
    }

    if (node.estimated_tokens <= 0) {
      issues.push({
        severity: "warning",
        code: "WARN_ZERO_TOKEN_NODE",
        message: `Context node '${node.id}' has non-positive token estimate (${node.estimated_tokens}).`,
        target_id: node.id,
      });
    }
  }

  const stageMap = new Map<string, WorkflowStage>();
  const referencedNodes = new Set<string>();

  for (const stage of plan.stages) {
    if (stageMap.has(stage.id)) {
      issues.push({
        severity: "error",
        code: "ERR_DUPLICATE_STAGE_ID",
        message: `Duplicate workflow stage ID '${stage.id}'.`,
        target_id: stage.id,
      });
    } else {
      stageMap.set(stage.id, stage);
    }

    if (stage.token_budget <= 0) {
      issues.push({
        severity: "error",
        code: "ERR_INVALID_STAGE_BUDGET",
        message: `Stage '${stage.id}' must have a positive token_budget.`,
        target_id: stage.id,
      });
    }
  }

  for (const stage of plan.stages) {
    for (const dep of stage.depends_on) {
      if (!stageMap.has(dep)) {
        issues.push({
          severity: "error",
          code: "ERR_UNKNOWN_DEPENDENCY",
          message: `Stage '${stage.id}' depends on unknown stage '${dep}'.`,
          target_id: stage.id,
        });
      } else if (dep === stage.id) {
        issues.push({
          severity: "error",
          code: "ERR_SELF_DEPENDENCY",
          message: `Stage '${stage.id}' cannot depend on itself.`,
          target_id: stage.id,
        });
      }
    }

    const seenRefs = new Set<string>();
    for (const ref of stage.context_refs) {
      if (seenRefs.has(ref)) {
        issues.push({
          severity: "warning",
          code: "WARN_DUPLICATE_CONTEXT_REF",
          message: `Stage '${stage.id}' references context node '${ref}' multiple times.`,
          target_id: stage.id,
        });
      }
      seenRefs.add(ref);
      if (!nodeMap.has(ref)) {
        issues.push({
          severity: "error",
          code: "ERR_UNKNOWN_CONTEXT_REF",
          message: `Stage '${stage.id}' references unknown context node '${ref}'.`,
          target_id: stage.id,
        });
      } else {
        referencedNodes.add(ref);
      }
    }
  }

  const { order, hasCycle } = topologicalSortStages(plan.stages);
  if (hasCycle) {
    issues.push({
      severity: "error",
      code: "ERR_DEPENDENCY_CYCLE",
      message: "Circular stage dependency detected in workflow DAG.",
    });
  }

  for (const node of plan.nodes) {
    if (!referencedNodes.has(node.id)) {
      issues.push({
        severity: "warning",
        code: "WARN_ORPHAN_NODE",
        message: `Context node '${node.id}' is not referenced by any workflow stage.`,
        target_id: node.id,
      });
    }
  }

  const stageMetrics: StageMetrics[] = [];
  const totalCorpusTokens = plan.nodes.reduce(
    (sum, node) => sum + Math.max(0, node.estimated_tokens),
    0
  );
  let totalLoadedAcrossStages = 0;

  for (const stage of plan.stages) {
    const uniqueRefs = Array.from(new Set(stage.context_refs));
    const loadedTokens = uniqueRefs.reduce((sum, ref) => {
      const node = nodeMap.get(ref);
      return sum + (node ? Math.max(0, node.estimated_tokens) : 0);
    }, 0);
    totalLoadedAcrossStages += loadedTokens;
    const utilization =
      stage.token_budget > 0
        ? Math.round((loadedTokens / stage.token_budget) * 1000) / 10
        : 0;

    stageMetrics.push({
      stage_id: stage.id,
      stage_name: stage.name,
      loaded_tokens: loadedTokens,
      token_budget: stage.token_budget,
      utilization_pct: utilization,
      context_refs_count: uniqueRefs.length,
      has_verification: stage.verification_cmd.trim().length > 0,
    });

    if (stage.token_budget > 0 && loadedTokens > stage.token_budget) {
      issues.push({
        severity: "error",
        code: "ERR_STAGE_BUDGET_EXCEEDED",
        message: `Stage '${stage.id}' loads ${loadedTokens} tokens, exceeding budget of ${stage.token_budget}.`,
        target_id: stage.id,
      });
    } else if (stage.token_budget > 0 && utilization >= 85) {
      issues.push({
        severity: "warning",
        code: "WARN_HIGH_STAGE_UTILIZATION",
        message: `Stage '${stage.id}' uses ${utilization}% of its token budget.`,
        target_id: stage.id,
      });
    }

    if (loadedTokens > plan.max_stage_tokens) {
      issues.push({
        severity: "warning",
        code: "WARN_EXCEEDS_WORKSPACE_CAP",
        message: `Stage '${stage.id}' loads ${loadedTokens} tokens, above workspace cap (${plan.max_stage_tokens}).`,
        target_id: stage.id,
      });
    }

    if (stage.exit_artifacts.length === 0) {
      issues.push({
        severity: "warning",
        code: "WARN_MISSING_EXIT_ARTIFACTS",
        message: `Stage '${stage.id}' defines no exit_artifacts.`,
        target_id: stage.id,
      });
    }

    if (!stage.verification_cmd.trim()) {
      issues.push({
        severity: "warning",
        code: "WARN_MISSING_VERIFICATION",
        message: `Stage '${stage.id}' defines no verification_cmd.`,
        target_id: stage.id,
      });
    }

    if (plan.stages.length > 1 && plan.nodes.length >= 3) {
      const coverage = uniqueRefs.length / plan.nodes.length;
      if (coverage >= 0.85) {
        issues.push({
          severity: "warning",
          code: "WARN_LOW_ISOLATION",
          message: `Stage '${stage.id}' loads ${uniqueRefs.length}/${plan.nodes.length} nodes (${Math.round(coverage * 100)}%), risking context rot.`,
          target_id: stage.id,
        });
      }
    }
  }

  const avgStageTokens =
    plan.stages.length > 0
      ? Math.round((totalLoadedAcrossStages / plan.stages.length) * 10) / 10
      : 0;

  const isolationRatio =
    totalCorpusTokens > 0 && plan.stages.length > 0
      ? Math.round(Math.max(0, 1 - avgStageTokens / totalCorpusTokens) * 1000) /
        1000
      : 0;

  const errorCount = issues.filter((i) => i.severity === "error").length;
  const warningCount = issues.filter((i) => i.severity === "warning").length;
  const readinessScore = Math.max(
    0,
    Math.min(100, 100 - errorCount * 20 - warningCount * 7)
  );

  return {
    valid: errorCount === 0,
    readiness_score: readinessScore,
    total_nodes: plan.nodes.length,
    total_stages: plan.stages.length,
    total_corpus_tokens: totalCorpusTokens,
    avg_stage_tokens: avgStageTokens,
    isolation_ratio: isolationRatio,
    execution_order: order,
    stage_metrics: stageMetrics,
    issues,
  };
}

export function renderRootContextMarkdown(
  plan: WorkspacePlan,
  report: HealthReport
): string {
  const lines = [
    `# ${plan.name} — ICM Workspace Context`,
    "",
    `> ${plan.description}`,
    "",
    `- **Architecture Style:** \`${plan.architecture_style}\``,
    `- **Readiness Score:** \`${report.readiness_score}/100\``,
    `- **Context Isolation Ratio:** \`${(report.isolation_ratio * 100).toFixed(1)}%\``,
    "",
    "## Context Layers",
    "",
    "| ID | Tier | Title | Path | Est. Tokens |",
    "| --- | --- | --- | --- | ---: |",
    ...plan.nodes.map(
      (n) =>
        `| \`${n.id}\` | ${TIER_LABELS[n.tier]} | ${n.title} | \`${n.path}\` | ${n.estimated_tokens} |`
    ),
    "",
    "## Execution Order",
    "",
    `\`${report.execution_order.length > 0 ? report.execution_order.join(" -> ") : "UNRESOLVED"}\``,
    "",
  ];
  return lines.join("\n");
}

export function renderMermaidGraph(plan: WorkspacePlan): string {
  const safeId = (raw: string) => raw.replace(/[^a-zA-Z0-9_]/g, "_");
  const lines: string[] = ["flowchart LR"];
  for (const stage of plan.stages) {
    lines.push(
      `    ${safeId(stage.id)}["${stage.name.replace(/"/g, "'")} (${stage.id})"]`
    );
  }
  for (const stage of plan.stages) {
    for (const dep of stage.depends_on) {
      lines.push(`    ${safeId(dep)} --> ${safeId(stage.id)}`);
    }
  }
  for (const node of plan.nodes) {
    lines.push(
      `    ctx_${safeId(node.id)}(["${node.title.replace(/"/g, "'")} · ${node.tier}"])`
    );
  }
  for (const stage of plan.stages) {
    for (const ref of Array.from(new Set(stage.context_refs))) {
      lines.push(`    ctx_${safeId(ref)} -.-> ${safeId(stage.id)}`);
    }
  }
  return lines.join("\n");
}

export function getPresetPlan(preset: PresetKey): WorkspacePlan {
  const presets: Record<PresetKey, WorkspacePlan> = {
    "nextjs-fullstack": {
      name: "nextjs-icm-workspace",
      description:
        "Context-first Next.js fullstack workflow separating system charter, API contracts, UI tokens, and verification gates.",
      architecture_style: "layered-icm",
      max_stage_tokens: 6000,
      nodes: [
        {
          id: "sys-charter",
          title: "Root ICM Charter",
          tier: "system",
          path: "CONTEXT.md",
          summary:
            "Project invariants, directory boundaries, non-goals, and coding conventions.",
          estimated_tokens: 650,
          required: true,
          tags: ["invariants", "architecture"],
        },
        {
          id: "domain-schema",
          title: "Domain & Database Schema",
          tier: "domain",
          path: "docs/contracts/schema.md",
          summary: "Canonical entity types, relations, and validation rules.",
          estimated_tokens: 1100,
          required: true,
          tags: ["database", "types"],
        },
        {
          id: "api-contract",
          title: "HTTP & Server Action Contracts",
          tier: "domain",
          path: "docs/contracts/api.md",
          summary:
            "Route handlers, request/response DTOs, auth guards, and error envelopes.",
          estimated_tokens: 1200,
          required: true,
          tags: ["api", "contracts"],
        },
        {
          id: "ui-tokens",
          title: "UI Design Tokens & Accessibility",
          tier: "domain",
          path: "docs/contracts/ui-system.md",
          summary:
            "Color palette, typography scale, spacing tokens, and WCAG keyboard rules.",
          estimated_tokens: 900,
          required: true,
          tags: ["ui", "a11y"],
        },
        {
          id: "wf-backend",
          title: "Backend Route Playbook",
          tier: "workflow",
          path: "stages/api-layer.md",
          summary:
            "Step-by-step instructions for validated route handlers and unit tests.",
          estimated_tokens: 700,
          required: true,
          tags: ["workflow", "backend"],
        },
        {
          id: "wf-frontend",
          title: "Frontend Component Playbook",
          tier: "workflow",
          path: "stages/ui-layer.md",
          summary:
            "Guidelines for building components strictly against API DTOs.",
          estimated_tokens: 750,
          required: true,
          tags: ["workflow", "frontend"],
        },
        {
          id: "task-e2e",
          title: "Verification & Smoke Checklist",
          tier: "task",
          path: "stages/verify.md",
          summary:
            "Typecheck, smoke tests, and production build verification gates.",
          estimated_tokens: 500,
          required: true,
          tags: ["testing", "qa"],
        },
      ],
      stages: [
        {
          id: "stage-contracts",
          name: "Define Domain & API Contracts",
          objective:
            "Lock down canonical types, schema invariants, and API DTOs before writing runtime code.",
          depends_on: [],
          context_refs: ["sys-charter", "domain-schema", "api-contract"],
          exclude_globs: ["src/app/**", "tests/e2e/**"],
          entry_criteria: ["Product requirements finalized"],
          exit_artifacts: ["docs/contracts/schema.md", "src/lib/types.ts"],
          verification_cmd: "npx tsc --noEmit",
          token_budget: 4000,
        },
        {
          id: "stage-api",
          name: "Implement Backend Handlers",
          objective:
            "Build route handlers and domain services conforming strictly to api-contract.",
          depends_on: ["stage-contracts"],
          context_refs: [
            "sys-charter",
            "domain-schema",
            "api-contract",
            "wf-backend",
          ],
          exclude_globs: ["src/components/**", "src/app/**/page.tsx"],
          entry_criteria: ["src/lib/types.ts compiles cleanly"],
          exit_artifacts: ["src/app/api/**/*.ts", "tests/api.test.ts"],
          verification_cmd: "npm test -- api",
          token_budget: 5000,
        },
        {
          id: "stage-ui",
          name: "Build Frontend Workspace UI",
          objective:
            "Implement accessible App Router pages using UI tokens and frozen DTOs.",
          depends_on: ["stage-contracts"],
          context_refs: [
            "sys-charter",
            "api-contract",
            "ui-tokens",
            "wf-frontend",
          ],
          exclude_globs: ["src/app/api/**", "migrations/**"],
          entry_criteria: ["API contracts frozen"],
          exit_artifacts: ["src/app/page.tsx", "src/components/**"],
          verification_cmd: "npm run lint && npx tsc --noEmit",
          token_budget: 5000,
        },
        {
          id: "stage-verify",
          name: "End-to-End Integration Gate",
          objective:
            "Verify full build, integration contracts, and regression suite before handoff.",
          depends_on: ["stage-api", "stage-ui"],
          context_refs: ["sys-charter", "task-e2e"],
          exclude_globs: ["docs/drafts/**"],
          entry_criteria: ["API and UI stages pass local checks"],
          exit_artifacts: ["build-report.json"],
          verification_cmd: "npm run build && npm test",
          token_budget: 3000,
        },
      ],
    },
    "python-cli": {
      name: "python-cli-icm",
      description:
        "Zero-dependency Python library and CLI workflow with strict separation between models, engine, and CLI.",
      architecture_style: "layered-icm",
      max_stage_tokens: 5000,
      nodes: [
        {
          id: "sys-charter",
          title: "Python Charter & Constraints",
          tier: "system",
          path: "CONTEXT.md",
          summary:
            "Python 3.10+ stdlib-only rules, error handling, and style conventions.",
          estimated_tokens: 550,
          required: true,
          tags: ["python", "stdlib"],
        },
        {
          id: "data-models",
          title: "Dataclass & Serialization Spec",
          tier: "domain",
          path: "docs/models.md",
          summary: "Typed dataclasses and JSON serialization contracts.",
          estimated_tokens: 850,
          required: true,
          tags: ["models"],
        },
        {
          id: "cli-contract",
          title: "CLI Subcommands & Exit Codes",
          tier: "domain",
          path: "docs/cli-spec.md",
          summary: "Subcommand flags, stdout/stderr formatting, and exit codes.",
          estimated_tokens: 750,
          required: true,
          tags: ["cli"],
        },
        {
          id: "test-matrix",
          title: "Unittest Verification Matrix",
          tier: "task",
          path: "docs/test-matrix.md",
          summary: "Unit, edge-case, and subprocess CLI test cases.",
          estimated_tokens: 600,
          required: true,
          tags: ["tests"],
        },
      ],
      stages: [
        {
          id: "stage-models",
          name: "Author Core Models",
          objective: "Define dataclasses and JSON round-trip serialization.",
          depends_on: [],
          context_refs: ["sys-charter", "data-models"],
          exclude_globs: ["tests/**"],
          entry_criteria: ["Specification reviewed"],
          exit_artifacts: ["pkg/models.py"],
          verification_cmd: "python -m unittest tests/test_models.py",
          token_budget: 3000,
        },
        {
          id: "stage-cli",
          name: "Build CLI & Runner",
          objective: "Wire argparse subcommands to core engine functions.",
          depends_on: ["stage-models"],
          context_refs: ["sys-charter", "cli-contract"],
          exclude_globs: ["docs/drafts/**"],
          entry_criteria: ["Core models tested"],
          exit_artifacts: ["pkg/cli.py", "pkg/__main__.py"],
          verification_cmd: "python -m unittest discover -s tests -v",
          token_budget: 3000,
        },
        {
          id: "stage-qa",
          name: "Full Suite Verification",
          objective: "Run full unittest discovery and verify CLI exit codes.",
          depends_on: ["stage-cli"],
          context_refs: ["sys-charter", "test-matrix"],
          exclude_globs: [],
          entry_criteria: ["CLI implemented"],
          exit_artifacts: ["test-summary.txt"],
          verification_cmd: "python -m unittest discover -s tests -v",
          token_budget: 2500,
        },
      ],
    },
    "agent-skill": {
      name: "agent-skill-icm",
      description:
        "Context-first workflow for authoring, validating, and evaluating portable AI Agent Skills.",
      architecture_style: "skill-driven",
      max_stage_tokens: 5000,
      nodes: [
        {
          id: "sys-charter",
          title: "Agent Skill Architecture Charter",
          tier: "system",
          path: "CONTEXT.md",
          summary:
            "Progressive disclosure principles, minimal context footprint, and safety rules.",
          estimated_tokens: 600,
          required: true,
          tags: ["skill", "charter"],
        },
        {
          id: "trigger-spec",
          title: "Skill Trigger & Frontmatter Spec",
          tier: "domain",
          path: "docs/trigger-spec.md",
          summary:
            "YAML frontmatter fields, activation triggers, and negative boundaries.",
          estimated_tokens: 700,
          required: true,
          tags: ["triggers"],
        },
        {
          id: "tool-guardrails",
          title: "Tooling & Verification Guardrails",
          tier: "workflow",
          path: "docs/guardrails.md",
          summary:
            "Deterministic script hooks, validation gates, and output rules.",
          estimated_tokens: 800,
          required: true,
          tags: ["guardrails"],
        },
        {
          id: "eval-rubric",
          title: "Skill Evaluation Rubric",
          tier: "task",
          path: "docs/eval-rubric.md",
          summary:
            "Prompt scenarios testing activation precision and output compliance.",
          estimated_tokens: 650,
          required: true,
          tags: ["eval"],
        },
      ],
      stages: [
        {
          id: "stage-spec",
          name: "Design Skill Triggers & Scope",
          objective:
            "Define concise frontmatter and explicit when-to-use / when-not-to-use criteria.",
          depends_on: [],
          context_refs: ["sys-charter", "trigger-spec"],
          exclude_globs: [],
          entry_criteria: ["Target workflow identified"],
          exit_artifacts: ["SKILL.md"],
          verification_cmd: "python -m icm_architect validate icm-plan.json",
          token_budget: 3000,
        },
        {
          id: "stage-scripts",
          name: "Implement Supporting Scripts",
          objective:
            "Add deterministic CLI helpers that keep context windows lean.",
          depends_on: ["stage-spec"],
          context_refs: ["sys-charter", "tool-guardrails"],
          exclude_globs: [],
          entry_criteria: ["Skill triggers approved"],
          exit_artifacts: ["scripts/run.py"],
          verification_cmd: "python -m unittest discover -s tests -v",
          token_budget: 3000,
        },
        {
          id: "stage-eval",
          name: "Evaluate Skill Compliance",
          objective:
            "Verify agent execution adheres to context routing and guardrails.",
          depends_on: ["stage-scripts"],
          context_refs: ["sys-charter", "eval-rubric"],
          exclude_globs: [],
          entry_criteria: ["Supporting scripts pass unit tests"],
          exit_artifacts: ["eval-report.md"],
          verification_cmd: "python -m unittest discover -s tests -v",
          token_budget: 2500,
        },
      ],
    },
  };

  return structuredClone(presets[preset]);
}
