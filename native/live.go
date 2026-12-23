package main

// Asking a model: the request a step makes, and the providers that answer
// it. A test's scripted answers are one provider; a model server on the
// network, spoken to as kosika/model.py speaks to one (the OpenAI-compatible
// /chat/completions shape, or Ollama's own /api/chat), is the other.

import (
	"bytes"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"math/big"
	"net"
	"net/http"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"
)

type chatMessage struct {
	Role, Content string
	ToolCalls     []toolCall // what an assistant's reply asked for
	ToolCallID    string     // the call a tool's reply answers
	Name          string     // the tool that replied
}

// A toolCall is a model asking for one of the tools it was offered.
type toolCall struct {
	ID, Name  string
	Arguments *Record
}

// A modelTool is a tool offered to a model: its name, what it is for, and
// the schema of what it takes.
type modelTool struct {
	Name, Description string
	Schema            Value
}

// A modelRequest is one question to a model. Model is a deployment name
// that overrides the provider's own; the parameters are the model's.
type modelRequest struct {
	Messages   []chatMessage
	Tools      []modelTool
	Model      string
	Decl       *ModelDecl
	JSONObject bool
	// Schema is the record asked for. Ollama is given it as the answer's
	// format, so even a small model on a laptop cannot leave out a field.
	Schema Value
}

type modelResponse struct {
	Content   string
	Finish    string
	ToolCalls []toolCall
	// Tokens is what the answer cost, prompt and answer together, as the
	// provider reported it; nil when it did not say.
	Tokens *int
}

// A modelProvider answers requests, or fails the step with runFail.
type modelProvider interface {
	complete(request *modelRequest) *modelResponse
}

// scriptedProvider gives a test's answers in order, as JSON text, as the
// reference's ScriptedModelProvider does.
type scriptedProvider struct {
	script *scriptedTool
	// plain is a model `as text`, which says the text of its record's one
	// field, as a real one would.
	plain bool
}

func (s *scriptedProvider) complete(*modelRequest) *modelResponse {
	s.script.asked++
	if s.script.asked > len(s.script.answers) {
		runFail("Scripted model provider has no response left")
	}
	answer := s.script.answers[s.script.asked-1]
	if record, ok := answer.(*Record); ok && s.plain && len(record.Keys) == 1 {
		if text, ok := record.Fields[record.Keys[0]].(string); ok {
			return &modelResponse{Content: text, Finish: "stop"}
		}
	}
	return &modelResponse{Content: pyJSON(answer, false), Finish: "stop"}
}

// httpProvider speaks to a model server. Every request is capped at
// maxOutput tokens, as the reference's ControlledProvider caps it.
type httpProvider struct {
	endpoint, model, protocol, apiKey string
	timeout                           time.Duration
	maxOutput                         int
	// window is the context, in tokens, that the person running the program
	// named; 0 when nobody did, and then the smallest tier that fits is used.
	window int
}

// stopProvider ends the run: a model server that cannot answer is not a
// failure of the work, and no fallback is asked instead.
func stopProvider(format string, args ...any) {
	panic(&budgetError{fmt.Sprintf(format, args...), "provider"})
}

const defaultLocalModelURL = "http://localhost:11434/v1"

// modelThink reads KOSIKA_MODEL_THINK: on or off, or unset for the server's
// own default, as the reference engine reads it.
func modelThink() (bool, bool) {
	switch strings.ToLower(strings.TrimSpace(os.Getenv("KOSIKA_MODEL_THINK"))) {
	case "on", "true", "1":
		return true, true
	case "off", "false", "0":
		return false, true
	}
	return false, false
}

func newHTTPProvider(url, model, protocol string, seconds float64, maxOutput, window int) *httpProvider {
	trimmed := strings.TrimRight(url, "/")
	endpoint := trimmed + "/chat/completions"
	if strings.HasSuffix(trimmed, "/chat/completions") {
		endpoint = url
	}
	if protocol == "ollama" {
		endpoint = trimmed + "/api/chat"
		if strings.HasSuffix(trimmed, "/api/chat") {
			endpoint = trimmed
		}
	}
	return &httpProvider{endpoint, model, protocol, os.Getenv("KOSIKA_MODEL_API_KEY"), time.Duration(seconds * float64(time.Second)), maxOutput, window}
}

