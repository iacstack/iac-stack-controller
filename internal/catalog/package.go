// Package catalog implements the closed, data-only platform catalog format.
package catalog

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"regexp"
	"unicode/utf8"

	"go.yaml.in/yaml/v3"
	"k8s.io/apimachinery/pkg/util/validation"
	kjson "sigs.k8s.io/json"
)

type Object = map[string]any
type Ref struct {
	Name    string `json:"name"`
	Version string `json:"version"`
	Digest  string `json:"digest"`
}
type Request struct {
	APIVersion string `json:"apiVersion"`
	Kind       string `json:"kind"`
	Metadata   struct {
		Name      string `json:"name"`
		Namespace string `json:"namespace"`
	} `json:"metadata"`
	Spec struct {
		TemplateRef Ref    `json:"templateRef"`
		Parameters  Object `json:"parameters"`
		Suspend     bool   `json:"suspend"`
		Teardown    *struct {
			Mode         string `json:"mode"`
			ParentUID    string `json:"parentUID"`
			RenderDigest string `json:"renderDigest"`
		} `json:"teardown,omitempty"`
	} `json:"spec"`
}
type Index struct {
	Schema         string  `json:"schema"`
	ConfigRevision string  `json:"configRevision"`
	Entries        []Entry `json:"entries"`
}
type Entry struct {
	Ref
	Title        string              `json:"title,omitempty"`
	Description  string              `json:"description,omitempty"`
	Parameters   Rules               `json:"parameters"`
	ChildIDs     []string            `json:"childIDs"`
	Dependencies map[string][]string `json:"dependencies,omitempty"`
}
type Package struct {
	APIVersion  string  `json:"apiVersion"`
	Name        string  `json:"name"`
	Version     string  `json:"version"`
	Title       string  `json:"title,omitempty"`
	Description string  `json:"description,omitempty"`
	Parameters  Rules   `json:"parameters"`
	Stacks      []Stack `json:"stacks"`
}
type Stack struct {
	ID       string `json:"id"`
	Spec     Object `json:"spec"`
	Bindings []struct {
		Parameter string         `json:"parameter"`
		Input     string         `json:"input"`
		Table     map[string]any `json:"table,omitempty"`
	} `json:"bindings,omitempty"`
}
type Rules map[string]Rule
type Rule struct {
	Type        string   `json:"type"`
	Title       string   `json:"title,omitempty"`
	Description string   `json:"description,omitempty"`
	Required    bool     `json:"required,omitempty"`
	Default     any      `json:"default,omitempty"`
	Enum        []any    `json:"enum,omitempty"`
	Minimum     *float64 `json:"minimum,omitempty"`
	Maximum     *float64 `json:"maximum,omitempty"`
	MaxLength   *int     `json:"maxLength,omitempty"`
	Pattern     string   `json:"pattern,omitempty"`
	Items       *Rule    `json:"items,omitempty"`
	Properties  Rules    `json:"properties,omitempty"`
}

var ErrInvalid = errors.New("invalid catalog or parameters")
var version = regexp.MustCompile("^(0|[1-9][0-9]*)[.](0|[1-9][0-9]*)[.](0|[1-9][0-9]*)$")
var digest = regexp.MustCompile("^sha256:[a-f0-9]{64}$")

