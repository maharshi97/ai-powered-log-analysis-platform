"""Generate the LinkedIn post .docx for Day 03.

Run:
    pip install python-docx
    python generate_post_docx.py
"""
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_LINE_SPACING


POST_BLOCKS = [
    # HOOK
    "🚀 Day 03 of my 60-day DevOps challenge: I built an AI-powered log analysis platform that drops MTTR from 4 hours to under 35 minutes.",

    # PROBLEM
    "𝗧𝗵𝗲 𝗽𝗿𝗼𝗯𝗹𝗲𝗺: a SaaS platform with 50 microservices generates 500 GB/day of logs. On-call engineers spend ~4 hours per incident manually grepping Kibana to find the root cause. Multiply that across 200 incidents/year and you've burned 800 engineering hours just *finding* causes — before fixing anything.",

    # WHAT I BUILT
    "𝗪𝗵𝗮𝘁 𝗜 𝗯𝘂𝗶𝗹𝘁:",
    "→ Fluentd DaemonSet ships container logs into AWS OpenSearch (VPC-only, multi-AZ, FGAC enabled)",
    "→ A Python FastAPI service detects error spikes and runs a top-pattern aggregation",
    "→ LangChain + gpt-4o-mini turns the raw patterns into a structured RootCauseHypothesis (summary, confidence, evidence, suggested actions)",
    "→ Pydantic schema validation makes the LLM output safe to render in Grafana panels and Slack cards",
    "→ Terraform provisions the whole stack: VPC, EKS 1.31, OpenSearch, IRSA roles, the works",
    "→ GitHub Actions handles CI (ruff, mypy, kubeconform, Trivy) + OIDC-based deploys with Kustomize overlays for dev/staging/prod",

    # CHALLENGES
    "𝗖𝗵𝗮𝗹𝗹𝗲𝗻𝗴𝗲𝘀:",
    "→ My first prompt let the LLM hallucinate service names that didn't exist. I fixed it by *never* feeding raw log lines into the model — only aggregated counts and `terms` aggregations on `message.keyword`. Hallucinations dropped to near-zero.",
    "→ Cost runaway: a bad retry loop quadrupled token spend overnight. I added a Prometheus alert (`LLMTokenSpikeUnusual`) that pages on 10-min token-rate spikes. Caught the next bug in 8 minutes.",
    "→ OpenAI outages would have killed the analyzer. I added a non-LLM fallback that returns the raw error pattern with low confidence — service stays useful even when its smartest dependency is down.",

    # KEY LEARNINGS
    "𝗞𝗲𝘆 𝗹𝗲𝗮𝗿𝗻𝗶𝗻𝗴𝘀:",
    "✅ LLMs are great synthesizers, not great oracles — always pair them with deterministic detection",
    "✅ Structured output (LangChain JsonOutputParser + Pydantic) is the unlock for safe downstream consumers",
    "✅ IRSA over hardcoded keys, every single time. Short-lived STS tokens, scoped least privilege",
    "✅ Cost guardrails belong in alerting, not just dashboards",

    # CTA
    "How are you using LLMs in your observability stack? Anyone else found a clean way to keep cost predictable while still getting useful root-cause output?",

    # REPO
    "Full implementation → github.com/maharshi97/ai-powered-log-analysis-platform",

    # HASHTAGS
    "#DevOps #CloudEngineering #SRE #Kubernetes #Terraform #AWS #EKS #OpenSearch #AIOps #LangChain",
    "#OpenAI #Observability #InfrastructureAsCode #CloudNative #Platform Engineering #CareerTransition #DevOpsEngineer #MLOps #LLM #GitOps",
]


def main() -> None:
    doc = Document()

    # Base style
    base = doc.styles["Normal"]
    base.font.name = "Calibri"
    base.font.size = Pt(11)
    base.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    base.paragraph_format.line_spacing = 1.15
    base.paragraph_format.space_after = Pt(6)

    # Title
    title = doc.add_heading("LinkedIn Post — Day 03: AI-Powered Log Analysis Platform", level=1)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x0D, 0x11, 0x17)

    instructions = doc.add_paragraph()
    instructions.add_run(
        "Copy from the divider down. Upload linkedin-post-image.png as the post image."
    ).italic = True

    doc.add_paragraph("─" * 60)

    for block in POST_BLOCKS:
        p = doc.add_paragraph(block)
        p.paragraph_format.space_after = Pt(8)

    doc.add_paragraph("─" * 60)

    # Char count footer
    body = "\n\n".join(POST_BLOCKS)
    footer = doc.add_paragraph()
    r = footer.add_run(f"Approx character count (excluding hashtags): {len(body) - len(POST_BLOCKS[-2]) - len(POST_BLOCKS[-1]):,}")
    r.italic = True
    r.font.size = Pt(9)

    out = Path(__file__).parent / "linkedin-post.docx"
    doc.save(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
