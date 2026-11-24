package main

// The journal: what a run has done, kept on disk so that a run paused for
// an approval can begin again without doing anything twice; and the
// approvals given, each for one action, used once. It follows
// kosika/durable.py and kosika/approval_ledger.py, but is this engine's
// own: two JSON files beside each other, written whole each time, in place
// of the reference's SQLite. A journal or an approval from one engine does
// not serve the other, since each names a run by its own plan hash.

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// An approvalRecord is a person's yes to one action of one plan.
type approvalRecord struct {
	planHash, actionHash, approvedBy, reason string
}

// approvalPending ends a run that has reached an action no one approved.
// It is not a failure: the run waits, and begins again once approved.
type approvalPending struct{ request *Record }

type journal struct {
	path, bindingID string
	approvals       []approvalRecord
	planHash        string
	lockPath        string
}

func digest(v Value) string {
	sum := sha256.Sum256([]byte(canonicalJSON(v)))
	return hex.EncodeToString(sum[:])
}

func stopRun(code, format string, args ...any) {
	panic(&budgetError{fmt.Sprintf(format, args...), code})
}

func openJournal(path, bindingID string, approvals []approvalRecord) *journal {
	return &journal{path: path, bindingID: bindingID, approvals: approvals, lockPath: path + ".lock"}
}

// lockStaleAfter is the time a lock that names no process is given: enough
// that a run between making its lock and writing its id is not taken over,
// and short enough that a lock left before ids were written clears itself.
const lockStaleAfter = 30 * time.Second

// lock claims the journal for this process. A second run of the same
// journal at the same time is refused, and so is one whose lock names a
// process that is still running. A lock left by a run that is gone is taken
// over, since a run killed mid-way cannot remove its own.
func (j *journal) lock() {
	// The journal's folder is made when it is first used, as the
	// reference makes it.
	_ = os.MkdirAll(filepath.Dir(j.lockPath), 0o755)
	recovered := false
	for {
		file, err := os.OpenFile(j.lockPath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
		if err == nil {
			// The id is what a later run asks after: a lock whose process
			// is gone was left by a run that was killed.
			if _, err := fmt.Fprintf(file, "%d\n", os.Getpid()); err != nil {
				file.Close()
				os.Remove(j.lockPath)
				stopRun("journal_invalid", "Cannot write lock %s: %v", j.lockPath, err)
			}
			file.Close()
			return
		}
		if recovered || !j.staleLock() {
			stopRun("run_busy", "Another process owns this run journal")
		}
		// Its run is gone: clear the lock and try once more, in case
		// another run takes it in between.
		_ = os.Remove(j.lockPath)
		recovered = true
	}
}

// staleLock says whether the lock was left by a run that is no longer
// running: one whose process is gone, or one old enough that no run could
// still be writing its id.
func (j *journal) staleLock() bool {
	raw, err := os.ReadFile(j.lockPath)
	if err != nil {
		// It went away between the failed creation and this read.
		return true
	}
	if pid, err := strconv.Atoi(strings.TrimSpace(string(raw))); err == nil {
		return !processAlive(pid)
	}
	info, err := os.Stat(j.lockPath)
	return err != nil || time.Since(info.ModTime()) > lockStaleAfter
}

func (j *journal) unlock() { os.Remove(j.lockPath) }

// readJSONFile reads a journal or an approvals ledger. Only a file that is
// not there is empty: one that exists but cannot be read or parsed stops the
// run, since replacing it would forget the steps it records or let an
// approval be claimed twice. The second result says whether it was there.
func readJSONFile(path string) (*Record, bool) {
	raw, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return newRecord(), false
		}
		stopRun("journal_invalid", "Cannot read %s: %v", path, err)
	}
	value, problem := parseStrictJSON(string(raw))
	record, ok := value.(*Record)
	if problem != "" || !ok {
		stopRun("journal_invalid", "%s is not readable", path)
	}
	return record, true
}

// writeJSONFile writes a journal or approvals ledger whole, under a
// temporary name, and puts the bytes on disk before the rename that makes
// them the record. A machine that stops in between is left with either the
// old record or the new one, never a shortened one, and a claim that was
// made is not lost after the tool it approves has run.
func writeJSONFile(path string, record *Record) {
	temporary := path + ".writing"
	file, err := os.OpenFile(temporary, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0o644)
	if err != nil {
		stopRun("journal_invalid", "Cannot write journal %s: %v", path, err)
	}
	_, err = file.WriteString(pyJSON(record, true) + "\n")
	if err == nil {
		err = file.Sync()
	}
	if closeErr := file.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		os.Remove(temporary)
		stopRun("journal_invalid", "Cannot write journal %s: %v", path, err)
	}
	if err := os.Rename(temporary, path); err != nil {
		stopRun("journal_invalid", "Cannot write journal %s: %v", path, err)
	}
	// The rename must be on disk too, or the record it replaced could come
	// back; Windows will not sync a folder, where its file system keeps it.
	if folder, err := os.Open(filepath.Dir(path)); err == nil {
		_ = folder.Sync()
		folder.Close()
	}
}