func Digest(data []byte) string { return fmt.Sprintf("sha256:%x", sha256.Sum256(data)) }
func (r Ref) Valid() bool {
	return len(validation.IsDNS1123Label(r.Name)) == 0 && version.MatchString(r.Version) && digest.MatchString(r.Digest)
}
func Strict(data []byte, dest any) error {
	if len(data) > 256<<10 || !utf8.Valid(data) {
		return ErrInvalid
	}
	d := yaml.NewDecoder(bytes.NewReader(data))
	var doc yaml.Node
	if d.Decode(&doc) != nil || len(doc.Content) != 1 || d.Decode(&yaml.Node{}) != io.EOF {
		return ErrInvalid
	}
	if !safe(doc.Content[0], 0) {
		return ErrInvalid
	}
	var value Object
	if doc.Decode(&value) != nil {
		return ErrInvalid
	}
	raw, err := json.Marshal(value)
	if err != nil {
		return ErrInvalid
	}
	errs, err := kjson.UnmarshalStrict(raw, dest)
	if err != nil || len(errs) > 0 {
		return ErrInvalid
	}
	return nil
}
func safe(n *yaml.Node, depth int) bool {
	if depth > 32 || n.Anchor != "" || n.Style&yaml.TaggedStyle != 0 {
		return false
	}
	switch n.Kind {
	case yaml.MappingNode:
		seen := map[string]bool{}
		for i := 0; i < len(n.Content); i += 2 {
			k := n.Content[i]
			if k.Tag != "!!str" || seen[k.Value] || !safe(k, depth+1) || !safe(n.Content[i+1], depth+1) {
				return false
			}
			seen[k.Value] = true
		}
		return true
	case yaml.SequenceNode:
		for _, child := range n.Content {
			if !safe(child, depth+1) {
				return false
			}
		}
		return true
	case yaml.ScalarNode:
		switch n.Tag {
		case "!!str", "!!bool", "!!int", "!!float":
			return true
		}
	}
	return false
}
func (r Rules) Resolve(params Object) (Object, error) {
	if len(r) > 32 {
		return nil, ErrInvalid
	}
	for _, rule := range r {
		if !rule.valid(1) {
			return nil, ErrInvalid
		}
	}
	return r.resolve(params)
}
func (r Rules) resolve(params Object) (Object, error) {
	out := Object{}
	for k := range params {
		if _, ok := r[k]; !ok {
			return nil, ErrInvalid
		}
	}
	for k, rule := range r {
		v, ok := params[k]
		if !ok {
			if rule.Default != nil {
				v = rule.Default
			} else if rule.Required {
				return nil, ErrInvalid
			} else {
				continue
			}
		}
		x, err := rule.apply(v)
		if err != nil {
			return nil, err
		}
		out[k] = x
	}
	if b, e := json.Marshal(out); e != nil || len(b) > 32<<10 {
		return nil, ErrInvalid
	}
	return out, nil
}
func (r Rule) valid(depth int) bool {
	if depth > 8 || r.Enum != nil && len(r.Enum) == 0 {
		return false
	}
	if r.Type != "number" && r.Type != "integer" && (r.Minimum != nil || r.Maximum != nil) || r.Minimum != nil && r.Maximum != nil && *r.Minimum > *r.Maximum {
		return false
	}
	if (r.Items != nil) != (r.Type == "array") || (r.Properties != nil) != (r.Type == "object") || r.Type != "string" && (r.Pattern != "" || r.MaxLength != nil) {
		return false
	}
	switch r.Type {
	case "integer", "number", "boolean":
	case "string":
		if _, err := regexp.Compile(r.Pattern); err != nil || r.MaxLength != nil && *r.MaxLength < 0 {
			return false
		}
	case "array":
		if !r.Items.valid(depth + 1) {
			return false
		}
	case "object":
		for _, child := range r.Properties {
			if !child.valid(depth + 1) {
				return false
			}
		}
	default:
		return false
	}
	if r.Default != nil {
		if _, e := r.apply(r.Default); e != nil {
			return false
		}
	}
	enum := r.Enum
	r.Enum = nil
	seen := map[string]bool{}
	for _, v := range enum {
		b, _ := json.Marshal(v)
		if _, e := r.apply(v); e != nil || seen[string(b)] {
			return false
		}
		seen[string(b)] = true
	}
	return true
}
func (r Rule) apply(v any) (any, error) {
	if len(r.Enum) > 0 {
		matched := false
		b, _ := json.Marshal(v)
		for _, x := range r.Enum {
			raw, _ := json.Marshal(x)
			if bytes.Equal(raw, b) {
				matched = true
				break
			}
		}
		if !matched {
			return nil, ErrInvalid
		}
	}
	switch r.Type {
	case "string":
		s, ok := v.(string)
		n := utf8.RuneCountInString(s)
		if !ok || n > 256 || r.MaxLength != nil && n > *r.MaxLength || !regexp.MustCompile(r.Pattern).MatchString(s) {
			return nil, ErrInvalid
		}
	case "integer", "number":
		var n float64
		switch x := v.(type) {
		case int64:
			n = float64(x)
		case float64:
			n = x
		default:
			return nil, ErrInvalid
		}
		if math.IsNaN(n) || math.IsInf(n, 0) || math.Abs(n) > 9007199254740991 || r.Type == "integer" && math.Trunc(n) != n || r.Minimum != nil && n < *r.Minimum || r.Maximum != nil && n > *r.Maximum {
			return nil, ErrInvalid
		}
	case "boolean":
		if _, ok := v.(bool); !ok {
			return nil, ErrInvalid
		}
	case "array":
		list, ok := v.([]any)
		if !ok {
			return nil, ErrInvalid
		}
		out := make([]any, 0, len(list))
		for _, it := range list {
			x, e := r.Items.apply(it)
			if e != nil {
				return nil, e
			}
			out = append(out, x)
		}
		return out, nil
	case "object":
		m, ok := v.(Object)
		if !ok {
			return nil, ErrInvalid
		}
		return r.Properties.resolve(m)
	default:
		return nil, ErrInvalid
	}
	return v, nil
}

func (p Package) Bind(s Stack, params Object) error {
	inputs, _ := s.Spec["inputs"].(Object)
	refs, _ := s.Spec["inputRefs"].(Object)
	overrides, _ := s.Spec["allowedOverrides"].(Object)
	if inputs == nil {
		inputs = Object{}
	}
	used := map[string]bool{}
	for _, b := range s.Bindings {
		rule, exists := p.Parameters[b.Parameter]
		if !exists || b.Input == "" || inputs[b.Input] != nil || refs[b.Input] != nil || overrides[b.Input] != nil || used[b.Input] {
			return ErrInvalid
		}
		used[b.Input] = true
		v, ok := params[b.Parameter]
		if b.Table != nil {
			if len(rule.Enum) == 0 || len(rule.Enum) != len(b.Table) {
				return ErrInvalid
			}
			for _, choice := range rule.Enum {
				key, isString := choice.(string)
				if !isString {
					raw, _ := json.Marshal(choice)
					key = string(raw)
				}
				mapped, present := b.Table[key]
				if !present || mapped == nil {
					return ErrInvalid
				}
				if ok && fmt.Sprint(choice) == fmt.Sprint(params[b.Parameter]) {
					v = mapped
				}
			}
		}
		if ok {
			inputs[b.Input] = v
		}
	}
	if len(inputs) > 0 {
		s.Spec["inputs"] = inputs
	}
	return nil
}
