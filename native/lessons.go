package main

// What a program has learned, as kosika/lessons.py keeps it: the answers a
// step marked `learn` was given and accepted, with what it was asked, so it
// can answer again without its model. Lessons live in the memory folder,
// one JSON file for each step, which either engine reads and writes.

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

const (
	maxLessons      = 500
	closeEnough     = 0.88
	voteExamples    = 6
	voteNeighbours  = 7
	voteAgreement   = 0.8
	voteNearestLeft = 0.4
)

// wordsOf are a text's words as Python's `[^\W_]+` finds them in its lower
// case: runs of letters and numbers.
func wordsOf(text string) []string {
	return strings.FieldsFunc(strings.ToLower(text), func(r rune) bool {
		return !(unicode.IsLetter(r) || unicode.IsNumber(r))
	})
}

func likeness(a, b map[string]bool) float64 {
	if len(a) == 0 && len(b) == 0 {
		return 1
	}
	shared := 0
	for word := range a {
		if b[word] {
			shared++
		}
	}
	return float64(shared) / float64(len(a)+len(b)-shared)
}

// round3 is Python's round(x, 3).
func round3(x float64) float64 {
	rounded, _ := strconv.ParseFloat(strconv.FormatFloat(x, 'f', 3, 64), 64)
	return rounded
}

// unicodeJSON is Python's json.dumps(..., ensure_ascii=False): the text
// itself rather than \u escapes, control characters apart.
func unicodeJSON(v Value, sortKeys, compact bool) string {
	text := pyJSONWith(v, sortKeys, compact)
	var out strings.Builder
	for i := 0; i < len(text); i++ {
		if text[i] == '\\' && i+1 < len(text) && text[i+1] == '\\' {
			out.WriteString(`\\`)
			i++
			continue
		}
		if text[i] == '\\' && i+5 < len(text) && text[i+1] == 'u' {
			code, err := strconv.ParseUint(text[i+2:i+6], 16, 32)
			if err == nil && code >= 0x7f {
				r := rune(code)
				used := 6
				if code >= 0xd800 && code < 0xdc00 && i+11 < len(text) && text[i+6] == '\\' && text[i+7] == 'u' {
					if low, err := strconv.ParseUint(text[i+8:i+12], 16, 32); err == nil && low >= 0xdc00 && low < 0xe000 {
						r = rune(0x10000 + (code-0xd800)<<10 + (low - 0xdc00))
						used = 12
					}
				}
				out.WriteRune(r)
				i += used - 1
				continue
			}
		}
		out.WriteByte(text[i])
	}
	return out.String()
}

// A lessonStore keeps the lessons of every learning step of one program.
type lessonStore struct {
	folder string
	loaded map[string][]*Record
}

func newLessonStore(folder string) *lessonStore {
	return &lessonStore{folder: folder, loaded: map[string][]*Record{}}
}

var unsafeLessonName = regexp.MustCompile(`[^A-Za-z0-9_.-]+`)

func (s *lessonStore) path(step string) string {
	safe := unsafeLessonName.ReplaceAllString(step, "_")
	if utf8.RuneCountInString(safe) > 80 {
		safe = string([]rune(safe)[:80])
	}
	digest := sha256.Sum256([]byte(step))
	return filepath.Join(s.folder, "lessons", safe+"-"+hex.EncodeToString(digest[:])[:10]+".json")
}

func (s *lessonStore) book(step string) []*Record {
	if kept, ok := s.loaded[step]; ok {
		return kept
	}
	var kept []*Record
	if data, err := os.ReadFile(s.path(step)); err == nil {
		if parsed, problem := parseStrictJSON(string(data)); problem == "" {
			if items, ok := parsed.([]Value); ok {
				for _, item := range items {
					if record, ok := item.(*Record); ok {
						kept = append(kept, record)
					}
				}
			}
		}
	}
	s.loaded[step] = kept
	return kept
}

// A recalled answer is what was learned for a question, and how it was
// found: the same words, close words, or examples that agree.
type recalled struct {
	answer   Value
	how      string
	likeness float64
	lessons  int
}

func withoutConfidence(answer Value) Value {
	record, ok := answer.(*Record)
	if !ok {
		return answer
	}
	out := newRecord()
	for _, key := range record.Keys {
		if key != "confidence" {
			out.set(key, record.Fields[key])
		}
	}
	return out
}

