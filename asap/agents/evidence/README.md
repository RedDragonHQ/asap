# Evidence / Data Collection class

Evidence agents collect scoped facts and emit `EvidenceCard` objects. They do not make final risk claims.

Representative implementation:

- `kali_external_scanner.py`

## Capability boundary

**Owns:**

- target/scope observations;
- DNS, WHOIS, HTTP, and network exposure context when allowed;
- governed ScanIntent/nmap planning as an Evidence AgentCore capability;
- governed nmap XML parsing behind explicit opt-in for authorized RFC1918 targets;
- deterministic speed tiers (`ultra_fast`, `fast`, `standard`) for demo/smoke-test and normal review workflows;
- normalized `EvidenceCard` output with provenance;
- explicit `supports` and `does_not_support` fields.

**LLM use:**

- DeepSeek analyzes target context and governed tool context to generate structured EvidenceCards.
- ScanIntent mapping may use an LLM, but its output is non-executable and must pass the deterministic nmap policy/compiler.
- Deterministic governed scanner cards survive even if the LLM fails.
- If LLM or tools fail, the agent falls back to safe fixture or deterministic scanner evidence.

**Must not do:**

- claim a vulnerability;
- infer exploitability from an observation;
- turn dry-run nmap plans into scan results;
- request, accept, or invent raw nmap flags;
- expose `kali_tools.nmap_scan()` directly to Band, the frontend, or generic agent tool lists;
- execute nmap unless `ASAP_TOOL_MODE=local` or `ASAP_TOOL_MODE=http` and `ASAP_ENABLE_NMAP_EXECUTION=1` are set for authorized RFC1918 targets;
- execute forbidden or unapproved scans;
- promote evidence into findings.

Key invariant:

> Observation is not a finding.

Each evidence card must state what it supports and what it does not support.