func (j *journal) data() *Record {
	data, exists := readJSONFile(j.path)
	steps, ok := data.Fields["steps"].(*Record)
	if !ok {
		// Every journal this engine writes keeps its steps. One that lost
		// them was cut short by something else, and starting again would
		// repeat steps it already ran.
		if exists {
			stopRun("journal_invalid", "Journal %s has no step records", j.path)
		}
		steps = newRecord()
		data.set("steps", steps)
	}
	return data
}

// bind names the run this journal is for: its program, workflow, inputs
// and the host's binding. A journal of another run is refused.
func (j *journal) bind(plan Value) {
	payload := newRecord()
	payload.set("plan", plan)
	payload.set("binding_id", j.bindingID)
	j.planHash = digest(payload)
	data := j.data()
	if existing, has := data.Fields["plan"]; has && existing != j.planHash {
		stopRun("plan_mismatch", "Journal belongs to a different program, input or binding configuration")
	}
	data.set("plan", j.planHash)
	writeJSONFile(j.path, data)
	// A run stopped between a step's answer and the ledger's record of it
	// left the claim open; the answer says the step was done, so it is
	// closed here.
	j.settle(data)
}

// settle closes approvals whose step is recorded as completed: a run that
// stopped after writing the answer but before closing the ledger leaves them
// claimed although their effect happened.
func (j *journal) settle(data *Record) {
	steps, ok := data.Fields["steps"].(*Record)
	if !ok {
		return
	}
	for _, key := range steps.Keys {
		entry, ok := steps.Fields[key].(*Record)
		if !ok || entry.Fields["state"] != "completed" {
			continue
		}
		payload, _ := entry.Fields["payload"].(*Record)
		if payload == nil {
			continue
		}
		action, _ := payload.Fields["action"].(string)
		events, _ := payload.Fields["events"].([]Value)
		if action == "" || len(events) == 0 {
			continue
		}
		ledger, _ := readJSONFile(j.ledgerPath())
		claim, _ := ledger.Fields[action].(*Record)
		if claim == nil || claim.Fields["state"] != "claimed" {
			continue
		}
		last, ok := events[len(events)-1].(*Record)
		if !ok {
			continue
		}
		j.finish(action, last.Fields["result"])
	}
}

func scopeKey(scope []string) string {
	parts := make([]Value, len(scope))
	for i, part := range scope {
		parts[i] = part
	}
	return pyJSON(parts, false)
}

func (j *journal) save(scope []string, state string, payload Value) {
	data := j.data()
	entry := newRecord()
	entry.set("state", state)
	entry.set("payload", payload)
	data.Fields["steps"].(*Record).set(scopeKey(scope), entry)
	writeJSONFile(j.path, data)
}

// cached gives a step's events when it completed in an earlier attempt, and
// the reason its model could not answer when its `otherwise` ran.
func (j *journal) cached(scope []string, arguments *Record) (Value, []Value) {
	saved, ok := j.data().Fields["steps"].(*Record).Fields[scopeKey(scope)].(*Record)
	if !ok || saved.Fields["state"] == "pending" {
		return nil, nil
	}
	if saved.Fields["state"] != "completed" {
		stopRun("uncertain_outcome", "Step %s was interrupted and its outcome is unknown; it will not be repeated. Reconcile it with `kosika-native reconcile JOURNAL --step %s` if the call did not take effect", strings.Join(scope, "/"), strings.Join(scope, "/"))
	}
	// What the step was asked is kept beside its events: a call event
	// records what the source wrote, not what the arguments came to.
	var events []Value
	var asked Value
	if kept, isRecord := saved.Fields["payload"].(*Record); isRecord {
		events, _ = kept.Fields["events"].([]Value)
		asked = kept.Fields["arguments"]
	} else {
		// A journal kept before the arguments were saved with the events.
		events, _ = saved.Fields["payload"].([]Value)
	}
	// A step whose model could not answer keeps its reason before its own
	// four events, so a resumed run says why it fell back.
	var fellBack Value
	if len(events) == 5 {
		if reason, isRecord := events[0].(*Record); isRecord && entry(reason, "event") == "step_fell_back" {
			next, _ := events[1].(*Record)
			checkFellBack(reason, next)
			fellBack, events = reason, events[1:]
		}
	}
	if len(events) != 4 {
		stopRun("checkpoint_mismatch", "Cached step events are not a step")
	}
	if asked != nil && digest(asked) != digest(arguments) {
		// The step was completed for a different ask, so this is not its
		// answer: it runs and keeps its own instead of replaying an older one.
		return nil, nil
	}
	return fellBack, events
}