func (h *httpProvider) complete(request *modelRequest) *modelResponse {
	model := h.model
	if request.Model != "" {
		model = request.Model
	}
	messages := make([]map[string]any, len(request.Messages))
	for i, message := range request.Messages {
		messages[i] = h.message(message)
	}
	payload := map[string]any{"model": model, "messages": messages}
	if len(request.Tools) > 0 {
		var tools []any
		for _, tool := range request.Tools {
			tools = append(tools, map[string]any{"type": "function", "function": map[string]any{
				"name": tool.Name, "description": tool.Description, "parameters": plainJSON(tool.Schema)}})
		}
		payload["tools"] = tools
	}
	options := payload
	if h.protocol == "ollama" {
		options = map[string]any{}
		payload["stream"] = false
		payload["keep_alive"] = "30m"
		// KOSIKA_MODEL_THINK=off asks a reasoning model (qwen3, say) for its
		// answer without a reasoning trace first: on a laptop's CPU the trace
		// takes minutes. on asks for one; unset leaves the server's default.
		if think, ok := modelThink(); ok {
			payload["think"] = think
		}
	}
	if decl := request.Decl; decl != nil {
		if decl.Temperature != nil {
			options["temperature"] = *decl.Temperature
		}
		for name, value := range map[string]*float64{"top_p": decl.TopP, "frequency_penalty": decl.FrequencyPenalty, "presence_penalty": decl.PresencePenalty} {
			if value != nil {
				options[name] = *value
			}
		}
		if len(decl.Stop) > 0 {
			options["stop"] = decl.Stop
		}
	}
	capped := h.maxOutput
	if decl := request.Decl; decl != nil && decl.MaxOutputTokens != nil && *decl.MaxOutputTokens < capped {
		capped = *decl.MaxOutputTokens
	}
	if h.protocol == "ollama" {
		options["num_predict"] = capped
		if h.window > 0 {
			// A window named by the person running it is asked for exactly:
			// no tiers, and a prompt it cannot hold is refused rather than
			// cut short by the server.
			needed := ollamaTokens(request, capped)
			if needed > h.window {
				stopProvider("the model needs about %d tokens, more than the %d it was given; run it with a larger --model-context", needed, h.window)
			}
			options["num_ctx"] = h.window
		} else {
			options["num_ctx"] = ollamaContext(request, capped)
		}
	} else {
		options["max_tokens"] = capped
	}
	if h.protocol == "ollama" && len(options) > 0 {
		payload["options"] = options
	}
	if request.JSONObject && (h.protocol == "ollama" || len(request.Tools) == 0) {
		if h.protocol == "ollama" {
			payload["format"] = "json"
			if request.Schema != nil {
				payload["format"] = plainJSON(request.Schema)
			}
		} else {
			payload["response_format"] = map[string]any{"type": "json_object"}
		}
	}
	body, _ := json.Marshal(payload)
	// A service that says it is too busy, or that the rate is used up for
	// the moment (HTTP 429, 502, 503, 504), did not take the request, so
	// it is asked again after a while, as the reference engine does: a
	// little over three minutes in all, sooner if it says when.
	busy := []time.Duration{5 * time.Second, 15 * time.Second, 30 * time.Second, 60 * time.Second, 90 * time.Second}
	// --model-timeout is the whole wait for this answer, the busy waits and
	// every attempt together, not a fresh allowance for each attempt: one
	// call can otherwise take six times the timeout and more.
	deadline := time.Now().Add(h.timeout)
	// Nor does it wait past the run's own deadline.
	pastRunEnd()
	if !runEnds.IsZero() && runEnds.Before(deadline) {
		deadline = runEnds
	}
	var answer *http.Response
	var raw []byte
	for {
		left := time.Until(deadline)
		if left <= 0 {
			pastRunEnd()
			stopProvider("Model did not answer within %s seconds", pyShortFloat(h.timeout.Seconds()))
		}
		httpRequest, err := http.NewRequest("POST", h.endpoint, bytes.NewReader(body))
		if err != nil {
			stopProvider("Model provider request failed: %v", err)
		}
		httpRequest.Header.Set("Content-Type", "application/json")
		httpRequest.Header.Set("User-Agent", "Kosika/1.0")
		if h.apiKey != "" {
			httpRequest.Header.Set("Authorization", "Bearer "+h.apiKey)
		}
		answer, err = (&http.Client{Timeout: left}).Do(httpRequest)
		if err != nil {
			var timeout net.Error
			if errors.As(err, &timeout) && timeout.Timeout() {
				pastRunEnd()
				stopProvider("Model did not answer within %s seconds", pyShortFloat(h.timeout.Seconds()))
			}
			stopProvider("Model provider request failed: %v", err)
		}
		raw, err = io.ReadAll(answer.Body)
		answer.Body.Close()
		if err != nil {
			stopProvider("Model provider request failed: %v", err)
		}
		code := answer.StatusCode
		if (code != 429 && code != 502 && code != 503 && code != 504) || len(busy) == 0 {
			break
		}
		pause := busy[0]
		busy = busy[1:]
		if said, err := strconv.Atoi(strings.TrimSpace(answer.Header.Get("Retry-After"))); err == nil && said >= 0 {
			// More than two minutes is not busy for the moment: a day's
			// allowance is used up, so it is said at once, as the
			// reference engine does, for the caller to ask another model.
			if said > 120 {
				break
			}
			pause = time.Duration(min(said, 120)) * time.Second
		}
		if pause >= time.Until(deadline) {
			if deadline.Equal(runEnds) {
				// It is the run's time that is up, not this model's.
				panic(&budgetError{"Execution deadline exceeded", "deadline"})
			}
			// No time is left to wait and ask again: the busy answer is the
			// answer, for the caller to try another model.
			break
		}
		time.Sleep(pause)
	}
	if answer.StatusCode == 400 && bytes.Contains(raw, []byte("json_validate_failed")) {
		// The service was reached and the model answered, but its answer
		// was not the JSON asked for: a bad answer, which the step's
		// `retry` and `otherwise` handle, not a broken service.
		runFail("The model's answer was not valid JSON (the service said: json_validate_failed)")
	}
	if answer.StatusCode >= 400 {
		stopProvider("Model provider returned HTTP %d: %s", answer.StatusCode, raw)
	}
	var decoded map[string]any
	if json.Unmarshal(raw, &decoded) != nil {
		stopProvider("Model provider returned invalid JSON")
	}
	var message map[string]any
	finish := "stop"
	if h.protocol == "ollama" {
		message, _ = decoded["message"].(map[string]any)
		if message == nil {
			stopProvider("Model response did not contain a message")
		}
		if done, ok := decoded["done"].(bool); ok && !done {
			finish = "length"
		}
	} else {
		choices, _ := decoded["choices"].([]any)
		if len(choices) == 0 {
			stopProvider("Model response did not contain choices")
		}
		choice, _ := choices[0].(map[string]any)
		message, _ = choice["message"].(map[string]any)
		if message == nil {
			stopProvider("Model response choice did not contain a message")
		}
		if reason, ok := choice["finish_reason"].(string); ok && reason != "" {
			finish = reason
		}
	}
	response := &modelResponse{Finish: finish, Tokens: reportedTokens(decoded, h.protocol)}
	if content, ok := message["content"].(string); ok {
		response.Content = content
	} else if message["content"] != nil {
		stopProvider("Model response content must be text or null")
	}
	calls, _ := message["tool_calls"].([]any)
	for _, call := range calls {
		raw, _ := call.(map[string]any)
		function, _ := raw["function"].(map[string]any)
		name, _ := function["name"].(string)
		if name == "" {
			stopProvider("Model tool call lacked a function name")
		}
		var arguments Value = newRecord()
		switch given := function["arguments"].(type) {
		case string:
			parsed, problem := parseStrictJSON(given)
			if problem != "" {
				stopProvider("Model tool call %s had invalid JSON arguments", pyRepr(name))
			}
			arguments = parsed
		case nil:
		default:
			encoded, _ := json.Marshal(given)
			arguments, _ = parseStrictJSON(string(encoded))
		}
		record, ok := arguments.(*Record)
		if !ok {
			stopProvider("Model tool call %s arguments must be an object", pyRepr(name))
		}
		// Each call needs an id of its own, and Ollama does not always give one.
		id, _ := raw["id"].(string)
		if id == "" {
			id = newCallID()
		}
		response.ToolCalls = append(response.ToolCalls, toolCall{id, name, record})
	}
	return response
}

