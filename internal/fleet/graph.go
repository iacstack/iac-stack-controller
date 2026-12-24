package fleet

import api "github.com/iacstack/iac-stack-controller/api/v1alpha1"

// Graph includes a single namespace snapshot. Kubernetes references are
// names, so callers must first reject ambiguous/replaced resource identities.
type Graph map[string][]api.Dependency

func (g Graph) Cycle(root string) bool {
	visiting, visited := map[string]bool{}, map[string]bool{}
	var visit func(string) bool
	visit = func(n string) bool {
		if visiting[n] {
			return true
		}
		if visited[n] {
			return false
		}
		visiting[n] = true
		for _, dep := range g[n] {
			if visit(dep.Name) {
				return true
			}
		}
		delete(visiting, n)
		visited[n] = true
		return false
	}
	return visit(root)
}

// Descendants returns shortest distances. A cycle never adds the root.
func (g Graph) Descendants(root string) (map[string]int, bool) {
	reverse := Graph{}
	for name, deps := range g {
		for _, dep := range deps {
			reverse[dep.Name] = append(reverse[dep.Name], api.Dependency{Name: name})
		}
	}
	distance := map[string]int{root: 0}
	queue := []string{root}
	for len(queue) > 0 {
		n := queue[0]
		queue = queue[1:]
		for _, dep := range reverse[n] {
			if _, seen := distance[dep.Name]; !seen {
				distance[dep.Name] = distance[n] + 1
				queue = append(queue, dep.Name)
			}
		}
	}
	delete(distance, root)
	return distance, reverse.Cycle(root)
}