// start notes that a step begins. A step that changes the world begins
// only with an approval of exactly this action, claimed here, once.
func (j *journal) start(scope []string, tool string, arguments *Record) string {
	started := newRecord()
	started.set("arguments", arguments)
	if tool == "" {
		j.save(scope, "started", started)
		return ""
	}
	named := make([]Value, 0, len(scope)+1)
	for _, part := range scope {
		named = append(named, part)
	}
	named = append(named, tool)
	payload := newRecord()
	payload.set("plan_hash", j.planHash)
	payload.set("tool", pyJSON(named, false))
	payload.set("arguments", arguments)
	action := digest(payload)
	var approval *approvalRecord
	for i := range j.approvals {
		given := &j.approvals[i]
		if given.planHash == j.planHash && given.actionHash == action && strings.TrimSpace(given.approvedBy) != "" {
			approval = given
			break
		}
	}
	if approval == nil {
		steps := make([]Value, len(scope))
		for i, part := range scope {
			steps[i] = part
		}
		request := newRecord()
		request.set("plan_hash", j.planHash)
		request.set("action_hash", action)
		request.set("tool", tool)
		request.set("arguments", arguments)
		request.set("step", steps)
		j.save(scope, "pending", request)
		panic(&approvalPending{request})
	}
	// What the step's approval is for, so a person reconciling an
	// interrupted step can void exactly that claim.
	started.set("action", action)
	started.set("tool", tool)
	// The step is written down before its claim is committed: a machine
	// that stops between the two leaves a started step that can be
	// reconciled, not an approval used for a step the journal never began.
	j.save(scope, "started", started)
	j.claim(action, approval.approvedBy, tool)
	return action
}

// recover marks a failed step that changed nothing as not begun, when its
// fallback takes over.
func (j *journal) recover(scope []string) {
	payload := newRecord()
	payload.set("recovered", true)
	j.save(scope, "pending", payload)
}

// reconcile makes an interrupted step runnable again, when a person says its
// call did not take effect. An approval claim it used is voided, so the next
// run can ask for and claim that action again; a claim recorded as failed is
// voided too, since it could never be claimed again otherwise. One whose
// approval already succeeded cannot be retried, since its effect is known to
// have happened. A step from a journal that did not record its action has its
// claim found by the digest it makes; when the plan has claims and none
// matches, the step is left started, since which claim it used cannot be told.
func (j *journal) reconcile(scope []string) (voided, problem string) {
	data := j.data()
	entry, ok := data.Fields["steps"].(*Record).Fields[scopeKey(scope)].(*Record)
	if !ok {
		return "", fmt.Sprintf("Journal %s has no step %s", j.path, strings.Join(scope, "/"))
	}
	if state, _ := entry.Fields["state"].(string); state != "started" {
		return "", fmt.Sprintf("Step %s is %s, not started; there is nothing to reconcile", strings.Join(scope, "/"), state)
	}
	payload, _ := entry.Fields["payload"].(*Record)
	action, tool := "", ""
	var arguments Value
	if payload != nil {
		action, _ = payload.Fields["action"].(string)
		tool, _ = payload.Fields["tool"].(string)
		arguments = payload.Fields["arguments"]
	}
	ledger, _ := readJSONFile(j.ledgerPath())
	if action == "" && len(ledger.Keys) > 0 {
		// A journal kept before steps recorded their action leaves only
		// the arguments: find the claim by the digest such a step makes,
		// so the next run does not find its approval already used. When
		// the plan has claims and none is this step's, it may have used
		// one of them: leave it started rather than guess.
		planHash, _ := data.Fields["plan"].(string)
		var planClaims bool
		action, tool, planClaims = claimOfStep(ledger, planHash, scope, arguments)
		if action == "" && planClaims {
			return "", fmt.Sprintf("Step %s was started by a run that did not record its action, and no claim in %s matches it; it is left started, since which claim it used cannot be told", strings.Join(scope, "/"), j.ledgerPath())
		}
	}
	if action != "" {
		if used, has := ledger.Fields[action]; has {
			claim, isRecord := used.(*Record)
			if !isRecord {
				return "", fmt.Sprintf("Approval ledger %s has an invalid entry", j.ledgerPath())
			}
			switch claim.Fields["state"] {
			case "succeeded":
				return "", fmt.Sprintf("The approval for tool %s already succeeded; its effect happened, so the step cannot be made runnable again", tool)
			case "claimed", "failed":
				claim.set("state", "void")
				claim.set("voided_at", timestamp())
				writeJSONFile(j.ledgerPath(), ledger)
				voided = tool
			}
		}
	}
	restarted := newRecord()
	restarted.set("reconciled", true)
	j.save(scope, "pending", restarted)
	return voided, ""
}