func newCallID() string {
	var bytes [6]byte
	_, _ = rand.Read(bytes[:])
	return hex.EncodeToString(bytes[:])
}

// message is one message as the server's wire format writes it.
func (h *httpProvider) message(message chatMessage) map[string]any {
	payload := map[string]any{"role": message.Role, "content": message.Content}
	if len(message.ToolCalls) > 0 {
		var calls []any
		for _, call := range message.ToolCalls {
			if h.protocol == "ollama" {
				// Ollama wants a call's arguments as an object, not as text.
				calls = append(calls, map[string]any{"function": map[string]any{"name": call.Name, "arguments": plainJSON(call.Arguments)}})
			} else {
				calls = append(calls, map[string]any{"id": call.ID, "type": "function", "function": map[string]any{
					"name": call.Name, "arguments": pyJSONWith(call.Arguments, true, true)}})
			}
		}
		payload["tool_calls"] = calls
	}
	if h.protocol == "ollama" {
		if message.Role == "tool" && message.Name != "" {
			payload["tool_name"] = message.Name
		}
		return payload
	}
	if message.ToolCallID != "" {
		payload["tool_call_id"] = message.ToolCallID
	}
	if message.Name != "" {
		payload["name"] = message.Name
	}
	return payload
}

// plainJSON is a value as encoding/json writes it, whole numbers exact.
func plainJSON(v Value) any {
	return json.RawMessage(pyJSONWith(v, false, true))
}

