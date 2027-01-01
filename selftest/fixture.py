"""A miniature estate that all six checks pass against.

WHY A SYNTHETIC ESTATE AND NOT THE REAL ONE

The real estate is drifted today, so it cannot be the baseline: a self-test
whose starting point is red proves nothing when a mutation keeps it red. And
the checks' subjects live in sixteen other repositories, which this repository
reads and must never write. There is nowhere to mutate except a copy.

So the baseline is here: one file per anchor each check reads, in the same
shapes the real repositories use, wired so that every comparison agrees.
`selftest.py` materialises this into real git repositories in a temporary
directory, proves all six checks pass, then breaks ONE thing at a time and
requires exactly the matching finding to fire.

WHAT THIS PROVES, AND WHAT IT DOES NOT

It proves each check can see a break, can pass a clean estate, and fails
loudly rather than quietly when a subject vanishes or an anchor stops
matching. Said plainly, because the distinction matters: it does NOT prove the
shapes below still resemble the real repositories. A real anchor that changes
shape is caught by the checks going red against the real estate, which is what
the nightly run is for, and never by this file.

The files are deliberately small. Every line here exists because some check
reads it; there is nothing decorative.
"""

from __future__ import annotations

import json

# ---------------------------------------------------------------- schemas

EVENT_V01 = """{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://taipanbox.dev/agent-passport/v0.1/agent-event.schema.json",
  "type": "object",
  "required": ["schema", "ts", "source", "type", "agent_id"],
  "properties": {
    "schema": { "const": "taipanbox.dev/agent-event/v0.1" },
    "ts": { "type": "string" },
    "source": { "type": "string" },
    "type": { "type": "string" },
    "agent_id": { "type": "string", "pattern": "^agent://" },
    "severity": { "type": "string" },
    "on_behalf_of": { "type": "array", "items": { "type": "string" }, "maxItems": 32 },
    "data": { "type": "object" }
  }
}
"""

EVENT_V02 = """{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://taipanbox.dev/agent-passport/v0.2/agent-event.schema.json",
  "type": "object",
  "required": ["schema", "ts", "source", "type", "agent_id"],
  "properties": {
    "schema": { "const": "taipanbox.dev/agent-event/v0.2" },
    "agent_id": { "type": "string", "pattern": "^agent://[a-z0-9.-]+/[a-z0-9._/-]+$", "maxLength": 255 },
    "on_behalf_of": { "type": "array", "items": { "type": "string" }, "maxItems": 32 },
    "prev_hash": { "type": "string", "pattern": "^sha256:[0-9a-f]{64}$" },
    "delegation_proof": { "type": "object", "required": ["jti", "jkt", "iss", "exp"] }
  }
}
"""

EVENT_V03 = EVENT_V02.replace(
    "agent-passport/v0.2/agent-event.schema.json",
    "agent-passport/v0.3/agent-event.schema.json",
)

# The contract at 1.0 (agent-passport SPEC 6.4.1, 2026-09-12): v0.2's shape
# with the version string changed and one widening, `agent_id` may carry a
# `claimed:` subject.
EVENT_V10 = EVENT_V02.replace(
    "agent-passport/v0.2/agent-event.schema.json",
    "agent-passport/v1.0/agent-event.schema.json",
).replace(
    '"const": "taipanbox.dev/agent-event/v0.2"',
    '"const": "taipanbox.dev/agent-event/v1.0"',
).replace(
    '"pattern": "^agent://[a-z0-9.-]+/[a-z0-9._/-]+$", "maxLength": 255',
    '"pattern": "^(claimed:)?agent://[a-z0-9.-]+/[a-z0-9._/-]+$", "maxLength": 263',
)


# The RFC 8693 -> on_behalf_of mapping vector, as each language's own suite
# holds it. Two forms on purpose: Go asserts a comma-joined string and Rust a
# slice, which is what C10 has to read without asking either to change.
DELEGATION_CHAIN_TEST_GO = """package delegation

import (
	"strings"
	"testing"
)

func TestTheEstateChainCarriesTheSubjectAndTheRfcsActDoesNot(t *testing.T) {
	act, _ := BuildAct([]string{"agent://acme/triage", "agent://acme/runbook"})
	chain, err := Chain("user://acme/alice", act)
	if err != nil {
		t.Fatal(err)
	}
	want := "user://acme/alice,agent://acme/triage,agent://acme/runbook"
	if strings.Join(chain, ",") != want {
		t.Fatalf("%v", chain)
	}
}
"""

# The record side of the cap: one number, in entries, and no `act` anywhere,
# which is why it is right for this file to state only one.
CHAIN_GO = """package chain

// MaxDepth is the maximum number of entries a delegation chain may hold, per
// agent-passport SPEC section 5.1.
const MaxDepth = 32

func Validate(chain []string) error {
\tif len(chain) > MaxDepth {
\t\treturn ErrTooDeep
\t}
\treturn nil
}
"""

# The producer side. It maps `act` into the chain, so it bounds two quantities
# and states both, the second derived from the first.
DELEGATION_CHAIN_GO = """package delegation

// MaxDepth is the longest chain this service will build or accept, counted in
// `on_behalf_of` ENTRIES, which is the unit SPEC 5.1 bounds.
const MaxDepth = 32

// MaxActorsWithSubject is the same cap in RFC 8693 actors.
const MaxActorsWithSubject = MaxDepth - 1

// Act is the RFC 8693 section 4.1 actor claim, nested.
type Act struct {
\tSub string `json:"sub"`
\tAct *Act   `json:"act,omitempty"`
}

func Chain(sub string, act *Act) ([]string, error) {
\tactors, err := ReadAct(act)
\tif err != nil {
\t\treturn nil, err
\t}
\tif sub == "" {
\t\treturn actors, nil
\t}
\tif len(actors) > MaxActorsWithSubject {
\t\treturn nil, ErrTooDeep
\t}
\treturn append([]string{sub}, actors...), nil
}
"""

DELEGATION_RS = """//! Verifying a vouchryx delegation token, offline.

#[cfg(test)]
mod tests {
    #[test]
    fn the_door_answers_the_cross_language_table() {
        let raw = include_str!("../testdata/chain-verdict-vectors.json");
        assert!(!raw.is_empty());
    }
}

/// The chain cap agent-passport SPEC 5.1 sets, in the unit SPEC 5.1 uses.
pub const MAX_CHAIN_ENTRIES: usize = 32;

/// The same cap counted in RFC 8693 actors.
const MAX_ACTORS_WITH_SUBJECT: usize = MAX_CHAIN_ENTRIES - 1;

/// RFC 8693 section 4.1's nested actor claim.
struct Act {
    sub: String,
    act: Option<Box<Act>>,
}


#[cfg(test)]
mod tests {
    #[test]
    fn a_delegation_verifies_and_the_chain_keeps_its_root() {
        assert_eq!(
            v.chain,
            vec![
                "user://acme/alice",
                "agent://acme/triage",
                "agent://acme/runbook"
            ],
        );
    }
}
"""

PASSPORT = """{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://taipanbox.dev/agent-passport/v0.1/agent-passport.schema.json",
  "type": "object",
  "required": ["id", "owner"],
  "properties": {
    "id": { "type": "string", "pattern": "^agent://" },
    "owner": { "type": "string" },
    "filesystem": { "type": "array" },
    "models": { "type": "array" }
  }
}
"""

# The Passport at 1.0: v0.1 with the top level closed, the one narrowing SPEC
# 6.4.1 names.
PASSPORT_V10 = PASSPORT.replace(
    "agent-passport/v0.1/agent-passport.schema.json",
    "agent-passport/v1.0/agent-passport.schema.json",
).replace(
    '  "type": "object",\n',
    '  "type": "object",\n  "additionalProperties": false,\n',
    1,
)

SPEC = """# The agent passport specification

## 5 Delegation chain

Entries are `agent://` or `user://` URIs. The last entry is the immediate
principal; the first is the root, usually a human.

### 5.3 The RFC 8693 mapping, which is not a reversal

So the mapping is `on_behalf_of = [sub] + reverse(act)`: a list and a
list-plus-its-head, not a reversal.

### 5.1 Cycle safety (normative)

The `on_behalf_of` chain MUST be acyclic. A service appends exactly one
entry (its own principal) to the chain it forwards. Maximum chain
depth is 32 entries.

## 6 The event envelope

### 6.1 Fields

`source` and `type` are open strings.

### 6.2 Initial event-type registry

| `source` | `type` values |
|---|---|
| `tokenfuse` | `budget_exhausted` . `run_killed` . `listed_ahead` |
| `engram` | `memory_written` . `memory_forgotten` |
| `idryx` | `identity_finding` |
| `qryx` | `crypto_finding` |
| `wardryx` | `policy_allow` . `policy_deny` |
| `verdryx` | `eval_run` |
| `mockryx` | `sim_run` |
| `console` | `console_command` |
| `heraldyx` | `alert_sent` |
| `vouchryx` | `delegation_issued` (info) · `delegation_denied` (high) · `delegation_revoked` (high) |
| `scopyx` | `web_fetch` . `web_blocked` |
| `typryx` | `typed_answer` |
| `agent-conform` | `chain_broken` . `chain_unchained` . `chain_restarted` |
| `keyryx` | `witness_stream_rewritten` . `witness_stream_truncated` . `witness_chain_restarted` . `witness_checkpoint_invalid` . `witness_checkpoint_unsigned` . `witness_root_missing` . `witness_root_equivocated` . `key_rotated` . `key_revoked` |
| `costcrew` | `anomaly_triaged` |

A row here is a CLAIM that the source writes those types into this envelope
today.

### 6.3 What this buys
"""

# ------------------------------------------------------------ chain vectors

VEC1_CANON = '{"agent_id":"agent://acme.example/a","source":"wardryx","type":"policy_deny"}'
VEC1_HASH = "sha256:" + "1" * 64
VEC2_CANON = '{"agent_id":"agent://acme.example/a","note":"обмеження","source":"tokenfuse"}'
VEC2_HASH = "sha256:" + "2" * 64

#: Every hash the fixture's canonical vectors pin. C6 probes with all of them,
#: so a mutation meaning "no copy quotes the canonical any more" has to blank
#: every one: leaving a single hash in place leaves the copy findable.
ALL_VECTOR_HASHES = [VEC1_HASH, VEC2_HASH]

CHAIN_VECTORS = (
    '{\n'
    '  "comment": "Cross-language pinned vectors.",\n'
    '  "vectors": [\n'
    '    { "event": {}, "canonical": %s, "hash": "%s" },\n'
    '    { "event": {}, "canonical": %s, "hash": "%s" }\n'
    '  ]\n'
    '}\n'
) % (
    __import__("json").dumps(VEC1_CANON),
    VEC1_HASH,
    __import__("json").dumps(VEC2_CANON),
    VEC2_HASH,
)

CHAIN_TEST_GO = """package event

// The cross-language pinned vectors (testdata/chain-vectors.json).
const (
\tvecC1 = `%s`
\tvecH1 = "%s"
\tvecC2 = `%s`
\tvecH2 = "%s"
)
""" % (VEC1_CANON, VEC1_HASH, VEC2_CANON, VEC2_HASH)

CHAIN_TEST_PY = '''"""Pinned vectors, retyped from agent-stack-go."""

_VEC_CANONICAL_1 = (
    %r
)
_VEC_HASH_1 = "%s"

_VEC_CANONICAL_2 = (
    %r
)
_VEC_HASH_2 = "%s"
''' % (VEC1_CANON, VEC1_HASH, VEC2_CANON, VEC2_HASH)


# ---------------------------------------------------------------- tokenfuse

BREAKER_RS = """//! The Breaker.

pub enum BreakerReason {
    BudgetExceeded,
    DlpBlocked,
}

impl BreakerReason {
    pub fn as_wire_str(self) -> &'static str {
        match self {
            BreakerReason::BudgetExceeded => "budget_exceeded",
            BreakerReason::DlpBlocked => "dlp_blocked",
        }
    }

    pub fn http_status(self) -> u16 {
        match self {
            BreakerReason::DlpBlocked => 403,
            BreakerReason::BudgetExceeded => 402,
        }
    }
}
"""

OUTCOMES_RS = """//! Per-outcome unit economics.

use crate::breaker::BreakerReason;

const BLOCKED_DECISIONS: [BreakerReason; 2] = [
    BreakerReason::BudgetExceeded,
    BreakerReason::DlpBlocked,
];

pub fn is_blocked_decision(decision: &str) -> bool {
    BLOCKED_DECISIONS.iter().any(|r| r.as_wire_str() == decision)
}
"""

PRICEBOOK_RS = """//! Default price book shipped with the gateway binary.

use tokenfuse_core::{ModelPrice, PriceBook};

pub fn default_price_book() -> PriceBook {
    PriceBook::new()
        .with("claude-haiku", ModelPrice::per_mtok_usd(0.80, 4.0, 0.08, 1.0))
        .with("gpt-4o", ModelPrice::per_mtok_usd(2.50, 10.00, 1.25, 2.50))
        .with_fallback(ModelPrice::per_mtok_usd(15.0, 75.0, 1.5, 18.75))
}
"""

SINK_RS = """//! The trace Parquet sink.

impl ParquetSink {
    fn schema() -> Arc<Schema> {
        Arc::new(Schema::new(vec![
            Field::new("run_id", DataType::Utf8, false),
            Field::new("decision", DataType::Utf8, false),
            Field::new("cost_microusd", DataType::Int64, false),
            Field::new("step", DataType::UInt32, false),
            Field::new("outcome", DataType::Utf8, false),
        ]))
    }

    pub fn read_schema() -> Arc<Schema> {
        Arc::new(Schema::new(vec![
            Field::new("run_id", DataType::Utf8, false),
            Field::new("decision", DataType::Utf8, false),
            Field::new("cost_microusd", DataType::Int64, false),
            Field::new("step", DataType::UInt32, false),
            Field::new("outcome", DataType::Utf8, true),
        ]))
    }
}
"""

AGENT_EVENT_RS = """//! The agent-event exporter.
//!
//! The record carries SPEC 5.2's proof, not a boolean. `chain_proven: true`
//! says "trust me, something checked"; four values say which token, bound to
//! which key, from which issuer, until when.
//!
//! This paragraph is in the fixture on purpose, and this file calls no
//! verifier. C11 reported it as a file asserting a proved chain with nothing
//! behind it, against the real estate on 2026-08-27, because it matched text
//! rather than code. A comment that ARGUES about the pattern is not the
//! pattern, and the baseline passing is what says so.

pub const AGENT_ID_MAX_LENGTH: usize = 255;

pub fn is_canonical_agent_id(agent_id: &str) -> bool {
    static PATTERN: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let re = PATTERN.get_or_init(|| {
        regex::Regex::new(r"^agent://[a-z0-9.-]+/[a-z0-9._/-]+$")
            .expect("the agent_id pattern is a literal and compiles")
    });
    agent_id.len() <= AGENT_ID_MAX_LENGTH && re.is_match(agent_id)
}

pub enum EventType {
    BudgetExhausted,
    RunKilled,
}

impl EventType {
    pub fn as_wire_str(self) -> &'static str {
        match self {
            EventType::BudgetExhausted => "budget_exhausted",
            EventType::RunKilled => "run_killed",
        }
    }
}

impl Exporter {
    pub fn emit(&self, kind: EventType) -> EmitOutcome {
        EmitOutcome::Written
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn cross_language_chain_vectors_pin() {
        let cases = [
            (
                serde_json::json!({}),
                r#"%s"#,
                "%s",
            ),
            (
                serde_json::json!({}),
                r#"%s"#,
                "%s",
            ),
        ];
    }
}
""" % (VEC1_CANON, VEC1_HASH, VEC2_CANON, VEC2_HASH)