func (s *lessonStore) recallExact(step, request string) *recalled {
	digest := sha256.Sum256([]byte(request))
	key := hex.EncodeToString(digest[:])
	book := s.book(step)
	for i := len(book) - 1; i >= 0; i-- {
		if book[i].Fields["request_hash"] == key {
			return &recalled{book[i].Fields["answer"], "same", 1.0, len(book)}
		}
	}
	return nil
}

func lessonRequest(question string, arguments map[string]Value) string {
	input := newRecord()
	for name, value := range arguments {
		input.set(name, value)
	}
	request := newRecord()
	request.set("question", question)
	request.set("arguments", input)
	return lessonRequestJSON(request)
}

// Request numbers preserve Python JSON spelling without changing existing plan hashes.
func lessonRequestJSON(value Value) string {
	switch v := value.(type) {
	case float64:
		if math.IsNaN(v) {
			return "NaN"
		}
		if math.IsInf(v, 1) {
			return "Infinity"
		}
		if math.IsInf(v, -1) {
			return "-Infinity"
		}
		format := byte('e')
		if v == 0 || (math.Abs(v) >= 1e-4 && math.Abs(v) < 1e16) {
			format = 'f'
		}
		text := strconv.FormatFloat(v, format, -1, 64)
		if format == 'f' && !strings.Contains(text, ".") {
			text += ".0"
		}
		return text
	case []Value:
		items := make([]string, len(v))
		for i, item := range v {
			items[i] = lessonRequestJSON(item)
		}
		return "[" + strings.Join(items, ",") + "]"
	case *Record:
		keys := append([]string{}, v.Keys...)
		sort.Strings(keys)
		items := make([]string, len(keys))
		for i, key := range keys {
			items[i] = unicodeJSON(key, true, true) + ":" + lessonRequestJSON(v.Fields[key])
		}
		return "{" + strings.Join(items, ",") + "}"
	default:
		return unicodeJSON(value, true, true)
	}
}

func (s *lessonStore) recall(step, question string, voting bool) *recalled {
	asked := wordsOf(question)
	plain := strings.Join(asked, " ")
	book := s.book(step)
	if len(book) == 0 {
		return nil
	}
	for i := len(book) - 1; i >= 0; i-- {
		if book[i].Fields["plain"] == plain {
			return &recalled{book[i].Fields["answer"], "same", 1.0, len(book)}
		}
	}
	mine := map[string]bool{}
	for _, word := range asked {
		mine[word] = true
	}
	type ranked struct {
		score float64
		index int
		item  *Record
	}
	var order []ranked
	for index, item := range book {
		text, _ := item.Fields["plain"].(string)
		theirs := map[string]bool{}
		for _, word := range strings.Fields(text) {
			theirs[word] = true
		}
		order = append(order, ranked{likeness(mine, theirs), index, item})
	}
	sort.SliceStable(order, func(i, j int) bool {
		if order[i].score != order[j].score {
			return order[i].score > order[j].score
		}
		return order[i].index > order[j].index
	})
	nearest := order[0]
	if nearest.score >= closeEnough && len(mine) >= 3 {
		return &recalled{nearest.item.Fields["answer"], "close", round3(nearest.score), len(book)}
	}
	if !voting || len(book) < voteExamples || nearest.score < voteNearestLeft {
		return nil
	}
	votes := map[string]float64{}
	answers := map[string]Value{}
	var keys []string
	weight := 0.0
	for i, found := range order {
		if i >= voteNeighbours {
			break
		}
		if found.score <= 0 {
			continue
		}
		answer := found.item.Fields["answer"]
		key := unicodeJSON(withoutConfidence(answer), true, true)
		if _, seen := votes[key]; !seen {
			keys = append(keys, key)
		}
		votes[key] += found.score
		answers[key] = answer
		weight += found.score
	}
	if len(votes) == 0 || weight == 0 {
		return nil
	}
	winner := keys[0]
	for _, key := range keys[1:] {
		if votes[key] > votes[winner] {
			winner = key
		}
	}
	agreement := votes[winner] / weight
	if agreement < voteAgreement {
		return nil
	}
	answer := answers[winner]
	if record, ok := answer.(*Record); ok {
		record = record.copy()
		if _, has := record.Fields["confidence"]; has {
			record.set("confidence", round3(agreement))
		}
		answer = record
	}
	return &recalled{answer, "examples", round3(nearest.score), len(book)}
}

func clipped(text string, most int) string {
	if utf8.RuneCountInString(text) <= most {
		return text
	}
	return string([]rune(text)[:most])
}

