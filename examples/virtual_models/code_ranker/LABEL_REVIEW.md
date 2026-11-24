# Cross-file relevance judgments for review

**0 of 24 labels carry a bound review record; the rest are proposals. No label counts as approved for training unless a review record says so.** This sheet contains 24 queries, four candidates per query, and 12/4/8 source-grouped train/development/test partitions. Source hashes and excerpts establish provenance only, not semantic relevance.

Manifest digest: `96b33e479649f521d655a5420046c706f8b029de14ef46b93ed3b60c3210c369`
Baseline digest: `c0250eca66a6bcedc8435cdac7366002c4cfd114102e2eaff674f803bb8e10b4`
Git HEAD: `787c96e041de2a07deb6559554b7006392a7ec05` (working tree dirty: true)
Index: 2264 files after benchmark-key exclusions.

## train

### train-01 — Which helper extracts lowercase lexical tokens from text?

- Proposed relevant candidate: **c001**
- Rationale (proposal): Proposed from the source-backed unit kosika/training.py::_tokens; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 159; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c004 [not top 8] → c001 [not top 8] → c002 [not top 8] → c003 [not top 8]

- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 1.00. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED relevant. Score 1.00. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 0.50. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.00. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-02 — Find the function that turns raw text into lowercase tokens.

- Proposed relevant candidate: **c001**
- Rationale (proposal): Proposed from the source-backed unit kosika/training.py::_tokens; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 1390; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c004 [not top 8] → c002 [not top 8] → c003 [not top 8] → c001 [not top 8]

- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 1.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 1.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED relevant. Score 0.50. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-03 — Where does tokenization lowercase its input string?

- Proposed relevant candidate: **c001**
- Rationale (proposal): Proposed from the source-backed unit kosika/training.py::_tokens; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: not ranked; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c003 [not top 8] → c004 [not top 8] → c002 [not top 8] → c001 [not top 8]

- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 0.00. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 0.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED relevant. Score 0.00. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-04 — Which event helper checks that normalized event fields are valid?

- Proposed relevant candidate: **c002**
- Rationale (proposal): Proposed from the source-backed unit kosika/events.py::validate_event; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 31; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c002 [not top 8] → c003 [not top 8] → c004 [not top 8] → c001 [not top 8]

- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED relevant. Score 2.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 0.00. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 0.00. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-05 — Find validation for an event object before it is accepted.

- Proposed relevant candidate: **c002**
- Rationale (proposal): Proposed from the source-backed unit kosika/events.py::validate_event; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 33; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c002 [not top 8] → c003 [not top 8] → c004 [not top 8] → c001 [not top 8]

- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED relevant. Score 1.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 1.00. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 0.00. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 0.00. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-06 — Where are event payloads checked against the event schema?

- Proposed relevant candidate: **c002**
- Rationale (proposal): Proposed from the source-backed unit kosika/events.py::validate_event; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 92; in the actual top eight: **no**
- Candidate files actually returned in top eight: kosika/schema.py
- Actual brief order, restricted to this four-file set: c003 [top 8] → c002 [not top 8] → c001 [not top 8] → c004 [not top 8]

- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 4.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED relevant. Score 1.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 1.00. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`
- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 0.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-07 — Which schema helper checks a JSON value against a requested type?

- Proposed relevant candidate: **c003**
- Rationale (proposal): Proposed from the source-backed unit kosika/schema.py::_type_matches; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 4; in the actual top eight: **yes**
- Candidate files actually returned in top eight: kosika/schema.py
- Actual brief order, restricted to this four-file set: c003 [top 8] → c002 [not top 8] → c001 [not top 8] → c004 [not top 8]

- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED relevant. Score 6.00. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 2.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 1.50. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`
- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 1.00. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-08 — Find the type matcher that rejects booleans as numbers.