CONSTANTS_JSON = """{
  "schema": "taipanbox.dev/tokenfuse-constants/v1",
  "schema_version": 1,
  "source_repo": "TAIPANBOX/tokenfuse",
  "blocked_decisions": ["budget_exceeded", "dlp_blocked"],
  "breaker_reasons": [
    { "wire": "budget_exceeded", "http_status": 402, "blocked_decision": true },
    { "wire": "dlp_blocked", "http_status": 403, "blocked_decision": true }
  ],
  "price_book": {
    "units": "microusd_per_mtok",
    "fallback": {
      "input_per_mtok_microusd": 15000000,
      "output_per_mtok_microusd": 75000000,
      "cache_read_per_mtok_microusd": 1500000,
      "cache_write_per_mtok_microusd": 18750000
    },
    "models": [
      {
        "model": "claude-haiku",
        "input_per_mtok_microusd": 800000,
        "output_per_mtok_microusd": 4000000,
        "cache_read_per_mtok_microusd": 80000,
        "cache_write_per_mtok_microusd": 1000000
      },
      {
        "model": "gpt-4o",
        "input_per_mtok_microusd": 2500000,
        "output_per_mtok_microusd": 10000000,
        "cache_read_per_mtok_microusd": 1250000,
        "cache_write_per_mtok_microusd": 2500000
      },
      { "model": "claude-sonnet-5-5", "input_per_mtok_microusd": 2000000, "output_per_mtok_microusd": 10000000, "cache_read_per_mtok_microusd": 100000, "cache_write_per_mtok_microusd": 2500000, "cache_write_1h_per_mtok_microusd": 4000000 },
      { "model": "us.anthropic.claude-sonnet-5-5", "input_per_mtok_microusd": 2200000, "output_per_mtok_microusd": 11000000, "cache_read_per_mtok_microusd": 110000, "cache_write_per_mtok_microusd": 2750000, "cache_write_1h_per_mtok_microusd": 4400000 },
      { "model": "anthropic.claude-sonnet-5-5", "input_per_mtok_microusd": 2200000, "output_per_mtok_microusd": 11000000, "cache_read_per_mtok_microusd": 110000, "cache_write_per_mtok_microusd": 2750000, "cache_write_1h_per_mtok_microusd": 4400000 },
      { "model": "claude-haiku-5-5", "input_per_mtok_microusd": 100000, "output_per_mtok_microusd": 500000, "cache_read_per_mtok_microusd": 10000, "cache_write_per_mtok_microusd": 125000, "cache_write_1h_per_mtok_microusd": 200000 },
      { "model": "gpt-6-sol", "input_per_mtok_microusd": 2000000, "output_per_mtok_microusd": 10000000, "cache_read_per_mtok_microusd": 200000, "cache_write_per_mtok_microusd": 2500000 },
      { "model": "google/gemini-3.8-flash", "input_per_mtok_microusd": 825000, "output_per_mtok_microusd": 4125000, "cache_read_per_mtok_microusd": 82500, "cache_write_per_mtok_microusd": 825000 },
      { "model": "google/gemini-3.7-flash", "input_per_mtok_microusd": 1650000, "output_per_mtok_microusd": 8250000, "cache_read_per_mtok_microusd": 165000, "cache_write_per_mtok_microusd": 1650000 },
      { "model": "gemini-2.5-pro", "input_per_mtok_microusd": 1650000, "output_per_mtok_microusd": 8250000, "cache_read_per_mtok_microusd": 165000, "cache_write_per_mtok_microusd": 1650000 }
    ],
    "long_context": [
      { "model": "claude-haiku-5-5", "above_prompt_tokens": 100000, "input_per_mtok_microusd": 500000, "output_per_mtok_microusd": 2500000, "cache_read_per_mtok_microusd": 50000, "cache_write_per_mtok_microusd": 625000, "cache_write_1h_per_mtok_microusd": 1000000 },
      { "model": "gpt-6-sol", "above_prompt_tokens": 272000, "input_per_mtok_microusd": 20000000, "output_per_mtok_microusd": 15000000, "cache_read_per_mtok_microusd": 2000000, "cache_write_per_mtok_microusd": 25000000 }
    ]
  },
  "trace_parquet": {
    "read_schema": [
      { "name": "run_id", "type": "Utf8", "nullable": false },
      { "name": "decision", "type": "Utf8", "nullable": false },
      { "name": "cost_microusd", "type": "Int64", "nullable": false },
      { "name": "step", "type": "UInt32", "nullable": false },
      { "name": "outcome", "type": "Utf8", "nullable": true }
    ],
    "write_schema": []
  }
}
"""

# The tool-call argument cap, both sides (C3's fourth mirror). The comment lines
# next to each constant quote the OLD value on purpose: a check that reads
# comments would read 16 KiB here, and the baseline must stay green with it.
def _with_schedule(constants: str) -> str:
    """tokenfuse publishes one `price_book.schedule` row per model, and C23
    refuses a book with a model that has none. Written one row a line, so a
    mutation can edit one row's text."""
    models = json.loads(constants)["price_book"]["models"]
    rows = ",\n".join(
        '      {"model": %s, "status": "not_announced", "via": null, "price_ends": null, "steps": []}'
        % json.dumps(m["model"])
        for m in models
    )
    return constants.replace('"price_book": {\n', '"price_book": {\n    "schedule": [\n' + rows + '\n    ],\n', 1)


CONSTANTS_JSON = _with_schedule(CONSTANTS_JSON)

WARDRYX_RS = """//! The wardryx client: tool calls are sent to the policy plane.

/// Tool-call arguments sent to wardryx. Earlier builds used `16 * 1024` here
/// (16 KiB), and the policy plane's own bound is 12 KiB, so the two are held equal.
pub const TOOL_CALL_ARGUMENTS_CAP_BYTES: usize = 12 * 1024;

pub fn sends_arguments(len: usize) -> bool {
    len <= TOOL_CALL_ARGUMENTS_CAP_BYTES
}
"""

SIGNAL_GO = """package pdp

// Caps on what a caller may hand the decision path.
const (
	// MaxSignals is how many signals one request may carry.
	MaxSignals = 16
	// MaxToolArgumentsBytes bounds a tool call's raw JSON arguments. Earlier
	// builds said 16 << 10 here; this is the bound that is enforced.
	MaxToolArgumentsBytes = 12 << 10
)
"""

# ------------------------------------------------------------------ verdryx

COSTPER_PY = '''"""Cost per outcome."""

_PARQUET_OUTCOME_COLUMN = "outcome"
_PARQUET_COST_COLUMN = "cost_microusd"
_PARQUET_RUN_ID_COLUMN = "run_id"
_PARQUET_STEP_COLUMN = "step"
_PARQUET_DECISION_COLUMN = "decision"

#: The Breaker block-decision wire strings, mirroring tokenfuse.
_BLOCKED_DECISIONS = frozenset(
    {
        "budget_exceeded",
        "dlp_blocked",
    }
)


def _is_blocked_decision(decision: str) -> bool:
    return decision in _BLOCKED_DECISIONS
'''

PRICING_PY = '''"""Token to USD pricing, mirroring TokenFuse's default price book."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPrice:
    input_per_mtok_usd: float
    output_per_mtok_usd: float
    cache_read_per_mtok_usd: float = 0.0
    cache_write_per_mtok_usd: float = 0.0


class PriceStep:
    pass


class PriceBook:
    def with_schedule(self, model, steps):
        return self

    def with_reroute(self, model, on, served_by):
        return self

    def with_price(self, model, price):
        return self

    def with_fallback(self, price):
        return self

    @classmethod
    def default(cls):
        book = (
            cls()
            .with_price("claude-haiku", ModelPrice(0.80, 4.0, 0.08, 1.0))
            .with_price("gpt-4o", ModelPrice(2.50, 10.00, 1.25, 2.50))
            .with_price("claude-sonnet-5-5", ModelPrice(2.00, 10.00, 0.10, 2.50))
            .with_price("us.anthropic.claude-sonnet-5-5", ModelPrice(2.20, 11.00, 0.11, 2.75))
            .with_price("anthropic.claude-sonnet-5-5", ModelPrice(2.20, 11.00, 0.11, 2.75))
            .with_price("claude-haiku-5-5", ModelPrice(0.10, 0.50, 0.01, 0.125))
            .with_price("gpt-6-sol", ModelPrice(2.00, 10.00, 0.20, 2.50))
            .with_price("google/gemini-3.8-flash", ModelPrice(0.825, 4.125, 0.0825, 0.825))
            .with_price("google/gemini-3.7-flash", ModelPrice(1.65, 8.25, 0.165, 1.65))
            .with_price("gemini-2.5-pro", ModelPrice(1.65, 8.25, 0.165, 1.65))
            .with_fallback(ModelPrice(15.0, 75.0, 1.5, 18.75))
        )
        flash_standard = ModelPrice(1.65, 8.25, 0.165, 1.65)
        for vertex_flash in ("google/gemini-3.8-flash",):
            book.with_schedule(vertex_flash, [PriceStep(date(2027, 1, 1), flash_standard)])
        return book
'''

PASSPORT_GO = """package passport

import "regexp"

const maxURIBytes = 255

var (
	agentURIPattern = regexp.MustCompile(`^agent://[a-z0-9.-]+/[a-z0-9._/-]+$`)
)
"""

VERDRYX_EVENTS_PY = '''"""The verdryx event log."""

import re

SCHEMA = "taipanbox.dev/agent-event/v0.2"
SOURCE = "verdryx"

AGENT_ID_PATTERN = re.compile(r"^agent://[a-z0-9.-]+/[a-z0-9._/-]+$")
AGENT_ID_MAX_LENGTH = 255

EVENT_SEVERITY: dict[str, str] = {
    "eval_run": "info",
}


class EventLog:
    def emit(self, event_type, agent_id, data):
        return None
'''

VERDRYX_CLI_PY = '''"""verdryx command line."""

from .events import EventLog


def run(log: EventLog, agent_id):
    log.emit("eval_run", agent_id, {})
'''

# ------------------------------------------------------------------- engram

ENGRAM_EVENTS_PY = '''"""The engram event log."""

import re

AGENT_ID_PATTERN = re.compile(r"^agent://[a-z0-9.-]+/[a-z0-9._/-]+$")
AGENT_ID_MAX_LENGTH = 255

SCHEMA = "taipanbox.dev/agent-event/v0.1"
SOURCE = "engram"

EVENT_SEVERITY: dict[str, str] = {
    "memory_written": "info",
    "memory_forgotten": "info",
}


class EventLog:
    def emit(self, event_type, agent_id, data):
        return None
'''

ENGRAM_CORE_PY = '''"""engram core."""


class Engram:
    def remember(self, episode_id):
        self._events.emit("memory_written", self._agent_id, {"memory_id": episode_id})

    def forget(self, episode_id):
        self._events.emit("memory_forgotten", self._agent_id, {"memory_id": episode_id})
'''

ENGRAM_REFLECTION_PY = '''"""engram reflection."""


def reflect(events, agent_id):
    return None
'''

# A second module of the engram package that emits a registered type. The
# baseline needs C4 to read it, and to find nothing it does not expect.
ENGRAM_EXTRA_PY = '''"""engram: a second module of the package."""


class Extra:
    def note(self, agent_id):
        self._events.emit("memory_written", agent_id, {})
'''

# ---------------------------------------------------------------- Go planes


SCOPYX_RECORD_GO = """package record

// The egress plane names its types and passes the VARIABLE at the emit site,
// which is what C4's Go parser could not resolve until G4.4. Kept in that shape
// on purpose: a fixture that wrote the literal at the call would exercise the
// easy path and prove nothing about the one that was broken.
const (
	Source = "scopyx"

	TypeFetch   = "web_fetch"
	TypeBlocked = "web_blocked"
)

func (j *Journal) Fetch(agentID string) Outcome {
	return j.emit(TypeFetch, agentID)
}

func (j *Journal) Blocked(agentID string) Outcome {
	return j.emit(TypeBlocked, agentID)
}

func (j *Journal) emit(kind, agentID string) Outcome {
	e := event.Event{Source: Source, Type: kind, AgentID: agentID}
	return j.w.Write(e)
}

func Open(path string) (*Journal, error) {
	w, err := event.NewChainedWriter(path)
	return &Journal{w: w}, err
}
"""

# C4 reads this: the on-box verifier lives inside the shared module, names its
# source and types in one const block, and writes `Type: f.typ`, a variable. The
# header comment names both types on purpose: C4 reads code, not comments.
AGENT_CONFORM_WATCHDIR_GO = """package main

// agent-conform watch-dir (fixture). It raises chain_broken, chain_unchained and chain_restarted.

const (
	// The registry name of this producer.
	watchSource     = "agent-conform"
	watchOutputName = watchSource + ".ndjson"

	typeChainBroken    = "chain_broken"
	typeChainUnchained = "chain_unchained"
	typeChainRestarted = "chain_restarted"
)

var openAlertWriter = func(path string) (alertWriter, error) { return event.NewChainedWriter(path) }

func alertFor(f finding) event.Event {
	e := event.Event{
		Source: watchSource,
		Type:   f.typ,
	}
	switch f.typ {
	case typeChainBroken:
		e.Severity = event.SeverityHigh
	case typeChainUnchained:
		e.Severity = event.SeverityLow
	case typeChainRestarted:
		e.Severity = event.SeverityMedium
	}
	return e
}
"""

# C20 reads this: agent-stack-go publishes an image that no repository NAME
# prefixes, so only the registry's `images` declaration owns it. The tag
# placeholder is a template and the prose mention is the shape the real README
# had; both must be read as the same image.
KEYRYX_WITNESS_GO = """package witness

// The witness writes one finding per call to t.find (fixture).

const (
	Source = "keyryx"

	StreamRewritten   = "witness_stream_rewritten"
	StreamTruncated   = "witness_stream_truncated"
	ChainRestarted    = "witness_chain_restarted"
	CheckpointInvalid = "witness_checkpoint_invalid"
	CheckpointUnsign  = "witness_checkpoint_unsigned"
	RootMissing       = "witness_root_missing"
	RootEquivocated   = "witness_root_equivocated"
)

func (t *tick) observe() {
	t.find(StreamRewritten, false, nil)
	t.find(StreamTruncated, false, nil)
	t.find(ChainRestarted, false, nil)
	t.find(CheckpointInvalid, false, nil)
	t.find(CheckpointUnsign, false, nil)
	t.find(RootMissing, false, nil)
	t.find(RootEquivocated, false, nil)
	w, _ := announce.OpenOwn("keyryx.ndjson")
	_ = w
}
"""

KEYRYX_BUS_GO = """package announce

// The one place keyryx opens its stream, for the witness and custody (fixture).
func OpenOwn(path string) (*event.ChainedWriter, error) {
	return event.NewChainedWriter(path)
}
"""

