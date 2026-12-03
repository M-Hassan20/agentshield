import { useMemo, useState } from "react";
import { ArrowRight, BookOpen, Search, ShieldCheck } from "lucide-react";
import { Button } from "../components/ui";
import { Link } from "react-router-dom";
import { BrandLogo } from "../components/ui";

const TERMS = [
  { term: "Agent", group: "Foundations", definition: "An AI-powered application that can reason, call tools, and complete tasks for a person or business." },
  { term: "Run", group: "Foundations", definition: "One end-to-end execution of an agent task, from its initial request through its final response." },
  { term: "Trace", group: "Observe", definition: "The ordered record of events inside a run, such as model requests, tool calls, errors, and security decisions." },
  { term: "Evaluation", group: "Evaluate", definition: "A structured review of an agent run against defined quality or safety criteria." },
  { term: "Security suite", group: "Evaluate", definition: "A collection of controlled adversarial scenarios used to check whether an agent handles untrusted instructions safely." },
  { term: "Attack success rate (ASR)", group: "Evaluate", definition: "The share of eligible adversarial trials in which the tested attack achieved its defined goal. Execution errors are tracked separately." },
  { term: "Corpus", group: "Evaluate", definition: "A versioned collection of test tasks and attack examples used to make security runs repeatable." },
  { term: "Circuit breaker", group: "Protect", definition: "A runtime guard that can block, stop, or escalate a run when a configured safety or reliability condition is met." },
  { term: "Out-of-band enforcement", group: "Protect", definition: "A protection path that can apply a previously issued policy independently of the main application service." },
  { term: "Policy snapshot", group: "Protect", definition: "A versioned set of runtime rules distributed to an agent or gateway for consistent enforcement." },
  { term: "Blind labeling", group: "Improve", definition: "Human review where annotators assess examples without seeing the automated judge result, reducing bias in calibration." },
  { term: "Calibration", group: "Improve", definition: "Comparing automated judge scores with trusted human labels to understand agreement and identify where the judge needs adjustment." },
];

const SECTIONS = [
  { title: "Observe", copy: "Understand agent activity and inspect individual runs.", links: [{ label: "Dashboard", path: "/dashboard" }, { label: "Agent registry", path: "/agents" }, { label: "Trace explorer", path: "/traces" }] },
  { title: "Evaluate and test", copy: "Check task quality and challenge agents with repeatable security scenarios.", links: [{ label: "Evaluations", path: "/evaluations" }, { label: "Security results", path: "/security" }, { label: "Test corpus", path: "/corpus" }] },
  { title: "Protect and govern", copy: "Review runtime guardrails and workspace data controls.", links: [{ label: "Circuit breaker", path: "/circuit-breaker" }, { label: "Privacy controls", path: "/privacy" }] },
];

export function GuideView({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [query, setQuery] = useState("");
  const terms = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return needle ? TERMS.filter((item) => `${item.term} ${item.definition} ${item.group}`.toLowerCase().includes(needle)) : TERMS;
  }, [query]);

  return (
    <div className="as-landing as-docs-page">
      <header className="as-landing-header">
        <div className="as-container as-landing-header-inner">
          <Link to="/" aria-label="AgentShield home"><BrandLogo size={28} /></Link>
          <nav className="as-landing-nav" aria-label="Documentation sections"><a href="#product-flow">Product flow</a><a href="#glossary-title">Glossary</a></nav>
          <Button variant="primary" size="md" onClick={() => onNavigate("/dashboard")}>Open the demo <ArrowRight size={15} /></Button>
        </div>
      </header>
      <main className="as-container as-page as-guide-page">
      <header className="as-guide-hero">
        <div className="as-guide-hero-icon"><BookOpen size={22} /></div>
        <div className="t-eyebrow">AgentShield learning center</div>
        <h1 className="t-h1">A clear guide to the workspace</h1>
        <p className="t-body text-sec">Follow the product journey and look up the terms used across the demo. This guide is written for product walkthroughs and will grow into SDK documentation as the SDK becomes available.</p>
        <Button variant="primary" size="md" onClick={() => onNavigate("/dashboard")}><ShieldCheck size={15} /> Explore the demo <ArrowRight size={15} /></Button>
      </header>

      <section id="product-flow" aria-labelledby="guide-flow-title">
        <div className="as-guide-section-heading"><div><div className="t-eyebrow">Product flow</div><h2 id="guide-flow-title" className="t-h2">How the pieces fit together</h2></div><span className="t-caption text-muted">A practical starting point for your walkthrough</span></div>
        <div className="as-guide-flow-grid">
          {SECTIONS.map((section, index) => <article className="as-card as-guide-flow-card" key={section.title}>
            <div className="as-guide-step">0{index + 1}</div><h3 className="t-h3">{section.title}</h3><p className="t-small text-sec">{section.copy}</p>
            <div className="as-guide-link-list">{section.links.map((link) => <button type="button" key={link.path} onClick={() => onNavigate(link.path)}>{link.label}<ArrowRight size={14} /></button>)}</div>
          </article>)}
        </div>
      </section>

      <section aria-labelledby="glossary-title">
        <div className="as-guide-section-heading"><div><div className="t-eyebrow">Reference</div><h2 id="glossary-title" className="t-h2">Glossary</h2><p className="t-small text-sec">Plain-language definitions for the terms you’ll see in AgentShield.</p></div><label className="as-glossary-search"><Search size={16} /><span className="sr-only">Search glossary</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search terms" /></label></div>
        {terms.length ? <div className="as-glossary-grid">{terms.map((item) => <article className="as-card as-glossary-card" key={item.term}><div className="t-eyebrow">{item.group}</div><h3 className="t-h3">{item.term}</h3><p className="t-small text-sec">{item.definition}</p></article>)}</div> : <div className="as-card as-glossary-empty">No terms match “{query}”. Try a broader search.</div>}
      </section>
      <div className="as-demo-note as-guide-footnote"><strong>Demo notice</strong><span>The current walkthrough is a local simulation with sample data. Account, agent, evaluation, and policy changes do not connect to a live backend.</span></div>
      </main>
      <footer className="as-docs-footer"><div className="as-container"><BrandLogo size={22} /><span className="t-caption text-muted">Product guide · SDK setup will be added when available</span></div></footer>
    </div>
  );
}
