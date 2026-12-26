package execution

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"strings"
)

// AttemptIdentity binds the engine name and the full hash to the original
// unstructured wire intent. Historical readers must use the frozen generation.
func AttemptIdentity(intent Data, sequence int64) Identity {
	raw, _ := json.Marshal(intent)
	sum := sha256.Sum256(raw)
	suffix := fmt.Sprintf("-%x-%d", sum[:8], sequence)
	stack, _ := intent["stack"].(string)
	prefix := strings.ReplaceAll(stack, ".", "-")
	// Argo also uses the Workflow name as a Pod label.
	if limit := 63 - len(suffix); len(prefix) > limit {
		prefix = strings.TrimRight(prefix[:limit], "-")
	}
	return Identity{Workflow: prefix + suffix, IntentHash: fmt.Sprintf("%x", sum)}
}