KEYRYX_ANNOUNCE_GO = """package announce

// Custody's announcements of a key change (fixture).

const (
	KeyRotated = "key_rotated"
	KeyRevoked = "key_revoked"
)

func Rotated(name, kid, previous, alg string) Announcement {
	return Announcement{Type: KeyRotated, Data: map[string]string{"name": name}}
}

func Revoked(name, kid, alg string) Announcement {
	return Announcement{Type: KeyRevoked, Data: map[string]string{"name": name}}
}
"""

KEYRYX_API_GO = """package api

func (s *Server) rotate() {
	_ = announce.Rotated("k", "b", "a", "ES256")
}

func (s *Server) revoke() {
	_ = announce.Revoked("k", "a", "ES256")
}
"""

AGENT_STACK_GO_README = """# agent-stack-go (fixture)

The image is ghcr.io/taipanbox/agent-conform:<tag>, static and non-root.

Verify: cosign verify ghcr.io/taipanbox/agent-conform:<tag>
"""

# A second file of the record package that answers through the same helper, with
# its constant declared in record.go. Baseline only.
TYPRYX_SECOND_GO = """package record

func (j *Journal) AnswerAgain(agentID string) Outcome {
	return j.emit(TypeAnswer, agentID)
}
"""

TYPRYX_RECORD_GO = """package record

// The typed-answer service, added 2026-09-25. Same shape as the egress plane
// above: the types are constants and the emit site passes the variable.
const (
	Source = "typryx"

	TypeAnswer = "typed_answer"
)

func (j *Journal) Answer(agentID string) Outcome {
	return j.emit(TypeAnswer, agentID)
}

func (j *Journal) emit(kind, agentID string) Outcome {
	e := event.Event{Source: Source, Type: kind, AgentID: agentID}
	return j.w.Write(e)
}

func Open(path string) (*Journal, error) {
	w, err := event.NewChainedWriter(path)
	return &Journal{w: w}, err
}
"""

QRYX_EXPORTER_GO = """package exporter

import "github.com/TAIPANBOX/agent-stack-go/event"

const (
\tTypeCryptoFinding = "crypto_finding"
)

func New(path string) (*Exporter, error) {
\tw, err := event.NewChainedWriter(path)
\tif err != nil {
\t\treturn nil, err
\t}
\treturn &Exporter{w: w}, nil
}

func (e *Exporter) EmitFindings(f Finding) error {
\treturn e.w.Write(event.Event{
\t\tSource: "qryx",
\t\tType:   TypeCryptoFinding,
\t})
}
"""

WARDRYX_MAIN_GO = """package main

import "github.com/TAIPANBOX/agent-stack-go/event"

func main() {
\tew, err := event.NewChainedWriter(*eventsPath)
\t_ = ew
\t_ = err
}
"""

WARDRYX_API_GO = """package api

const (
\tevPolicyAllow = "policy_allow"
\tevPolicyDeny  = "policy_deny"
)

func (s *Server) decide() {
\tif !s.recordDecision(evPolicyAllow, "info", "", "", nil, nil) {
\t\treturn
\t}
\ts.emit(evPolicyDeny, "high", "", "", nil, nil)
}

func (s *Server) recordDecision(evType, severity, agentID, runID string, onBehalfOf []string, data map[string]any) bool {
\treturn true
}
"""

# A second file of the same package that emits, as wardryx's agent-token check
# does: its event constant is declared beside the emit, and the second emit
# names policy_deny, which api.go declares. The baseline therefore needs C4 to
# read this file AND to resolve a constant across files of the package.
WARDRYX_AGENT_TOKEN_GO = """package api

const evAgentRefused = "policy_deny"

func (s *Server) refuseAgent() {
\ts.emit(evAgentRefused, "high", "", "", nil, nil)
\ts.emit(evPolicyDeny, "high", "", "", nil, nil)
}
"""

# A test that emits a type the registry does not carry. C4 must not read a
# _test.go file, so the baseline stays green with it present.
WARDRYX_EMIT_TEST_GO = """package api

func fixtureTestEmit(s *Server) {
\ts.emit("test_only_type", "info", "", "", nil, nil)
}
"""

MOCKRYX_EVENTS_GO = """package events

import "github.com/TAIPANBOX/agent-stack-go/event"

const Source = "mockryx"

func New(path string) (*Emitter, error) {
\tw, err := event.NewChainedWriter(path)
\treturn &Emitter{w: w}, err
}

func (e *Emitter) SimRun(runID string) error {
\treturn e.write(event.Event{
\t\tType: "sim_run",
\t})
}
"""

HERALDYX_RECORD_GO = """package record

import "github.com/TAIPANBOX/agent-stack-go/event"

const Source = "heraldyx"

const TypeAlertSent = "alert_sent"

func NewJournal(path string) (*Journal, error) {
\tw, err := event.NewChainedWriter(path)
\treturn &Journal{w: w}, err
}

func (j *Journal) Write() error {
\treturn j.w.Write(event.Event{
\t\tSource: Source,
\t\tType:   TypeAlertSent,
\t})
}
"""

# A second file of the events package that writes the registered finding type,
# with its constant declared in events.go: cross-file resolution is in the baseline.
IDRYX_SECOND_GO = """package events

import "github.com/TAIPANBOX/agent-stack-go/event"

func (s *Sink) writeAgain(agentID string) error {
	e := event.Event{Source: Source, Type: TypeIdentityFinding, AgentID: agentID}
	return s.w.Write(e)
}
"""

IDRYX_EVENTS_GO = """package events

import "github.com/TAIPANBOX/agent-stack-go/event"

// One type for 25 detectors: the detector name travels in `data`, so adding a
// detector is not a registry change.
const (
	Source = "idryx"

	TypeIdentityFinding = "identity_finding"
)

func Open(path string) (*Sink, error) {
	w, err := event.NewChainedWriter(path)
	return &Sink{w: w}, err
}

func (s *Sink) write(detector, agentID string) error {
	e := event.Event{
		Source:  Source,
		Type:    TypeIdentityFinding,
		AgentID: agentID,
		Data:    map[string]any{"detector": detector},
	}
	return s.w.Write(e)
}
"""

IDRYX_INGEST_GO = """package tokenfuse

import "github.com/TAIPANBOX/agent-stack-go/event"

// idryx READS the envelope and never writes it: no NewWriter, no
// NewChainedWriter anywhere in this module.
func Load(path string) ([]event.Event, error) {
\treturn event.ReadFile(path)
}
"""

# ------------------------------------------------------------------ genaryx

# A second file of the crate that writes the registered console line, the way a
# second emitting file would. Baseline only: C4 reads it and finds nothing new.
GENARYX_SECOND_RS = """//! A second file of the crate that writes the registered console line.

pub fn build_again() -> Value {
    let mut obj = Map::new();
    obj.insert("source".to_string(), Value::String("console".to_string()));
    obj.insert("type".to_string(), Value::String("console_command".to_string()));
    Value::Object(obj)
}
"""

GENARYX_COMMAND_RS = """//! The console command record.

pub fn build_line(rec: &Record) -> Value {
    let mut obj = Map::new();
    obj.insert("source".to_string(), Value::String("console".to_string()));
    obj.insert("type".to_string(), Value::String("console_command".to_string()));
    Value::Object(obj)
}
"""

# ------------------------------------------------------------------- taipan

TAIPAN_DEMO_RS = """//! `taipan demo`: append synthetic agent-event envelopes.

const SAMPLE_EVENTS: &[(&str, &str, &str)] = &[
    ("tokenfuse", "budget_exhausted", "critical"),
    ("wardryx", "policy_allow", "info"),
];

pub fn run(args: DemoArgs) -> Result<()> {
    Ok(())
}
"""

# -------------------------------------------------------------- deployments

STACK_UP_ROUTINES = """#!/usr/bin/env bash
# The five governance routines, plus `template-run`: a sixth name that looks
# like a routine and is not one. See its `manual_jobs` entry below.

ROUTINE_NAMES=(focus-export qryx-trend verdryx-drift idryx-detect mockryx-drill template-run)
DEFAULT_ROUTINES=(focus-export qryx-trend verdryx-drift idryx-detect)
"""

STACK_UP_UP = """#!/usr/bin/env bash
# stack-up: the local sandbox.

GATEWAY_PORT=4100
CLOUD_PORT=8080
DASH_PORT=3000
WARDRYX_PORT=8090
IDRYX_PORT=8081

start_gateway() {
  "$GATEWAY_BIN" &
  register gateway "$!" INT
}

start_cloud() {
  "$CLOUD_BIN" &
  register cloud "$!" TERM
}

start_dashboard() {
  python3 -m http.server "$DASH_PORT" --bind 127.0.0.1 &
  register dashboard "$!" TERM
}

start_wardryx() {
  "$WARDRYX_BIN" serve -addr "127.0.0.1:$WARDRYX_PORT" &
  register wardryx "$!" TERM
}

start_idryx() {
  "$IDRYX_BIN" serve --addr "127.0.0.1:$IDRYX_PORT" &
  register idryx "$!" TERM
}

start_heraldyx() {
  HERALDYX_MIN_SEVERITY="medium" \\
    "$HERALDYX_BIN" --from-now=false &
  register heraldyx "$!" TERM
}

# The keys this run mints, each refused when empty.
FIREWALL_MODE="enforce"
GATEWAY_CLIENT_KEYS="$(rand_hex 24)"
[ -n "$GATEWAY_CLIENT_KEYS" ] \\
  || die "could not mint the gateway's client key."
GATEWAY_DECLASSIFY_KEY="$(rand_hex 24)"
[ -n "$GATEWAY_DECLASSIFY_KEY" ] \\
  || die "could not mint the gateway's declassify key."
GATEWAY_ADMIN_KEY="$(rand_hex 24)"
[ -n "$GATEWAY_ADMIN_KEY" ] \\
  || die "could not mint the gateway's admin key."
GATEWAY_WARDRYX_KEY="$(rand_hex 24)"
[ -n "$GATEWAY_WARDRYX_KEY" ] \\
  || die "could not mint the gateway's wardryx key."

if [ -n "$WARDRYX_URL" ]; then
  TOKENFUSE_CLIENT_KEYS="$GATEWAY_CLIENT_KEYS" \\
  TOKENFUSE_IDENTITY_STRICT="enforce" \\
  TOKENFUSE_ADMIN_KEYS="$GATEWAY_ADMIN_KEY" \\
  TOKENFUSE_DECLASSIFY_KEY="$GATEWAY_DECLASSIFY_KEY" \\
  TOKENFUSE_FIREWALL="$FIREWALL_MODE" \\
  TOKENFUSE_ADDR="127.0.0.1:$GATEWAY_PORT" \\
  TOKENFUSE_WARDRYX_MODE="enforce" \\
  TOKENFUSE_WARDRYX_FAILMODE="closed" \\
  TOKENFUSE_WARDRYX_URL="$WARDRYX_URL" \\
  TOKENFUSE_WARDRYX_KEY="$GATEWAY_WARDRYX_KEY" \\
    "$GATEWAY_BIN" > "$LOGS_DIR/gateway.log" 2>&1 &
else
  TOKENFUSE_ADDR="127.0.0.1:$GATEWAY_PORT" \\
    "$GATEWAY_BIN" > "$LOGS_DIR/gateway.log" 2>&1 &
fi

BROKER_WARDRYX_ENV=()
if [ "$TYPED_RISK_SIGNAL" -eq 1 ]; then
  BROKER_WARDRYX_ENV=(
    "TOKENFUSE_WARDRYX_MODE=enforce"
    "TOKENFUSE_WARDRYX_URL=http://127.0.0.1:4330"
    "TOKENFUSE_WARDRYX_KEY=devkey"
    "TOKENFUSE_WARDRYX_FAILMODE=closed"
  )
fi
if [ "$WITH_TYPED" -eq 1 ]; then
  log "starting tokenfuse-mcp-broker on :4200 (fronting typryx on :4320)"
  TOKENFUSE_MCP_ADDR="127.0.0.1:4200" \\
  TOKENFUSE_MCP_DLP="block" \\
  env ${BROKER_WARDRYX_ENV[@]+"${BROKER_WARDRYX_ENV[@]}"} \\
    "$GATEWAY_BIN" mcp-broker > "$LOGS_DIR/tokenfuse-mcp-broker.log" 2>&1 &
  register tokenfuse-mcp-broker "$!" TERM
fi

# The health probes a launcher makes, which C15 compares against what each
# component's own repository declares. The path is the fourth argument and
# defaults to /healthz when absent.
VOUCHRYX_ADDR="127.0.0.1:4310" \\
  "$VOUCHRYX_BIN" serve &
register vouchryx "$!" TERM
wait_health vouchryx 4310 "$!" "/.well-known/jwks.json"
wait_health wardryx 8090 "$!"
# An `if` with no path: the `;` and the `then` after the pid are not a path.
if wait_health costcrew 4300 "$!"; then
  log "costcrew answered its health path"
fi
"""

STACK_SINGLE_COMPOSE = """name: agent-stack

services:
  init-volumes:
    image: busybox:1.36
    restart: "no"

  policy-db:
    image: postgres:16-alpine

  wardryx:
    image: stack/wardryx:dev
    command:
      - serve
      - -addr
      - 0.0.0.0:8090

  idryx:
    image: stack/idryx:dev
    command:
      - serve
      - --addr
      - 0.0.0.0:8081

  heraldyx:
    image: stack/heraldyx:dev
    environment:
      HERALDYX_MIN_SEVERITY: ${ALERT_MIN_SEVERITY:-high}

  tokenfuse-cloud:
    image: stack/tokenfuse:dev
    environment:
      PORT: "8080"

  tokenfuse-gateway:
    image: stack/tokenfuse:dev
    environment:
      TOKENFUSE_ADDR: 0.0.0.0:4100
      TOKENFUSE_ADMIN_KEYS: ${GATEWAY_ADMIN:?set by install.sh}
      TOKENFUSE_DECLASSIFY_KEY: ${GATEWAY_DECLASSIFY_KEY:?set by install.sh}
      TOKENFUSE_CLIENT_KEYS: ${GATEWAY_CLIENT_KEYS:?set by install.sh, which mints them when no keys file is given}
      TOKENFUSE_IDENTITY_STRICT: enforce
      TOKENFUSE_FIREWALL: ${TOKENFUSE_FIREWALL:-enforce}
      TOKENFUSE_WARDRYX_MODE: enforce
      TOKENFUSE_WARDRYX_URL: http://wardryx:8090
      TOKENFUSE_WARDRYX_KEY: ${WARDRYX_GATEWAY:?set by install.sh}
      TOKENFUSE_WARDRYX_FAILMODE: closed
    ports:
      - "${GATEWAY_BIND:-127.0.0.1}:4100:4100"

  tokenfuse-mcp-broker:
    image: stack/tokenfuse:dev
    command: ["mcp-broker"]
    environment:
      TOKENFUSE_MCP_DLP: block
      TOKENFUSE_MCP_SCAN: block
      TOKENFUSE_WARDRYX_MODE: ${TYPED_RISK_WARDRYX_MODE:-enforce}
      TOKENFUSE_WARDRYX_URL: http://wardryx:8090
      TOKENFUSE_WARDRYX_KEY: ${WARDRYX_GATEWAY:?set by install.sh}
      TOKENFUSE_WARDRYX_FAILMODE: closed
    profiles: ["typed"]

  tokenfuse-gateway-openai:
    image: stack/tokenfuse:dev
    profiles: ["openai-door"]
    environment:
      TOKENFUSE_ADDR: 0.0.0.0:4100
      TOKENFUSE_WIRE: openai
    ports:
      - "${GATEWAY_BIND:-127.0.0.1}:4110:4100"

  idryx-detect:
    image: stack/idryx:dev

  verdryx-drift:
    image: stack/genaryx-console:dev
    profiles: ["routines"]

  wg:
    image: stack/wg:dev

  caddy:
    image: stack/caddy:dev

  console:
    image: stack/genaryx-console:dev
    ports:
      - "127.0.0.1:7420:7420"

volumes:
  events:
"""