// keep keeps a model's accepted answer to a question.
func (s *lessonStore) keep(step, question string, answer Value, request string, context *string) {
	plain := strings.Join(wordsOf(question), " ")
	digest := sha256.Sum256([]byte(request))
	key := hex.EncodeToString(digest[:])
	var book []*Record
	for _, item := range s.book(step) {
		if item.Fields["request_hash"] != key {
			book = append(book, item)
		}
	}
	lesson := newRecord()
	lesson.set("question", clipped(question, 2000))
	lesson.set("plain", clipped(plain, 2000))
	// What the answer was computed for, apart from the question, as the
	// reference keeps it: a near recall only reuses a lesson for the same.
	if context == nil {
		lesson.set("context", nil)
	} else {
		lesson.set("context", *context)
	}
	lesson.set("request_hash", key)
	lesson.set("answer", answer)
	lesson.set("at", bigInt(int(math.Round(float64(time.Now().UnixNano())/1e9))))
	book = append(book, lesson)
	if len(book) > maxLessons {
		book = book[len(book)-maxLessons:]
	}
	s.loaded[step] = book
	path := s.path(step)
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return
	}
	items := make([]Value, len(book))
	for i, item := range book {
		items[i] = item
	}
	_ = replaceFileWith(path, []byte(unicodeJSON(items, false, false)), 0o644)
}

// lessonName names one step's lessons, kept apart from any other step's
// and from those of an earlier version of its model: a model declared
// differently starts learning again. Both engines make the same name from
// the declaration written out in one fixed form.
func lessonName(workflow, step string, model *ModelDecl) string {
	declared := newRecord()
	text := func(value *string) Value {
		if value == nil {
			return nil
		}
		return *value
	}
	number := func(value *float64) Value {
		if value == nil {
			return nil
		}
		return lessonNumber(*value)
	}
	orNone := func(value string) Value {
		if value == "" {
			return nil
		}
		return value
	}
	declared.set("name", model.Name)
	declared.set("input", model.Input)
	declared.set("output", model.Output)
	declared.set("deployment", text(model.Deployment))
	declared.set("provider", orNone(model.Provider))
	declared.set("verb", orNone(model.Verb))
	declared.set("evidence", orNone(model.Evidence))
	declared.set("plain", model.Plain)
	declared.set("temperature", number(model.Temperature))
	if model.MaxOutputTokens != nil {
		declared.set("max_output_tokens", bigInt(*model.MaxOutputTokens))
	} else {
		declared.set("max_output_tokens", nil)
	}
	declared.set("top_p", number(model.TopP))
	declared.set("frequency_penalty", number(model.FrequencyPenalty))
	declared.set("presence_penalty", number(model.PresencePenalty))
	stops := []Value{}
	for _, stop := range model.Stop {
		stops = append(stops, stop)
	}
	declared.set("stop", stops)
	if len(model.Instructions) > 0 {
		// Only when there are some, so older lessons keep their names.
		named := []Value{}
		for _, field := range model.Instructions {
			named = append(named, field)
		}
		declared.set("instructions", named)
	}
	digest := sha256.Sum256([]byte(unicodeJSON(declared, true, true)))
	return workflow + "." + step + "." + model.Name + "." + hex.EncodeToString(digest[:])[:10]
}

// lessonNumber writes a declared number as both engines agree to: whole
// numbers without a point, others as their shortest decimal.
func lessonNumber(value float64) Value {
	if value == math.Trunc(value) && math.Abs(value) < 1e15 {
		return bigInt(int(value))
	}
	return value
}

// questionOf is what a model step is asked, as words: the text it is
// given, without field names, and without lists such as the choices of a
// classify, which are the same every time.
func questionOf(arguments map[string]Value) string {
	var found []string
	var collect func(Value)
	collect = func(value Value) {
		switch v := value.(type) {
		case string:
			found = append(found, v)
		case *Record:
			keys := append([]string{}, v.Keys...)
			sort.Strings(keys)
			for _, key := range keys {
				collect(v.Fields[key])
			}
		}
	}
	names := make([]string, 0, len(arguments))
	for name := range arguments {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		collect(arguments[name])
	}
	return strings.Join(found, "\n")
}

// semanticEnough is how near in meaning a kept question must be, as the
// reference's SEMANTIC_ENOUGH.
const semanticEnough = 0.8

var (
	lessonNumber_ = regexp.MustCompile(`[+-]?\p{Nd}+(?:[.,]\p{Nd}+)?`)
	lessonWord    = regexp.MustCompile(`[\p{L}\p{N}]+`)
)