- Proposed relevant candidate: **c003**
- Rationale (proposal): Proposed from the source-backed unit kosika/schema.py::_type_matches; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 531; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c004 [not top 8] → c002 [not top 8] → c003 [not top 8] → c001 [not top 8]

- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 0.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 0.50. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED relevant. Score 0.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 0.00. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-09 — Where are primitive JSON types checked for a schema?

- Proposed relevant candidate: **c003**
- Rationale (proposal): Proposed from the source-backed unit kosika/schema.py::_type_matches; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 1; in the actual top eight: **yes**
- Candidate files actually returned in top eight: kosika/schema.py
- Actual brief order, restricted to this four-file set: c003 [top 8] → c001 [not top 8] → c002 [not top 8] → c004 [not top 8]

- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED relevant. Score 5.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 1.50. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 1.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED distractor; review. Score 0.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-10 — Which scorer ranks project files against a coding task?

- Proposed relevant candidate: **c004**
- Rationale (proposal): Proposed from the source-backed unit kosika/coder_context.py::_score; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 48; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c004 [not top 8] → c001 [not top 8] → c002 [not top 8] → c003 [not top 8]

- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED relevant. Score 2.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 1.50. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 0.00. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.00. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-11 — Find the function that gives source files relevance scores.

- Proposed relevant candidate: **c004**
- Rationale (proposal): Proposed from the source-backed unit kosika/coder_context.py::_score; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 12; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c004 [not top 8] → c002 [not top 8] → c003 [not top 8] → c001 [not top 8]

- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED relevant. Score 4.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 0.50. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.50. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 0.50. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### train-12 — Where is each candidate file scored and given a reason?

- Proposed relevant candidate: **c004**
- Rationale (proposal): Proposed from the source-backed unit kosika/coder_context.py::_score; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 93; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c004 [not top 8] → c002 [not top 8] → c001 [not top 8] → c003 [not top 8]

- **c004** `kosika/coder_context.py :: _score` (lines 443–489) — PROPOSED relevant. Score 1.50. Source: `def _score( index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str] ) -> tuple[float, str]: """How much a file has to do with a task, and why, in a few words. The reasons are kept because a brief that says why a file was chosen is one a person can correct, while a bare list is a list to be trusted or not. They are also what a failed task is diagnosed from. """ score = 0.0 reasons: list[str] = [] # A file the task names is the file the task is about. Nothing else # outranks it, or a test of it would be offered first and the source # the work belongs in would be read second. if any(name == asked or name.endswith("/" + asked) for asked in named): score += 30 reasons.append("named in the task") for asked in named: if _stem(name) == _stem(asked) and name != asked: score += 7 reasons.append(f"goes with {asked}") name_words = set(_tokens(name.replace("/", " "))) shared = name_words & words if shared: score += 4 * len(shared) reasons.append("path says " + ", ".join(sorted(shared)[:3])) declared = set() for symbol in info.symbols: declared.update(_tokens(symbol.name)) declared_shared = declared & words if declared_shared: score += 3 * len(declared_shared) reasons.append("declares " + ", ".join(sorted(declared_shared)[:3])) head = index.heads.get(name, "") if head: inside = sum(1 for word in words if word in head) if inside: score += min(4, inside / 2) # A test of a file the task names is what will judge the change. if info.is_test and any(_stem(name) == _stem(asked) for asked in named): score += 5 reasons.append("tests what the task names") # A file the task names imports is usually the place a thing belongs. if any(asked in name for asked in named): score += 1 return score, "; ".join(reasons[:3])`
- **c002** `kosika/events.py :: validate_event` (lines 223–226) — PROPOSED distractor; review. Score 0.50. Source: `def validate_event(event: Mapping[str, Any]) -> dict[str, Any]: """Validate and return one normalized event as a JSON-compatible mapping.""" return EventEnvelope.from_dict(event).to_dict()`
- **c001** `kosika/training.py :: _tokens` (lines 139–140) — PROPOSED distractor; review. Score 0.50. Source: `def _tokens(text: str) -> list[str]: return _TOKEN.findall(text.lower())`
- **c003** `kosika/schema.py :: _type_matches` (lines 31–50) — PROPOSED distractor; review. Score 0.00. Source: `def _type_matches(value: Any, expected: str) -> bool: if expected == "object": return isinstance(value, dict) if expected == "array": return isinstance(value, list) if expected == "string": return isinstance(value, str) if expected == "number": return ( isinstance(value, (int, float)) and not isinstance(value, bool) and (not isinstance(value, float) or isfinite(value)) ) if expected == "integer": return isinstance(value, int) and not isinstance(value, bool) if expected == "boolean": return isinstance(value, bool) if expected == "null": return value is None return False`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