# C27: the tool hold, one function in each stack. Only the begin marker differs, and
# a comment is a non-fault, so the baseline shows both being read past.
TOOL_HOLD_BLOCK = r"""tool_hold_block() {
  printf '%s\n' \
    '# tool-hold: begin (managed by @FILE@; TOOL_HOLD, invariant @N@)' \
    '- name: tool-hold' \
    '  target: "*"'
  if tool_hold_preview_wanted; then printf '%s\n' '  require_preview: true'; fi
  printf '%s\n' \
    '  when_no_grant: hold' \
    '- name: grant-drills' \
    '  target: agent://mockryx.local/*' \
    '  grant_tool: ["*"]' \
    '- name: grant-install-check' \
    '  target: agent://local.invalid/install-check' \
    '  grant_tool: [ask]' \
    '  require_identity_source: [client-key]' \
    '  deny_if_chain_unproven: true'
  # @COMMENT@
  if tool_hold_web_wanted; then
    printf '%s\n' \
      '- name: grant-operator-web' \
      "  target: agent://$(tool_hold_domain)/agents/operator" \
      '  grant_tool: [fetch_url, browse]' \
      "  require_identity_source: [$(tool_hold_sources)]" \
      '  deny_if_chain_unproven: true'
  fi
  printf '%s\n' '# tool-hold: end'
}
"""

STACK_SINGLE_TOOL_HOLD = TOOL_HOLD_BLOCK.replace("@FILE@", "install.sh").replace("@N@", "70").replace(
    "@COMMENT@", "the web grant goes with the box"
) + r"""tool_hold_sources() { # [static]: this box's .env can name its agents as static
  local keys
  keys=",$(tool_hold_env_get TOKENFUSE_MCP_AGENT_TOKENS_STATIC_KEYS),"
  case "${1:-}$keys" in
    static*|*,agents,*) printf 'agent-token, client-key, none' ;;
    *) printf 'agent-token, none' ;;
  esac
}
"""

K8S_TOOL_HOLD = "# The tool hold. Sourced by the launchers, not run.\n\n" + TOOL_HOLD_BLOCK.replace(
    "@FILE@", "lib/tool-hold.sh"
).replace("@N@", "83").replace("@COMMENT@", "the web grant goes with the cluster") + r"""tool_hold_sources() { # [static]
  case "${1:-}" in
    static) printf 'agent-token, client-key, none' ;;
    *) printf 'agent-token, none' ;;
  esac
}
"""

# C32: who may sign each image. A comment and another order than the cluster's are
# non-faults, so the baseline shows both being read past.
STACK_SINGLE_SIGNERS = r"""
IMAGE_SIGNERS='
wardryx wardryx release.yml
tokenfuse tokenfuse release.yml
stack-wg stack-k8s tunnel-images.yml
agent-conform agent-stack-go release.yml
'
image_signer_for() { # REF
  local name repo wf
  while read -r name repo wf; do
    [ "$name" = "${1##*/}" ] || continue
    printf '^https://github\\.com/TAIPANBOX/%s/\\.github/workflows/%s@refs/tags/v[0-9][A-Za-z0-9._+-]*$\n' "$repo" "${wf//./\\.}"
    return 0
  done <<<"$IMAGE_SIGNERS"
  return 1
}
"""

K8S_IMAGE_POLICY = r"""# One ClusterImagePolicy per repository.
---
apiVersion: policy.sigstore.dev/v1beta1
kind: ClusterImagePolicy
metadata:
  name: taipanbox-tokenfuse
spec:
  mode: enforce
  images:
    - glob: "ghcr.io/taipanbox/tokenfuse@sha256:*"
  authorities:
    - keyless:
        url: https://fulcio.sigstore.dev
        identities:
          - issuer: https://token.actions.githubusercontent.com
            subjectRegExp: '^https://github\.com/TAIPANBOX/tokenfuse/\.github/workflows/release\.yml@refs/tags/v[0-9][A-Za-z0-9._+-]*$'
---
apiVersion: policy.sigstore.dev/v1beta1
kind: ClusterImagePolicy
metadata:
  name: taipanbox-wardryx
spec:
  images:
    - glob: "ghcr.io/taipanbox/wardryx@sha256:*"
  authorities:
    - keyless:
        identities:
          - issuer: https://token.actions.githubusercontent.com
            subject: "https://github.com/TAIPANBOX/wardryx/.github/workflows/release.yml@refs/tags/v1.0.0"
---
apiVersion: policy.sigstore.dev/v1beta1
kind: ClusterImagePolicy
metadata:
  name: taipanbox-tunnel
spec:
  images:
    - glob: "ghcr.io/taipanbox/stack-wg@sha256:*"
  authorities:
    - keyless:
        identities:
          - issuer: https://token.actions.githubusercontent.com
            subjectRegExp: '^https://github\.com/TAIPANBOX/stack-k8s/\.github/workflows/tunnel-images\.yml@refs/tags/v'
---
apiVersion: policy.sigstore.dev/v1beta1
kind: ClusterImagePolicy
metadata:
  name: taipanbox-qryx
spec:
  images:
    - glob: "ghcr.io/taipanbox/qryx@sha256:*"
  authorities:
    - keyless:
        identities:
          - issuer: https://token.actions.githubusercontent.com
            subjectRegExp: '^https://github\.com/TAIPANBOX/qryx/\.github/workflows/release\.yml@refs/tags/v[0-9][A-Za-z0-9._+-]*$'
---
apiVersion: policy.sigstore.dev/v1beta1
kind: ClusterImagePolicy
metadata:
  name: upstream-pinned
spec:
  images:
    - glob: "index.docker.io/library/postgres@sha256:a0aa83bb"
  authorities:
    - static:
        action: pass
"""

STACK_SINGLE_COMPONENTS = """{
  "schema": "taipanbox.dev/components/v1",
  "repo": "TAIPANBOX/stack-single",
  "distribution": "fixture",
  "kind": "launcher",
  "components": [
    {
      "name": "stack-single",
      "class": "launcher",
      "checked": {
        "schedules_routines": {
          "idryx-detect": "idryx-detect",
          "verdryx-drift": "verdryx-drift"
        }
      },
      "declared": {}
    }
  ]
}
"""

STACK_SINGLE_INSTALL = """#!/usr/bin/env bash
# stack-single installer.
PROFILES_INSTALLED="typed openai-door routines"

add_env_default() {
  local name="$1" value="$2"
  grep -q "^${name}=" .env 2>/dev/null && return 0
  printf '%s=%s\\n' "$name" "$value" >>.env
}

add_env_default ALERT_MIN_SEVERITY high

# wardryx 2.0.0 refuses a viewer key on /v1/decide, so the gateway's key is a pep.
WARDRYX_KEYS=$WARDRYX_ADMIN_SECRET:default:admin,$WARDRYX_GATEWAY_SECRET:default:pep

# Ordering Docker after tailscaled is service setup, not a scheduled routine.
mkdir -p /etc/systemd/system/docker.service.d
""" + STACK_SINGLE_TOOL_HOLD + STACK_SINGLE_SIGNERS + r"""
MINT_DRILL_AGENTS="agent://mockryx.local/rehearsal/notetaker agent://mockryx.local/rehearsal/support-bot"
MINT_DRILLS_BROKER_AGENTS="agent://mockryx.local/rehearsal/notetaker agent://ungranted.invalid/rehearsal/no-grant"
mint_key_entry() {
  printf '{"key_id": "%s"}' "$1"
}
mint_map() {
  printf '%s,\n    %s,\n    ' \
    "$(mint_key_entry felyx console "agent://$MINT_DOMAIN/genaryx/felyx")" \
    "$(mint_key_entry agents agents "agent://$MINT_DOMAIN/agents/operator")"
  mint_key_entry drills drills $MINT_DRILL_AGENTS
  printf ',\n    %s' "$(mint_key_entry broker broker "agent://$MINT_DOMAIN/agents/operator")"
  printf ',\n    %s' "$(mint_key_entry costcrew costcrew "agent://$MINT_DOMAIN/costcrew/*")"
}
"""

STACK_SINGLE_KEY_GATE = """#!/usr/bin/env bash
SHARED_OK = {"drills", "drills-broker", "costcrew"}
"""

K8S_IDENTITY_MINT = r"""# The minted identity map. Sourced by the launchers, not run.
IDM_SHARED_IDS="drills drills-broker broker costcrew"
mint_map() {
  printf '{"units":[],"keys":[{"key_id":"felyx","unit":"console","agents":["agent://%s/genaryx/felyx"]},{"key_id":"drills","unit":"drills","shared":true,"agents":["agent://mockryx.local/*"]},{"key_id":"broker","unit":"broker","shared":true,"agents":["agent://%s/agents/*"]},{"key_id":"costcrew","unit":"costcrew","shared":true,"agents":["agent://%s/costcrew/*"]},{"key_id":"drills-broker","unit":"drills","shared":true,"agents":["agent://mockryx.local/*","agent://ungranted.invalid/rehearsal/*"]},{"key_id":"broker-caller","unit":"broker","agents":["agent://%s/typed-broker"]}%s]}' "$a"
}
"""

K8S_BROKER = """---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tokenfuse-mcp-broker
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: broker
          env:
            - { name: TOKENFUSE_MCP_DLP, value: "block" }
            - { name: TOKENFUSE_MCP_SCAN, value: "block" }
            - { name: TOKENFUSE_WARDRYX_MODE, value: "enforce" }
            - name: TOKENFUSE_WARDRYX_KEY
              valueFrom: { secretKeyRef: { name: stack-keys, key: wardryx_gateway } }
            - { name: TOKENFUSE_WARDRYX_FAILMODE, value: "closed" }
"""

K8S_INSTALL = """#!/usr/bin/env bash
# stack-k8s installer, reduced to the Secret it creates.

k_ "-n agent-stack create secret generic stack-keys \\
    --from-literal=wardryx_keys='$WARDRYX_ADMIN_SECRET:default:admin,$WARDRYX_GATEWAY_SECRET:default:pep' \\
    --from-literal=wardryx_gateway='$WARDRYX_GATEWAY_SECRET'"
"""

K8S_PLANES = """---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tokenfuse-gateway
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: gateway
          env:
            - name: TOKENFUSE_ADMIN_KEYS
              valueFrom: { secretKeyRef: { name: stack-keys, key: gateway_admin } }
            - name: TOKENFUSE_DECLASSIFY_KEY
              valueFrom: { secretKeyRef: { name: stack-keys, key: declassify_key } }
            - name: TOKENFUSE_CLIENT_KEYS
              valueFrom: { secretKeyRef: { name: gateway-client-keys, key: client_keys } }
            - { name: TOKENFUSE_IDENTITY_STRICT, value: "enforce" }
            - { name: TOKENFUSE_FIREWALL, value: "enforce" }
            - { name: TOKENFUSE_WARDRYX_MODE, value: "enforce" }
            - name: TOKENFUSE_WARDRYX_KEY
              valueFrom: { secretKeyRef: { name: stack-keys, key: wardryx_gateway } }
            - { name: TOKENFUSE_WARDRYX_FAILMODE, value: "closed" }
---
apiVersion: v1
kind: Service
metadata: { name: tokenfuse-gateway, namespace: agent-stack }
spec:
  ports: [{ name: http, port: 4100, targetPort: http }]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tokenfuse-cloud
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: cloud
---
apiVersion: v1
kind: Service
metadata: { name: tokenfuse-cloud, namespace: agent-stack }
spec:
  ports: [{ name: http, port: 8080, targetPort: http }]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: wardryx
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: wardryx
---
apiVersion: v1
kind: Service
metadata: { name: wardryx, namespace: agent-stack }
spec:
  ports: [{ name: http, port: 8090, targetPort: http }]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: idryx
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: idryx
---
apiVersion: v1
kind: Service
metadata: { name: idryx, namespace: agent-stack }
spec:
  ports: [{ name: http, port: 8081, targetPort: http }]
"""

K8S_CONSOLE = """---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: genaryx-console
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: console
---
apiVersion: v1
kind: Service
metadata: { name: genaryx-console, namespace: agent-stack }
spec:
  ports: [{ name: http, port: 7420, targetPort: http }]
"""

K8S_STORE = """---
apiVersion: v1
kind: Service
metadata:
  name: policy-db
  namespace: agent-stack
spec:
  ports: [{ name: postgres, port: 5432, targetPort: postgres }]
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: policy-db
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: postgres
"""

K8S_ROUTINES = """---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: crypto-trend
  namespace: agent-stack
spec:
  schedule: "17 3 * * *"
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: identity-sweep
  namespace: agent-stack
spec:
  schedule: "42 4 * * *"
  jobTemplate:
    spec:
      template:
        spec:
          containers:
            # The flag reader's baseline. `COSTCREW_HOST` is in this
            # container's own `env`, which is what makes it a subject, and the
            # process reads it as `-stack-host`, which is what costcrew's
            # manifest declares. Asking whether any repository declares an
            # ENVIRONMENT variable of that name has no right answer, and C16
            # asked exactly that until 2026-09-01.
            #
            # It lives here rather than in a new Deployment because C5's
            # subject is which SERVICES come up: a new one would have made the
            # flag reader's proof cost an unrecorded divergence in a different
            # gate, which is a fixture teaching two things at once.
            #
            # And it belongs in the baseline rather than in a mutation, because
            # an overeager check is not a red path. The proof that the flag
            # reader works is that this passes; the proof that it did not turn
            # into an excuse is the mutation that takes the declaration away.
            - name: sweep
              args:
                - "-stack-host"
                - "$(COSTCREW_HOST)"
              env:
                - name: COSTCREW_HOST
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: quality-drift
  namespace: agent-stack
spec:
  schedule: "57 3 * * *"
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: drills
  namespace: agent-stack
spec:
  schedule: "0 5 * * 1"
  suspend: true
"""

K8S_HERALDYX = """---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: heraldyx
  namespace: agent-stack
spec:
  template:
    spec:
      containers:
        - name: heraldyx
          env:
            # The floor below which nothing is mailed.
            - { name: HERALDYX_MIN_SEVERITY, value: "high" }
"""

K8S_KUSTOMIZATION = """apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: agent-stack
resources:
  - 10-planes.yaml
  - 15-policy-store.yaml
  - 20-console.yaml
  - 40-routines.yaml
"""


def gomod(module: str, pin: str | None = None) -> str:
    text = f"module github.com/TAIPANBOX/{module}\n\ngo 1.26\n"
    if pin:
        text += f"\nrequire github.com/TAIPANBOX/agent-stack-go {pin}\n"
    return text