// pyShortFloat writes a number of seconds as Python's {:g} does.
func pyShortFloat(f float64) string {
	// Go's %g, like Python's, writes no trailing zeros: 60, 0.5, 1e+06.
	return fmt.Sprintf("%.6g", f)
}

// parseStrictJSON reads a model's answer as strict_json does: duplicate
// keys and numbers that are not finite are refused. Whole numbers stay
// whole, and an object keeps the order of its keys.
func parseStrictJSON(text string) (value Value, problem string) {
	decoder := json.NewDecoder(strings.NewReader(text))
	decoder.UseNumber()
	var read func() Value
	read = func() Value {
		token, err := decoder.Token()
		if err != nil {
			panic(fmt.Sprintf("Expecting value: %v", err))
		}
		switch t := token.(type) {
		case json.Delim:
			if t == '[' {
				items := []Value{}
				for decoder.More() {
					items = append(items, read())
				}
				decoder.Token()
				return items
			}
			record := newRecord()
			for decoder.More() {
				key, _ := decoder.Token()
				name := key.(string)
				if _, taken := record.Fields[name]; taken {
					panic(fmt.Sprintf("Duplicate JSON key %s", pyRepr(name)))
				}
				record.set(name, read())
			}
			decoder.Token()
			return record
		case json.Number:
			text := t.String()
			if !strings.ContainsAny(text, ".eE") {
				n, _ := new(big.Int).SetString(text, 10)
				return n
			}
			f, err := t.Float64()
			if err != nil || math.IsInf(f, 0) {
				panic("Out of range float values are not JSON compliant")
			}
			return f
		case string, bool, nil:
			return t
		}
		panic("invalid JSON")
	}
	defer func() {
		if caught := recover(); caught != nil {
			text, ok := caught.(string)
			if !ok {
				panic(caught)
			}
			value, problem = nil, text
		}
	}()
	value = read()
	if decoder.More() {
		return nil, "Extra data"
	}
	if _, err := decoder.Token(); err != io.EOF {
		return nil, "Extra data"
	}
	return value, ""
}

// pyJSON writes a value as Python's json.dumps does: ", " and ": " between
// parts, text outside ASCII escaped, and keys sorted when asked.
func pyJSON(v Value, sortKeys bool) string { return pyJSONWith(v, sortKeys, false) }

// pyJSONWith is pyJSON, written compactly (separators=(",", ":")) when
// asked.
func pyJSONWith(v Value, sortKeys, compact bool) string {
	comma, colon := ", ", ": "
	if compact {
		comma, colon = ",", ":"
	}
	var out strings.Builder
	var write func(Value)
	write = func(v Value) {
		switch x := v.(type) {
		case nil:
			out.WriteString("null")
		case bool:
			if x {
				out.WriteString("true")
			} else {
				out.WriteString("false")
			}
		case *big.Int:
			out.WriteString(x.String())
		case float64:
			switch {
			case math.IsInf(x, 1):
				out.WriteString("Infinity")
			case math.IsInf(x, -1):
				out.WriteString("-Infinity")
			case math.IsNaN(x):
				out.WriteString("NaN")
			default:
				out.WriteString(pyNumber(x))
			}
		case string:
			writeJSONString(&out, x)
		case []Value:
			out.WriteString("[")
			for i, item := range x {
				if i > 0 {
					out.WriteString(comma)
				}
				write(item)
			}
			out.WriteString("]")
		case *Record:
			keys := x.Keys
			if sortKeys && !sort.StringsAreSorted(keys) {
				keys = append([]string{}, x.Keys...)
				sort.Strings(keys)
			}
			out.WriteString("{")
			for i, key := range keys {
				if i > 0 {
					out.WriteString(comma)
				}
				writeJSONString(&out, key)
				out.WriteString(colon)
				write(x.Fields[key])
			}
			out.WriteString("}")
		default:
			out.WriteString(`"<function>"`)
		}
	}
	write(v)
	return out.String()
}