## dev

### dev-01 — Which helper computes the stable digest for an artifact?

- Proposed relevant candidate: **c005**
- Rationale (proposal): Proposed from the source-backed unit kosika/model_artifacts.py::_encode; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 24; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c008 [not top 8] → c005 [not top 8] → c006 [not top 8] → c007 [not top 8]

- **c008** `kosika/skills.py :: _tokens` (lines 317–318) — PROPOSED distractor; review. Score 3.50. Source: `def _tokens(value: str) -> tuple[str, ...]: return tuple(_TOKEN_RE.findall(value.lower()))`
- **c005** `kosika/model_artifacts.py :: _encode` (lines 40–47) — PROPOSED relevant. Score 1.00. Source: `def _encode(value: Any) -> bytes: return json.dumps( value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, ).encode("utf-8")`
- **c006** `kosika/trace_replay.py :: _same_json` (lines 19–22) — PROPOSED distractor; review. Score 0.00. Source: `def _same_json(left: Any, right: Any) -> bool: return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps( right, sort_keys=True, allow_nan=False )`
- **c007** `kosika/virtual_model.py :: _rank` (lines 653–679) — PROPOSED distractor; review. Score 0.00. Source: `def _rank(query: str, passages: tuple[Passage, ...]) -> list[tuple[float, Passage]]: asked = set(_WORD.findall(query.lower())) if not asked or not passages: return [] document_frequency: dict[str, int] = {} terms_by_passage: list[set[str]] = [] for passage in passages: terms = set(_WORD.findall(passage.text.lower())) terms_by_passage.append(terms) for term in terms: document_frequency[term] = document_frequency.get(term, 0) + 1 total = len(passages) ranked = [] for passage, terms in zip(passages, terms_by_passage): common = asked & terms if not common: continue numerator = sum(math.log1p(total / document_frequency[term]) for term in common) denominator = math.sqrt( sum( math.log1p(total / max(document_frequency.get(term, 0), 1)) ** 2 for term in asked ) ) ranked.append((numerator / (denominator or 1.0), passage)) ranked.sort(key=lambda item: (-item[0], item[1].source, item[1].start_line)) return ranked`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### dev-02 — Find the JSON comparison used when checking replay results.

- Proposed relevant candidate: **c006**
- Rationale (proposal): Proposed from the source-backed unit kosika/trace_replay.py::_same_json; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 424; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c007 [not top 8] → c005 [not top 8] → c006 [not top 8] → c008 [not top 8]