# C19 reads these: the spec's surface gate and the workflow that runs it. The
# fixture's agent-passport is the one repository at 1.0 (tag below), as the
# real one is.
VERSION_COMPAT_SH = """#!/usr/bin/env bash
# fixture: the gate that holds SPEC.md section 10
echo "OK: fixture surface unchanged"
"""

AGENT_PASSPORT_CI_YML = """name: ci
on:
  push:
    branches: [main]
  pull_request:
concurrency:
  group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}
jobs:
  gates:
    runs-on: ubuntu-latest
    steps:
      - run: ./scripts/version-compatibility.sh
"""

# C20 reads this: one pinned image, one release download, one latest download.
# Each target string appears exactly once so a mutation can edit it by name.
IDRYX_README = """# idryx (fixture)

    docker run ghcr.io/taipanbox/idryx:v0.3.1

Binaries: https://github.com/TAIPANBOX/idryx/releases/download/v0.3.1/idryx_linux_amd64.tar.gz
Newest: https://github.com/TAIPANBOX/idryx/releases/latest/download/idryx_darwin_arm64.tar.gz

Verify: cosign verify ghcr.io/taipanbox/idryx:<tag> and gh attestation verify oci://ghcr.io/taipanbox/idryx:${tag}
"""

# C20's view of GitHub Releases, exported by selftest.py through
# ESTATE_GATES_RELEASES: v0.3.0 is a git tag with no Release, on purpose.
RELEASES = {"idryx": ["v0.3.1"]}

# ESTATE_GATES_ACTION_REFS: what `git ls-remote --tags --heads` says about the
# actions the fixture's workflows pin, without a network. `1111...` and
# `2222...` are commits at a ref tip (the baseline). `3333...` is the SHA of an
# annotated TAG OBJECT of actions/checkout whose peeled commit is `1111...`:
# the 2026-09-12 fault, twenty-one repositories pinning ossf/scorecard-action to
# the tag object of v2.4.4 and every Scorecard upload refused as an "imposter
# commit". The `^{}` entry is how the gate names the fix.
ACTION_REFS = {
    "actions/checkout": {
        "1111111111111111111111111111111111111111": "commit",
        "3333333333333333333333333333333333333333": "tag-object",
        "3333333333333333333333333333333333333333^{}": "1111111111111111111111111111111111111111",
    },
    "docker/build-push-action": {
        "2222222222222222222222222222222222222222": "commit",
    },
}


# The whole fixture estate: repo -> {path: contents}. `_tags` is consumed by


# A script that asks ANOTHER repository a question, written the safe way. C9
# reads these. The clean fixture carries every shape the check must tell apart:
# a foreign target that clears the hook's environment, a `tar -C` whose flag
# belongs to tar and not to git, the remediation printed as prose, and a target
# that names this repository.
TRAILRYX_AUDIT_SH = """#!/usr/bin/env bash
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 1

db="${CARGO_HOME:-$HOME/.cargo}/advisory-db"
if [ -d "$db/.git" ]; then
	dirty="$(env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE git -C "$db" status --porcelain 2>/dev/null || true)"
	if [ -n "$dirty" ]; then
		echo "FAIL: the advisory database has files git does not track."
		echo "      Fix it with:  git -C $db clean -fd"
		exit 1
	fi
fi

# The flag here is tar's, not git's, and a check that cannot tell them apart
# reports every repository in the estate.
git archive HEAD | tar -x -C "$work"

# Asking THIS repository a question needs no clearing: it is already the one
# the hook is about.
git -C "$(git rev-parse --show-toplevel)" status --porcelain >/dev/null
"""

# The record plane's ingest door, small enough to read. C8 asks whether every
# type the registry carries has an answer here: an arm in `mapping_for`, or a
# name in the passage that lists what is refused on purpose. It does not ask
# which of the two, because refusing is a legitimate answer and the record
# vocabulary is deliberately narrower than the bus.
CHAIN_VERDICT_VECTORS = """{
  "$source": "agent-stack-go/chain/testdata/chain-verdict-vectors.json",
  "vectors": [
    {
      "name": "the shape every real token has",
      "sub": "user://acme.example/alice",
      "act": ["agent://acme.example/triage"],
      "verdict": "accept",
      "chain": ["user://acme.example/alice", "agent://acme.example/triage"]
    },
    {
      "name": "the subject is also an actor",
      "sub": "user://acme.example/alice",
      "act": ["user://acme.example/alice"],
      "verdict": "cycle"
    }
  ]
}
"""

VECTORS_TEST_GO = """package delegation

import "testing"

// The cross-language verdict table, read from the canonical path.
func TestTheDoorAnswersTheCrossLanguageTable(t *testing.T) {
	_ = "../chain/testdata/chain-verdict-vectors.json"
}
"""

TRAILRYX_AGENTEVENT = """//! The estate's shared agent-event envelope, mapped into records.
//!
//! # What is mapped, and what is refused by name
//!
//! Refused today, each because the record vocabulary has no honest home for it
//! rather than because nobody got to it: `crypto_finding`, `eval_run`,
//! `sim_run`, `console_command`, `anomaly_triaged`, `typed_answer`, `chain_broken`, `chain_unchained`, `chain_restarted`, `witness_stream_rewritten`, `witness_stream_truncated`, `witness_chain_restarted`, `witness_checkpoint_invalid`, `witness_checkpoint_unsigned`, `witness_root_missing`, `witness_root_equivocated`, `key_rotated` and `key_revoked`. Each is a finding or an observation about
//! infrastructure rather than a decision an agent took.
//!
//! # The two that got types of their own, and what that cost
//!
//! `alert_sent` is a notification leaving for a person, which is an event in
//! the run's own history rather than a finding about infrastructure.
//!
//! # Rule one: the plane boundary
//!
//! A member goes into a typed metadata field only if it parses into one.
//! Everything else goes to the payload plane: `data` is free-form by
//! specification, and `source` and `prev_hash` have no typed home in a frozen
//! record. None of them is dropped and none of them is promoted.
//!
//! # Rule two: nothing is invented

const CONSUMED: &[&str] = &[
    "schema",
    "ts",
    "type",
    "severity",
    "agent_id",
    "run_id",
    "on_behalf_of",
    "delegation_proof",
];

fn mapping_for(kind: &str) -> Option<Mapping> {
    match kind {
        "budget_exhausted" => m(EventType::BudgetCheck),
        "run_killed" => m(EventType::RunCompleted),
        "memory_written" | "memory_forgotten" => m(EventType::MemoryAccess),
        "identity_finding" => m(EventType::IdentityFinding),
        "policy_allow" | "policy_deny" => m(EventType::PolicyDecision),
        "delegation_issued" | "delegation_denied" | "delegation_revoked" => {
            m(EventType::PolicyDecision)
        }
        "alert_sent" => m(EventType::NotificationDispatched),
        "web_fetch" | "listed_ahead" => m(EventType::ToolCall),
        "web_blocked" => m(EventType::PolicyDecision),
        _ => None,
    }
}
"""


# selftest.py when it materialises the git repositories.
# A gateway that PROVES the chain before telling the PDP so: it calls the
# resolver, and the `true` it sends has a verification behind it. C11's
# baseline, and the shape a real enforcement point has.
CHAINPROOF_RS = """//! The door that resolves who a caller acts for.
use tokenfuse_delegation::verify_delegation;

pub const MAX_CHAIN_ENTRIES: usize = tokenfuse_delegation::MAX_CHAIN_ENTRIES;

pub fn admit(req: &Request) -> DecideContext {
    match crate::chainproof::resolve(&req.cfg, req.token(), req.proof()) {
        Chain::Proven(chain) => DecideContext {
            on_behalf_of: chain,
            chain_proven: true,
            ..Default::default()
        },
        Chain::Claimed(chain) => DecideContext {
            on_behalf_of: chain,
            chain_proven: false,
            ..Default::default()
        },
    }
}
"""

# The MCP broker's door as tokenfuse has it since invariant 147: every door calls
# `chainproof::resolve_at_door`, which resolves the Authorization chain with
# `resolve` or verifies a delegation riding beside an agent token with
# `verify_delegation`. C11's second baseline, and its non-fault: a literal `true`
# behind that call is a verified one and must stay green.
MCPBROKER_RS = """//! The MCP broker's door: the resolver every door calls.

pub fn admit(req: &Request, agent: Option<&VerifiedAgent>) -> CallContext {
    match crate::chainproof::resolve_at_door(&req.cfg, agent, &req.presented()) {
        Chain::Proven { chain, proof } => CallContext {
            on_behalf_of: chain,
            chain_proven: true,
            delegation_proof: Some(proof),
            ..Default::default()
        },
        Chain::Claimed(chain) => CallContext {
            on_behalf_of: chain,
            chain_proven: false,
            ..Default::default()
        },
        Chain::Refused(_) => CallContext::refused(),
    }
}
"""

# C17's baseline: a workflow gated on a `v*` tag with an escape hatch (a
# pull_request trigger scoped to its own path) and one guarded publish job.
# `binaries` has no publish step and needs no guard, which is what proves the
# check does not flag every job in the file, only the one that publishes.
RELEASE_WORKFLOW_YML = """name: release

on:
  push:
    tags: ["v*"]
  pull_request:
    paths: [".github/workflows/release.yml"]

concurrency:
  group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  binaries:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@1111111111111111111111111111111111111111 # v4.2.2
      - run: cargo build --release

  publish:
    if: github.event_name != 'pull_request'
    needs: binaries
    runs-on: ubuntu-latest
    steps:
      - uses: docker/build-push-action@2222222222222222222222222222222222222222 # v6.15.0
        with:
          push: true
"""


# vouchryx: the producer C4 did not know about until 2026-08-26, kept here so
# the completeness pass has something real to find when it is taken away.
# Types at the CALL SITES, not in a `Type:` field, which is why it needs its own
# extractor and cannot simply be read by `go_types`.
VOUCHRYX_API_GO = """package api

// Source is the `source` on every event this service writes.
const Source = "vouchryx"

func (s *Server) token(w http.ResponseWriter, r *http.Request) {
\tdeny := func(sub, reason string, detail map[string]any) {
\t\ts.emit("delegation_denied", sub, nil, detail)
\t}
\ts.emit("delegation_issued", sub, recorded, data)
}

func (s *Server) revoke(w http.ResponseWriter, r *http.Request) {
\ts.emit("delegation_revoked", body.Subject, nil, data)
}

func (s *Server) emit(kind, agentID string, chain []string, data map[string]any) {
\t_ = s.Events.Write(event.Event{Source: Source, Type: kind})
}
"""

# A second emitting file of vouchryx's api package, with two types its row already
# lists. The baseline needs C4 to read it and to find nothing it does not expect.
VOUCHRYX_AGENTS_GO = """package api

func (s *Server) agentDelegation(sub string) {
\ts.emit("delegation_issued", sub, nil, nil)
\ts.emit("delegation_denied", sub, nil, nil)
}
"""

VOUCHRYX_MAIN_GO = """package main

func main() {
\tw, err := event.NewWriter(path)
\t_ = w
\t_ = err
}
"""


# ------------------------------------------------------------- C23 prices

#: costcrew's engine price map, in the real file's shape. The comment carries a
#: URL and a brace on purpose: a reader that strips `//` naively, or counts a
#: brace inside a comment, misreads the table, and the baseline proves it does
#: not.
COSTCREW_PRICES_GO = """package engines

// Every entry is a claim about somebody else's price list { and it goes stale.
// Read from https://platform.claude.com/docs/en/about-claude/pricing.
type Price struct {
	InPerM, OutPerM float64
	Recorded, Source string
}

var prices = map[string]Price{
	"anthropic/claude-sonnet-5-5": {
		InPerM: 2.00, OutPerM: 10.00,
		Recorded: "2026-10-13", Source: "https://platform.claude.com/docs/en/about-claude/pricing",
	},
	"openrouter/moonshotai/kimi-k2": {
		InPerM: 0.57, OutPerM: 2.30,
		Recorded: "2026-08-24", Source: "@measured, GET openrouter.ai/api/v1/models",
	},
	"bedrock/eu.amazon.nova-micro-v1:0": {
		InPerM: 0.046, OutPerM: 0.184,
		Recorded: "2026-09-01", Source: "aws pricing get-products",
	},
}
"""

# C26's fixture: an image signed with both legacy flags, a blob signed without
# them (a file, not an image, so it is not a sign line and passes), and a
# commented-out sign line (not read).
SIGN_WORKFLOW_YML = """\
name: sign
on:
  push:
    branches: [main]
jobs:
  sign:
    runs-on: ubuntu-24.04
    steps:
      - name: sign the image
        run: |
          # cosign sign --yes "$IMAGE" is what this used to run
          cosign sign --yes --new-bundle-format=false \\
            --use-signing-config=false "$IMAGE"
      - name: sign a release file, which is not an image
        run: cosign sign-blob --yes --bundle release.bundle release.tar.gz
"""


# C33: tokenfuse publishes one outcome data set; verdryx and costcrew copy it
# byte for byte and name, in SOURCE, the commit it came from and a sha256 per file.
OUTCOME_FILES = {
    "calls.parquet": "PAR1 fixture rows\n",
    "expected.json": '{"outcomes": []}\n',
    "export-default.csv": "BilledCost,x_outcome\n0.01,case_resolved\n",
}


