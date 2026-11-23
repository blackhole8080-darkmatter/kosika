package main

// conform gives a value as its declared type keeps it: every set sorted, its
// items once each, so items() and length() say what the type promised.
// A set written in a program is kept that way by construction; one that
// arrives from outside -- a model's answer, a tool's, an agent's, a kept
// lesson, a workflow input -- is only checked as an array, and is made a set
// here, as it enters (kosika/sets.py).

import "strings"

func (r *run) conform(value Value, typeName string) Value {
	if isSet(typeName) {
		if items, ok := value.([]Value); ok {
			return setValue(items)
		}
		return value
	}
	if strings.HasSuffix(typeName, "?") {
		if value == nil {
			return value
		}
		return r.conform(value, typeName[:len(typeName)-1])
	}
	if strings.HasSuffix(typeName, "[]") {
		items, ok := value.([]Value)
		if !ok {
			return value
		}
		kept := make([]Value, len(items))
		for i, item := range items {
			kept[i] = r.conform(item, typeName[:len(typeName)-2])
		}
		return kept
	}
	if strings.HasSuffix(typeName, "{}") {
		record, ok := value.(*Record)
		if !ok {
			return value
		}
		kept := newRecord()
		for _, key := range record.Keys {
			kept.set(key, r.conform(record.Fields[key], typeName[:len(typeName)-2]))
		}
		return kept
	}
	record, ok := value.(*Record)
	if !ok {
		return value
	}
	fields := r.conformFields(typeName, record)
	if fields == nil {
		return value
	}
	kept := newRecord()
	for _, key := range record.Keys {
		if kind, known := fields[key]; known {
			kept.set(key, r.conform(record.Fields[key], kind))
		} else {
			kept.set(key, record.Fields[key])
		}
	}
	return kept
}

// conformFields names the type each of a value's fields is declared with:
// a record's own, the choice alternative the value names, or the record that
// is the shape.
func (r *run) conformFields(typeName string, record *Record) map[string]string {
	if declared := r.checker.records[typeName]; declared != nil {
		fields := map[string]string{}
		for _, field := range declared.Fields {
			fields[field.Name] = field.Type
		}
		return fields
	}
	if choice := r.checker.choices[typeName]; choice != nil {
		for _, alternative := range choice.Alternatives {
			if !valueEqual(record.Fields["$case"], alternative.Name) {
				continue
			}
			fields := map[string]string{}
			for _, field := range alternative.Fields {
				fields[field.Name] = field.Type
			}
			return fields
		}
		return nil
	}
	if shape := r.checker.shape(typeName); shape != nil {
		for _, name := range r.checker.shapeMembers(shape) {
			declared := r.checker.records[name]
			if declared == nil || len(declared.Fields) != len(record.Keys) {
				continue
			}
			fields := map[string]string{}
			fits := true
			for _, field := range declared.Fields {
				if _, has := record.Fields[field.Name]; !has {
					fits = false
					break
				}
				fields[field.Name] = field.Type
			}
			if fits {
				return fields
			}
		}
	}
	return nil
}