- **c007** `kosika/virtual_model.py :: _rank` (lines 653–679) — PROPOSED distractor; review. Score 1.50. Source: `def _rank(query: str, passages: tuple[Passage, ...]) -> list[tuple[float, Passage]]: asked = set(_WORD.findall(query.lower())) if not asked or not passages: return [] document_frequency: dict[str, int] = {} terms_by_passage: list[set[str]] = [] for passage in passages: terms = set(_WORD.findall(passage.text.lower())) terms_by_passage.append(terms) for term in terms: document_frequency[term] = document_frequency.get(term, 0) + 1 total = len(passages) ranked = [] for passage, terms in zip(passages, terms_by_passage): common = asked & terms if not common: continue numerator = sum(math.log1p(total / document_frequency[term]) for term in common) denominator = math.sqrt( sum( math.log1p(total / max(document_frequency.get(term, 0), 1)) ** 2 for term in asked ) ) ranked.append((numerator / (denominator or 1.0), passage)) ranked.sort(key=lambda item: (-item[0], item[1].source, item[1].start_line)) return ranked`
- **c005** `kosika/model_artifacts.py :: _encode` (lines 40–47) — PROPOSED distractor; review. Score 1.00. Source: `def _encode(value: Any) -> bytes: return json.dumps( value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, ).encode("utf-8")`
- **c006** `kosika/trace_replay.py :: _same_json` (lines 19–22) — PROPOSED relevant. Score 1.00. Source: `def _same_json(left: Any, right: Any) -> bool: return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps( right, sort_keys=True, allow_nan=False )`
- **c008** `kosika/skills.py :: _tokens` (lines 317–318) — PROPOSED distractor; review. Score 0.50. Source: `def _tokens(value: str) -> tuple[str, ...]: return tuple(_TOKEN_RE.findall(value.lower()))`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### dev-03 — Which function ranks passages by relevance to a query?

- Proposed relevant candidate: **c007**
- Rationale (proposal): Proposed from the source-backed unit kosika/virtual_model.py::_rank; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 369; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c005 [not top 8] → c007 [not top 8] → c008 [not top 8] → c006 [not top 8]

- **c005** `kosika/model_artifacts.py :: _encode` (lines 40–47) — PROPOSED distractor; review. Score 0.50. Source: `def _encode(value: Any) -> bytes: return json.dumps( value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, ).encode("utf-8")`
- **c007** `kosika/virtual_model.py :: _rank` (lines 653–679) — PROPOSED relevant. Score 0.50. Source: `def _rank(query: str, passages: tuple[Passage, ...]) -> list[tuple[float, Passage]]: asked = set(_WORD.findall(query.lower())) if not asked or not passages: return [] document_frequency: dict[str, int] = {} terms_by_passage: list[set[str]] = [] for passage in passages: terms = set(_WORD.findall(passage.text.lower())) terms_by_passage.append(terms) for term in terms: document_frequency[term] = document_frequency.get(term, 0) + 1 total = len(passages) ranked = [] for passage, terms in zip(passages, terms_by_passage): common = asked & terms if not common: continue numerator = sum(math.log1p(total / document_frequency[term]) for term in common) denominator = math.sqrt( sum( math.log1p(total / max(document_frequency.get(term, 0), 1)) ** 2 for term in asked ) ) ranked.append((numerator / (denominator or 1.0), passage)) ranked.sort(key=lambda item: (-item[0], item[1].source, item[1].start_line)) return ranked`
- **c008** `kosika/skills.py :: _tokens` (lines 317–318) — PROPOSED distractor; review. Score 0.00. Source: `def _tokens(value: str) -> tuple[str, ...]: return tuple(_TOKEN_RE.findall(value.lower()))`
- **c006** `kosika/trace_replay.py :: _same_json` (lines 19–22) — PROPOSED distractor; review. Score 0.00. Source: `def _same_json(left: Any, right: Any) -> bool: return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps( right, sort_keys=True, allow_nan=False )`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### dev-04 — Find the token helper used to match a skill request.

- Proposed relevant candidate: **c008**
- Rationale (proposal): Proposed from the source-backed unit kosika/skills.py::_tokens; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 52; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c008 [not top 8] → c007 [not top 8] → c005 [not top 8] → c006 [not top 8]