def _sha(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def render_verdryx_parity(root) -> dict[str, str]:
    """verdryx's copy, in verdryx's SOURCE form."""
    names = ("calls.parquet", "expected.json")
    source = (
        "# Byte-for-byte copies of tokenfuse's shared outcome data set.\n"
        "repository: TAIPANBOX/tokenfuse\n"
        f"commit: {_head(root, 'tokenfuse')}\n"
        "path: contracts/fixtures/outcomes\n"
        + "".join(f"sha256: {_sha(OUTCOME_FILES[n])}  {n}\n" for n in names)
    )
    return {"tests/parity/SOURCE": source, **{f"tests/parity/{n}": OUTCOME_FILES[n] for n in names}}


def render_costcrew_parity(root) -> dict[str, str]:
    """costcrew's copy, in costcrew's SOURCE form."""
    names = ("export-default.csv", "expected.json")
    at = "internal/finops/testdata/parity"
    source = (
        "Published by TokenFuse; copied byte for byte. Do not edit.\n\n"
        "repository: https://github.com/TAIPANBOX/tokenfuse\n"
        f"commit: {_head(root, 'tokenfuse')}\n"
        "path: contracts/fixtures/outcomes\n\n"
        "sha256 of each file:\n"
        + "".join(f"{_sha(OUTCOME_FILES[n])}  {n}\n" for n in names)
    )
    return {f"{at}/SOURCE": source, **{f"{at}/{n}": OUTCOME_FILES[n] for n in names}}


ESTATE: dict[str, dict] = {
    "agent-passport": {
        "scripts/version-compatibility.sh": VERSION_COMPAT_SH,
        ".github/workflows/ci.yml": AGENT_PASSPORT_CI_YML,
        "_tags": ["v1.0.0"],
        "schemas/agent-event.schema.json": EVENT_V01,
        "schemas/agent-event.v0.2.schema.json": EVENT_V02,
        "schemas/agent-event.v0.3.schema.json": EVENT_V03,
        "schemas/agent-passport.schema.json": PASSPORT,
        "schemas/agent-event.v1.0.schema.json": EVENT_V10,
        "schemas/agent-passport.v1.0.schema.json": PASSPORT_V10,
        "SPEC.md": SPEC,
    },
    "agent-stack-go": {
        "go.mod": gomod("agent-stack-go"),
        "passport/passport.go": PASSPORT_GO,
        "chain/testdata/chain-verdict-vectors.json": CHAIN_VERDICT_VECTORS,
        "cmd/agent-conform/schemas/agent-event.schema.json": EVENT_V01,
        "cmd/agent-conform/schemas/agent-event.v0.2.schema.json": EVENT_V02,
        "cmd/agent-conform/schemas/agent-event.v0.3.schema.json": EVENT_V03,
        "cmd/agent-conform/schemas/agent-passport.schema.json": PASSPORT,
        "passport/testdata/schema/agent-passport.schema.json": PASSPORT,
        "event/testdata/agent-event.v0.2.schema.json": EVENT_V02,
        "cmd/agent-conform/schemas/agent-event.v1.0.schema.json": EVENT_V10,
        "event/testdata/agent-event.v1.0.schema.json": EVENT_V10,
        "cmd/agent-conform/schemas/agent-passport.v1.0.schema.json": PASSPORT_V10,
        "passport/testdata/schema/agent-passport.v1.0.schema.json": PASSPORT_V10,
        "event/testdata/chain-vectors.json": CHAIN_VECTORS,
        "cmd/agent-conform/watchdir.go": AGENT_CONFORM_WATCHDIR_GO,
        "README.md": AGENT_STACK_GO_README,
        "event/chain_test.go": CHAIN_TEST_GO,
        "chain/chain.go": CHAIN_GO,
        "delegation/chain.go": DELEGATION_CHAIN_GO,
        "delegation/vectors_test.go": VECTORS_TEST_GO,
        "delegation/chain_test.go": DELEGATION_CHAIN_TEST_GO,
        "_tags": ["v0.1.0", "v0.5.1"],
    },
    "tokenfuse": {
        "Cargo.toml": '[workspace]\n[workspace.dependencies]\ntokenfuse-delegation = { path = "crates/delegation" }\n',
        "crates/delegation/Cargo.toml": '[package]\nname = "tokenfuse-delegation"\nversion = "0.0.1"\n',
        "crates/gateway/Cargo.toml": '[package]\nname = "tokenfuse-gateway"\nversion = "0.0.1"\n[dependencies]\ntokenfuse-delegation.workspace = true\n',
        "crates/core/src/breaker.rs": BREAKER_RS,
        "crates/core/src/outcomes.rs": OUTCOMES_RS,
        "crates/core/src/agent_event.rs": AGENT_EVENT_RS,
        "crates/gateway/src/pricebook.rs": PRICEBOOK_RS,
        "crates/gateway/src/sink.rs": SINK_RS,
        "contracts/tokenfuse-constants.json": CONSTANTS_JSON,
        "crates/delegation/src/lib.rs": DELEGATION_RS,
        "crates/delegation/testdata/chain-verdict-vectors.json": CHAIN_VERDICT_VECTORS,
        "crates/gateway/src/chainproof.rs": CHAINPROOF_RS,
        "crates/gateway/src/mcpbroker.rs": MCPBROKER_RS,
        "crates/gateway/src/wardryx.rs": WARDRYX_RS,
        ".github/workflows/release.yml": RELEASE_WORKFLOW_YML,
        ".github/workflows/sign.yml": SIGN_WORKFLOW_YML,
        **{f"contracts/fixtures/outcomes/{n}": body for n, body in OUTCOME_FILES.items()},
        "_tags": ["v0.38.0"],
    },
    "verdryx": {
        "_render": render_verdryx_parity,
        "verdryx/costper.py": COSTPER_PY,
        "verdryx/pricing.py": PRICING_PY,
        "verdryx/events.py": VERDRYX_EVENTS_PY,
        "verdryx/cli.py": VERDRYX_CLI_PY,
        "tests/fixtures/agent-event.v0.2.schema.json": EVENT_V02,
        "tests/fixtures/agent-event.v1.0.schema.json": EVENT_V10,
        "tests/test_events.py": CHAIN_TEST_PY,
    },
    "engram": {
        "engram/events.py": ENGRAM_EVENTS_PY,
        "engram/core.py": ENGRAM_CORE_PY,
        "engram/reflection.py": ENGRAM_REFLECTION_PY,
        "engram/extra.py": ENGRAM_EXTRA_PY,
        "tests/fixtures/agent-event.v0.2.schema.json": EVENT_V02,
        "tests/fixtures/agent-event.v1.0.schema.json": EVENT_V10,
        "tests/test_events.py": CHAIN_TEST_PY,
    },
    "genaryx": {
        "crates/core/src/schemas/agent-event.v0.1.schema.json": EVENT_V01,
        "crates/core/src/schemas/agent-event.v0.2.schema.json": EVENT_V02,
        "crates/core/src/schemas/agent-event.v1.0.schema.json": EVENT_V10,
        "crates/core/src/command.rs": GENARYX_COMMAND_RS,
        "crates/core/src/second.rs": GENARYX_SECOND_RS,
    },
    "idryx": {
        "README.md": IDRYX_README,
        "_tags": ["v0.3.0", "v0.3.1"],
        "go.mod": gomod("idryx", "v0.5.1"),
        "internal/ingest/tokenfuse/tokenfuse.go": IDRYX_INGEST_GO,
        "internal/events/events.go": IDRYX_EVENTS_GO,
        "internal/events/second.go": IDRYX_SECOND_GO,
    },
    "qryx": {
        "go.mod": gomod("qryx", "v0.5.1"),
        "internal/exporter/exporter.go": QRYX_EXPORTER_GO,
    },
    "scopyx": {
        "go.mod": gomod("scopyx", "v0.5.1"),
        "internal/record/record.go": SCOPYX_RECORD_GO,
    },
    "typryx": {
        "go.mod": gomod("typryx", "v0.5.1"),
        "internal/record/record.go": TYPRYX_RECORD_GO,
        "internal/record/second.go": TYPRYX_SECOND_GO,
    },
    # costcrew DECLARES its wire types and its own suite holds the declaration
    # to its call sites, which is why C4 reads a list here rather than trying to
    # resolve nine handlers, a kind built from a state value and two renames.
    # The fixture carries both halves, because the check reads both: the list,
    # and the test whose absence would turn the list back into somebody's
    # memory.
    "costcrew": {
        "_render": render_costcrew_parity,
        # The second manifest in the fixture, because a check with exactly one
        # subject cannot tell "they all agree" from "there is only one".
        "components.json": """{
  "schema": "taipanbox.dev/components/v1",
  "repo": "TAIPANBOX/costcrew",
  "components": [
    {
      "name": "costcrew",
      "class": "service",
      "checked": {
        "package": "github.com/TAIPANBOX/costcrew/cmd/costcrew",
        "health_path": "/healthz",
        "env": { "COSTCREW_ADDR": { "required": false } },
        "flags": { "stack-host": { "required": false } }
      },
      "declared": {
        "enforces_nothing": { "value": true, "why": "fixture: checkable only as an absence" }
      }
    }
  ]
}
""",
        "internal/stack/stack.go": """package stack

// Source is the `source` on every event this console writes.
const Source = "costcrew"

func (e *Emitter) Emit(kind, actor, severity string, data map[string]any) error {
	wire, payload := translate(kind, data)
	_ = wire
	_ = payload
	return e.w.Write(event.NewChainedWriter(nil))
}
""",
        "internal/stack/types.go": """package stack

// WireTypes is every `type` this console can put on the shared bus.
func WireTypes() []string { return append([]string(nil), wireTypes...) }

var wireTypes = []string{
	"anomaly_triaged",
}
""",
        "internal/stack/wiretypes_test.go": """package stack_test

func TestWireTypesIsExactlyWhatTheCallSitesProduce(t *testing.T) {}
""",
        "internal/engines/prices.go": COSTCREW_PRICES_GO,
    },
    "vouchryx": {
        # The first component manifest in the estate, and the fixture carries
        # one so C15 has a subject. Two components, because the split between a
        # service a deployment installs and a tool it does not is the thing the
        # containment rule rests on.
        "components.json": """{
  "schema": "taipanbox.dev/components/v1",
  "repo": "TAIPANBOX/vouchryx",
  "components": [
    {
      "name": "vouchryx",
      "class": "service",
      "checked": {
        "package": "github.com/TAIPANBOX/vouchryx/cmd/vouchryx",
        "health_path": "/healthz",
        "env": { "VOUCHRYX_ADDR": { "required": false }, "VOUCHRYX_ISSUER": { "required": true } }
      },
      "declared": {
        "a_launcher_may_probe_something_else": {
          "value": "/.well-known/jwks.json",
          "why": "fixture: the better probe, and recorded so a check reads a decision"
        }
      }
    },
    {
      "name": "vouchryx-demo",
      "class": "tool",
      "checked": { "package": "github.com/TAIPANBOX/vouchryx/cmd/vouchryx-demo" },
      "declared": {}
    }
  ]
}
""",
        "internal/api/api.go": VOUCHRYX_API_GO,
        "internal/api/agents.go": VOUCHRYX_AGENTS_GO,
        "cmd/vouchryx/main.go": VOUCHRYX_MAIN_GO,
    },
    "wardryx": {
        "go.mod": gomod("wardryx", "v0.5.1"),
        "cmd/wardryx/main.go": WARDRYX_MAIN_GO,
        "internal/api/api.go": WARDRYX_API_GO,
        "internal/api/agent_token.go": WARDRYX_AGENT_TOKEN_GO,
        "internal/api/emit_test.go": WARDRYX_EMIT_TEST_GO,
        "internal/pdp/signal.go": SIGNAL_GO,
    },
    "mockryx": {
        "go.mod": gomod("mockryx", "v0.5.1"),
        "internal/events/events.go": MOCKRYX_EVENTS_GO,
    },
    "heraldyx": {
        "go.mod": gomod("heraldyx", "v0.5.1"),
        "internal/record/record.go": HERALDYX_RECORD_GO,
    },
    "terraform-provider-taipan": {"go.mod": gomod("terraform-provider-taipan", "v0.5.1")},
    "taipan": {"src/commands/demo.rs": TAIPAN_DEMO_RS},
    "stack-up": {
        "routines.sh": STACK_UP_ROUTINES,
        "up.sh": STACK_UP_UP,
        # A launcher manifest, so C15 can ask whether anything installs a given
        # component. Without one the check reports that it measured nothing,
        # which is correct and makes the fixture red: an estate with no launcher
        # declaration cannot answer the question at all.
        "components.json": """{
  "schema": "taipanbox.dev/components/v1",
  "repo": "TAIPANBOX/stack-up",
  "kind": "launcher",
  "components": [
    {
      "name": "stack-up",
      "class": "launcher",
      "checked": {
        "installs_services": ["costcrew", "vouchryx"],
        "installs_python_tools": [],
        "schedules_routines": ["mockryx-drill"],
        "manual_jobs": {
          "template-run": "A template a person runs, not a schedule. The baseline case for the manual-job reader: a launcher installs something that looks like a routine from outside, and only the launcher can say it is not one. Take this line away and C5 must go back to reporting it unmapped, which is the mutation that pays for this. Named `template-run` rather than `costcrew-crew`: stack-k8s's real CronJob of that name stopped being manual on 2026-09-03 and gained a real entry in ROUTINE_KIND, so reusing the string here would resolve through that table before `manual_jobs` was ever consulted, and this case would stop proving what its name says."
        }
      },
      "declared": {}
    }
  ]
}
""",
    },
    "stack-single": {
        "compose.yaml": STACK_SINGLE_COMPOSE,
        "install.sh": STACK_SINGLE_INSTALL,
        "scripts/a-key-speaks-for-one-agent.sh": STACK_SINGLE_KEY_GATE,
        "components.json": STACK_SINGLE_COMPONENTS,
    },
    "stack-k8s": {
        "manifests/10-planes.yaml": K8S_PLANES,
        "manifests/52-tokenfuse-mcp-broker.yaml": K8S_BROKER,
        "install.sh": K8S_INSTALL,
        "lib/tool-hold.sh": K8S_TOOL_HOLD,
        "policy/image-policy.yaml": K8S_IMAGE_POLICY,
        "lib/identity-mint.sh": K8S_IDENTITY_MINT,
        "manifests/15-policy-store.yaml": K8S_STORE,
        "manifests/20-console.yaml": K8S_CONSOLE,
        "manifests/40-routines.yaml": K8S_ROUTINES,
        "manifests/45-heraldyx.yaml": K8S_HERALDYX,
        "manifests/kustomization.yaml": K8S_KUSTOMIZATION,
    },
    "trailryx": {
        "README.md": "# trailryx\n",
        "crates/trailryx-agentevent/src/lib.rs": TRAILRYX_AGENTEVENT,
        "scripts/audit.sh": TRAILRYX_AUDIT_SH,
    },
    "catalog": {"README.md": "# catalog\n"},
    "keyryx": {
        # C28's non-fault: protocol wording, lower case, is not the framing.
        "README.md": "# keyryx (fixture)\n\nA delegation chain that is not proven is refused.\n",
        "internal/witness/witness.go": KEYRYX_WITNESS_GO,
        "internal/announce/announce.go": KEYRYX_ANNOUNCE_GO,
        "internal/announce/bus.go": KEYRYX_BUS_GO,
        "internal/api/api.go": KEYRYX_API_GO,
    },
    "bank-in-a-box": {"README.md": "# bank-in-a-box\n"},
}

# ------------------------------------------------------- the architecture record
#
# One service file per fixture repository, rendered at BUILD time because its
# `verified_at` must be a real commit of the sibling fixture repository, which
# does not exist until build_estate has committed it. mockryx is left pending
# on purpose, so the "pending" path of C18 is green on the baseline and the
# "stale-pending" mutation has something to plant.
#
# The template keeps the CURRENT dossier contract (the twelve headings
# architecture/internal/lint/lint.go's `Sections` names, in order), not the
# two-heading shape this fixture used before 2026-09-17. That is the finding,
# not a style choice: no real dossier has had a "## 5. Decisions" heading
# since the rewrite to twelve sections, so the gate's old reader
# (`text.find("## 5. Decisions")`) matched nothing anywhere, and a fixture
# still shaped like the old contract could not have caught that; it proved
# the mutation harness could edit a "Decisions" table, not that the gate
# could read the estate. Section 8 carries one invariant per citation form
# the real estate actually uses (asterisk parenthetical, plain parenthetical,
# a wrapped asterisk parenthetical whose script sits on the next, indented,
# line, and a table cell; 2026-09-17, widened twice the same day: the first
# fix read the asterisk form only and stayed toothless against costcrew,
# idryx and tokenfuse; the second read the cell and the plain form but lost
# the wrapped one and still missed a marker wrapped onto a
# second line, measured against stack-single.md), and `scripts/present.sh`
# is planted into every rendered repository below (PRESENT_SH) so the
# baseline's own citations are not themselves dangling: rule 1 is that the
# baseline must be green.

SERVICE_FILE = """---
service: {name}
repo: TAIPANBOX/{name}
verified: 2026-09-09
verified_at: {sha}
status: active
---
# {name}

## 1. Identity and boundary

Fixture.

## 2. Stack and toolchain

Fixture.

## 3. Layout

Fixture.

## 4. Entry points and surfaces

Fixture.

## 5. Configuration

Fixture.

## 6. Data and state

Fixture.

## 7. Contracts

Fixture.

## 8. Invariants and gates

1. A fixture rule, the asterisk form. *(gate: `scripts/present.sh`)*
2. A fixture rule, the plain form. (gate: `scripts/present.sh`)
3. A fixture rule, the wrapped asterisk form, gate on one line and the
   script on the next, indented, line. *(gate:
   `scripts/present.sh`)*

| # | Invariant | Held by |
|---|---|---|
| 4 | A fixture rule, the table form | gate: `scripts/present.sh` |

## 9. Traps and decisions

Fixture.

## 10. Run it

Fixture.

## 11. State and next

Fixture.

## 12. Deeper sources

Fixture.
"""

PENDING = ("mockryx",)

ARCHITECTURE_EXPECTATIONS = {
    "pending": {
        "mockryx": {"recorded": "2026-09-09", "why": "fixture: stands in for a service whose file is not written yet"}
    }
}


def _head(root, repo: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", "-C", str(root / repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()


def render_architecture(root) -> dict[str, str]:
    """The architecture repository's files, once every sibling is committed."""
    files: dict[str, str] = {}
    for name in ESTATE:
        if name == "architecture" or name in PENDING:
            continue
        files[f"services/{name}.md"] = SERVICE_FILE.format(name=name, sha=_head(root, name))
    return files


# SERVICE_FILE's section 8 cites `scripts/present.sh` in the real
# `*(gate: ...)*` style, so every repository it gets rendered for must
# actually have that file, or the baseline would not be green (rule 1). Added
# here, once, to every repository's own file set, the same way a fixture file
# is added anywhere else in this dict: `build_estate` writes it and commits
# it along with everything else already in the dict, so the c18.dangling-gate
# mutation below has a real script to take away.
PRESENT_SH = "#!/usr/bin/env bash\n# fixture stub: exists so the dossier's own gate marker is not dangling.\n"
for _repo, _files in ESTATE.items():
    if _repo != "architecture":
        _files.setdefault("scripts/present.sh", PRESENT_SH)


# Last on purpose: build_estate iterates in insertion order, and this entry's
# files are rendered from the others' commits.
ESTATE["architecture"] = {"_render": render_architecture}

# C24, the owner-quote scan reads every public repository's tracked text. These
# are the NON-faults the baseline must pass: an authorship line naming the owner
# as copyright holder, a URL carrying his name (blanked before the scan), a
# Cyrillic string literal in a Go test and in a Python test (hostile input).
# The name is assembled, as the gate assembles it, so this file does not carry it.
_OWNER_FIRST = "Y" + "urii"
ESTATE["tokenfuse"]["NOTICE"] = (
    "Copyright 2026 " + _OWNER_FIRST + "\n"
    "Sources at https://example.org/@" + _OWNER_FIRST.lower() + "\n"
)
ESTATE["wardryx"]["internal/api/hostile_test.go"] = (
    'package api\n\nconst hostile = "обмеження"\n'
)
ESTATE["verdryx"]["tests/test_hostile.py"] = 'HOSTILE = """обмеження"""\n'

# The expectations file the fixture's C5 run measures against. The fixture
# estate is built so that the divergences below are the only ones.
EXPECTATIONS = {
    "comment": ["The fixture's own expectations. See selftest/fixture.py."],
    "families": {
        "routines": {
            "what": "Governance routines each deployment installs.",
            "agreed": [
                "focus-export",
                "qryx-trend",
                "verdryx-drift",
                "idryx-detect",
                "mockryx-drill",
            ],
            "divergences": {
                "routines:stack-up:disabled:mockryx-drill": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "opt-in behind --with-drill",
                },
                "routines:stack-k8s:disabled:mockryx-drill": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "suspend: true",
                },
                "routines:stack-k8s:absent:focus-export": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "no CronJob for it",
                },
                "routines:stack-single:absent:focus-export": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "stack-single schedules nothing",
                },
                "routines:stack-single:absent:qryx-trend": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "stack-single schedules nothing",
                },
                "routines:stack-single:absent:mockryx-drill": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "stack-single schedules nothing",
                },
            },
        },
        "min_severity": {
            "what": "The HERALDYX_MIN_SEVERITY default.",
            "agreed": "high",
            "divergences": {
                "min_severity:stack-up:medium": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "local sandbox, one operator",
                }
            },
        },
        "ports": {
            "what": "The fixed local port each component listens on.",
            "agreed": {
                "tokenfuse-gateway": 4100,
                "tokenfuse-cloud": 8080,
                "wardryx": 8090,
                "idryx": 8081,
                "console": 7420,
                "policy-db": 5432,
                "dashboard": 3000,
            },
            "divergences": {},
        },
        "services": {
            "what": "Which components each deployment brings up.",
            "agreed": [
                "tokenfuse-gateway",
                "tokenfuse-cloud",
                "wardryx",
                "idryx",
                "heraldyx",
                "console",
                "policy-db",
            ],
            "divergences": {
                "services:stack-single:extra:tokenfuse-mcp-broker": {
                    "recorded": "2026-10-18",
                    "provenance": "@claude",
                    "why": "Fixture: the MCP broker runs beside the agreed set in this launcher, as the real estate does for all three."
                },
                "services:stack-k8s:extra:tokenfuse-mcp-broker": {
                    "recorded": "2026-10-18",
                    "provenance": "@claude",
                    "why": "Fixture: the MCP broker runs beside the agreed set in this launcher, as the real estate does for all three."
                },
                "services:stack-up:extra:tokenfuse-mcp-broker": {
                    "recorded": "2026-10-18",
                    "provenance": "@claude",
                    "why": "Fixture: the MCP broker runs beside the agreed set in this launcher, as the real estate does for all three."
                },
                "services:stack-up:absent:console": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "static dashboard instead",
                },
                "services:stack-up:extra:dashboard": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "static dashboard instead",
                },
                "services:stack-up:absent:policy-db": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "local disk store",
                },
                "services:stack-single:extra:idryx-detect": {
                    "recorded": "2026-12-30",
                    "provenance": "@claude",
                    "why": "fixture: a routine that loops as a compose service",
                },
                "services:stack-single:extra:verdryx-drift": {
                    "recorded": "2026-12-30",
                    "provenance": "@claude",
                    "why": "fixture: a routine that loops as a compose service",
                },
                "services:stack-single:extra:wg": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "reachable from outside",
                },
                "services:stack-single:extra:caddy": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "TLS in front of the console",
                },
                "services:stack-up:extra:vouchryx": {
                    "recorded": "2026-08-28",
                    "provenance": "@claude",
                    "why": "fixture: the delegate profile is opt-in, so only one deployment brings it up",
                },
                "services:stack-single:extra:init-volumes": {
                    "recorded": "2026-08-06",
                    "provenance": "@claude",
                    "why": "one-shot volume layout",
                },
            },
        },
        # The coverage family's SECOND direction: a component a deployment
        # installs that no repository claims. Upstream software and one-shots
        # belong to nobody's `runs`, here as in the real estate, and the fixture
        # records them for the same reason the estate does rather than the check
        # filtering them out in code.
        "coverage": {
            "what": "fixture: both directions of the coverage question",
            "divergences": {
                f"coverage:{kind}:claimed-by-no-repository": {
                    "recorded": "2026-08-28",
                    "provenance": "@claude",
                    "why": "fixture: upstream or a one-shot, owned by no repository",
                }
                for kind in ("caddy", "dashboard", "init-volumes", "policy-db", "wg")
            },
        },
    },
}

