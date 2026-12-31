"""Replay explicit, non-authoritative lifecycle evidence with the installed contracts."""
import base64
from pathlib import Path
from tempfile import gettempdir
from dataclasses import dataclass
from types import ModuleType

from . import consumer_actions, consumer_admission, consumer_contracts
from . import live_admission, live_preparation, pilot_actions
from .adapter import strict_json
from .contracts import ROOT, canonical_digest, require, timestamp
from .kernel import transaction_ref
from .live_preparation import revision_ref

FORMAT = "axiom-lifecycle-review/1"


@dataclass(frozen=True)
class ReviewProfile:
    name: str
    admission: ModuleType
    actions: ModuleType
    operating: dict
    binding: dict
    producer: dict
    request_type: str


def load_profile(name):
    """Select trusted local contracts. Never evaluate policy from a caller-selected profile."""
    if name == "grs-002":
        prepared = live_preparation.validate_preparation()
        return ReviewProfile(name, live_admission, pilot_actions, live_admission.load_operating(),
                             prepared["binding"], prepared["profile"], "lifecycle-pilot-action")
    require(name == "operation-readiness", "Unsupported lifecycle profile")
    operating, binding = consumer_contracts.load_model()
    return ReviewProfile(name, consumer_admission, consumer_actions, operating,
                         binding, operating, "consumer-lifecycle-action")


def _pin(profile, encoded):
    require(type(encoded) is dict and 0 < len(encoded) <= 128, "Invalid capture inventory")
    require(all(type(v) is str for v in encoded.values()) and
            sum(map(len, encoded.values())) <= 2 * profile.admission.MAX_CAPTURE_BYTES,
            "Unsupported capture size")
    # Pin before replay_embedded reads producer paths or passes a rule to OPA.
    temp = Path(gettempdir()).resolve()
    require(not any(p.samefile(ROOT) for p in (temp, *temp.parents)),
            "Use a temporary directory outside the installation")

    def read(name):
        return strict_json(base64.b64decode(encoded[name], validate=True))

    supplied = read("profile.json")
    require(canonical_digest(supplied) == canonical_digest(profile.producer),
            "Capture does not match the installed producer profile")


    common = {"profile.json", "preflight.json", "repository.json", "workflow.json", "run-before.json",
              "run-after.json", "artifact-before.json", "artifact-after.json", "artifact.zip"}
    source = profile.producer["source"]
    common.update("producer/" + path for path in source["reference_files"])
    if profile.name == "grs-002":
        common.add("report.json")
        artifacts = []
        total = None
        for number in range(1, 11):
            page = f"artifacts-page-{number}.json"
            common.add(page)
            listing = read(page)
            if total is None:
                total = listing["total_count"]
            require(type(total) is int and 0 < total <= 1000 and listing["total_count"] == total
                    and type(listing["artifacts"]) is list and 0 < len(listing["artifacts"]) <= 100,
                    "Invalid artifact listing")
            artifacts.extend(listing["artifacts"])
            if len(artifacts) >= total:
                break
        selected = [a for a in artifacts if a["name"] == source["artifact_name"]]
        require(len(artifacts) == total and selected == [read("artifact-before.json")],
                "Incomplete or ambiguous run artifact listing")
    else:
        common.update({"consumer-workflow.yml", "baseline-ref.json", "baseline-tag.json"})
    require(set(encoded) == common, "Unexpected or missing capture member")


def preflight(profile, encoded):
    _pin(profile, encoded)
    capture = profile.admission.replay_embedded(encoded)
    require(capture["profile_ref"] == revision_ref(profile.producer), "Producer revision differs")
    return capture


def _head(rows):
    return transaction_ref(rows[-1]) if rows else None


def review(profile, history):
    """Validate both chains, including each action's exact observation prefix."""
    require(type(history) is dict and set(history) == {"format", "profile", "receipts", "actions"}
            and history["format"] == FORMAT and history["profile"] == profile.name,
            "Wrong review format or scope")
    receipts, actions = history["receipts"], history["actions"]
    require(type(receipts) is list and receipts and type(actions) is list,
            "Explicit receipt and action history required")
    for row in receipts + actions:
        expected = canonical_digest({k: v for k, v in row.items() if k != "transaction_id"})
        require(row["transaction_id"] == "transaction:" + expected, "Transaction identity differs")
    for row in receipts:
        _pin(profile, row["capture"])
    verified = profile.actions.replay_actions(receipts, actions, profile.operating, profile.binding)
    state = profile.actions.state_at(receipts, verified)
    conflict = any(r["outcome"] == "quarantined" for r in receipts)
    failures = sum(r["outcome"] == "eligible_for_pilot" and r["criterion"]["status"] == "fail"
                   for r in receipts)
    finding = ("needs_clarification" if conflict else "no_finding" if not failures else
               "closed" if state["closure"] else "open")
    return {"scope": profile.operating["scope"], "revision": len(receipts) + len(verified),
            "receipt_head": _head(receipts), "action_head": _head(verified),
            "receipts": len(receipts), "actions": len(verified), "failures": failures,
            "finding_state": finding, "reopened": state["reopened"], "roles_active": state["roles_active"],
            "withdrawn": sorted(state["withdrawn"]),
            "active_decision": transaction_ref(state["decision"]) if state["decision"] else None,
            "active_closure": transaction_ref(state["closure"]) if state["closure"] and not conflict else None}


def prepare(profile, history, body, discussion, *, at):
    """Build a review request only. No statement, provider call or authority transition."""
    prior = review(profile, history)
    require(type(discussion) is int and discussion > 0, "Positive discussion number required")
    role = profile.actions.required_role({"body": body}, history["actions"])
    request = {
        "schema_version": "0.1.0", "request_type": profile.request_type,
        "environment": "live_pilot_validation",
        "repository_id": "joku-dev/devsecops-governance-framework", "scope": prior["scope"],
        "operating_profile_ref": revision_ref(profile.operating),
        "role_binding_ref": revision_ref(profile.binding), "created_at": at,
        "discussion_number": discussion, "required_role": role,
        "required_subject_id": profile.binding["assignments"][role],
        "expected_receipt_head": prior["receipt_head"], "expected_action_head": prior["action_head"],
        "expected_revision": prior["revision"], "body": body,
    }
    profile.actions.validate_context(request, profile.operating, profile.binding,
                                     history["receipts"], history["actions"], at=at)
    return request


def advance(profile, history, *, at, capture=None, snapshot=None):
    """Produce a new review candidate, never write an official ledger or refresh a stale capture."""
    require((capture is None) != (snapshot is None), "Supply exactly one capture or action snapshot")
    if history is None:
        require(capture is not None, "A new review must start with an observation")
        history = {"format": FORMAT, "profile": profile.name, "receipts": [], "actions": []}
    else:
        review(profile, history)
    receipts, actions = history["receipts"], history["actions"]
    if capture is not None:
        evidence = preflight(profile, capture)
        entry = profile.admission.prepare_receipt(evidence, capture, profile.operating, receipts,
                                                  recorded_at=at, expected_sequence=len(receipts))
        key = "receipts"
    else:
        entry = profile.actions.prepare_action(snapshot, profile.operating, profile.binding,
                                               receipts, actions, recorded_at=at, expected_sequence=len(actions))
        key = "actions"
    if entry is None:
        return history, "duplicate"
    if actions:
        require(timestamp(at) >= timestamp(actions[-1]["recorded_at"]), "Review clock regressed")
    candidate = {**history, key: [*history[key], entry]}
    review(profile, candidate)
    return candidate, entry["outcome"]