// figuresOf is the figures a question carries, signs and decimal marks
// kept: words may be said another way, a figure may not.
func figuresOf(text string) string {
	found := lessonNumber_.FindAllString(text, -1)
	for i, number := range found {
		found[i] = strings.ReplaceAll(number, ",", ".")
	}
	return strings.Join(found, "\x00")
}

// capsOf is where a question writes words in capitals, such as `US`, and
// which: a near question may not move that case onto another word.
func capsOf(text string) string {
	var out []string
	for position, word := range lessonWord.FindAllString(text, -1) {
		upper, lower := false, false
		for _, r := range word {
			upper = upper || unicode.IsUpper(r) || unicode.IsTitle(r)
			lower = lower || unicode.IsLower(r)
		}
		if utf8.RuneCountInString(word) > 1 && upper && !lower {
			out = append(out, fmt.Sprintf("%d:%s", position, strings.ToLower(word)))
		}
	}
	return strings.Join(out, "\x00")
}

// lessonContext is the inputs a question was asked about, apart from the
// question itself, as the reference's _context_of: text that holds the
// question is dropped, and amounts, flags, lists and choices are kept, so a
// lesson never crosses to other inputs.
func lessonContext(arguments map[string]Value, question string) string {
	var without func(value Value) (Value, bool)
	without = func(value Value) (Value, bool) {
		switch v := value.(type) {
		case string:
			if question != "" && strings.Contains(v, question) {
				return nil, false
			}
			return v, true
		case *Record:
			kept := newRecord()
			for _, key := range v.Keys {
				if item, ok := without(v.Fields[key]); ok {
					kept.set(key, item)
				}
			}
			return kept, true
		case []Value:
			items := make([]Value, len(v))
			for i, item := range v {
				items[i], _ = without(item)
			}
			return items, true
		}
		return value, value != nil
	}
	kept := newRecord()
	for name, value := range arguments {
		if item, ok := without(value); ok {
			kept.set(name, item)
		}
	}
	return lessonRequestJSON(kept)
}

// recallNear is `learn near`'s recall: among the lessons kept for this
// context whose question carries the same figures and capitals, the same
// words, else the nearest in meaning when an embedding model is granted,
// else words close enough. Nil when the model must be asked.
func (s *lessonStore) recallNear(step, question, context string, near *meaning) *recalled {
	asked := wordsOf(question)
	plain := strings.Join(asked, " ")
	figures, caps := figuresOf(question), capsOf(question)
	var book []*Record
	for _, item := range s.book(step) {
		kept, _ := item.Fields["context"].(string)
		said, _ := item.Fields["question"].(string)
		if item.Fields["context"] != nil && kept == context && figuresOf(said) == figures && capsOf(said) == caps {
			book = append(book, item)
		}
	}
	if len(book) == 0 {
		return nil
	}
	for i := len(book) - 1; i >= 0; i-- {
		if book[i].Fields["plain"] == plain {
			return &recalled{book[i].Fields["answer"], "same", 1.0, len(book)}
		}
	}
	if found := byMeaning(near, question, book); found != nil {
		return found
	}
	mine := map[string]bool{}
	for _, word := range asked {
		mine[word] = true
	}
	best, bestIndex := -1.0, -1
	for index, item := range book {
		text, _ := item.Fields["plain"].(string)
		theirs := map[string]bool{}
		for _, word := range strings.Fields(text) {
			theirs[word] = true
		}
		// Of two as alike, the later kept, as the reference's sort.
		if score := likeness(mine, theirs); score >= best {
			best, bestIndex = score, index
		}
	}
	if best >= closeEnough && len(mine) >= 3 {
		return &recalled{book[bestIndex].Fields["answer"], "close", round3(best), len(book)}
	}
	return nil
}

// byMeaning is the kept question nearest in meaning, or nil when none is
// near enough or no embedding model is granted. A model that cannot be
// reached is not a failure: the words are compared instead.
func byMeaning(near *meaning, question string, book []*Record) (found *recalled) {
	if near == nil || len(book) == 0 {
		return nil
	}
	defer func() {
		if recover() != nil {
			found = nil
		}
	}()
	texts := make([]string, len(book))
	for i, item := range book {
		texts[i], _ = item.Fields["question"].(string)
	}
	scored := near.nearest(question, texts, 0)
	if len(scored) == 0 || scored[0].score < semanticEnough || scored[0].position >= len(book) {
		return nil
	}
	return &recalled{book[scored[0].position].Fields["answer"], "meaning", round3(scored[0].score), len(book)}
}