# What each fixture repository contributes to a running fixture stack, in the
# canonical kind names C5 compares by. Derived from what the fixture
# deployments above ACTUALLY install, so the baseline is green by construction
# rather than by an allowance: the fixture stack-up registers six services and
# five routines, and its scopyx, trailryx, engram and vouchryx run nothing at
# all here. A repo absent from this map gets [], and the mutation that removes
# the field entirely is what proves the required-field path can fire.
FIXTURE_RUNS: dict[str, list[str]] = {
    "tokenfuse": ["tokenfuse-gateway", "tokenfuse-cloud", "focus-export", "tokenfuse-mcp-broker"],
    "wardryx": ["wardryx"],
    "idryx": ["idryx", "idryx-detect"],
    "heraldyx": ["heraldyx"],
    "qryx": ["qryx-trend"],
    "verdryx": ["verdryx-drift"],
    "mockryx": ["mockryx-drill"],
    "genaryx": ["console"],
    "vouchryx": ["vouchryx"],
}

REGISTRY = {
    "comment": ["The fixture estate. See selftest/fixture.py."],
    "repos": {
        name: {
            "github": None if name in ("taipan", "bank-in-a-box") else f"TAIPANBOX/{name}",
            "why_no_remote": "fixture: stands in for a repo with no public remote",
            "local": name,
            "role": "fixture",
            "runs": FIXTURE_RUNS.get(name, []),
        }
        for name in ESTATE
    },
}

# C22: the fixture's add-on and the two repositories on every request's path,
# marked the way the real estate.json marks them.
# C20: agent-stack-go publishes `agent-conform`, an image no repository name
# prefixes, so the registry declares it.
REGISTRY["repos"]["agent-stack-go"]["images"] = ["agent-conform"]

REGISTRY["repos"]["typryx"]["addon"] = True
REGISTRY["repos"]["tokenfuse"]["request_path"] = True
# C4: a type 6.2 lists ahead of the release that writes it.
REGISTRY["repos"]["tokenfuse"]["events_ahead"] = {"listed_ahead": "fixture: listed before its first writer"}
REGISTRY["repos"]["wardryx"]["request_path"] = True

# C19: the fixture's one repository at 1.0 declares its surface, as the real
# agent-passport does.
REGISTRY["repos"]["agent-passport"]["major"] = 1
REGISTRY["repos"]["agent-passport"]["compat"] = {
    "manifest": "SPEC.md",
    "gate": "scripts/version-compatibility.sh",
}

# C23: the three price tables, declared the way the real estate.json declares
# them. Only the gateway's book is held to every current model.
REGISTRY["repos"]["tokenfuse"]["price_table"] = {
    "path": "contracts/tokenfuse-constants.json",
    "format": "tokenfuse-constants",
    "every_current_model": True,
}
REGISTRY["repos"]["verdryx"]["price_table"] = {
    "path": "verdryx/pricing.py",
    "format": "verdryx-pricebook",
    "every_current_model": False,
    "why": "fixture: a mirror C3 holds to the gateway's book",
}
REGISTRY["repos"]["costcrew"]["price_table"] = {
    "path": "internal/engines/prices.go",
    "format": "go-price-map",
    "every_current_model": False,
    "why": "fixture: prices only its own engine catalogue",
}

# C23's vendor pages, in the real pages' shapes and nothing more: the tables,
# the anchors, the tabs, the islands. The day the fixture pins as "today", so
# a dated price is in force or not by construction rather than by the calendar.
PRICE_TODAY = "2026-10-13"


def _ser(v):
    """Astro's prop serialisation: [0, value], [1, [items]], dicts by value."""
    if isinstance(v, list):
        return [1, [_ser(x) for x in v]]
    if isinstance(v, dict):
        return [0, {k: _ser(x) for k, x in v.items()}]
    return [0, v]


def _openai_island(tier: str, latest: int | None, rows: list, long_rows: list = ()) -> str:
    """The real island's shape: props with every row's short price, and the
    rendered table with a Long context column group for the latest rows."""
    import html as _html
    import json as _json

    props = {"tier": _ser(tier), "rows": _ser(rows)}
    if latest is not None:
        props["collapsedLatestRowCount"] = _ser(latest)
    body = "".join(
        "<tr><td>" + r[0] + "</td>" + "".join(f"<td>${x}</td>" for x in r[1:]) + "</tr>" for r in long_rows
    )
    return (
        f'<astro-island component-export="TextTokenPricingTables" props="{_html.escape(_json.dumps(props))}">'
        "<table><tr><th></th><th>Short context</th><th>Long context</th></tr>"
        "<tr><th>Model</th><th>Input</th><th>Cached input</th><th>Cache writes</th><th>Output</th>"
        "<th>Input</th><th>Cached input</th><th>Cache writes</th><th>Output</th></tr>"
        + body + "</table></astro-island>\n"
    )


def _openai_cyber(rows: list, long_rows: dict) -> str:
    """The shape OpenAI's page took on 2026-10-28: a second text-token island,
    also marked tier standard, for a model group. Its rendered columns are in a
    new order (Input, Output, Cached input, 30m write, 12h write), the data
    behind them is not, and the long prices come as `longContextRows`."""
    import html as _html
    import json as _json

    props = {
        "tier": _ser("standard"),
        "modelGroup": _ser("cyber"),
        "contextQueryParam": _ser("cyber-context-length"),
        "collapsedLatestRowCount": _ser(1),
        "rows": _ser(rows),
        "longContextRows": _ser(long_rows),
    }
    body = "".join(
        f"<tr><td><span>{r[0]}</span></td><td><span>${r[1]}</span></td><td><span>${r[4]}</span></td>"
        f"<td><span>${r[2]}</span></td><td><span>${r[3]}</span></td><td><span>${r[3] * 2}</span></td></tr>"
        for r in rows[:1]
    )
    return (
        f'<astro-island component-export="TextTokenPricingTables" props="{_html.escape(_json.dumps(props))}">'
        "<table><thead><tr><th colSpan=\"3\"></th><th colSpan=\"3\">Prompt caching</th></tr>"
        "<tr><th>Model</th><th>Input</th><th><span><span>Output</span></span></th><th>Cached input</th>"
        "<th><span><span>30m write</span></span></th><th><span><span>12h write</span></span></th></tr></thead>"
        "<tbody>" + body + "</tbody></table></astro-island>\n"
    )


def _openai_grouped() -> str:
    """The grouped short/long table, which is where the page states the
    threshold, in a tooltip."""
    import html as _html
    import json as _json

    heads = ["Model"] + [f"{s} context {c}" for s in ("Short", "Long") for c in ("input", "cached input", "cache writes", "output")]
    props = {
        "headings": heads,
        "headingGroups": [
            {"label": "", "colSpan": 1},
            {"label": {"__pricingTooltipHeading": {"label": "Short context", "tooltip": "\u2264272K input tokens"}}, "colSpan": 4},
            {"label": {"__pricingTooltipHeading": {"label": "Long context", "tooltip": ">272K input tokens"}}, "colSpan": 4},
        ],
        "groups": [{"model": "gpt-5.6-sol", "rows": [[4, 0.4, 5, 20, 8, 0.8, 10, 30]]}],
    }
    return f'<astro-island component-export="GroupedPricingTable" props="{_html.escape(_json.dumps({k: _ser(v) for k, v in props.items()}))}"></astro-island>\n'