// pyReprAny writes a value as Python's repr does, as `kosika run` prints a
// workflow's result.
func pyReprAny(v Value) string {
	switch x := v.(type) {
	case nil:
		return "None"
	case bool:
		if x {
			return "True"
		}
		return "False"
	case string:
		return pyRepr(x)
	case []Value:
		parts := make([]string, len(x))
		for i, item := range x {
			parts[i] = pyReprAny(item)
		}
		return "[" + strings.Join(parts, ", ") + "]"
	case *Record:
		parts := make([]string, len(x.Keys))
		for i, key := range x.Keys {
			parts[i] = pyRepr(key) + ": " + pyReprAny(x.Fields[key])
		}
		return "{" + strings.Join(parts, ", ") + "}"
	case *big.Int, float64:
		return pyNumber(x)
	}
	return "<function>"
}

// schemaFor is the JSON schema the reference makes from a type, built as a
// record so that it is written in its keys' order: schema_for_type.
func (c *checker) schemaFor(typeName string) Value {
	return c.schemaWithin(typeName, nil, map[string]bool{})
}

// carryingItself gives a record or choice that recurred inside its own
// schema (a tree) that schema under `$defs`, so each `#/$defs/NAME` below
// it has something to name. A type that never recurs keeps exactly the
// schema it always had: _carrying_itself in kosika/schema.py.
func carryingItself(typeName string, recurred map[string]bool, schema *Record) Value {
	if !recurred[typeName] {
		return schema
	}
	delete(recurred, typeName)
	carrying := newRecord()
	for _, key := range schema.Keys {
		carrying.set(key, schema.Fields[key])
	}
	defs := newRecord()
	defs.set(typeName, schema)
	carrying.set("$defs", defs)
	return carrying
}

func (c *checker) schemaWithin(typeName string, stack []string, recurred map[string]bool) Value {
	object := func(pairs ...any) *Record {
		record := newRecord()
		for i := 0; i < len(pairs); i += 2 {
			record.set(pairs[i].(string), pairs[i+1])
		}
		return record
	}
	if isFunctionType(typeName) {
		return object("type", "object",
			"properties", object("$function", object("type", "string"), "$type", object("const", typeName), "$captures", object("type", "object")),
			"required", []Value{"$function", "$type", "$captures"}, "additionalProperties", false)
	}
	primitive := map[string]string{"Text": "string", "Number": "number", "Bool": "boolean", "Null": "null"}
	if kind, ok := primitive[typeName]; ok {
		return object("type", kind)
	}
	if values := c.enumValues(typeName); values != nil {
		return object("type", "string", "enum", stringValues(values))
	}
	if shape := c.shape(typeName); shape != nil {
		// A shape's value is one of the records that are it.
		forms := []Value{}
		for _, name := range c.shapeMembers(shape) {
			forms = append(forms, c.schemaWithin(name, stack, recurred))
		}
		return object("anyOf", forms)
	}
	for _, open := range stack {
		if open == typeName {
			// A record or choice that holds itself: where it recurs, the
			// schema refers back to it.
			recurred[typeName] = true
			return object("$ref", "#/$defs/"+typeName)
		}
	}
	inner := append(append([]string{}, stack...), typeName)
	if choice := c.choices[typeName]; choice != nil {
		// A choice is one of its alternatives. `$case` names which, and
		// the alternative's fields sit beside it.
		forms := []Value{}
		for _, alternative := range choice.Alternatives {
			properties := newRecord()
			properties.set("$case", object("const", alternative.Name))
			required := []Value{"$case"}
			for _, field := range alternative.Fields {
				properties.set(field.Name, c.schemaWithin(field.Type, inner, recurred))
				required = append(required, field.Name)
			}
			forms = append(forms, object("type", "object", "properties", properties, "required", required, "additionalProperties", false))
		}
		return carryingItself(typeName, recurred, object("anyOf", forms))
	}
	switch {
	case strings.HasSuffix(typeName, "?"):
		return object("anyOf", []Value{c.schemaWithin(typeName[:len(typeName)-1], stack, recurred), object("type", "null")})
	case strings.HasSuffix(typeName, "{}"):
		return object("type", "object", "additionalProperties", c.schemaWithin(typeName[:len(typeName)-2], stack, recurred))
	case strings.HasSuffix(typeName, "[]"):
		return object("type", "array", "items", c.schemaWithin(typeName[:len(typeName)-2], stack, recurred))
	}
	properties := newRecord()
	var required []Value
	for _, field := range c.records[typeName].Fields {
		properties.set(field.Name, c.schemaWithin(field.Type, inner, recurred))
		required = append(required, field.Name)
	}
	if required == nil {
		required = []Value{}
	}
	return carryingItself(typeName, recurred, object("type", "object", "properties", properties, "required", required, "additionalProperties", false))
}