- **c008** `kosika/skills.py :: _tokens` (lines 317–318) — PROPOSED relevant. Score 2.00. Source: `def _tokens(value: str) -> tuple[str, ...]: return tuple(_TOKEN_RE.findall(value.lower()))`
- **c007** `kosika/virtual_model.py :: _rank` (lines 653–679) — PROPOSED distractor; review. Score 0.50. Source: `def _rank(query: str, passages: tuple[Passage, ...]) -> list[tuple[float, Passage]]: asked = set(_WORD.findall(query.lower())) if not asked or not passages: return [] document_frequency: dict[str, int] = {} terms_by_passage: list[set[str]] = [] for passage in passages: terms = set(_WORD.findall(passage.text.lower())) terms_by_passage.append(terms) for term in terms: document_frequency[term] = document_frequency.get(term, 0) + 1 total = len(passages) ranked = [] for passage, terms in zip(passages, terms_by_passage): common = asked & terms if not common: continue numerator = sum(math.log1p(total / document_frequency[term]) for term in common) denominator = math.sqrt( sum( math.log1p(total / max(document_frequency.get(term, 0), 1)) ** 2 for term in asked ) ) ranked.append((numerator / (denominator or 1.0), passage)) ranked.sort(key=lambda item: (-item[0], item[1].source, item[1].start_line)) return ranked`
- **c005** `kosika/model_artifacts.py :: _encode` (lines 40–47) — PROPOSED distractor; review. Score 0.00. Source: `def _encode(value: Any) -> bytes: return json.dumps( value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, ).encode("utf-8")`
- **c006** `kosika/trace_replay.py :: _same_json` (lines 19–22) — PROPOSED distractor; review. Score 0.00. Source: `def _same_json(left: Any, right: Any) -> bool: return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps( right, sort_keys=True, allow_nan=False )`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

## test

### test-01 — Which helper places runnable workflow names in execution order?

- Proposed relevant candidate: **c009**
- Rationale (proposal): Proposed from the source-backed unit kosika/runtime.py::_in_order; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 111; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c010 [not top 8] → c009 [not top 8] → c012 [not top 8] → c011 [not top 8]

- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED distractor; review. Score 1.50. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED relevant. Score 1.50. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED distractor; review. Score 1.00. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`
- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED distractor; review. Score 0.00. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-02 — Find the runtime function that orders inline workflow calls.

- Proposed relevant candidate: **c009**
- Rationale (proposal): Proposed from the source-backed unit kosika/runtime.py::_in_order; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 5; in the actual top eight: **yes**
- Candidate files actually returned in top eight: kosika/runtime.py
- Actual brief order, restricted to this four-file set: c009 [top 8] → c010 [not top 8] → c011 [not top 8] → c012 [not top 8]

- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED relevant. Score 5.50. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`
- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED distractor; review. Score 1.00. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED distractor; review. Score 0.50. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED distractor; review. Score 0.50. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-03 — Which checker helper determines the type of a literal expression?

- Proposed relevant candidate: **c010**
- Rationale (proposal): Proposed from the source-backed unit kosika/checker.py::_literal_type; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 3; in the actual top eight: **yes**
- Candidate files actually returned in top eight: kosika/checker.py
- Actual brief order, restricted to this four-file set: c010 [top 8] → c009 [not top 8] → c011 [not top 8] → c012 [not top 8]

- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED relevant. Score 5.50. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED distractor; review. Score 2.00. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`
- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED distractor; review. Score 0.00. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED distractor; review. Score 0.00. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-04 — Find where an integer, boolean, or text literal gets its type.

- Proposed relevant candidate: **c010**
- Rationale (proposal): Proposed from the source-backed unit kosika/checker.py::_literal_type; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 121; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c010 [not top 8] → c012 [not top 8] → c009 [not top 8] → c011 [not top 8]

- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED relevant. Score 1.50. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED distractor; review. Score 1.00. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`
- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED distractor; review. Score 1.00. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`
- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED distractor; review. Score 0.50. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-05 — Which trace helper constructs the recorded tool message?

- Proposed relevant candidate: **c011**
- Rationale (proposal): Proposed from the source-backed unit kosika/agent_trace.py::_tool_message; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 49; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c011 [not top 8] → c010 [not top 8] → c012 [not top 8] → c009 [not top 8]

- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED relevant. Score 1.50. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`
- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED distractor; review. Score 0.50. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED distractor; review. Score 0.50. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`
- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED distractor; review. Score 0.50. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-06 — Find the function that turns a tool result into a replay message.

- Proposed relevant candidate: **c011**
- Rationale (proposal): Proposed from the source-backed unit kosika/agent_trace.py::_tool_message; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 70; in the actual top eight: **no**
- Candidate files actually returned in top eight: kosika/runtime.py
- Actual brief order, restricted to this four-file set: c009 [top 8] → c011 [not top 8] → c010 [not top 8] → c012 [not top 8]

- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED distractor; review. Score 7.50. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`
- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED relevant. Score 2.00. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`
- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED distractor; review. Score 1.00. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED distractor; review. Score 0.50. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-07 — Which project helper removes comments from a line of source?

- Proposed relevant candidate: **c012**
- Rationale (proposal): Proposed from the source-backed unit kosika/project.py::_strip_comment; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 2; in the actual top eight: **yes**
- Candidate files actually returned in top eight: kosika/project.py
- Actual brief order, restricted to this four-file set: c012 [top 8] → c011 [not top 8] → c010 [not top 8] → c009 [not top 8]

- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED relevant. Score 8.00. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`
- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED distractor; review. Score 0.50. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`
- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED distractor; review. Score 0.00. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED distractor; review. Score 0.00. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

### test-08 — Find the line parser that strips comments outside quotes.

- Proposed relevant candidate: **c012**
- Rationale (proposal): Proposed from the source-backed unit kosika/project.py::_strip_comment; reviewer should confirm relevance and whether other candidates are also relevant.
- Label status: **PROPOSED**
- Actual coder-context target rank: 619; in the actual top eight: **no**
- Candidate files actually returned in top eight: none
- Actual brief order, restricted to this four-file set: c011 [not top 8] → c012 [not top 8] → c010 [not top 8] → c009 [not top 8]

- **c011** `kosika/agent_trace.py :: _tool_message` (lines 55–62) — PROPOSED distractor; review. Score 0.50. Source: `def _tool_message(call: dict[str, Any], result: Any) -> dict[str, Any]: return { "role": "tool", "name": call["name"], "tool_call_id": call["id"], "content": json.dumps(result, sort_keys=True, allow_nan=False), "tool_calls": [], }`
- **c012** `kosika/project.py :: _strip_comment` (lines 287–299) — PROPOSED relevant. Score 0.50. Source: `def _strip_comment(line: str) -> str: """The line without a '#' comment, leaving one inside a string alone.""" quote = "" for at, char in enumerate(line): if quote: if char == quote: quote = "" elif char in "\"'": quote = char elif char == "#": return line[:at] return line`
- **c010** `kosika/checker.py :: _literal_type` (lines 436–445) — PROPOSED distractor; review. Score 0.00. Source: `def _literal_type(value: object) -> str: if value is None: return "Null" if isinstance(value, bool): return "Bool" if isinstance(value, str): return "Text" if isinstance(value, (int, float)): return "Number" raise CheckError(f"Unsupported literal value {value!r}")`
- **c009** `kosika/runtime.py :: _in_order` (lines 140–150) — PROPOSED distractor; review. Score 0.00. Source: `def _in_order(thing: Any) -> bool: """True for a model or tool whose answers come in a fixed order, as a scripted one's do. It is never asked from two places at once.""" for _ in range(6): if thing is None: return False if getattr(thing, "ordered", False): return True thing = getattr(thing, "provider", None) return False`

Please review: Is the proposed relevant unit genuinely useful for this task? Could a distractor also be relevant? Is an important file missing? Does the query sound like a real developer request, rather than one written to reveal the expected symbol?

## Review boundary

Approving these judgments needs a separate explicit verification record bound to the task and its sources; editing this sheet approves nothing. Training stays refused while any training label is PROPOSED.