def _vertex_rows(name: str, g: tuple, n: tuple) -> str:
    """One Gemini model, the real page's four-row shape: input and output, each
    on a Global and a Non-global row, cached input beside the input."""
    gi, go, gc = g
    ni, no, nc = n
    return (
        f"<tr><td>{name}</td><td>Input (text, image, video, audio)</td><td>Global</td>"
        f"<td>${gi}</td><td>${gi}</td><td>${gc}</td><td>${gc}</td></tr>\n"
        f"<tr><td></td><td></td><td>Non-global *</td><td>${ni}</td><td>${ni}</td><td>${nc}</td><td>${nc}</td></tr>\n"
        f"<tr><td></td><td>Text output (response and reasoning)</td><td>Global</td>"
        f"<td>${go}</td><td>${go}</td><td>N/A</td><td>N/A</td></tr>\n"
        f"<tr><td></td><td></td><td>Non-global *</td><td>${no}</td><td>${no}</td><td>N/A</td><td>N/A</td></tr>\n"
    )


_VERTEX_HEAD = (
    "<tr><th>Model</th><th>Type</th><th>Region</th><th>Price (/1M tokens) &lt;= 200K input tokens</th>"
    "<th>Price (/1M tokens) &gt; 200K input tokens</th><th>Price (/1M tokens) &lt;= 200K cached input tokens</th>"
    "<th>Price (/1M tokens) &gt; 200K cached input tokens</th></tr>\n"
)

PRICE_SOURCES = {
    "anthropic.html": """<html><body><h2>Model pricing</h2>
<table><thead>
<tr><th>Model</th><th colSpan="2">Base tokens</th><th colSpan="3">Prompt caching</th></tr>
<tr><th>Name</th><th>Input</th><th>Output</th><th>5m writes</th><th>1h writes</th><th>Hits and refreshes</th></tr>
</thead><tbody>
<tr><td><a>Claude Sonnet 5.5</a><span>The best combination of speed and intelligence</span></td><td>$2 <span>/ MTok</span></td><td>$10 / MTok</td><td>$2.50 / MTok</td><td>$4 / MTok</td><td>$0.10 / MTok</td></tr>
<tr><td rowSpan="2"><a>Claude Haiku 5.5</a></td><td>$0.10 / MTok<span>for prompts up to 100,000 tokens</span></td><td>$0.50 / MTok</td><td>$0.125 / MTok</td><td>$0.20 / MTok</td><td>$0.01 / MTok</td></tr>
<tr><td>$0.50 / MTok<span>for prompts over 100,000 tokens</span></td><td>$2.50 / MTok</td><td>$0.625 / MTok</td><td>$1 / MTok</td><td>$0.05 / MTok</td></tr>
</tbody><tbody>
<tr><th scope="rowgroup" colSpan="6" aria-label="Additional models">Additional models</th></tr>
<tr><td><a>Claude Haiku 3.5</a></td><td>$0.80 / MTok</td><td>$4 / MTok</td><td>$1 / MTok</td><td>$1.60 / MTok</td><td>$0.08 / MTok</td></tr>
</tbody></table>
<h2>Cloud platform pricing</h2>
<p>Regional and multi-region endpoints include a 10 percent premium over global endpoints.</p>
</body></html>
""",
    "openai.html": "<html><body>\n"
    + _openai_island("standard", 1, [["gpt-6-sol", 2, 0.2, 2.5, 10], ["gpt-4o", 2.5, 1.25, 10]],
                     [["gpt-6-sol", "2.00", "0.20", "2.50", "10.00", "20.00", "2.00", "25.00", "15.00"]])
    + _openai_island("batch", 1, [["gpt-6-sol", 1, 0.1, 1.25, 5], ["gpt-4o", 1.25, 0.625, 5]])
    # The cyber group: gpt-6-sol again at the same price (one model, one row),
    # a model only this table prices, and the long prices in the new prop.
    + _openai_cyber(
        [["gpt-6-sol", 2, 0.2, 2.5, 10], ["gpt-6-sol-cyber", 6, 0.6, 7.5, 30]],
        {
            "gpt-6-sol": {"input": 20, "cachedInput": 2, "cacheWrite": 25, "output": 15},
            "gpt-6-sol-cyber": {"input": "-", "cachedInput": "-", "cacheWrite": "-", "output": "-"},
        },
    )
    + _openai_grouped()
    + "</body></html>\n",
    "vertex.html": "<html><body><h1>Google models</h1><h2>Gemini 3</h2>\n"
    '<div role="tablist"><button role="tab" id="t0" track-metadata-eventdetail="Standard Model">Standard Model</button>'
    '<button role="tab" id="t1" track-metadata-eventdetail="Priority">Priority</button></div>\n'
    '<div role="tabpanel" aria-labelledby="t0"><div><table>\n'
    + _VERTEX_HEAD
    + _vertex_rows("Gemini 3.8 Flash* through December 31, 2026", ("0.75", "3.75", "0.075"), ("0.825", "4.125", "0.0825"))
    + _vertex_rows("Gemini 3.8 Flash Starting January 1, 2027", ("1.50", "7.50", "0.15"), ("1.65", "8.25", "0.165"))
    + _vertex_rows("Gemini 3.7 Flash * through December 31, 2026", ("0.75", "3.75", "0.075"), ("0.825", "4.125", "0.0825"))
    + _vertex_rows("Gemini 3.7 Flash starting January 1, 2027", ("1.50", "7.50", "0.15"), ("1.65", "8.25", "0.165"))
    # C23 served-by: the Gemini API reroutes gemini-2.5-pro to another model and
    # bills it at that model's rate, so the book's row is the replacement's, not
    # this one, and this price (tiered above 200K) must not be held against it.
    + "<tr><td>Gemini 2.5 Pro</td><td>Input (text, image, video, audio)</td><td>Global</td>"
    "<td>$1.25</td><td>$2.50</td><td>$0.125</td><td>$0.25</td></tr>\n"
    "<tr><td></td><td></td><td>Non-global *</td><td>$1.25</td><td>$2.50</td><td>$0.125</td><td>$0.25</td></tr>\n"
    "<tr><td></td><td>Text output (response and reasoning)</td><td>Global</td>"
    "<td>$10</td><td>$15</td><td>N/A</td><td>N/A</td></tr>\n"
    "<tr><td></td><td></td><td>Non-global *</td><td>$10</td><td>$15</td><td>N/A</td><td>N/A</td></tr>\n"
    + "</table></div></div>\n"
    '<div role="tabpanel" aria-labelledby="t1"><div><table>\n'
    + _VERTEX_HEAD
    + _vertex_rows("Gemini 3.8 Flash* through December 31, 2026", ("1.35", "6.75", "0.135"), ("1.485", "7.425", "0.1485"))
    + "</table></div></div>\n</body></html>\n",
    # Every provider OpenRouter routes kimi-k2 to: the row must equal one of
    # them exactly, never OpenRouter's one-price model list.
    "openrouter-endpoints/moonshotai/kimi-k2.json": """{"data": {"id": "moonshotai/kimi-k2", "endpoints": [
  {"provider_name": "Novita", "tag": "novita/fp8", "status": 0, "pricing": {"prompt": "0.00000057", "completion": "0.0000023"}},
  {"provider_name": "OtherCo", "tag": "otherco", "status": 0, "pricing": {"prompt": "0.0000006", "completion": "0.0000025"}}
]}}
""",
    "openrouter-endpoints/anthropic/claude-sonnet-5.5.json": """{"data": {"id": "anthropic/claude-sonnet-5.5", "endpoints": [
  {"provider_name": "Anthropic", "tag": "anthropic", "pricing": {"prompt": "0.000002", "completion": "0.00001", "input_cache_read": "0.0000001", "input_cache_write": "0.0000025", "input_cache_write_1h": "0.000004"}}
]}}
""",
    # The secondary signal asks OpenRouter for these two current models too.
    # Each answer carries the vendor's own row exactly as the fixture's vendor
    # page states it, so the secondary agrees, and a missing page cannot pass
    # silently as an unread one (it is a source outside the estate, exit 2).
    "openrouter-endpoints/anthropic/claude-haiku-5.5.json": """{"data": {"id": "anthropic/claude-haiku-5.5", "endpoints": [
  {"provider_name": "Anthropic", "tag": "anthropic", "pricing": {"prompt": "0.0000001", "completion": "0.0000005", "input_cache_read": "0.00000001", "input_cache_write": "0.000000125", "input_cache_write_1h": "0.0000002"}}
]}}
""",
    "openrouter-endpoints/openai/gpt-6-sol.json": """{"data": {"id": "openai/gpt-6-sol", "endpoints": [
  {"provider_name": "OpenAI", "tag": "openai", "pricing": {"prompt": "0.000002", "completion": "0.00001", "input_cache_read": "0.0000002", "input_cache_write": "0.0000025"}}
]}}
""",
}


#: C23's exceptions file for the fixture: each kind in use, so the baseline proves
#: an applied exception is printed and not red, and that a declared not-judged
#: row is counted apart from the comparisons and is not PARTIAL.
PRICE_EXCEPTIONS = {
    "exceptions": {
        "price-differs:tokenfuse:google/gemini-3.7-flash": {
            "price_from": "2027-01-01",
            "why": "fixture: the dearer of two dated rates, taken ahead of its date",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
        "price-differs:verdryx:google/gemini-3.7-flash": {
            "price_from": "2027-01-01",
            "why": "fixture: the mirror carries the gateway's choice",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
        # A row the vendor reroutes to another model, billed at that model's
        # rate: held to its replacement row, never to the page's own price.
        "served-by:tokenfuse:gemini-2.5-pro": {
            "replacement": "google/gemini-3.7-flash",
            "source": "https://example.invalid/deprecations",
            "since": "2026-10-01",
            "why": "fixture: the vendor serves this id with another model, at that model's rate",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
        "served-by:verdryx:gemini-2.5-pro": {
            "replacement": "google/gemini-3.7-flash",
            "source": "https://example.invalid/deprecations",
            "since": "2026-10-01",
            "why": "fixture: the mirror carries the gateway's row",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
        "fallback-below-current:tokenfuse:gpt-6-sol": {
            "why": "fixture: raising the fallback moves every unknown model's price",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
        "not-judged-cause:no-reader-aws-nova": {
            "rows": ["costcrew:bedrock/eu.amazon.nova-micro-v1:0"],
            "why": "fixture: no reader in this gate prices AWS's Nova list, so resolve() names no vendor for the id",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
        "not-judged-cause:family-name-not-on-page": {
            "rows": ["tokenfuse:claude-haiku", "verdryx:claude-haiku"],
            "why": "fixture: the vendor page names no model called claude-haiku",
            "recorded": "2026-10-13",
            "provenance": "fixture",
        },
    }
}
PRICE_EXCEPTIONS_FILE = "_price-exceptions.json"


def write_price_sources(directory) -> None:
    import pathlib as _pathlib

    for rel, body in PRICE_SOURCES.items():
        path = _pathlib.Path(directory) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    import json as _json

    (_pathlib.Path(directory).parent / PRICE_EXCEPTIONS_FILE).write_text(
        _json.dumps(PRICE_EXCEPTIONS, indent=2) + "\n", encoding="utf-8"
    )


# C25: the fixture's own posture expectations. The one entry is a deliberate
# divergence (the fixture's stack-up ships its broker scan as a warning), so the
# baseline exercises the excused path and must stay green with it.
POSTURE_EXPECTATIONS = {
    "comment": ["The fixture's own posture expectations. See selftest/fixture.py."],
    "divergences": {
        "broker-scan:stack-up": {
            "recorded": "2026-10-18",
            "provenance": "@claude",
            "why": "Fixture only: this launcher ships its broker's scan as a warning, so the excused path is exercised against a clean baseline.",
        },
    },
}


# ------------------------------------------------------------- C29, CBOM baseline
#
# A baseline file per fixture repository, in the shape scripts/cbom-baseline.py
# writes. Every repository gets one (an empty CBOM is a legal baseline). Five
# carry something, and each is the non-fault of one rule, so the green baseline
# is what proves the gate does not fire on them:
#
#   genaryx   a long-lived ECDSA with an ML-DSA-87 beside it: no debt, passes
#   tokenfuse a long-lived ECDSA with no partner and a debt id: accepted debt
#   trailryx  the same, with an ML-DSA identifier that is reserved and unused
#             (pq_signature_in_use false), and an ML-KEM-768 the record requires
#   catalog   a short-lived ECDSA: not a long-lived signature at all
#   wardryx   an RSA the code only verifies with
def _cbom_component(name: str, primitive: str, risk: str) -> dict:
    return {
        "type": "cryptographic-asset",
        "bom-ref": "crypto:" + name.lower(),
        "name": name,
        "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": {"primitive": primitive}},
        "properties": [{"name": "qryx:risk", "value": risk}, {"name": "qryx:occurrences", "value": "1"}],
    }


CBOM_BASELINE_COMPONENTS = {
    "genaryx": [
        _cbom_component("ECDSA", "signature", "quantum-vulnerable"),
        _cbom_component("ML-DSA-87", "signature", "none"),
    ],
    "tokenfuse": [_cbom_component("ECDSA", "signature", "quantum-vulnerable")],
    "trailryx": [
        _cbom_component("ECDSA", "signature", "quantum-vulnerable"),
        _cbom_component("ML-DSA-65", "signature", "none"),
        _cbom_component("ML-KEM-768", "kem", "none"),
    ],
    "catalog": [_cbom_component("ECDSA", "signature", "quantum-vulnerable")],
    "wardryx": [_cbom_component("RSA", "signature", "quantum-vulnerable")],
}

CBOM_BASELINE_CNSA = {
    "trailryx": [
        {"algorithm": "ML-KEM-768", "status": "non-compliant"},
        {"algorithm": "ML-DSA-65", "status": "non-compliant"},
    ],
    "genaryx": [{"algorithm": "ML-DSA-87", "status": "compliant"}],
}


def cbom_baseline_docs() -> dict:
    out = {}
    for repo in REGISTRY["repos"]:
        out[repo] = {
            "repo": repo,
            "source": {"ref": "origin/main", "commit": "0" * 40},
            "qryx": {"version": "fixture", "commit": ""},
            "cbom": {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": CBOM_BASELINE_COMPONENTS.get(repo)},
            "cnsa": {"assets": CBOM_BASELINE_CNSA.get(repo)},
        }
    return out


def _lt(lifetime: str, **kw) -> dict:
    return {"lifetime": lifetime, "role": "fixture", **kw}


CBOM_LIFETIMES = {
    "signatures": {
        "genaryx": {"ECDSA": _lt("long-lived", curve="P-256")},
        "tokenfuse": {"ECDSA": _lt("long-lived", curve="P-256", debt="plan B2")},
        "trailryx": {"ECDSA": _lt("long-lived", curve="P-384", pq_signature_in_use=False, debt="plan B1")},
        "catalog": {"ECDSA": _lt("short-lived", curve="P-256")},
        "wardryx": {"RSA": _lt("verify-only")},
    },
    "required_post_quantum": {
        "trailryx": [{"match": "ML-KEM", "role": "hybrid DEK wrap"}],
        "genaryx": [{"match": "ML-DSA", "role": "dual signature"}],
    },
}


def write_cbom_baseline(root) -> None:
    import json as _json
    import pathlib as _pathlib

    base = _pathlib.Path(root) / "_cbom-baseline"
    base.mkdir(parents=True, exist_ok=True)
    for repo, doc in cbom_baseline_docs().items():
        (base / f"{repo}.json").write_text(_json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    (_pathlib.Path(root) / "_cbom-lifetimes.json").write_text(
        _json.dumps(CBOM_LIFETIMES, indent=2) + "\n", encoding="utf-8"
    )