// claimOfStep names the approval claim a step used, for a journal kept before
// steps recorded their action: the claim whose tool, with the step's name and
// arguments, makes the action the step would have claimed. The third result
// says whether the plan has claims at all, so a step that matches none can be
// told from one that took no approval.
func claimOfStep(ledger *Record, planHash string, scope []string, arguments Value) (action, tool string, planClaims bool) {
	for _, key := range ledger.Keys {
		claim, ok := ledger.Fields[key].(*Record)
		if !ok || claim.Fields["plan_hash"] != planHash {
			continue
		}
		planClaims = true
		name, _ := claim.Fields["tool"].(string)
		if name == "" {
			continue
		}
		named := make([]Value, 0, len(scope)+1)
		for _, part := range scope {
			named = append(named, part)
		}
		named = append(named, name)
		payload := newRecord()
		payload.set("plan_hash", planHash)
		payload.set("tool", pyJSON(named, false))
		payload.set("arguments", arguments)
		if digest(payload) == key {
			return key, name, true
		}
	}
	return "", "", planClaims
}

func (j *journal) complete(scope []string, events []Value, action string, arguments *Record) {
	kept := newRecord()
	if arguments != nil {
		kept.set("arguments", arguments)
	}
	kept.set("events", events)
	if action != "" {
		// What the step's approval was for, so a run stopped before the
		// ledger is closed can close it from this record.
		kept.set("action", action)
	}
	// The answer is written down before the ledger calls it done: a machine
	// that stops between the two leaves a step whose answer is known, not
	// one whose outcome is uncertain.
	j.save(scope, "completed", kept)
	if action != "" {
		j.finish(action, events[len(events)-1].(*Record).Fields["result"])
	}
}

func (j *journal) ledgerPath() string { return j.path + ".approvals.json" }

// claim uses an approval: the same one can never be used twice. A claim a
// person voided through reconcile was never acted on, so it may be claimed
// again.
func (j *journal) claim(action, approvedBy, tool string) {
	ledger, _ := readJSONFile(j.ledgerPath())
	if used, has := ledger.Fields[action]; has {
		claim, isRecord := used.(*Record)
		if !isRecord || claim.Fields["state"] != "void" {
			runFail(fmt.Sprintf("Approval for action %s was already claimed", action))
		}
	}
	entry := newRecord()
	entry.set("plan_hash", j.planHash)
	entry.set("approved_by", approvedBy)
	entry.set("tool", tool)
	entry.set("state", "claimed")
	entry.set("claimed_at", timestamp())
	ledger.set(action, entry)
	writeJSONFile(j.ledgerPath(), ledger)
}

func (j *journal) finish(action string, result Value) {
	ledger, _ := readJSONFile(j.ledgerPath())
	entry, ok := ledger.Fields[action].(*Record)
	if !ok || entry.Fields["state"] != "claimed" {
		runFail(fmt.Sprintf("Approval for action %s has no open claim", action))
	}
	sum := sha256.Sum256([]byte(canonicalJSON(result)))
	entry.set("state", "succeeded")
	entry.set("outcome_hash", hex.EncodeToString(sum[:]))
	entry.set("finished_at", time.Now().UTC().Format("2006-01-02T15:04:05.000000+00:00"))
	writeJSONFile(j.ledgerPath(), ledger)
}

// readApproval reads an approval record file, as the reference's
// --approval-record does.
func readApproval(path string) (approvalRecord, string) {
	value, problem := parseStrictJSON(read(path))
	record, ok := value.(*Record)
	bad := "Approval record needs plan_hash, action_hash and approved_by strings"
	if problem != "" || !ok {
		return approvalRecord{}, bad
	}
	for _, key := range record.Keys {
		if key != "plan_hash" && key != "action_hash" && key != "approved_by" && key != "reason" {
			return approvalRecord{}, bad
		}
	}
	var fields [3]string
	for i, key := range []string{"plan_hash", "action_hash", "approved_by"} {
		text, ok := record.Fields[key].(string)
		if !ok || strings.TrimSpace(text) == "" {
			return approvalRecord{}, bad
		}
		fields[i] = text
	}
	reason, _ := record.Fields["reason"].(string)
	return approvalRecord{fields[0], fields[1], fields[2], reason}, ""
}