// thinkingInstructions are the reference's words for each thinking step.
var thinkingInstructions = map[string]string{
	"classify":  "Classify the text. Set label to exactly one of the given choices, copied character for character, and confidence to your confidence from 0 to 1.",
	"extract":   "Extract the requested fields from the text. Use only what the text states; do not invent values.",
	"summarize": "Summarize the text briefly and faithfully, adding nothing.",
	"decide":    "Answer the question using only the given text. Set answer to true or false, confidence to your confidence from 0 to 1, and reason to one sentence that cites the given text.",
}

// record is a message as the reference writes it in a trace: asdict of
// its ChatMessage.
func (message chatMessage) record() *Record {
	calls := []Value{}
	for _, call := range message.ToolCalls {
		recorded := newRecord()
		recorded.set("id", call.ID)
		recorded.set("name", call.Name)
		recorded.set("arguments", call.Arguments)
		calls = append(calls, recorded)
	}
	record := newRecord()
	record.set("role", message.Role)
	record.set("content", message.Content)
	record.set("tool_calls", calls)
	record.set("tool_call_id", optionalText(message.ToolCallID))
	record.set("name", optionalText(message.Name))
	return record
}

// ollamaContexts are the context windows Ollama is asked for, smallest
// first: ollama_context in kosika/model.py. Ollama gives a model 4096
// tokens unless told otherwise, and quietly drops the start of a
// conversation that does not fit, which is where an agent's instructions
// are.
var ollamaContexts = []int{8192, 16384, 32768}

// ollamaTokens is about how many tokens a request and its answer need.
func ollamaTokens(request *modelRequest, answer int) int {
	text := 0
	for _, message := range request.Messages {
		text += len([]rune(message.Content))
		for _, call := range message.ToolCalls {
			arguments := Value(call.Arguments)
			if call.Arguments == nil {
				arguments = newRecord()
			}
			text += len([]rune(call.Name)) + len([]rune(pyJSON(arguments, true)))
		}
	}
	for _, tool := range request.Tools {
		text += len([]rune(tool.Name)) + len([]rune(tool.Description)) + len([]rune(pyJSON(tool.Schema, true)))
	}
	return text/3 + answer + 512
}

// ollamaContext is the smallest window that holds a request, at about three
// characters a token, its answer and a margin.
func ollamaContext(request *modelRequest, answer int) int {
	wanted := ollamaTokens(request, answer)
	for _, size := range ollamaContexts {
		if size >= wanted {
			return size
		}
	}
	return ollamaContexts[len(ollamaContexts)-1]
}

// reportedTokens reads what an answer cost, as the reference does: Ollama's
// prompt_eval_count and eval_count added, or an OpenAI-style usage's
// total_tokens, else its prompt_tokens and completion_tokens added. Nil when
// the answer did not say.
func reportedTokens(decoded map[string]any, protocol string) *int {
	whole := func(value any) (int, bool) {
		number, ok := value.(float64)
		if !ok || number < 0 || number != float64(int(number)) {
			return 0, false
		}
		return int(number), true
	}
	if protocol == "ollama" {
		prompt, hasPrompt := whole(decoded["prompt_eval_count"])
		answer, hasAnswer := whole(decoded["eval_count"])
		if !hasPrompt && !hasAnswer {
			return nil
		}
		total := prompt + answer
		return &total
	}
	usage, _ := decoded["usage"].(map[string]any)
	if usage == nil {
		return nil
	}
	if total, ok := whole(usage["total_tokens"]); ok {
		return &total
	}
	prompt, hasPrompt := whole(usage["prompt_tokens"])
	answer, hasAnswer := whole(usage["completion_tokens"])
	if !hasPrompt || !hasAnswer {
		return nil
	}
	total := prompt + answer
	return &total
}
