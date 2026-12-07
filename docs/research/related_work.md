# Related work and positioning

## Evidence-centric investigation

- **DiagChain** studies attack-chain reconstruction with evidence-linked chains, ECRAG retrieval, grouping/ordering/grounding metrics, and attribution-gap analysis. EVIDENT overlaps in its concern for evidence grounding but isolates a simpler coverage/verification intervention rather than reproducing the full DiagChain scaffold.
- **ExCyTIn-Bench** evaluates SQL/MySQL incident investigation and intermediate agent paths. EVIDENT borrows the need to evaluate evidence use and task outcome jointly but cannot reproduce its full environment on this host.
- **SecRespond** evaluates capability-oriented cyber-range investigation with checkpoints. EVIDENT's generated security scenarios are mechanism tests, not substitutes for its forensic disks or capability evaluator.

## Structured generation and tool use

- JSON Schema/grammar-constrained generation improves output shape and parser reliability. It does not guarantee that references exist, support the claim, or were actually observed.
- Function-calling templates let models propose tools; execution policies, argument validation, and trace capture remain application responsibilities.
- EVIDENT therefore treats structured output as a control arm and evaluates semantic evidence accounting separately.

## Text-to-SQL evaluation

- **Spider** and **BIRD** provide large official question/SQL/database resources with their own licenses and execution semantics.
- EVIDENT's controlled SQL fixtures support deterministic unit/integration tests. Any official subset must preserve source identity, database semantics, and evaluator behavior.

## Small language models and efficiency

- Quantized sub-billion/billion-parameter models make local experimentation feasible but can have limited instruction-following and attribution reliability.
- “Efficient” must be measured as quality/cost trade-offs, not parameter count alone. Coverage and verification may add tokens, latency, and repair calls; these costs are first-class outcomes.

## Positioning

EVIDENT is a reproducible local research harness and controlled empirical study, not a claim to invent evidence citations, structured output, tool calling, or verification. Its possible contribution is a measured comparison of a specific coverage-plus-verification mechanism in small local models, with explicit negative results and resource accounting.
